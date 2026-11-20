import unittest
from datetime import datetime, timezone

from news_gate import NewsEvent, NewsGate


class NewsGateTests(unittest.TestCase):
    def setUp(self):
        self.event = NewsEvent(
            datetime(2025, 1, 1, 13, 30, tzinfo=timezone.utc),
            "USD", "HIGH", "CPI",
        )
        self.gate = NewsGate([self.event], minutes_before=30, minutes_after=20)

    def test_blocks_inside_window(self):
        decision = self.gate.evaluate(
            datetime(2025, 1, 1, 13, 10, tzinfo=timezone.utc)
        )
        self.assertTrue(decision.blocked)
        self.assertEqual(decision.minutes_to_event, 20)

    def test_allows_outside_window(self):
        decision = self.gate.evaluate(
            datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
        )
        self.assertFalse(decision.blocked)

    def test_negative_window_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            NewsGate([], minutes_before=-1)


if __name__ == "__main__":
    unittest.main()