# Health Check-Up System - Mini Project (Version 2)
# Front-end : Tkinter       Back-end : Python + SQLite
# Admin login -> username: admin , password: admin123

import sqlite3
import hashlib
import hmac
import datetime
import random
import csv
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# ------------------------------------------------------------
# 1. DATA
# ------------------------------------------------------------
DB_FILE = "health_v2.db"
SLOTS = ["09:00 AM", "10:00 AM", "11:00 AM", "12:00 PM", "02:00 PM", "03:00 PM", "04:00 PM"]
MAX_PER_SLOT = 3          # maximum patients in one time slot
HOME_COLLECTION_FEE = 350  # prototype fee for at-home collection

# test name -> (unit, low, high)
NORMAL = {
    "Hemoglobin": ("g/dL", 12, 17), "Blood Sugar": ("mg/dL", 70, 100),
    "Cholesterol": ("mg/dL", 0, 200), "Triglycerides": ("mg/dL", 0, 150),
    "Blood Pressure": ("mmHg", 90, 120), "HbA1c": ("%", 4, 5.6),
    "Creatinine": ("mg/dL", 0.6, 1.3), "TSH": ("mIU/L", 0.4, 4.0), "Vitamin D": ("ng/mL", 20, 50), "ALT": ("U/L", 7, 56), "AST": ("U/L", 10, 40), "Uric Acid": ("mg/dL", 2.5, 7.0), "Calcium": ("mg/dL", 8.5, 10.5), "ECG": ("score", 0, 1),
}

# In this prototype, blood-sample tests are marked home-collection eligible. ECG requires clinic equipment.
HOME_COLLECTION_TESTS = set(NORMAL) - {"ECG"}
CLINIC_ONLY_TESTS = set(NORMAL) - HOME_COLLECTION_TESTS

# name, price, tests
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

# ------------------------------------------------------------
# 2. BACK-END (database + functions)
# ------------------------------------------------------------
conn = sqlite3.connect(DB_FILE)
cur = conn.cursor()


def hash_password(password):
    # PBKDF2 with per-password salt; format: pbkdf2$salt$hash
    salt = os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()
    return f"pbkdf2${salt}${digest}"


def verify_password(stored, password):
    if not stored:
        return False
    if stored.startswith("pbkdf2$"):
        try:
            _, salt, digest = stored.split("$", 2)
            candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()
            return hmac.compare_digest(candidate, digest)
        except Exception:
            return False
    # Legacy SHA-256 migration for databases created by older prototype versions.
    return hmac.compare_digest(stored, hashlib.sha256(password.encode()).hexdigest())


def create_tables():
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
                   remarks TEXT, rating INTEGER, feedback TEXT, payment_method TEXT, discount_code TEXT, discount_amount REAL DEFAULT 0, staff_id INTEGER, service_mode TEXT DEFAULT 'Clinic', service_address TEXT, home_collection_fee REAL DEFAULT 0)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS reports(
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   appointment_id INTEGER, test_name TEXT, value REAL, result TEXT)""")
    cur.execute("SELECT * FROM users WHERE role='admin'")
    if cur.fetchone() is None:
        cur.execute("INSERT INTO users(name,username,password,role) VALUES(?,?,?,?)",
                    ("Administrator", "admin", hash_password("admin123"), "admin"))
    cur.execute("SELECT COUNT(*) FROM packages")
    if cur.fetchone()[0] == 0:
        cur.executemany("INSERT INTO packages(name,price,tests) VALUES(?,?,?)", DEFAULT_PACKAGES)

    # Extra tables for expanded prototype features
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
        specialization TEXT, phone TEXT, availability TEXT, consultation_info TEXT, user_id INTEGER)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS medical_history(
        user_id INTEGER PRIMARY KEY, details TEXT DEFAULT '', updated_at TEXT)""")
    # Migrate older databases without deleting existing data
    for table, column, definition in [
        ("appointments", "token", "TEXT"),
        ("users", "preferred_language", "TEXT DEFAULT 'English'"),
        ("appointments", "payment_method", "TEXT"),
        ("appointments", "discount_code", "TEXT"),
        ("appointments", "discount_amount", "REAL DEFAULT 0"),
        ("appointments", "staff_id", "INTEGER"),
        ("appointments", "doctor_id", "INTEGER"),
        ("doctors", "user_id", "INTEGER"),
        ("appointments", "service_mode", "TEXT DEFAULT 'Clinic'"),
        ("appointments", "service_address", "TEXT"),
        ("appointments", "home_collection_fee", "REAL DEFAULT 0"),
    ]:
        cur.execute(f"PRAGMA table_info({table})")
        existing = [row[1] for row in cur.fetchall()]
        if column not in existing:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    conn.commit()




def reset_password(username, phone, new_password, confirm):
    cur.execute("SELECT id FROM users WHERE username=? AND phone=? AND role='patient'", (username.strip(), phone.strip()))
    row = cur.fetchone()
    if not row: return False, "Username and registered phone number do not match."
    if len(new_password) < 8: return False, "Password must be at least 8 characters."
    if new_password != confirm: return False, "Passwords do not match."
    cur.execute("UPDATE users SET password=? WHERE id=?", (hash_password(new_password), row[0]))
    conn.commit()
    return True, "Password reset successfully."

def calculate_discount(code, amount):
    return round(float(amount)*0.10, 2) if code.strip().upper()=="HEALTH10" else 0.0

def get_package_comparison():
    packages=get_packages()
    tests=sorted({t for _,_,s in packages for t in s.split(",") if t})
    return packages,tests

def export_bill_txt(appt_id, path):
    cur.execute("""SELECT u.name,u.phone,a.package,a.date,a.slot,a.amount,a.paid,a.status,
                   a.payment_method,a.discount_code,a.discount_amount,a.service_mode,a.service_address,a.home_collection_fee
                   FROM appointments a JOIN users u ON u.id=a.user_id WHERE a.id=?""",(appt_id,))
    row=cur.fetchone()
    if not row:return
    name,phone,package,date,slot,amount,paid,status,payment,code,discount,service_mode,service_address,home_fee=row
    with open(path,"w",encoding="utf-8") as f:
        f.write("HEALTH CHECK-UP INVOICE\n"+"="*44+"\n")
        f.write(f"Invoice/Appointment: {appt_id}\nToken: {get_token(appt_id)}\nPatient: {name}\nPhone: {phone}\n")
        _cn, _ca, _cp = get_appointment_clinic(appt_id)
        f.write(f"Clinic: {_cn}\nClinic address: {_ca or '-'}\nClinic phone: {_cp or '-'}\n")
        f.write(f"Package: {package}\nAppointment: {date} - {slot}\nStatus: {status}\nService mode: {service_mode or 'Clinic'}\n")
        if service_mode == "Home Collection": f.write(f"Collection address: {service_address or 'Not provided'}\nHome collection fee: Rs. {float(home_fee or 0):.2f}\n")
        f.write(f"Subtotal: Rs. {float(amount)+float(discount or 0):.2f}\nDiscount ({code or 'None'}): Rs. {float(discount or 0):.2f}\n")
        f.write(f"Total: Rs. {float(amount):.2f}\nPayment status: {'PAID' if paid else 'UNPAID'}\nPayment method: {payment or 'Not recorded'}\n\nPrototype invoice - no real payment processing.\n")

# ---------- users ----------
def register_user(name, username, password, age, phone):
    if name == "" or username == "" or password == "":
        return False, "Please fill all the fields."
    if len(password) < 8:
        return False, "Password must be at least 8 characters."
    if not age.isdigit() or not 0 < int(age) < 120:
        return False, "Enter a valid age."
    if len(phone) != 10 or not phone.isdigit():
        return False, "Phone number must be 10 digits."
    try:
        cur.execute("INSERT INTO users(name,username,password,role,age,phone) VALUES(?,?,?,?,?,?)",
                    (name, username, hash_password(password), "patient", int(age), phone))
        conn.commit()
        audit(username, "Patient registered", name)
        return True, "Registration successful."
    except sqlite3.IntegrityError:
        return False, "Username already exists."


def login_user(username, password):
    cur.execute("SELECT id, name, role, password FROM users WHERE username=?", (username,))
    row = cur.fetchone()
    if not row or not verify_password(row[3], password):
        return None
    # Upgrade old SHA-256 hashes to salted PBKDF2 after successful login.
    if not row[3].startswith("pbkdf2$"):
        cur.execute("UPDATE users SET password=? WHERE id=?", (hash_password(password), row[0]))
        conn.commit()
    return row[0], row[1], row[2]


def change_password(user_id, old, new, confirm):
    cur.execute("SELECT password FROM users WHERE id=?", (user_id,))
    row = cur.fetchone()
    if row is None or not verify_password(row[0], old):
        return False, "Old password is wrong."
    if len(new) < 8:
        return False, "New password must be at least 8 characters."
    if new != confirm:
        return False, "New password and confirm password do not match."
    cur.execute("UPDATE users SET password=? WHERE id=?", (hash_password(new), user_id))
    conn.commit()
    return True, "Password changed successfully."


def search_patients(text):
    q=(text or "").strip()
    cur.execute("SELECT id, name, username, age, phone FROM users WHERE role='patient' AND (name LIKE ? OR username LIKE ? OR phone LIKE ? OR CAST(id AS TEXT) LIKE ?) ORDER BY id DESC",
                (f"%{q}%",f"%{q}%",f"%{q}%",f"%{q}%"))
    return cur.fetchall()


# ---------- packages ----------
def get_packages():
    cur.execute("SELECT name, price, tests FROM packages ORDER BY price")
    return cur.fetchall()


def get_package(name):
    cur.execute("SELECT price, tests FROM packages WHERE name=?", (name,))
    row = cur.fetchone()
    if row is None:
        return None
    return row[0], row[1].split(",")


def save_package(name, price, tests):
    # adds a new package, or updates it if the name already exists
    if name == "":
        return False, "Enter package name."
    try:
        price = float(price)
    except ValueError:
        return False, "Price must be a number."
    if price <= 0:
        return False, "Price must be greater than 0."
    if len(tests) == 0:
        return False, "Select at least one test."
    cur.execute("SELECT id FROM packages WHERE name=?", (name,))
    if cur.fetchone() is None:
        cur.execute("INSERT INTO packages(name,price,tests) VALUES(?,?,?)", (name, price, ",".join(tests)))
        msg = "Package added."
        offer_package_everywhere(name, price)
    else:
        cur.execute("UPDATE packages SET price=?, tests=? WHERE name=?", (price, ",".join(tests), name))
        msg = "Package updated."
    conn.commit()
    audit("admin", "Package saved", f"{name}: {price}")
    return True, msg


def delete_package(name):
    cur.execute("SELECT COUNT(*) FROM appointments WHERE package=? AND status!='Cancelled'", (name,))
    if cur.fetchone()[0]:
        return False, "This package has active or completed appointments and cannot be deleted."
    cur.execute("DELETE FROM packages WHERE name=?", (name,))
    cur.execute("DELETE FROM clinic_prices WHERE package=?", (name,))
    conn.commit(); audit("admin", "Package deleted", name)
    return True, "Package deleted."


# ---------- appointments ----------
def get_slot_availability(date, ignore_id=0, clinic_id=None):
    """Return per-slot occupancy and availability for a selected date."""
    try:
        d = datetime.datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        return [(slot, 0, MAX_PER_SLOT, "Invalid date") for slot in SLOTS]
    today = datetime.date.today()
    rows = []
    for slot in SLOTS:
        booked = slot_count(date, slot, ignore_id, clinic_id)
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
        rows.append((slot, booked, remaining, state))
    return rows


def check_slot(date, slot, ignore_id=0, clinic_id=None):
    # returns "" if everything is fine, otherwise an error message
    try:
        d = datetime.datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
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
    if slot_count(date, slot, ignore_id, clinic_id) >= MAX_PER_SLOT:
        return "This slot is full. Please choose another slot."
    return ""


def package_home_eligible(package):
    pk = get_package(package)
    if not pk:
        return False, []
    tests = [t.strip() for t in pk[1] if t.strip()]
    clinic_only = [t for t in tests if t not in HOME_COLLECTION_TESTS]
    return len(clinic_only) == 0, clinic_only

def get_package_service_prices(package, clinic_id=None):
    pk = get_package(package)
    if not pk:
        return None
    eligible, _ = package_home_eligible(package)
    base = float(pk[0])
    if clinic_id is not None:
        base = get_clinic_price(clinic_id, package) or base
    return {"clinic": base, "home": base + HOME_COLLECTION_FEE if eligible else None, "home_fee": HOME_COLLECTION_FEE if eligible else None}

def book_appointment(user_id, package, date, slot, coupon="", service_mode="Clinic", service_address="", clinic_id=None):
    pk = get_package(package)
    if pk is None:
        return False, "Please select a package."
    clinic_name = ""
    if clinic_id is not None:
        clinic = get_clinic(clinic_id)
        clinic_price = get_clinic_price(clinic_id, package)
        if clinic is None or clinic_price is None:
            return False, "This clinic does not offer the selected package. Please choose another clinic or package."
        pk = (clinic_price, pk[1])            # use this clinic's price
        clinic_name = clinic[1]
    if coupon.strip() and coupon.strip().upper() != "HEALTH10":
        return False, "Invalid coupon code. Use HEALTH10 for 10% off."
    service_mode = service_mode.strip() or "Clinic"
    if service_mode not in ("Clinic", "Home Collection"):
        return False, "Select Clinic or Home Collection."
    home_fee = 0.0
    if service_mode == "Home Collection":
        eligible, clinic_only = package_home_eligible(package)
        if not eligible:
            return False, "This package includes clinic-only tests: " + ", ".join(clinic_only) + ". Please select Clinic service."
        if not service_address.strip():
            return False, "Enter the address for home sample collection."
        home_fee = HOME_COLLECTION_FEE
    error = check_slot(date, slot, 0, clinic_id)
    if error != "":
        return False, error
    discount=calculate_discount(coupon,pk[0]); total=round(float(pk[0])-discount+home_fee,2)
    cur.execute("INSERT INTO appointments(user_id,package,date,slot,amount,token,discount_code,discount_amount,service_mode,service_address,home_collection_fee) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (user_id,package,date,slot,total,"PENDING",coupon.strip().upper() if discount else "",discount,service_mode,service_address.strip() if service_mode == "Home Collection" else "",home_fee))
    appt_id = cur.lastrowid
    token = f"HC-{appt_id:04d}"
    cur.execute("UPDATE appointments SET token=? WHERE id=?", (token, appt_id))
    cur.execute("UPDATE appointments SET clinic_id=? WHERE id=?", (clinic_id, appt_id))
    audit(str(user_id), "Appointment booked", f"Appointment {appt_id}; token {token}; service {service_mode}")
    notify(user_id, f"Appointment {token} booked for {date} at {slot}. Total Rs. {total:.2f}.")
    conn.commit()
    mode_note = f" Home collection fee: Rs. {home_fee:.2f}." if home_fee else ""
    clinic_note = f" Clinic: {clinic_name}." if clinic_name else ""
    return True, f"Appointment booked. Token: {token}.{clinic_note} Service: {service_mode}. Total: Rs. {total:.2f}.{mode_note}"

def get_appointment(appt_id):
    # returns (package, status, remarks, rating, patient name, date, slot)
    cur.execute("""SELECT a.package, a.status, a.remarks, a.rating, u.name, a.date, a.slot
                   FROM appointments a JOIN users u ON u.id=a.user_id WHERE a.id=?""", (appt_id,))
    return cur.fetchone()


def get_appointments(user_id=None, status=None):
    sql = """SELECT a.id, u.name, a.package, a.date, a.slot, a.status, a.amount,
             CASE WHEN a.status='Cancelled' THEN '-'
                  WHEN a.paid=1 THEN 'Paid' ELSE 'Unpaid' END
             , COALESCE(a.service_mode, 'Clinic'), COALESCE(c.name, '-')
             FROM appointments a JOIN users u ON u.id = a.user_id LEFT JOIN clinics c ON c.id = a.clinic_id"""
    conditions, params = [], []
    if user_id:
        conditions.append("a.user_id=?")
        params.append(user_id)
    if status and status != "All":
        conditions.append("a.status=?")
        params.append(status)
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY a.date DESC, a.id DESC"
    cur.execute(sql, params)
    return cur.fetchall()


def cancel_appointment(appt_id):
    info = get_appointment(appt_id)
    if not info:
        return False, "Appointment not found."
    if info[1] not in ("Booked", "Confirmed"):
        return False, "Only booked or confirmed appointments can be cancelled."
    cur.execute("UPDATE appointments SET status='Cancelled' WHERE id=?", (appt_id,))
    audit("system", "Appointment cancelled", str(appt_id))
    conn.commit()
    return True, "Appointment cancelled."


def reschedule_appointment(appt_id, date, slot):
    info = get_appointment(appt_id)
    if not info:
        return False, "Appointment not found."
    if info[1] not in ("Booked", "Confirmed"):
        return False, "Only booked or confirmed appointments can be rescheduled."
    error = check_slot(date, slot, appt_id, get_appointment_clinic_id(appt_id))
    if error != "":
        return False, error
    cur.execute("SELECT staff_id, doctor_id FROM appointments WHERE id=?", (appt_id,))
    staff_id, doctor_id = cur.fetchone()
    if staff_id:
        cur.execute("SELECT COUNT(*) FROM appointments WHERE staff_id=? AND date=? AND slot=? AND status!='Cancelled' AND id!=?",
                    (staff_id, date, slot, appt_id))
        if cur.fetchone()[0]:
            return False, "Assigned staff member is already scheduled for this time slot. Reassign staff or choose another slot."
    if doctor_id:
        cur.execute("SELECT COUNT(*) FROM appointments WHERE doctor_id=? AND date=? AND slot=? AND status!='Cancelled' AND id!=?",
                    (doctor_id, date, slot, appt_id))
        if cur.fetchone()[0]:
            return False, "Assigned doctor is already scheduled for this time slot. Reassign doctor or choose another slot."
    cur.execute("UPDATE appointments SET date=?, slot=? WHERE id=?", (date, slot, appt_id))
    audit("system", "Appointment rescheduled", f"{appt_id} -> {date} {slot}")
    notify_for_appointment(appt_id, f"Appointment #{appt_id} moved to {date} at {slot}.")
    conn.commit()
    return True, "Appointment rescheduled."


def update_appointment_status(appt_id, new_status):
    allowed = {"Booked", "Confirmed", "Completed", "Cancelled"}
    if new_status not in allowed:
        return False, "Invalid status."
    cur.execute("SELECT status FROM appointments WHERE id=?", (appt_id,))
    row = cur.fetchone()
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
    cur.execute("UPDATE appointments SET status=? WHERE id=?", (new_status, appt_id))
    audit("admin", "Appointment status updated", f"{appt_id}: {current} -> {new_status}")
    if new_status == "Confirmed":
        notify_for_appointment(appt_id, f"Your appointment #{appt_id} has been confirmed.")
    elif new_status == "Cancelled":
        notify_for_appointment(appt_id, f"Your appointment #{appt_id} was cancelled by the centre.")
    conn.commit()
    return True, "Appointment status updated."

def mark_paid(appt_id, payment_method):
    if payment_method not in ("Cash","UPI","Card"):
        return False,"Choose Cash, UPI, or Card."
    cur.execute("SELECT status,paid FROM appointments WHERE id=?",(appt_id,))
    row=cur.fetchone()
    if not row: return False,"Appointment not found."
    if row[0]=="Cancelled": return False,"Cancelled appointment cannot be paid."
    if row[1]: return False,"Payment is already recorded."
    cur.execute("UPDATE appointments SET paid=1,payment_method=? WHERE id=?", (payment_method,appt_id))
    audit("admin","Bill marked paid",f"{appt_id} via {payment_method}")
    notify_for_appointment(appt_id, f"Payment received for appointment #{appt_id} via {payment_method}.")
    conn.commit(); return True,"Payment recorded."



def search_appointments(text, status="All"):
    q=(text or "").strip()
    sql="""SELECT a.id,u.name,a.package,a.date,a.slot,a.status,a.amount,
           CASE WHEN a.status='Cancelled' THEN '-' WHEN a.paid=1 THEN 'Paid' ELSE 'Unpaid' END,
           COALESCE(a.service_mode,'Clinic'), COALESCE(c.name,'-')
           FROM appointments a JOIN users u ON u.id=a.user_id LEFT JOIN clinics c ON c.id=a.clinic_id WHERE 1=1"""
    params=[]
    if status and status!="All": sql += " AND a.status=?"; params.append(status)
    if q:
        sql += " AND (u.name LIKE ? OR u.username LIKE ? OR CAST(a.id AS TEXT) LIKE ? OR a.token LIKE ?)"
        params.extend([f"%{q}%"]*4)
    sql += " ORDER BY a.date DESC,a.id DESC"
    cur.execute(sql,params); return cur.fetchall()

def assign_staff(appt_id, staff_id):
    cur.execute("SELECT status FROM appointments WHERE id=?",(appt_id,))
    row=cur.fetchone()
    if not row: return False,"Appointment not found."
    if row[0]=="Cancelled": return False,"Cannot assign staff to a cancelled appointment."
    cur.execute("SELECT id FROM staff WHERE id=?",(staff_id,))
    if cur.fetchone() is None: return False,"Selected staff member does not exist."
    cur.execute("SELECT date,slot FROM appointments WHERE id=?",(appt_id,)); date,slot=cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM appointments WHERE staff_id=? AND date=? AND slot=? AND status!='Cancelled' AND id!=?",(staff_id,date,slot,appt_id))
    if cur.fetchone()[0]: return False,"This staff member is already assigned to another appointment in this time slot."
    cur.execute("UPDATE appointments SET staff_id=? WHERE id=?",(staff_id,appt_id))
    audit("admin","Staff assigned",f"Appointment {appt_id}; staff {staff_id}")
    conn.commit(); return True,"Staff assigned successfully."

def get_assigned_staff(appt_id):
    cur.execute("SELECT s.name,s.role FROM appointments a LEFT JOIN staff s ON s.id=a.staff_id WHERE a.id=?",(appt_id,))
    row=cur.fetchone(); return row if row and row[0] else ("Not assigned","")


def assign_doctor(appt_id, doctor_id):
    cur.execute("SELECT status FROM appointments WHERE id=?", (appt_id,))
    row=cur.fetchone()
    if not row: return False, "Appointment not found."
    if row[0] == "Cancelled": return False, "Cannot assign a doctor to a cancelled appointment."
    cur.execute("SELECT id FROM doctors WHERE id=?", (doctor_id,))
    if not cur.fetchone(): return False, "Doctor does not exist."
    cur.execute("SELECT date,slot FROM appointments WHERE id=?",(appt_id,)); date,slot=cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM appointments WHERE doctor_id=? AND date=? AND slot=? AND status!='Cancelled' AND id!=?",(doctor_id,date,slot,appt_id))
    if cur.fetchone()[0]: return False,"This doctor already has an appointment in the selected time slot."
    cur.execute("UPDATE appointments SET doctor_id=? WHERE id=?", (doctor_id,appt_id))
    conn.commit(); audit("admin", "Doctor assigned", f"Appointment {appt_id}; doctor {doctor_id}")
    return True, "Doctor assigned."


def get_assigned_doctor(appt_id):
    cur.execute("SELECT d.name,d.specialization FROM appointments a LEFT JOIN doctors d ON d.id=a.doctor_id WHERE a.id=?", (appt_id,))
    row=cur.fetchone(); return row if row and row[0] else ("Not assigned", "")

def export_payment_receipt_txt(appt_id,path):
    export_bill_txt(appt_id,path)
    with open(path,"a",encoding="utf-8") as f:
        f.write("\nPAYMENT RECEIPT\n")
        cur.execute("SELECT paid,payment_method FROM appointments WHERE id=?",(appt_id,))
        row=cur.fetchone()
        f.write(f"Payment received: {'YES' if row and row[0] else 'NO'}\nPayment method: {row[1] if row and row[1] else 'Not recorded'}\n")

# ---------- reports ----------
def save_results(appt_id, values, remarks):
    # Demo ranges only: never use these automated labels as medical diagnosis.
    cur.execute("SELECT status FROM appointments WHERE id=?",(appt_id,))
    row=cur.fetchone()
    if not row:return False,"Appointment not found."
    if row[0] != "Confirmed":
        return False, "Results can be entered only after an appointment is confirmed."
    normalized={}
    for test,value in values.items():
        if test not in NORMAL:return False,f"Unknown test: {test}"
        try: normalized[test]=float(value)
        except (TypeError,ValueError):return False,f"Invalid numeric value for {test}."
    cur.execute("DELETE FROM reports WHERE appointment_id=?",(appt_id,))
    for test,v in normalized.items():
        low,high=NORMAL[test][1],NORMAL[test][2]
        result="Low" if v<low else "High" if v>high else "Normal"
        cur.execute("INSERT INTO reports(appointment_id,test_name,value,result) VALUES(?,?,?,?)",(appt_id,test,v,result))
    cur.execute("UPDATE appointments SET status='Completed', remarks=? WHERE id=?",(remarks,appt_id))
    audit("admin","Report saved",str(appt_id));conn.commit()
    notify_for_appointment(appt_id, f"Your report for appointment #{appt_id} is ready. Open My Appointments to view it.")
    return True,"Report saved successfully."


def get_report(appt_id):
    cur.execute("SELECT test_name, value, result FROM reports WHERE appointment_id=?", (appt_id,))
    return cur.fetchall()


def export_report(appt_id, path):
    package, status, remarks, rating, patient, date, slot = get_appointment(appt_id)
    with open(path, "w") as f:
        f.write("HEALTH CHECK-UP REPORT\n" + "=" * 46 + "\n")
        doctor=get_assigned_doctor(appt_id)[0]
        staff=get_assigned_staff(appt_id)[0]
        f.write(f"Patient : {patient}\nClinic  : {get_appointment_clinic(appt_id)[0]}\nPackage : {package}\nDate    : {date} ({slot})\nDoctor  : {doctor}\nStaff   : {staff}\n")
        f.write("-" * 46 + "\n")
        for test, value, result in get_report(appt_id):
            unit, low, high = NORMAL[test]
            f.write(f"{test:<16}{value:<8}{unit:<8}({low}-{high})  {result}\n")
        f.write("-" * 46 + "\n")
        f.write("Staff remarks: " + (remarks or "-") + "\n")
        f.write("\nPrototype report. Reference ranges are illustrative, not a diagnosis.\n")


# ---------- feedback ----------
def save_feedback(appt_id, rating, text):
    info = get_appointment(appt_id)
    if not info:
        return False, "Appointment not found."
    if info[1] != "Completed":
        return False, "Feedback can be given only after the check-up is completed."
    if info[3] is not None:
        return False, "You have already given feedback for this appointment."
    if rating == "":
        return False, "Please select a rating."
    cur.execute("UPDATE appointments SET rating=?, feedback=? WHERE id=?", (int(rating), text, appt_id))
    conn.commit()
    return True, "Thank you for your feedback!"


def get_feedback_list():
    cur.execute("""SELECT a.id, u.name, a.package, a.rating, a.feedback FROM appointments a
                   JOIN users u ON u.id=a.user_id WHERE a.rating IS NOT NULL ORDER BY a.id DESC""")
    return cur.fetchall()


# ---------- additional prototype features ----------
def audit(actor, action, details=""):
    cur.execute("INSERT INTO audit_logs(timestamp,actor,action,details) VALUES(?,?,?,?)",
                (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f"), actor, action, details))
    conn.commit()

def get_audit_logs():
    cur.execute("SELECT timestamp,actor,action,details FROM audit_logs ORDER BY id DESC LIMIT 300")
    return cur.fetchall()

def get_token(appt_id):
    cur.execute("SELECT token FROM appointments WHERE id=?", (appt_id,))
    row = cur.fetchone()
    return row[0] if row and row[0] else f"HC-{appt_id:04d}"

def get_upcoming(user_id):
    cur.execute("""SELECT id, package, date, slot, token FROM appointments
                   WHERE user_id=? AND status IN ('Booked','Confirmed') AND date>=?
                   ORDER BY date,slot""", (user_id, str(datetime.date.today())))
    return cur.fetchall()

def save_emergency_contact(user_id, name, phone):
    if phone and (len(phone) != 10 or not phone.isdigit()):
        return False, "Emergency contact phone must be 10 digits."
    cur.execute("""INSERT INTO emergency_contacts(user_id,contact_name,contact_phone)
                   VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                   contact_name=excluded.contact_name, contact_phone=excluded.contact_phone""",
                (user_id, name, phone))
    conn.commit()
    return True, "Emergency contact saved."

def get_emergency_contact(user_id):
    cur.execute("SELECT contact_name,contact_phone FROM emergency_contacts WHERE user_id=?", (user_id,))
    return cur.fetchone() or ("", "")


def get_medical_history(user_id):
    cur.execute("SELECT details, updated_at FROM medical_history WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    return row if row else ("", "")


def save_medical_history(user_id, details):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    cur.execute("""INSERT INTO medical_history(user_id,details,updated_at) VALUES(?,?,?)
                 ON CONFLICT(user_id) DO UPDATE SET details=excluded.details,updated_at=excluded.updated_at""",
                (user_id, details.strip(), stamp))
    conn.commit()
    audit(str(user_id), "Medical history updated", "Patient-entered history")
    return True, "Medical history saved."


def add_doctor(name, qualification, specialization, phone, availability, consultation_info, username="", password=""):
    if not name.strip() or not specialization.strip():
        return False, "Doctor name and specialization are required."
    if phone and (len(phone) != 10 or not phone.isdigit()):
        return False, "Phone must be 10 digits."
    if bool(username.strip()) != bool(password):
        return False, "Provide both doctor username and password, or leave both blank."
    if username.strip() and len(password) < 8:
        return False, "Doctor account password must be at least 8 characters."
    user_id=None
    try:
        if username.strip():
            cur.execute("INSERT INTO users(name,username,password,role,phone) VALUES(?,?,?,?,?)",
                        (name.strip(),username.strip(),hash_password(password),"doctor",phone.strip()))
            user_id=cur.lastrowid
        cur.execute("INSERT INTO doctors(name,qualification,specialization,phone,availability,consultation_info,user_id) VALUES(?,?,?,?,?,?,?)",
                    (name.strip(), qualification.strip(), specialization.strip(), phone.strip(), availability.strip(), consultation_info.strip(), user_id))
        conn.commit(); audit("admin", "Doctor added", name.strip())
        return True, "Doctor information saved." + (" Doctor login account created." if user_id else "")
    except sqlite3.IntegrityError:
        conn.rollback()
        return False, "Doctor username already exists."



def get_doctor_id_for_user(user_id):
    cur.execute("SELECT id FROM doctors WHERE user_id=?",(user_id,))
    row=cur.fetchone()
    return row[0] if row else None

def get_doctors():
    cur.execute("SELECT id,name,qualification,specialization,phone,availability,consultation_info FROM doctors ORDER BY name")
    return cur.fetchall()


def delete_doctor(doctor_id):
    cur.execute("SELECT user_id FROM doctors WHERE id=?",(doctor_id,)); row=cur.fetchone()
    cur.execute("UPDATE appointments SET doctor_id=NULL WHERE doctor_id=?", (doctor_id,))
    if row and row[0]:
        cur.execute("UPDATE users SET role='disabled' WHERE id=?",(row[0],))
    cur.execute("DELETE FROM doctors WHERE id=?", (doctor_id,))
    conn.commit(); audit("admin", "Doctor deleted", str(doctor_id))


def export_appointments_excel(path):
    from openpyxl import Workbook
    cur.execute("""SELECT a.id,u.name,a.package,a.date,a.slot,a.status,a.amount,
        CASE WHEN a.paid=1 THEN 'Paid' ELSE 'Unpaid' END,a.payment_method,a.discount_code,
        a.discount_amount,COALESCE(s.name,'Not assigned'),COALESCE(d.name,'Not assigned'),COALESCE(a.service_mode,'Clinic'),COALESCE(a.service_address,''),COALESCE(cl.name,'-')
        FROM appointments a JOIN users u ON u.id=a.user_id
        LEFT JOIN staff s ON s.id=a.staff_id LEFT JOIN doctors d ON d.id=a.doctor_id LEFT JOIN clinics cl ON cl.id=a.clinic_id
        ORDER BY a.date DESC,a.id DESC""")
    rows=cur.fetchall(); wb=Workbook(); ws=wb.active; ws.title="Appointments"
    ws.append(["ID","Patient","Package","Date","Slot","Status","Amount","Bill","Payment Method","Coupon","Discount","Assigned Staff","Doctor","Service Mode","Collection Address","Clinic"])
    for row in rows: ws.append(row)
    ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions
    for col in ws.columns:
        letter=col[0].column_letter
        ws.column_dimensions[letter].width=min(max(max(len(str(c.value or "")) for c in col)+2,12),32)
    wb.save(path)

def get_profile(user_id):
    cur.execute("SELECT name,username,age,phone FROM users WHERE id=?", (user_id,))
    return cur.fetchone()

def update_profile(user_id, name, age, phone):
    if not name.strip() or not age.isdigit() or not 0 < int(age) < 120:
        return False, "Please enter a valid name and age."
    if len(phone) != 10 or not phone.isdigit():
        return False, "Phone number must be 10 digits."
    cur.execute("UPDATE users SET name=?,age=?,phone=? WHERE id=?", (name.strip(),int(age),phone,user_id))
    conn.commit()
    audit(str(user_id), "Profile updated", "Name, age, and phone updated")
    return True, "Profile updated."

def add_staff(name, role, phone, availability):
    if not name.strip() or not role.strip():
        return False, "Name and role are required."
    if phone and (len(phone) != 10 or not phone.isdigit()):
        return False, "Phone must be 10 digits."
    cur.execute("INSERT INTO staff(name,role,phone,availability) VALUES(?,?,?,?)",
                (name.strip(),role.strip(),phone,availability))
    conn.commit()
    return True, "Staff member added."

def get_staff():
    cur.execute("SELECT id,name,role,phone,availability FROM staff ORDER BY id DESC")
    return cur.fetchall()

def delete_staff(staff_id):
    cur.execute("UPDATE appointments SET staff_id=NULL WHERE staff_id=?",(staff_id,))
    cur.execute("DELETE FROM staff WHERE id=?", (staff_id,))
    audit("admin","Staff deleted",str(staff_id))
    conn.commit()

def save_inventory(item, quantity, unit, minimum):
    if not item.strip():
        return False, "Enter item name."
    try:
        quantity, minimum = int(quantity), int(minimum)
        if quantity < 0 or minimum < 0:
            raise ValueError
    except ValueError:
        return False, "Quantity and minimum stock must be non-negative integers."
    cur.execute("""INSERT INTO inventory(item,quantity,unit,minimum) VALUES(?,?,?,?)
                   ON CONFLICT(item) DO UPDATE SET quantity=excluded.quantity,
                   unit=excluded.unit, minimum=excluded.minimum""",
                (item.strip(),quantity,unit.strip() or "units",minimum))
    conn.commit()
    return True, "Inventory saved."

def get_inventory():
    cur.execute("SELECT id,item,quantity,unit,minimum FROM inventory ORDER BY item")
    return cur.fetchall()

def delete_inventory(item_id):
    cur.execute("SELECT item FROM inventory WHERE id=?", (item_id,))
    row=cur.fetchone()
    if not row:return False, "Inventory item not found."
    cur.execute("DELETE FROM inventory WHERE id=?", (item_id,))
    conn.commit(); audit("admin", "Inventory deleted", row[0])
    return True, "Inventory item deleted."

def get_report_values(appt_id):
    cur.execute("SELECT test_name,value,result FROM reports WHERE appointment_id=? ORDER BY test_name",
                (appt_id,))
    return cur.fetchall()

def get_completed_reports(user_id):
    cur.execute("""SELECT a.id,a.date,a.package FROM appointments a
                   WHERE a.user_id=? AND a.status='Completed' ORDER BY a.date DESC""", (user_id,))
    return cur.fetchall()

def export_report_pdf(appt_id, path):
    # Optional dependency: reportlab. If unavailable, caller can use TXT export.
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    package, status, remarks, rating, patient, date, slot = get_appointment(appt_id)
    c = canvas.Canvas(path, pagesize=letter)
    width, height = letter
    y = height - 55
    c.setFont("Helvetica-Bold", 18); c.drawString(50,y,"HEALTH CHECK-UP REPORT"); y -= 30
    c.setFont("Helvetica",11)
    for line in [f"Patient: {patient}",f"Appointment ID: {appt_id}",f"Token: {get_token(appt_id)}",
                 f"Clinic: {get_appointment_clinic(appt_id)[0]}",f"Package: {package}",f"Date / Time: {date} / {slot}",f"Doctor: {get_assigned_doctor(appt_id)[0]}",f"Staff: {get_assigned_staff(appt_id)[0]}"]:
        c.drawString(50,y,line); y -= 18
    y -= 8; c.setFont("Helvetica-Bold",11)
    c.drawString(50,y,"Test"); c.drawString(190,y,"Value"); c.drawString(260,y,"Unit")
    c.drawString(340,y,"Reference range"); c.drawString(455,y,"Result"); y -= 18
    c.setFont("Helvetica",10)
    for test,value,result in get_report(appt_id):
        unit,low,high=NORMAL[test]
        c.drawString(50,y,test); c.drawString(190,y,str(value)); c.drawString(260,y,unit)
        c.drawString(340,y,f"{low} - {high}"); c.drawString(455,y,result); y -= 17
        if y < 90:
            c.showPage(); y=height-55; c.setFont("Helvetica",10)
    y -= 12
    c.drawString(50,y,"Staff remarks: " + (remarks or "-")); y -= 25
    c.setFont("Helvetica-Oblique",9)
    c.drawString(50,y,"Prototype report only. Reference values are illustrative and not a medical diagnosis.")
    c.save()

def export_appointments_csv(path):
    cur.execute("SELECT a.id,u.name,a.package,a.date,a.slot,a.status,a.amount,CASE WHEN a.paid=1 THEN 'Paid' ELSE 'Unpaid' END,a.payment_method,a.discount_code,a.discount_amount,COALESCE(s.name,'Not assigned'),COALESCE(d.name,'Not assigned'),COALESCE(a.service_mode,'Clinic'),COALESCE(a.service_address,''),COALESCE(cl.name,'-') FROM appointments a JOIN users u ON u.id=a.user_id LEFT JOIN staff s ON s.id=a.staff_id LEFT JOIN doctors d ON d.id=a.doctor_id LEFT JOIN clinics cl ON cl.id=a.clinic_id ORDER BY a.date DESC,a.id DESC")
    rows=cur.fetchall()
    with open(path,"w",newline="",encoding="utf-8-sig") as f:
        writer=csv.writer(f)
        writer.writerow(["ID","Patient","Package","Date","Slot","Status","Amount","Bill","Payment Method","Coupon","Discount","Assigned Staff","Doctor","Service Mode","Collection Address","Clinic"])
        writer.writerows(rows)

# ---------- summary ----------
def get_summary():
    cur.execute("SELECT COUNT(*) FROM users WHERE role='patient'")
    patients = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM appointments")
    total = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM appointments WHERE status='Completed'")
    done = cur.fetchone()[0]
    cur.execute("SELECT COALESCE(SUM(amount),0) FROM appointments WHERE paid=1")
    income = cur.fetchone()[0]
    cur.execute("SELECT AVG(rating) FROM appointments WHERE rating IS NOT NULL")
    avg = cur.fetchone()[0]
    return patients, total, done, income, avg


def bookings_per_package():
    cur.execute("SELECT package, COUNT(*) FROM appointments WHERE status!='Cancelled' GROUP BY package")
    return cur.fetchall()


def calculate_bmi(weight, height_cm):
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


# ------------------------------------------------------------
# NEW FEATURES (back-end): wellness tracker, health score, trends, backup
# ------------------------------------------------------------
WATER_GOAL = 8          # glasses per day
STEP_GOAL = 8000        # steps per day
SLEEP_GOAL = 7          # minimum hours of sleep

# General wellness tips (not medical advice) shown for out-of-range results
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


def create_wellness_table():
    cur.execute("""CREATE TABLE IF NOT EXISTS wellness_log(
                   user_id INTEGER, date TEXT, water INTEGER DEFAULT 0,
                   steps INTEGER DEFAULT 0, sleep REAL DEFAULT 0,
                   PRIMARY KEY(user_id, date))""")
    conn.commit()


def get_wellness(user_id, date=None):
    date = date or str(datetime.date.today())
    cur.execute("SELECT water, steps, sleep FROM wellness_log WHERE user_id=? AND date=?", (user_id, date))
    row = cur.fetchone()
    return row if row else (0, 0, 0.0)


def change_water(user_id, delta):
    water, steps, sleep = get_wellness(user_id)
    water = max(0, min(20, water + delta))
    cur.execute("INSERT OR REPLACE INTO wellness_log(user_id,date,water,steps,sleep) VALUES(?,?,?,?,?)",
                (user_id, str(datetime.date.today()), water, steps, sleep))
    conn.commit()
    return water


def save_wellness(user_id, steps, sleep):
    try:
        steps = int(steps)
        sleep = float(sleep)
    except (TypeError, ValueError):
        return False, "Steps must be a whole number and sleep must be a number."
    if not 0 <= steps <= 100000:
        return False, "Steps must be between 0 and 100000."
    if not 0 <= sleep <= 24:
        return False, "Sleep must be between 0 and 24 hours."
    water = get_wellness(user_id)[0]
    cur.execute("INSERT OR REPLACE INTO wellness_log(user_id,date,water,steps,sleep) VALUES(?,?,?,?,?)",
                (user_id, str(datetime.date.today()), water, steps, sleep))
    conn.commit()
    return True, "Today's log saved."


def goals_met(water, steps, sleep):
    return water >= WATER_GOAL and steps >= STEP_GOAL and sleep >= SLEEP_GOAL


def get_wellness_streak(user_id):
    # consecutive days with all three goals met (today counts only if already met)
    day = datetime.date.today()
    if not goals_met(*get_wellness(user_id, str(day))):
        day -= datetime.timedelta(days=1)
    streak = 0
    while goals_met(*get_wellness(user_id, str(day))):
        streak += 1
        day -= datetime.timedelta(days=1)
    return streak


def get_latest_report_info(user_id):
    cur.execute("""SELECT a.id, a.date FROM appointments a
                   WHERE a.user_id=? AND EXISTS (SELECT 1 FROM reports r WHERE r.appointment_id=a.id)
                   ORDER BY a.date DESC, a.id DESC LIMIT 1""", (user_id,))
    return cur.fetchone()


def get_health_score(user_id):
    """Score = percentage of values in range in the latest report (informational only)."""
    latest = get_latest_report_info(user_id)
    if latest is None:
        return None
    rows = get_report(latest[0])
    normal = len([r for r in rows if r[2] == "Normal"])
    return {"score": round(100 * normal / len(rows)), "normal": normal, "total": len(rows),
            "date": latest[1], "abnormal": [(r[0], r[2]) for r in rows if r[2] != "Normal"]}


def get_health_advice(user_id):
    info = get_health_score(user_id)
    if info is None:
        return []
    tips = []
    for test, result in info["abnormal"]:
        tip = ADVICE.get((test, result), "Please discuss this result with your doctor.")
        tips.append(f"{test} is {result.lower()}: {tip}")
    return tips


def get_trend_tests(user_id):
    cur.execute("""SELECT DISTINCT r.test_name FROM reports r JOIN appointments a ON a.id=r.appointment_id
                   WHERE a.user_id=? ORDER BY r.test_name""", (user_id,))
    return [r[0] for r in cur.fetchall()]


def get_test_trend(user_id, test):
    cur.execute("""SELECT a.date, r.value FROM reports r JOIN appointments a ON a.id=r.appointment_id
                   WHERE a.user_id=? AND r.test_name=? ORDER BY a.date, a.id""", (user_id, test))
    return cur.fetchall()


def get_revenue_by_date():
    cur.execute("""SELECT date, SUM(amount) FROM appointments WHERE paid=1
                   GROUP BY date ORDER BY date DESC LIMIT 10""")
    return [(d[5:], total) for d, total in reversed(cur.fetchall())]


def backup_database(path):
    dest = sqlite3.connect(path)
    try:
        conn.backup(dest)
    finally:
        dest.close()
    audit("admin", "Database backup")


# ------------------------------------------------------------
# NEW FEATURES 2 (back-end): login lock, notification centre
# ------------------------------------------------------------
LOGIN_LIMIT = 5          # wrong passwords allowed
LOCK_MINUTES = 2         # lock time after too many wrong passwords
failed_logins = {}       # username -> (wrong attempts, locked until)


def secure_login(username, password):
    """Login with protection against password guessing. Returns (user or None, message)."""
    key = username.strip().lower()
    count, until = failed_logins.get(key, (0, None))
    now = datetime.datetime.now()
    if until and now < until:
        minutes = int((until - now).total_seconds() // 60) + 1
        return None, f"Too many wrong attempts. Try again in {minutes} minute(s)."
    user = login_user(username.strip(), password)
    if user is None:
        count += 1
        if count >= LOGIN_LIMIT:
            failed_logins[key] = (0, now + datetime.timedelta(minutes=LOCK_MINUTES))
            audit(key, "Login temporarily locked", f"{LOGIN_LIMIT} wrong passwords")
            return None, f"Too many wrong attempts. Login locked for {LOCK_MINUTES} minutes."
        failed_logins[key] = (count, None)
        return None, f"Wrong username or password. {LOGIN_LIMIT - count} attempt(s) left."
    failed_logins.pop(key, None)
    return user, ""


def create_notification_table():
    cur.execute("""CREATE TABLE IF NOT EXISTS notifications(
                   id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
                   message TEXT, created_at TEXT, is_read INTEGER DEFAULT 0)""")
    conn.commit()


def notify(user_id, message):
    cur.execute("INSERT INTO notifications(user_id,message,created_at) VALUES(?,?,?)",
                (user_id, message, datetime.datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()


def notify_for_appointment(appt_id, message):
    cur.execute("SELECT user_id FROM appointments WHERE id=?", (appt_id,))
    row = cur.fetchone()
    if row:
        notify(row[0], message)


def unread_count(user_id):
    cur.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0", (user_id,))
    return cur.fetchone()[0]


def get_notifications(user_id):
    cur.execute("""SELECT id, created_at, message, CASE WHEN is_read=0 THEN 'NEW' ELSE 'Read' END
                   FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 100""", (user_id,))
    return cur.fetchall()


def mark_notifications_read(user_id):
    cur.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user_id,))
    conn.commit()


def short_date(text):
    try:
        return datetime.datetime.strptime(text, "%Y-%m-%d").strftime("%d %b")
    except (TypeError, ValueError):
        return "--"


# ------------------------------------------------------------
# NEW FEATURE 3 (back-end): several clinics, each with its own package prices
# ------------------------------------------------------------
# Sample (demo) data for Kolkata: name, area, address, phone, timings, rating, price factor, packages NOT offered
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


def create_clinic_tables():
    cur.execute("""CREATE TABLE IF NOT EXISTS clinics(
                   id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, area TEXT, address TEXT,
                   phone TEXT, timings TEXT, rating REAL DEFAULT 0)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS clinic_prices(
                   clinic_id INTEGER, package TEXT, price REAL, PRIMARY KEY(clinic_id, package))""")
    cur.execute("PRAGMA table_info(appointments)")
    if "clinic_id" not in [row[1] for row in cur.fetchall()]:
        cur.execute("ALTER TABLE appointments ADD COLUMN clinic_id INTEGER")
    cur.execute("SELECT COUNT(*) FROM clinics")
    if cur.fetchone()[0] == 0:
        for name, area, address, phone, timings, rating, factor, skip in CLINIC_SEED:
            cur.execute("INSERT INTO clinics(name,area,address,phone,timings,rating) VALUES(?,?,?,?,?,?)",
                        (name, area, address, phone, timings, rating))
            clinic_id = cur.lastrowid
            for package_name, base_price, _tests in get_packages():
                if package_name in skip:
                    continue
                price = max(99, round(base_price * factor / 50) * 50 - 1)     # e.g. 999 -> 1099
                cur.execute("INSERT OR IGNORE INTO clinic_prices(clinic_id,package,price) VALUES(?,?,?)",
                            (clinic_id, package_name, price))
    conn.commit()


def get_clinics():
    cur.execute("SELECT id,name,area,address,phone,timings,rating FROM clinics ORDER BY id")
    return cur.fetchall()


def get_clinic(clinic_id):
    cur.execute("SELECT id,name,area,address,phone,timings,rating FROM clinics WHERE id=?", (clinic_id,))
    return cur.fetchone()


def get_clinic_price(clinic_id, package):
    cur.execute("SELECT price FROM clinic_prices WHERE clinic_id=? AND package=?", (clinic_id, package))
    row = cur.fetchone()
    return float(row[0]) if row else None


def get_clinic_packages(clinic_id):
    cur.execute("""SELECT p.name, cp.price, p.tests FROM clinic_prices cp
                   JOIN packages p ON p.name=cp.package WHERE cp.clinic_id=? ORDER BY cp.price""", (clinic_id,))
    return cur.fetchall()


def get_price_matrix():
    cur.execute("SELECT clinic_id, package, price FROM clinic_prices")
    prices = {(c, p): v for c, p, v in cur.fetchall()}
    return get_clinics(), get_packages(), prices


def cheapest_clinic(package):
    cur.execute("""SELECT c.name, c.area, cp.price FROM clinic_prices cp JOIN clinics c ON c.id=cp.clinic_id
                   WHERE cp.package=? ORDER BY cp.price, c.id LIMIT 1""", (package,))
    return cur.fetchone()


def slot_count(date, slot, ignore_id=0, clinic_id=None):
    # each clinic has its own slot capacity
    sql = "SELECT COUNT(*) FROM appointments WHERE date=? AND slot=? AND status!='Cancelled' AND id!=?"
    params = [date, slot, ignore_id]
    if clinic_id is not None:
        sql += " AND clinic_id=?"
        params.append(clinic_id)
    cur.execute(sql, params)
    return cur.fetchone()[0]


def get_appointment_clinic_id(appt_id):
    cur.execute("SELECT clinic_id FROM appointments WHERE id=?", (appt_id,))
    row = cur.fetchone()
    return row[0] if row else None


def get_appointment_clinic(appt_id):
    cur.execute("""SELECT c.name, c.address, c.phone FROM appointments a
                   LEFT JOIN clinics c ON c.id=a.clinic_id WHERE a.id=?""", (appt_id,))
    row = cur.fetchone()
    return row if row and row[0] else ("Main Centre", "", "")


def save_clinic(clinic_id, name, area, address, phone, timings):
    if not name or not address:
        return False, "Clinic name and address are required."
    if phone and (len(phone) != 10 or not phone.isdigit()):
        return False, "Phone must be 10 digits."
    if clinic_id:
        cur.execute("UPDATE clinics SET name=?,area=?,address=?,phone=?,timings=? WHERE id=?",
                    (name, area, address, phone, timings, clinic_id))
        msg = "Clinic updated."
    else:
        cur.execute("INSERT INTO clinics(name,area,address,phone,timings,rating) VALUES(?,?,?,?,?,0)",
                    (name, area, address, phone, timings))
        new_id = cur.lastrowid
        for package_name, base_price, _tests in get_packages():     # start at the standard price
            cur.execute("INSERT OR IGNORE INTO clinic_prices(clinic_id,package,price) VALUES(?,?,?)",
                        (new_id, package_name, base_price))
        msg = "Clinic added with standard package prices. Adjust the prices below."
    conn.commit()
    audit("admin", "Clinic saved", name)
    return True, msg


def set_clinic_price(clinic_id, package, price):
    if not get_clinic(clinic_id):
        return False, "Select a clinic first."
    if get_package(package) is None:
        return False, "Select a package."
    try:
        price = float(price)
    except (TypeError, ValueError):
        return False, "Price must be a number."
    if price <= 0:
        return False, "Price must be greater than 0."
    cur.execute("INSERT OR REPLACE INTO clinic_prices(clinic_id,package,price) VALUES(?,?,?)",
                (clinic_id, package, price))
    conn.commit()
    audit("admin", "Clinic price saved", f"clinic {clinic_id}: {package} = {price:.0f}")
    return True, "Price saved."


def remove_clinic_price(clinic_id, package):
    cur.execute("DELETE FROM clinic_prices WHERE clinic_id=? AND package=?", (clinic_id, package))
    conn.commit()
    audit("admin", "Package removed from clinic", f"clinic {clinic_id}: {package}")
    return True, "Package removed from this clinic."


def offer_package_everywhere(name, price):
    for clinic in get_clinics():
        cur.execute("INSERT OR IGNORE INTO clinic_prices(clinic_id,package,price) VALUES(?,?,?)",
                    (clinic[0], name, price))
    conn.commit()


# ------------------------------------------------------------
# 3. FRONT-END (screens)
# ------------------------------------------------------------
# Refreshed visual theme: clean teal/blue healthcare dashboard
BG = "#f4f8fc"
PRIMARY = "#0f766e"
DARK = "#123b4a"
ACCENT = "#14b8a6"
WHITE = "#ffffff"
GREY = "#64748b"
RED = "#dc4c4c"
GREEN = "#16845b"
ORANGE = "#e38a32"
BLUE = "#2563eb"
FONT = ("Segoe UI", 10)
FONT_SMALL = ("Segoe UI", 9)
FONT_BOLD = ("Segoe UI", 10, "bold")
# Extra colours so every button / card can have its own identity
PURPLE = "#7c3aed"
PINK = "#db2777"
SKY = "#0284c7"
AMBER = "#d97706"
INDIGO = "#4f46e5"
CYAN = "#0891b2"
SLATE = "#475569"

root = tk.Tk()
root.title("Health Check-Up System | Patient Care Portal")
# size the window to the screen so small laptops (1366x768) can still see everything
_sw, _sh = root.winfo_screenwidth(), root.winfo_screenheight()
_w, _h = min(1280, _sw - 60), min(820, _sh - 100)
root.geometry(f"{_w}x{_h}+{(_sw - _w) // 2}+{max(0, (_sh - _h) // 2 - 20)}")
root.minsize(min(980, _w), min(600, _h))
root.configure(bg=BG)


def show_error(exc_type, value, tb):
    # any unexpected error shows a friendly message instead of failing silently
    import traceback
    traceback.print_exception(exc_type, value, tb)
    messagebox.showerror("Something went wrong",
                         f"{exc_type.__name__}: {value}\n\nThe application is still running. Please try again.")


def on_close():
    try:
        conn.commit()
        conn.close()
    finally:
        root.destroy()


root.report_callback_exception = show_error
root.protocol("WM_DELETE_WINDOW", on_close)
current_user = None        # (id, name, role) after login


def setup_style():
    style = ttk.Style()
    style.theme_use("clam")
    style.configure("Treeview", rowheight=34, font=FONT, background=WHITE, fieldbackground=WHITE,
                    foreground="#243746", borderwidth=0)
    style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), background="#e5f2f5",
                    foreground=DARK, padding=(9, 8), relief="flat")
    style.map("Treeview.Heading", background=[("active", "#d2e8ee")])
    style.map("Treeview", background=[("selected", "#bfe9e5")], foreground=[("selected", DARK)])
    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(3, 5, 3, 0))
    style.configure("TNotebook.Tab", font=("Segoe UI", 10, "bold"), padding=(16, 10),
                    background="#dfeaf0", foreground="#3d5666")
    style.map("TNotebook.Tab", background=[("selected", PRIMARY), ("active", "#c4e2e8")],
              foreground=[("selected", WHITE)])
    style.configure("TCombobox", font=FONT, padding=7, fieldbackground=WHITE, background=WHITE)
    style.configure("Vertical.TScrollbar", background="#d9e5ed", troughcolor=BG, borderwidth=0)
    style.configure("Horizontal.TScrollbar", background="#d9e5ed", troughcolor=BG, borderwidth=0)
    style.configure("TCheckbutton", font=FONT, background=BG)
    style.configure("TLabel", font=FONT)


def clear_screen():
    for w in root.winfo_children():
        w.destroy()


def mix(color, other="#ffffff", t=0.5):
    """Blend two #rrggbb colours: t=0 gives `color`, t=1 gives `other`."""
    a = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def darken(color, t=0.2):
    return mix(color, "#000000", t)


# keyword in button text -> small icon shown before the text
BUTTON_ICONS = [
    ("logout", "↪"), ("forgot", "?"), ("login", "➜"), ("register", "✎"), ("export", "⇩"),
    ("download", "⇩"), ("backup", "◈"), ("save", "✔"), ("confirm", "✔"), ("delete", "✖"),
    ("cancel", "✖"), ("close", "✖"), ("add", "+"), ("remove", "−"), ("search", "◎"),
    ("clear", "↺"), ("refresh", "↺"), ("help", "?"), ("support", "☎"), ("compare", "⇄"),
    ("profile", "☺"), ("medical", "✚"), ("history", "⌛"), ("doctor", "⚕"), ("calendar", "▦"),
    ("audit", "☰"), ("book", "✚"), ("pay", "₹"), ("paid", "₹"), ("reschedule", "⟳"),
    ("calculate", "≈"), ("notification", "✉"), ("health", "♥"), ("trend", "↗"), ("enter", "✎"), ("view", "◉"),
]


def auto_icon(text):
    if not text or ord(text[0]) > 127:          # already has a symbol / non-English text
        return text
    low = text.lower()
    for key, icon in BUTTON_ICONS:
        if key in low:
            return icon + "  " + text
    return text


def button(parent, text, command, color=PRIMARY):
    hover, pressed = darken(color, 0.18), darken(color, 0.34)
    btn = tk.Button(parent, text=auto_icon(text), command=command, bg=color, fg=WHITE,
                    activebackground=pressed, activeforeground=WHITE, relief="flat", bd=0,
                    font=("Segoe UI", 10, "bold"), padx=16, pady=8, cursor="hand2",
                    highlightthickness=0)
    # every button darkens its own colour on hover
    btn.bind("<Enter>", lambda e: btn.configure(bg=hover))
    btn.bind("<Leave>", lambda e: btn.configure(bg=color))
    return btn


def label(parent, text, size=10, bold=False, color="#1e293b", bg=BG):
    return tk.Label(parent, text=text, font=("Segoe UI", size, "bold" if bold else "normal"),
                    fg=color, bg=bg)


def entry(parent, width=30, show=""):
    e = tk.Entry(parent, width=width, show=show, font=("Segoe UI", 11), relief="flat", bd=0,
                 bg=WHITE, fg="#243746", insertbackground=PRIMARY,
                 highlightthickness=1, highlightbackground="#cbd8e2", highlightcolor=ACCENT)
    return e


def popup(title):
    win = tk.Toplevel(root)
    win.title(title)
    win.configure(bg=BG, padx=22, pady=18)
    win.transient(root)
    try:
        win.grab_set()
    except tk.TclError:
        pass
    try:
        win.geometry("760x560")
        win.minsize(520, 360)
    except tk.TclError:
        pass
    return win


CARD_ICONS = [("booking", "▦"), ("complete", "✔"), ("unpaid", "₹"), ("income", "₹"),
              ("patient", "☺"), ("appointment", "▦"), ("score", "♥"), ("next", "➜")]


def stat_card(parent, title, color):
    card = tk.Frame(parent, bg=WHITE, highlightbackground=mix(color, WHITE, 0.7),
                    highlightthickness=1, bd=0)
    tk.Frame(card, bg=color, height=5).pack(fill="x")
    inner = tk.Frame(card, bg=WHITE)
    inner.pack(fill="both", expand=True, padx=16, pady=11)
    icon = "●"
    for key, symbol in CARD_ICONS:
        if key in title.lower():
            icon = symbol
            break
    tk.Label(inner, text=icon, font=("Segoe UI", 17, "bold"), bg=mix(color, WHITE, 0.85),
             fg=color, width=3).pack(side="right", padx=(10, 0))
    text_box = tk.Frame(inner, bg=WHITE)
    text_box.pack(side="left")
    value = tk.Label(text_box, text="0", font=("Segoe UI", 24, "bold"), bg=WHITE, fg=color)
    value.pack(anchor="w")
    tk.Label(text_box, text=title, font=("Segoe UI", 9, "bold"), bg=WHITE, fg=GREY).pack(anchor="w", pady=(2, 0))
    card.pack(side="left", expand=True, fill="x", padx=7, pady=2)
    return value


def header(title, subtitle):
    # gradient banner drawn on a Canvas (navy -> teal)
    bar = tk.Canvas(root, height=88, highlightthickness=0, bd=0, bg=DARK)
    bar.pack(fill="x")
    bar.create_oval(24, 20, 70, 66, fill=ACCENT, outline="", tags="fg")
    bar.create_text(47, 43, text="✚", font=("Segoe UI", 20, "bold"), fill=WHITE, tags="fg")
    bar.create_text(88, 33, text=title, anchor="w", font=("Segoe UI", 18, "bold"), fill=WHITE, tags="fg")
    bar.create_text(88, 59, text=subtitle, anchor="w", font=("Segoe UI", 10), fill="#c9e3e9", tags="fg")
    date_id = bar.create_text(0, 44, text=datetime.date.today().strftime("%A, %d %B %Y"),
                              anchor="e", font=("Segoe UI", 10), fill="#c9e3e9", tags="fg")
    btn_id = bar.create_window(0, 44, window=button(bar, "↪  Logout", logout, RED), anchor="e")

    def draw(event=None):
        w = max(bar.winfo_width(), 900)
        bar.delete("bg")
        parts = 60
        for i in range(parts):
            bar.create_rectangle(w * i / parts, 0, w * (i + 1) / parts + 1, 88,
                                 fill=mix(DARK, "#0e7c86", i / parts), outline="", tags="bg")
        bar.tag_lower("bg")
        bar.coords(date_id, w - 150, 44)
        bar.coords(btn_id, w - 22, 44)

    bar.bind("<Configure>", draw)
    draw()


def sort_table(table, col, reverse):
    """Click a column heading to sort the table (numbers sort as numbers)."""
    rows = [(table.set(k, col), k) for k in table.get_children("")]

    def key(item):
        text = str(item[0]).replace(",", "").replace("Rs.", "").replace("★", "").strip()
        try:
            return (0, float(text), "")
        except ValueError:
            return (1, 0, text.lower())

    rows.sort(key=key, reverse=reverse)
    for position, (_, k) in enumerate(rows):
        table.move(k, "", position)
    table.heading(col, command=lambda: sort_table(table, col, not reverse))


def make_table(parent, columns, widths, height=10):
    box = tk.Frame(parent, bg=WHITE, highlightbackground="#e1eaf0", highlightthickness=1)
    box.pack(fill="both", expand=True, padx=10, pady=8)
    table = ttk.Treeview(box, columns=columns, show="headings", height=height)
    for c, w in zip(columns, widths):
        table.heading(c, text=c, command=lambda col=c: sort_table(table, col, False))
        table.column(c, width=w, anchor="center")
    scroll = ttk.Scrollbar(box, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    table.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    # colours for status / result words
    for word, colour in [("Booked", BLUE), ("Confirmed", GREEN), ("Completed", GREEN), ("Cancelled", "#94a3b8"),
                         ("Normal", GREEN), ("High", RED), ("Low", ORANGE), ("NEW", PURPLE)]:
        table.tag_configure(word, foreground=colour, font=("Segoe UI", 9, "bold"))
    return table


def fill_table(table, rows, tag_col=None):
    table.delete(*table.get_children())
    for r in rows:
        tags = (r[tag_col],) if tag_col is not None else ()
        table.insert("", "end", iid=str(r[0]), values=r, tags=tags)


def selected_id(table):
    sel = table.selection()
    if not sel:
        messagebox.showwarning("Select", "Please select a row first.")
        return None
    return int(sel[0])


def logout():
    global current_user
    current_user = None
    login_screen()


# ---------- Login / Register ----------
def auth_layout():
    # left: gradient panel drawn on a Canvas, right: empty area for the form
    clear_screen()
    left = tk.Canvas(root, width=440, highlightthickness=0, bd=0, bg=DARK)
    left.pack(side="left", fill="y")

    def draw_left(event=None):
        h = max(left.winfo_height(), 700)
        left.delete("all")
        parts = 70
        for i in range(parts):
            left.create_rectangle(0, h * i / parts, 440, h * (i + 1) / parts + 1,
                                  fill=mix(DARK, "#0e7c86", i / parts), outline="")
        left.create_oval(-90, h - 170, 150, h + 70, fill=mix(DARK, ACCENT, 0.25), outline="")
        left.create_oval(300, -80, 520, 140, fill=mix(DARK, ACCENT, 0.2), outline="")
        left.create_oval(160, 85, 280, 205, fill=ACCENT, outline="")
        left.create_text(220, 145, text="✚", font=("Segoe UI", 52, "bold"), fill=WHITE)
        left.create_text(220, 265, text="Health Check-Up\nSystem", font=("Segoe UI", 28, "bold"),
                         fill=WHITE, justify="center")
        left.create_text(220, 348, text="Your health journey, organized.", font=("Segoe UI", 12), fill="#c9e3e9")
        y = 410
        for text in ("Easy appointment booking", "Home sample collection", "Reports, trends and health score",
                     "Wellness tracker and reminders"):
            left.create_text(72, y, text="✓", anchor="w", font=("Segoe UI", 13, "bold"), fill="#5eead4")
            left.create_text(102, y, text=text, anchor="w", font=("Segoe UI", 11), fill=WHITE)
            y += 36
        left.create_text(220, h - 32, text="DEMO PROTOTYPE  •  PATIENT CARE PORTAL",
                         font=("Segoe UI", 8, "bold"), fill="#9cc4cd")

    left.bind("<Configure>", draw_left)
    draw_left()
    right = tk.Frame(root, bg=BG)
    right.pack(side="left", fill="both", expand=True)
    form = tk.Frame(right, bg=BG)
    form.place(relx=0.5, rely=0.5, anchor="center")
    return form


def login_screen():
    form = auth_layout()
    label(form, "Welcome back", 26, True, DARK).pack(anchor="w")
    label(form, "Sign in to continue to your dashboard", 11, False, GREY).pack(anchor="w", pady=(0, 22))
    label(form, "Username").pack(anchor="w")
    user = entry(form)
    user.pack(pady=(2, 10), ipady=4)
    label(form, "Password").pack(anchor="w")
    pw = entry(form, show="*")
    pw.pack(pady=(2, 6), ipady=4)
    show_var = tk.IntVar(value=0)
    tk.Checkbutton(form, text="Show password", variable=show_var, bg=BG, activebackground=BG, fg=GREY,
                   font=FONT_SMALL, cursor="hand2", bd=0, highlightthickness=0,
                   command=lambda: pw.config(show="" if show_var.get() else "*")).pack(anchor="w", pady=(0, 14))

    def do_login(event=None):
        global current_user
        found, problem = secure_login(user.get(), pw.get())
        if found is None:
            messagebox.showerror("Login failed", problem)
            return
        current_user = found
        if found[2] == "admin":
            admin_screen()
        elif found[2] == "doctor":
            doctor_account_dashboard(found[0])
        else:
            patient_screen()

    pw.bind("<Return>", do_login)
    button(form, "Login", do_login).pack(fill="x")
    button(form, "Forgot Password?", forgot_password_screen, ORANGE).pack(fill="x", pady=5)
    button(form, "New patient? Register here", register_screen, ACCENT).pack(fill="x", pady=8)




def forgot_password_screen():
    form=auth_layout()
    label(form,"Reset password",20,True,DARK).pack(anchor="w",pady=(0,12))
    fields=[]
    for txt in ["Username","Registered phone (10 digits)","New password","Confirm password"]:
        label(form,txt).pack(anchor="w")
        e=entry(form,30,show="*" if "password" in txt.lower() else "")
        e.pack(pady=(2,8),ipady=3); fields.append(e)
    def reset():
        ok,msg=reset_password(*(e.get().strip() for e in fields))
        if ok: messagebox.showinfo("Password",msg); login_screen()
        else: messagebox.showerror("Reset failed",msg)
    button(form,"Reset Password",reset).pack(fill="x")
    button(form,"Back to Login",login_screen,GREY).pack(fill="x",pady=8)

def show_package_comparison():
    packages,tests=get_package_comparison()
    win=popup("Package Comparison")
    label(win,"Package comparison — included screening tests (not diagnosis)",12,True,DARK).pack(anchor="w", pady=(0, 10))
    frame=tk.Frame(win,bg=BG); frame.pack(fill="both",expand=True)
    canvas=tk.Canvas(frame,bg=WHITE,width=900,height=460)
    vs=ttk.Scrollbar(frame,orient="vertical",command=canvas.yview)
    hs=ttk.Scrollbar(frame,orient="horizontal",command=canvas.xview)
    canvas.configure(yscrollcommand=vs.set,xscrollcommand=hs.set)
    canvas.pack(side="top",fill="both",expand=True); vs.pack(side="right",fill="y"); hs.pack(side="bottom",fill="x")
    inner=tk.Frame(canvas,bg=WHITE); canvas.create_window((0,0),window=inner,anchor="nw")
    tk.Label(inner,text="Package",font=("Segoe UI",9,"bold"),bg=PRIMARY,fg=WHITE,width=24).grid(row=0,column=0,sticky="nsew")
    tk.Label(inner,text="Price (Rs.)",font=("Segoe UI",9,"bold"),bg=PRIMARY,fg=WHITE,width=12).grid(row=0,column=1,sticky="nsew")
    for j,test in enumerate(tests,2):
        tk.Label(inner,text=test,font=("Segoe UI",8,"bold"),bg=PRIMARY,fg=WHITE,width=14,wraplength=100).grid(row=0,column=j,sticky="nsew")
    for i,(name,price,teststr) in enumerate(packages,1):
        included=set(teststr.split(","))
        tk.Label(inner,text=name,anchor="w",bg=BG,width=24).grid(row=i,column=0,sticky="nsew")
        tk.Label(inner,text=f"{price:.0f}",bg=BG,width=12).grid(row=i,column=1,sticky="nsew")
        for j,test in enumerate(tests,2):
            tk.Label(inner,text=("✓" if test in included else "—"),bg=WHITE,width=14).grid(row=i,column=j,sticky="nsew")
    inner.update_idletasks(); canvas.configure(scrollregion=canvas.bbox("all"))
    button(win,"Close",win.destroy).pack(pady=6)


def register_screen():
    form = auth_layout()
    label(form, "Create account", 22, True, DARK).pack(anchor="w", pady=(0, 12))
    boxes = {}
    for name in ["Name", "Username", "Password (min 8)", "Age", "Phone (10 digits)"]:
        label(form, name).pack(anchor="w")
        boxes[name] = entry(form, show="*" if name.startswith("Password") else "")
        boxes[name].pack(pady=(2, 8), ipady=3)

    def do_register():
        ok, msg = register_user(boxes["Name"].get().strip(), boxes["Username"].get().strip(),
                                boxes["Password (min 8)"].get(), boxes["Age"].get().strip(),
                                boxes["Phone (10 digits)"].get().strip())
        if ok:
            messagebox.showinfo("Success", msg)
            login_screen()
        else:
            messagebox.showerror("Error", msg)

    button(form, "Register", do_register).pack(fill="x", pady=(6, 0))
    button(form, "Back to login", login_screen, GREY).pack(fill="x", pady=8)


# ---------- Report window (patient and admin) ----------
def show_report(appt_id):
    rows = get_report(appt_id)
    if not rows:
        messagebox.showinfo("Report", "Report is not ready yet.")
        return
    package, status, remarks, rating, patient, date, slot = get_appointment(appt_id)
    win = popup("Report - Appointment " + str(appt_id))
    label(win, "Health Check-Up Report", 16, True, DARK).pack(anchor="w")
    label(win, f"{patient}  |  {package}  |  {date} {slot}", 10, False, GREY).pack(anchor="w", pady=(0, 8))
    table = make_table(win, ("Test", "Value", "Unit", "Normal Range", "Result"),
                       (140, 80, 80, 110, 90), height=len(rows))
    shown = []
    for i, (test, value, result) in enumerate(rows):
        unit, low, high = NORMAL[test]
        shown.append((i, test, value, unit, f"{low} - {high}", result))
    for r in shown:
        table.insert("", "end", values=r[1:], tags=(r[5],))
    label(win, "Doctor's remarks: " + (remarks or "-"), 10, True).pack(anchor="w", pady=8)

    def do_export():
        path = filedialog.asksaveasfilename(defaultextension=".pdf", initialfile=f"report_{appt_id}.pdf",
                    filetypes=[("PDF file","*.pdf"),("Text file","*.txt")])
        if path:
            try:
                if path.lower().endswith(".pdf"):
                    export_report_pdf(appt_id, path)
                else:
                    export_report(appt_id, path)
                messagebox.showinfo("Saved", "Report saved successfully.")
            except ImportError:
                messagebox.showwarning("PDF library missing", "Install reportlab with: pip install reportlab. Saving TXT instead.")
                txt_path = os.path.splitext(path)[0] + ".txt"
                export_report(appt_id, txt_path)
                messagebox.showinfo("Saved", "Text report saved: " + txt_path)
    button(win, "Export Report (PDF / TXT)", do_export).pack(anchor="e")
    button(win, "Show QR Ticket", lambda: show_qr_ticket(appt_id)).pack(anchor="e", pady=5)


def show_qr_ticket(appt_id):
    info = get_appointment(appt_id)
    if not info:
        return
    package,status,remarks,rating,patient,date,slot = info
    ticket = popup("Appointment Ticket")
    label(ticket, "Appointment Ticket", 16, True, DARK).pack(anchor="w")
    label(ticket, f"Patient: {patient}", 11).pack(anchor="w", pady=2)
    label(ticket, f"Appointment: #{appt_id}   Token: {get_token(appt_id)}", 11, True).pack(anchor="w", pady=2)
    _clinic = get_appointment_clinic(appt_id)
    label(ticket, f"Clinic: {_clinic[0]}", 11, True).pack(anchor="w", pady=2)
    if _clinic[1]:
        tk.Label(ticket, text="Address: " + _clinic[1], font=("Segoe UI", 10), bg=BG, fg=GREY, wraplength=420, justify="left").pack(anchor="w", pady=2)
    label(ticket, f"Package: {package}", 11).pack(anchor="w", pady=2)
    label(ticket, f"Date: {date}    Slot: {slot}", 11).pack(anchor="w", pady=2)
    label(ticket, f"Status: {status}", 11).pack(anchor="w", pady=2)
    assigned=get_assigned_staff(appt_id)
    label(ticket, f"Assigned staff: {assigned[0]}", 10, False, GREY).pack(anchor="w", pady=2)
    try:
        import qrcode
        img = qrcode.make(f"Health Check-Up|Appointment:{appt_id}|Token:{get_token(appt_id)}")
        save_path = os.path.join(os.getcwd(), f"ticket_{appt_id}.png")
        img.save(save_path)
        photo = tk.PhotoImage(file=save_path)
        qr_label = tk.Label(ticket, image=photo, bg=BG)
        qr_label.image = photo
        qr_label.pack(pady=10)
        label(ticket, "QR saved to " + save_path, 8, False, GREY).pack()
    except ImportError:
        label(ticket, "Optional QR feature: install package with `pip install qrcode[pil]`", 9, False, GREY).pack(pady=8)
    button(ticket, "Close", ticket.destroy).pack(pady=5)

def show_hindi_help():
    win=popup("सहायता / जानकारी")
    lines=[
      ("अपॉइंटमेंट कैसे बुक करें?","पैकेज, तारीख और समय चुनकर Book Appointment दबाएँ।"),
      ("रिपोर्ट कब मिलेगी?","एडमिन द्वारा परिणाम दर्ज करने के बाद रिपोर्ट उपलब्ध होगी।"),
      ("क्या रिपोर्ट मेडिकल डायग्नोसिस है?","नहीं। यह कॉलेज प्रोजेक्ट का डेमो है।"),
      ("अपॉइंटमेंट कैसे रद्द करें?","बुक किए गए अपॉइंटमेंट को चुनकर Cancel दबाएँ।")]
    for q,a in lines:
        label(win,q,10,True,DARK).pack(anchor="w",pady=(5,0))
        label(win,a,9,False,GREY).pack(anchor="w")
    button(win,"Close",win.destroy).pack(pady=8)

def support_window():
    win=popup("Support / Feedback")
    label(win,"Describe a question, issue, or suggestion for this prototype.",10,False,GREY).pack(anchor="w",pady=5)
    topic=entry(win,45);topic.pack(fill="x",pady=4);topic.insert(0,"Subject")
    text=tk.Text(win,width=60,height=8,wrap="word",font=FONT);text.pack(fill="both",expand=True,pady=5)
    def submit():
        subject=topic.get().strip();body=text.get("1.0","end-1c").strip()
        if not subject or subject=="Subject" or not body:messagebox.showerror("Support","Enter a subject and message.");return
        actor=current_user[1] if current_user else "Guest"
        audit(actor,"Support request submitted",subject+" | "+body[:500])
        messagebox.showinfo("Support","Your message has been saved to the prototype audit log.")
        win.destroy()
    button(win,"Submit",submit).pack(pady=5)


def show_faq():
    win = popup("Help / FAQ")
    faq = [
        ("How do I book?", "Choose a package, date and available time slot, then click Book."),
        ("Can I reschedule?", "Select a booked appointment and use Reschedule."),
        ("Can I cancel?", "Booked or Confirmed appointments can be cancelled."),
        ("When is my report ready?", "The report appears after admin enters the results."),
        ("How do I get my bill?", "Your appointment list shows bill status. Admin can mark payment received."),
        ("Are results diagnostic?", "No. This college prototype uses illustrative ranges and is not medical advice."),
    ]
    for q,a in faq:
        label(win, q, 10, True, DARK).pack(anchor="w", pady=(6,0))
        label(win, a, 9, False, GREY).pack(anchor="w")
    button(win, "Close", win.destroy).pack(pady=10)

def compare_reports(user_id):
    reports = get_completed_reports(user_id)
    if len(reports) < 2:
        messagebox.showinfo("Compare reports", "At least two completed check-ups are needed.")
        return
    win = popup("Report Comparison")
    label(win, "Choose two completed appointments to compare", 12, True, DARK).pack(anchor="w")
    values = [f"#{r[0]} — {r[1]} — {r[2]}" for r in reports]
    first = ttk.Combobox(win, values=values, state="readonly", width=42)
    second = ttk.Combobox(win, values=values, state="readonly", width=42)
    first.pack(pady=5); second.pack(pady=5)
    first.current(0); second.current(1)
    canvas = tk.Canvas(win, width=680, height=300, bg=WHITE, highlightthickness=0)
    canvas.pack(pady=10)
    def draw():
        try:
            id1, id2 = reports[first.current()][0], reports[second.current()][0]
        except Exception:
            return
        if id1==id2:
            messagebox.showwarning("Compare","Choose two different appointments."); return
        r1, r2 = {x[0]:x[1] for x in get_report_values(id1)}, {x[0]:x[1] for x in get_report_values(id2)}
        common = [t for t in r1 if t in r2]
        canvas.delete("all")
        if not common:
            canvas.create_text(340,150,text="No common tests to compare",fill=GREY)
            return
        canvas.create_text(15,15,text="Illustrative report comparison (values are not diagnosis)",anchor="w",fill=DARK)
        maxv=max(max(float(r1[t]),float(r2[t])) for t in common) or 1
        for i,t in enumerate(common):
            x=45+i*100
            h1=150*float(r1[t])/maxv; h2=150*float(r2[t])/maxv
            canvas.create_rectangle(x,220-h1,x+28,220,fill=BLUE)
            canvas.create_rectangle(x+32,220-h2,x+60,220,fill=ACCENT)
            canvas.create_text(x+30,235,text=t[:12],font=("Segoe UI",8))
            canvas.create_text(x+14,210-h1,text=str(r1[t]),font=("Segoe UI",8))
            canvas.create_text(x+46,210-h2,text=str(r2[t]),font=("Segoe UI",8))
        canvas.create_text(560,30,text="Blue: first  |  Teal: second",fill=GREY)
    button(win, "Compare", draw).pack()
    draw()


def get_doctor_appointments(doctor_id):
    cur.execute("""SELECT a.id,u.name,a.package,a.date,a.slot,a.status
                 FROM appointments a JOIN users u ON u.id=a.user_id
                 WHERE a.doctor_id=? ORDER BY a.date DESC,a.id DESC""",(doctor_id,))
    return cur.fetchall()


def doctor_dashboard_window():
    win=popup("Doctor Dashboard (Prototype)")
    doctors=get_doctors()
    if not doctors:
        label(win,"No doctors available. Add doctors from the Admin > Doctors tab.",10,False,GREY).pack(pady=10)
        button(win,"Close",win.destroy).pack(pady=5);return
    label(win,"Select doctor",11,True,DARK).pack(anchor="w",padx=8,pady=5)
    doctor_box=ttk.Combobox(win,values=[f"{d[0]} - {d[1]} ({d[3]})" for d in doctors],state="readonly",width=45)
    doctor_box.current(0);doctor_box.pack(anchor="w",padx=8)
    table=make_table(win,("ID","Patient","Package","Date","Slot","Status"),(45,150,130,110,95,95),height=8)
    def refresh():
        if doctor_box.current()<0:return
        rows=get_doctor_appointments(doctors[doctor_box.current()][0])
        fill_table(table,rows,tag_col=5)
    doctor_box.bind("<<ComboboxSelected>>",lambda e:refresh())
    def view_history():
        apid=selected_id(table)
        if not apid:return
        cur.execute("SELECT u.id,u.name FROM appointments a JOIN users u ON u.id=a.user_id WHERE a.id=?",(apid,))
        patient=cur.fetchone()
        if not patient:return
        details,stamp=get_medical_history(patient[0])
        messagebox.showinfo("Patient Medical History",f"Patient: {patient[1]}\nLast updated: {stamp or 'Not recorded'}\n\n{details or 'No history provided.'}")
    def view_report():
        apid=selected_id(table)
        if apid:show_report(apid)
    def enter_results():
        apid=selected_id(table)
        if apid:results_window(apid,refresh)
    buttons=tk.Frame(win,bg=BG);buttons.pack(pady=6)
    button(buttons,"Patient History",view_history,GREY).pack(side="left",padx=3)
    button(buttons,"View Report",view_report,BLUE).pack(side="left",padx=3)
    button(buttons,"Enter Results",enter_results,GREEN).pack(side="left",padx=3)
    button(win,"Close",win.destroy).pack(pady=4)
    refresh()


def doctor_account_dashboard(user_id):
    doctor_id=get_doctor_id_for_user(user_id)
    if not doctor_id:
        messagebox.showerror("Doctor account","This account is not linked to a doctor profile.")
        login_screen(); return
    cur.execute("SELECT name,specialization FROM doctors WHERE id=?",(doctor_id,))
    doc=cur.fetchone()
    clear_screen(); header("Doctor Dashboard - "+doc[0],doc[1] or "Doctor Portal")
    toolbar=tk.Frame(root,bg=BG); toolbar.pack(fill="x",padx=12,pady=5)
    button(toolbar,"Change Password",lambda: change_password_window(user_id),BLUE).pack(side="left",padx=3)
    button(toolbar,"My Appointments",lambda:refresh(),GREEN).pack(side="left",padx=3)
    table=make_table(root,("ID","Patient","Package","Date","Slot","Status"),(45,160,140,110,100,100),height=12)
    def refresh():
        fill_table(table,get_doctor_appointments(doctor_id),tag_col=5)
    def history():
        apid=selected_id(table)
        if not apid:return
        cur.execute("SELECT u.id,u.name FROM appointments a JOIN users u ON u.id=a.user_id WHERE a.id=? AND a.doctor_id=?",(apid,doctor_id))
        patient=cur.fetchone()
        if patient:
            details,stamp=get_medical_history(patient[0])
            messagebox.showinfo("Patient History",f"Patient: {patient[1]}\nUpdated: {stamp or 'Not recorded'}\n\n{details or 'No history provided.'}")
    def report():
        apid=selected_id(table)
        if apid:show_report(apid)
    def results():
        apid=selected_id(table)
        if apid:results_window(apid,refresh)
    bar=tk.Frame(root,bg=BG);bar.pack(pady=6)
    button(bar,"View Patient History",history,GREY).pack(side="left",padx=4)
    button(bar,"View Report",report,BLUE).pack(side="left",padx=4)
    button(bar,"Enter Results",results,ORANGE).pack(side="left",padx=4)
    refresh()

def change_password_window(user_id):
    win=popup("Change Password")
    fields=[]
    for text in ["Old password","New password","Confirm password"]:
        label(win,text).pack(anchor="w")
        e=entry(win,28,show="*");e.pack(pady=4);fields.append(e)
    def save():
        ok,msg=change_password(user_id,fields[0].get(),fields[1].get(),fields[2].get())
        if ok:messagebox.showinfo("Password",msg);win.destroy()
        else:messagebox.showerror("Password",msg)
    button(win,"Save",save).pack(pady=8)


def show_doctors_window():
    win=popup("Doctors / Consultation Information")
    rows=get_doctors()
    if not rows:
        label(win,"No doctor information has been added yet.",11,False,GREY).pack(pady=12)
    else:
        table=make_table(win,("Name","Qualification","Specialization","Phone","Availability"),(150,130,150,110,150),height=8)
        fill_table(table,[r[1:6] for r in rows])
        info=tk.Text(win,width=75,height=6,wrap="word",font=FONT)
        info.pack(fill="x",padx=8,pady=6)
        def detail():
            sel=table.selection()
            if not sel:return
            values=table.item(sel[0],"values")
            doctor=next((r for r in rows if r[1]==values[0]),None)
            info.delete("1.0","end")
            if doctor: info.insert("1.0",doctor[6] or "No consultation information provided.")
        table.bind("<<TreeviewSelect>>",lambda e:detail())
    button(win,"Close",win.destroy).pack(pady=6)


def medical_history_window(user_id):
    win=popup("My Medical History")
    label(win,"Record information you want your check-up team to know (optional).",10,False,GREY).pack(anchor="w",pady=4)
    label(win,"Examples: allergies, ongoing conditions, medicines, previous surgeries, or notes.",9,False,GREY).pack(anchor="w")
    details,stamp=get_medical_history(user_id)
    text=tk.Text(win,width=65,height=12,wrap="word",font=FONT)
    text.pack(fill="both",expand=True,padx=8,pady=8)
    text.insert("1.0",details)
    if stamp: label(win,"Last updated: "+stamp,9,False,GREY).pack(anchor="w")
    def save():
        save_medical_history(user_id,text.get("1.0","end-1c"))
        messagebox.showinfo("Saved","Medical history saved.")
        win.destroy()
    button(win,"Save History",save).pack(pady=5)
    button(win,"Close",win.destroy).pack(pady=4)


def show_patient_history(user_id):
    win=popup("Appointment History")
    rows=get_appointments(user_id)
    table=make_table(win,("ID","Package","Date","Slot","Status","Amount","Bill"),(45,150,110,95,100,85,85),height=12)
    fill_table(table,[r[:1]+r[2:] for r in rows],tag_col=4)
    def view():
        i=selected_id(table)
        if i: show_report(i)
    button(win,"View Selected Report",view).pack(pady=5)
    button(win,"Close",win.destroy).pack(pady=4)

# ---------- Patient screen ----------
def profile_window(user_id):
    win = popup("Patient Profile")
    data = get_profile(user_id)
    label(win, "Update profile", 14, True, DARK).pack(anchor="w", pady=(0,8))
    labels = ["Name","Age","Phone"]
    boxes=[]
    for text,val in zip(labels,[data[0],data[2],data[3]]):
        label(win,text).pack(anchor="w")
        e=entry(win,30); e.insert(0,str(val)); e.pack(pady=3,ipady=2); boxes.append(e)
    label(win, "Emergency contact name").pack(anchor="w",pady=(8,0))
    ec=get_emergency_contact(user_id)
    ecn=entry(win,30); ecn.insert(0,ec[0]); ecn.pack(pady=3,ipady=2)
    label(win, "Emergency contact phone").pack(anchor="w")
    ecp=entry(win,30); ecp.insert(0,ec[1]); ecp.pack(pady=3,ipady=2)
    def save():
        ok,msg=update_profile(user_id,boxes[0].get(),boxes[1].get(),boxes[2].get())
        if not ok:
            messagebox.showerror("Error",msg); return
        ok2,msg2=save_emergency_contact(user_id,ecn.get().strip(),ecp.get().strip())
        if not ok2:
            messagebox.showerror("Error",msg2); return
        messagebox.showinfo("Saved","Profile and emergency contact updated.")
        win.destroy()
    button(win,"Save",save).pack(pady=10)


def patient_payment_window(user_id, appt_id):
    """Prototype patient payment flow: UPI/Card are simulated; Cash is recorded as payable at clinic."""
    cur.execute("SELECT package,date,slot,status,amount,paid,payment_method FROM appointments WHERE id=? AND user_id=?", (appt_id,user_id))
    row=cur.fetchone()
    if not row:
        messagebox.showerror("Payment", "Appointment not found for this patient.")
        return
    package,date,slot,status,amount,paid,method=row
    if status == "Cancelled":
        messagebox.showerror("Payment", "Cancelled appointments cannot be paid.")
        return
    if paid:
        messagebox.showinfo("Payment", f"This appointment is already paid via {method or 'recorded method'}.")
        return
    win=popup("Payment Options")
    label(win, "Appointment Payment", 15, True, DARK).pack(anchor="w",pady=(0,8))
    for line in (f"Appointment ID: {appt_id}", f"Package: {package}", f"Date / Slot: {date} / {slot}", f"Amount due: ₹{float(amount or 0):.2f}"):
        label(win,line).pack(anchor="w",pady=2)
    label(win,"Choose payment method",12,True,DARK).pack(anchor="w",pady=(10,3))
    method_box=ttk.Combobox(win,values=["UPI (Demo)","Card (Demo)","Cash at Clinic"],state="readonly",width=24)
    method_box.set("UPI (Demo)"); method_box.pack(anchor="w",pady=4)
    info=tk.Label(win,text="UPI/Card payments are simulated for this college prototype. No real transaction occurs.",
                  bg=BG,fg=GREY,font=("Segoe UI",9),wraplength=350,justify="left")
    info.pack(anchor="w",pady=5)
    def method_changed(_=None):
        if method_box.get()=="Cash at Clinic":
            info.config(text="Cash is selected. Your bill will remain unpaid until clinic staff/admin records the cash payment.")
        else:
            info.config(text="Demo payment: confirming will simulate a successful UPI/Card transaction. No real money is transferred.")
    method_box.bind("<<ComboboxSelected>>",method_changed)
    def confirm():
        choice=method_box.get()
        if not choice:
            messagebox.showwarning("Payment","Please choose a payment method."); return
        if choice=="Cash at Clinic":
            cur.execute("UPDATE appointments SET payment_method='Cash' WHERE id=? AND user_id=? AND paid=0",(appt_id,user_id))
            audit(str(user_id),"Cash payment selected",f"Appointment {appt_id}")
            conn.commit()
            messagebox.showinfo("Payment Option Saved","Cash payment selected. Please pay at the clinic; admin will mark the bill paid after receiving payment.")
        else:
            real_method="UPI" if choice.startswith("UPI") else "Card"
            ok,msg=mark_paid(appt_id,real_method)
            if ok:
                messagebox.showinfo("Demo Payment Successful",f"Simulated {real_method} payment recorded for ₹{float(amount or 0):.2f}.\nNo real transaction was processed.")
            else:
                messagebox.showerror("Payment",msg)
        win.destroy()
    button(win,"Confirm Payment Option",confirm,GREEN).pack(pady=10)
    button(win,"Close",win.destroy,GREY).pack(pady=4)

def draw_line_chart(canvas, points, title, unit="", low=None, high=None, color=PRIMARY):
    """points = [(label, value), ...]. Simple line chart on a Tk Canvas (no extra library)."""
    canvas.delete("all")
    try:
        width = max(canvas.winfo_width(), 700)
        height = max(canvas.winfo_height(), 300)
    except tk.TclError:
        width, height = 700, 300
    canvas.configure(bg=WHITE, highlightthickness=0)
    canvas.create_text(24, 22, text=title, anchor="w", font=("Segoe UI", 14, "bold"), fill=DARK)
    if not points:
        canvas.create_text(width / 2, height / 2, text="No data available yet", fill=GREY,
                           font=("Segoe UI", 11))
        return
    left, right, top, bottom = 64, width - 34, 58, height - 50
    values = [v for _, v in points]
    lo_v, hi_v = min(values), max(values)
    if low is not None:
        lo_v = min(lo_v, low)
    if high is not None:
        hi_v = max(hi_v, high)
    if hi_v == lo_v:
        hi_v = lo_v + 1
    pad = (hi_v - lo_v) * 0.15
    lo_v, hi_v = lo_v - pad, hi_v + pad
    if min(values) >= 0 and lo_v < 0:
        lo_v = 0

    def y_of(v):
        return bottom - (v - lo_v) / (hi_v - lo_v) * (bottom - top)

    def x_of(i):
        if len(points) == 1:
            return (left + right) / 2
        return left + i * (right - left) / (len(points) - 1)

    if low is not None and high is not None:      # green band = normal range
        canvas.create_rectangle(left, y_of(min(high, hi_v)), right, y_of(max(low, lo_v)),
                                fill="#e3f6ec", outline="")
        canvas.create_text(right - 4, y_of(min(high, hi_v)) + 10, text="normal range", anchor="e",
                           font=("Segoe UI", 8), fill=GREEN)
    for g in range(5):
        value = lo_v + (hi_v - lo_v) * g / 4
        canvas.create_line(left, y_of(value), right, y_of(value), fill="#e7eef3", dash=(2, 3))
        shown = f"{value:.0f}" if hi_v - lo_v >= 5 else f"{value:.1f}"
        canvas.create_text(left - 8, y_of(value), text=shown, anchor="e", font=("Segoe UI", 8), fill=GREY)
    if unit:
        canvas.create_text(left - 8, top - 24, text=unit, anchor="e", font=("Segoe UI", 8, "bold"), fill=GREY)
    if len(points) > 1:
        coords = []
        for i, (_, v) in enumerate(points):
            coords += [x_of(i), y_of(v)]
        canvas.create_line(*coords, fill=color, width=3)
    for i, (name, v) in enumerate(points):
        x, y = x_of(i), y_of(v)
        canvas.create_oval(x - 6, y - 6, x + 6, y + 6, fill=WHITE, outline=color, width=3)
        canvas.create_text(x, y - 17, text=f"{v:g}", font=("Segoe UI", 9, "bold"), fill=DARK)
        canvas.create_text(x, bottom + 18, text=name, font=("Segoe UI", 8), fill=GREY)


def draw_gauge(canvas, score):
    """Half-circle gauge for the health score (0-100)."""
    canvas.delete("all")
    canvas.configure(bg=WHITE, highlightthickness=0)
    cx, cy, r = 150, 140, 105
    canvas.create_arc(cx - r, cy - r, cx + r, cy + r, start=0, extent=180, style="arc",
                      width=22, outline="#e5edf2")
    if score is None:
        canvas.create_text(cx, cy - 30, text="--", font=("Segoe UI", 34, "bold"), fill=GREY)
        canvas.create_text(cx, cy + 8, text="No report yet", font=("Segoe UI", 10), fill=GREY)
        return
    colour = GREEN if score >= 80 else ORANGE if score >= 60 else RED
    if score > 0:
        canvas.create_arc(cx - r, cy - r, cx + r, cy + r, start=180, extent=-180 * score / 100,
                          style="arc", width=22, outline=colour)
    canvas.create_text(cx, cy - 34, text=str(score), font=("Segoe UI", 36, "bold"), fill=colour)
    canvas.create_text(cx, cy + 4, text="health score / 100", font=("Segoe UI", 10), fill=GREY)
    canvas.create_text(cx, cy + 30, text="Excellent" if score >= 80 else "Fair" if score >= 60 else "Needs attention",
                       font=("Segoe UI", 11, "bold"), fill=colour)


BOOKING_HOOK = {}      # lets the comparison window pre-select a clinic in the booking tab


def show_clinic_comparison():
    clinics, packages, prices = get_price_matrix()
    win = popup("Compare Clinics and Prices")
    try:
        win.geometry("1080x700")
    except tk.TclError:
        pass
    label(win, "Compare clinics in Kolkata: blood-test package prices", 15, True, DARK).pack(anchor="w")
    label(win, "Choose the clinic whose location and price suit you. ★ marks the lowest price for each package.",
          10, False, GREY).pack(anchor="w", pady=(0, 8))

    cards = tk.Frame(win, bg=BG)
    cards.pack(fill="x", pady=(0, 8))
    accents = [BLUE, PURPLE, ORANGE, GREEN, PINK, CYAN]
    for n, c in enumerate(clinics):
        card = tk.Frame(cards, bg=WHITE, highlightbackground=mix(PRIMARY, WHITE, 0.6), highlightthickness=1)
        card.grid(row=n // 2, column=n % 2, sticky="nsew", padx=5, pady=4)
        cards.grid_columnconfigure(n % 2, weight=1)
        tk.Frame(card, bg=accents[n % len(accents)], height=4).pack(fill="x")
        tk.Label(card, text=c[1], font=("Segoe UI", 11, "bold"), bg=WHITE, fg=DARK, anchor="w").pack(fill="x", padx=10, pady=(6, 0))
        tk.Label(card, text=f"{c[2]}   •   Rating {c[6]:.1f} / 5", font=("Segoe UI", 9, "bold"), bg=WHITE,
                 fg=accents[n % len(accents)], anchor="w").pack(fill="x", padx=10)
        tk.Label(card, text="Address: " + c[3], font=FONT, bg=WHITE, fg="#334155", anchor="w", justify="left",
                 wraplength=450).pack(fill="x", padx=10, pady=(2, 0))
        tk.Label(card, text=f"Phone: {c[4]}     Hours: {c[5]}", font=("Segoe UI", 9), bg=WHITE, fg=GREY,
                 anchor="w").pack(fill="x", padx=10, pady=(0, 8))

    heads = []
    for c in clinics:                       # column names must be unique
        head = c[2] or c[1]
        heads.append(head if head not in heads else f"{head} ({c[0]})")
    columns = ("Package",) + tuple(heads)
    table = make_table(win, columns, (230,) + (140,) * len(clinics), height=9)
    rows = []
    for name, base_price, _tests in sorted(packages, key=lambda p: p[0]):
        offered = [prices[(c[0], name)] for c in clinics if (c[0], name) in prices]
        lowest = min(offered) if offered else None
        cells = []
        for c in clinics:
            price = prices.get((c[0], name))
            if price is None:
                cells.append("—")
            else:
                cells.append(("★ " if price == lowest else "") + f"Rs. {price:.0f}")
        rows.append((name,) + tuple(cells))
    fill_table(table, rows)

    bar = tk.Frame(win, bg=BG)
    bar.pack(fill="x", pady=8)
    label(bar, "Book at:").pack(side="left")
    pick = ttk.Combobox(bar, values=[f"{c[1]} - {c[2]}" for c in clinics], state="readonly", width=40, font=FONT)
    pick.pack(side="left", padx=8)
    if clinics:
        pick.current(0)

    def go():
        select = BOOKING_HOOK.get("select")
        index = pick.current()
        if select and index >= 0:
            select(clinics[index][0])
            win.destroy()
        else:
            messagebox.showinfo("Clinic", "Open the patient dashboard to book an appointment.")

    button(bar, "Book at this clinic", go, GREEN).pack(side="left")
    button(bar, "Close", win.destroy, SLATE).pack(side="right")
    label(win, "Prices are per package at each clinic (home-collection fee is extra). Clinic details are sample demo data.",
          9, False, GREY).pack(anchor="w")


def notifications_window(user_id, on_read=None):
    win = popup("Notifications")
    label(win, "Your notifications", 16, True, DARK).pack(anchor="w", pady=(0, 6))
    table = make_table(win, ("ID", "Time", "Message", "State"), (40, 130, 470, 70), height=12)
    rows = get_notifications(user_id)
    fill_table(table, rows, tag_col=3)
    if not rows:
        label(win, "No notifications yet. Booking, confirmation, payment and report updates appear here.",
              10, False, GREY).pack(anchor="w", pady=8)
    mark_notifications_read(user_id)
    if on_read:
        on_read()
    button(win, "Close", win.destroy, SLATE).pack(pady=8)


def patient_screen():
    clear_screen()
    uid, name, _ = current_user
    header("Welcome, " + name, "Patient Dashboard")
    tip_bar = tk.Frame(root, bg=mix(ACCENT, WHITE, 0.82))
    tip_bar.pack(fill="x", padx=14, pady=(8, 0))
    tk.Label(tip_bar, text="♥  Health tip:  " + random.choice(HEALTH_TIPS), bg=mix(ACCENT, WHITE, 0.82),
             fg=DARK, font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", padx=12, pady=6)
    upcoming = get_upcoming(uid)
    if upcoming:
        tomorrow=str(datetime.date.today()+datetime.timedelta(days=1))
        tomorrow_appts=[r for r in upcoming if r[2]==tomorrow]
        reminder = tk.Frame(root, bg="#fef3c7")
        reminder.pack(fill="x", padx=14, pady=(6,0))
        tk.Label(reminder, text=("Your check-up is tomorrow! "+" | ".join(f"#{r[0]} {r[1]} at {r[3]}" for r in tomorrow_appts)
            if tomorrow_appts else "Upcoming reminder: "+" | ".join(f"#{r[0]} {r[1]} on {r[2]} at {r[3]}" for r in upcoming[:2])),
            bg="#fef3c7", fg="#92400e", font=FONT).pack(padx=8,pady=5)
    toolbar = tk.Frame(root, bg=BG)
    toolbar.pack(fill="x", padx=14, pady=(4,0))
    toolbar_top = tk.Frame(toolbar, bg=BG); toolbar_top.pack(fill="x", pady=2)
    toolbar_bottom = tk.Frame(toolbar, bg=BG); toolbar_bottom.pack(fill="x", pady=2)
    button(toolbar_top, "Help / FAQ", show_faq, SKY).pack(side="left", padx=3)
    button(toolbar_top, "Support", support_window, AMBER).pack(side="left", padx=3)
    button(toolbar_top, "हिंदी सहायता", show_hindi_help, PINK).pack(side="left", padx=3)
    button(toolbar_top, "Compare Packages", show_package_comparison, INDIGO).pack(side="left", padx=3)
    button(toolbar_top, "Compare Clinics", show_clinic_comparison, CYAN).pack(side="left", padx=3)
    button(toolbar_top, "Compare Reports", lambda: compare_reports(uid), PURPLE).pack(side="left", padx=3)
    button(toolbar_bottom, "Profile / Emergency Contact", lambda: profile_window(uid), PRIMARY).pack(side="left", padx=3)
    button(toolbar_bottom, "Appointment History", lambda: show_patient_history(uid), ORANGE).pack(side="left", padx=3)
    button(toolbar_bottom, "Medical History", lambda: medical_history_window(uid), CYAN).pack(side="left", padx=3)
    button(toolbar_bottom, "View Doctors", show_doctors_window, BLUE).pack(side="left", padx=3)
    _unread = unread_count(uid)
    notif_btn = button(toolbar_bottom, "Notifications" + (f" ({_unread})" if _unread else ""),
                       lambda: notifications_window(uid, lambda: notif_btn.config(text=auto_icon("Notifications"))), PINK)
    notif_btn.pack(side="left", padx=3)

    cards = tk.Frame(root, bg=BG)
    cards.pack(fill="x", padx=14, pady=12)
    c_total = stat_card(cards, "Total bookings", BLUE)
    c_done = stat_card(cards, "Completed check-ups", GREEN)
    c_unpaid = stat_card(cards, "Unpaid bills", ORANGE)
    c_score = stat_card(cards, "Health score", PURPLE)
    _score_info = get_health_score(uid)
    c_score.config(text="--" if _score_info is None else f"{_score_info['score']}/100")
    c_next = stat_card(cards, "Next check-up", INDIGO)
    _next = get_upcoming(uid)
    c_next.config(text=short_date(_next[0][2]) if _next else "--", font=("Segoe UI", 22, "bold"))

    tabs = ttk.Notebook(root)
    tabs.pack(fill="both", expand=True, padx=14, pady=(0, 12))

    # --- Tab 1: book appointment ---
    tab1 = tk.Frame(tabs, bg=BG)
    tabs.add(tab1, text="Book Check-Up")
    # Scrollable booking page so controls below slot availability are visible
    # on smaller laptop screens and when Windows display scaling is enabled.
    booking_canvas = tk.Canvas(tab1, bg=BG, highlightthickness=0)
    booking_scrollbar = ttk.Scrollbar(tab1, orient="vertical", command=booking_canvas.yview)
    booking_canvas.configure(yscrollcommand=booking_scrollbar.set)
    booking_scrollbar.pack(side="right", fill="y")
    booking_canvas.pack(side="left", fill="both", expand=True)
    booking_content = tk.Frame(booking_canvas, bg=BG, padx=16, pady=7)
    booking_window = booking_canvas.create_window((0, 0), window=booking_content, anchor="nw")
    booking_content.bind("<Configure>", lambda e: booking_canvas.configure(scrollregion=booking_canvas.bbox("all")))
    booking_canvas.bind("<Configure>", lambda e: booking_canvas.itemconfigure(booking_window, width=e.width))
    def booking_mousewheel(event):
        booking_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
    def bind_booking_wheel(_event=None):
        booking_canvas.bind_all("<MouseWheel>", booking_mousewheel)
    def unbind_booking_wheel(_event=None):
        booking_canvas.unbind_all("<MouseWheel>")
    booking_canvas.bind("<Enter>", bind_booking_wheel)
    booking_canvas.bind("<Leave>", unbind_booking_wheel)
    packages = {p[0]: p for p in get_packages()}
    clinics = {f"{c[1]} - {c[2]}": c for c in get_clinics()}
    label(booking_content, "Select clinic").grid(row=0, column=0, sticky="w", pady=6)
    clinic_row = tk.Frame(booking_content, bg=BG)
    clinic_row.grid(row=0, column=1, padx=15, sticky="w")
    clinic_box = ttk.Combobox(clinic_row, values=list(clinics), state="readonly", width=36, font=FONT)
    clinic_box.pack(side="left")
    button(clinic_row, "Compare Clinics", show_clinic_comparison, CYAN).pack(side="left", padx=(8, 0))
    clinic_info = tk.Label(booking_content, text="", font=FONT, fg=PRIMARY, bg=BG, wraplength=640, justify="left")
    clinic_info.grid(row=1, column=0, columnspan=2, sticky="w", padx=8, pady=(0, 4))

    def selected_clinic_id():
        chosen = clinics.get(clinic_box.get())
        return chosen[0] if chosen else None

    label(booking_content, "Select package").grid(row=2, column=0, sticky="w", pady=6)
    package = ttk.Combobox(booking_content, values=list(packages), state="readonly", width=30, font=FONT)
    package.grid(row=2, column=1, padx=15)
    info = tk.Label(booking_content, text="Choose a package to see price and tests.", font=FONT, fg=GREY, bg=BG,
                    wraplength=500, justify="left")
    info.grid(row=3, column=0, columnspan=2, sticky="w", pady=4)

    def show_info(event):
        p = packages[package.get()]
        cid = selected_clinic_id()
        price = (get_clinic_price(cid, p[0]) if cid else None) or p[1]
        text = "Price at this clinic: Rs. " + str(int(price)) + "\nTests: " + p[2].replace(",", ", ")
        best = cheapest_clinic(p[0])
        if best:
            text += f"\nLowest price: Rs. {best[2]:.0f} at {best[0]} ({best[1]})"
        info.config(text=text, fg=DARK)

    package.bind("<<ComboboxSelected>>", show_info)
    label(booking_content, "Package helper (choose your interest)").grid(row=4, column=0, sticky="w", pady=6)
    interest = ttk.Combobox(booking_content, values=["General check-up","Heart health","Diabetes screening","Senior citizen","Comprehensive","Thyroid screening","Liver screening","Kidney screening","Vitamin screening","Respiratory screening","Women’s wellness","Metabolic screening","Liver-Kidney combo"], state="readonly", width=30, font=FONT)
    interest.grid(row=4, column=1, padx=15)
    def recommend(event=None):
        mapping={"General check-up":"Basic","Heart health":"Heart Wellness Plus","Diabetes screening":"Diabetes",
                 "Senior citizen":"Senior Citizen","Comprehensive":"Full Body","Thyroid screening":"Thyroid Screening",
                 "Liver screening":"Liver Health Screening","Kidney screening":"Kidney Health Screening",
                 "Vitamin screening":"Vitamin Screening","Respiratory screening":"Respiratory Wellness",
                 "Women’s wellness":"Women's Wellness","Metabolic screening":"Metabolic Screening",
                 "Liver-Kidney combo":"Liver-Kidney Combo"}
        wanted=mapping.get(interest.get())
        cid = selected_clinic_id()
        if wanted in packages and (cid is None or get_clinic_price(cid, wanted) is not None):
            package.set(wanted); show_info(None); update_service_info()
        elif wanted in packages:
            messagebox.showinfo("Package", wanted + " is not offered at the selected clinic. Try another clinic or use Compare Clinics.")
    interest.bind("<<ComboboxSelected>>",recommend)
    # Service choice: clinic or home blood/sample collection, with transparent price difference.
    label(booking_content, "Check-up location").grid(row=5, column=0, sticky="w", pady=6)
    service_mode = tk.StringVar(value="Clinic")
    mode_frame = tk.Frame(booking_content, bg=BG); mode_frame.grid(row=5, column=1, sticky="w", padx=15)
    tk.Radiobutton(mode_frame, text="Clinic / Hospital", variable=service_mode, value="Clinic", bg=BG, fg=DARK,
                   font=FONT, command=lambda: update_service_info()).pack(side="left", padx=(0,12))
    tk.Radiobutton(mode_frame, text="Home Sample Collection", variable=service_mode, value="Home Collection", bg=BG, fg=DARK,
                   font=FONT, command=lambda: update_service_info()).pack(side="left")
    label(booking_content, "Home collection address").grid(row=6, column=0, sticky="w", pady=6)
    service_address = entry(booking_content, 44); service_address.grid(row=6, column=1, padx=15, sticky="w")
    service_price_info = tk.Label(booking_content, text="Clinic price: select a package", bg=BG, fg=PRIMARY, font=FONT, wraplength=560, justify="left")
    service_price_info.grid(row=7, column=0, columnspan=2, sticky="w", padx=8, pady=4)
    def update_service_info(event=None):
        selected = package.get()
        prices = get_package_service_prices(selected, selected_clinic_id())
        if not prices:
            service_price_info.config(text="Select a package to see clinic/home price.")
            return
        if prices["home"] is None:
            service_price_info.config(text=f"Clinic: Rs. {prices['clinic']:.0f} | Home collection unavailable: package includes clinic-only test(s).", fg=ORANGE)
            if service_mode.get() == "Home Collection":
                service_mode.set("Clinic")
        else:
            service_price_info.config(text=f"Clinic: Rs. {prices['clinic']:.0f} | Home collection: Rs. {prices['home']:.0f} (includes Rs. {HOME_COLLECTION_FEE} collection fee)", fg=PRIMARY)
        service_address.configure(state="normal" if service_mode.get()=="Home Collection" else "disabled")
    package.bind("<<ComboboxSelected>>", lambda e: (show_info(e), update_service_info(e)))
    service_mode.trace_add("write", lambda *_: update_service_info())
    update_service_info()
    label(booking_content,"Discount coupon (optional)").grid(row=8,column=0,sticky="w",pady=6)
    coupon=entry(booking_content,30); coupon.grid(row=8,column=1,padx=15)
    label(booking_content, "Date (YYYY-MM-DD)").grid(row=9, column=0, sticky="w", pady=6)
    try:
        from tkcalendar import DateEntry
        date = DateEntry(booking_content, width=29, date_pattern="yyyy-mm-dd", mindate=datetime.date.today(),
                         font=FONT)
        date.set_date(datetime.date.today() + datetime.timedelta(days=1))
        date.grid(row=9, column=1, padx=15)
    except ImportError:
        date = entry(booking_content, 32)
        date.insert(0, str(datetime.date.today() + datetime.timedelta(days=1)))
        date.grid(row=9, column=1, padx=15, ipady=2)
    label(booking_content, "Time slot").grid(row=10, column=0, sticky="w", pady=6)
    slot = ttk.Combobox(booking_content, values=SLOTS, state="readonly", width=30, font=FONT)
    slot.grid(row=10, column=1, padx=15)

    # Live slot availability for the selected date
    availability_frame = tk.LabelFrame(booking_content, text="Slot Availability for Selected Date", bg=BG, fg=DARK, font=FONT)
    availability_frame.grid(row=11, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 4))
    availability_tree = ttk.Treeview(availability_frame, columns=("slot", "booked", "remaining", "status"),
                                    show="headings", height=3)
    for col, heading, width in (("slot", "Time Slot", 115), ("booked", "Booked", 70),
                                 ("remaining", "Available", 80), ("status", "Status", 110)):
        availability_tree.heading(col, text=heading)
        availability_tree.column(col, width=width, anchor="center")
    avail_scroll = ttk.Scrollbar(availability_frame, orient="vertical", command=availability_tree.yview)
    availability_tree.configure(yscrollcommand=avail_scroll.set)
    availability_tree.pack(side="left", fill="x", expand=True, padx=(5,0), pady=5)
    avail_scroll.pack(side="right", fill="y", padx=(0,5), pady=5)
    availability_tree.tag_configure("available", foreground="#16803c")
    availability_tree.tag_configure("full", foreground="#c62828")
    availability_tree.tag_configure("unavailable", foreground="#777777")

    def refresh_slot_availability(event=None):
        selected_date = date.get().strip()
        try:
            datetime.datetime.strptime(selected_date, "%Y-%m-%d")
        except ValueError:
            availability_tree.delete(*availability_tree.get_children())
            slot.configure(values=[])
            slot.set("")
            return
        data = get_slot_availability(selected_date, 0, selected_clinic_id())
        availability_tree.delete(*availability_tree.get_children())
        selectable = []
        for slot_name, booked_count, remaining, state in data:
            availability_tree.insert("", "end", values=(slot_name, f"{booked_count}/{MAX_PER_SLOT}", remaining, state),
                                    tags=("available" if state == "AVAILABLE" else "full" if state == "FULL" else "unavailable",))
            if state == "AVAILABLE":
                selectable.append(slot_name)
        slot.configure(values=selectable)
        if slot.get() not in selectable:
            slot.set(selectable[0] if selectable else "")

    # Date picker selection and manual date typing both refresh the availability table.
    date.bind("<<DateEntrySelected>>", refresh_slot_availability)
    date.bind("<KeyRelease>", refresh_slot_availability)
    date.bind("<FocusOut>", refresh_slot_availability)
    refresh_slot_availability()

    def on_clinic_change(event=None):
        cid = selected_clinic_id()
        if cid is None:
            return
        c = clinics[clinic_box.get()]
        clinic_info.config(text=f"Address: {c[3]}\nPhone: {c[4]}     Hours: {c[5]}     Rating: {c[6]:.1f} / 5")
        offered = [p[0] for p in get_clinic_packages(cid)]
        package.configure(values=offered)
        if package.get() not in offered:
            package.set("")
            info.config(text="Choose a package to see price and tests.", fg=GREY)
        update_service_info()
        refresh_slot_availability()
        if package.get():
            show_info(None)

    def pick_clinic(clinic_id):
        for text_label, c in clinics.items():
            if c[0] == clinic_id:
                clinic_box.set(text_label)
        on_clinic_change()
        tabs.select(tab1)

    clinic_box.bind("<<ComboboxSelected>>", on_clinic_change)
    BOOKING_HOOK["select"] = pick_clinic
    if clinics:
        clinic_box.current(0)
        on_clinic_change()

    def do_book():
        ok, msg = book_appointment(uid, package.get(), date.get().strip(), slot.get(), coupon.get().strip(), service_mode.get(), service_address.get().strip(), selected_clinic_id())
        if ok:
            messagebox.showinfo("Success", msg)
            refresh()
        else:
            messagebox.showerror("Error", msg)

    button(booking_content, "Book Appointment", do_book).grid(row=12, column=1, sticky="w", padx=15, pady=15)
    tk.Label(booking_content, text="Tip: " + random.choice(HEALTH_TIPS), font=("Segoe UI", 10, "italic"),
             fg=PRIMARY, bg=BG).grid(row=12, column=0, columnspan=2, sticky="w", pady=10)
    tk.Label(booking_content, text="Appointments remain 'Booked' until the admin confirms them. Confirmed status appears in My Appointments.",
             font=FONT, fg=GREY, bg=BG, wraplength=650, justify="left").grid(row=13, column=0, columnspan=2, sticky="w", padx=8, pady=(0,8))

    # --- Tab 2: my appointments, reports, bills ---
    tab2 = tk.Frame(tabs, bg=BG)
    tabs.add(tab2, text="My Appointments")
    table = make_table(tab2, ("ID", "Package", "Date", "Slot", "Status", "Amount", "Bill", "Service", "Clinic"),
                       (40, 130, 100, 90, 90, 80, 80, 120, 180), height=6)

    def refresh():
        rows = get_appointments(uid)
        fill_table(table, [r[:1] + r[2:] for r in rows], tag_col=4)    # hide patient column
        c_total.config(text=str(len(rows)))
        c_done.config(text=str(len([r for r in rows if r[5] == "Completed"])))
        c_unpaid.config(text=str(len([r for r in rows if r[7] == "Unpaid"])))

    def do_report():
        i = selected_id(table)
        if i:
            show_report(i)

    def do_cancel():
        i = selected_id(table)
        if i and messagebox.askyesno("Confirm", "Cancel this appointment?"):
            ok, msg = cancel_appointment(i)
            if ok:
                messagebox.showinfo("Cancelled", msg)
            else:
                messagebox.showerror("Error", msg)
            refresh()

    def do_reschedule():
        i = selected_id(table)
        if not i:
            return
        win = popup("Reschedule appointment")
        label(win, "New date (YYYY-MM-DD)").pack(anchor="w")
        d = entry(win, 25)
        d.insert(0, str(datetime.date.today() + datetime.timedelta(days=1)))
        d.pack(pady=4, ipady=2)
        label(win, "Slot availability for the selected date").pack(anchor="w", pady=(4,0))
        preview = ttk.Treeview(win, columns=("slot", "booked", "left", "state"), show="headings", height=4)
        for col, title, width in (("slot","Time Slot",105),("booked","Booked",70),("left","Available",80),("state","Status",100)):
            preview.heading(col,text=title); preview.column(col,width=width,anchor="center")
        preview.pack(fill="x",pady=3)
        s = ttk.Combobox(win, values=[], state="readonly", width=24, font=FONT)
        s.pack(pady=4)
        def refresh_reschedule_slots(event=None):
            selected=d.get().strip()
            try: datetime.datetime.strptime(selected,"%Y-%m-%d")
            except ValueError:
                preview.delete(*preview.get_children());s.configure(values=[]);s.set("");return
            rows=get_slot_availability(selected,ignore_id=i,clinic_id=get_appointment_clinic_id(i))
            preview.delete(*preview.get_children()); selectable=[]
            for slot_name,booked_count,remaining,state in rows:
                preview.insert("","end",values=(slot_name,f"{booked_count}/{MAX_PER_SLOT}",remaining,state))
                if state=="AVAILABLE":selectable.append(slot_name)
            s.configure(values=selectable)
            if s.get() not in selectable:s.set(selectable[0] if selectable else "")
        d.bind("<KeyRelease>",refresh_reschedule_slots);d.bind("<FocusOut>",refresh_reschedule_slots)
        refresh_reschedule_slots()

        def save():
            ok, msg = reschedule_appointment(i, d.get().strip(), s.get())
            if ok:
                messagebox.showinfo("Done", msg)
                win.destroy()
                refresh()
            else:
                messagebox.showerror("Error", msg)

        button(win, "Save", save).pack(pady=10)

    def do_feedback():
        i = selected_id(table)
        if not i:
            return
        win = popup("Give feedback")
        label(win, "Rating (1 = poor, 5 = excellent)").pack(anchor="w")
        r = ttk.Combobox(win, values=["1", "2", "3", "4", "5"], state="readonly", width=10, font=FONT)
        r.pack(anchor="w", pady=4)
        label(win, "Comment").pack(anchor="w")
        c = entry(win, 35)
        c.pack(pady=4, ipady=2)

        def save():
            ok, msg = save_feedback(i, r.get(), c.get().strip())
            if ok:
                messagebox.showinfo("Thanks", msg)
                win.destroy()
            else:
                messagebox.showerror("Error", msg)

        button(win, "Submit", save).pack(pady=10)

    action_bar = tk.Frame(tab2, bg=BG)
    action_bar.pack(pady=4, fill="x")
    action_top = tk.Frame(action_bar, bg=BG); action_top.pack(fill="x", pady=2)
    action_bottom = tk.Frame(action_bar, bg=BG); action_bottom.pack(fill="x", pady=2)
    button(action_top, "View Report", do_report).pack(side="left", padx=4)
    button(action_top, "Reschedule", do_reschedule, BLUE).pack(side="left", padx=4)
    button(action_top, "Cancel", do_cancel, RED).pack(side="left", padx=4)
    button(action_top, "Give Feedback", do_feedback, ORANGE).pack(side="left", padx=4)
    button(action_top, "Pay Now / Payment Options", lambda: patient_payment_window(uid, selected_id(table)) if table.selection() else messagebox.showwarning("Select Appointment", "Please select an appointment first."), GREEN).pack(side="left", padx=4)
    button(action_bottom, "QR Ticket", lambda: show_qr_ticket(selected_id(table)), ACCENT).pack(side="left", padx=4)
    button(action_bottom, "Download Bill PDF", lambda: export_bill_dialog(selected_id(table)), BLUE).pack(side="left", padx=4)

    # --- Tab 3: BMI calculator ---
    tab3 = tk.Frame(tabs, bg=BG, padx=30, pady=15)
    tabs.add(tab3, text="BMI Calculator")
    label(tab3, "BMI calculator (informational only; not a health assessment)", 14, True, DARK).grid(row=0, column=0, columnspan=2, sticky="w", pady=8)
    label(tab3, "Weight (kg)").grid(row=1, column=0, sticky="w", pady=6)
    weight = entry(tab3, 15)
    weight.grid(row=1, column=1, padx=15, ipady=2)
    label(tab3, "Height (cm)").grid(row=2, column=0, sticky="w", pady=6)
    height = entry(tab3, 15)
    height.grid(row=2, column=1, padx=15, ipady=2)
    bmi_result = tk.Label(tab3, text="", font=("Segoe UI", 16, "bold"), bg=BG)
    bmi_result.grid(row=4, column=0, columnspan=2, sticky="w", pady=12)

    def do_bmi():
        try:
            w, h = float(weight.get()), float(height.get())
            if w <= 0 or h <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Enter valid weight and height.")
            return
        value, category = calculate_bmi(w, h)
        colour = GREEN if category == "Normal" else ORANGE
        bmi_result.config(text=f"BMI = {value}  ({category})\nFor adults only; BMI is not a diagnosis.", fg=colour)

    button(tab3, "Calculate", do_bmi).grid(row=3, column=1, sticky="w", padx=15, pady=8)

    # --- Tab: wellness tracker (daily activity) ---
    tab_well = tk.Frame(tabs, bg=BG, padx=20, pady=12)
    tabs.add(tab_well, text="Wellness Tracker")
    label(tab_well, "Today's wellness goals", 15, True, DARK).pack(anchor="w")
    label(tab_well, "Log water, steps and sleep. Meet all three goals to build a daily streak.",
          10, False, GREY).pack(anchor="w", pady=(0, 8))
    well_canvas = tk.Canvas(tab_well, width=760, height=262, bg=WHITE, highlightthickness=1,
                            highlightbackground="#e1eaf0")
    well_canvas.pack(fill="x")

    def draw_wellness():
        water, steps, sleep = get_wellness(uid)
        c = well_canvas
        c.delete("all")
        width = max(c.winfo_width(), 760)
        c.create_text(24, 26, text="Water intake", anchor="w", font=("Segoe UI", 12, "bold"), fill=BLUE)
        c.create_text(width - 24, 26, text=f"{water} / {WATER_GOAL} glasses", anchor="e",
                      font=("Segoe UI", 10, "bold"), fill=DARK)
        for i in range(WATER_GOAL):
            x = 28 + i * 52
            filled = i < water
            c.create_rectangle(x, 48, x + 34, 94, fill="#38bdf8" if filled else "#e5edf2",
                               outline="#0ea5e9" if filled else "#d3dee6", width=2)

        def bar(y, title, value, goal, colour, text):
            c.create_text(24, y, text=title, anchor="w", font=("Segoe UI", 12, "bold"), fill=colour)
            c.create_text(width - 24, y, text=text, anchor="e", font=("Segoe UI", 10, "bold"), fill=DARK)
            c.create_rectangle(24, y + 16, width - 24, y + 32, fill="#e5edf2", outline="")
            part = min(1, value / goal)
            if part > 0:
                c.create_rectangle(24, y + 16, 24 + (width - 48) * part, y + 32, fill=colour, outline="")

        bar(126, "Steps", steps, STEP_GOAL, GREEN, f"{steps:,} / {STEP_GOAL:,}")
        bar(180, "Sleep", sleep, SLEEP_GOAL, PURPLE, f"{sleep:g} hrs  (goal {SLEEP_GOAL}+)")
        done = goals_met(water, steps, sleep)
        c.create_text(24, 244, anchor="w", font=("Segoe UI", 11, "bold"),
                      fill=GREEN if done else GREY,
                      text="★  All goals complete today. Great job!" if done else "Keep going - you are on your way!")
        c.create_text(width - 24, 244, anchor="e", font=("Segoe UI", 11, "bold"), fill=ORANGE,
                      text=f"Streak: {get_wellness_streak(uid)} day(s)")

    def add_glass():
        change_water(uid, 1)
        draw_wellness()

    def remove_glass():
        change_water(uid, -1)
        draw_wellness()

    def save_log():
        ok, msg = save_wellness(uid, steps_box.get().strip() or "0", sleep_box.get().strip() or "0")
        if ok:
            draw_wellness()
        else:
            messagebox.showerror("Error", msg)

    ctrl = tk.Frame(tab_well, bg=BG)
    ctrl.pack(fill="x", pady=10)
    button(ctrl, "Add Glass", add_glass, BLUE).pack(side="left", padx=(0, 6))
    button(ctrl, "Remove Glass", remove_glass, SLATE).pack(side="left", padx=(0, 22))
    label(ctrl, "Steps today").pack(side="left")
    steps_box = entry(ctrl, 9)
    steps_box.pack(side="left", padx=(6, 14), ipady=3)
    label(ctrl, "Sleep (hours)").pack(side="left")
    sleep_box = entry(ctrl, 6)
    sleep_box.pack(side="left", padx=(6, 14), ipady=3)
    button(ctrl, "Save Log", save_log, GREEN).pack(side="left")
    _w, _s, _sl = get_wellness(uid)
    steps_box.insert(0, str(_s))
    sleep_box.insert(0, f"{_sl:g}")
    draw_wellness()

    # --- Tab: health insights (score, advice and trends) ---
    tab_ins = tk.Frame(tabs, bg=BG, padx=20, pady=12)
    tabs.add(tab_ins, text="Health Insights")
    top_ins = tk.Frame(tab_ins, bg=BG)
    top_ins.pack(fill="x")
    gauge = tk.Canvas(top_ins, width=300, height=190, bg=WHITE, highlightthickness=1,
                      highlightbackground="#e1eaf0")
    gauge.pack(side="left", padx=(0, 14))
    advice_box = tk.Frame(top_ins, bg=WHITE, highlightbackground="#e1eaf0", highlightthickness=1)
    advice_box.pack(side="left", fill="both", expand=True)
    advice_title = tk.Label(advice_box, text="", font=("Segoe UI", 11, "bold"), bg=WHITE, fg=DARK, anchor="w")
    advice_title.pack(fill="x", padx=14, pady=(12, 4))
    advice_text = tk.Label(advice_box, text="", font=FONT, bg=WHITE, fg="#334155", justify="left",
                           anchor="nw", wraplength=620)
    advice_text.pack(fill="both", expand=True, padx=14)
    tk.Label(advice_box, text="General wellness tips only - not medical advice.", font=("Segoe UI", 8, "italic"),
             bg=WHITE, fg=GREY, anchor="w").pack(fill="x", padx=14, pady=(4, 10))
    trend_bar = tk.Frame(tab_ins, bg=BG)
    trend_bar.pack(fill="x", pady=(12, 4))
    label(trend_bar, "Track a test over time:").pack(side="left")
    trend_choice = ttk.Combobox(trend_bar, values=[], state="readonly", width=22, font=FONT)
    trend_choice.pack(side="left", padx=8)
    trend_canvas = tk.Canvas(tab_ins, height=270, bg=WHITE, highlightthickness=1, highlightbackground="#e1eaf0")
    trend_canvas.pack(fill="both", expand=True)

    def draw_trend(event=None):
        test = trend_choice.get()
        if not test:
            draw_line_chart(trend_canvas, [], "Your test trends will appear after a completed check-up")
            return
        points = [(d[5:], v) for d, v in get_test_trend(uid, test)]
        unit, low, high = NORMAL[test]
        draw_line_chart(trend_canvas, points, f"{test} over time", unit, low, high, PURPLE)

    def draw_insights():
        info = get_health_score(uid)
        draw_gauge(gauge, None if info is None else info["score"])
        c_score.config(text="--" if info is None else f"{info['score']}/100")
        if info is None:
            advice_title.config(text="Your health score will appear after your first completed report.")
            advice_text.config(text="")
        else:
            advice_title.config(text=f"Latest report {info['date']}:  {info['normal']} of {info['total']} values in range")
            tips = get_health_advice(uid)
            advice_text.config(text="\n".join("•  " + t for t in tips) if tips else
                               "•  All values are within the illustrative ranges. Keep up your healthy routine!")
        tests = get_trend_tests(uid)
        trend_choice.config(values=tests)
        if tests and trend_choice.get() not in tests:
            trend_choice.current(0)
        draw_trend()

    trend_choice.bind("<<ComboboxSelected>>", draw_trend)
    button(trend_bar, "Refresh", draw_insights, PRIMARY).pack(side="left", padx=6)
    draw_insights()

    # --- Tab 4: change password ---
    tab4 = tk.Frame(tabs, bg=BG, padx=30, pady=15)
    tabs.add(tab4, text="Change Password")
    boxes = []
    for r, text in enumerate(["Old password", "New password", "Confirm new password"]):
        label(tab4, text).grid(row=r, column=0, sticky="w", pady=6)
        e = entry(tab4, 25, show="*")
        e.grid(row=r, column=1, padx=15, ipady=2)
        boxes.append(e)

    def do_change():
        ok, msg = change_password(uid, boxes[0].get(), boxes[1].get(), boxes[2].get())
        if ok:
            messagebox.showinfo("Success", msg)
            for b in boxes:
                b.delete(0, "end")
        else:
            messagebox.showerror("Error", msg)

    button(tab4, "Change Password", do_change).grid(row=3, column=1, sticky="w", padx=15, pady=12)

    refresh()


# ---------- Admin screen ----------
def results_window(appt_id, refresh):
    package, status = get_appointment(appt_id)[0], get_appointment(appt_id)[1]
    if status != "Confirmed":
        messagebox.showerror("Error", "Results can be entered only after the appointment is confirmed.")
        return
    win = popup("Enter results - Appointment " + str(appt_id))
    label(win, "Enter test results", 14, True, DARK).pack(anchor="w", pady=(0, 8))
    boxes = {}
    for test in get_package(package)[1]:
        unit, low, high = NORMAL[test]
        label(win, f"{test}  ({unit}, normal {low}-{high})").pack(anchor="w")
        boxes[test] = entry(win, 20)
        boxes[test].pack(anchor="w", pady=(2, 6), ipady=2)
    label(win, "Doctor's remarks").pack(anchor="w")
    remarks = entry(win, 40)
    remarks.pack(anchor="w", pady=(2, 6), ipady=2)

    def save():
        try:
            values = {t: float(b.get()) for t, b in boxes.items()}
            if any(v < 0 for v in values.values()):
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Enter a valid (positive) number for every test.")
            return
        ok,msg=save_results(appt_id, values, remarks.get().strip())
        if not ok:
            messagebox.showerror("Save failed",msg);return
        abnormal=[t for t,v in values.items() if v<NORMAL[t][1] or v>NORMAL[t][2]]
        if abnormal:
            messagebox.showwarning("Reference-range notice",msg+"\n"+f"{len(abnormal)} result(s) outside illustrative prototype ranges: {', '.join(abnormal)}. This is not a diagnosis; review with a qualified healthcare professional.")
        else:messagebox.showinfo("Saved",msg+"\nAll entered values fall within illustrative prototype ranges.")
        win.destroy();refresh()

    button(win, "Save Report", save).pack(pady=10)


def draw_chart(canvas):
    """Draw a polished dashboard graphic using native Tk Canvas (no extra dependency)."""
    canvas.delete("all")
    try:
        width = max(canvas.winfo_width(), 960)
        height = max(canvas.winfo_height(), 340)
    except tk.TclError:
        width, height = 960, 340
    canvas.configure(bg=WHITE, highlightthickness=0)
    canvas.create_text(26, 24, text="Booking overview", anchor="w", font=("Segoe UI", 15, "bold"), fill=DARK)
    data = bookings_per_package()
    left_x, left_y, left_w, chart_h = 34, 78, width * 0.54, 210
    # Soft grid and axis labels.
    for grid in range(5):
        y = left_y + chart_h - grid * chart_h / 4
        canvas.create_line(left_x, y, left_x + left_w - 20, y, fill="#e7eef3", dash=(2, 3))
    if not data:
        canvas.create_text(left_x + left_w / 2, left_y + 95, text="No bookings yet", fill=GREY,
                           font=("Segoe UI", 11))
    else:
        biggest = max(count for _, count in data) or 1
        step = (left_w - 20) / max(1, len(data))
        bar_w = max(12, min(36, step * .62))
        palette = [PRIMARY, ACCENT, BLUE, ORANGE, "#7c6ee6", "#3b9f8c", "#e16c87"]
        for i, (name, count) in enumerate(data):
            x0 = left_x + i * step + (step - bar_w) / 2
            bar_h = (count / biggest) * (chart_h - 14)
            y0 = left_y + chart_h - bar_h
            color = palette[i % len(palette)]
            canvas.create_rectangle(x0, y0, x0 + bar_w, left_y + chart_h, fill=color, outline="")
            canvas.create_text(x0 + bar_w / 2, y0 - 12, text=str(count), font=("Segoe UI", 9, "bold"), fill=DARK)
            short = name if len(name) <= 12 else name[:10] + "…"
            canvas.create_text(x0 + bar_w / 2, left_y + chart_h + 20, text=short, font=("Segoe UI", 8),
                              fill=GREY, angle=0)
    # Status summary panel at the right.
    panel_x = left_x + left_w + 15
    panel_w = width - panel_x - 30
    canvas.create_rectangle(panel_x, 62, panel_x + panel_w, height - 20, fill="#f7fafc", outline="#e4edf2")
    canvas.create_text(panel_x + 18, 82, text="Appointment status", anchor="w",
                      font=("Segoe UI", 11, "bold"), fill=DARK)
    cur.execute("SELECT status, COUNT(*) FROM appointments GROUP BY status")
    status_data = dict(cur.fetchall())
    statuses = [("Booked", BLUE), ("Confirmed", GREEN), ("Completed", "#0f766e"), ("Cancelled", "#94a3b8")]
    total_status = sum(status_data.values()) or 1
    # Horizontal visual bars are clearer than a tiny pie when labels are needed.
    y = 115
    for name, color in statuses:
        count = status_data.get(name, 0)
        canvas.create_text(panel_x + 18, y + 8, text=name, anchor="w", font=("Segoe UI", 9, "bold"), fill="#465b6b")
        bar_start = panel_x + 100
        bar_end = panel_x + panel_w - 54
        canvas.create_rectangle(bar_start, y, bar_end, y + 17, fill="#e5edf2", outline="")
        filled = (bar_end - bar_start) * count / total_status
        if filled > 0:
            canvas.create_rectangle(bar_start, y, bar_start + filled, y + 17, fill=color, outline="")
        canvas.create_text(panel_x + panel_w - 22, y + 8, text=str(count), anchor="e",
                          font=("Segoe UI", 10, "bold"), fill=color)
        y += 42
    canvas.create_text(panel_x + 18, height - 48, text=f"Total appointments: {sum(status_data.values())}",
                       anchor="w", font=("Segoe UI", 10, "bold"), fill=DARK)


def export_bill_pdf(appt_id, path):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    cur.execute("""SELECT u.name,u.phone,a.package,a.date,a.slot,a.amount,a.paid,a.status,a.payment_method,a.discount_code,a.discount_amount,a.service_mode,a.service_address,a.home_collection_fee
                   FROM appointments a JOIN users u ON u.id=a.user_id WHERE a.id=?""",(appt_id,))
    row=cur.fetchone()
    if not row: return
    name,phone,package,date,slot,amount,paid,status,payment,code,discount,service_mode,service_address,home_fee=row
    c=canvas.Canvas(path,pagesize=letter); w,h=letter
    y=h-60
    c.setFont("Helvetica-Bold",20); c.drawString(50,y,"HEALTH CHECK-UP BILL"); y-=35
    c.setFont("Helvetica",11)
    for line in [f"Bill / Appointment ID: {appt_id}",f"Token: {get_token(appt_id)}",
                 f"Patient: {name}",f"Phone: {phone}",f"Clinic: {get_appointment_clinic(appt_id)[0]}",f"Clinic address: {get_appointment_clinic(appt_id)[1] or '-'}",f"Package: {package}",
                 f"Appointment: {date} - {slot}",f"Status: {status}",f"Service mode: {service_mode or 'Clinic'}"]:
        c.drawString(50,y,line); y-=20
    if service_mode == "Home Collection":
        c.drawString(50,y,f"Collection address: {service_address or 'Not provided'}"); y-=20
        c.drawString(50,y,f"Home collection fee: Rs. {float(home_fee or 0):.2f}"); y-=20
    y-=10;c.setFont("Helvetica-Bold",13);c.drawString(50,y,"Description");c.drawString(400,y,"Amount (INR)");y-=22
    c.setFont("Helvetica",12);c.drawString(50,y,package+" package");c.drawString(400,y,f"{float(amount)+float(discount or 0)-float(home_fee or 0):.2f}");y-=22
    if float(home_fee or 0)>0:
        c.drawString(50,y,"Home sample collection fee");c.drawString(400,y,f"{float(home_fee or 0):.2f}");y-=22
    c.setFont("Helvetica",11);c.drawString(50,y,f"Discount: {code or 'None'}");c.drawString(400,y,f"-{float(discount or 0):.2f}");y-=24
    c.setFont("Helvetica-Bold",12);c.drawString(50,y,"Total");c.drawString(400,y,f"Rs. {float(amount):.2f}");y-=25
    c.drawString(50,y,"Payment status: "+("PAID" if paid else "UNPAID")); y-=18
    c.drawString(50,y,"Payment method: "+(payment or "Not recorded"))
    y-=45;c.setFont("Helvetica-Oblique",9);c.drawString(50,y,"Demonstration bill generated by a college prototype.")
    c.save()

def export_bill_dialog(appt_id):
    path=filedialog.asksaveasfilename(defaultextension=".pdf",initialfile=f"bill_{appt_id}.pdf",
                                      filetypes=[("PDF file","*.pdf"),("Text invoice","*.txt")])
    if path:
        try:
            if path.lower().endswith(".txt"): export_bill_txt(appt_id,path)
            else: export_bill_pdf(appt_id,path)
            messagebox.showinfo("Bill","Invoice saved.")
        except ImportError:
            messagebox.showerror("Missing package","Install reportlab: pip install reportlab")

def export_receipt_dialog(appt_id):
    if not appt_id: return
    path=filedialog.asksaveasfilename(defaultextension=".txt",initialfile=f"receipt_{appt_id}.txt",filetypes=[("Text receipt","*.txt")])
    if path:
        export_payment_receipt_txt(appt_id,path)
        messagebox.showinfo("Receipt","Receipt/invoice saved as text.")


def export_csv_dialog():
    path=filedialog.asksaveasfilename(defaultextension=".csv",initialfile="appointments.csv",
                                      filetypes=[("CSV file","*.csv")])
    if path:
        export_appointments_csv(path)
        messagebox.showinfo("Export","Appointments exported to CSV.")

def export_excel_dialog():
    path=filedialog.asksaveasfilename(defaultextension=".xlsx",initialfile="appointments.xlsx",filetypes=[("Excel workbook","*.xlsx")])
    if path:
        try:
            export_appointments_excel(path)
            messagebox.showinfo("Export","Appointments exported to Excel.")
        except ImportError:
            messagebox.showerror("Missing package","Install openpyxl: pip install openpyxl")
        except Exception as e:
            messagebox.showerror("Export failed",str(e))


def backup_dialog():
    path = filedialog.asksaveasfilename(defaultextension=".db",
                                        initialfile="health_backup_" + str(datetime.date.today()) + ".db",
                                        filetypes=[("Database file", "*.db")])
    if path:
        try:
            backup_database(path)
            messagebox.showinfo("Backup", "Database backup saved successfully.")
        except Exception as error:
            messagebox.showerror("Backup failed", str(error))


def audit_window():
    win=popup("Audit Log")
    table=make_table(win,("Timestamp","Actor","Action","Details"),(150,100,150,350),height=12)
    fill_table(table,get_audit_logs())

def appointment_calendar_window():
    win=popup("Appointment Calendar")
    top=tk.Frame(win,bg=BG);top.pack(fill="x",pady=4)
    month_var=tk.StringVar(value=datetime.date.today().strftime("%Y-%m"))
    label(top,"Month (YYYY-MM)").pack(side="left")
    month_entry=entry(top,10);month_entry.insert(0,month_var.get());month_entry.pack(side="left",padx=5)
    table=make_table(win,("Date","Count","Appointments"),(110,60,620),height=15)
    def load():
        try: year,month=map(int,month_entry.get().split("-")); first=datetime.date(year,month,1)
        except Exception:messagebox.showerror("Date","Enter month as YYYY-MM.");return
        cur.execute("SELECT date,COUNT(*),GROUP_CONCAT(name||' - '||slot||' ('||status||')','; ') FROM appointments a JOIN users u ON u.id=a.user_id WHERE date LIKE ? AND status!='Cancelled' GROUP BY date ORDER BY date",(f"{year:04d}-{month:02d}%",))
        rows=cur.fetchall();fill_table(table,rows)
    button(top,"Show Month",load).pack(side="left",padx=5)
    load();button(win,"Close",win.destroy).pack(pady=5)


def admin_screen():
    clear_screen()
    header("Admin Panel", "Manage appointments, reports and packages")
    low_items = [f"{r[1]} ({r[2]} {r[3]})" for r in get_inventory() if r[2] <= r[4]]
    if low_items:
        warn = tk.Frame(root, bg="#fee2e2")
        warn.pack(fill="x", padx=14, pady=(8, 0))
        tk.Label(warn, text="⚠  Low stock: " + ", ".join(low_items), bg="#fee2e2", fg="#991b1b",
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", padx=12, pady=6)
    toolbar = tk.Frame(root, bg=BG)
    toolbar.pack(fill="x", padx=14, pady=(4,0))
    toolbar_top = tk.Frame(toolbar, bg=BG); toolbar_top.pack(fill="x", pady=2)
    toolbar_bottom = tk.Frame(toolbar, bg=BG); toolbar_bottom.pack(fill="x", pady=2)
    button(toolbar_top, "Export CSV", lambda: export_csv_dialog(), BLUE).pack(side="left", padx=3)
    button(toolbar_top, "Export Excel", lambda: export_excel_dialog(), GREEN).pack(side="left", padx=3)
    button(toolbar_top, "Doctor Dashboard", doctor_dashboard_window, PURPLE).pack(side="left", padx=3)
    button(toolbar_top, "Appointment Calendar", appointment_calendar_window, INDIGO).pack(side="left", padx=3)
    button(toolbar_top, "Backup Database", backup_dialog, AMBER).pack(side="left", padx=3)
    button(toolbar_bottom, "Audit Log", lambda: audit_window(), SLATE).pack(side="left", padx=3)
    button(toolbar_bottom, "Help / FAQ", show_faq, SKY).pack(side="left", padx=3)
    button(toolbar_bottom, "Support", support_window, ORANGE).pack(side="left", padx=3)
    button(toolbar_bottom, "हिंदी सहायता", show_hindi_help, PINK).pack(side="left", padx=3)

    cards = tk.Frame(root, bg=BG)
    cards.pack(fill="x", padx=14, pady=12)
    c_pat = stat_card(cards, "Patients", BLUE)
    c_app = stat_card(cards, "Appointments", PRIMARY)
    c_done = stat_card(cards, "Completed", GREEN)
    c_inc = stat_card(cards, "Income collected (Rs.)", ORANGE)

    tabs = ttk.Notebook(root)
    tabs.pack(fill="both", expand=True, padx=14, pady=(0, 12))

    # --- Tab 1: appointments ---
    tab1 = tk.Frame(tabs, bg=BG)
    tabs.add(tab1, text="Appointments")
    fbar = tk.Frame(tab1, bg=BG)
    fbar.pack(fill="x", pady=(8, 0), padx=5)
    label(fbar, "Search patient / ID / token:").pack(side="left")
    ap_search=entry(fbar,22); ap_search.pack(side="left",padx=5,ipady=2)
    button(fbar,"Search",lambda: fill_table(table,search_appointments(ap_search.get(),status_box.get()),tag_col=5),BLUE).pack(side="left",padx=3)
    button(fbar,"Clear",lambda: (ap_search.delete(0,"end"),refresh_all()),GREY).pack(side="left",padx=3)
    label(fbar, "Show:").pack(side="left",padx=(8,0))
    status_box = ttk.Combobox(fbar, values=["All", "Booked", "Confirmed", "Completed", "Cancelled"],
                              state="readonly", width=12, font=FONT)
    status_box.set("All")
    status_box.pack(side="left", padx=8)
    table = make_table(tab1, ("ID", "Patient", "Package", "Date", "Slot", "Status", "Amount", "Bill", "Service", "Clinic"),
                       (40, 120, 110, 90, 80, 85, 70, 70, 110, 160), height=6)

    def do_results():
        i = selected_id(table)
        if i:
            results_window(i, refresh_all)

    def do_report():
        i = selected_id(table)
        if i:
            show_report(i)

    def do_confirm():
        i=selected_id(table)
        if i:
            if not messagebox.askyesno("Confirm Appointment", f"Confirm appointment #{i}? The patient will see the status as Confirmed."):
                return
            ok,msg=update_appointment_status(i,"Confirmed")
            if ok: messagebox.showinfo("Appointment Confirmed",msg+"\nPatient dashboard status is now Confirmed.")
            else: messagebox.showerror("Appointment",msg)
            refresh_all()

    def do_assign_staff():
        i=selected_id(table)
        if not i: return
        staff=get_staff()
        if not staff:
            messagebox.showwarning("Staff","Add staff members in the Staff tab first."); return
        win=popup("Assign Staff")
        choices=[f"{r[0]} - {r[1]} ({r[2]})" for r in staff]
        box=ttk.Combobox(win,values=choices,state="readonly",width=36); box.pack(pady=8)
        current=get_assigned_staff(i)[0]
        for idx,r in enumerate(staff):
            if r[1]==current: box.current(idx); break
        if box.current()<0: box.current(0)
        def save():
            sid=staff[box.current()][0]
            ok,msg=assign_staff(i,sid)
            if ok: messagebox.showinfo("Staff",msg); win.destroy(); refresh_all()
            else: messagebox.showerror("Staff",msg)
        button(win,"Assign",save).pack(pady=5)

    def do_assign_doctor():
        i=selected_id(table)
        if not i:return
        doctors=get_doctors()
        if not doctors:
            messagebox.showwarning("Doctors","Add doctor information in the Doctors tab first.");return
        win=popup("Assign Doctor")
        choices=[f"{r[0]} - {r[1]} ({r[3]})" for r in doctors]
        box=ttk.Combobox(win,values=choices,state="readonly",width=40);box.pack(pady=8)
        current=get_assigned_doctor(i)[0]
        for idx,r in enumerate(doctors):
            if r[1]==current:box.current(idx);break
        if box.current()<0:box.current(0)
        def save():
            ok,msg=assign_doctor(i,doctors[box.current()][0])
            if ok:messagebox.showinfo("Doctor",msg);win.destroy();refresh_all()
            else:messagebox.showerror("Doctor",msg)
        button(win,"Assign",save).pack(pady=5)

    def do_paid():
        i=selected_id(table)
        if i:
            win=popup("Record Payment")
            label(win,"Select payment method",12,True,DARK).pack(anchor="w",pady=5)
            method=ttk.Combobox(win,values=["Cash","UPI","Card"],state="readonly",width=20)
            method.set("Cash"); method.pack(pady=5)
            def confirm():
                ok,msg=mark_paid(i,method.get())
                if ok: messagebox.showinfo("Payment",msg+"\nDemo only; no real transaction was processed.")
                else: messagebox.showerror("Payment",msg)
                win.destroy(); refresh_all()
            button(win,"Confirm Payment",confirm).pack(pady=8)

    status_box.bind("<<ComboboxSelected>>", lambda e: refresh_all())
    action_bar = tk.Frame(tab1, bg=BG)
    action_bar.pack(pady=5, fill="x")
    action_top = tk.Frame(action_bar, bg=BG); action_top.pack(fill="x", pady=2)
    action_bottom = tk.Frame(action_bar, bg=BG); action_bottom.pack(fill="x", pady=2)
    button(action_top, "Enter Results", do_results).pack(side="left", padx=4)
    button(action_top, "View Report", do_report, BLUE).pack(side="left", padx=4)
    button(action_top, "Confirm Appointment", do_confirm, ACCENT).pack(side="left", padx=4)
    button(action_top, "Assign Staff", do_assign_staff, ORANGE).pack(side="left", padx=4)
    button(action_top, "Assign Doctor", do_assign_doctor, BLUE).pack(side="left", padx=4)
    button(action_bottom, "Staff Assignment Info", lambda: (lambda i: messagebox.showinfo("Assigned Staff", str(get_assigned_staff(i))))(selected_id(table)) if table.selection() else messagebox.showwarning("Select","Select an appointment first."), GREY).pack(side="left", padx=4)
    button(action_bottom, "Mark Bill Paid", do_paid, GREEN).pack(side="left", padx=4)
    button(action_bottom, "Payment Receipt TXT", lambda: export_receipt_dialog(selected_id(table)), BLUE).pack(side="left", padx=4)

    # --- Tab 2: patients ---
    tab2 = tk.Frame(tabs, bg=BG)
    tabs.add(tab2, text="Patients")
    sbar = tk.Frame(tab2, bg=BG)
    sbar.pack(fill="x", pady=(8, 0), padx=5)
    label(sbar, "Search name:").pack(side="left")
    search = entry(sbar, 22)
    search.pack(side="left", padx=8, ipady=2)
    ptable = make_table(tab2, ("ID", "Name", "Username", "Age", "Phone"), (40, 160, 120, 60, 120), height=9)
    button(sbar, "Search", lambda: fill_table(ptable, search_patients(search.get()))).pack(side="left")

    # --- Tab 3: packages ---
    tab3 = tk.Frame(tabs, bg=BG)
    tabs.add(tab3, text="Packages")
    pk_table = make_table(tab3, ("Name", "Price", "Tests"), (130, 70, 480), height=5)
    form = tk.Frame(tab3, bg=BG)
    form.pack(fill="x", padx=10, pady=4)
    label(form, "Name").grid(row=0, column=0, sticky="w")
    pk_name = entry(form, 22)
    pk_name.grid(row=0, column=1, padx=8, ipady=2)
    label(form, "Price").grid(row=0, column=2, sticky="w")
    pk_price = entry(form, 10)
    pk_price.grid(row=0, column=3, padx=8, ipady=2)
    checks = {}
    chk_frame = tk.Frame(form, bg=BG)
    chk_frame.grid(row=1, column=0, columnspan=4, sticky="w", pady=6)
    for n, test in enumerate(NORMAL):
        checks[test] = tk.IntVar()
        tk.Checkbutton(chk_frame, text=test, variable=checks[test], bg=BG, font=FONT,
                       activebackground=BG).grid(row=n // 4, column=n % 4, sticky="w", padx=6)

    def load_package(event):
        sel = pk_table.selection()
        if not sel:
            return
        name, price, tests = pk_table.item(sel[0], "values")
        pk_name.delete(0, "end")
        pk_name.insert(0, name)
        pk_price.delete(0, "end")
        pk_price.insert(0, price)
        for t, var in checks.items():
            var.set(1 if t in tests.split(",") else 0)

    def do_save_package():
        chosen = [t for t, var in checks.items() if var.get() == 1]
        ok, msg = save_package(pk_name.get().strip(), pk_price.get().strip(), chosen)
        if ok:
            messagebox.showinfo("Success", msg)
            refresh_all()
        else:
            messagebox.showerror("Error", msg)

    pk_table.bind("<<TreeviewSelect>>", load_package)
    button(form, "Save Package (add / update)", do_save_package).grid(row=2, column=0, columnspan=3, sticky="w", pady=4)
    def remove_package():
        name=pk_name.get().strip()
        if not name:return
        if messagebox.askyesno("Delete package",f"Delete package '{name}'?"):
            ok,msg=delete_package(name)
            if ok:messagebox.showinfo("Package",msg);refresh_all()
            else:messagebox.showerror("Package",msg)
    button(form,"Delete Package",remove_package,RED).grid(row=2,column=3,sticky="w",pady=4)

    # --- Tab 4: feedback ---
    tab4 = tk.Frame(tabs, bg=BG)
    tabs.add(tab4, text="Feedback")
    fb_table = make_table(tab4, ("ID", "Patient", "Package", "Rating", "Comment"), (40, 130, 120, 70, 330))

    # --- Tab 5: staff management ---
    tab_staff = tk.Frame(tabs, bg=BG)
    tabs.add(tab_staff, text="Staff")
    staff_table = make_table(tab_staff, ("ID","Name","Role","Phone","Availability"), (45,150,130,120,180), height=6)
    staff_form=tk.Frame(tab_staff,bg=BG); staff_form.pack(fill="x",padx=8,pady=5)
    staff_entries=[]
    for idx,txt in enumerate(["Name","Role","Phone","Availability"]):
        label(staff_form,txt).grid(row=0,column=idx,sticky="w")
        e=entry(staff_form,16); e.grid(row=1,column=idx,padx=4,pady=3); staff_entries.append(e)
    def save_staff():
        ok,msg=add_staff(*(e.get().strip() for e in staff_entries))
        if ok:
            messagebox.showinfo("Staff",msg)
            for e in staff_entries:e.delete(0,"end")
            refresh_all()
        else: messagebox.showerror("Error",msg)
    button(staff_form,"Add Staff",save_staff).grid(row=2,column=0,pady=4)
    def remove_staff():
        sid=selected_id(staff_table)
        if sid and messagebox.askyesno("Confirm","Remove selected staff member?"):
            delete_staff(sid); refresh_all()
    button(staff_form,"Delete Selected",remove_staff,RED).grid(row=2,column=1,pady=4)

    # --- Doctor directory ---
    tab_doc=tk.Frame(tabs,bg=BG)
    tabs.add(tab_doc,text="Doctors")
    doc_table=make_table(tab_doc,("ID","Name","Qualification","Specialization","Phone","Availability"),(40,150,130,150,120,160),height=6)
    doc_form=tk.Frame(tab_doc,bg=BG); doc_form.pack(fill="x",padx=8,pady=5)
    doc_fields=[]
    doctor_labels=["Name","Qualification","Specialization","Phone","Availability","Consultation Info","Login Username (optional)","Login Password (optional)"]
    for idx,txt in enumerate(doctor_labels):
        row=idx//4; col=idx%4
        label(doc_form,txt).grid(row=row*2,column=col,sticky="w",padx=3)
        e=entry(doc_form,18,show="*" if "Password" in txt else "")
        e.grid(row=row*2+1,column=col,padx=3,pady=3,sticky="ew"); doc_fields.append(e)
    for col in range(4):doc_form.grid_columnconfigure(col,weight=1)
    def save_doc():
        ok,msg=add_doctor(*(e.get().strip() for e in doc_fields))
        if ok:
            messagebox.showinfo("Doctors",msg)
            for e in doc_fields:e.delete(0,"end")
            refresh_all()
        else:messagebox.showerror("Doctor",msg)
    def remove_doc():
        did=selected_id(doc_table)
        if did and messagebox.askyesno("Confirm","Delete selected doctor?"):
            delete_doctor(did);refresh_all()
    button(doc_form,"Add Doctor",save_doc).grid(row=4,column=0,pady=4,sticky="w")
    button(doc_form,"Delete Selected",remove_doc,RED).grid(row=4,column=1,pady=4,sticky="w")

    # --- Tab 6: inventory ---
    tab_inv=tk.Frame(tabs,bg=BG)
    tabs.add(tab_inv,text="Inventory")
    inv_table=make_table(tab_inv,("ID","Item","Quantity","Unit","Minimum"),(45,180,90,90,90),height=6)
    low_stock_label=tk.Label(tab_inv,text="",bg=BG,fg=RED,font=("Segoe UI",10,"bold"))
    low_stock_label.pack(anchor="w",padx=8)
    inv_form=tk.Frame(tab_inv,bg=BG); inv_form.pack(fill="x",padx=8,pady=5)
    inv_entries=[]
    for idx,txt in enumerate(["Item","Quantity","Unit","Minimum stock"]):
        label(inv_form,txt).grid(row=0,column=idx,sticky="w")
        e=entry(inv_form,15); e.grid(row=1,column=idx,padx=4,pady=3); inv_entries.append(e)
    def save_inv():
        ok,msg=save_inventory(*(e.get().strip() for e in inv_entries))
        if ok:
            messagebox.showinfo("Inventory",msg)
            refresh_all()
        else: messagebox.showerror("Error",msg)
    button(inv_form,"Save / Update",save_inv).grid(row=2,column=0,pady=4)
    def remove_inv():
        iid=selected_id(inv_table)
        if iid and messagebox.askyesno("Confirm","Delete selected inventory item?"):
            delete_inventory(iid); refresh_all()
    button(inv_form,"Delete Selected",remove_inv,RED).grid(row=2,column=1,pady=4)

    # --- Tab 7: audit log ---
    tab_audit=tk.Frame(tabs,bg=BG)
    tabs.add(tab_audit,text="Audit Log")
    audit_table=make_table(tab_audit,("Timestamp","Actor","Action","Details"),(150,100,150,350),height=8)

    # --- Tab: clinics and their package prices ---
    tab_clin = tk.Frame(tabs, bg=BG)
    tabs.add(tab_clin, text="Clinics")
    clinic_table = make_table(tab_clin, ("ID", "Name", "Area", "Address", "Phone", "Hours", "Rating"),
                              (40, 170, 90, 320, 90, 190, 60), height=4)
    clinic_sel = {"id": None}
    cform = tk.Frame(tab_clin, bg=BG)
    cform.pack(fill="x", padx=8, pady=2)
    cname, carea, cphone = entry(cform, 22), entry(cform, 14), entry(cform, 12)
    chours, caddr = entry(cform, 26), entry(cform, 62)
    label(cform, "Name").grid(row=0, column=0, sticky="w")
    cname.grid(row=0, column=1, padx=6, pady=3, ipady=2)
    label(cform, "Area").grid(row=0, column=2, sticky="w")
    carea.grid(row=0, column=3, padx=6, ipady=2)
    label(cform, "Phone").grid(row=0, column=4, sticky="w")
    cphone.grid(row=0, column=5, padx=6, ipady=2)
    label(cform, "Hours").grid(row=1, column=0, sticky="w")
    chours.grid(row=1, column=1, padx=6, pady=3, ipady=2)
    label(cform, "Address").grid(row=1, column=2, sticky="w")
    caddr.grid(row=1, column=3, columnspan=3, sticky="w", padx=6, ipady=2)

    def load_clinic_prices():
        if clinic_sel["id"] is None:
            fill_table(price_table, [])
        else:
            fill_table(price_table, get_clinic_packages(clinic_sel["id"]))
        pk_pick.configure(values=[p[0] for p in get_packages()])

    def load_clinic(event=None):
        sel = clinic_table.selection()
        if not sel:
            return
        clinic_sel["id"] = int(sel[0])
        c = get_clinic(clinic_sel["id"])
        for box, value in zip((cname, carea, caddr, cphone, chours), (c[1], c[2], c[3], c[4], c[5])):
            box.delete(0, "end")
            box.insert(0, value or "")
        load_clinic_prices()

    def new_clinic():
        clinic_sel["id"] = None
        for box in (cname, carea, caddr, cphone, chours):
            box.delete(0, "end")
        load_clinic_prices()

    def do_save_clinic():
        was_new = clinic_sel["id"] is None
        ok, msg = save_clinic(clinic_sel["id"], cname.get().strip(), carea.get().strip(), caddr.get().strip(),
                              cphone.get().strip(), chours.get().strip())
        if ok:
            messagebox.showinfo("Clinic", msg)
            if was_new:
                new_clinic()
            refresh_all()
        else:
            messagebox.showerror("Clinic", msg)

    clinic_table.bind("<<TreeviewSelect>>", load_clinic)
    cbar = tk.Frame(tab_clin, bg=BG)
    cbar.pack(fill="x", padx=8, pady=2)
    button(cbar, "Save Clinic (add / update)", do_save_clinic, PRIMARY).pack(side="left", padx=(0, 6))
    button(cbar, "New Clinic", new_clinic, SLATE).pack(side="left")

    label(tab_clin, "Blood-test package prices at the selected clinic", 12, True, DARK).pack(anchor="w", padx=8, pady=(8, 0))
    price_table = make_table(tab_clin, ("Package", "Price (Rs.)", "Tests"), (200, 100, 560), height=5)
    prow = tk.Frame(tab_clin, bg=BG)
    prow.pack(fill="x", padx=8, pady=4)
    label(prow, "Package").pack(side="left")
    pk_pick = ttk.Combobox(prow, values=[], state="readonly", width=28, font=FONT)
    pk_pick.pack(side="left", padx=6)
    label(prow, "Price (Rs.)").pack(side="left")
    pk_price_box = entry(prow, 10)
    pk_price_box.pack(side="left", padx=6, ipady=2)

    def load_price_row(event=None):
        sel = price_table.selection()
        if sel:
            pk_pick.set(sel[0])
            pk_price_box.delete(0, "end")
            pk_price_box.insert(0, str(int(float(price_table.item(sel[0], "values")[1]))))

    def do_set_price():
        if clinic_sel["id"] is None:
            messagebox.showwarning("Clinic", "Select a clinic in the table first.")
            return
        ok, msg = set_clinic_price(clinic_sel["id"], pk_pick.get(), pk_price_box.get().strip())
        if ok:
            load_clinic_prices()
        else:
            messagebox.showerror("Price", msg)

    def do_remove_price():
        if clinic_sel["id"] is None or not pk_pick.get():
            messagebox.showwarning("Clinic", "Select a clinic and a package first.")
            return
        remove_clinic_price(clinic_sel["id"], pk_pick.get())
        load_clinic_prices()

    price_table.bind("<<TreeviewSelect>>", load_price_row)
    button(prow, "Save Price", do_set_price, GREEN).pack(side="left", padx=(6, 4))
    button(prow, "Remove Package", do_remove_price, RED).pack(side="left")

    # --- Tab: revenue trend ---
    tab_rev = tk.Frame(tabs, bg=WHITE)
    tabs.add(tab_rev, text="Revenue Trend")
    rev_canvas = tk.Canvas(tab_rev, width=1000, height=360, bg=WHITE, highlightthickness=0)
    rev_canvas.pack(fill="both", expand=True, padx=12, pady=12)

    # --- Tab 8: summary chart ---
    tab5 = tk.Frame(tabs, bg=WHITE)
    tabs.add(tab5, text="Summary")
    chart = tk.Canvas(tab5, width=1000, height=360, bg=WHITE, highlightthickness=0)
    chart.pack(fill="both", expand=True, padx=12, pady=12)
    avg_label = tk.Label(tab5, text="", font=("Segoe UI", 12, "bold"), bg=WHITE, fg=DARK)
    avg_label.pack()

    # --- refresh everything on the screen ---
    def refresh_all(event=None):
        fill_table(table, search_appointments(ap_search.get(), status_box.get()), tag_col=5)
        fill_table(ptable, search_patients(search.get()))
        fill_table(pk_table, get_packages())
        fill_table(clinic_table, get_clinics())
        load_clinic_prices()
        fill_table(fb_table, get_feedback_list())
        fill_table(staff_table, get_staff())
        fill_table(doc_table, get_doctors())
        inv_rows=get_inventory()
        fill_table(inv_table, inv_rows)
        lows=[f"{r[1]} ({r[2]} {r[3]})" for r in inv_rows if r[2] <= r[4]]
        low_stock_label.config(text=("LOW STOCK: " + ", ".join(lows)) if lows else "Inventory stock levels are OK.")
        fill_table(audit_table, get_audit_logs())
        patients, total, done, income, avg = get_summary()
        c_pat.config(text=str(patients))
        c_app.config(text=str(total))
        c_done.config(text=str(done))
        c_inc.config(text=str(int(income)))
        avg_label.config(text="Average patient rating: " + ("-" if avg is None else f"{avg:.1f} / 5"))
        draw_chart(chart)
        draw_line_chart(rev_canvas, get_revenue_by_date(), "Income collected per day (last 10 paid days)", "Rs.", None, None, GREEN)

    tabs.bind("<<NotebookTabChanged>>", refresh_all)
    refresh_all()


# ------------------------------------------------------------
# 4. START THE PROGRAM
# ------------------------------------------------------------
setup_style()
create_tables()
create_wellness_table()
create_notification_table()
create_clinic_tables()
login_screen()
root.mainloop()
