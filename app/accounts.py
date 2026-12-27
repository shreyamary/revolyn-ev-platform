"""Registration, sign-in and profile."""
import re, sqlite3
from .db import connect, hash_password, check_password
from .services import one

def clean_profile(c, email, phone, pin_code):
    email, phone, pin_code = str(email).strip().lower(), str(phone).strip(), str(pin_code).strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address.")
    if not re.fullmatch(r"\d{10}", phone):
        raise ValueError("Phone number must be 10 digits.")
    if not re.fullmatch(r"\d{6}", pin_code):
        raise ValueError("PIN code must be 6 digits.")
    # An unknown PIN is stored as not served, so users anywhere can register.
    c.execute("INSERT OR IGNORE INTO pin_codes VALUES(?,'','',0)", (pin_code,))
    return email, phone, pin_code

def register(username, email, phone, password, confirm, pin_code):
    username = str(username).strip().lower()
    if not re.fullmatch(r"\w{3,20}", username):
        raise ValueError("Username: 3 to 20 letters, numbers or underscores.")
    if len(str(password)) < 6:
        raise ValueError("Password needs at least 6 characters.")
    if password != confirm:
        raise ValueError("Passwords do not match.")
    c = connect()
    email, phone, pin_code = clean_profile(c, email, phone, pin_code)
    try:
        c.execute("INSERT INTO users(username,email,phone,password_hash,pin_code) VALUES(?,?,?,?,?)",
                  (username, email, phone, hash_password(password), pin_code))
    except sqlite3.IntegrityError:
        raise ValueError("That username or email is already registered.")
    return {"registered": username}

def login(name, password):
    name = str(name).strip().lower()
    u = one(connect(), "SELECT * FROM users WHERE username=? OR lower(email)=?", name, name)
    return u if u and check_password(str(password), u["password_hash"]) else None

def profile(user_id):
    return one(connect(), "SELECT id, username, email, phone, pin_code, role FROM users WHERE id=?", user_id)

def update_profile(user_id, email, phone, pin_code):
    c = connect()
    email, phone, pin_code = clean_profile(c, email, phone, pin_code)
    try:
        c.execute("UPDATE users SET email=?, phone=?, pin_code=? WHERE id=?", (email, phone, pin_code, user_id))
    except sqlite3.IntegrityError:
        raise ValueError("That email is already registered.")
    return profile(user_id)
