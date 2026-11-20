import tempfile
import unittest
from pathlib import Path

from calibration import BinnedCalibrator


class CalibrationTests(unittest.TestCase):
    def test_empirical_probability_with_smoothing(self):
        cal = BinnedCalibrator(edges=(0, 80, 101)).fit([
            {"confidence": 85, "won": True},
            {"confidence": 90, "won": False},
        ], fitted_through="2025-01-31")
        self.assertEqual(cal.predict(85), 0.5)
        self.assertEqual(cal.fitted_through, "2025-01-31")

    def test_round_trip(self):
        cal = BinnedCalibrator().fit([
            {"confidence": 75, "won": True},
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cal.json"
            cal.save(path)
            loaded = BinnedCalibrator.load(path)
            self.assertEqual(loaded.predict(75), cal.predict(75))


if __name__ == "__main__":
    unittest.main()