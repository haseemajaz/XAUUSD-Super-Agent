import os
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app_paths import PROJECT_ROOT, atomic_write_json, data_path
from http_safety import remote_write_allowed, same_origin


class ServerHardeningTests(unittest.TestCase):
    def test_project_paths_are_independent_of_working_directory(self):
        old = Path.cwd()
        try:
            os.chdir(Path.home())
            self.assertEqual(PROJECT_ROOT, ROOT)
            self.assertEqual(data_path("example.json"), ROOT / "data" / "example.json")
        finally:
            os.chdir(old)

    def test_atomic_json_never_leaves_temporary_file(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "packet.json"
            atomic_write_json(target, {"ready": True})
            self.assertEqual(
                target.read_text(encoding="utf-8"), '{\n  "ready": true\n}'
            )
            self.assertFalse(Path(str(target) + ".tmp").exists())

    def test_cross_origin_detection_is_exact(self):
        self.assertTrue(same_origin("localhost:5000", None))
        self.assertTrue(same_origin("localhost:5000", "http://localhost:5000"))
        self.assertFalse(
            same_origin("localhost:5000", "https://malicious.example")
        )
        self.assertFalse(
            same_origin("localhost:5000", "http://localhost:5000.evil.test")
        )

    def test_remote_writes_require_token_but_loopback_does_not(self):
        self.assertTrue(remote_write_allowed("127.0.0.1", "", ""))
        self.assertFalse(remote_write_allowed("192.168.1.5", "", ""))
        self.assertFalse(remote_write_allowed("192.168.1.5", "secret", "bad"))
        self.assertTrue(remote_write_allowed("192.168.1.5", "secret", "secret"))

    def test_server_source_has_confirmation_and_bounded_query_limit(self):
        source = (ROOT / "server.py").read_text(encoding="utf-8")
        self.assertIn('payload.get("confirm") != "CLEAR"', source)
        self.assertIn("max(1, min(1000", source)
        self.assertIn('"version": VERSION', source)
        self.assertNotIn('Access-Control-Allow-Origin"]  = "*"', source)


if __name__ == "__main__":
    unittest.main()