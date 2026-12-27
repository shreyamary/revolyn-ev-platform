"""Admin operations. The server only calls these for users with the admin role.
Nothing is hard deleted: records are deactivated so booking history stays correct."""
import re, sqlite3
from datetime import date, datetime, timedelta, timezone
from .db import connect
from .services import OVERLAP, check_slot, one, rows

def text(v):
    v = str(v).strip()
    if not v:
        raise ValueError("Please fill in every required field.")
    return v

def whole(v):
    if not str(v).isdigit():
        raise ValueError("Enter a whole number, 0 or more.")
    return int(v)

def positive(v):
    try:
        n = float(v)
    except ValueError:
        raise ValueError("Enter a number.")
    if not 0 < n < 1e7:
        raise ValueError("Enter a number greater than 0.")
    return n

def digits(n):
    def check(v):
        if not re.fullmatch(rf"\d{{{n}}}", str(v).strip()):
            raise ValueError(f"Enter exactly {n} digits.")
        return str(v).strip()
    return check

def choice(*allowed):
    def check(v):
        if str(v) not in allowed:
            raise ValueError("Choose one of: " + ", ".join(allowed))
        return str(v)
    return check

def coordinate(limit):
    def check(v):
        if str(v).strip() == "":
            return None  # no map marker
        try:
            n = float(v)
        except ValueError:
            raise ValueError("Latitude and longitude must be numbers.")
        if not -limit <= n <= limit:
            raise ValueError("Latitude or longitude is out of range.")
        return n
    return check

def optional_voltage(v):
    return None if str(v).strip() == "" else positive(v)

def flag(v):
    return int(choice("0", "1")(v))

# screen name: (table, {column: validator})
ENTITIES = {
    "vehicles": ("vehicles", {"vehicle_number": lambda v: text(v).upper(), "name": text, "type": choice("scooter", "car"),
                 "pin_code": digits(6), "status": choice("available", "maintenance", "inactive"),
                 "latitude": coordinate(90), "longitude": coordinate(180), "swap_voltage": optional_voltage}),
    "slots": ("vehicle_slots", {"vehicle_id": whole, "booking_date": text, "start_time": text, "end_time": text,
              "status": choice("blocked", "released")}),
    "providers": ("battery_providers", {"name": text, "contact_number": digits(10), "address": text, "pin_code": digits(6), "is_active": flag,
                  "latitude": coordinate(90), "longitude": coordinate(180)}),
    "batteries": ("batteries", {"provider_id": whole, "name": text, "capacity": positive, "capacity_unit": choice("Wh", "mAh"),
                  "voltage": positive, "price": positive, "total_units": whole, "status": choice("available", "unavailable")}),
    "complaints": ("complaints", {"status": choice("open", "in_progress", "resolved"), "resolution_notes": lambda v: str(v).strip()}),
    "rules": ("vehicle_rules", {"title": text, "description": text, "category": text, "is_active": flag}),
}

def listing(name, q=""):
    table = ENTITIES[name][0]
    found = rows(connect(), f"SELECT * FROM {table} ORDER BY id DESC")
    if table == "complaints":
        for r in found:
            r["code"] = f"CP-{1000 + r['id']}"
    q = str(q).lower()
    return {"items": [r for r in found if q in " ".join(map(str, r.values())).lower()]}

def check_rules(c, name, data, row_id):
    """Rules that involve more than one field or table."""
    if name in ("vehicles", "providers"):
        c.execute("INSERT OR IGNORE INTO pin_codes VALUES(?,'','',0)", (data["pin_code"],))
    if name == "vehicles" and row_id and data["status"] != "available":
        if one(c, "SELECT 1 FROM vehicle_slots WHERE vehicle_id=? AND status='booked' AND booking_date>=date('now','+330 minutes')", row_id):
            raise ValueError("This vehicle has upcoming bookings, so its status cannot change yet.")
    if name == "slots":
        current = one(c, "SELECT * FROM vehicle_slots WHERE id=?", row_id) if row_id else None
        if current and current["status"] == "booked":
            raise ValueError("A booked slot belongs to a customer and cannot be edited.")
        if not one(c, "SELECT 1 FROM vehicles WHERE id=?", data["vehicle_id"]):
            raise ValueError("Vehicle not found.")
        if data["status"] == "blocked":
            date, start, end = check_slot(data["booking_date"], data["start_time"], data["end_time"])
            busy = OVERLAP.replace("status='confirmed'", "status IN ('booked','blocked')")
            if one(c, f"SELECT 1 FROM vehicle_slots WHERE vehicle_id=? AND id!=? AND {busy}", data["vehicle_id"], row_id or 0, date, end, start):
                raise ValueError("This overlaps a booking or another blocked slot.")
    if name == "batteries":
        if not one(c, "SELECT 1 FROM battery_providers WHERE id=?", data["provider_id"]):
            raise ValueError("Provider not found.")
        if row_id:
            if one(c, "SELECT 1 FROM battery_bookings WHERE battery_id=? AND provider_id!=?", row_id, data["provider_id"]):
                raise ValueError("A battery with bookings cannot move to another provider.")
            busiest = one(c, """SELECT MAX(n) n FROM (SELECT COUNT(*) n FROM battery_bookings a JOIN battery_bookings b
                ON b.battery_id=a.battery_id AND b.booking_date=a.booking_date AND b.start_time<=a.start_time AND b.end_time>a.start_time
                AND b.status='confirmed' WHERE a.battery_id=? AND a.status='confirmed' AND a.booking_date>=date('now','+330 minutes') GROUP BY a.id)""", row_id)
            if (busiest["n"] or 0) > data["total_units"]:
                raise ValueError(f"{busiest['n']} units are already reserved at one time.")

def save(name, values):
    """Create a record, or update it when values has an id."""
    table, fields = ENTITIES[name]
    row_id = values.get("id")
    if name == "complaints" and not row_id:
        raise ValueError("Complaints are created by customers.")
    data = {column: check(values.get(column, "")) for column, check in fields.items()}
    c = connect()
    c.execute("BEGIN IMMEDIATE")
    try:
        check_rules(c, name, data, row_id)
        if row_id:
            done = c.execute(f"UPDATE {table} SET {','.join(k + '=?' for k in data)} WHERE id=?", (*data.values(), row_id))
            if not done.rowcount:
                raise ValueError("Record not found.")
        else:
            row_id = c.execute(f"INSERT INTO {table}({','.join(data)}) VALUES({','.join('?' * len(data))})", tuple(data.values())).lastrowid
        c.execute("COMMIT")
        return {"id": row_id}
    except sqlite3.IntegrityError:
        raise ValueError("That vehicle number already exists.")
    finally:
        if c.in_transaction:
            c.execute("ROLLBACK")

def stats():
    c = connect()
    count = lambda sql: one(c, sql)["n"]
    return {"counts": {
        "Users": count("SELECT COUNT(*) n FROM users WHERE role='customer'"),
        "Vehicles": count("SELECT COUNT(*) n FROM vehicles"),
        "Available vehicles": count("SELECT COUNT(*) n FROM vehicles WHERE status='available'"),
        "Vehicle bookings": count("SELECT COUNT(*) n FROM vehicle_bookings"),
        "Battery providers": count("SELECT COUNT(*) n FROM battery_providers WHERE is_active=1"),
        "Battery units": count("SELECT COALESCE(SUM(total_units),0) n FROM batteries WHERE status='available'"),
        "Battery reservations": count("SELECT COUNT(*) n FROM battery_bookings"),
        "Pending complaints": count("SELECT COUNT(*) n FROM complaints WHERE status!='resolved'")},
        "recent": rows(c, """SELECT * FROM (
            SELECT 'VB-'||(1000+b.id) code, u.username, s.booking_date||' '||s.start_time detail FROM vehicle_bookings b JOIN users u ON u.id=b.user_id JOIN vehicle_slots s ON s.id=b.slot_id
            UNION ALL SELECT 'BB-'||(1000+b.id), u.username, b.booking_date||' '||b.start_time FROM battery_bookings b JOIN users u ON u.id=b.user_id
            UNION ALL SELECT 'CP-'||(1000+c.id), c.username, c.status FROM complaints c) LIMIT 10"""),
        "conflicts": rows(c, """SELECT a.vehicle_id, a.booking_date, a.start_time, a.end_time FROM vehicle_slots a JOIN vehicle_slots b
            ON a.vehicle_id=b.vehicle_id AND a.booking_date=b.booking_date AND a.id<b.id AND a.start_time<b.end_time AND a.end_time>b.start_time
            WHERE a.status IN ('booked','blocked') AND b.status IN ('booked','blocked')""")}

def reservations():
    return {"items": rows(connect(), """SELECT 'BB-'||(1000+bb.id) code, u.username, b.name battery, p.name provider, bb.booking_date, bb.start_time, bb.end_time, bb.status
        FROM battery_bookings bb JOIN users u ON u.id=bb.user_id JOIN batteries b ON b.id=bb.battery_id JOIN battery_providers p ON p.id=bb.provider_id ORDER BY bb.id DESC""")}

# ---------- graphs ----------
# name: query returning the day each record belongs to (IST) and its status
TREND_SOURCES = {
    "Vehicle bookings": "SELECT s.booking_date day, b.status FROM vehicle_bookings b JOIN vehicle_slots s ON s.id=b.slot_id",
    "Battery reservations": "SELECT booking_date day, status FROM battery_bookings",
    "Complaints": "SELECT date(created_at,'+330 minutes') day, status FROM complaints",
    "Support tickets": "SELECT date(created_at,'+330 minutes') day, status FROM support_tickets",
}

def buckets(period, today):
    """Start date and label of each bar. A few future bars show upcoming bookings."""
    if period == "weekly":
        monday = today - timedelta(days=today.weekday())
        starts = [monday + timedelta(weeks=i) for i in range(-5, 4)]
        return [(d, f"{d.day} {d:%b}") for d in starts[:-1]], starts[-1]
    if period == "monthly":
        def month(i):
            y, m = divmod(today.year * 12 + today.month - 1 + i, 12)
            return date(y, m + 1, 1)
        return [(month(i), f"{month(i):%b %y}") for i in range(-8, 4)], month(4)
    if period == "yearly":
        return [(date(today.year + i, 1, 1), str(today.year + i)) for i in range(-3, 2)], date(today.year + 2, 1, 1)
    raise ValueError("Choose weekly, monthly or yearly.")

def trends(period="weekly", today=None):
    today = today or datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    bars, end = buckets(period, today)
    starts = [d.isoformat() for d, _ in bars]
    c = connect()
    series = []
    for name, sql in TREND_SOURCES.items():
        counts, statuses = [0] * len(bars), {}
        for r in rows(c, sql):
            if starts[0] <= r["day"] < end.isoformat():
                counts[sum(start <= r["day"] for start in starts) - 1] += 1
                statuses[r["status"]] = statuses.get(r["status"], 0) + 1
        series.append({"name": name, "counts": counts, "statuses": statuses})
    return {"period": period, "labels": [label for _, label in bars], "series": series}
