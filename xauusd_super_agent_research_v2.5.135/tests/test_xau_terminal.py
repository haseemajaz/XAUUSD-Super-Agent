import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class XAUUSDStudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = ((ROOT / "xau_terminal.html").read_text(encoding="utf-8") + (ROOT / "static" / "terminal_page.js").read_text(encoding="utf-8"))
        cls.server = (ROOT / "server.py").read_text(encoding="utf-8")

    def test_terminal_covers_all_supported_timeframes_and_studies(self):
        for timeframe in ("M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1"):
            self.assertIn(f'data-tf="{timeframe}"', self.html)
        for study in (
            "EMA 20", "EMA 50", "SMA 200", "Bollinger Bands",
            "Tick-weighted day avg", "Tick volume", "RSI 14", "MACD", "ATR 14",
        ):
            self.assertIn(study, self.html)

    def test_static_dom_references_resolve(self):
        ids = set(re.findall(r"\bid=[\"']([^\"']+)", self.html))
        references = set(
            re.findall(r"getElementById\([\"']([^\"']+)", self.html)
        )
        self.assertEqual(references - ids, set())

    def test_server_exposes_compact_terminal_and_chart_routes(self):
        self.assertIn('@app.route("/terminal")', self.server)
        self.assertIn('@app.route("/api/chart/<timeframe>")', self.server)
        self.assertIn('@app.route("/api/terminal/snapshot")', self.server)
        self.assertIn('"candidates": list(radar.get("candidates") or [])[:6]', self.server)

    def test_terminal_has_no_external_runtime_dependency(self):
        import re
        sources=re.findall(r'<script[^>]*src=["\']([^"\']+)',self.html)
        self.assertEqual(sources,["/static/workspace_ui.js","/static/live_safety.js","/static/terminal_candle_csv.js","/static/terminal_study_safety.js","/static/terminal_quote_view.js","/static/terminal_page.js"])
        self.assertTrue((ROOT/"static/live_safety.js").exists())
        self.assertTrue((ROOT/"static/terminal_candle_csv.js").exists())
        self.assertIn('href="/static/workspace_ui.css"', self.html)


if __name__ == "__main__":
    unittest.main()