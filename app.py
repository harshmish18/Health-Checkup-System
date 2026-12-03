"""Web server & REST API for the Health Check-Up System Portal.

Run with:
    python app.py
or specify PORT environment variable (default: 8000).
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import json
import mimetypes
import os
import random
import re
import time
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from backend import (
    FAQ_ITEMS,
    HEALTH_TIPS,
    HOME_COLLECTION_FEE,
    MAX_PER_SLOT,
    NORMAL,
    PACKAGE_INTEREST_MAP,
    SLOTS,
    HealthBackend,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
SESSION_SECRET = os.urandom(32)
SESSION_COOKIE = "hc_session"
SESSION_TTL = 60 * 60 * 24  # 24 hours


def sign_session(user_id: int, role: str) -> str:
    exp = int(time.time()) + SESSION_TTL
    payload = f"{user_id}|{role}|{exp}".encode("utf-8")
    sig = hmac.new(SESSION_SECRET, payload, hashlib.sha256).hexdigest()
    token = base64.urlsafe_b64encode(payload + f"|{sig}".encode("utf-8")).decode("ascii")
    return token


def verify_session(token: str) -> tuple[int, str] | None:
    if not token:
        return None
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        parts = raw.split("|")
        if len(parts) != 4:
            return None
        uid_str, role, exp_str, sig = parts
        if int(exp_str) < int(time.time()):
            return None
        payload = f"{uid_str}|{role}|{exp_str}".encode("utf-8")
        expected = hmac.new(SESSION_SECRET, payload, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        return int(uid_str), role
    except Exception:
        return None


class HealthRequestHandler(BaseHTTPRequestHandler):
    backend: HealthBackend = None  # injected on server class

    def log_message(self, format: str, *args) -> None:
        # Clean concise log
        pass

    # ---------- Helpers ----------
    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _send_json(self, status: int, data: dict | list, extra_headers: dict[str, str] | None = None) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(
        self, status: int, content: bytes, content_type: str, filename: str | None = None
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(content)

    def _current_user(self) -> dict | None:
        raw_cookie = self.headers.get("Cookie", "")
        if not raw_cookie:
            return None
        jar = cookies.SimpleCookie()
        try:
            jar.load(raw_cookie)
        except Exception:
            return None
        morsel = jar.get(SESSION_COOKIE)
        if not morsel:
            return None
        parsed = verify_session(morsel.value)
        if not parsed:
            return None
        uid, _role = parsed
        return self.backend.get_user_by_id(uid)

    def _require_auth(self, roles: tuple[str, ...] | None = None) -> dict | None:
        user = self._current_user()
        if not user:
            self._send_json(401, {"error": "Authentication required."})
            return None
        if roles and user["role"] not in roles:
            self._send_json(403, {"error": "Access denied."})
            return None
        return user

    def _can_access_appointment(self, user: dict, appt_id: int) -> tuple[bool, dict | None]:
        appt = self.backend.get_appointment_dict(appt_id)
        if not appt:
            return False, None
        if user["role"] == "admin":
            return True, appt
        if user["role"] == "patient" and appt["user_id"] == user["id"]:
            return True, appt
        if user["role"] == "doctor":
            doc_id = self.backend.get_doctor_id_for_user(user["id"])
            if doc_id is not None and appt["doctor_id"] == doc_id:
                return True, appt
        return False, appt

    def _serve_static(self, rel_path: str) -> None:
        rel_path = rel_path.lstrip("/") or "index.html"
        safe_path = os.path.normpath(os.path.join(STATIC_DIR, rel_path))
        if not safe_path.startswith(STATIC_DIR) or not os.path.isfile(safe_path):
            # SPA fallback for non-API routes
            safe_path = os.path.join(STATIC_DIR, "index.html")
        mime, _ = mimetypes.guess_type(safe_path)
        with open(safe_path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", (mime or "application/octet-stream") + ("; charset=utf-8" if (mime or "").startswith("text/") or mime == "application/javascript" else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # ---------- Routing ----------
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if not path.startswith("/api/"):
            self._serve_static(path)
            return

        b = self.backend

        if path == "/api/meta":
            self._send_json(200, {
                "slots": SLOTS,
                "max_per_slot": MAX_PER_SLOT,
                "home_collection_fee": HOME_COLLECTION_FEE,
                "normal_ranges": {k: {"unit": v[0], "low": v[1], "high": v[2]} for k, v in NORMAL.items()},
                "health_tips": HEALTH_TIPS,
                "daily_tip": random.choice(HEALTH_TIPS),
                "interest_map": PACKAGE_INTEREST_MAP,
                "faq": [{"q": q, "a": a} for q, a in FAQ_ITEMS],
                "today": str(datetime.date.today()),
                "tomorrow": str(datetime.date.today() + datetime.timedelta(days=1)),
            })
            return

        if path == "/api/me":
            user = self._current_user()
            if not user:
                self._send_json(200, {"user": None})
            else:
                extra = {}
                if user["role"] == "doctor":
                    doc_id = b.get_doctor_id_for_user(user["id"])
                    doc = next((d for d in b.get_doctors() if d["id"] == doc_id), None)
                    extra["doctor"] = doc
                self._send_json(200, {"user": {**user, **extra}})
            return

        if path == "/api/packages":
            self._send_json(200, {"packages": b.get_packages_list()})
            return

        if path == "/api/packages/compare":
            self._send_json(200, b.get_package_comparison())
            return

        if path == "/api/clinics":
            self._send_json(200, {"clinics": b.get_clinics_list()})
            return

        if path == "/api/clinics/compare":
            self._send_json(200, b.get_price_matrix())
            return

        m = re.fullmatch(r"/api/clinics/(\d+)/packages", path)
        if m:
            cid = int(m.group(1))
            self._send_json(200, {"packages": b.get_clinic_packages(cid)})
            return

        if path == "/api/doctors":
            cid = int(qs["clinic_id"][0]) if qs.get("clinic_id", [""])[0].isdigit() else None
            self._send_json(200, {"doctors": b.get_doctors(cid)})
            return

        if path == "/api/slots":
            date = qs.get("date", [""])[0]
            cid_raw = qs.get("clinic_id", [""])[0]
            ign_raw = qs.get("ignore_id", [""])[0]
            clinic_id = int(cid_raw) if cid_raw.isdigit() else None
            ignore_id = int(ign_raw) if ign_raw.isdigit() else 0
            self._send_json(200, {"slots": b.get_slot_availability(date, ignore_id, clinic_id)})
            return

        # Authenticated routes below
        if path == "/api/patient/dashboard":
            user = self._require_auth(("patient",))
            if not user:
                return
            appts = b.list_appointments(user_id=user["id"])
            upcoming = b.get_upcoming(user["id"])
            insights = b.get_health_insights(user["id"])
            self._send_json(200, {
                "tip": random.choice(HEALTH_TIPS),
                "upcoming": upcoming,
                "unread_notifications": b.unread_count(user["id"]),
                "stats": {
                    "total": len(appts),
                    "completed": sum(1 for a in appts if a["status"] == "Completed"),
                    "unpaid": sum(1 for a in appts if a["bill_status"] == "Unpaid"),
                    "health_score": insights["score"]["score"] if insights["score"] else None,
                    "next_date": upcoming[0]["date"] if upcoming else None,
                },
            })
            return

        if path == "/api/patient/profile":
            user = self._require_auth(("patient",))
            if not user:
                return
            self._send_json(200, {"profile": b.get_profile(user["id"])})
            return

        if path == "/api/patient/medical-history":
            user = self._require_auth(("patient",))
            if not user:
                return
            self._send_json(200, b.get_medical_history(user["id"]))
            return

        if path == "/api/patient/notifications":
            user = self._require_auth(("patient",))
            if not user:
                return
            rows = b.get_notifications(user["id"])
            b.mark_notifications_read(user["id"])
            self._send_json(200, {"notifications": rows})
            return

        if path == "/api/patient/wellness":
            user = self._require_auth(("patient",))
            if not user:
                return
            self._send_json(200, b.get_wellness_summary(user["id"]))
            return

        if path == "/api/patient/insights":
            user = self._require_auth(("patient",))
            if not user:
                return
            self._send_json(200, b.get_health_insights(user["id"]))
            return

        if path == "/api/patient/compare-reports":
            user = self._require_auth(("patient",))
            if not user:
                return
            id1 = int(qs["id1"][0]) if qs.get("id1", [""])[0].isdigit() else 0
            id2 = int(qs["id2"][0]) if qs.get("id2", [""])[0].isdigit() else 0
            if not id1 or not id2 or id1 == id2:
                self._send_json(400, {"error": "Choose two different completed appointments."})
                return
            comp = b.compare_reports(user["id"], id1, id2)
            if not comp:
                self._send_json(404, {"error": "Reports not found."})
                return
            self._send_json(200, comp)
            return

        if path == "/api/appointments":
            user = self._require_auth(("patient", "doctor", "admin"))
            if not user:
                return
            status = qs.get("status", ["All"])[0]
            search = qs.get("search", [""])[0]
            if user["role"] == "patient":
                rows = b.list_appointments(user_id=user["id"], status=status, search=search)
            elif user["role"] == "doctor":
                doc_id = b.get_doctor_id_for_user(user["id"])
                rows = b.list_appointments(doctor_id=doc_id, status=status, search=search) if doc_id else []
            else:
                rows = b.list_appointments(status=status, search=search)
            self._send_json(200, {"appointments": rows})
            return

        m = re.fullmatch(r"/api/appointments/(\d+)/report", path)
        if m:
            user = self._require_auth(("patient", "doctor", "admin"))
            if not user:
                return
            appt_id = int(m.group(1))
            ok, appt = self._can_access_appointment(user, appt_id)
            if not appt:
                self._send_json(404, {"error": "Appointment not found."})
                return
            if not ok:
                self._send_json(403, {"error": "Access denied."})
                return
            rep = b.get_report(appt_id)
            if not rep or not rep["items"]:
                self._send_json(404, {"error": "Report is not ready yet."})
                return
            self._send_json(200, rep)
            return

        m = re.fullmatch(r"/api/appointments/(\d+)/patient-history", path)
        if m:
            user = self._require_auth(("doctor", "admin"))
            if not user:
                return
            appt_id = int(m.group(1))
            ok, appt = self._can_access_appointment(user, appt_id)
            if not appt:
                self._send_json(404, {"error": "Appointment not found."})
                return
            if not ok:
                self._send_json(403, {"error": "Access denied."})
                return
            hist = b.get_medical_history(appt["user_id"])
            self._send_json(200, {"patient_name": appt["patient_name"], **hist})
            return

        m = re.fullmatch(r"/api/appointments/(\d+)/qr", path)
        if m:
            user = self._require_auth(("patient", "doctor", "admin"))
            if not user:
                return
            appt_id = int(m.group(1))
            ok, appt = self._can_access_appointment(user, appt_id)
            if not appt:
                self._send_json(404, {"error": "Appointment not found."})
                return
            if not ok:
                self._send_json(403, {"error": "Access denied."})
                return
            png = b.export_qr_png_bytes(appt_id)
            self._send_bytes(200, png, "image/png")
            return

        m = re.fullmatch(r"/api/appointments/(\d+)/export/(report\.pdf|report\.txt|bill\.pdf|bill\.txt|receipt\.txt)", path)
        if m:
            user = self._require_auth(("patient", "doctor", "admin"))
            if not user:
                return
            appt_id = int(m.group(1))
            kind = m.group(2)
            ok, appt = self._can_access_appointment(user, appt_id)
            if not appt:
                self._send_json(404, {"error": "Appointment not found."})
                return
            if not ok:
                self._send_json(403, {"error": "Access denied."})
                return
            if kind == "report.pdf":
                rep = b.get_report(appt_id)
                if not rep or not rep["items"]:
                    self._send_json(404, {"error": "Report is not ready yet."})
                    return
                self._send_bytes(200, b.export_report_pdf_bytes(appt_id), "application/pdf", f"report_{appt_id}.pdf")
            elif kind == "report.txt":
                rep = b.get_report(appt_id)
                if not rep or not rep["items"]:
                    self._send_json(404, {"error": "Report is not ready yet."})
                    return
                self._send_bytes(200, b.export_report_txt_bytes(appt_id), "text/plain; charset=utf-8", f"report_{appt_id}.txt")
            elif kind == "bill.pdf":
                self._send_bytes(200, b.export_bill_pdf_bytes(appt_id), "application/pdf", f"bill_{appt_id}.pdf")
            elif kind == "bill.txt":
                self._send_bytes(200, b.export_bill_txt_bytes(appt_id), "text/plain; charset=utf-8", f"bill_{appt_id}.txt")
            elif kind == "receipt.txt":
                self._send_bytes(200, b.export_receipt_txt_bytes(appt_id), "text/plain; charset=utf-8", f"receipt_{appt_id}.txt")
            return

        # Admin GET routes
        if path == "/api/admin/summary":
            user = self._require_auth(("admin",))
            if not user:
                return
            summary = b.get_admin_summary()
            summary["unread_notifications"] = b.unread_count(user["id"])
            self._send_json(200, summary)
            return

        if path == "/api/admin/notifications":
            user = self._require_auth(("admin",))
            if not user:
                return
            rows = b.get_notifications(user["id"])
            b.mark_notifications_read(user["id"])
            self._send_json(200, {"notifications": rows})
            return

        if path == "/api/admin/patients":
            if not self._require_auth(("admin",)):
                return
            q = qs.get("q", [""])[0]
            self._send_json(200, {"patients": b.search_patients(q)})
            return

        if path == "/api/admin/staff":
            if not self._require_auth(("admin",)):
                return
            self._send_json(200, {"staff": b.get_staff()})
            return

        if path == "/api/admin/inventory":
            if not self._require_auth(("admin",)):
                return
            self._send_json(200, {"inventory": b.get_inventory()})
            return

        if path == "/api/admin/feedback":
            if not self._require_auth(("admin",)):
                return
            self._send_json(200, {"feedback": b.get_feedback_list()})
            return

        if path == "/api/admin/calendar":
            if not self._require_auth(("admin",)):
                return
            month = qs.get("month", [datetime.date.today().strftime("%Y-%m")])[0]
            ok, msg, rows = b.get_calendar_month(month)
            if not ok:
                self._send_json(400, {"error": msg})
                return
            self._send_json(200, {"month": month, "days": rows})
            return

        m = re.fullmatch(r"/api/admin/doctor-appointments/(\d+)", path)
        if m:
            if not self._require_auth(("admin",)):
                return
            doc_id = int(m.group(1))
            self._send_json(200, {"appointments": b.list_appointments(doctor_id=doc_id)})
            return

        if path == "/api/admin/export/appointments.csv":
            if not self._require_auth(("admin",)):
                return
            self._send_bytes(200, b.export_appointments_csv_bytes(), "text/csv; charset=utf-8", "appointments.csv")
            return

        if path == "/api/admin/export/appointments.xlsx":
            if not self._require_auth(("admin",)):
                return
            self._send_bytes(
                200,
                b.export_appointments_xlsx_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "appointments.xlsx",
            )
            return

        if path == "/api/admin/export/backup.db":
            if not self._require_auth(("admin",)):
                return
            fname = f"health_backup_{datetime.date.today()}.db"
            self._send_bytes(200, b.backup_database_bytes(), "application/octet-stream", fname)
            return

        self._send_json(404, {"error": "Endpoint not found."})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_json()
        b = self.backend

        if path == "/api/login":
            user, err = b.secure_login(body.get("username", ""), body.get("password", ""))
            if not user:
                self._send_json(401, {"error": err})
                return
            token = sign_session(user["id"], user["role"])
            extra = {}
            if user["role"] == "doctor":
                doc_id = b.get_doctor_id_for_user(user["id"])
                extra["doctor"] = next((d for d in b.get_doctors() if d["id"] == doc_id), None)
            self._send_json(
                200,
                {"user": {**user, **extra}},
                {"Set-Cookie": f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL}"},
            )
            return

        if path == "/api/logout":
            self._send_json(
                200,
                {"ok": True},
                {"Set-Cookie": f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"},
            )
            return

        if path == "/api/register":
            ok, msg = b.register_user(
                body.get("name", ""),
                body.get("username", ""),
                body.get("password", ""),
                body.get("age", ""),
                body.get("phone", ""),
            )
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        if path == "/api/forgot-password":
            ok, msg = b.reset_password(
                body.get("username", ""),
                body.get("phone", ""),
                body.get("new_password", ""),
                body.get("confirm", ""),
            )
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        if path == "/api/support":
            user = self._current_user()
            subject = (body.get("subject") or "").strip()
            msg_body = (body.get("body") or "").strip()
            if not subject or not msg_body:
                self._send_json(400, {"error": "Enter a subject and message."})
                return
            actor = user["name"] if user else "Guest"
            b.audit(actor, "Support request submitted", f"{subject} | {msg_body[:500]}")
            self._send_json(200, {"ok": True, "message": "Your support message has been submitted."})
            return

        if path == "/api/change-password":
            user = self._require_auth(("patient", "doctor", "admin"))
            if not user:
                return
            ok, msg = b.change_password(
                user["id"],
                body.get("old_password", ""),
                body.get("new_password", ""),
                body.get("confirm", ""),
            )
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        if path == "/api/patient/wellness/water":
            user = self._require_auth(("patient",))
            if not user:
                return
            delta = int(body.get("delta", 0))
            if delta not in (-1, 1):
                self._send_json(400, {"error": "Delta must be 1 or -1."})
                return
            self._send_json(200, b.change_water(user["id"], delta))
            return

        if path == "/api/patient/wellness":
            user = self._require_auth(("patient",))
            if not user:
                return
            ok, msg, summary = b.save_wellness(user["id"], body.get("steps", 0), body.get("sleep", 0))
            if not ok:
                self._send_json(400, {"error": msg})
                return
            self._send_json(200, {"ok": True, "message": msg, "wellness": summary})
            return

        if path == "/api/appointments":
            user = self._require_auth(("patient",))
            if not user:
                return
            cid = body.get("clinic_id")
            cid = int(cid) if cid not in (None, "") else None
            ok, msg, created = b.book_appointment(
                user["id"],
                body.get("package", ""),
                body.get("date", ""),
                body.get("slot", ""),
                body.get("coupon", ""),
                body.get("service_mode", "Clinic"),
                body.get("service_address", ""),
                cid,
            )
            if not ok:
                self._send_json(400, {"error": msg})
                return
            self._send_json(201, {"ok": True, "message": msg, "appointment": created})
            return

        m = re.fullmatch(r"/api/appointments/(\d+)/cancel", path)
        if m:
            user = self._require_auth(("patient", "admin"))
            if not user:
                return
            appt_id = int(m.group(1))
            uid_scope = user["id"] if user["role"] == "patient" else None
            ok, msg = b.cancel_appointment(appt_id, actor=user["role"], user_id=uid_scope)
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/appointments/(\d+)/reschedule", path)
        if m:
            user = self._require_auth(("patient", "admin"))
            if not user:
                return
            appt_id = int(m.group(1))
            uid_scope = user["id"] if user["role"] == "patient" else None
            ok, msg = b.reschedule_appointment(appt_id, body.get("date", ""), body.get("slot", ""), user_id=uid_scope)
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/appointments/(\d+)/pay", path)
        if m:
            user = self._require_auth(("patient",))
            if not user:
                return
            appt_id = int(m.group(1))
            ok, msg = b.patient_payment(user["id"], appt_id, body.get("method", ""), body)
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/appointments/(\d+)/feedback", path)
        if m:
            user = self._require_auth(("patient",))
            if not user:
                return
            appt_id = int(m.group(1))
            ok, msg = b.save_feedback(appt_id, body.get("rating", ""), body.get("comment", ""), user_id=user["id"])
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/appointments/(\d+)/results", path)
        if m:
            user = self._require_auth(("doctor", "admin"))
            if not user:
                return
            appt_id = int(m.group(1))
            doc_id = b.get_doctor_id_for_user(user["id"]) if user["role"] == "doctor" else None
            ok, msg, abnormal = b.save_results(
                appt_id,
                body.get("values") or {},
                body.get("remarks", ""),
                actor=user["role"],
                doctor_id=doc_id,
            )
            if not ok:
                self._send_json(400, {"error": msg})
                return
            self._send_json(200, {"ok": True, "message": msg, "abnormal": abnormal})
            return

        # Admin POST routes
        m = re.fullmatch(r"/api/admin/appointments/(\d+)/status", path)
        if m:
            if not self._require_auth(("admin",)):
                return
            ok, msg = b.update_appointment_status(int(m.group(1)), body.get("status", ""))
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/admin/appointments/(\d+)/assign-staff", path)
        if m:
            if not self._require_auth(("admin",)):
                return
            try:
                sid = int(body.get("staff_id"))
            except (TypeError, ValueError):
                self._send_json(400, {"error": "Select a valid staff member."})
                return
            ok, msg = b.assign_staff(int(m.group(1)), sid)
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/admin/appointments/(\d+)/assign-doctor", path)
        if m:
            if not self._require_auth(("admin",)):
                return
            try:
                did = int(body.get("doctor_id"))
            except (TypeError, ValueError):
                self._send_json(400, {"error": "Select a valid doctor."})
                return
            ok, msg = b.assign_doctor(int(m.group(1)), did)
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/admin/appointments/(\d+)/mark-paid", path)
        if m:
            if not self._require_auth(("admin",)):
                return
            ok, msg = b.mark_paid(int(m.group(1)), body.get("payment_method", ""))
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        if path == "/api/admin/packages":
            if not self._require_auth(("admin",)):
                return
            ok, msg = b.save_package(body.get("name", ""), body.get("price", ""), body.get("tests") or [])
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        if path == "/api/admin/staff":
            if not self._require_auth(("admin",)):
                return
            ok, msg = b.add_staff(
                body.get("name", ""), body.get("role", ""), body.get("phone", ""), body.get("availability", "")
            )
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        if path == "/api/admin/doctors":
            if not self._require_auth(("admin",)):
                return
            cid = body.get("clinic_id")
            cid = int(cid) if cid not in (None, "") and str(cid).isdigit() else None
            ok, msg = b.add_doctor(
                body.get("name", ""),
                body.get("qualification", ""),
                body.get("specialization", ""),
                body.get("phone", ""),
                body.get("availability", ""),
                body.get("consultation_info", ""),
                body.get("username", ""),
                body.get("password", ""),
                cid,
            )
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        if path == "/api/admin/inventory":
            if not self._require_auth(("admin",)):
                return
            ok, msg = b.save_inventory(
                body.get("item", ""), body.get("quantity", 0), body.get("unit", "units"), body.get("minimum", 0)
            )
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        if path == "/api/admin/clinics":
            if not self._require_auth(("admin",)):
                return
            cid = body.get("id")
            cid = int(cid) if cid not in (None, "") else None
            ok, msg = b.save_clinic(
                cid,
                body.get("name", ""),
                body.get("area", ""),
                body.get("address", ""),
                body.get("phone", ""),
                body.get("timings", ""),
            )
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/admin/clinics/(\d+)/price", path)
        if m:
            if not self._require_auth(("admin",)):
                return
            ok, msg = b.set_clinic_price(int(m.group(1)), body.get("package", ""), body.get("price", ""))
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        self._send_json(404, {"error": "Endpoint not found."})

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_json()
        b = self.backend

        if path == "/api/patient/profile":
            user = self._require_auth(("patient",))
            if not user:
                return
            ok, msg = b.update_profile(
                user["id"],
                body.get("name", ""),
                body.get("age", ""),
                body.get("phone", ""),
                body.get("emergency_name", ""),
                body.get("emergency_phone", ""),
            )
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        if path == "/api/patient/medical-history":
            user = self._require_auth(("patient",))
            if not user:
                return
            ok, msg = b.save_medical_history(user["id"], body.get("details", ""))
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        self._send_json(404, {"error": "Endpoint not found."})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        b = self.backend

        if not self._require_auth(("admin",)):
            return

        m = re.fullmatch(r"/api/admin/packages/(.+)", path)
        if m:
            pkg_name = unquote(m.group(1))
            ok, msg = b.delete_package(pkg_name)
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/admin/staff/(\d+)", path)
        if m:
            ok, msg = b.delete_staff(int(m.group(1)))
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/admin/doctors/(\d+)", path)
        if m:
            ok, msg = b.delete_doctor(int(m.group(1)))
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/admin/inventory/(\d+)", path)
        if m:
            ok, msg = b.delete_inventory(int(m.group(1)))
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        m = re.fullmatch(r"/api/admin/clinics/(\d+)/price/(.+)", path)
        if m:
            cid = int(m.group(1))
            pkg_name = unquote(m.group(2))
            ok, msg = b.remove_clinic_price(cid, pkg_name)
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg} if ok else {"error": msg})
            return

        self._send_json(404, {"error": "Endpoint not found."})


def create_server(host: str = "127.0.0.1", port: int = 8000, db_path: str | None = None) -> ThreadingHTTPServer:
    backend = HealthBackend(db_path) if db_path else HealthBackend()

    class BoundHandler(HealthRequestHandler):
        pass

    BoundHandler.backend = backend
    server = ThreadingHTTPServer((host, port), BoundHandler)
    server.backend = backend
    return server


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    srv = create_server(host=host, port=port)
    print(f"Health Check-Up Web Portal running at http://{host}:{port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        srv.backend.close()
        srv.server_close()
