"""v2.5.138 Bundle D — pay the seam.

T5b: the scan loops resolve builders through an explicit module-level
ENGINE_BUILDERS registry; ruff.toml carries no per-file ignores for
server.py/scanner.py. T10: targeted tests for server route/error
paths (page routes, ping, status payload shape, invalid inputs).
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SeamTests(unittest.TestCase):
    def test_no_per_file_ignores_for_scan_hosts(self):
        text = (ROOT / "ruff.toml").read_text(encoding="utf-8")
        self.assertNotIn('"server.py"', text)
        self.assertNotIn('"scanner.py"', text)

    def test_engine_builders_registry_is_explicit_and_complete(self):
        import importlib.util
        import sys
        from types import SimpleNamespace
        from unittest.mock import Mock, patch

        import scan_engine
        import server
        # scanner.py imports MetaTrader5 at module level; load it with
        # the stub pattern the resource-failure tests established.
        stub = SimpleNamespace(**{f"TIMEFRAME_{tf}": i for i, tf in enumerate(
            ("M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1"))})
        for attr in ("initialize", "terminal_info", "account_info", "shutdown",
                     "last_error", "symbol_select", "symbol_info_tick",
                     "copy_rates_from_pos", "copy_ticks_range"):
            setattr(stub, attr, Mock(return_value=None))
        stub.COPY_TICKS_ALL = 0
        spec = importlib.util.spec_from_file_location(
            "_bundle_d_scanner", ROOT / "scanner.py")
        scanner = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"MetaTrader5": stub}):
            spec.loader.exec_module(scanner)
        for host in (server, scanner):
            registry = host.ENGINE_BUILDERS
            self.assertIsInstance(registry, scan_engine.PacketBuilders)
            for name in scan_engine.PacketBuilders.__dataclass_fields__:
                self.assertTrue(callable(getattr(registry, name)), (name,))
        # The registry holds the real production functions.
        import candle_matrix
        self.assertIs(server.ENGINE_BUILDERS.build_candle_matrix,
                      candle_matrix.build_candle_matrix)
        self.assertIs(scanner.ENGINE_BUILDERS.build_candle_matrix,
                      candle_matrix.build_candle_matrix)

    def test_loops_resolve_registry_with_harness_fallback(self):
        for name in ("server.py", "scanner.py"):
            src = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn('globals().get("ENGINE_BUILDERS") or builders_from_globals(globals())', src)


class ServerRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def test_page_routes_serve_html(self):
        for path in ("/", "/backtest", "/radar", "/terminal"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, path)
            self.assertIn(b"<html", resp.data.lower())

    def test_ping(self):
        resp = self.client.get("/api/ping")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.get_json())

    def test_state_shape(self):
        resp = self.client.get("/api/state")
        self.assertEqual(resp.status_code, 200)
        self.assertIsInstance(resp.get_json(), dict)

    def test_system_status_shape(self):
        resp = self.client.get("/api/system/status")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertIsInstance(payload, dict)

    def test_unknown_route_is_404(self):
        self.assertEqual(self.client.get("/api/definitely-not-a-route").status_code, 404)

    def test_post_only_route_rejects_get(self):
        self.assertEqual(self.client.get("/api/db/clear").status_code, 405)

    def test_chart_rejects_unknown_timeframe(self):
        resp = self.client.get("/api/chart/NOPE")
        self.assertIn(resp.status_code, (400, 404))

    def test_position_size_validates_input(self):
        resp = self.client.get("/api/position-size")
        self.assertIn(resp.status_code, (200, 400))
        if resp.status_code == 200:
            self.assertIsInstance(resp.get_json(), dict)


if __name__ == "__main__":
    unittest.main()
