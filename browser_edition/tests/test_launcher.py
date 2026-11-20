"""Smoke test the local launcher with only the Python standard library."""
import re
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen
import unittest

ROOT = Path(__file__).resolve().parents[1]

class LauncherTest(unittest.TestCase):
    def test_local_server_serves_browser_edition(self):
        process = subprocess.Popen([sys.executable, '-u', str(ROOT / 'serve_browser.py'), '--no-browser'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            line = process.stdout.readline().strip()
            match = re.fullmatch(r'Research dashboard: (http://127\.0\.0\.1:\d+/)', line)
            self.assertIsNotNone(match, line)
            with urlopen(match.group(1), timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertIn(b'XAUUSD', response.read())
        finally:
            process.terminate()
            process.communicate(timeout=5)

if __name__ == '__main__':
    unittest.main()
