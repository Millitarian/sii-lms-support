import unittest
from unittest.mock import patch

from backend.demo_limits import DemoLimits
from backend.desk import Desk


class PublicDemoTests(unittest.TestCase):
    def test_fixed_size_post(self):
        check = DemoLimits().check
        self.assertIsNone(check("GET", {}))
        self.assertIsNone(check("POST", {"content-length": "16384"}))
        self.assertEqual(check("POST", {"content-length": "16385"}), 413)
        self.assertEqual(check("POST", {}), 411)
        self.assertEqual(check("POST", {"transfer-encoding": "chunked"}), 411)

    @patch("backend.demo_limits.monotonic")
    def test_window_expires(self, clock):
        check = DemoLimits().check
        clock.return_value = 100
        for _ in range(600):
            self.assertIsNone(check("GET", {}))
        self.assertEqual(check("GET", {}), 429)
        clock.return_value = 160
        self.assertIsNone(check("GET", {}))

    def test_only_oldest_demo_is_recycled(self):
        desk = Desk(max_spaces=2)
        self.addCleanup(desk.db.close)
        desk.apply("old", "admin", "close", "10", 1)
        desk.apply("recent", "admin", "close", "10", 1)
        desk.list("new", "anna")
        self.assertEqual(desk.list("recent", "admin")[0]["status"], "closed")
        self.assertEqual(desk.list("old", "admin")[0]["status"], "open")

    def test_full_history_keeps_previous_messages(self):
        desk = Desk(max_spaces=1)
        self.addCleanup(desk.db.close)
        with self.assertRaises(ValueError):
            desk.apply("a", "admin", "send", "10", 1, "я" * 262144)
        self.assertEqual(desk.list("a", "admin")[0]["revision"], 1)
