"""Thread-safe backend & export module for the Health Check-Up System Web Portal.

Shares the exact SQLite schema (`health_v2.db`) and business logic with
`Health_Checkup_System_Pro.py`, with thread synchronization, strict ownership
checks for web endpoints, and in-memory export helpers (PDF, TXT, CSV, XLSX,
QR PNG, SQLite backup).
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import hmac
import io
import os
import re
import sqlite3
import tempfile
import threading
import zipfile
from xml.sax.saxutils import escape as xml_escape

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "health_v2.db")

SLOTS = ["09:00 AM", "10:00 AM", "11:00 AM", "12:00 PM", "02:00 PM", "03:00 PM", "04:00 PM"]
MAX_PER_SLOT = 3
HOME_COLLECTION_FEE = 350

# test name -> (unit, low, high)
NORMAL = {
    "Hemoglobin": ("g/dL", 12, 17),
    "Blood Sugar": ("mg/dL", 70, 100),
    "Cholesterol": ("mg/dL", 0, 200),
    "Triglycerides": ("mg/dL", 0, 150),
    "Blood Pressure": ("mmHg", 90, 120),
    "HbA1c": ("%", 4, 5.6),
    "Creatinine": ("mg/dL", 0.6, 1.3),
    "TSH": ("mIU/L", 0.4, 4.0),
    "Vitamin D": ("ng/mL", 20, 50),
    "ALT": ("U/L", 7, 56),
    "AST": ("U/L", 10, 40),
    "Uric Acid": ("mg/dL", 2.5, 7.0),
    "Calcium": ("mg/dL", 8.5, 10.5),
    "ECG": ("score", 0, 1),
}

HOME_COLLECTION_TESTS = set(NORMAL) - {"ECG"}
CLINIC_ONLY_TESTS = set(NORMAL) - HOME_COLLECTION_TESTS

DEFAULT_PACKAGES = [
    ("Basic", 999, "Hemoglobin,Blood Sugar,Cholesterol"),
    ("Cardiac", 2499, "Cholesterol,Triglycerides,Blood Pressure"),
    ("Diabetes", 1799, "Blood Sugar,HbA1c,Creatinine"),
    ("Senior Citizen", 2999, "Hemoglobin,Blood Sugar,Cholesterol,Blood Pressure,Creatinine"),
    ("Full Body", 3999, ",".join(NORMAL)),
    ("Thyroid Screening", 1299, "TSH"),
    ("Liver Health Screening", 1699, "ALT,AST"),
    ("Kidney Health Screening", 1599, "Creatinine,Uric Acid"),
    ("Vitamin Screening", 1499, "Vitamin D,Calcium"),
    ("Respiratory Wellness", 1899, "Hemoglobin,Blood Pressure"),
    ("Heart Wellness Plus", 2999, "Cholesterol,Triglycerides,Blood Pressure,ECG"),
    ("Women's Wellness", 2499, "Hemoglobin,TSH,Vitamin D,Calcium"),
    ("Metabolic Screening", 2199, "Blood Sugar,HbA1c,Cholesterol,Creatinine"),
    ("Liver-Kidney Combo", 2799, "ALT,AST,Creatinine,Uric Acid"),
]

HEALTH_TIPS = [
    "Drink at least 2-3 litres of water every day.",
    "Walk for 30 minutes daily to keep your heart healthy.",
    "Sleep 7-8 hours every night.",
    "Eat more fruits, vegetables and fibre.",
    "Do a full body check-up once a year.",
    "Reduce sugar and salt in your daily diet.",
]

PACKAGE_INTEREST_MAP = {
    "General check-up": "Basic",
    "Heart health": "Heart Wellness Plus",
    "Diabetes screening": "Diabetes",
    "Senior citizen": "Senior Citizen",
    "Comprehensive": "Full Body",
    "Thyroid screening": "Thyroid Screening",
    "Liver screening": "Liver Health Screening",
    "Kidney screening": "Kidney Health Screening",
    "Vitamin screening": "Vitamin Screening",
    "Respiratory screening": "Respiratory Wellness",
    "Women's wellness": "Women's Wellness",
    "Metabolic screening": "Metabolic Screening",
    "Liver-Kidney combo": "Liver-Kidney Combo",
}

FAQ_ITEMS = [
    ("How do I book?", "Choose a clinic, package, service mode, date and available time slot, then click Book Appointment."),
    ("Can I reschedule?", "Select a Booked or Confirmed appointment and use Reschedule to choose a new date and time slot."),
    ("Can I cancel?", "Booked or Confirmed appointments can be cancelled from My Appointments."),
    ("When is my report ready?", "The report appears once the admin or assigned doctor enters results after confirmation."),
    ("How do I get my bill?", "Your appointment list shows bill status. Use Pay Now or download your PDF/TXT invoice."),
    ("What is Home Sample Collection?", "Eligible blood-test packages can be collected at your home address for an additional Rs. 350 fee. ECG requires a clinic visit."),
]

WATER_GOAL = 8
STEP_GOAL = 8000
SLEEP_GOAL = 7

ADVICE = {
    ("Hemoglobin", "Low"): "Add iron-rich foods (spinach, lentils, dates, jaggery) with a source of vitamin C.",
    ("Hemoglobin", "High"): "Drink plenty of water and review the value with your doctor.",
    ("Blood Sugar", "High"): "Cut down sweets and sugary drinks; a 20-30 minute walk after meals helps.",
    ("Blood Sugar", "Low"): "Do not skip meals and keep a healthy snack with you.",
    ("Cholesterol", "High"): "Reduce fried and oily food; add oats, nuts and a daily walk.",
    ("Triglycerides", "High"): "Limit sugar, white bread and alcohol; exercise regularly.",
    ("Blood Pressure", "High"): "Reduce salt, manage stress and sleep well.",
    ("Blood Pressure", "Low"): "Drink enough fluids and stand up slowly from sitting.",
    ("HbA1c", "High"): "Keep regular meal timings, limit sugar and follow up with your doctor.",
    ("Creatinine", "High"): "Drink enough water and avoid painkillers unless a doctor advises them.",
    ("TSH", "High"): "A thyroid follow-up with your doctor is a good idea.",
    ("TSH", "Low"): "A thyroid follow-up with your doctor is a good idea.",
    ("Vitamin D", "Low"): "Get 15-20 minutes of morning sunlight and add milk, eggs or fortified foods.",
    ("ALT", "High"): "Avoid alcohol and heavy oily meals; review with your doctor.",
    ("AST", "High"): "Avoid alcohol and heavy oily meals; review with your doctor.",
    ("Uric Acid", "High"): "Drink more water and cut down red meat and sugary drinks.",
    ("Calcium", "Low"): "Add milk, curd, ragi or leafy greens to your meals.",
}

CLINIC_SEED = [
    ("CityCare Diagnostics", "Salt Lake", "Block DD, Sector 1, Salt Lake City, Kolkata - 700064",
     "9000000001", "Mon-Sat  7:00 AM - 7:00 PM", 4.5, 1.00, []),
    ("MedLife Path Lab", "Park Street", "27 Park Street, Kolkata - 700016",
     "9000000002", "Mon-Sun  6:30 AM - 8:00 PM", 4.3, 1.12, ["Respiratory Wellness"]),
    ("Wellness Hub Clinic", "Gariahat", "142 Gariahat Road, Ballygunge, Kolkata - 700019",
     "9000000003", "Mon-Sat  7:30 AM - 6:30 PM", 4.1, 0.90, ["Heart Wellness Plus", "Respiratory Wellness"]),
    ("Apex Health Centre", "New Town", "Action Area I, Rajarhat, New Town, Kolkata - 700156",
     "9000000004", "Mon-Sun  7:00 AM - 9:00 PM", 4.6, 1.05, ["Vitamin Screening"]),
]

# 8 seed doctors: 2 per clinic
DOCTOR_SEED = [
    ("Dr. Anirban Chatterjee", "MBBS, MD (Internal Medicine)", "General & Preventive Medicine",
     "9830101001", "Mon-Sat  9:00 AM - 2:00 PM",
     "14 years experience. Room 101, Ground Floor. Handles routine annual health check-ups, metabolic screening, and lifestyle guidance.",
     "CityCare Diagnostics"),
    ("Dr. Rituparna Sen", "MBBS, DM (Cardiology)", "Cardiology",
     "9830101002", "Mon-Fri  2:00 PM - 6:30 PM",
     "11 years experience. Cardiac Wing Room 104. Specializes in ECG evaluation, lipid profile review, and hypertension management.",
     "CityCare Diagnostics"),
    ("Dr. Subhajit Banerjee", "MBBS, MD (Endocrinology)", "Diabetology & Thyroid Care",
     "9830102001", "Mon-Sat  8:30 AM - 1:30 PM",
     "12 years experience. Suite 202. Focuses on HbA1c trends, blood sugar management, and thyroid (TSH) disorders.",
     "MedLife Path Lab"),
    ("Dr. Meenakshi Iyer", "MBBS, DGO (Obstetrics & Gynaecology)", "Women's Health & Wellness",
     "9830102002", "Tue-Sun  11:00 AM - 5:00 PM",
     "10 years experience. Room 205. Covers women's preventive screening, hemoglobin, vitamin D, and calcium profiles.",
     "MedLife Path Lab"),
    ("Dr. Debashish Roy", "MBBS, MD (Gastroenterology)", "Liver & Digestive Health",
     "9830103001", "Mon-Sat  10:00 AM - 3:00 PM",
     "15 years experience. Consultation Room 3. Reviews ALT/AST liver function panels and nutritional wellness.",
     "Wellness Hub Clinic"),
    ("Dr. Nandini Mukherjee", "MBBS, MD (Geriatric Medicine)", "Senior Care & General Medicine",
     "9830103002", "Mon-Sat  3:00 PM - 6:30 PM",
     "13 years experience. Ground Floor Room 1. Dedicated to senior citizen comprehensive panels and chronic care review.",
     "Wellness Hub Clinic"),
    ("Dr. Vikramaditya Bose", "MBBS, DM (Nephrology)", "Kidney & Metabolic Health",
     "9830104001", "Mon-Sat  9:30 AM - 2:30 PM",
     "12 years experience. Tower A Room 301. Evaluates creatinine, uric acid, and renal-metabolic health.",
     "Apex Health Centre"),
    ("Dr. Shalini Dasgupta", "MBBS, MD (Pulmonology)", "Respiratory & General Wellness",
     "9830104002", "Wed-Sun  1:00 PM - 7:00 PM",
     "9 years experience. Tower B Room 108. Focuses on respiratory wellness, allergy history, and preventive check-ups.",
     "Apex Health Centre"),
]

DOCTOR_DEFAULT_LOGINS = {
    "Dr. Anirban Chatterjee": "dr.anirban",
    "Dr. Rituparna Sen": "dr.rituparna",
    "Dr. Subhajit Banerjee": "dr.subhajit",
    "Dr. Meenakshi Iyer": "dr.meenakshi",
    "Dr. Debashish Roy": "dr.debashish",
    "Dr. Nandini Mukherjee": "dr.nandini",
    "Dr. Vikramaditya Bose": "dr.vikramaditya",
    "Dr. Shalini Dasgupta": "dr.shalini",
}

LOGIN_LIMIT = 5
LOCK_MINUTES = 2


class HealthBackend:
    """Thread-safe SQLite backend and business logic for the Health Check-Up System."""

    def __init__(self, db_path: str = DB_FILE):
        self.db_path = db_path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=15.0)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=OFF")
        self.cur = self.conn.cursor()
        self.failed_logins: dict[str, tuple[int, datetime.datetime | None]] = {}
        self.init_db()

    def close(self) -> None:
        with self.lock:
            self.conn.commit()
            self.conn.close()

    # ---------- Password hashing ----------
    @staticmethod
    def hash_password(password: str) -> str:
        salt = os.urandom(16).hex()
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()
        return f"pbkdf2${salt}${digest}"

    @staticmethod
    def verify_password(stored: str, password: str) -> bool:
        if not stored:
            return False
        if stored.startswith("pbkdf2$"):
            try:
                _, salt, digest = stored.split("$", 2)
                candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()
                return hmac.compare_digest(candidate, digest)
            except Exception:
                return False
        return hmac.compare_digest(stored, hashlib.sha256(password.encode()).hexdigest())

    # ---------- Initialization & Migrations ----------
    def init_db(self) -> None:
        with self.lock:
            cur = self.cur
            cur.execute("""CREATE TABLE IF NOT EXISTS users(
                           id INTEGER PRIMARY KEY AUTOINCREMENT,
                           name TEXT, username TEXT UNIQUE, password TEXT,
                           role TEXT, age INTEGER, phone TEXT)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS packages(
                           id INTEGER PRIMARY KEY AUTOINCREMENT,
                           name TEXT UNIQUE, price REAL, tests TEXT)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS appointments(
                           id INTEGER PRIMARY KEY AUTOINCREMENT,
                           user_id INTEGER, package TEXT, date TEXT, slot TEXT,
                           status TEXT DEFAULT 'Booked', amount REAL, paid INTEGER DEFAULT 0,
                           remarks TEXT, rating INTEGER, feedback TEXT, payment_method TEXT,
                           discount_code TEXT, discount_amount REAL DEFAULT 0, staff_id INTEGER,
                           service_mode TEXT DEFAULT 'Clinic', service_address TEXT,
                           home_collection_fee REAL DEFAULT 0)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS reports(
                           id INTEGER PRIMARY KEY AUTOINCREMENT,
                           appointment_id INTEGER, test_name TEXT, value REAL, result TEXT)""")
            cur.execute("SELECT * FROM users WHERE role='admin'")
            if cur.fetchone() is None:
                cur.execute(
                    "INSERT INTO users(name,username,password,role) VALUES(?,?,?,?)",
                    ("Administrator", "admin", self.hash_password("admin123"), "admin"),
                )
            cur.execute("SELECT COUNT(*) FROM packages")
            if cur.fetchone()[0] == 0:
                cur.executemany("INSERT INTO packages(name,price,tests) VALUES(?,?,?)", DEFAULT_PACKAGES)

            cur.execute("""CREATE TABLE IF NOT EXISTS staff(
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, role TEXT, phone TEXT, availability TEXT)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS inventory(
                id INTEGER PRIMARY KEY AUTOINCREMENT, item TEXT UNIQUE, quantity INTEGER, unit TEXT, minimum INTEGER)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS audit_logs(
                id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT, actor TEXT, action TEXT, details TEXT)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS emergency_contacts(
                user_id INTEGER PRIMARY KEY, contact_name TEXT, contact_phone TEXT)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS doctors(
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, qualification TEXT,
                specialization TEXT, phone TEXT, availability TEXT, consultation_info TEXT, user_id INTEGER, clinic_id INTEGER)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS medical_history(
                user_id INTEGER PRIMARY KEY, details TEXT DEFAULT '', updated_at TEXT)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS wellness_log(
                user_id INTEGER, date TEXT, water INTEGER DEFAULT 0,
                steps INTEGER DEFAULT 0, sleep REAL DEFAULT 0,
                PRIMARY KEY(user_id, date))""")
            cur.execute("""CREATE TABLE IF NOT EXISTS notifications(
                id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
                message TEXT, created_at TEXT, is_read INTEGER DEFAULT 0)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS clinics(
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, area TEXT, address TEXT,
                phone TEXT, timings TEXT, rating REAL DEFAULT 0)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS clinic_prices(
                clinic_id INTEGER, package TEXT, price REAL, PRIMARY KEY(clinic_id, package))""")

            for table, column, definition in [
                ("appointments", "token", "TEXT"),
                ("users", "preferred_language", "TEXT DEFAULT 'English'"),
                ("appointments", "payment_method", "TEXT"),
                ("appointments", "discount_code", "TEXT"),
                ("appointments", "discount_amount", "REAL DEFAULT 0"),
                ("appointments", "staff_id", "INTEGER"),
                ("appointments", "doctor_id", "INTEGER"),
                ("doctors", "user_id", "INTEGER"),
                ("doctors", "clinic_id", "INTEGER"),
                ("appointments", "service_mode", "TEXT DEFAULT 'Clinic'"),
                ("appointments", "service_address", "TEXT"),
                ("appointments", "home_collection_fee", "REAL DEFAULT 0"),
                ("appointments", "clinic_id", "INTEGER"),
            ]:
                cur.execute(f"PRAGMA table_info({table})")
                existing = [row[1] for row in cur.fetchall()]
                if column not in existing:
                    cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

            cur.execute("SELECT COUNT(*) FROM clinics")
            if cur.fetchone()[0] == 0:
                for name, area, address, phone, timings, rating, factor, skip in CLINIC_SEED:
                    cur.execute(
                        "INSERT INTO clinics(name,area,address,phone,timings,rating) VALUES(?,?,?,?,?,?)",
                        (name, area, address, phone, timings, rating),
                    )
                    clinic_id = cur.lastrowid
                    for package_name, base_price, _tests in self.get_packages():
                        if package_name in skip:
                            continue
                        price = max(99, round(base_price * factor / 50) * 50 - 1)
                        cur.execute(
                            "INSERT OR IGNORE INTO clinic_prices(clinic_id,package,price) VALUES(?,?,?)",
                            (clinic_id, package_name, price),
                        )

            cur.execute("SELECT COUNT(*) FROM doctors")
            if cur.fetchone()[0] == 0:
                cur.execute("SELECT id, name FROM clinics")
                clinic_map = {cname: cid for cid, cname in cur.fetchall()}
                for name, qual, spec, phone, avail, info, cname in DOCTOR_SEED:
                    cur.execute(
                        """INSERT INTO doctors(name,qualification,specialization,phone,availability,consultation_info,user_id,clinic_id)
                           VALUES(?,?,?,?,?,?,?,?)""",
                        (name, qual, spec, phone, avail, info, None, clinic_map.get(cname)),
                    )

            # Ensure seeded clinic doctors have active doctor login accounts
            cur.execute("SELECT id, name, phone FROM doctors WHERE user_id IS NULL")
            for did, dname, dphone in cur.fetchall():
                uname = DOCTOR_DEFAULT_LOGINS.get(dname)
                if not uname:
                    continue
                cur.execute("SELECT id FROM users WHERE username=?", (uname,))
                existing_user = cur.fetchone()
                if existing_user:
                    uid = existing_user[0]
                else:
                    cur.execute(
                        "INSERT INTO users(name,username,password,role,phone) VALUES(?,?,?,?,?)",
                        (dname, uname, self.hash_password("doctor123"), "doctor", dphone or ""),
                    )
                    uid = cur.lastrowid
                cur.execute("UPDATE doctors SET user_id=? WHERE id=?", (uid, did))
            self.conn.commit()

    # ---------- Audit & Notifications ----------
    def audit(self, actor: str, action: str, details: str = "") -> None:
        with self.lock:
            self.cur.execute(
                "INSERT INTO audit_logs(timestamp,actor,action,details) VALUES(?,?,?,?)",
                (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f"), actor, action, details),
            )
            self.conn.commit()

    def get_audit_logs(self) -> list[dict]:
        with self.lock:
            self.cur.execute("SELECT timestamp,actor,action,details FROM audit_logs ORDER BY id DESC LIMIT 300")
            return [
                {"timestamp": r[0], "actor": r[1], "action": r[2], "details": r[3] or ""}
                for r in self.cur.fetchall()
            ]

    def notify(self, user_id: int, message: str) -> None:
        with self.lock:
            self.cur.execute(
                "INSERT INTO notifications(user_id,message,created_at) VALUES(?,?,?)",
                (user_id, message, datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
            )
            self.conn.commit()

    def notify_for_appointment(self, appt_id: int, message: str) -> None:
        with self.lock:
            self.cur.execute("SELECT user_id FROM appointments WHERE id=?", (appt_id,))
            row = self.cur.fetchone()
            if row:
                self.notify(row[0], message)

    def notify_admins(self, message: str) -> None:
        with self.lock:
            self.cur.execute("SELECT id FROM users WHERE role='admin'")
            admin_ids = [r[0] for r in self.cur.fetchall()]
            for aid in admin_ids:
                self.notify(aid, message)

    def unread_count(self, user_id: int) -> int:
        with self.lock:
            self.cur.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0", (user_id,))
            return self.cur.fetchone()[0]

    def get_notifications(self, user_id: int) -> list[dict]:
        with self.lock:
            self.cur.execute(
                """SELECT id, created_at, message, CASE WHEN is_read=0 THEN 'NEW' ELSE 'Read' END
                   FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 100""",
                (user_id,),
            )
            return [
                {"id": r[0], "created_at": r[1], "message": r[2], "state": r[3]}
                for r in self.cur.fetchall()
            ]

    def mark_notifications_read(self, user_id: int) -> None:
        with self.lock:
            self.cur.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user_id,))
            self.conn.commit()

    # ---------- Auth & Users ----------
    def register_user(self, name: str, username: str, password: str, age: str | int, phone: str) -> tuple[bool, str]:
        name = (name or "").strip()
        username = (username or "").strip()
        age_str = str(age or "").strip()
        phone = (phone or "").strip()
        if not name or not username or not password:
            return False, "Please fill all the fields."
        if len(password) < 8:
            return False, "Password must be at least 8 characters."
        if not age_str.isdigit() or not 0 < int(age_str) < 120:
            return False, "Enter a valid age."
        if len(phone) != 10 or not phone.isdigit():
            return False, "Phone number must be 10 digits."
        with self.lock:
            try:
                self.cur.execute(
                    "INSERT INTO users(name,username,password,role,age,phone) VALUES(?,?,?,?,?,?)",
                    (name, username, self.hash_password(password), "patient", int(age_str), phone),
                )
                self.conn.commit()
                self.audit(username, "Patient registered", name)
                return True, "Registration successful."
            except sqlite3.IntegrityError:
                return False, "Username already exists."

    def login_user(self, username: str, password: str) -> tuple[int, str, str] | None:
        with self.lock:
            self.cur.execute("SELECT id, name, role, password FROM users WHERE username=?", (username,))
            row = self.cur.fetchone()
            if not row or not self.verify_password(row[3], password):
                return None
            if row[2] == "disabled":
                return None
            if not row[3].startswith("pbkdf2$"):
                self.cur.execute("UPDATE users SET password=? WHERE id=?", (self.hash_password(password), row[0]))
                self.conn.commit()
            return row[0], row[1], row[2]

    def secure_login(self, username: str, password: str) -> tuple[dict | None, str]:
        with self.lock:
            key = (username or "").strip().lower()
            if not key or not password:
                return None, "Enter both username and password."
            count, until = self.failed_logins.get(key, (0, None))
            now = datetime.datetime.now()
            if until and now < until:
                minutes = int((until - now).total_seconds() // 60) + 1
                return None, f"Too many wrong attempts. Try again in {minutes} minute(s)."
            user = self.login_user((username or "").strip(), password)
            if user is None:
                count += 1
                if count >= LOGIN_LIMIT:
                    self.failed_logins[key] = (0, now + datetime.timedelta(minutes=LOCK_MINUTES))
                    self.audit(key, "Login temporarily locked", f"{LOGIN_LIMIT} wrong passwords")
                    return None, f"Too many wrong attempts. Login locked for {LOCK_MINUTES} minutes."
                self.failed_logins[key] = (count, None)
                return None, f"Wrong username or password. {LOGIN_LIMIT - count} attempt(s) left."
            self.failed_logins.pop(key, None)
            uid, name, role = user
            if role == "doctor" and self.get_doctor_id_for_user(uid) is None:
                return None, "This account is not linked to a doctor profile."
            return {"id": uid, "name": name, "role": role, "username": username.strip()}, ""

    def reset_password(self, username: str, phone: str, new_password: str, confirm: str) -> tuple[bool, str]:
        with self.lock:
            self.cur.execute(
                "SELECT id FROM users WHERE username=? AND phone=? AND role='patient'",
                ((username or "").strip(), (phone or "").strip()),
            )
            row = self.cur.fetchone()
            if not row:
                return False, "Username and registered phone number do not match."
            if len(new_password or "") < 8:
                return False, "Password must be at least 8 characters."
            if new_password != confirm:
                return False, "Passwords do not match."
            self.cur.execute("UPDATE users SET password=? WHERE id=?", (self.hash_password(new_password), row[0]))
            self.conn.commit()
            self.audit(username.strip(), "Password reset", "Patient self-service reset")
            return True, "Password reset successfully."

    def change_password(self, user_id: int, old: str, new: str, confirm: str) -> tuple[bool, str]:
        with self.lock:
            self.cur.execute("SELECT password FROM users WHERE id=?", (user_id,))
            row = self.cur.fetchone()
            if row is None or not self.verify_password(row[0], old or ""):
                return False, "Old password is wrong."
            if len(new or "") < 8:
                return False, "New password must be at least 8 characters."
            if new != confirm:
                return False, "New password and confirm password do not match."
            self.cur.execute("UPDATE users SET password=? WHERE id=?", (self.hash_password(new), user_id))
            self.conn.commit()
            self.audit(str(user_id), "Password changed")
            return True, "Password changed successfully."

    def get_user_by_id(self, user_id: int) -> dict | None:
        with self.lock:
            self.cur.execute("SELECT id, name, username, role FROM users WHERE id=?", (user_id,))
            row = self.cur.fetchone()
            if not row or row[3] == "disabled":
                return None
            return {"id": row[0], "name": row[1], "username": row[2], "role": row[3]}

    def search_patients(self, text: str = "") -> list[dict]:
        q = (text or "").strip()
        with self.lock:
            self.cur.execute(
                """SELECT id, name, username, age, phone FROM users
                   WHERE role='patient' AND (name LIKE ? OR username LIKE ? OR phone LIKE ? OR CAST(id AS TEXT) LIKE ?)
                   ORDER BY id DESC""",
                (f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%"),
            )
            return [
                {"id": r[0], "name": r[1], "username": r[2], "age": r[3], "phone": r[4]}
                for r in self.cur.fetchall()
            ]

    def get_profile(self, user_id: int) -> dict | None:
        with self.lock:
            self.cur.execute("SELECT name,username,age,phone FROM users WHERE id=?", (user_id,))
            row = self.cur.fetchone()
            if not row:
                return None
            ec = self.get_emergency_contact(user_id)
            return {
                "name": row[0] or "",
                "username": row[1] or "",
                "age": row[2] if row[2] is not None else "",
                "phone": row[3] or "",
                "emergency_name": ec[0],
                "emergency_phone": ec[1],
            }

    def update_profile(
        self, user_id: int, name: str, age: str | int, phone: str, emergency_name: str = "", emergency_phone: str = ""
    ) -> tuple[bool, str]:
        name = (name or "").strip()
        age_str = str(age or "").strip()
        phone = (phone or "").strip()
        emergency_name = (emergency_name or "").strip()
        emergency_phone = (emergency_phone or "").strip()
        if not name or not age_str.isdigit() or not 0 < int(age_str) < 120:
            return False, "Please enter a valid name and age."
        if len(phone) != 10 or not phone.isdigit():
            return False, "Phone number must be 10 digits."
        if emergency_phone and (len(emergency_phone) != 10 or not emergency_phone.isdigit()):
            return False, "Emergency contact phone must be 10 digits."
        with self.lock:
            self.cur.execute(
                "UPDATE users SET name=?,age=?,phone=? WHERE id=?",
                (name, int(age_str), phone, user_id),
            )
            self.cur.execute(
                """INSERT INTO emergency_contacts(user_id,contact_name,contact_phone)
                   VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                   contact_name=excluded.contact_name, contact_phone=excluded.contact_phone""",
                (user_id, emergency_name, emergency_phone),
            )
            self.conn.commit()
            self.audit(str(user_id), "Profile updated", "Name, age, phone, and emergency contact updated")
            return True, "Profile and emergency contact updated."

    def get_emergency_contact(self, user_id: int) -> tuple[str, str]:
        with self.lock:
            self.cur.execute("SELECT contact_name,contact_phone FROM emergency_contacts WHERE user_id=?", (user_id,))
            return self.cur.fetchone() or ("", "")

    def get_medical_history(self, user_id: int) -> dict:
        with self.lock:
            self.cur.execute("SELECT details, updated_at FROM medical_history WHERE user_id=?", (user_id,))
            row = self.cur.fetchone()
            return {"details": row[0] if row else "", "updated_at": row[1] if row else ""}

    def save_medical_history(self, user_id: int, details: str) -> tuple[bool, str]:
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        with self.lock:
            self.cur.execute(
                """INSERT INTO medical_history(user_id,details,updated_at) VALUES(?,?,?)
                   ON CONFLICT(user_id) DO UPDATE SET details=excluded.details,updated_at=excluded.updated_at""",
                (user_id, (details or "").strip(), stamp),
            )
            self.conn.commit()
            self.audit(str(user_id), "Medical history updated", "Patient-entered history")
            return True, "Medical history saved."

    # ---------- Packages ----------
    def get_packages(self) -> list[tuple[str, float, str]]:
        with self.lock:
            self.cur.execute("SELECT name, price, tests FROM packages ORDER BY price")
            return self.cur.fetchall()

    def get_packages_list(self) -> list[dict]:
        rows = self.get_packages()
        res = []
        for name, price, tests_str in rows:
            tests = [t.strip() for t in tests_str.split(",") if t.strip()]
            clinic_only = [t for t in tests if t not in HOME_COLLECTION_TESTS]
            res.append({
                "name": name,
                "price": float(price),
                "tests": tests,
                "home_eligible": len(clinic_only) == 0,
                "clinic_only_tests": clinic_only,
            })
        return res

    def get_package(self, name: str) -> tuple[float, list[str]] | None:
        with self.lock:
            self.cur.execute("SELECT price, tests FROM packages WHERE name=?", (name,))
            row = self.cur.fetchone()
            if row is None:
                return None
            return row[0], [t.strip() for t in row[1].split(",") if t.strip()]

    def get_package_comparison(self) -> dict:
        packages = self.get_packages_list()
        tests = sorted({t for p in packages for t in p["tests"]})
        return {"packages": packages, "tests": tests}

    def save_package(self, name: str, price: str | float, tests: list[str]) -> tuple[bool, str]:
        name = (name or "").strip()
        if not name:
            return False, "Enter package name."
        try:
            price_val = float(price)
        except (TypeError, ValueError):
            return False, "Price must be a number."
        if price_val <= 0:
            return False, "Price must be greater than 0."
        clean_tests = [t.strip() for t in tests if t.strip() in NORMAL]
        if not clean_tests:
            return False, "Select at least one valid test."
        with self.lock:
            self.cur.execute("SELECT id FROM packages WHERE name=?", (name,))
            if self.cur.fetchone() is None:
                self.cur.execute(
                    "INSERT INTO packages(name,price,tests) VALUES(?,?,?)",
                    (name, price_val, ",".join(clean_tests)),
                )
                msg = "Package added."
                self.offer_package_everywhere(name, price_val)
            else:
                self.cur.execute(
                    "UPDATE packages SET price=?, tests=? WHERE name=?",
                    (price_val, ",".join(clean_tests), name),
                )
                msg = "Package updated."
            self.conn.commit()
            self.audit("admin", "Package saved", f"{name}: {price_val}")
            return True, msg

    def delete_package(self, name: str) -> tuple[bool, str]:
        with self.lock:
            self.cur.execute("SELECT COUNT(*) FROM appointments WHERE package=? AND status!='Cancelled'", (name,))
            if self.cur.fetchone()[0]:
                return False, "This package has active or completed appointments and cannot be deleted."
            self.cur.execute("DELETE FROM packages WHERE name=?", (name,))
            self.cur.execute("DELETE FROM clinic_prices WHERE package=?", (name,))
            self.conn.commit()
            self.audit("admin", "Package deleted", name)
            return True, "Package deleted."

    # ---------- Clinics ----------
    def get_clinics(self) -> list[tuple]:
        with self.lock:
            self.cur.execute("SELECT id,name,area,address,phone,timings,rating FROM clinics ORDER BY id")
            return self.cur.fetchall()

    def get_clinics_list(self) -> list[dict]:
        return [
            {
                "id": c[0],
                "name": c[1],
                "area": c[2],
                "address": c[3],
                "phone": c[4],
                "timings": c[5],
                "rating": float(c[6] or 0),
            }
            for c in self.get_clinics()
        ]

    def get_clinic(self, clinic_id: int) -> tuple | None:
        with self.lock:
            self.cur.execute("SELECT id,name,area,address,phone,timings,rating FROM clinics WHERE id=?", (clinic_id,))
            return self.cur.fetchone()

    def get_clinic_price(self, clinic_id: int, package: str) -> float | None:
        with self.lock:
            self.cur.execute("SELECT price FROM clinic_prices WHERE clinic_id=? AND package=?", (clinic_id, package))
            row = self.cur.fetchone()
            return float(row[0]) if row else None

    def get_clinic_packages(self, clinic_id: int) -> list[dict]:
        with self.lock:
            self.cur.execute(
                """SELECT p.name, cp.price, p.tests FROM clinic_prices cp
                   JOIN packages p ON p.name=cp.package WHERE cp.clinic_id=? ORDER BY cp.price""",
                (clinic_id,),
            )
            res = []
            for name, price, tests_str in self.cur.fetchall():
                tests = [t.strip() for t in tests_str.split(",") if t.strip()]
                clinic_only = [t for t in tests if t not in HOME_COLLECTION_TESTS]
                best = self.cheapest_clinic(name)
                res.append({
                    "name": name,
                    "price": float(price),
                    "tests": tests,
                    "home_eligible": len(clinic_only) == 0,
                    "clinic_only_tests": clinic_only,
                    "cheapest": {"clinic": best[0], "area": best[1], "price": float(best[2])} if best else None,
                })
            return res

    def get_price_matrix(self) -> dict:
        with self.lock:
            clinics = self.get_clinics_list()
            packages = self.get_packages()
            self.cur.execute("SELECT clinic_id, package, price FROM clinic_prices")
            prices = {(c, p): float(v) for c, p, v in self.cur.fetchall()}
            rows = []
            for name, base_price, _tests in sorted(packages, key=lambda p: p[0]):
                offered = [prices[(c["id"], name)] for c in clinics if (c["id"], name) in prices]
                lowest = min(offered) if offered else None
                cells = {}
                for c in clinics:
                    p = prices.get((c["id"], name))
                    cells[str(c["id"])] = None if p is None else {"price": p, "is_lowest": p == lowest}
                rows.append({"package": name, "base_price": float(base_price), "lowest": lowest, "prices": cells})
            return {"clinics": clinics, "rows": rows}

    def cheapest_clinic(self, package: str) -> tuple | None:
        with self.lock:
            self.cur.execute(
                """SELECT c.name, c.area, cp.price FROM clinic_prices cp JOIN clinics c ON c.id=cp.clinic_id
                   WHERE cp.package=? ORDER BY cp.price, c.id LIMIT 1""",
                (package,),
            )
            return self.cur.fetchone()

    def offer_package_everywhere(self, name: str, price: float) -> None:
        with self.lock:
            for clinic in self.get_clinics():
                self.cur.execute(
                    "INSERT OR IGNORE INTO clinic_prices(clinic_id,package,price) VALUES(?,?,?)",
                    (clinic[0], name, price),
                )
            self.conn.commit()

    def save_clinic(
        self, clinic_id: int | None, name: str, area: str, address: str, phone: str, timings: str
    ) -> tuple[bool, str]:
        name = (name or "").strip()
        area = (area or "").strip()
        address = (address or "").strip()
        phone = (phone or "").strip()
        timings = (timings or "").strip()
        if not name or not address:
            return False, "Clinic name and address are required."
        if phone and (len(phone) != 10 or not phone.isdigit()):
            return False, "Phone must be 10 digits."
        with self.lock:
            if clinic_id:
                self.cur.execute(
                    "UPDATE clinics SET name=?,area=?,address=?,phone=?,timings=? WHERE id=?",
                    (name, area, address, phone, timings, clinic_id),
                )
                msg = "Clinic updated."
            else:
                self.cur.execute(
                    "INSERT INTO clinics(name,area,address,phone,timings,rating) VALUES(?,?,?,?,?,0)",
                    (name, area, address, phone, timings),
                )
                new_id = self.cur.lastrowid
                for package_name, base_price, _tests in self.get_packages():
                    self.cur.execute(
                        "INSERT OR IGNORE INTO clinic_prices(clinic_id,package,price) VALUES(?,?,?)",
                        (new_id, package_name, base_price),
                    )
                msg = "Clinic added with standard package prices. Adjust the prices below."
            self.conn.commit()
            self.audit("admin", "Clinic saved", name)
            return True, msg

    def set_clinic_price(self, clinic_id: int, package: str, price: str | float) -> tuple[bool, str]:
        if not self.get_clinic(clinic_id):
            return False, "Select a clinic first."
        if self.get_package(package) is None:
            return False, "Select a package."
        try:
            price_val = float(price)
        except (TypeError, ValueError):
            return False, "Price must be a number."
        if price_val <= 0:
            return False, "Price must be greater than 0."
        with self.lock:
            self.cur.execute(
                "INSERT OR REPLACE INTO clinic_prices(clinic_id,package,price) VALUES(?,?,?)",
                (clinic_id, package, price_val),
            )
            self.conn.commit()
            self.audit("admin", "Clinic price saved", f"clinic {clinic_id}: {package} = {price_val:.0f}")
            return True, "Price saved."

    def remove_clinic_price(self, clinic_id: int, package: str) -> tuple[bool, str]:
        with self.lock:
            self.cur.execute("DELETE FROM clinic_prices WHERE clinic_id=? AND package=?", (clinic_id, package))
            self.conn.commit()
            self.audit("admin", "Package removed from clinic", f"clinic {clinic_id}: {package}")
            return True, "Package removed from this clinic."

    # ---------- Slots & Appointments ----------
    def slot_count(self, date: str, slot: str, ignore_id: int = 0, clinic_id: int | None = None) -> int:
        with self.lock:
            sql = "SELECT COUNT(*) FROM appointments WHERE date=? AND slot=? AND status!='Cancelled' AND id!=?"
            params: list = [date, slot, ignore_id]
            if clinic_id is not None:
                sql += " AND clinic_id=?"
                params.append(clinic_id)
            self.cur.execute(sql, params)
            return self.cur.fetchone()[0]

    def get_slot_availability(self, date: str, ignore_id: int = 0, clinic_id: int | None = None) -> list[dict]:
        try:
            d = datetime.datetime.strptime(date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return [{"slot": s, "booked": 0, "remaining": MAX_PER_SLOT, "state": "Invalid date"} for s in SLOTS]
        today = datetime.date.today()
        rows = []
        for slot in SLOTS:
            booked = self.slot_count(date, slot, ignore_id, clinic_id)
            remaining = max(0, MAX_PER_SLOT - booked)
            state = "FULL" if remaining == 0 else "AVAILABLE"
            if d < today:
                state = "PAST DATE"
            elif d == today:
                try:
                    slot_time = datetime.datetime.strptime(slot, "%I:%M %p").time()
                    if slot_time <= datetime.datetime.now().time():
                        state = "TIME PASSED"
                except ValueError:
                    state = "INVALID SLOT"
            rows.append({"slot": slot, "booked": booked, "remaining": remaining, "max": MAX_PER_SLOT, "state": state})
        return rows

    def check_slot(self, date: str, slot: str, ignore_id: int = 0, clinic_id: int | None = None) -> str:
        try:
            d = datetime.datetime.strptime(date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return "Date must be in YYYY-MM-DD format."
        today = datetime.date.today()
        if d < today:
            return "Date cannot be in the past."
        if slot not in SLOTS:
            return "Please select a time slot."
        if d == today:
            try:
                slot_time = datetime.datetime.strptime(slot, "%I:%M %p").time()
                if slot_time <= datetime.datetime.now().time():
                    return "This time slot has already passed. Choose a future slot."
            except ValueError:
                return "Invalid time slot."
        if self.slot_count(date, slot, ignore_id, clinic_id) >= MAX_PER_SLOT:
            return "This slot is full. Please choose another slot."
        return ""

    def package_home_eligible(self, package: str) -> tuple[bool, list[str]]:
        pk = self.get_package(package)
        if not pk:
            return False, []
        clinic_only = [t for t in pk[1] if t not in HOME_COLLECTION_TESTS]
        return len(clinic_only) == 0, clinic_only

    def get_package_service_prices(self, package: str, clinic_id: int | None = None) -> dict | None:
        pk = self.get_package(package)
        if not pk:
            return None
        eligible, clinic_only = self.package_home_eligible(package)
        base = float(pk[0])
        if clinic_id is not None:
            cp = self.get_clinic_price(clinic_id, package)
            if cp is not None:
                base = cp
        return {
            "clinic": base,
            "home": base + HOME_COLLECTION_FEE if eligible else None,
            "home_fee": HOME_COLLECTION_FEE if eligible else None,
            "clinic_only_tests": clinic_only,
        }

    @staticmethod
    def calculate_discount(code: str, amount: float) -> float:
        return round(float(amount) * 0.10, 2) if (code or "").strip().upper() == "HEALTH10" else 0.0

    def book_appointment(
        self,
        user_id: int,
        package: str,
        date: str,
        slot: str,
        coupon: str = "",
        service_mode: str = "Clinic",
        service_address: str = "",
        clinic_id: int | None = None,
    ) -> tuple[bool, str, dict | None]:
        pk = self.get_package(package)
        if pk is None:
            return False, "Please select a package.", None
        clinic_name = ""
        if clinic_id is not None:
            clinic = self.get_clinic(clinic_id)
            clinic_price = self.get_clinic_price(clinic_id, package)
            if clinic is None or clinic_price is None:
                return False, "This clinic does not offer the selected package. Please choose another clinic or package.", None
            pk = (clinic_price, pk[1])
            clinic_name = clinic[1]
        coupon_clean = (coupon or "").strip()
        if coupon_clean and coupon_clean.upper() != "HEALTH10":
            return False, "Invalid coupon code. Use HEALTH10 for 10% off.", None
        mode = (service_mode or "Clinic").strip() or "Clinic"
        if mode not in ("Clinic", "Home Collection"):
            return False, "Select Clinic or Home Collection.", None
        home_fee = 0.0
        if mode == "Home Collection":
            eligible, clinic_only = self.package_home_eligible(package)
            if not eligible:
                return (
                    False,
                    "This package includes clinic-only tests: " + ", ".join(clinic_only) + ". Please select Clinic service.",
                    None,
                )
            if not (service_address or "").strip():
                return False, "Enter the address for home sample collection.", None
            home_fee = float(HOME_COLLECTION_FEE)
        error = self.check_slot(date, slot, 0, clinic_id)
        if error:
            return False, error, None
        discount = self.calculate_discount(coupon_clean, pk[0])
        total = round(float(pk[0]) - discount + home_fee, 2)
        with self.lock:
            self.cur.execute(
                """INSERT INTO appointments(user_id,package,date,slot,amount,token,discount_code,discount_amount,service_mode,service_address,home_collection_fee,clinic_id)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    user_id,
                    package,
                    date,
                    slot,
                    total,
                    "PENDING",
                    coupon_clean.upper() if discount else "",
                    discount,
                    mode,
                    service_address.strip() if mode == "Home Collection" else "",
                    home_fee,
                    clinic_id,
                ),
            )
            appt_id = self.cur.lastrowid
            token = f"HC-{appt_id:04d}"
            self.cur.execute("UPDATE appointments SET token=? WHERE id=?", (token, appt_id))
            self.conn.commit()
            self.audit(str(user_id), "Appointment booked", f"Appointment {appt_id}; token {token}; service {mode}")
            self.notify(user_id, f"Appointment {token} booked for {date} at {slot}. Total Rs. {total:.2f}.")
        mode_note = f" Home collection fee: Rs. {home_fee:.2f}." if home_fee else ""
        clinic_note = f" Clinic: {clinic_name}." if clinic_name else ""
        return (
            True,
            f"Appointment booked. Token: {token}.{clinic_note} Service: {mode}. Total: Rs. {total:.2f}.{mode_note}",
            {"id": appt_id, "token": token, "total": total},
        )

    def get_appointment_raw(self, appt_id: int) -> tuple | None:
        with self.lock:
            self.cur.execute(
                """SELECT a.id, a.user_id, u.name, a.package, a.date, a.slot, a.status,
                          a.amount, a.paid, a.remarks, a.rating, a.feedback, a.payment_method,
                          a.discount_code, a.discount_amount, a.staff_id, a.doctor_id,
                          COALESCE(a.service_mode, 'Clinic'), COALESCE(a.service_address, ''),
                          COALESCE(a.home_collection_fee, 0), a.clinic_id, COALESCE(a.token, ''),
                          COALESCE(c.name, 'Main Centre'), COALESCE(c.address, ''), COALESCE(c.phone, ''),
                          COALESCE(s.name, 'Not assigned'), COALESCE(s.role, ''),
                          COALESCE(d.name, 'Not assigned'), COALESCE(d.specialization, '')
                   FROM appointments a
                   JOIN users u ON u.id = a.user_id
                   LEFT JOIN clinics c ON c.id = a.clinic_id
                   LEFT JOIN staff s ON s.id = a.staff_id
                   LEFT JOIN doctors d ON d.id = a.doctor_id
                   WHERE a.id=?""",
                (appt_id,),
            )
            return self.cur.fetchone()

    def get_appointment_dict(self, appt_id: int) -> dict | None:
        r = self.get_appointment_raw(appt_id)
        if not r:
            return None
        return {
            "id": r[0],
            "user_id": r[1],
            "patient_name": r[2],
            "package": r[3],
            "date": r[4],
            "slot": r[5],
            "status": r[6],
            "amount": float(r[7] or 0),
            "paid": bool(r[8]),
            "bill_status": "-" if r[6] == "Cancelled" else ("Paid" if r[8] else "Unpaid"),
            "remarks": r[9] or "",
            "rating": r[10],
            "feedback": r[11] or "",
            "payment_method": r[12] or "",
            "discount_code": r[13] or "",
            "discount_amount": float(r[14] or 0),
            "staff_id": r[15],
            "doctor_id": r[16],
            "service_mode": r[17],
            "service_address": r[18],
            "home_collection_fee": float(r[19] or 0),
            "clinic_id": r[20],
            "token": r[21] or f"HC-{r[0]:04d}",
            "clinic_name": r[22],
            "clinic_address": r[23],
            "clinic_phone": r[24],
            "staff_name": r[25],
            "staff_role": r[26],
            "doctor_name": r[27],
            "doctor_specialization": r[28],
        }

    def list_appointments(self, user_id: int | None = None, status: str = "All", search: str = "", doctor_id: int | None = None) -> list[dict]:
        q = (search or "").strip()
        with self.lock:
            sql = """SELECT a.id, a.user_id, u.name, a.package, a.date, a.slot, a.status, a.amount,
                            a.paid, COALESCE(a.service_mode,'Clinic'), COALESCE(c.name,'Main Centre'),
                            COALESCE(a.token,''), COALESCE(s.name,'Not assigned'), COALESCE(d.name,'Not assigned'),
                            a.rating, a.payment_method, COALESCE(a.service_address,''), COALESCE(a.home_collection_fee,0),
                            a.clinic_id, a.staff_id, a.doctor_id
                     FROM appointments a
                     JOIN users u ON u.id=a.user_id
                     LEFT JOIN clinics c ON c.id=a.clinic_id
                     LEFT JOIN staff s ON s.id=a.staff_id
                     LEFT JOIN doctors d ON d.id=a.doctor_id
                     WHERE 1=1"""
            params: list = []
            if user_id is not None:
                sql += " AND a.user_id=?"
                params.append(user_id)
            if doctor_id is not None:
                sql += " AND a.doctor_id=?"
                params.append(doctor_id)
            if status and status != "All":
                sql += " AND a.status=?"
                params.append(status)
            if q:
                sql += " AND (u.name LIKE ? OR u.username LIKE ? OR CAST(a.id AS TEXT) LIKE ? OR a.token LIKE ?)"
                params.extend([f"%{q}%"] * 4)
            sql += " ORDER BY a.date DESC, a.id DESC"
            self.cur.execute(sql, params)
            rows = []
            for r in self.cur.fetchall():
                rows.append({
                    "id": r[0],
                    "user_id": r[1],
                    "patient_name": r[2],
                    "package": r[3],
                    "date": r[4],
                    "slot": r[5],
                    "status": r[6],
                    "amount": float(r[7] or 0),
                    "paid": bool(r[8]),
                    "bill_status": "-" if r[6] == "Cancelled" else ("Paid" if r[8] else "Unpaid"),
                    "service_mode": r[9],
                    "clinic_name": r[10],
                    "token": r[11] or f"HC-{r[0]:04d}",
                    "staff_name": r[12],
                    "doctor_name": r[13],
                    "rating": r[14],
                    "payment_method": r[15] or "",
                    "service_address": r[16],
                    "home_collection_fee": float(r[17] or 0),
                    "clinic_id": r[18],
                    "staff_id": r[19],
                    "doctor_id": r[20],
                })
            return rows

    def get_upcoming(self, user_id: int) -> list[dict]:
        with self.lock:
            self.cur.execute(
                """SELECT id, package, date, slot, token FROM appointments
                   WHERE user_id=? AND status IN ('Booked','Confirmed') AND date>=?
                   ORDER BY date, slot""",
                (user_id, str(datetime.date.today())),
            )
            return [
                {"id": r[0], "package": r[1], "date": r[2], "slot": r[3], "token": r[4] or f"HC-{r[0]:04d}"}
                for r in self.cur.fetchall()
            ]

    def cancel_appointment(self, appt_id: int, actor: str = "system", user_id: int | None = None) -> tuple[bool, str]:
        with self.lock:
            info = self.get_appointment_dict(appt_id)
            if not info:
                return False, "Appointment not found."
            if user_id is not None and info["user_id"] != user_id:
                return False, "Unauthorized."
            if info["status"] not in ("Booked", "Confirmed"):
                return False, "Only booked or confirmed appointments can be cancelled."
            self.cur.execute("UPDATE appointments SET status='Cancelled' WHERE id=?", (appt_id,))
            self.conn.commit()
            self.audit(actor, "Appointment cancelled", str(appt_id))
            if actor == "admin":
                self.notify_for_appointment(appt_id, f"Your appointment #{appt_id} was cancelled by the centre.")
            return True, "Appointment cancelled."

    def reschedule_appointment(self, appt_id: int, date: str, slot: str, user_id: int | None = None) -> tuple[bool, str]:
        with self.lock:
            info = self.get_appointment_dict(appt_id)
            if not info:
                return False, "Appointment not found."
            if user_id is not None and info["user_id"] != user_id:
                return False, "Unauthorized."
            if info["status"] not in ("Booked", "Confirmed"):
                return False, "Only booked or confirmed appointments can be rescheduled."
            error = self.check_slot(date, slot, appt_id, info["clinic_id"])
            if error:
                return False, error
            staff_id, doctor_id = info["staff_id"], info["doctor_id"]
            if staff_id:
                self.cur.execute(
                    "SELECT COUNT(*) FROM appointments WHERE staff_id=? AND date=? AND slot=? AND status!='Cancelled' AND id!=?",
                    (staff_id, date, slot, appt_id),
                )
                if self.cur.fetchone()[0]:
                    return False, "Assigned staff member is already scheduled for this time slot. Reassign staff or choose another slot."
            if doctor_id:
                self.cur.execute(
                    "SELECT COUNT(*) FROM appointments WHERE doctor_id=? AND date=? AND slot=? AND status!='Cancelled' AND id!=?",
                    (doctor_id, date, slot, appt_id),
                )
                if self.cur.fetchone()[0]:
                    return False, "Assigned doctor is already scheduled for this time slot. Reassign doctor or choose another slot."
            self.cur.execute("UPDATE appointments SET date=?, slot=? WHERE id=?", (date, slot, appt_id))
            self.conn.commit()
            self.audit("system", "Appointment rescheduled", f"{appt_id} -> {date} {slot}")
            self.notify_for_appointment(appt_id, f"Appointment #{appt_id} moved to {date} at {slot}.")
            return True, "Appointment rescheduled."

    def update_appointment_status(self, appt_id: int, new_status: str) -> tuple[bool, str]:
        allowed = {"Booked", "Confirmed", "Completed", "Cancelled"}
        if new_status not in allowed:
            return False, "Invalid status."
        with self.lock:
            self.cur.execute("SELECT status FROM appointments WHERE id=?", (appt_id,))
            row = self.cur.fetchone()
            if not row:
                return False, "Appointment not found."
            current = row[0]
            transitions = {
                "Booked": {"Confirmed", "Cancelled"},
                "Confirmed": {"Completed", "Cancelled"},
                "Completed": set(),
                "Cancelled": set(),
            }
            if new_status == current:
                return False, f"Appointment is already {current}."
            if new_status not in transitions[current]:
                return False, f"Cannot change status from {current} to {new_status}."
            self.cur.execute("UPDATE appointments SET status=? WHERE id=?", (new_status, appt_id))
            self.conn.commit()
            self.audit("admin", "Appointment status updated", f"{appt_id}: {current} -> {new_status}")
            if new_status == "Confirmed":
                self.notify_for_appointment(appt_id, f"Your appointment #{appt_id} has been confirmed.")
            elif new_status == "Cancelled":
                self.notify_for_appointment(appt_id, f"Your appointment #{appt_id} was cancelled by the centre.")
            return True, "Appointment status updated."

    def mark_paid(self, appt_id: int, payment_method: str, actor: str = "admin") -> tuple[bool, str]:
        if payment_method not in ("Cash", "UPI", "Card"):
            return False, "Choose Cash, UPI, or Card."
        with self.lock:
            self.cur.execute(
                """SELECT a.status, a.paid, a.user_id, u.name
                   FROM appointments a JOIN users u ON u.id = a.user_id WHERE a.id=?""",
                (appt_id,),
            )
            row = self.cur.fetchone()
            if not row:
                return False, "Appointment not found."
            if row[0] == "Cancelled":
                return False, "Cancelled appointment cannot be paid."
            if row[1]:
                return False, "Payment is already recorded."
            patient_uid, patient_name = row[2], row[3]
            self.cur.execute("UPDATE appointments SET paid=1, payment_method=? WHERE id=?", (payment_method, appt_id))
            self.conn.commit()
            self.audit(actor, "Bill marked paid", f"{appt_id} via {payment_method}")
            self.notify(patient_uid, f"Payment done for appointment #{appt_id} by {payment_method}.")
            self.notify_admins(f"Payment received for appointment #{appt_id} from {patient_name} via {payment_method}.")
            return True, "Payment recorded."

    def patient_payment(
        self, user_id: int, appt_id: int, choice: str, details: dict | None = None
    ) -> tuple[bool, str]:
        details = details or {}
        with self.lock:
            info = self.get_appointment_dict(appt_id)
            if not info or info["user_id"] != user_id:
                return False, "Appointment not found for this patient."
            if info["status"] == "Cancelled":
                return False, "Cancelled appointments cannot be paid."
            if info["paid"]:
                return False, f"This appointment is already paid via {info['payment_method'] or 'recorded method'}."
            if choice == "Cash at Clinic":
                self.cur.execute(
                    "UPDATE appointments SET payment_method='Cash' WHERE id=? AND user_id=? AND paid=0",
                    (appt_id, user_id),
                )
                self.conn.commit()
                self.audit(str(user_id), "Cash payment selected", f"Appointment {appt_id}")
                return True, "Cash payment selected. Please pay at the clinic; admin will mark the bill paid after receiving payment."
            if choice == "UPI":
                upi_id = (details.get("upi_id") or "").strip()
                if not re.fullmatch(r"[A-Za-z0-9._-]{2,}@[A-Za-z0-9.-]{2,}", upi_id):
                    return False, "Enter a valid UPI ID (e.g. name@upi)."
                ok, msg = self.mark_paid(appt_id, "UPI", actor=str(user_id))
                if ok:
                    self.audit(str(user_id), "UPI details recorded", f"Appointment {appt_id}; UPI {upi_id}")
                    return True, f"UPI payment recorded for Rs. {info['amount']:.2f} ({upi_id})."
                return False, msg
            if choice == "Card":
                holder = (details.get("card_holder") or "").strip()
                raw_num = re.sub(r"[\s-]+", "", str(details.get("card_number") or ""))
                expiry = (details.get("card_expiry") or "").strip()
                cvv = (details.get("card_cvv") or "").strip()
                if not holder:
                    return False, "Enter the cardholder name."
                if not raw_num.isdigit() or len(raw_num) != 16:
                    return False, "Card number must be 16 digits."
                if not re.fullmatch(r"(0[1-9]|1[0-2])/\d{2}", expiry):
                    return False, "Enter card expiry in MM/YY format."
                if not cvv.isdigit() or len(cvv) not in (3, 4):
                    return False, "CVV must be 3 or 4 digits."
                ok, msg = self.mark_paid(appt_id, "Card", actor=str(user_id))
                if ok:
                    self.audit(str(user_id), "Card details recorded", f"Appointment {appt_id}; Card ending {raw_num[-4:]}")
                    return True, f"Card payment recorded for Rs. {info['amount']:.2f} (Card ending {raw_num[-4:]})."
                return False, msg
            return False, "Please choose a valid payment method."

    def assign_staff(self, appt_id: int, staff_id: int) -> tuple[bool, str]:
        with self.lock:
            self.cur.execute("SELECT status, date, slot FROM appointments WHERE id=?", (appt_id,))
            row = self.cur.fetchone()
            if not row:
                return False, "Appointment not found."
            if row[0] == "Cancelled":
                return False, "Cannot assign staff to a cancelled appointment."
            self.cur.execute("SELECT id FROM staff WHERE id=?", (staff_id,))
            if self.cur.fetchone() is None:
                return False, "Selected staff member does not exist."
            date, slot = row[1], row[2]
            self.cur.execute(
                "SELECT COUNT(*) FROM appointments WHERE staff_id=? AND date=? AND slot=? AND status!='Cancelled' AND id!=?",
                (staff_id, date, slot, appt_id),
            )
            if self.cur.fetchone()[0]:
                return False, "This staff member is already assigned to another appointment in this time slot."
            self.cur.execute("UPDATE appointments SET staff_id=? WHERE id=?", (staff_id, appt_id))
            self.conn.commit()
            self.audit("admin", "Staff assigned", f"Appointment {appt_id}; staff {staff_id}")
            return True, "Staff assigned successfully."

    def assign_doctor(self, appt_id: int, doctor_id: int) -> tuple[bool, str]:
        with self.lock:
            self.cur.execute("SELECT status, date, slot FROM appointments WHERE id=?", (appt_id,))
            row = self.cur.fetchone()
            if not row:
                return False, "Appointment not found."
            if row[0] == "Cancelled":
                return False, "Cannot assign a doctor to a cancelled appointment."
            self.cur.execute("SELECT id FROM doctors WHERE id=?", (doctor_id,))
            if not self.cur.fetchone():
                return False, "Doctor does not exist."
            date, slot = row[1], row[2]
            self.cur.execute(
                "SELECT COUNT(*) FROM appointments WHERE doctor_id=? AND date=? AND slot=? AND status!='Cancelled' AND id!=?",
                (doctor_id, date, slot, appt_id),
            )
            if self.cur.fetchone()[0]:
                return False, "This doctor already has an appointment in the selected time slot."
            self.cur.execute("UPDATE appointments SET doctor_id=? WHERE id=?", (doctor_id, appt_id))
            self.conn.commit()
            self.audit("admin", "Doctor assigned", f"Appointment {appt_id}; doctor {doctor_id}")
            return True, "Doctor assigned."

    # ---------- Reports & Feedback ----------
    def save_results(
        self, appt_id: int, values: dict, remarks: str, actor: str = "admin", doctor_id: int | None = None
    ) -> tuple[bool, str, list[str]]:
        with self.lock:
            self.cur.execute("SELECT status, package, doctor_id FROM appointments WHERE id=?", (appt_id,))
            row = self.cur.fetchone()
            if not row:
                return False, "Appointment not found.", []
            if doctor_id is not None and row[2] != doctor_id:
                return False, "Unauthorized: appointment is not assigned to you.", []
            if row[0] != "Confirmed":
                return False, "Results can be entered only after an appointment is confirmed.", []
            pk = self.get_package(row[1])
            expected_tests = pk[1] if pk else list(values.keys())
            normalized: dict[str, float] = {}
            for test in expected_tests:
                if test not in values:
                    return False, f"Missing value for {test}.", []
                val = values[test]
                if test not in NORMAL:
                    return False, f"Unknown test: {test}", []
                try:
                    num = float(val)
                    if num < 0:
                        raise ValueError
                    normalized[test] = num
                except (TypeError, ValueError):
                    return False, f"Enter a valid non-negative number for {test}.", []
            self.cur.execute("DELETE FROM reports WHERE appointment_id=?", (appt_id,))
            abnormal: list[str] = []
            for test, v in normalized.items():
                low, high = NORMAL[test][1], NORMAL[test][2]
                result = "Low" if v < low else "High" if v > high else "Normal"
                if result != "Normal":
                    abnormal.append(test)
                self.cur.execute(
                    "INSERT INTO reports(appointment_id,test_name,value,result) VALUES(?,?,?,?)",
                    (appt_id, test, v, result),
                )
            self.cur.execute(
                "UPDATE appointments SET status='Completed', remarks=? WHERE id=?",
                ((remarks or "").strip(), appt_id),
            )
            self.conn.commit()
            self.audit(actor, "Report saved", str(appt_id))
            self.notify_for_appointment(
                appt_id,
                f"Your report for appointment #{appt_id} is ready. Open My Appointments to view it.",
            )
            return True, "Report saved successfully.", abnormal

    def get_report(self, appt_id: int) -> dict | None:
        info = self.get_appointment_dict(appt_id)
        if not info:
            return None
        with self.lock:
            self.cur.execute("SELECT test_name, value, result FROM reports WHERE appointment_id=?", (appt_id,))
            items = []
            for test, val, res in self.cur.fetchall():
                unit, low, high = NORMAL.get(test, ("", 0, 0))
                items.append({
                    "test": test,
                    "value": val,
                    "unit": unit,
                    "low": low,
                    "high": high,
                    "range": f"{low} - {high}",
                    "result": res,
                })
            return {"appointment": info, "items": items}

    def save_feedback(self, appt_id: int, rating: int | str, text: str, user_id: int | None = None) -> tuple[bool, str]:
        with self.lock:
            info = self.get_appointment_dict(appt_id)
            if not info:
                return False, "Appointment not found."
            if user_id is not None and info["user_id"] != user_id:
                return False, "Unauthorized."
            if info["status"] != "Completed":
                return False, "Feedback can be given only after the check-up is completed."
            if info["rating"] is not None:
                return False, "You have already given feedback for this appointment."
            try:
                rating_int = int(rating)
                if not 1 <= rating_int <= 5:
                    raise ValueError
            except (TypeError, ValueError):
                return False, "Please select a rating between 1 and 5."
            self.cur.execute(
                "UPDATE appointments SET rating=?, feedback=? WHERE id=?",
                (rating_int, (text or "").strip(), appt_id),
            )
            self.conn.commit()
            return True, "Thank you for your feedback!"

    def get_feedback_list(self) -> list[dict]:
        with self.lock:
            self.cur.execute(
                """SELECT a.id, u.name, a.package, a.rating, a.feedback FROM appointments a
                   JOIN users u ON u.id=a.user_id WHERE a.rating IS NOT NULL ORDER BY a.id DESC"""
            )
            return [
                {"id": r[0], "patient": r[1], "package": r[2], "rating": r[3], "comment": r[4] or ""}
                for r in self.cur.fetchall()
            ]

    # ---------- Staff, Doctors, Inventory ----------
    def add_staff(self, name: str, role: str, phone: str, availability: str) -> tuple[bool, str]:
        name, role, phone, availability = (name or "").strip(), (role or "").strip(), (phone or "").strip(), (availability or "").strip()
        if not name or not role:
            return False, "Name and role are required."
        if phone and (len(phone) != 10 or not phone.isdigit()):
            return False, "Phone must be 10 digits."
        with self.lock:
            self.cur.execute(
                "INSERT INTO staff(name,role,phone,availability) VALUES(?,?,?,?)",
                (name, role, phone, availability),
            )
            self.conn.commit()
            self.audit("admin", "Staff added", name)
            return True, "Staff member added."

    def get_staff(self) -> list[dict]:
        with self.lock:
            self.cur.execute("SELECT id,name,role,phone,availability FROM staff ORDER BY id DESC")
            return [
                {"id": r[0], "name": r[1], "role": r[2], "phone": r[3] or "", "availability": r[4] or ""}
                for r in self.cur.fetchall()
            ]

    def delete_staff(self, staff_id: int) -> tuple[bool, str]:
        with self.lock:
            self.cur.execute("UPDATE appointments SET staff_id=NULL WHERE staff_id=?", (staff_id,))
            self.cur.execute("DELETE FROM staff WHERE id=?", (staff_id,))
            self.conn.commit()
            self.audit("admin", "Staff deleted", str(staff_id))
            return True, "Staff member deleted."

    def add_doctor(
        self,
        name: str,
        qualification: str,
        specialization: str,
        phone: str,
        availability: str,
        consultation_info: str,
        username: str = "",
        password: str = "",
        clinic_id: int | None = None,
    ) -> tuple[bool, str]:
        name = (name or "").strip()
        qualification = (qualification or "").strip()
        specialization = (specialization or "").strip()
        phone = (phone or "").strip()
        availability = (availability or "").strip()
        consultation_info = (consultation_info or "").strip()
        username = (username or "").strip()
        password = password or ""
        if not name or not specialization:
            return False, "Doctor name and specialization are required."
        if phone and (len(phone) != 10 or not phone.isdigit()):
            return False, "Phone must be 10 digits."
        if bool(username) != bool(password):
            return False, "Provide both doctor username and password, or leave both blank."
        if username and len(password) < 8:
            return False, "Doctor account password must be at least 8 characters."
        user_id = None
        with self.lock:
            try:
                if username:
                    self.cur.execute(
                        "INSERT INTO users(name,username,password,role,phone) VALUES(?,?,?,?,?)",
                        (name, username, self.hash_password(password), "doctor", phone),
                    )
                    user_id = self.cur.lastrowid
                self.cur.execute(
                    """INSERT INTO doctors(name,qualification,specialization,phone,availability,consultation_info,user_id,clinic_id)
                       VALUES(?,?,?,?,?,?,?,?)""",
                    (name, qualification, specialization, phone, availability, consultation_info, user_id, clinic_id),
                )
                self.conn.commit()
                self.audit("admin", "Doctor added", name)
                return True, "Doctor information saved." + (" Doctor login account created." if user_id else "")
            except sqlite3.IntegrityError:
                self.conn.rollback()
                return False, "Doctor username already exists."

    def get_doctor_id_for_user(self, user_id: int) -> int | None:
        with self.lock:
            self.cur.execute("SELECT id FROM doctors WHERE user_id=?", (user_id,))
            row = self.cur.fetchone()
            return row[0] if row else None

    def get_doctors(self, clinic_id: int | None = None) -> list[dict]:
        with self.lock:
            sql = """SELECT d.id, d.name, d.qualification, d.specialization, d.phone,
                            d.availability, d.consultation_info, d.clinic_id,
                            COALESCE(c.name, 'Main Centre'), COALESCE(c.area, ''),
                            COALESCE(u.username, '')
                     FROM doctors d
                     LEFT JOIN clinics c ON c.id = d.clinic_id
                     LEFT JOIN users u ON u.id = d.user_id"""
            params: list = []
            if clinic_id is not None:
                sql += " WHERE d.clinic_id=?"
                params.append(clinic_id)
            sql += " ORDER BY COALESCE(d.clinic_id, 9999), d.name"
            self.cur.execute(sql, params)
            return [
                {
                    "id": r[0],
                    "name": r[1],
                    "qualification": r[2] or "",
                    "specialization": r[3] or "",
                    "phone": r[4] or "",
                    "availability": r[5] or "",
                    "consultation_info": r[6] or "",
                    "clinic_id": r[7],
                    "clinic_name": r[8],
                    "clinic_area": r[9],
                    "username": r[10],
                }
                for r in self.cur.fetchall()
            ]

    def delete_doctor(self, doctor_id: int) -> tuple[bool, str]:
        with self.lock:
            self.cur.execute("SELECT user_id FROM doctors WHERE id=?", (doctor_id,))
            row = self.cur.fetchone()
            self.cur.execute("UPDATE appointments SET doctor_id=NULL WHERE doctor_id=?", (doctor_id,))
            if row and row[0]:
                self.cur.execute("UPDATE users SET role='disabled' WHERE id=?", (row[0],))
            self.cur.execute("DELETE FROM doctors WHERE id=?", (doctor_id,))
            self.conn.commit()
            self.audit("admin", "Doctor deleted", str(doctor_id))
            return True, "Doctor deleted."

    def save_inventory(self, item: str, quantity: str | int, unit: str, minimum: str | int) -> tuple[bool, str]:
        item = (item or "").strip()
        if not item:
            return False, "Enter item name."
        try:
            qty = int(quantity)
            min_stock = int(minimum)
            if qty < 0 or min_stock < 0:
                raise ValueError
        except (TypeError, ValueError):
            return False, "Quantity and minimum stock must be non-negative integers."
        with self.lock:
            self.cur.execute(
                """INSERT INTO inventory(item,quantity,unit,minimum) VALUES(?,?,?,?)
                   ON CONFLICT(item) DO UPDATE SET quantity=excluded.quantity,
                   unit=excluded.unit, minimum=excluded.minimum""",
                (item, qty, (unit or "").strip() or "units", min_stock),
            )
            self.conn.commit()
            self.audit("admin", "Inventory saved", f"{item}: {qty}")
            return True, "Inventory saved."

    def get_inventory(self) -> list[dict]:
        with self.lock:
            self.cur.execute("SELECT id,item,quantity,unit,minimum FROM inventory ORDER BY item")
            return [
                {
                    "id": r[0],
                    "item": r[1],
                    "quantity": r[2],
                    "unit": r[3],
                    "minimum": r[4],
                    "low_stock": r[2] <= r[4],
                }
                for r in self.cur.fetchall()
            ]

    def delete_inventory(self, item_id: int) -> tuple[bool, str]:
        with self.lock:
            self.cur.execute("SELECT item FROM inventory WHERE id=?", (item_id,))
            row = self.cur.fetchone()
            if not row:
                return False, "Inventory item not found."
            self.cur.execute("DELETE FROM inventory WHERE id=?", (item_id,))
            self.conn.commit()
            self.audit("admin", "Inventory deleted", row[0])
            return True, "Inventory item deleted."

    # ---------- Wellness, BMI, Health Insights, Analytics ----------
    @staticmethod
    def calculate_bmi(weight: float, height_cm: float) -> tuple[float, str]:
        bmi = weight / ((height_cm / 100) ** 2)
        if bmi < 18.5:
            category = "Underweight"
        elif bmi < 25:
            category = "Normal"
        elif bmi < 30:
            category = "Overweight"
        else:
            category = "Obese"
        return round(bmi, 1), category

    def get_wellness(self, user_id: int, date: str | None = None) -> tuple[int, int, float]:
        date = date or str(datetime.date.today())
        with self.lock:
            self.cur.execute("SELECT water, steps, sleep FROM wellness_log WHERE user_id=? AND date=?", (user_id, date))
            row = self.cur.fetchone()
            return row if row else (0, 0, 0.0)

    def change_water(self, user_id: int, delta: int) -> dict:
        with self.lock:
            water, steps, sleep = self.get_wellness(user_id)
            water = max(0, min(20, water + delta))
            self.cur.execute(
                "INSERT OR REPLACE INTO wellness_log(user_id,date,water,steps,sleep) VALUES(?,?,?,?,?)",
                (user_id, str(datetime.date.today()), water, steps, sleep),
            )
            self.conn.commit()
        return self.get_wellness_summary(user_id)

    def save_wellness(self, user_id: int, steps: str | int, sleep: str | float) -> tuple[bool, str, dict | None]:
        try:
            steps_val = int(steps)
            sleep_val = float(sleep)
        except (TypeError, ValueError):
            return False, "Steps must be a whole number and sleep must be a number.", None
        if not 0 <= steps_val <= 100000:
            return False, "Steps must be between 0 and 100000.", None
        if not 0 <= sleep_val <= 24:
            return False, "Sleep must be between 0 and 24 hours.", None
        with self.lock:
            water = self.get_wellness(user_id)[0]
            self.cur.execute(
                "INSERT OR REPLACE INTO wellness_log(user_id,date,water,steps,sleep) VALUES(?,?,?,?,?)",
                (user_id, str(datetime.date.today()), water, steps_val, sleep_val),
            )
            self.conn.commit()
        return True, "Today's log saved.", self.get_wellness_summary(user_id)

    @staticmethod
    def goals_met(water: int, steps: int, sleep: float) -> bool:
        return water >= WATER_GOAL and steps >= STEP_GOAL and sleep >= SLEEP_GOAL

    def get_wellness_streak(self, user_id: int) -> int:
        day = datetime.date.today()
        if not self.goals_met(*self.get_wellness(user_id, str(day))):
            day -= datetime.timedelta(days=1)
        streak = 0
        while self.goals_met(*self.get_wellness(user_id, str(day))):
            streak += 1
            day -= datetime.timedelta(days=1)
        return streak

    def get_wellness_summary(self, user_id: int) -> dict:
        water, steps, sleep = self.get_wellness(user_id)
        return {
            "water": water,
            "water_goal": WATER_GOAL,
            "steps": steps,
            "step_goal": STEP_GOAL,
            "sleep": sleep,
            "sleep_goal": SLEEP_GOAL,
            "goals_met": self.goals_met(water, steps, sleep),
            "streak": self.get_wellness_streak(user_id),
        }

    def get_health_insights(self, user_id: int) -> dict:
        with self.lock:
            self.cur.execute(
                """SELECT a.id, a.date FROM appointments a
                   WHERE a.user_id=? AND EXISTS (SELECT 1 FROM reports r WHERE r.appointment_id=a.id)
                   ORDER BY a.date DESC, a.id DESC LIMIT 1""",
                (user_id,),
            )
            latest = self.cur.fetchone()
            score_info = None
            tips: list[str] = []
            if latest:
                self.cur.execute("SELECT test_name, value, result FROM reports WHERE appointment_id=?", (latest[0],))
                rows = self.cur.fetchall()
                if rows:
                    normal = len([r for r in rows if r[2] == "Normal"])
                    abnormal = [(r[0], r[2]) for r in rows if r[2] != "Normal"]
                    score_info = {
                        "score": round(100 * normal / len(rows)),
                        "normal": normal,
                        "total": len(rows),
                        "date": latest[1],
                        "abnormal": [{"test": t, "result": res} for t, res in abnormal],
                    }
                    for t, res in abnormal:
                        tip = ADVICE.get((t, res), "Please discuss this result with your doctor.")
                        tips.append(f"{t} is {res.lower()}: {tip}")

            self.cur.execute(
                """SELECT DISTINCT r.test_name FROM reports r JOIN appointments a ON a.id=r.appointment_id
                   WHERE a.user_id=? ORDER BY r.test_name""",
                (user_id,),
            )
            tests = [r[0] for r in self.cur.fetchall()]
            trends = {}
            for t in tests:
                self.cur.execute(
                    """SELECT a.date, r.value FROM reports r JOIN appointments a ON a.id=r.appointment_id
                       WHERE a.user_id=? AND r.test_name=? ORDER BY a.date, a.id""",
                    (user_id, t),
                )
                unit, low, high = NORMAL.get(t, ("", None, None))
                trends[t] = {
                    "unit": unit,
                    "low": low,
                    "high": high,
                    "points": [{"date": d[5:], "full_date": d, "value": float(v)} for d, v in self.cur.fetchall()],
                }
            return {"score": score_info, "tips": tips, "tests": tests, "trends": trends}

    def compare_reports(self, user_id: int, id1: int, id2: int) -> dict | None:
        r1 = self.get_report(id1)
        r2 = self.get_report(id2)
        if not r1 or not r2:
            return None
        if r1["appointment"]["user_id"] != user_id or r2["appointment"]["user_id"] != user_id:
            return None
        m1 = {item["test"]: item for item in r1["items"]}
        m2 = {item["test"]: item for item in r2["items"]}
        common = [t for t in m1 if t in m2]
        rows = [
            {
                "test": t,
                "unit": m1[t]["unit"],
                "range": m1[t]["range"],
                "v1": m1[t]["value"],
                "r1": m1[t]["result"],
                "v2": m2[t]["value"],
                "r2": m2[t]["result"],
            }
            for t in common
        ]
        return {
            "first": r1["appointment"],
            "second": r2["appointment"],
            "rows": rows,
        }

    def get_admin_summary(self) -> dict:
        with self.lock:
            self.cur.execute("SELECT COUNT(*) FROM users WHERE role='patient'")
            patients = self.cur.fetchone()[0]
            self.cur.execute("SELECT COUNT(*) FROM appointments")
            total = self.cur.fetchone()[0]
            self.cur.execute("SELECT COUNT(*) FROM appointments WHERE status='Completed'")
            done = self.cur.fetchone()[0]
            self.cur.execute("SELECT COALESCE(SUM(amount),0) FROM appointments WHERE paid=1")
            income = float(self.cur.fetchone()[0] or 0)
            self.cur.execute("SELECT AVG(rating) FROM appointments WHERE rating IS NOT NULL")
            avg = self.cur.fetchone()[0]
            self.cur.execute("SELECT package, COUNT(*) FROM appointments WHERE status!='Cancelled' GROUP BY package")
            by_package = [{"package": p, "count": c} for p, c in self.cur.fetchall()]
            self.cur.execute("SELECT status, COUNT(*) FROM appointments GROUP BY status")
            by_status = dict(self.cur.fetchall())
            self.cur.execute(
                """SELECT date, SUM(amount) FROM appointments WHERE paid=1
                   GROUP BY date ORDER BY date DESC LIMIT 10"""
            )
            rev = [{"date": d[5:], "full_date": d, "amount": float(t)} for d, t in reversed(self.cur.fetchall())]
            return {
                "patients": patients,
                "total": total,
                "completed": done,
                "income": income,
                "avg_rating": round(float(avg), 1) if avg is not None else None,
                "by_package": by_package,
                "by_status": {s: by_status.get(s, 0) for s in ("Booked", "Confirmed", "Completed", "Cancelled")},
                "revenue_by_date": rev,
            }

    def get_calendar_month(self, year_month: str) -> tuple[bool, str, list[dict]]:
        try:
            year, month = map(int, (year_month or "").split("-"))
            datetime.date(year, month, 1)
        except Exception:
            return False, "Enter month as YYYY-MM.", []
        with self.lock:
            self.cur.execute(
                """SELECT date, COUNT(*), GROUP_CONCAT(u.name||' - '||a.slot||' ('||a.status||')', '; ')
                   FROM appointments a JOIN users u ON u.id=a.user_id
                   WHERE date LIKE ? AND status!='Cancelled' GROUP BY date ORDER BY date""",
                (f"{year:04d}-{month:02d}%",),
            )
            rows = [{"date": r[0], "count": r[1], "details": r[2] or ""} for r in self.cur.fetchall()]
            return True, "", rows

    # ---------- Exports (in-memory bytes) ----------
    def export_report_txt_bytes(self, appt_id: int) -> bytes | None:
        rep = self.get_report(appt_id)
        if not rep:
            return None
        a = rep["appointment"]
        lines = [
            "HEALTH CHECK-UP REPORT",
            "=" * 46,
            f"Patient : {a['patient_name']}",
            f"Clinic  : {a['clinic_name']}",
            f"Package : {a['package']}",
            f"Date    : {a['date']} ({a['slot']})",
            f"Doctor  : {a['doctor_name']}",
            f"Staff   : {a['staff_name']}",
            "-" * 46,
        ]
        for item in rep["items"]:
            lines.append(f"{item['test']:<16}{item['value']:<8}{item['unit']:<8}({item['range']})  {item['result']}")
        lines.extend([
            "-" * 46,
            "Staff remarks: " + (a["remarks"] or "-"),
            "",
            "Health Check-Up Report. Reference ranges are for informational review with your doctor.",
        ])
        return ("\n".join(lines) + "\n").encode("utf-8")

    def export_report_pdf_bytes(self, appt_id: int) -> bytes | None:
        rep = self.get_report(appt_id)
        if not rep:
            return None
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas

        a = rep["appointment"]
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=letter)
        width, height = letter
        y = height - 55
        c.setFont("Helvetica-Bold", 18)
        c.drawString(50, y, "HEALTH CHECK-UP REPORT")
        y -= 30
        c.setFont("Helvetica", 11)
        for line in [
            f"Patient: {a['patient_name']}",
            f"Appointment ID: {appt_id}",
            f"Token: {a['token']}",
            f"Clinic: {a['clinic_name']}",
            f"Package: {a['package']}",
            f"Date / Time: {a['date']} / {a['slot']}",
            f"Doctor: {a['doctor_name']}",
            f"Staff: {a['staff_name']}",
        ]:
            c.drawString(50, y, line)
            y -= 18
        y -= 8
        c.setFont("Helvetica-Bold", 11)
        c.drawString(50, y, "Test")
        c.drawString(190, y, "Value")
        c.drawString(260, y, "Unit")
        c.drawString(340, y, "Reference range")
        c.drawString(455, y, "Result")
        y -= 18
        c.setFont("Helvetica", 10)
        for item in rep["items"]:
            c.drawString(50, y, item["test"])
            c.drawString(190, y, str(item["value"]))
            c.drawString(260, y, item["unit"])
            c.drawString(340, y, item["range"])
            c.drawString(455, y, item["result"])
            y -= 17
            if y < 90:
                c.showPage()
                y = height - 55
                c.setFont("Helvetica", 10)
        y -= 12
        c.drawString(50, y, "Staff remarks: " + (a["remarks"] or "-"))
        y -= 25
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(50, y, "Health Check-Up Report. Reference values are for informational review with your doctor.")
        c.save()
        return buf.getvalue()

    def export_bill_txt_bytes(self, appt_id: int) -> bytes | None:
        a = self.get_appointment_dict(appt_id)
        if not a:
            return None
        with self.lock:
            self.cur.execute("SELECT phone FROM users WHERE id=?", (a["user_id"],))
            row = self.cur.fetchone()
            phone = row[0] if row else ""
        lines = [
            "HEALTH CHECK-UP INVOICE",
            "=" * 44,
            f"Invoice/Appointment: {appt_id}",
            f"Token: {a['token']}",
            f"Patient: {a['patient_name']}",
            f"Phone: {phone or '-'}",
            f"Clinic: {a['clinic_name']}",
            f"Clinic address: {a['clinic_address'] or '-'}",
            f"Clinic phone: {a['clinic_phone'] or '-'}",
            f"Package: {a['package']}",
            f"Appointment: {a['date']} - {a['slot']}",
            f"Status: {a['status']}",
            f"Service mode: {a['service_mode']}",
        ]
        if a["service_mode"] == "Home Collection":
            lines.append(f"Collection address: {a['service_address'] or 'Not provided'}")
            lines.append(f"Home collection fee: Rs. {a['home_collection_fee']:.2f}")
        subtotal = a["amount"] + a["discount_amount"]
        lines.extend([
            f"Subtotal: Rs. {subtotal:.2f}",
            f"Discount ({a['discount_code'] or 'None'}): Rs. {a['discount_amount']:.2f}",
            f"Total: Rs. {a['amount']:.2f}",
            f"Payment status: {'PAID' if a['paid'] else 'UNPAID'}",
            f"Payment method: {a['payment_method'] or 'Not recorded'}",
            "",
            "Thank you for choosing Health Check-Up System.",
        ])
        return ("\n".join(lines) + "\n").encode("utf-8")

    def export_receipt_txt_bytes(self, appt_id: int) -> bytes | None:
        bill = self.export_bill_txt_bytes(appt_id)
        if bill is None:
            return None
        a = self.get_appointment_dict(appt_id)
        extra = (
            f"\nPAYMENT RECEIPT\n"
            f"Payment received: {'YES' if a['paid'] else 'NO'}\n"
            f"Payment method: {a['payment_method'] or 'Not recorded'}\n"
        )
        return bill + extra.encode("utf-8")

    def export_bill_pdf_bytes(self, appt_id: int) -> bytes | None:
        a = self.get_appointment_dict(appt_id)
        if not a:
            return None
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas

        with self.lock:
            self.cur.execute("SELECT phone FROM users WHERE id=?", (a["user_id"],))
            row = self.cur.fetchone()
            phone = row[0] if row else ""
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=letter)
        _, h = letter
        y = h - 60
        c.setFont("Helvetica-Bold", 20)
        c.drawString(50, y, "HEALTH CHECK-UP BILL")
        y -= 35
        c.setFont("Helvetica", 11)
        for line in [
            f"Bill / Appointment ID: {appt_id}",
            f"Token: {a['token']}",
            f"Patient: {a['patient_name']}",
            f"Phone: {phone or '-'}",
            f"Clinic: {a['clinic_name']}",
            f"Clinic address: {a['clinic_address'] or '-'}",
            f"Package: {a['package']}",
            f"Appointment: {a['date']} - {a['slot']}",
            f"Status: {a['status']}",
            f"Service mode: {a['service_mode']}",
        ]:
            c.drawString(50, y, line)
            y -= 20
        if a["service_mode"] == "Home Collection":
            c.drawString(50, y, f"Collection address: {a['service_address'] or 'Not provided'}")
            y -= 20
            c.drawString(50, y, f"Home collection fee: Rs. {a['home_collection_fee']:.2f}")
            y -= 20
        y -= 10
        c.setFont("Helvetica-Bold", 13)
        c.drawString(50, y, "Description")
        c.drawString(400, y, "Amount (INR)")
        y -= 22
        c.setFont("Helvetica", 12)
        pkg_base = a["amount"] + a["discount_amount"] - a["home_collection_fee"]
        c.drawString(50, y, a["package"] + " package")
        c.drawString(400, y, f"{pkg_base:.2f}")
        y -= 22
        if a["home_collection_fee"] > 0:
            c.drawString(50, y, "Home sample collection fee")
            c.drawString(400, y, f"{a['home_collection_fee']:.2f}")
            y -= 22
        c.setFont("Helvetica", 11)
        c.drawString(50, y, f"Discount: {a['discount_code'] or 'None'}")
        c.drawString(400, y, f"-{a['discount_amount']:.2f}")
        y -= 24
        c.setFont("Helvetica-Bold", 12)
        c.drawString(50, y, "Total")
        c.drawString(400, y, f"Rs. {a['amount']:.2f}")
        y -= 25
        c.drawString(50, y, "Payment status: " + ("PAID" if a["paid"] else "UNPAID"))
        y -= 18
        c.drawString(50, y, "Payment method: " + (a["payment_method"] or "Not recorded"))
        y -= 45
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(50, y, "Thank you for choosing Health Check-Up System.")
        c.save()
        return buf.getvalue()

    def export_qr_png_bytes(self, appt_id: int) -> bytes | None:
        a = self.get_appointment_dict(appt_id)
        if not a:
            return None
        import qrcode

        img = qrcode.make(f"Health Check-Up|Appointment:{appt_id}|Token:{a['token']}")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def _get_export_rows(self) -> tuple[list[str], list[tuple]]:
        headers = [
            "ID", "Patient", "Package", "Date", "Slot", "Status", "Amount", "Bill",
            "Payment Method", "Coupon", "Discount", "Assigned Staff", "Doctor",
            "Service Mode", "Collection Address", "Clinic",
        ]
        with self.lock:
            self.cur.execute(
                """SELECT a.id,u.name,a.package,a.date,a.slot,a.status,a.amount,
                   CASE WHEN a.paid=1 THEN 'Paid' ELSE 'Unpaid' END,COALESCE(a.payment_method,''),
                   COALESCE(a.discount_code,''),COALESCE(a.discount_amount,0),
                   COALESCE(s.name,'Not assigned'),COALESCE(d.name,'Not assigned'),
                   COALESCE(a.service_mode,'Clinic'),COALESCE(a.service_address,''),COALESCE(cl.name,'-')
                   FROM appointments a JOIN users u ON u.id=a.user_id
                   LEFT JOIN staff s ON s.id=a.staff_id
                   LEFT JOIN doctors d ON d.id=a.doctor_id
                   LEFT JOIN clinics cl ON cl.id=a.clinic_id
                   ORDER BY a.date DESC, a.id DESC"""
            )
            return headers, self.cur.fetchall()

    def export_appointments_csv_bytes(self) -> bytes:
        headers, rows = self._get_export_rows()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(headers)
        writer.writerows(rows)
        return buf.getvalue().encode("utf-8-sig")

    def export_appointments_xlsx_bytes(self) -> bytes:
        headers, rows = self._get_export_rows()
        try:
            from openpyxl import Workbook

            wb = Workbook()
            ws = wb.active
            ws.title = "Appointments"
            ws.append(headers)
            for row in rows:
                ws.append(list(row))
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for col in ws.columns:
                letter = col[0].column_letter
                ws.column_dimensions[letter].width = min(max(max(len(str(c.value or "")) for c in col) + 2, 12), 32)
            buf = io.BytesIO()
            wb.save(buf)
            return buf.getvalue()
        except ImportError:
            return self._build_minimal_xlsx(headers, rows)

    @staticmethod
    def _build_minimal_xlsx(headers: list[str], rows: list[tuple]) -> bytes:
        """Pure-Python minimal XLSX generator when openpyxl is not installed."""
        all_rows = [headers] + [list(r) for r in rows]

        def col_name(idx: int) -> str:
            res = ""
            n = idx + 1
            while n > 0:
                n, rem = divmod(n - 1, 26)
                res = chr(65 + rem) + res
            return res

        sheet_rows = []
        for r_idx, row in enumerate(all_rows, 1):
            cells = []
            for c_idx, val in enumerate(row):
                ref = f"{col_name(c_idx)}{r_idx}"
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    cells.append(f'<c r="{ref}" t="n"><v>{val}</v></c>')
                else:
                    text = xml_escape(str(val if val is not None else ""))
                    cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>')
            sheet_rows.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

        sheet_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetData>{"".join(sheet_rows)}</sheetData>'
            '</worksheet>'
        )
        workbook_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Appointments" sheetId="1" r:id="rId1"/></sheets>'
            '</workbook>'
        )
        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '</Types>'
        )
        rels_root = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>'
        )
        rels_wb = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '</Relationships>'
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", content_types)
            zf.writestr("_rels/.rels", rels_root)
            zf.writestr("xl/workbook.xml", workbook_xml)
            zf.writestr("xl/_rels/workbook.xml.rels", rels_wb)
            zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        return buf.getvalue()

    def backup_database_bytes(self) -> bytes:
        fd, tmp_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            with self.lock:
                dest = sqlite3.connect(tmp_path)
                try:
                    self.conn.backup(dest)
                finally:
                    dest.close()
            self.audit("admin", "Database backup")
            with open(tmp_path, "rb") as f:
                return f.read()
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
