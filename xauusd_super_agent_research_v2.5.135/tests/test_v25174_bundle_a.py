"""v2.5.174 Bundle A — dependency refresh (audit L1).

flask-cors 6.1.0 fixes CVE-2026-160572 (whole-origin regex matching):
regex origins now require a full match against the entire Origin
header instead of a prefix match, so look-alike suffix domains are
no longer accepted. This project passes operator-supplied
$XAUUSD_CORS_ORIGINS strings to CORS() in server.py:109-116, and
flask-cors compiles regex-like strings — so an operator who enables
CORS with an unanchored origin (e.g. r"https?://example\\.com") was
prefix-matched: https://example.com.evil.test was accepted as a
cross-origin caller of the research server. The default is safe
(the variable is empty, CORS stays off), hence Low, not Medium.

These tests mirror server.py's wiring (a Flask app with
CORS(origins=[...])) and prove the full-match behaviour at the
test-client level. numpy 2.6.0 is proven by the gate itself plus
the sanity checks below.
"""
import unittest
from pathlib import Path

import numpy as np
from flask import Flask
from flask_cors import CORS

import flask_cors

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / "requirements.txt"

# The unanchored regex origin from the audit: the shape an operator
# would plausibly supply for a dashboard host.
REGEX_ORIGIN = r"https?://example\.com"


def _cors_app(origins):
    app = Flask(__name__)

    @app.route("/")
    def index():
        return "ok"

    CORS(app, origins=origins, methods=["GET", "POST", "OPTIONS"])
    return app


class CorsFullMatchTests(unittest.TestCase):
    def test_exact_origin_accepted(self):
        client = _cors_app([REGEX_ORIGIN]).test_client()
        resp = client.get("/", headers={"Origin": "https://example.com"})
        self.assertEqual(
            resp.headers.get("Access-Control-Allow-Origin"),
            "https://example.com",
        )

    def test_lookalike_suffix_domain_refused(self):
        # CVE-2026-160572: 6.0.5 prefix-matched this and echoed the
        # evil origin back; 6.1.0 must refuse it (no CORS header).
        client = _cors_app([REGEX_ORIGIN]).test_client()
        for origin in (
            "https://example.com.evil.test",
            "https://example.comx",
        ):
            with self.subTest(origin=origin):
                resp = client.get("/", headers={"Origin": origin})
                self.assertIsNone(
                    resp.headers.get("Access-Control-Allow-Origin"),
                    origin,
                )

    def test_unrelated_origin_refused(self):
        client = _cors_app([REGEX_ORIGIN]).test_client()
        resp = client.get("/", headers={"Origin": "https://other.test"})
        self.assertIsNone(resp.headers.get("Access-Control-Allow-Origin"))

    def test_literal_origin_still_exact(self):
        # Plain string origins are literals, not regexes: the exact
        # origin is accepted and any suffix is still refused.
        client = _cors_app(["https://example.com"]).test_client()
        resp = client.get("/", headers={"Origin": "https://example.com"})
        self.assertEqual(
            resp.headers.get("Access-Control-Allow-Origin"),
            "https://example.com",
        )
        resp = client.get(
            "/", headers={"Origin": "https://example.com.evil.test"}
        )
        self.assertIsNone(resp.headers.get("Access-Control-Allow-Origin"))


class DependencyPinTests(unittest.TestCase):
    def test_pins_are_the_bumped_versions(self):
        req = REQUIREMENTS.read_text(encoding="utf-8")
        self.assertIn("flask-cors==6.1.0", req)
        self.assertIn("numpy==2.6.0", req)

    def test_flask_cors_is_6_1_0(self):
        self.assertEqual(flask_cors.__version__, "6.1.0")

    def test_numpy_is_2_6_0(self):
        self.assertEqual(np.__version__, "2.6.0")


class NumpySanityTests(unittest.TestCase):
    def test_basic_numeric_paths(self):
        # numpy 2.6.0 postdates pandas 3.1.2 / scipy 1.18.1, so the
        # bump is proven by the gate; these sanity checks pin the
        # numeric paths the research code leans on.
        values = np.arange(5, dtype=float)
        self.assertEqual(float(np.sum(values)), 10.0)
        self.assertTrue(bool(np.isfinite(values).all()))
        self.assertEqual(values.dtype, np.dtype("float64"))
        arr = np.array([1.0, 2.0, np.nan])
        self.assertFalse(bool(np.isfinite(arr).all()))
        self.assertEqual(int(np.count_nonzero(np.isnan(arr))), 1)


if __name__ == "__main__":
    unittest.main()
