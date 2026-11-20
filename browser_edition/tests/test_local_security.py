"""Loopback launcher regression tests; no external network required."""
import http.client
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class LocalServerSecurity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = subprocess.Popen([sys.executable, '-u', str(ROOT / 'serve_browser.py'), '--no-browser'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        first = cls.proc.stdout.readline().strip()
        match = re.fullmatch(r'Research dashboard: http://127\.0\.0\.1:(\d+)/', first)
        if not match:
            cls.proc.terminate()
            raise RuntimeError(first)
        cls.port = int(match.group(1))

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.communicate(timeout=5)

    def request(self, path, method='GET', host=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        conn.request(method, path, headers={'Host': host or f'127.0.0.1:{self.port}'})
        res = conn.getresponse()
        data = res.read()
        headers = dict(res.getheaders())
        status = res.status
        conn.close()
        return status, headers, data

    def test_public_assets_and_security_headers(self):
        for path in ['/', '/index.html', '/style.css', '/app.js', '/research_core.js', '/chart.umd.js']:
            status, headers, body = self.request(path)
            self.assertEqual(status, 200, path)
            self.assertTrue(body)
            self.assertEqual(headers['Cache-Control'], 'no-store')
            self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
            self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])
        status, headers, body = self.request('/app.js', method='HEAD')
        self.assertEqual(status, 200)
        self.assertEqual(body, b'')
        self.assertGreater(int(headers['Content-Length']), 0)

    def test_untrusted_hosts_and_unlisted_paths(self):
        for host in ['evil.example', 'localhost:'+str(self.port), '127.0.0.1', '127.0.0.1:1']:
            self.assertEqual(self.request('/', host=host)[0], 403)
        for path in ['/tests/core.test.cjs', '/README.md', '/serve_browser.py', '/%2e%2e/START_HERE.md', '/tests/', '/foo']:
            self.assertEqual(self.request(path)[0], 404, path)
        self.assertEqual(self.request('/', method='POST')[0], 501)

if __name__ == '__main__':
    unittest.main()
