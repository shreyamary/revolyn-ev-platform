"""All validation and every database write. Agents and screens both call this."""
import json, time
from datetime import datetime, timedelta, timezone
from .db import connect

IST = timezone(timedelta(hours=5, minutes=30))
OVERLAP = "booking_date=? AND start_time<? AND end_time>? AND status='confirmed'"

def rows(c, sql, *args):
    return [dict(r) for r in c.execute(sql, args)]

def one(c, sql, *args):
    found = rows(c, sql, *args)
    return found[0] if found else None

def to24(value):
    """Accept HH:MM or hh:mm AM/PM and return the stored HH:MM form."""
    value = str(value).strip().upper().replace(".", "")
    for pattern in ("%H:%M", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p"):
        try:
            return datetime.strptime(value, pattern).strftime("%H:%M")
        except ValueError:
            pass
    raise ValueError("Please give a valid time, for example 05:30 PM.")

def to12(value):
    return datetime.strptime(value, "%H:%M").strftime("%I:%M %p")

def check_slot(date, start, end):
    start, end = to24(start), to24(end)
    try:
        s = datetime.strptime(f"{date} {start}", "%Y-%m-%d %H:%M")
        e = datetime.strptime(f"{date} {end}", "%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        raise ValueError("Use a valid date (YYYY-MM-DD).")
    date, start, end = s.strftime("%Y-%m-%d"), s.strftime("%H:%M"), e.strftime("%H:%M")
    if e <= s:
        raise ValueError("End time must be after start time.")
    if start < "08:00" or end > "20:00":
        raise ValueError("Bookings are between 08:00 AM and 08:00 PM IST.")
    if s.replace(tzinfo=IST) <= datetime.now(IST):
        raise ValueError("That time is in the past.")
    return date, start, end

def serviced(c, pin):
    return bool(one(c, "SELECT 1 FROM pin_codes WHERE pin_code=? AND is_serviced=1", str(pin)))

def free_vehicles(c, pin, date, start, end):
    return rows(c, f"""SELECT id, vehicle_number, name, type FROM vehicles v WHERE pin_code=? AND status='available'
        AND NOT EXISTS(SELECT 1 FROM vehicle_slots s WHERE s.vehicle_id=v.id AND {OVERLAP.replace("status='confirmed'", "status IN ('booked','blocked')")})""",
        str(pin), date, end, start)

def units_left(c, battery_id, date, start, end):
    total = one(c, "SELECT b.total_units FROM batteries b JOIN battery_providers p ON p.id=b.provider_id "
                   "WHERE b.id=? AND b.status='available' AND p.is_active=1", battery_id)
    used = one(c, f"SELECT COUNT(*) n FROM battery_bookings WHERE battery_id=? AND {OVERLAP}", battery_id, date, end, start)
    return total["total_units"] - used["n"] if total else 0

def search_vehicles(pin_code, date, start, end):
    date, start, end = check_slot(date, start, end)
    c = connect()
    if not serviced(c, pin_code):
        return {"error": "We do not serve that PIN code."}
    return {"date": date, "start": start, "end": end, "vehicles": free_vehicles(c, pin_code, date, start, end)}

def search_providers(pin_code, date=None, start=None, end=None):
    slot = check_slot(date, start, end) if date and start and end else None
    c = connect()
    if not serviced(c, pin_code):
        return {"error": "We do not serve that PIN code."}
    providers = rows(c, "SELECT id, name, contact_number, address, pin_code FROM battery_providers WHERE pin_code=? AND is_active=1", str(pin_code))
    for p in providers:
        items = rows(c, "SELECT id, name, capacity, capacity_unit, voltage, price, total_units FROM batteries WHERE provider_id=? AND status='available'", p["id"])
        for b in items:
            total = b.pop("total_units")
            b["units_left"] = units_left(c, b["id"], *slot) if slot else total
        p["batteries"] = [b for b in items if b["units_left"] > 0]
        if not p["batteries"]:
            p["note"] = "No stock available."
    result = {"currency": "INR", "providers": providers}
    if not providers:
        result["note"] = "We serve this PIN code, but no battery provider is listed there yet."
    return result

def get_rules(q=""):
    """Active rules; q filters by words in the title, text or category."""
    found = rows(connect(), "SELECT id, title, description, category FROM vehicle_rules WHERE is_active=1")
    words = str(q).lower().split()
    return {"rules": [r for r in found if all(w in f"{r['title']} {r['description']} {r['category']}".lower() for w in words)]}

def get_vehicle_details(vehicle_id):
    v = one(connect(), "SELECT v.*, p.city, p.state FROM vehicles v JOIN pin_codes p USING(pin_code) WHERE v.id=?", vehicle_id)
    return v or {"error": "Vehicle not found."}

def validate(c, user_id, kind, d):
    """Return (clean data, summary) or raise ValueError."""
    if kind in ("support", "battery_request"):
        from . import emergency
        return emergency.validate(c, user_id, kind, d)
    if kind == "complaint":
        user = one(c, "SELECT * FROM users WHERE id=?", user_id)
        v = one(c, "SELECT * FROM vehicles WHERE vehicle_number=?", str(d.get("vehicle_number", "")).upper())
        if not v:
            raise ValueError("Vehicle number not found.")
        if str(d.get("phone")) != user["phone"] or str(d.get("pin_code")) != user["pin_code"]:
            raise ValueError("Phone or PIN code does not match your account.")
        text = str(d.get("description", "")).strip()
        if len(text) < 5:
            raise ValueError("Please describe the problem.")
        clean = {"vehicle_number": v["vehicle_number"], "phone": user["phone"], "pin_code": user["pin_code"], "description": text}
        return clean, f"Complaint for {v['vehicle_number']} ({v['name']}), phone {user['phone']}, PIN {user['pin_code']}: {text}"
    date, start, end = check_slot(d.get("date"), d.get("start"), d.get("end"))
    when = f"{datetime.strptime(date, '%Y-%m-%d'):%d %B %Y}, {to12(start)} to {to12(end)} IST"
    clean = {"date": date, "start": start, "end": end, "item_id": int(d.get("item_id", 0))}
    if kind == "vehicle":
        v = one(c, "SELECT * FROM vehicles WHERE id=?", clean["item_id"])
        if not v or v["id"] not in [x["id"] for x in free_vehicles(c, v["pin_code"], date, start, end)]:
            others = free_vehicles(c, v["pin_code"], date, start, end) if v else []
            hint = "Free for the same time: " + ", ".join(f"{x['name']} {x['vehicle_number']}" for x in others) if others else "Please try another time"
            raise ValueError(f"That vehicle is not available for this slot. {hint}.")
        return clean, f"{v['name']} {v['vehicle_number']} in {v['pin_code']} on {when}"
    if kind == "battery":
        b = one(c, "SELECT b.*, p.name provider, p.address, p.pin_code FROM batteries b JOIN battery_providers p ON p.id=b.provider_id WHERE b.id=?", clean["item_id"])
        if not b or units_left(c, b["id"], date, start, end) < 1:
            others = [x["name"] for x in rows(c, "SELECT id, name FROM batteries WHERE status='available'")
                      if x["id"] != clean["item_id"] and units_left(c, x["id"], date, start, end) > 0]
            hint = "Free for the same time: " + ", ".join(others) if others else "Please try another time"
            raise ValueError(f"No units of that battery are free for this slot. {hint}.")
        return clean, f"{b['name']} from {b['provider']}, {b['address']}, PIN {b['pin_code']}, {b['capacity']} {b['capacity_unit']}, {b['voltage']} V, INR {b['price']}, on {when}"
    raise ValueError("Unknown action.")

def prepare(user_id, kind, data, turn=0):
    c = connect()
    clean, summary = validate(c, user_id, kind, data)
    c.execute("UPDATE pending_actions SET status='cancelled' WHERE user_id=? AND status='pending'", (user_id,))
    cur = c.execute("INSERT INTO pending_actions(user_id,action_type,payload,status,turn,expires_at) VALUES(?,?,?,'pending',?,?)",
                    (user_id, kind, json.dumps(clean), turn, time.time() + 600))
    return {"pending_id": cur.lastrowid, "summary": summary, "next": "Ask the user to confirm. Nothing is saved yet."}

def latest_pending(user_id):
    return one(connect(), "SELECT * FROM pending_actions WHERE user_id=? AND status='pending' ORDER BY id DESC", user_id)

def receipt(c, result_id):
    """The stored ID, plus the status for a complaint."""
    if not result_id.startswith("CP-"):
        return {"id": result_id}
    found = one(c, "SELECT status FROM complaints WHERE id=?", int(result_id[3:]) - 1000)
    return {"id": result_id, "status": found["status"]}

def confirm(user_id, pending_id, turn=None):
    """turn is set for chat: the user must have replied since the summary."""
    c = connect()
    c.execute("BEGIN IMMEDIATE")  # one writer at a time
    try:
        a = one(c, "SELECT * FROM pending_actions WHERE id=? AND user_id=?", pending_id, user_id)
        if a and a["status"] == "done":
            return {**receipt(c, a["result_id"]), "repeated": True}
        if not a or a["status"] != "pending" or a["expires_at"] < time.time():
            raise ValueError("Nothing to confirm, or it expired.")
        if turn is not None and turn <= a["turn"]:
            raise ValueError("Wait for the user to reply to the summary.")
        kind = a["action_type"]
        d, _ = validate(c, user_id, kind, json.loads(a["payload"]))  # recheck
        if kind == "vehicle":
            slot = c.execute("INSERT INTO vehicle_slots(vehicle_id,booking_date,start_time,end_time,status) VALUES(?,?,?,?,'booked')",
                             (d["item_id"], d["date"], d["start"], d["end"])).lastrowid
            n = c.execute("INSERT INTO vehicle_bookings(user_id,vehicle_id,slot_id,status) VALUES(?,?,?,'confirmed')",
                          (user_id, d["item_id"], slot)).lastrowid
            result = f"VB-{1000 + n}"
        elif kind == "battery":
            n = c.execute("""INSERT INTO battery_bookings(user_id,battery_id,provider_id,booking_date,start_time,end_time,status)
                SELECT ?,id,provider_id,?,?,?,'confirmed' FROM batteries WHERE id=?""",
                (user_id, d["date"], d["start"], d["end"], d["item_id"])).lastrowid
            result = f"BB-{1000 + n}"
        elif kind in ("support", "battery_request"):
            from . import emergency
            result = emergency.create(c, user_id, kind, d)
        else:
            n = c.execute("""INSERT INTO complaints(user_id,username,phone,vehicle_id,vehicle_number,pin_code,description,status)
                SELECT u.id,u.username,u.phone,v.id,v.vehicle_number,u.pin_code,?,'open' FROM users u, vehicles v
                WHERE u.id=? AND v.vehicle_number=?""", (d["description"], user_id, d["vehicle_number"])).lastrowid
            result = f"CP-{1000 + n}"
        c.execute("UPDATE pending_actions SET status='done', result_id=? WHERE id=?", (result, pending_id))
        saved = receipt(c, result)
        c.execute("COMMIT")
        return saved
    finally:
        if c.in_transaction:
            c.execute("ROLLBACK")
        c.close()

def cancel(user_id, pending_id):
    connect().execute("UPDATE pending_actions SET status='cancelled' WHERE id=? AND user_id=? AND status='pending'", (pending_id, user_id))
    return {"cancelled": True}

def my_records(user_id):
    """Only this user's rows, with names so screens need not show raw IDs."""
    c = connect()
    return {
        "vehicle_bookings": rows(c, """SELECT b.*, 'VB-'||(1000+b.id) code, v.name, v.vehicle_number, s.booking_date, s.start_time, s.end_time
            FROM vehicle_bookings b JOIN vehicles v ON v.id=b.vehicle_id JOIN vehicle_slots s ON s.id=b.slot_id
            WHERE b.user_id=? ORDER BY s.booking_date, s.start_time""", user_id),
        "battery_bookings": rows(c, """SELECT bb.*, 'BB-'||(1000+bb.id) code, b.name, p.name provider FROM battery_bookings bb
            JOIN batteries b ON b.id=bb.battery_id JOIN battery_providers p ON p.id=bb.provider_id
            WHERE bb.user_id=? ORDER BY bb.booking_date, bb.start_time""", user_id),
        "complaints": rows(c, """SELECT *, 'CP-'||(1000+id) code, datetime(created_at,'+330 minutes') submitted
            FROM complaints WHERE user_id=? ORDER BY id DESC""", user_id)}
