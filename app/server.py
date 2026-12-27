"""Web server and API using only the standard library. Run: python -m app.server"""
import json, secrets, sqlite3, time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlparse
from . import accounts, admin, agents, db, emergency as em, nearby, services as s

SESSIONS = {}  # session id: (user id, expiry)
STATIC = Path(__file__).parent.parent / "static"
FILES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
         "/app.js": ("app.js", "text/javascript"), "/admin.js": ("admin.js", "text/javascript"),
         "/ui.js": ("ui.js", "text/javascript"), "/map.js": ("map.js", "text/javascript"), "/emergency.js": ("emergency.js", "text/javascript"),
         "/vendor/leaflet.js": ("vendor/leaflet.js", "text/javascript"), "/vendor/leaflet.css": ("vendor/leaflet.css", "text/css")}

class Handler(BaseHTTPRequestHandler):
    def send(self, data, code=200, kind="application/json", cookie=None):
        if isinstance(data, dict):  # every JSON reply carries ok, and error when it failed
            if "error" in data and code == 200:
                code = 422
            data = {"ok": code < 400, **data}
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if cookie is not None:
            self.send_header("Set-Cookie", f"sid={cookie}; HttpOnly; SameSite=Strict; Path=/")
        self.end_headers()
        self.wfile.write(body)

    def sid(self):
        found = SimpleCookie(self.headers.get("Cookie", "")).get("sid")
        return found.value if found else ""

    def user(self):
        uid, expires = SESSIONS.get(self.sid(), (None, 0))
        return accounts.profile(uid) if uid and expires > time.time() else None

    def guard(self, path):
        """Return the user, or send 401/403 and return None."""
        user = self.user()
        if not user:
            self.send({"error": "Please sign in."}, 401)
        elif path.startswith("/api/admin/") and user["role"] != "admin":
            self.send({"error": "Admins only."}, 403)
        else:
            return user

    def run(self, action):
        try:
            self.send(action())
        except sqlite3.Error:
            self.send({"error": agents.SAVE_FAILED}, 503)
        except OSError:
            self.send({"error": "The assistant is offline. Start Ollama and check the model name. The other pages still work."}, 503)
        except KeyError:
            self.send({"error": "Missing or unknown value."}, 400)
        except (ValueError, TypeError) as e:
            self.send({"error": str(e)}, 400)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in FILES:
            name, kind = FILES[url.path]
            return self.send((STATIC / name).read_bytes(), kind=kind)
        user = self.guard(url.path)
        if not user:
            return
        uid, q = user["id"], dict(parse_qsl(url.query))
        if url.path == "/api/emergency/image":
            try:
                data, mime = em.image(uid, q.get("id"))
                return self.send(data, kind=mime)
            except ValueError as e:
                return self.send({"error": str(e)}, 404)
        routes = {"/api/me": lambda: user, "/api/vehicles": lambda: s.search_vehicles(**q),
                  "/api/vehicle": lambda: s.get_vehicle_details(q["id"]),
                  "/api/providers": lambda: s.search_providers(**q), "/api/records": lambda: s.my_records(uid),
                  "/api/rules": lambda: s.get_rules(q.get("q", "")),
                  "/api/emergency/mine": lambda: em.mine(uid), "/api/emergency/tickets": lambda: em.tickets(uid),
                  "/api/emergency/ticket": lambda: em.ticket(uid, q["id"]), "/api/emergency/requests": lambda: em.requests(uid),
                  "/api/emergency/notifications": lambda: em.notifications(uid),
                  "/api/admin/emergency": lambda: em.overview(uid, q.get("filter")), "/api/admin/stats": admin.stats,
                  "/api/admin/trends": lambda: admin.trends(q.get("period", "weekly")),
                  "/api/admin/list": lambda: admin.listing(**q), "/api/admin/reservations": admin.reservations}
        if url.path not in routes:
            return self.send({"error": "Not found"}, 404)
        self.run(routes[url.path])

    def do_POST(self):
        if self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "JSON only"}, 415)
        try:
            length = int(self.headers.get("Content-Length", 0))
            d = json.loads(self.rfile.read(length)) if 0 < length <= (3_000_000 if self.path == "/api/emergency/attach" and self.user() else 20000) else {}
            assert isinstance(d, dict)
        except (ValueError, AssertionError):
            return self.send({"error": "Invalid request."}, 400)
        if self.path == "/api/register":
            return self.run(lambda: accounts.register(**d))
        if self.path == "/api/login":
            u = accounts.login(d.get("username", ""), d.get("password", ""))
            if not u:
                return self.send({"error": "Wrong username or password."}, 401)
            sid = secrets.token_urlsafe(32)
            SESSIONS[sid] = (u["id"], time.time() + 8 * 3600)
            agents.new_chat(u["id"])
            return self.send(accounts.profile(u["id"]), cookie=sid)
        if self.path == "/api/logout":
            SESSIONS.pop(self.sid(), None)
            return self.send({}, cookie="")
        user = self.guard(self.path)
        if not user:
            return
        uid = user["id"]
        routes = {"/api/chat": lambda: agents.chat(uid, str(d["message"])[:1000]),
                  "/api/prepare": lambda: s.prepare(uid, d["kind"], d["data"]),
                  "/api/confirm": lambda: s.confirm(uid, d["pending_id"]),
                  "/api/cancel": lambda: s.cancel(uid, d["pending_id"]),
                  "/api/profile": lambda: accounts.update_profile(uid, **d),
                  "/api/nearby": lambda: nearby.nearby(**d),  # POST keeps coordinates out of URLs and logs
                  "/api/chat/reset": lambda: agents.reset_chat(uid),
                  "/api/emergency/search": lambda: em.search(uid, d),
                  "/api/emergency/message": lambda: em.message(uid, d["ticket_id"], d["body"]),
                  "/api/emergency/cancel": lambda: em.cancel_ticket(uid, d["ticket_id"]),
                  "/api/emergency/attach": lambda: em.attach(uid, d["data"], d.get("ticket_id"), d.get("battery_id")),
                  "/api/emergency/battery": lambda: em.save_battery(uid, d),
                  "/api/emergency/available": lambda: em.set_available(uid, d["id"], d["available"]),
                  "/api/emergency/act": lambda: em.act(uid, d["id"], d["action"], d.get("data")),
                  "/api/emergency/read": lambda: em.read_notifications(uid),
                  "/api/admin/emergency/ticket": lambda: em.update_ticket(uid, d["id"], d["status"], d.get("agent_id")),
                  "/api/admin/emergency/verify": lambda: em.verify(uid, d["id"], d["status"]),
                  "/api/admin/emergency/dispute": lambda: em.resolve_dispute(uid, d["id"], d["resolution"]),
                  "/api/admin/save": lambda: admin.save(d["entity"], d["values"])}
        if self.path not in routes:
            return self.send({"error": "Not found"}, 404)
        self.run(routes[self.path])

if __name__ == "__main__":
    db.init()
    try:
        db.connect().execute("SELECT role FROM users LIMIT 1")
    except sqlite3.OperationalError:
        raise SystemExit("ev.db is from an older version. Delete ev.db and start again.")
    print("Open http://localhost:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
