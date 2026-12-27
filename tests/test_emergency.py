"""Emergency support and community batteries."""
import base64, os, tempfile, threading, unittest

from app import accounts, agents, db, emergency as em, services as s

PHOTO = base64.b64encode(b"\x89PNG\r\n\x1a\nxxxx").decode()
HERE = {"latitude": 10.9956, "longitude": 76.9612, "pin_code": "641001"}
BATTERY = {"name": "Spare 48V pack", "voltage": "48", "capacity_wh": "1500", "vehicle_type": "scooter", "condition": "good",
           "charge_percent": "90", "price": "200", "deposit": "500", "handover": "pickup or delivery", "radius_km": "10", "safe": True, **HERE}
ASHA, RAVI, MEENA, ADMIN = 1, 2, 3, 4
SCOOTER = {"vehicle_number": "TN38-EV-0007", **HERE}

def call(name, **args):
    return {"tool_calls": [{"function": {"name": name, "arguments": args}}]}

class Base(unittest.TestCase):
    def setUp(self):
        os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
        db.init()

    def battery(self, owner=RAVI, verified=True, **change):
        n = em.save_battery(owner, {**BATTERY, **change})["battery_id"]
        if verified:
            em.verify(ADMIN, n, "verified")
        return n

    def ask(self, user, battery):
        p = s.prepare(user, "battery_request", {"item_id": battery, **SCOOTER})
        return int(s.confirm(user, p["pending_id"])["id"].split("-")[1])

class Support(Base):
    def test_ticket_messages_ownership_and_status(self):
        p = s.prepare(ASHA, "support", {"category": "breakdown", "description": "Motor stopped", **SCOOTER})
        self.assertEqual(em.tickets(ASHA)["tickets"], [])   # nothing before confirmation
        ref = s.confirm(ASHA, p["pending_id"])["id"]
        self.assertRegex(ref, r"SUP-\d{4}-0001")
        with self.assertRaises(ValueError):
            em.ticket(RAVI, 1)
        with self.assertRaises(ValueError):
            em.message(RAVI, 1, "hello")
        em.message(ASHA, 1, "Please help")
        em.message(ADMIN, 1, "On the way")
        self.assertEqual(em.tickets(ASHA)["tickets"][0]["unread"], 1)
        self.assertEqual(len(em.ticket(ASHA, 1)["messages"]), 2)
        em.update_ticket(ADMIN, 1, "agent_assigned", ADMIN)
        self.assertEqual(em.ticket(ASHA, 1)["ticket"]["agent"], "admin")
        self.assertEqual(len(em.tickets(ADMIN, "in_progress", True)["tickets"]), 1)
        em.attach(ASHA, PHOTO, ticket_id=1)
        with self.assertRaises(ValueError):
            em.image(RAVI, 1)
        with self.assertRaisesRegex(ValueError, "JPG or PNG"):
            em.attach(ASHA, base64.b64encode(b"<script>").decode(), ticket_id=1)

class Community(Base):
    def test_only_verified_compatible_nearby_batteries_without_private_details(self):
        n = self.battery(verified=False)
        self.assertEqual(em.search(ASHA, SCOOTER)["results"], [])
        em.verify(ADMIN, n, "verified")
        found = em.search(ASHA, SCOOTER)["results"][0]
        self.assertEqual(found["provider"], "ravi")
        self.assertFalse({"phone", "latitude", "longitude"} & set(found))
        self.assertEqual(em.search(RAVI, SCOOTER)["results"], [])          # not your own
        self.assertEqual(em.search(ASHA, {**SCOOTER, "latitude": 11.3, "longitude": 77.7})["results"], [])
        self.assertIn("cannot be fitted", em.search(ASHA, {"vehicle_number": "TN38-EV-0012", **HERE})["note"])
        self.assertEqual(len(em.search(ASHA, {"vehicle_number": "TN38-EV-0007", "pin_code": "641001"})["results"]), 1)
        for bad in ({"condition": "damaged"}, {"safe": False}, {"vehicle_type": "car"}):
            with self.assertRaises(ValueError):
                em.save_battery(RAVI, {**BATTERY, **bad})

    def test_accept_confirm_exchange_return_and_privacy(self):
        r = self.ask(ASHA, self.battery())
        self.assertIsNone(em.requests(RAVI)["requests"][0]["customer_phone"])
        with self.assertRaises(ValueError):
            em.act(ASHA, r, "accept", {"handover": "pickup", "eta_minutes": 10})   # only the provider
        em.act(RAVI, r, "accept", {"handover": "delivery", "eta_minutes": 20, "price": 250})
        with self.assertRaises(ValueError):
            em.act(ASHA, r, "confirm", {"price": 200})                             # price changed
        self.assertRegex(em.act(ASHA, r, "confirm", {"price": 250})["reservation_code"], r"EBR-\d{4}-0001")
        self.assertTrue(em.requests(ASHA)["requests"][0]["provider_phone"])
        em.act(RAVI, r, "handed")
        self.assertEqual(em.act(ASHA, r, "received")["status"], "handed_over")
        with self.assertRaises(ValueError):
            em.act(ASHA, r, "cancel")
        em.act(ASHA, r, "returned")
        self.assertEqual(em.act(RAVI, r, "return_received")["status"], "completed")
        em.act(RAVI, r, "paid")
        em.act(ASHA, r, "feedback", {"rating": 5, "feedback": "Quick"})
        em.act(ASHA, r, "dispute", {"text": "Charge was low"})
        em.resolve_dispute(ADMIN, r, "Refund agreed")
        with self.assertRaises(ValueError):
            em.act(MEENA, r, "cancel")

    def test_reject_and_cancel_release_the_battery(self):
        n = self.battery()
        em.act(RAVI, self.ask(ASHA, n), "reject")
        r = self.ask(ASHA, n)
        em.act(ASHA, r, "cancel")
        self.assertEqual(len(em.search(ASHA, SCOOTER)["results"]), 1)

    def test_two_riders_cannot_hold_one_battery(self):
        n = self.battery()
        ids = [self.ask(ASHA, n), self.ask(MEENA, n)]
        outcomes = []
        def accept(r):
            try:
                em.act(RAVI, r, "accept", {"handover": "pickup", "eta_minutes": 10})
                outcomes.append("ok")
            except ValueError:
                outcomes.append("no")
        threads = [threading.Thread(target=accept, args=(r,)) for r in ids]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(outcomes), ["no", "ok"])

class Assistant(Base):
    def test_danger_gets_a_fixed_safety_answer_without_the_model(self):
        out = agents.chat(ASHA, "I had an accident and my leg is hurt", lambda m, t: self.fail("model called"))
        self.assertIn("112", out["reply"])

    def test_agent_searches_real_data_and_saves_only_after_yes(self):
        n = self.battery()
        script = iter([call("route", agent="emergency"),
                       call("prepare_battery_request", item_id=str(n), vehicle_number="TN38-EV-0007", pin_code="641001")])
        out = agents.chat(ASHA, "battery empty, request it for TN38-EV-0007 in 641001", lambda m, t: next(script, {"content": "ok"}))
        self.assertIn("Nothing is saved yet", out["reply"])
        self.assertEqual(em.requests(ASHA)["requests"], [])
        self.assertIn("REQ-1", agents.chat(ASHA, "yes", None)["reply"])
