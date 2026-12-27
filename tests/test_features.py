"""12-hour time, nearby search, chat reset and the map migration."""
import os, sqlite3, tempfile, unittest
from datetime import datetime, timedelta

from app import admin, agents, db, services as s
from app.nearby import nearby

DAY = (datetime.now(s.IST) + timedelta(days=5)).strftime("%Y-%m-%d")

class Base(unittest.TestCase):
    def setUp(self):
        os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
        db.init()

class Time(Base):
    def test_conversion_both_ways(self):
        for shown, stored in (("12:00 AM", "00:00"), ("01:00 AM", "01:00"), ("11:59 AM", "11:59"), ("12:00 PM", "12:00"),
                              ("01:00 PM", "13:00"), ("05:30 PM", "17:30"), ("11:00 PM", "23:00")):
            self.assertEqual(s.to24(shown), stored)
            self.assertEqual(s.to12(stored), shown)

    def test_summary_validation_and_storage(self):
        p = s.prepare(1, "vehicle", {"item_id": 1, "date": DAY, "start": "12:00 PM", "end": "01:30 PM"})
        self.assertIn("12:00 PM to 01:30 PM IST", p["summary"])
        s.confirm(1, p["pending_id"])
        self.assertEqual(s.my_records(1)["vehicle_bookings"][0]["start_time"], "12:00")
        for bad in (("05:00 PM", "04:00 PM"), ("12:00 AM", "09:00 AM")):
            with self.assertRaises(ValueError):
                s.check_slot(DAY, *bad)
        self.assertEqual(agents.twelve_hour("Free 17:00 to 18:00."), "Free 05:00 PM to 06:00 PM.")

class Nearby(Base):
    def test_distance_order_radius_filter_and_pin(self):
        found = nearby(latitude=10.9956, longitude=76.9612, radius=10)["places"]
        self.assertEqual(found[0]["kind"], "station")
        self.assertEqual([p["distance_km"] for p in found], sorted(p["distance_km"] for p in found))
        self.assertEqual(len([v for v in found[0]["vehicles"]]), 2)  # the maintenance scooter is hidden
        self.assertEqual({p["kind"] for p in nearby(latitude=10.9956, longitude=76.9612, category="batteries")["places"]}, {"provider"})
        self.assertEqual(nearby(latitude=28.6, longitude=77.2)["places"], [])
        self.assertEqual({p["pin_code"] for p in nearby(pin_code="641002")["places"]}, {"641002"})
        self.assertIn("error", nearby(pin_code="600001"))
        with self.assertRaises(ValueError):
            nearby(latitude=200, longitude=0)

    def test_admin_coordinates_are_validated(self):
        base = {"vehicle_number": "TN38-EV-0100", "name": "N", "type": "car", "pin_code": "641001", "status": "available"}
        with self.assertRaises(ValueError):
            admin.save("vehicles", {**base, "latitude": "99", "longitude": "0"})
        admin.save("vehicles", {**base, "latitude": "", "longitude": ""})

class Upgrade(unittest.TestCase):
    def test_old_database_gains_map_columns_and_keeps_rows(self):
        path = os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "old.db")
        c = sqlite3.connect(path)
        c.executescript("""CREATE TABLE vehicles(id INTEGER PRIMARY KEY, vehicle_number TEXT);
            CREATE TABLE battery_providers(id INTEGER PRIMARY KEY, name TEXT);
            INSERT INTO vehicles VALUES(1,'TN38-EV-0007'); INSERT INTO vehicles VALUES(2,'MY-OWN');""")
        c.close()
        db.init()
        rows = db.connect().execute("SELECT vehicle_number, latitude FROM vehicles ORDER BY id").fetchall()
        self.assertEqual([tuple(r) for r in rows], [("TN38-EV-0007", 10.9956), ("MY-OWN", None)])

class Reset(Base):
    def test_new_chat_drops_unconfirmed_action(self):
        s.prepare(1, "vehicle", {"item_id": 1, "date": DAY, "start": "10:00", "end": "11:00"})
        agents.reset_chat(1)
        self.assertIsNone(s.latest_pending(1))

class Trends(Base):
    def test_counts_fall_in_the_right_bar(self):
        from datetime import date
        s.confirm(1, s.prepare(1, "vehicle", {"item_id": 1, "date": DAY, "start": "10:00", "end": "11:00"})["pending_id"])
        day = date.fromisoformat(DAY)
        for period, bars in (("weekly", 8), ("monthly", 12), ("yearly", 5)):
            out = admin.trends(period, today=day)
            self.assertEqual(len(out["labels"]), bars)
            vehicles = out["series"][0]
            self.assertGreaterEqual(vehicles["counts"][{"weekly": 5, "monthly": 8, "yearly": 3}[period]], 1)
        with self.assertRaises(ValueError):
            admin.trends("daily")
