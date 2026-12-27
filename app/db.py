"""Database: schema, connection, password hashing, sample data."""
import hashlib, os, secrets, sqlite3
from datetime import datetime, timedelta, timezone

SCHEMA = """
CREATE TABLE pin_codes(pin_code TEXT PRIMARY KEY, city TEXT, state TEXT, is_serviced INT);
CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, email TEXT, phone TEXT, password_hash TEXT, pin_code TEXT REFERENCES pin_codes, role TEXT NOT NULL DEFAULT 'customer');
CREATE TABLE vehicles(id INTEGER PRIMARY KEY, vehicle_number TEXT UNIQUE, name TEXT, type TEXT, pin_code TEXT REFERENCES pin_codes, status TEXT, latitude REAL, longitude REAL);
CREATE TABLE vehicle_slots(id INTEGER PRIMARY KEY, vehicle_id INT REFERENCES vehicles, booking_date TEXT, start_time TEXT, end_time TEXT, status TEXT);
CREATE TABLE vehicle_bookings(id INTEGER PRIMARY KEY, user_id INT REFERENCES users, vehicle_id INT REFERENCES vehicles, slot_id INT REFERENCES vehicle_slots, status TEXT);
CREATE TABLE battery_providers(id INTEGER PRIMARY KEY, name TEXT, contact_number TEXT, address TEXT, pin_code TEXT REFERENCES pin_codes, is_active INT NOT NULL DEFAULT 1, latitude REAL, longitude REAL);
CREATE TABLE batteries(id INTEGER PRIMARY KEY, provider_id INT REFERENCES battery_providers, name TEXT, capacity INT, capacity_unit TEXT, voltage REAL, price REAL, total_units INT, status TEXT);
CREATE TABLE battery_bookings(id INTEGER PRIMARY KEY, user_id INT REFERENCES users, battery_id INT REFERENCES batteries, provider_id INT, booking_date TEXT, start_time TEXT, end_time TEXT, status TEXT);
CREATE TABLE complaints(id INTEGER PRIMARY KEY, user_id INT REFERENCES users, username TEXT, phone TEXT, vehicle_id INT REFERENCES vehicles, vehicle_number TEXT, pin_code TEXT, description TEXT, status TEXT, resolution_notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE vehicle_rules(id INTEGER PRIMARY KEY, title TEXT, description TEXT, category TEXT, is_active INT NOT NULL DEFAULT 1);
CREATE TABLE pending_actions(id INTEGER PRIMARY KEY, user_id INT, action_type TEXT, payload TEXT, status TEXT, result_id TEXT, turn INT, expires_at REAL);
CREATE TABLE chat_messages(id INTEGER PRIMARY KEY, user_id INT, role TEXT, content TEXT);
CREATE UNIQUE INDEX ux_email ON users(lower(email));
CREATE INDEX ix_vehicle_pin ON vehicles(pin_code);
CREATE INDEX ix_slot ON vehicle_slots(vehicle_id, booking_date);
CREATE INDEX ix_battery_booking ON battery_bookings(battery_id, booking_date);
CREATE INDEX ix_complaint_user ON complaints(user_id);
"""

def connect():
    c = sqlite3.connect(os.getenv("DB_PATH", "ev.db"), timeout=10, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return f"{salt}${digest.hex()}"

def check_password(password, stored):
    return secrets.compare_digest(hash_password(password, stored.split("$")[0]), stored)

# Fictional demo points inside each sample PIN code area.
VEHICLE_POINTS = {"TN38-EV-0007": (10.9956, 76.9612), "TN38-EV-0012": (10.9956, 76.9612), "TN38-EV-0020": (10.9956, 76.9612),
                  "TN38-EV-0031": (11.0090, 76.9500), "TN38-EV-0044": (11.0090, 76.9500)}
PROVIDER_POINTS = {"GreenCell": (11.0005, 76.9660), "VoltHub": (10.9905, 76.9570), "AmpPoint": (11.0125, 76.9455)}

def add_sample_points(c):
    for number, point in VEHICLE_POINTS.items():
        c.execute("UPDATE vehicles SET latitude=?, longitude=? WHERE vehicle_number=? AND latitude IS NULL", (*point, number))
    for name, point in PROVIDER_POINTS.items():
        c.execute("UPDATE battery_providers SET latitude=?, longitude=? WHERE name=? AND latitude IS NULL", (*point, name))

def migrate():
    """Add map columns to an older database without touching its records."""
    c = connect()
    changed = False
    for table in ("vehicles", "battery_providers"):
        have = [x["name"] for x in c.execute(f"PRAGMA table_info({table})")]
        for column in ("latitude", "longitude"):
            if have and column not in have:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {column} REAL")
                changed = True
    if changed:
        add_sample_points(c)
    c.close()

def init(reset=False):
    """Create or update the database. Existing records are kept."""
    _init(reset)
    from .emergency import upgrade
    upgrade()

def _init(reset):
    path = os.getenv("DB_PATH", "ev.db")
    if reset and os.path.exists(path):
        os.remove(path)
    if os.path.exists(path):
        return migrate()
    c = connect()
    c.executescript(SCHEMA)
    def add(table, rows):
        columns = [x["name"] for x in c.execute(f"PRAGMA table_info({table})")]
        for r in rows:  # columns left out keep their defaults
            c.execute(f"INSERT INTO {table}({','.join(columns[:len(r)])}) VALUES({','.join('?' * len(r))})", r)
    add("pin_codes", [("641001","Coimbatore","Tamil Nadu",1), ("641002","Coimbatore","Tamil Nadu",1), ("600001","Chennai","Tamil Nadu",0), ("638001","Erode","Tamil Nadu",1)])
    add("users", [(1,"asha","asha@example.com","9000000001",hash_password("demo123"),"641001"),
                  (2,"ravi","ravi@example.com","9000000002",hash_password("demo123"),"641001")])
    add("vehicles", [(1,"TN38-EV-0007","City Scooter","scooter","641001","available"),
                     (2,"TN38-EV-0012","Metro Car","car","641001","available"),
                     (3,"TN38-EV-0020","Old Scooter","scooter","641001","maintenance")])
    add("battery_providers", [(1,"GreenCell","9000011111","12 Sample Road","641001"),
                              (2,"VoltHub","9000022222","4 Demo Street","641001")])
    add("batteries", [(1,1,"GC Lite",1500,"Wh",48,150,3,"available"), (2,1,"GC Max",2500,"Wh",60,250,1,"available"),
                      (3,2,"VH Core",2000,"Wh",48,200,0,"available")])
    add("vehicle_rules", [(1,"Speed limit","Scooters must not exceed 40 km/h in city limits.","speed"),
        (2,"Charging","Return the vehicle with at least 20 percent charge.","charging"),
        (3,"Helmet","Riders must wear a helmet on two-wheelers.","safety"),
        (4,"Cancellation","Cancel at least 1 hour before the start time.","cancellation"),
        (5,"Vehicle use","Only the signed-in booking user may drive, with a valid licence.","use")])
    add("users", [(3,"meena","meena@example.com","9000000003",hash_password("demo123"),"641002"),
                  (4,"admin","admin@example.com","9000000009",hash_password("admin123"),"641001","admin")])
    add("vehicles", [(4,"TN38-EV-0031","Campus Scooter","scooter","641002","available"),
                     (5,"TN38-EV-0044","Family Car","car","641002","available")])
    add("battery_providers", [(3,"AmpPoint","9000033333","7 Example Nagar","641002")])
    add("batteries", [(4,3,"AP Swift",30000,"mAh",52,180,2,"available")])
    day = (datetime.now(timezone(timedelta(hours=5, minutes=30))) + timedelta(days=3)).strftime("%Y-%m-%d")
    add("vehicle_slots", [(1,4,day,"09:00","10:00","booked")])
    add("vehicle_bookings", [(1,3,4,1,"confirmed")])
    add("battery_bookings", [(1,3,4,3,day,"11:00","12:00","confirmed")])
    add("complaints", [(1,3,"meena","9000000003",4,"TN38-EV-0031","641002","Headlight is not working.","in_progress","Technician assigned."),
                       (2,3,"meena","9000000003",5,"TN38-EV-0044","641002","Charging cable was missing.","resolved","Cable replaced.")])
    add_sample_points(c)
    c.close()
