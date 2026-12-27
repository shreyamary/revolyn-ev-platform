import sqlite3
from unittest import mock
import os, tempfile, threading, unittest
from datetime import datetime, timedelta
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
from app import agents, db, services as s

DAY = (datetime.now(s.IST) + timedelta(days=1)).strftime("%Y-%m-%d")
SLOT = {"item_id": 1, "date": DAY, "start": "17:00", "end": "18:00"}
call = lambda name, **a: {"role": "assistant", "tool_calls": [{"function": {"name": name, "arguments": a}}]}

class Core(unittest.TestCase):
    def setUp(self):
        # A new file per test: Windows cannot delete a database that is still open.
        os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
        db.init()

    def test_competing_and_repeat(self):
        ids = [(u, s.prepare(u, "vehicle", SLOT)["pending_id"]) for u in (1, 2)]
        out = []
        def go(u, p):
            try: out.append((u, p, s.confirm(u, p)["id"]))
            except ValueError: pass
        threads = [threading.Thread(target=go, args=i) for i in ids]
        [t.start() for t in threads]; [t.join() for t in threads]
        self.assertEqual(len(out), 1)
        u, p, booking = out[0]
        self.assertEqual(s.confirm(u, p)["id"], booking)

    def test_decline_privacy_and_same_turn(self):
        data = {"vehicle_number": "TN38-EV-0007", "phone": "9000000001", "pin_code": "641001", "description": "Brake is loose"}
        p = s.prepare(1, "complaint", data, turn=1)["pending_id"]
        with self.assertRaises(ValueError): s.confirm(1, p, turn=1)
        with self.assertRaises(ValueError): s.confirm(2, p)
        s.cancel(1, p)
        self.assertEqual(s.my_records(1)["complaints"], [])
        p = s.prepare(1, "complaint", data)["pending_id"]
        self.assertTrue(s.confirm(1, p)["id"].startswith("CP-"))

    def test_stock_and_pins(self):
        self.assertIn("error", s.search_providers("600001"))
        self.assertEqual(s.search_providers("641001")["providers"][1]["batteries"], [])
        p = s.prepare(1, "battery", {**SLOT, "item_id": 2})["pending_id"]
        s.confirm(1, p)
        with self.assertRaises(ValueError): s.prepare(2, "battery", {**SLOT, "item_id": 2})

    def test_agent_routing_and_confirm(self):
        script = iter([call("route", agent="vehicle"), call("prepare_vehicle", **SLOT), {"content": "Confirm?"}])
        fake = lambda messages, tools: next(script)
        agents.chat(1, "book it in 641001 tomorrow 5 to 6 pm", fake)
        self.assertEqual(s.my_records(1)["vehicle_bookings"], [])
        agents.chat(1, "yes", fake)
        self.assertEqual(len(s.my_records(1)["vehicle_bookings"]), 1)
        self.assertIn("already confirmed", agents.chat(1, "yes", fake)["reply"])
        self.assertEqual(len(s.my_records(1)["vehicle_bookings"]), 1)

    def test_yes_after_another_message_does_not_save(self):
        script = iter([call("route", agent="vehicle"), call("prepare_vehicle", **SLOT), {"content": "Confirm?"},
                       {"content": "Hello"}, {"content": "What do you mean?"}])
        fake = lambda messages, tools: next(script)
        agents.chat(1, "book it in 641001 tomorrow 5 to 6 pm", fake)
        agents.chat(1, "hmm, wait", fake)
        agents.chat(1, "yes", fake)
        self.assertEqual(s.my_records(1)["vehicle_bookings"], [])

    def test_asks_for_missing_time(self):
        script = iter([call("route", agent="vehicle"), call("search_vehicles", pin_code="641001", date=DAY, start="08:00", end="20:00")])
        out = agents.chat(1, "I need a scooter in 641001 on 12 January 2027", lambda m, t: next(script))
        self.assertIn("What time", out["reply"])
        for text in ("5 to 6 in the evening", "17:00", "at 5pm", "between 5 and 6"):
            self.assertTrue(agents.gave_time([{"role": "user", "content": text}]), text)
        self.assertFalse(agents.gave_time([{"role": "user", "content": "641001 on 2027-01-12"}]))

    def test_rejects_past_and_invalid_times(self):
        for bad in (("2020-01-01", "10:00", "11:00"), (DAY, "11:00", "10:00"), (DAY, "07:00", "09:00")):
            with self.assertRaises(ValueError):
                s.check_slot(*bad)

    def test_summary_status_alternatives_and_save_failure(self):
        battery = s.prepare(1, "battery", {**SLOT, "item_id": 1})["summary"]
        self.assertIn("12 Sample Road, PIN 641001", battery)
        s.confirm(1, s.prepare(1, "vehicle", SLOT)["pending_id"])
        with self.assertRaisesRegex(ValueError, "Metro Car"):
            s.prepare(2, "vehicle", SLOT)
        data = {"vehicle_number": "TN38-EV-0007", "phone": "9000000001", "pin_code": "641001", "description": "Brake is loose"}
        s.prepare(1, "complaint", data, turn=1)
        self.assertIn("Status: open", agents.confirm_reply(1, 2))
        s.prepare(1, "complaint", data, turn=3)
        with mock.patch.object(s, "confirm", side_effect=sqlite3.OperationalError("locked")):
            self.assertIn("Check My records", agents.confirm_reply(1, 4))

    def test_old_details_are_not_reused(self):
        agents.save_turn(s.connect(), 1, "scooter in 641001 tomorrow 5 to 6 pm", "ok")
        agents.new_chat(1)
        script = iter([call("route", agent="vehicle"), call("search_vehicles", **{k: v for k, v in SLOT.items() if k != "item_id"}, pin_code="641001")])
        out = agents.chat(1, "I need a scooty", lambda m, t: next(script))
        self.assertEqual(out["fields"], ["pin", "date", "time"])

    def test_missing_details_return_input_fields(self):
        script = iter([call("route", agent="battery"), {"content": "I need your **PIN code**. Where are you?"}])
        out = agents.chat(1, "i need battery", lambda m, t: next(script))
        self.assertEqual(out["fields"], ["pin", "date", "time"])
        self.assertNotIn("**", out["reply"])

