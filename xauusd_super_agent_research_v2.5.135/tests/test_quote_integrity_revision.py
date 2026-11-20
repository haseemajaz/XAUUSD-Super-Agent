"""Synthetic live publication and observed-tick quote boundary tests."""
import tempfile,time,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
import database as db
from live_publication import safe_live_view
from research_geometry import midpoint

class QuotePublicationTests(unittest.TestCase):
    def view(self,**kwargs):
        now=time.time();raw={'connected':True,'last_scan_epoch':now,'last_quote_epoch':now,'account_identity_sha256':'a'*64,'symbol':'XAUUSD','scan_count':1,'bid':99.,'price':100.,'ask':101.,'spread':2.};raw.update(kwargs)
        return safe_live_view(raw,scan_interval=8,as_of=now)
    def test_valid_normal_tiny_zero_and_large_quotes(self):
        for bid,ask in [(99.,101.),(1e-12,2e-12),(100.,100.),(1e308,1.1e308)]:
            with self.subTest(bid=bid,ask=ask):self.assertTrue(self.view(bid=bid,ask=ask,price=midpoint(bid,ask),spread=ask-bid)['ready'])
    def test_tiny_absolute_floor_no_longer_masks_contradictions(self):
        for data in [dict(bid=1e-12,ask=2e-12,price=1e-10,spread=0),dict(bid=1e-12,ask=2e-12,price=1e-12,spread=1e-12),dict(bid=1e-12,ask=2e-12,price=1.5e-12,spread=0),dict(bid=1e-12,ask=2e-12,price=1.5e-12,spread=5e-13),dict(bid=1e-12,ask=1e-12,price=1e-12,spread=1e-12)]:
            with self.subTest(data=data):
                v=self.view(**data);self.assertFalse(v['ready']);self.assertEqual(v['price'],0);self.assertIsNone(v['publication'])
    def test_realistic_decimal_spread_tolerates_float_subtraction_noise(self):
        self.assertTrue(self.view(bid=100.,ask=100.002468,price=100.001234,spread=.002468)['ready'])
    def test_reject_outside_bounds_even_when_old_midpoint_tolerance_would_accept(self):
        self.assertFalse(self.view(bid=1e-12,ask=2e-12,price=2.00001e-12,spread=1e-12)['ready'])

class ObservedTickTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);root=Path(t.name)
        for name,val in [('DB_PATH',root/'scanner.db'),('DATA_DIR',root)]:
            p=patch.object(db,name,val);p.start();self.addCleanup(p.stop)
        db.init_db()
    def count(self):
        with db._read_connection() as c:return c.execute('select count(*) from price_ticks').fetchone()[0]
    def test_invalid_tiny_observation_never_persists(self):
        n=self.count()
        with self.assertRaises(ValueError):db.save_tick(1e-10,1e-12,2e-12,observed_at=datetime.now(timezone.utc))
        self.assertEqual(self.count(),n)
    def test_valid_tiny_observation_and_receipt_only_policy(self):
        self.assertIsNotNone(db.save_tick(1.5e-12,1e-12,2e-12,observed_at=datetime.now(timezone.utc)))
        self.assertIsNotNone(db.save_tick(1e-10,1e-12,2e-12))

class QuoteRouteTests(unittest.TestCase):
    def test_actual_state_and_terminal_routes_fail_closed_and_recover(self):
        import server
        now=time.time();raw={'connected':True,'last_scan_epoch':now,'last_quote_epoch':now,'account_identity_sha256':'a'*64,'symbol':'XAUUSD','scan_count':1,'publication_id':'b'*32,'bid':1e-12,'price':1e-10,'ask':2e-12,'spread':0.}
        with patch.object(server,'state',raw):
            client=server.app.test_client()
            for route in ('/api/state','/api/terminal/snapshot'):
                r=client.get(route,headers={'Host':'localhost:5000'});self.assertEqual(r.status_code,200);self.assertFalse(r.json['ready']);self.assertIsNone(r.json['publication']);self.assertFalse(r.json['execution_enabled'])
            raw.update(price=1.5e-12,spread=1e-12)
            for route in ('/api/state','/api/terminal/snapshot'):
                r=client.get(route,headers={'Host':'localhost:5000'});self.assertEqual(r.status_code,200);self.assertTrue(r.json['ready']);self.assertEqual(r.json['price'],1.5e-12);self.assertFalse(r.json['execution_enabled'])
