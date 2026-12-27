"""Accounts, roles, admin operations and the HTTP API."""
import json, os, tempfile, threading, unittest, urllib.error, urllib.request
from datetime import datetime, timedelta

from app import accounts, admin, db, server, services as s

DAY = (datetime.now(s.IST) + timedelta(days=5)).strftime("%Y-%m-%d")

class Base(unittest.TestCase):
    def setUp(self):
        os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
        db.init()

class Accounts(Base):
    def test_register_and_duplicates(self):
        args = ("newuser", "New@Example.com", "9000000100", "secret1", "secret1", "641001")
        accounts.register(*args)
        self.assertEqual(accounts.login("new@example.com", "secret1")["username"], "newuser")
        self.assertIsNone(accounts.login("newuser", "wrong"))
        for bad in (args, ("other", *args[1:]), ("x1x", "bad", *args[2:]), ("x2x", "a@b.co", "123", *args[3:])):
            with self.assertRaises(ValueError):
                accounts.register(*bad)

class Admin(Base):
    def test_rule_update_is_used_at_once(self):
        admin.save("rules", {"id": 1, "title": "Speed limit", "description": "New limit is 30 km/h.", "category": "speed", "is_active": "1"})
        self.assertIn("30 km/h", s.get_rules("speed")["rules"][0]["description"])
        admin.save("rules", {"id": 1, "title": "Speed limit", "description": "Old.", "category": "speed", "is_active": "0"})
        self.assertEqual(s.get_rules("speed")["rules"], [])

    def test_blocked_slot_hides_vehicle_and_conflicts_are_rejected(self):
        block = {"vehicle_id": "1", "booking_date": DAY, "start_time": "10:00", "end_time": "12:00", "status": "blocked"}
        admin.save("slots", block)
        self.assertNotIn(1, [v["id"] for v in s.search_vehicles("641001", DAY, "11:00", "13:00")["vehicles"]])
        with self.assertRaisesRegex(ValueError, "overlaps"):
            admin.save("slots", block)

    def test_validation_and_stock_protection(self):
        with self.assertRaisesRegex(ValueError, "already exists"):
            admin.save("vehicles", {"vehicle_number": "TN38-EV-0007", "name": "Copy", "type": "car", "pin_code": "641001", "status": "available"})
        s.confirm(1, s.prepare(1, "battery", {"item_id": 2, "date": DAY, "start": "10:00", "end": "11:00"})["pending_id"])
        with self.assertRaisesRegex(ValueError, "already reserved"):
            admin.save("batteries", {"id": 2, "provider_id": "1", "name": "GC Max", "capacity": "2500", "capacity_unit": "Wh",
                                     "voltage": "60", "price": "250", "total_units": "0", "status": "available"})

    def test_provider_outcomes(self):
        self.assertIn("error", s.search_providers("600001"))
        self.assertIn("no battery provider", s.search_providers("638001")["note"])
        self.assertEqual(s.search_providers("641001")["providers"][1]["note"], "No stock available.")

class Api(Base):
    @classmethod
    def setUpClass(cls):
        server.Handler.log_message = lambda *a: None
        cls.http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def call(self, path, body=None, cookie=""):
        req = urllib.request.Request(f"http://127.0.0.1:{self.http.server_port}{path}",
                                     None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json", "Cookie": cookie})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.load(r), r.headers.get("Set-Cookie", "").split(";")[0]
        except urllib.error.HTTPError as e:
            return e.code, json.load(e), ""

    def test_roles_privacy_and_logout(self):
        self.assertEqual(self.call("/api/records")[0], 401)
        customer = self.call("/api/login", {"username": "asha", "password": "demo123"})[2]
        boss = self.call("/api/login", {"username": "admin", "password": "admin123"})[2]
        self.assertEqual(self.call("/api/admin/stats", cookie=customer)[0], 403)
        self.assertEqual(self.call("/api/admin/save", {"entity": "rules", "values": {}}, customer)[0], 403)
        self.assertEqual(self.call("/api/admin/stats", cookie=boss)[0], 200)
        self.assertEqual(self.call("/api/records", cookie=customer)[1]["complaints"], [])  # meena's stay private
        self.call("/api/logout", {}, customer)
        self.assertEqual(self.call("/api/me", cookie=customer)[0], 401)
