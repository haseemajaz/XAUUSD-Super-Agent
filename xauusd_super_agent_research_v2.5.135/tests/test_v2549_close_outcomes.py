"""Final gross price-mark consistency; synthetic SQLite, no broker orders."""
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from trade_ledger import TradeLedger
from trade_checker import TradeChecker
from test_v2545_transaction_quarantine import FaultConnection

class CloseOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'ledger.db';self.ledger=TradeLedger(self.path);self.addCleanup(self.ledger.close)
        p=SimpleNamespace(timeframe='M5',timestamp=datetime.now(timezone.utc),name='fixture',signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=104.)
        plan=SimpleNamespace(approved=True,reason='ok',entry=100.,stop_loss=99.,take_profit=104.,lots=.01,risk_amount=5.,risk_pct=.5)
        sid=self.ledger.record_signal('XAUUSD',p,plan,{});self.tid=self.ledger.open_paper_trade(sid,'XAUUSD',p,plan)
        self.base=datetime.now(timezone.utc)
    def raw(self,sql,args=()):
        with closing(sqlite3.connect(self.path)) as c,c:return c.execute(sql,args).fetchall()
    def change(self,**fields):
        for k,v in fields.items():self.raw('UPDATE trades SET '+k+'=? WHERE id=?',(v,self.tid))
    def snapshot(self):
        return tuple(self.raw('SELECT * FROM '+t) for t in ('trades','trade_quote_watermarks','audit_outbox'))
    def close(self,status='WIN',price=104.,pnl=4.,**kw):
        kw.setdefault('observed_at',self.base)
        return self.ledger.close_trade(self.tid,status,price,pnl,'fixture closure',**kw)
    def rejects(self,**kw):
        before=self.snapshot()
        with self.assertRaises(ValueError):self.close(**kw)
        self.assertEqual(self.snapshot(),before);self.assertIsNone(self.ledger.unavailable_reason)
    def sell(self):self.change(side='SELL',stop_loss=101.,take_profit=96.)
    def test_buy_losing_exit_cannot_claim_win(self):self.rejects(price=99.,pnl=1.)
    def test_sell_winning_exit_cannot_claim_loss(self):
        self.sell();self.rejects(status='LOSS',price=99.,pnl=-1.)
    def test_win_cannot_inflate_gross_r(self):self.rejects(pnl=40.)
    def test_loss_cannot_understate_gross_r(self):self.rejects(status='LOSS',price=98.,pnl=-.5)
    def test_expired_mark_must_match_price(self):self.rejects(status='EXPIRED',price=101.,pnl=9.)
    def test_zero_mark_cannot_fabricate_tiny_win(self):self.rejects(price=100.,pnl=1e-14)
    def test_unknown_stored_side_rejected(self):
        self.change(side='NEUTRAL');self.rejects()
    def test_reversed_stop_geometry_rejected(self):
        self.change(stop_loss=101.);self.rejects()
    def test_wrong_side_target_rejected(self):
        self.change(take_profit=98.);self.rejects()
    def test_nonfinite_entry_rejected(self):
        self.change(entry=float('inf'));self.rejects()
    def test_parseable_text_entry_rejected(self):
        self.change(entry='1_00');self.rejects()
    def test_null_stop_rejected(self):
        self.change(stop_loss=None);self.rejects()
    def test_nonpositive_geometry_rejected(self):
        self.change(entry=0.,stop_loss=-1.,take_profit=4.);self.rejects(price=4.,pnl=4.)
    def test_malformed_opening_timestamp_rejected(self):
        self.change(opened_utc='not a timestamp');self.rejects()
    def test_observation_before_opening_rejected(self):
        self.change(opened_utc=(self.base+timedelta(seconds=1)).isoformat());self.rejects()
    def test_timestampless_future_opening_rejected(self):
        self.change(opened_utc=(self.base+timedelta(days=1)).isoformat());self.rejects(observed_at=None)
    def test_legacy_naive_utc_opening_supported(self):
        self.change(opened_utc=(self.base-timedelta(seconds=1)).replace(tzinfo=None).isoformat());self.assertTrue(self.close())
    def test_offset_opening_supported(self):
        self.change(opened_utc=(self.base-timedelta(seconds=1)).astimezone(timezone(timedelta(hours=5))).isoformat());self.assertTrue(self.close())
    def test_manual_partial_loss_supported(self):self.assertTrue(self.close('LOSS',99.5,-.5))
    def test_manual_partial_sell_win_supported(self):
        self.sell();self.assertTrue(self.close('WIN',99.5,.5))
    def test_expired_zero_mark_supported(self):self.assertTrue(self.close('EXPIRED',100.,0.))
    def test_roundoff_and_broker_precision_supported(self):
        self.change(entry=100.000123,stop_loss=99.999983,take_profit=100.000543)
        price=100.0004;r=(price-100.000123)/(100.000123-99.999983)
        self.assertTrue(self.close(price=price,pnl=r*(1.+1e-12)))
    def test_error_allows_corrupt_geometry_and_time_without_healing(self):
        self.change(entry='1_00',stop_loss=None,side='NEUTRAL',opened_utc='bad')
        self.assertTrue(self.close('ERROR',0.,0.));self.assertEqual(self.raw('SELECT entry,side,opened_utc FROM trades')[0],('1_00','NEUTRAL','bad'))
    def test_closed_row_remains_noop_with_corrupt_geometry(self):
        self.assertTrue(self.close());self.change(entry='bad');before=self.snapshot()
        self.assertFalse(self.close());self.assertEqual(self.snapshot(),before)
    def test_stale_quote_remains_noop_before_geometry_checks(self):
        self.ledger.update_check(self.tid,101.,1.,0.,'MONITOR',observed_at=self.base)
        self.change(entry='bad');before=self.snapshot()
        self.assertFalse(self.close(observed_at=self.base-timedelta(seconds=1)));self.assertEqual(self.snapshot(),before)
    def test_checker_reports_corrupt_text_geometry_as_error(self):
        self.change(entry='1_00');events=TradeChecker(self.ledger).check_tick({'bid':104.,'ask':104.2,'time':self.base,'symbol':'XAUUSD'},checked_at=self.base)
        self.assertEqual(events,[(self.tid,'ERROR')]);self.assertEqual(self.raw('SELECT status FROM trades')[0][0],'ERROR')
    def test_computed_gross_r_overflow_rejected(self):
        self.change(entry=1e-300,stop_loss=5e-301,take_profit=2e-300)
        self.rejects(price=1e308,pnl=1.)
    def test_opening_timezone_normalization_overflow_rejected(self):
        self.change(opened_utc='0001-01-01T00:00:00+14:00');self.rejects()
    def test_checker_rejects_nonpositive_stored_levels(self):
        self.change(entry=0.,stop_loss=-1.,take_profit=4.)
        events=TradeChecker(self.ledger).check_tick({'bid':104.,'ask':104.2,'time':self.base,'symbol':'XAUUSD'},checked_at=self.base)
        self.assertEqual(events,[(self.tid,'ERROR')])
    def test_negative_expired_mark_remains_censored(self):
        self.assertTrue(self.close('EXPIRED',99.5,-.5))
        self.assertEqual(self.raw('SELECT status,pnl_r FROM trades')[0],('EXPIRED',-.5))
    def test_outbox_failure_rolls_back_valid_close_for_replay(self):
        before=self.snapshot()
        with patch.object(self.ledger,'_enqueue_audit',side_effect=OSError('fixture outbox')):
            with self.assertRaises(OSError):self.close()
        self.assertEqual(self.snapshot(),before);self.assertTrue(self.close())
    def test_late_commit_retains_consistent_outcome_but_quarantines(self):
        fault=FaultConnection(self.ledger.db);self.ledger.db=fault;fault.commit_mode='after'
        with self.assertRaises(OSError):self.close()
        self.assertIsNotNone(self.ledger.unavailable_reason)
        self.assertEqual(self.raw('SELECT status,exit_price,pnl_r FROM trades')[0],('WIN',104.,4.))
        packet=json.loads(self.raw("SELECT payload_json FROM audit_outbox WHERE event_type='paper_trade_closed'")[0][0]);self.assertEqual(packet['pnl_r'],4.)

if __name__=='__main__':unittest.main()
