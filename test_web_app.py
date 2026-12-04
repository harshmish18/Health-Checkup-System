"""End-to-end test suite for Health Check-Up System Web Portal."""

import datetime
import http.cookiejar
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
import io

from app import create_server


class Client:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict | bytes, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req) as resp:
                raw = resp.read()
                ct = resp.headers.get("Content-Type", "")
                parsed = json.loads(raw.decode("utf-8")) if "application/json" in ct else raw
                return resp.status, parsed, dict(resp.headers)
        except urllib.error.HTTPError as e:
            with e:
                raw = e.read()
                hdrs = dict(e.headers)
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except Exception:
                parsed = {"raw": raw}
            return e.code, parsed, hdrs


class TestHealthWebApp(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.backend.close()
        self.server.server_close()
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_no_hindi_or_demo_text(self):
        for fname in ["Health_Checkup_System_Pro.py", "backend.py", "app.py", "static/index.html", "static/app.js", "static/styles.css"]:
            with open(fname, encoding="utf-8") as f:
                text = f.read()
            self.assertFalse(any("\u0900" <= ch <= "\u097f" for ch in text), f"Hindi found in {fname}")
            self.assertNotIn("hindi", text.lower(), f"'hindi' found in {fname}")
            if fname in ("backend.py", "app.py", "static/app.js", "static/index.html"):
                self.assertNotIn("demo", text.lower(), f"'demo' found in {fname}")
                self.assertNotIn("prototype", text.lower(), f"'prototype' found in {fname}")
                self.assertNotIn("are results diagnostic", text.lower(), f"'are results diagnostic' found in {fname}")
            if fname == "static/app.js":
                self.assertNotIn("Revenue Trend", text)
                self.assertNotIn("Audit Log", text)

    def test_full_end_to_end_flows(self):
        admin = Client(self.base)
        patient = Client(self.base)
        patient2 = Client(self.base)
        doctor = Client(self.base)

        # 1. Static files & public metadata
        code, html, _ = patient.request("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn(b"Health Check-Up System", html)

        code, meta, _ = patient.request("GET", "/api/meta")
        self.assertEqual(code, 200)
        self.assertIn("slots", meta)

        code, clinics_res, _ = patient.request("GET", "/api/clinics")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(clinics_res["clinics"]), 4)
        clinic_id = clinics_res["clinics"][0]["id"]

        # 2. Register & login patient + forgot password + change password
        code, reg, _ = patient.request("POST", "/api/register", {
            "name": "Alice Patient",
            "username": "alice",
            "password": "password123",
            "age": "28",
            "phone": "9876543210",
        })
        self.assertEqual(code, 200)
        self.assertTrue(reg["ok"])

        code, _, _ = patient2.request("POST", "/api/register", {
            "name": "Bob Patient",
            "username": "bob",
            "password": "password123",
            "age": "35",
            "phone": "9123456780",
        })
        self.assertEqual(code, 200)

        # Forgot password reset
        code, fp, _ = patient.request("POST", "/api/forgot-password", {
            "username": "alice",
            "phone": "9876543210",
            "new_password": "newpassword123",
            "confirm": "newpassword123",
        })
        self.assertEqual(code, 200)

        code, login_res, _ = patient.request("POST", "/api/login", {
            "username": "alice",
            "password": "newpassword123",
        })
        self.assertEqual(code, 200)
        self.assertEqual(login_res["user"]["role"], "patient")

        # Profile & Medical history
        code, prof_upd, _ = patient.request("PUT", "/api/patient/profile", {
            "name": "Alice Patient",
            "age": "29",
            "phone": "9876543210",
            "emergency_name": "Charlie",
            "emergency_phone": "9998887776",
        })
        self.assertEqual(code, 200)

        code, mh_upd, _ = patient.request("PUT", "/api/patient/medical-history", {
            "details": "No known allergies. Vitamin D deficiency in 2025.",
        })
        self.assertEqual(code, 200)

        # Wellness tracker
        code, w1, _ = patient.request("POST", "/api/patient/wellness/water", {"delta": 1})
        self.assertEqual(code, 200)
        self.assertEqual(w1["water"], 1)

        code, w2, _ = patient.request("POST", "/api/patient/wellness", {"steps": 8500, "sleep": 7.5})
        self.assertEqual(code, 200)
        self.assertEqual(w2["wellness"]["steps"], 8500)

        # 3. Book appointment (Home Collection + Coupon HEALTH10)
        tomorrow = str(datetime.date.today() + datetime.timedelta(days=1))
        day_after = str(datetime.date.today() + datetime.timedelta(days=2))

        # Slots endpoint without ignore_id (used by Book Check-Up tab)
        code, slots_res, _ = patient.request("GET", f"/api/slots?date={tomorrow}&clinic_id={clinic_id}")
        self.assertEqual(code, 200)
        self.assertEqual(len(slots_res["slots"]), 7)

        # Clinic-only ECG package should reject Home Collection
        code, bad_book, _ = patient.request("POST", "/api/appointments", {
            "clinic_id": clinic_id,
            "package": "Heart Wellness Plus",
            "date": tomorrow,
            "slot": "09:00 AM",
            "service_mode": "Home Collection",
            "service_address": "12 Park Lane",
        })
        self.assertEqual(code, 400)
        self.assertIn("ECG", bad_book["error"])

        # Valid Home Collection booking
        code, book_res, _ = patient.request("POST", "/api/appointments", {
            "clinic_id": clinic_id,
            "package": "Basic",
            "date": tomorrow,
            "slot": "09:00 AM",
            "coupon": "HEALTH10",
            "service_mode": "Home Collection",
            "service_address": "12 Park Lane, Kolkata",
        })
        self.assertEqual(code, 201)
        appt_id = book_res["appointment"]["id"]

        # Book second appointment and cancel it
        code, book2, _ = patient.request("POST", "/api/appointments", {
            "clinic_id": clinic_id,
            "package": "Thyroid Screening",
            "date": tomorrow,
            "slot": "10:00 AM",
            "service_mode": "Clinic",
        })
        self.assertEqual(code, 201)
        appt2_id = book2["appointment"]["id"]

        # Reschedule & Cancel
        code, rs_res, _ = patient.request("POST", f"/api/appointments/{appt2_id}/reschedule", {
            "date": day_after,
            "slot": "11:00 AM",
        })
        self.assertEqual(code, 200)

        code, can_res, _ = patient.request("POST", f"/api/appointments/{appt2_id}/cancel")
        self.assertEqual(code, 200)

        # Patient 2 cannot access Patient 1's appointment
        patient2.request("POST", "/api/login", {"username": "bob", "password": "password123"})
        code, _, _ = patient2.request("GET", f"/api/appointments/{appt_id}/qr")
        self.assertEqual(code, 403)

        # 4. Admin login & management
        code, adm_login, _ = admin.request("POST", "/api/login", {"username": "admin", "password": "admin123"})
        self.assertEqual(code, 200)
        self.assertEqual(adm_login["user"]["role"], "admin")

        # Add staff, doctor (with login), inventory, package, clinic price
        code, _, _ = admin.request("POST", "/api/admin/staff", {
            "name": "Nurse Priya", "role": "Phlebotomist", "phone": "9000011111", "availability": "9AM-5PM"
        })
        self.assertEqual(code, 200)
        staff_id = admin.request("GET", "/api/admin/staff")[1]["staff"][0]["id"]

        # Verify 8 seeded doctors (2 per clinic) with full details
        code, seeded_docs_res, _ = patient.request("GET", "/api/doctors")
        self.assertEqual(code, 200)
        self.assertEqual(len(seeded_docs_res["doctors"]), 8)
        for cl in clinics_res["clinics"]:
            c_code, c_docs, _ = patient.request("GET", f"/api/doctors?clinic_id={cl['id']}")
            self.assertEqual(c_code, 200)
            self.assertEqual(len(c_docs["doctors"]), 2)
            for d in c_docs["doctors"]:
                self.assertTrue(d["qualification"] and d["specialization"] and d["phone"] and d["availability"] and d["consultation_info"])

        code, _, _ = admin.request("POST", "/api/admin/doctors", {
            "name": "Dr. Sen", "qualification": "MD", "specialization": "Internal Medicine",
            "phone": "9000022222", "availability": "10AM-4PM", "consultation_info": "Room 204",
            "username": "drsen", "password": "doctorpass123", "clinic_id": clinic_id
        })
        self.assertEqual(code, 200)
        all_docs = admin.request("GET", "/api/doctors")[1]["doctors"]
        doc_id = next(d["id"] for d in all_docs if d["name"] == "Dr. Sen")

        code, _, _ = admin.request("POST", "/api/admin/inventory", {
            "item": "Gloves", "quantity": 5, "unit": "boxes", "minimum": 10
        })
        self.assertEqual(code, 200)

        code, _, _ = admin.request("POST", "/api/admin/packages", {
            "name": "Quick Wellness", "price": 799, "tests": ["Hemoglobin", "Blood Sugar"]
        })
        self.assertEqual(code, 200)

        # Confirm, assign staff & doctor
        code, _, _ = admin.request("POST", f"/api/admin/appointments/{appt_id}/status", {"status": "Confirmed"})
        self.assertEqual(code, 200)
        code, _, _ = admin.request("POST", f"/api/admin/appointments/{appt_id}/assign-staff", {"staff_id": staff_id})
        self.assertEqual(code, 200)
        code, _, _ = admin.request("POST", f"/api/admin/appointments/{appt_id}/assign-doctor", {"doctor_id": doc_id})
        self.assertEqual(code, 200)

        # 5. Doctor login & enter results
        code, doc_login, _ = doctor.request("POST", "/api/login", {"username": "drsen", "password": "doctorpass123"})
        self.assertEqual(code, 200)
        self.assertEqual(doc_login["user"]["role"], "doctor")

        code, hist_res, _ = doctor.request("GET", f"/api/appointments/{appt_id}/patient-history")
        self.assertEqual(code, 200)
        self.assertIn("Vitamin D", hist_res["details"])

        code, res_save, _ = doctor.request("POST", f"/api/appointments/{appt_id}/results", {
            "values": {"Hemoglobin": 14.2, "Blood Sugar": 118, "Cholesterol": 180},
            "remarks": "Slightly elevated fasting sugar; retest in 3 months.",
        })
        self.assertEqual(code, 200)
        self.assertEqual(res_save["abnormal"], ["Blood Sugar"])

        # 6. Patient pays (UPI requires valid upi_id; Card requires card details), gives feedback, checks insights & exports
        code, bad_pay, _ = patient.request("POST", f"/api/appointments/{appt_id}/pay", {"method": "UPI", "upi_id": "invalid"})
        self.assertEqual(code, 400)
        code, pay_res, _ = patient.request("POST", f"/api/appointments/{appt_id}/pay", {"method": "UPI", "upi_id": "alice@okaxis"})
        self.assertEqual(code, 200)

        # Book another appointment to verify Card payment validation & success
        code, book_card, _ = patient.request("POST", "/api/appointments", {
            "clinic_id": clinic_id,
            "package": "Thyroid Screening",
            "date": day_after,
            "slot": "02:00 PM",
            "service_mode": "Clinic",
        })
        self.assertEqual(code, 201)
        card_appt_id = book_card["appointment"]["id"]
        code, bad_card, _ = patient.request("POST", f"/api/appointments/{card_appt_id}/pay", {"method": "Card", "card_number": "1234"})
        self.assertEqual(code, 400)
        code, ok_card, _ = patient.request("POST", f"/api/appointments/{card_appt_id}/pay", {
            "method": "Card",
            "card_holder": "Alice Patient",
            "card_number": "4111 1111 1111 1111",
            "card_expiry": "12/28",
            "card_cvv": "123",
        })
        self.assertEqual(code, 200)
        self.assertIn("Card payment recorded", ok_card["message"])

        code, fb_res, _ = patient.request("POST", f"/api/appointments/{appt_id}/feedback", {
            "rating": 5, "comment": "Smooth home collection and fast report!"
        })
        self.assertEqual(code, 200)

        code, ins, _ = patient.request("GET", "/api/patient/insights")
        self.assertEqual(code, 200)
        self.assertEqual(ins["score"]["score"], 67)

        # Exports (PDF, TXT, QR, CSV, XLSX, DB backup)
        for url, marker in [
            (f"/api/appointments/{appt_id}/export/report.pdf", b"%PDF"),
            (f"/api/appointments/{appt_id}/export/report.txt", b"HEALTH CHECK-UP REPORT"),
            (f"/api/appointments/{appt_id}/export/bill.pdf", b"%PDF"),
            (f"/api/appointments/{appt_id}/export/bill.txt", b"HEALTH CHECK-UP INVOICE"),
            (f"/api/appointments/{appt_id}/export/receipt.txt", b"PAYMENT RECEIPT"),
            (f"/api/appointments/{appt_id}/qr", b"\x89PNG"),
        ]:
            c, blob, _ = patient.request("GET", url)
            self.assertEqual(c, 200, f"Failed {url}")
            self.assertIn(marker, blob, f"Missing marker for {url}")

        # Package & Clinic comparison, notifications, support, change password
        c, pcmp, _ = patient.request("GET", "/api/packages/compare")
        self.assertEqual(c, 200)
        self.assertGreaterEqual(len(pcmp["packages"]), 14)

        c, ccmp, _ = patient.request("GET", "/api/clinics/compare")
        self.assertEqual(c, 200)
        self.assertGreaterEqual(len(ccmp["clinics"]), 4)

        c, notifs, _ = patient.request("GET", "/api/patient/notifications")
        self.assertEqual(c, 200)
        self.assertGreaterEqual(len(notifs["notifications"]), 1)
        p_msgs = [n["message"] for n in notifs["notifications"]]
        self.assertIn(f"Payment done for appointment #{appt_id} by UPI.", p_msgs)
        self.assertIn(f"Payment done for appointment #{card_appt_id} by Card.", p_msgs)
        self.assertFalse(any("payment received" in m.lower() for m in p_msgs))

        c, adm_notifs, _ = admin.request("GET", "/api/admin/notifications")
        self.assertEqual(c, 200)
        a_msgs = [n["message"] for n in adm_notifs["notifications"]]
        self.assertTrue(any(f"Payment received for appointment #{appt_id}" in m and "UPI" in m for m in a_msgs))
        self.assertTrue(any(f"Payment received for appointment #{card_appt_id}" in m and "Card" in m for m in a_msgs))

        c, sup, _ = patient.request("POST", "/api/support", {"subject": "Test", "body": "Working great"})
        self.assertEqual(c, 200)

        c, cp, _ = patient.request("POST", "/api/change-password", {
            "old_password": "newpassword123",
            "new_password": "alicepass456",
            "confirm": "alicepass456",
        })
        self.assertEqual(c, 200)

        c, csv_bytes, _ = admin.request("GET", "/api/admin/export/appointments.csv")
        self.assertEqual(c, 200)
        self.assertIn(b"Alice Patient", csv_bytes)

        c, xlsx_bytes, _ = admin.request("GET", "/api/admin/export/appointments.xlsx")
        self.assertEqual(c, 200)
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes), "r") as zf:
            self.assertIn("xl/worksheets/sheet1.xml", zf.namelist())

        c, db_bytes, _ = admin.request("GET", "/api/admin/export/backup.db")
        self.assertEqual(c, 200)
        self.assertTrue(db_bytes.startswith(b"SQLite format 3"))

        # Admin summary, calendar, clinic pricing, audit, feedback, deletes
        c, summary, _ = admin.request("GET", "/api/admin/summary")
        self.assertEqual(c, 200)
        self.assertEqual(summary["completed"], 1)

        c, cal, _ = admin.request("GET", f"/api/admin/calendar?month={tomorrow[:7]}")
        self.assertEqual(c, 200)
        self.assertGreaterEqual(len(cal["days"]), 1)

        c, _, _ = admin.request("POST", f"/api/admin/clinics/{clinic_id}/price", {"package": "Basic", "price": 1050})
        self.assertEqual(c, 200)
        c, _, _ = admin.request("DELETE", f"/api/admin/clinics/{clinic_id}/price/Quick%20Wellness")
        self.assertEqual(c, 200)
        c, _, _ = admin.request("DELETE", "/api/admin/packages/Quick%20Wellness")
        self.assertEqual(c, 200)
        c, fb_list, _ = admin.request("GET", "/api/admin/feedback")
        self.assertEqual(c, 200)
        self.assertEqual(len(fb_list["feedback"]), 1)
        c, audit_list, _ = admin.request("GET", "/api/admin/audit")
        self.assertEqual(c, 404)
        c, pat_list, _ = admin.request("GET", "/api/admin/patients?q=Alice")
        self.assertEqual(c, 200)
        self.assertEqual(len(pat_list["patients"]), 1)
        c, doc_appts, _ = admin.request("GET", f"/api/admin/doctor-appointments/{doc_id}")
        self.assertEqual(c, 200)
        self.assertEqual(len(doc_appts["appointments"]), 1)

        inv_id = admin.request("GET", "/api/admin/inventory")[1]["inventory"][0]["id"]
        self.assertEqual(admin.request("DELETE", f"/api/admin/inventory/{inv_id}")[0], 200)
        self.assertEqual(admin.request("DELETE", f"/api/admin/staff/{staff_id}")[0], 200)
        self.assertEqual(admin.request("DELETE", f"/api/admin/doctors/{doc_id}")[0], 200)

        # Unified login works for seeded doctor accounts without a separate endpoint
        seeded_doc = Client(self.base)
        c, doc_res, _ = seeded_doc.request("POST", "/api/login", {
            "username": "dr.anirban", "password": "doctor123",
        })
        self.assertEqual(c, 200, doc_res)
        self.assertEqual(doc_res["user"]["role"], "doctor")


if __name__ == "__main__":
    unittest.main(verbosity=2)
