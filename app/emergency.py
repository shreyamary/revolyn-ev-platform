"""Emergency roadside assistance and community battery support.

Every state change goes through here, checks who is asking, and is written to audit_log.
Support agents are admin users; community providers are ordinary users who registered a battery."""
import base64, os, sqlite3, time
from .db import connect
from .nearby import distance_km
from .services import one, rows

CATEGORIES = {"drained": "Battery completely drained", "breakdown": "Vehicle breakdown", "battery": "Battery malfunction",
              "tyre": "Tyre or mechanical issue", "accident": "Accident or safety concern", "other": "Other"}
STATUSES = ["submitted", "acknowledged", "agent_assigned", "dispatched", "in_progress", "resolved", "cancelled"]
FILTERS = {"pending": "t.status IN ('submitted','acknowledged')", "in_progress": "t.status IN ('agent_assigned','dispatched','in_progress')",
           "resolved": "t.status='resolved'", "cancelled": "t.status='cancelled'", "high": "t.priority='high' AND t.status NOT IN ('resolved','cancelled')"}
HELD = "('accepted','confirmed','handed_over')"   # a battery can be in only one of these at a time
SAFETY = ("If anyone is hurt, or there is fire, smoke or traffic danger, move to safety and call 112 now. "
          "Then contact official support. Do not attempt a battery exchange.")

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS support_tickets(id INTEGER PRIMARY KEY, user_id INT REFERENCES users, vehicle_id INT REFERENCES vehicles, vehicle_number TEXT,
  booking_ref TEXT, category TEXT, description TEXT, latitude REAL, longitude REAL, pin_code TEXT, contact_preference TEXT, phone TEXT,
  priority TEXT, status TEXT, agent_id INT REFERENCES users, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS support_messages(id INTEGER PRIMARY KEY, ticket_id INT REFERENCES support_tickets, sender_id INT REFERENCES users,
  from_support INT, body TEXT, seen INT DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS attachments(id INTEGER PRIMARY KEY, owner_id INT REFERENCES users, ticket_id INT REFERENCES support_tickets,
  battery_id INT, mime TEXT, data BLOB, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS community_batteries(id INTEGER PRIMARY KEY, user_id INT REFERENCES users, name TEXT, voltage REAL, capacity_wh REAL,
  vehicle_type TEXT, condition TEXT, charge_percent INT, price REAL, deposit REAL, handover TEXT, radius_km REAL, latitude REAL, longitude REAL,
  pin_code TEXT, available INT, verification TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS emergency_requests(id INTEGER PRIMARY KEY, requester_id INT REFERENCES users, battery_id INT REFERENCES community_batteries,
  vehicle_id INT REFERENCES vehicles, latitude REAL, longitude REAL, pin_code TEXT, status TEXT, price REAL, deposit REAL, handover TEXT, eta_minutes INT,
  reservation_code TEXT, paid INT DEFAULT 0, provider_handed INT DEFAULT 0, customer_received INT DEFAULT 0, customer_returned INT DEFAULT 0,
  rating INT, feedback TEXT, dispute TEXT DEFAULT '', resolution TEXT DEFAULT '', expires_at REAL,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE UNIQUE INDEX IF NOT EXISTS ux_battery_held ON emergency_requests(battery_id) WHERE status IN {HELD};
CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY, user_id INT REFERENCES users, body TEXT, seen INT DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, actor_id INT, entity TEXT, entity_id INT, action TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""

def upgrade():
    """Safe on new and existing databases: only adds what is missing."""
    c = connect()
    have = [x["name"] for x in c.execute("PRAGMA table_info(vehicles)")]
    if have and "swap_voltage" not in have:
        c.execute("ALTER TABLE vehicles ADD COLUMN swap_voltage REAL")   # empty = no community battery swap
        c.execute("UPDATE vehicles SET swap_voltage=48 WHERE vehicle_number IN ('TN38-EV-0007','TN38-EV-0020','TN38-EV-0031')")
    c.executescript(SCHEMA)
    c.close()

def audit(c, actor, entity, entity_id, action):
    c.execute("INSERT INTO audit_log(actor_id,entity,entity_id,action) VALUES(?,?,?,?)", (actor, entity, entity_id, action))

def notify(c, user_id, body):
    c.execute("INSERT INTO notifications(user_id,body) VALUES(?,?)", (user_id, body))

def is_admin(c, user_id):
    return bool(one(c, "SELECT 1 FROM users WHERE id=? AND role='admin'", user_id))

def code(t):
    return f"SUP-{t['created_at'][:4]}-{t['id']:04d}"

def point(c, data):
    """Coordinates from the browser, or else the centre of known places in the PIN code."""
    lat, lng, pin = data.get("latitude"), data.get("longitude"), str(data.get("pin_code") or "").strip()
    if lat not in (None, "") and lng not in (None, ""):
        lat, lng = float(lat), float(lng)
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValueError("Invalid location.")
        return lat, lng, pin
    if not (len(pin) == 6 and pin.isdigit()):
        raise ValueError("Share your location or enter a 6 digit PIN code.")
    centre = one(c, "SELECT AVG(latitude) lat, AVG(longitude) lng FROM (SELECT latitude, longitude, pin_code FROM vehicles "
                    "UNION ALL SELECT latitude, longitude, pin_code FROM battery_providers) WHERE pin_code=?", pin)
    return centre["lat"], centre["lng"], pin

def vehicle(c, number):
    v = one(c, "SELECT * FROM vehicles WHERE vehicle_number=?", str(number or "").strip().upper())
    if not v:
        raise ValueError("Vehicle number not found.")
    return v

# ---------- prepare / confirm (shared with the screens and the assistant) ----------
def validate(c, user_id, kind, d):
    if kind == "support":
        category = str(d.get("category", ""))
        if category not in CATEGORIES:
            raise ValueError("Choose a problem category.")
        text = str(d.get("description", "")).strip()
        if not 5 <= len(text) <= 500:
            raise ValueError("Describe the problem in 5 to 500 characters.")
        v = vehicle(c, d.get("vehicle_number"))
        lat, lng, pin = point(c, d)
        preference = d.get("contact_preference") or "call"
        if preference not in ("call", "message"):
            raise ValueError("Choose call or message.")
        ref = str(d.get("booking_ref") or "").strip().upper()
        if ref and not (ref.startswith("VB-") and ref[3:].isdigit() and
                        one(c, "SELECT 1 FROM vehicle_bookings WHERE id=? AND user_id=?", int(ref[3:]) - 1000, user_id)):
            raise ValueError("That booking ID is not one of yours.")
        clean = {"category": category, "description": text, "vehicle_number": v["vehicle_number"], "pin_code": pin,
                 "latitude": d.get("latitude"), "longitude": d.get("longitude"), "contact_preference": preference, "booking_ref": ref}
        where = f"GPS {lat:.4f}, {lng:.4f}" if d.get("latitude") not in (None, "") else f"PIN {pin}"
        return clean, f"Emergency request: {CATEGORIES[category]} for {v['vehicle_number']} at {where}. {text}"
    v = vehicle(c, d.get("vehicle_number"))
    point(c, d)
    b = one(c, "SELECT b.*, u.username FROM community_batteries b JOIN users u ON u.id=b.user_id WHERE b.id=?", int(d.get("item_id") or 0))
    if not b or not offerable(c, b, v, user_id):
        raise ValueError("That community battery is not available or not compatible. Search again.")
    if one(c, "SELECT 1 FROM emergency_requests WHERE requester_id=? AND status IN ('requested','accepted','confirmed','handed_over') AND (status IN ('confirmed','handed_over') OR expires_at>?)", user_id, time.time()):
        raise ValueError("You already have an open battery request.")
    clean = {"item_id": b["id"], "vehicle_number": v["vehicle_number"], "pin_code": str(d.get("pin_code") or ""),
             "latitude": d.get("latitude"), "longitude": d.get("longitude")}
    return clean, (f"Request {b['name']} from {b['username']}: {b['voltage']:g} V, {b['capacity_wh']:g} Wh, {b['charge_percent']}% charged, "
                   f"rental INR {b['price']:g}, deposit INR {b['deposit']:g}, {b['handover']}. The provider must accept before any reservation.")

def create(c, user_id, kind, d):
    """Called inside the confirmation transaction."""
    user = one(c, "SELECT * FROM users WHERE id=?", user_id)
    v = vehicle(c, d["vehicle_number"])
    lat, lng, pin = point(c, d)
    if kind == "support":
        priority = "high" if d["category"] == "accident" else "normal"
        n = c.execute("""INSERT INTO support_tickets(user_id,vehicle_id,vehicle_number,booking_ref,category,description,latitude,longitude,pin_code,
            contact_preference,phone,priority,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'submitted')""",
            (user_id, v["id"], v["vehicle_number"], d["booking_ref"], d["category"], d["description"], lat, lng, pin,
             d["contact_preference"], user["phone"], priority)).lastrowid
        audit(c, user_id, "ticket", n, "submitted")
        for admin in rows(c, "SELECT id FROM users WHERE role='admin'"):
            notify(c, admin["id"], f"New {priority} priority emergency request from {user['username']}.")
        return code(one(c, "SELECT id, created_at FROM support_tickets WHERE id=?", n))
    b = one(c, "SELECT * FROM community_batteries WHERE id=?", d["item_id"])
    n = c.execute("""INSERT INTO emergency_requests(requester_id,battery_id,vehicle_id,latitude,longitude,pin_code,status,price,deposit,expires_at)
        VALUES(?,?,?,?,?,?,'requested',?,?,?)""", (user_id, b["id"], v["id"], lat, lng, pin, b["price"], b["deposit"], time.time() + 1800)).lastrowid
    audit(c, user_id, "request", n, "requested")
    notify(c, b["user_id"], f"{user['username']} requests your spare battery {b['name']}. Accept or reject it under My spare batteries.")
    return f"REQ-{n}"

# ---------- tickets and messages ----------
def ticket_row(c, user_id, ticket_id):
    t = one(c, "SELECT * FROM support_tickets WHERE id=?", ticket_id)
    if not t or (t["user_id"] != user_id and not is_admin(c, user_id)):
        raise ValueError("Ticket not found.")
    return t

def tickets(user_id, filter=None, everyone=False):
    c = connect()
    where, args = ("1=1", [user_id]) if everyone else ("t.user_id=?", [user_id, user_id])
    if filter:
        where += " AND " + FILTERS[filter]
    found = rows(c, f"""SELECT t.*, u.username, a.username agent,
        (SELECT COUNT(*) FROM support_messages m WHERE m.ticket_id=t.id AND m.seen=0 AND m.sender_id!=?) unread
        FROM support_tickets t JOIN users u ON u.id=t.user_id LEFT JOIN users a ON a.id=t.agent_id
        WHERE {where} ORDER BY t.priority='high' DESC, t.id DESC""", *args)
    for t in found:
        t["code"], t["category_name"] = code(t), CATEGORIES[t["category"]]
    return {"tickets": found}

def ticket(user_id, id):
    c = connect()
    t = ticket_row(c, user_id, id)
    c.execute("UPDATE support_messages SET seen=1 WHERE ticket_id=? AND sender_id!=?", (t["id"], user_id))
    t.update(code=code(t), category_name=CATEGORIES[t["category"]],
             username=one(c, "SELECT username FROM users WHERE id=?", t["user_id"])["username"],
             agent=(one(c, "SELECT username FROM users WHERE id=?", t["agent_id"]) or {}).get("username"))
    return {"ticket": t,
            "messages": rows(c, "SELECT id, from_support, body, created_at FROM support_messages WHERE ticket_id=? ORDER BY id", t["id"]),
            "images": [a["id"] for a in rows(c, "SELECT id FROM attachments WHERE ticket_id=?", t["id"])]}

def message(user_id, ticket_id, body):
    c = connect()
    t = ticket_row(c, user_id, ticket_id)
    body = str(body).strip()
    if not 1 <= len(body) <= 1000:
        raise ValueError("Write a message of up to 1000 characters.")
    support = is_admin(c, user_id)
    c.execute("INSERT INTO support_messages(ticket_id,sender_id,from_support,body) VALUES(?,?,?,?)", (t["id"], user_id, int(support), body))
    if support:
        notify(c, t["user_id"], f"Support replied on {code(t)}.")
    return {"sent": True}

def cancel_ticket(user_id, ticket_id):
    c = connect()
    done = c.execute("UPDATE support_tickets SET status='cancelled', updated_at=CURRENT_TIMESTAMP WHERE id=? AND user_id=? AND status NOT IN ('resolved','cancelled')",
                     (ticket_id, user_id))
    if not done.rowcount:
        raise ValueError("This request cannot be cancelled.")
    audit(c, user_id, "ticket", ticket_id, "cancelled")
    return {"cancelled": True}

def update_ticket(admin_id, ticket_id, status, agent_id=None):
    c = connect()
    t = ticket_row(c, admin_id, ticket_id)
    if status not in STATUSES:
        raise ValueError("Unknown status.")
    agent_id = int(agent_id) if agent_id else None
    if agent_id and not is_admin(c, agent_id):
        raise ValueError("Choose a support agent.")
    if status == "agent_assigned" and not agent_id:
        raise ValueError("Choose the agent to assign.")
    c.execute("UPDATE support_tickets SET status=?, agent_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (status, agent_id, t["id"]))
    audit(c, admin_id, "ticket", t["id"], status)
    notify(c, t["user_id"], f"{code(t)} is now {status.replace('_', ' ')}.")
    return {"updated": True}

# ---------- images ----------
def attach(user_id, data, ticket_id=None, battery_id=None):
    try:
        raw = base64.b64decode(str(data).split(",")[-1], validate=True)
    except ValueError:
        raise ValueError("Invalid image.")
    mime = "image/png" if raw.startswith(b"\x89PNG") else "image/jpeg" if raw.startswith(b"\xff\xd8\xff") else None
    if not mime or len(raw) > 2_000_000:
        raise ValueError("Upload a JPG or PNG image under 2 MB.")
    c = connect()
    if ticket_id:
        ticket_row(c, user_id, ticket_id)
    elif not one(c, "SELECT 1 FROM community_batteries WHERE id=? AND user_id=?", battery_id, user_id):
        raise ValueError("Battery not found.")
    if one(c, "SELECT COUNT(*) n FROM attachments WHERE owner_id=?", user_id)["n"] >= 20:
        raise ValueError("Image limit reached.")
    n = c.execute("INSERT INTO attachments(owner_id,ticket_id,battery_id,mime,data) VALUES(?,?,?,?,?)", (user_id, ticket_id, battery_id, mime, raw)).lastrowid
    return {"attachment_id": n}

def image(user_id, id):
    c = connect()
    a = one(c, "SELECT * FROM attachments WHERE id=?", id)
    if a and a["ticket_id"]:
        ticket_row(c, user_id, a["ticket_id"])          # owner or support only
    if not a:
        raise ValueError("Image not found.")
    return a["data"], a["mime"]

# ---------- community batteries ----------
def offerable(c, b, v, requester_id):
    return (b["user_id"] != requester_id and b["available"] == 1 and b["verification"] == "verified" and b["charge_percent"] >= 20
            and v["swap_voltage"] and b["vehicle_type"] == v["type"] and abs(b["voltage"] - v["swap_voltage"]) < 0.5
            and not one(c, f"SELECT 1 FROM emergency_requests WHERE battery_id=? AND (status IN ('confirmed','handed_over') OR (status='accepted' AND expires_at>?))", b["id"], time.time()))

def search(user_id, data):
    c = connect()
    v = vehicle(c, data.get("vehicle_number"))
    if not v["swap_voltage"]:
        return {"results": [], "note": "A community battery cannot be fitted to this vehicle. Contact official support."}
    lat, lng, pin = point(c, data)
    radius = float(data.get("radius") or 10)
    results = []
    for b in rows(c, "SELECT b.*, u.username FROM community_batteries b JOIN users u ON u.id=b.user_id"):
        if not offerable(c, b, v, user_id):
            continue
        km = distance_km(lat, lng, b["latitude"], b["longitude"]) if lat is not None and b["latitude"] is not None else None
        if (km is None and b["pin_code"] != pin) or (km is not None and km > min(radius, b["radius_km"])):
            continue
        photo = one(c, "SELECT id FROM attachments WHERE battery_id=?", b["id"])
        results.append({"id": b["id"], "provider": b["username"], "name": b["name"], "voltage": b["voltage"], "capacity_wh": b["capacity_wh"],
                        "condition": b["condition"], "charge_percent": b["charge_percent"], "price": b["price"], "deposit": b["deposit"],
                        "handover": b["handover"], "image": photo and photo["id"], "compatible_with": v["vehicle_number"],
                        # privacy: rounded distance and an area about 1 km wide, never the address or phone
                        "distance_km": None if km is None else max(0.5, round(km * 2) / 2),
                        "area": None if b["latitude"] is None else [round(b["latitude"], 2), round(b["longitude"], 2)]})
    results.sort(key=lambda r: (r["distance_km"] is None, r["distance_km"] or 0))
    return {"results": results, "from": None if lat is None else [lat, lng]}

def number(value, low, high, label):
    try:
        n = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Enter {label}.")
    if not low <= n <= high:
        raise ValueError(f"{label.capitalize()} must be between {low} and {high}.")
    return n

def save_battery(user_id, data):
    c = connect()
    if data.get("safe") not in (True, "on", "1"):
        raise ValueError("Confirm that the battery is safe, compatible and yours to lend.")
    name = str(data.get("name", "")).strip()
    if not 3 <= len(name) <= 80:
        raise ValueError("Enter the battery model.")
    if data.get("condition") not in ("good", "fair"):
        raise ValueError("Only batteries in good or fair condition can be offered.")
    if data.get("vehicle_type") != "scooter":
        raise ValueError("Community exchange is limited to scooter batteries.")
    if data.get("handover") not in ("pickup", "delivery", "pickup or delivery"):
        raise ValueError("Choose pickup or delivery.")
    lat, lng, pin = point(c, data)
    if lat is None:
        raise ValueError("Use your current location, because that PIN code has no known position.")
    values = {"name": name, "voltage": number(data.get("voltage"), 24, 96, "voltage"), "capacity_wh": number(data.get("capacity_wh"), 100, 10000, "capacity in Wh"),
              "vehicle_type": "scooter", "condition": data["condition"], "charge_percent": int(number(data.get("charge_percent"), 0, 100, "charge percent")),
              "price": number(data.get("price"), 1, 5000, "price"), "deposit": number(data.get("deposit") or 0, 0, 20000, "deposit"),
              "handover": data["handover"], "radius_km": number(data.get("radius_km"), 1, 20, "service radius"),
              "latitude": round(lat, 3), "longitude": round(lng, 3), "pin_code": pin}
    if data.get("id"):
        old = one(c, "SELECT * FROM community_batteries WHERE id=? AND user_id=?", data["id"], user_id)
        if not old:
            raise ValueError("Battery not found.")
        if one(c, f"SELECT 1 FROM emergency_requests WHERE battery_id=? AND status IN {HELD}", old["id"]):
            raise ValueError("Finish the active rental before editing.")
        changed = any(old[k] != values[k] for k in ("name", "voltage", "capacity_wh", "condition"))
        values["verification"] = "pending" if changed or old["verification"] == "rejected" else old["verification"]
        c.execute(f"UPDATE community_batteries SET {','.join(k + '=?' for k in values)}, updated_at=CURRENT_TIMESTAMP WHERE id=?", (*values.values(), old["id"]))
        n = old["id"]
    else:
        values.update(user_id=user_id, available=1, verification="pending")
        n = c.execute(f"INSERT INTO community_batteries({','.join(values)}) VALUES({','.join('?' * len(values))})", tuple(values.values())).lastrowid
    audit(c, user_id, "battery", n, "saved")
    return {"battery_id": n}

def set_available(user_id, id, available):
    c = connect()
    if not c.execute("UPDATE community_batteries SET available=? WHERE id=? AND user_id=?", (int(bool(available)), id, user_id)).rowcount:
        raise ValueError("Battery not found.")
    return {"available": bool(available)}

def verify(admin_id, id, status):
    if status not in ("verified", "rejected", "suspended"):
        raise ValueError("Unknown verification status.")
    c = connect()
    b = one(c, "SELECT * FROM community_batteries WHERE id=?", id)
    if not b:
        raise ValueError("Battery not found.")
    c.execute("UPDATE community_batteries SET verification=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (status, b["id"]))
    audit(c, admin_id, "battery", b["id"], status)
    notify(c, b["user_id"], f"Your battery {b['name']} is {status}.")
    return {"verification": status}

# ---------- requests and reservations ----------
def expire(c):
    c.execute("UPDATE emergency_requests SET status='expired' WHERE status IN ('requested','accepted') AND expires_at<?", (time.time(),))

def present(c, r, user_id, admin=False):
    """What one side may see. Phones and the exact location appear only after the customer confirms."""
    b = one(c, "SELECT b.name, b.handover options, b.user_id, u.username provider, u.phone provider_phone FROM community_batteries b JOIN users u ON u.id=b.user_id WHERE b.id=?", r["battery_id"])
    u = one(c, "SELECT username, phone FROM users WHERE id=?", r["requester_id"])
    role = "customer" if r["requester_id"] == user_id else "provider" if b["user_id"] == user_id else "admin"
    shared = admin or r["status"] in ("confirmed", "handed_over")
    out = {**r, "battery": b["name"], "options": b["options"], "provider": b["provider"], "customer": u["username"], "role": role,
           "vehicle_number": one(c, "SELECT vehicle_number FROM vehicles WHERE id=?", r["vehicle_id"])["vehicle_number"],
           "provider_phone": b["provider_phone"] if shared else None, "customer_phone": u["phone"] if shared else None}
    if not shared and role != "customer" and r["latitude"] is not None:
        out["latitude"], out["longitude"] = round(r["latitude"], 2), round(r["longitude"], 2)
    return out

def requests(user_id, everyone=False):
    c = connect()
    expire(c)
    sql = "SELECT r.* FROM emergency_requests r JOIN community_batteries b ON b.id=r.battery_id"
    found = rows(c, sql + " ORDER BY r.id DESC") if everyone else rows(c, sql + " WHERE r.requester_id=? OR b.user_id=? ORDER BY r.id DESC", user_id, user_id)
    return {"requests": [present(c, r, user_id, everyone) for r in found]}

def act(user_id, id, action, data=None):
    """Move a request forward. Each action is allowed to one side, in one state."""
    data = data or {}
    c = connect()
    c.execute("BEGIN IMMEDIATE")
    try:
        expire(c)
        r = one(c, "SELECT r.*, b.user_id provider_id, b.handover options, b.available, b.verification FROM emergency_requests r JOIN community_batteries b ON b.id=r.battery_id WHERE r.id=?", id)
        if not r or user_id not in (r["requester_id"], r["provider_id"]):
            raise ValueError("Request not found.")
        provider = user_id == r["provider_id"]
        other = r["requester_id"] if provider else r["provider_id"]
        status, change = r["status"], {}

        def need(ok):
            if not ok:
                raise ValueError("That step is not possible now. Refresh to see the latest status.")
        if action == "accept":
            need(provider and status == "requested" and r["available"] and r["verification"] == "verified")
            handover = data.get("handover")
            need(handover in ("pickup", "delivery") and handover in r["options"])
            change = {"status": "accepted", "handover": handover, "price": number(data.get("price") or r["price"], 1, 5000, "price"),
                      "eta_minutes": int(number(data.get("eta_minutes"), 1, 240, "minutes to hand over")), "expires_at": time.time() + 1800}
        elif action == "reject":
            need(provider and status == "requested")
            change = {"status": "rejected"}
        elif action == "confirm":
            need(not provider and status == "accepted" and r["verification"] == "verified")
            need(float(data.get("price", -1)) == r["price"])     # the customer agrees to this exact price
            change = {"status": "confirmed", "reservation_code": f"EBR-{r['created_at'][:4]}-{r['id']:04d}"}
        elif action == "cancel":
            need(status in ("requested", "accepted", "confirmed") and not r["provider_handed"] and not r["customer_received"])
            change = {"status": "cancelled"}
        elif action in ("handed", "received"):
            need(status == "confirmed" and provider == (action == "handed"))
            change = {"provider_handed" if provider else "customer_received": 1}
            if r["customer_received" if provider else "provider_handed"]:
                change["status"] = "handed_over"
        elif action == "returned":
            need(not provider and status == "handed_over")
            change = {"customer_returned": 1}
        elif action == "return_received":
            need(provider and status == "handed_over" and r["customer_returned"])
            change = {"status": "completed"}
        elif action == "paid":
            need(provider and status in ("handed_over", "completed"))
            change = {"paid": 1}
        elif action == "feedback":
            need(not provider and status == "completed")
            change = {"rating": int(number(data.get("rating"), 1, 5, "rating")), "feedback": str(data.get("feedback", ""))[:500]}
        elif action == "dispute":
            text = str(data.get("text", "")).strip()
            need(status in ("confirmed", "handed_over", "completed") and len(text) >= 5)
            change = {"dispute": text[:500], "resolution": ""}
        else:
            raise ValueError("Unknown action.")
        try:
            c.execute(f"UPDATE emergency_requests SET {','.join(k + '=?' for k in change)}, updated_at=CURRENT_TIMESTAMP WHERE id=?", (*change.values(), r["id"]))
        except sqlite3.IntegrityError:
            raise ValueError("This battery has just been taken by another request.")
        audit(c, user_id, "request", r["id"], action)
        notify(c, other, f"Battery request REQ-{r['id']}: {action.replace('_', ' ')}.")
        c.execute("COMMIT")
        return {"status": change.get("status", status), "reservation_code": change.get("reservation_code")}
    finally:
        if c.in_transaction:
            c.execute("ROLLBACK")
        c.close()

def resolve_dispute(admin_id, id, resolution):
    c = connect()
    text = str(resolution).strip()
    if len(text) < 3 or not c.execute("UPDATE emergency_requests SET resolution=? WHERE id=? AND dispute!=''", (text, id)).rowcount:
        raise ValueError("Enter a resolution for a disputed request.")
    audit(c, admin_id, "request", id, "dispute resolved")
    return {"resolved": True}

# ---------- overview ----------
def mine(user_id):
    c = connect()
    batteries = rows(c, "SELECT * FROM community_batteries WHERE user_id=? ORDER BY id DESC", user_id)
    return {"batteries": batteries, "phone": os.getenv("SUPPORT_PHONE", ""), "safety": SAFETY, "categories": CATEGORIES,
            "vehicles": rows(c, "SELECT vehicle_number, name, type FROM vehicles ORDER BY vehicle_number"),
            "profile": one(c, "SELECT username, phone, pin_code FROM users WHERE id=?", user_id)}

def notifications(user_id):
    return {"items": rows(connect(), "SELECT id, body, created_at FROM notifications WHERE user_id=? AND seen=0 ORDER BY id DESC LIMIT 20", user_id)}

def read_notifications(user_id):
    connect().execute("UPDATE notifications SET seen=1 WHERE user_id=?", (user_id,))
    return {}

def overview(admin_id, filter=None):
    c = connect()
    return {**tickets(admin_id, filter or None, everyone=True), **requests(admin_id, everyone=True),
            "batteries": rows(c, "SELECT b.*, u.username FROM community_batteries b JOIN users u ON u.id=b.user_id ORDER BY b.verification='pending' DESC, b.id DESC"),
            "agents": rows(c, "SELECT id, username FROM users WHERE role='admin'"), "statuses": STATUSES,
            "audit": rows(c, "SELECT a.created_at, u.username, a.entity, a.entity_id, a.action FROM audit_log a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 30")}
