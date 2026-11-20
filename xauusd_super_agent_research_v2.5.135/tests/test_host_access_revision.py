"""Read and write host boundaries, including real Flask routing."""
import os
import unittest
from unittest.mock import patch
from http_safety import allowed_request_host
import server


class HostPredicateTests(unittest.TestCase):
    def test_local_hosts(self):
        for host in ('localhost:5000', 'LOCALHOST:5000', '127.0.0.1:5000', '[::1]:5000', '127.0.0.2:5000'):
            with self.subTest(host=host):
                self.assertTrue(allowed_request_host(host))

    def test_invalid_and_rebinding_hosts_are_denied(self):
        for host in ('evil.test:5000', 'localhost.evil.test:5000', '', 'localhost:', 'localhost:99999', 'localhost:5000/path', 'user@localhost:5000', '[::1', None):
            with self.subTest(host=host):
                self.assertFalse(allowed_request_host(host))

    def test_exact_authority_only(self):
        allow = ' dashboard.example:5000, [2001:db8::1]:5000, *.example:5000 '
        self.assertTrue(allowed_request_host('DASHBOARD.EXAMPLE:5000', allow))
        self.assertTrue(allowed_request_host('[2001:db8::1]:5000', allow))
        for host in ('dashboard.example', 'dashboard.example:5001', 'dashboard.example.evil:5000', 'sub.example:5000'):
            with self.subTest(host=host):
                self.assertFalse(allowed_request_host(host, allow))
        self.assertFalse(allowed_request_host('dashboard.example:5000', None))


class ActualFlaskBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()
        self.env = patch.dict(os.environ, {'XAUUSD_ALLOWED_HOSTS':'', 'XAUUSD_API_TOKEN':''})
        self.env.start(); self.addCleanup(self.env.stop)

    def request(self, path, host='attacker.example:5000', method='GET', **kwargs):
        return self.client.open(path, method=method, headers={'Host':host}, environ_overrides={'REMOTE_ADDR':'127.0.0.1'}, **kwargs)

    def test_read_api_and_pages_denied_before_handlers(self):
        with patch.object(server, '_live_view', side_effect=AssertionError('must not execute')):
            for route in ('/api/state', '/api/db/export/snapshot', '/api/ping'):
                with self.subTest(route=route):
                    r=self.request(route); self.assertEqual(r.status_code,403); self.assertEqual(r.get_json()['error'],'Request host is not allowed')
                    self.assertEqual(r.headers['Cache-Control'],'no-store')
            r=self.request('/');self.assertEqual(r.status_code,403)
            self.assertIn(b'Dashboard address not allowed',r.data)
            self.assertNotIn(b'attacker.example',r.data)

    def test_loopback_pages_and_api_remain_usable(self):
        self.assertEqual(self.request('/api/ping','localhost:5000').status_code,200)
        self.assertEqual(self.request('/','127.0.0.1:5000').status_code,200)

    def test_custom_host_opt_in_does_not_disable_write_protection(self):
        with patch.dict(os.environ, {'XAUUSD_ALLOWED_HOSTS':'studio.example:5000','XAUUSD_API_TOKEN':'secret'}):
            self.assertEqual(self.request('/api/ping','studio.example:5000').status_code,200)
            self.assertEqual(self.request('/api/db/clear','studio.example:5000',method='POST',json={'confirm':'CLEAR'}).status_code,403)
            self.assertEqual(self.request('/api/ping','studio.example:5001').status_code,403)

    def test_forwarded_host_cannot_override_real_host(self):
        r=self.client.get('/api/ping',headers={'Host':'evil.test:5000','X-Forwarded-Host':'localhost:5000'})
        self.assertEqual(r.status_code,403)

    def test_all_methods_and_static_are_protected(self):
        for method,path in [('HEAD','/'),('OPTIONS','/api/state'),('POST','/api/db/clear'),('GET','/static/nonexistent.js')]:
            with self.subTest(method=method,path=path):self.assertEqual(self.request(path,method=method).status_code,403)

if __name__ == '__main__': unittest.main()
