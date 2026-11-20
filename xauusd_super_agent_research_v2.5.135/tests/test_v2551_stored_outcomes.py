"""Native SQLite evidence readers and finite summary arithmetic; no broker data."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import json
import sqlite3
import tempfile
import unittest
from trade_ledger import TradeLedger
from drift_monitor import DriftMonitor
from portfolio_risk import PortfolioRiskGuard, PortfolioRiskConfig

NOW=datetime(2026,10,11,12,tzinfo=timezone.utc)
class StoredOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'ledger.db';self.ledger=TradeLedger(self.path);self.addCleanup(self.ledger.close)
    def add(self,status='WIN',pnl=1.,risk=.5,key=None):
        key=key or str(self.ledger.db.execute('SELECT COUNT(*) FROM trades').fetchone()[0])
        with self.ledger.db:
            self.ledger.db.execute('INSERT INTO signals(signal_id,created_utc) VALUES(?,?)',(key,(NOW-timedelta(hours=3)).isoformat()))
            self.ledger.db.execute('INSERT INTO trades(signal_id,status,side,symbol,pattern,opened_utc,closed_utc,pnl_r,risk_pct) VALUES(?,?,?,?,?,?,?,?,?)',
                (key,status,'BUY','XAUUSD','fixture',(NOW-timedelta(hours=2)).isoformat(),None if status=='OPEN' else (NOW-timedelta(hours=1)).isoformat(),pnl,risk))
    def snapshot(self):
        with closing(sqlite3.connect(self.path)) as c:return tuple(c.execute('SELECT * FROM '+t).fetchall() for t in ('signals','trades','audit_outbox'))
    def rejects_summary(self):
        before=self.snapshot()
        with self.assertRaises(ValueError):self.ledger.summary()
        self.assertEqual(self.snapshot(),before);self.assertIsNone(self.ledger.unavailable_reason)
    def drift(self,**kw):return DriftMonitor(self.ledger,min_trades=1,recent_trades=1,baseline_trades=1,**kw).evaluate('fixture',as_of=NOW)
    def blocked_drift(self):
        before=self.snapshot();result=self.drift();self.assertTrue(result.quarantined);self.assertIsNone(result.expectancy_r);self.assertIsNone(result.win_rate)
        self.assertEqual(self.snapshot(),before);self.assertIsNone(self.ledger.unavailable_reason)
    def risk(self):
        config=PortfolioRiskConfig(max_trades_per_session=100,max_open_trades=100)
        return PortfolioRiskGuard(self.ledger,config).evaluate(SimpleNamespace(approved=True,risk_pct=.1),NOW)
    def blocked_risk(self):
        before=self.snapshot();result=self.risk();self.assertFalse(result.allowed);self.assertIsNone(result.open_risk_pct);self.assertIsNone(result.weekly_pnl_pct)
        self.assertEqual(self.snapshot(),before);self.assertIsNone(self.ledger.unavailable_reason)
    def test_summary_text_underscore_not_sql_zero(self):self.add(pnl='1_0');self.rejects_summary()
    def test_summary_numeric_blob_not_sql_zero(self):self.add(pnl=b'2.5');self.rejects_summary()
    def test_summary_null_resolved_not_silently_dropped(self):self.add(pnl=None);self.rejects_summary()
    def test_summary_infinite_win_refused(self):self.add(pnl=float('inf'));self.rejects_summary()
    def test_summary_nan_sql_null_refused(self):self.add(pnl=float('nan'));self.rejects_summary()
    def test_summary_win_negative_refused(self):self.add(pnl=-1.);self.rejects_summary()
    def test_summary_loss_positive_refused(self):self.add('LOSS',1.);self.rejects_summary()
    def test_summary_zero_resolved_refused(self):self.add(pnl=0.);self.rejects_summary()
    def test_summary_all_invalid_evidence_not_partial_result(self):
        self.add(pnl=2.);self.add('LOSS','-1_0');self.rejects_summary()
    def test_summary_extreme_cancellation_remains_finite(self):
        self.add(pnl=1e308);self.add(pnl=1e308);self.add('LOSS',-1e308)
        result=self.ledger.summary();self.assertEqual(result['completed'],3);self.assertEqual(result['total_r'],1e308);self.assertAlmostEqual(result['expectancy_r']/1e308,1/3);json.dumps(result,allow_nan=False)
    def test_summary_unrepresentable_sum_refused(self):
        self.add(pnl=1e308);self.add(pnl=1e308);self.rejects_summary()
    def test_summary_cancellation_preserves_small_residual(self):
        self.add(pnl=1e16);self.add(pnl=1.);self.add('LOSS',-1e16);self.assertEqual(self.ledger.summary()['total_r'],1.)
    def test_summary_empty_keeps_existing_zero_contract(self):
        result=self.ledger.summary();self.assertEqual((result['completed'],result['total_r'],result['expectancy_r']),(0,0.,0.))
    def test_summary_excludes_censored_error_even_corrupt_payload(self):
        self.add(pnl=2.);self.add('LOSS',-1.);self.add('EXPIRED','bad');self.add('ERROR',float('inf'))
        result=self.ledger.summary();self.assertEqual((result['completed'],result['total_r'],result['expectancy_r']),(2,1.,.5))
    def test_summary_native_real_affinity_numeric_strings_are_numbers(self):
        self.add(pnl='2.5');self.add('LOSS',-1.5);result=self.ledger.summary();self.assertEqual(result['total_r'],1.)
    def test_drift_parseable_text_win_quarantined(self):self.add(pnl='1_0');self.blocked_drift()
    def test_drift_parseable_text_loss_quarantined(self):self.add('LOSS','-1_0');self.blocked_drift()
    def test_drift_numeric_blob_quarantined(self):self.add(pnl=b'1.5');self.blocked_drift()
    def test_drift_invalid_old_baseline_cannot_hide_outside_window(self):
        self.add(pnl='1_0');self.add(pnl=2.);self.add(pnl=3.);self.blocked_drift()
    def test_drift_native_outcomes_keep_recent_baseline_comparison(self):
        self.add('LOSS',-1.);self.add(pnl=2.);result=self.drift();self.assertFalse(result.quarantined);self.assertEqual((result.expectancy_r,result.baseline_expectancy_r,result.expectancy_change_r),(2.,-1.,3.))
    def test_drift_ignores_error_and_expired_invalid_numbers(self):
        self.add('EXPIRED','bad');self.add('ERROR',float('inf'));self.add(pnl=2.);self.assertFalse(self.drift().quarantined)
    def test_drift_null_outcome_still_quarantined(self):self.add(pnl=None);self.blocked_drift()
    def test_risk_parseable_text_pnl_blocks_inconsistent_sql_math(self):self.add('LOSS','-1_0');self.blocked_risk()
    def test_risk_numeric_blob_pnl_blocks(self):self.add('LOSS',b'-2.0');self.blocked_risk()
    def test_risk_open_text_percentage_cannot_hide_exposure(self):self.add('OPEN',None,risk='0_5');self.blocked_risk()
    def test_risk_open_numeric_blob_percentage_cannot_hide_exposure(self):self.add('OPEN',None,risk=b'.5');self.blocked_risk()
    def test_risk_closed_text_percentage_blocks(self):self.add('LOSS',-1.,risk='0_5');self.blocked_risk()
    def test_risk_closed_numeric_blob_percentage_blocks(self):self.add('LOSS',-1.,risk=b'.5');self.blocked_risk()
    def test_risk_invalid_sign_metrics_not_presented_as_valid(self):self.add('LOSS',1.);self.blocked_risk()
    def test_risk_missing_closed_pnl_metrics_unknown(self):self.add('WIN',None);self.blocked_risk()
    def test_risk_native_valid_metrics_unchanged(self):
        self.add('LOSS',-1.);result=self.risk();self.assertTrue(result.allowed,result.reason);self.assertEqual((result.open_risk_pct,result.weekly_pnl_pct),(0.,-.5))
    def test_summary_opposing_infinities_not_coalesced_to_zero(self):
        self.add(pnl=float('inf'));self.add('LOSS',float('-inf'));self.rejects_summary()
    def test_weekly_loss_residual_cannot_disappear_in_sql_sum(self):
        self.add(pnl=1e16);self.add('LOSS',-1.);self.add('LOSS',-1e16)
        cfg=PortfolioRiskConfig(max_trades_per_session=100,max_consecutive_losses=100,max_weekly_loss_pct=.25)
        result=PortfolioRiskGuard(self.ledger,cfg).evaluate(SimpleNamespace(approved=True,risk_pct=.1),NOW)
        self.assertFalse(result.allowed);self.assertIn('Weekly loss',result.reason);self.assertEqual(result.weekly_pnl_pct,-.5)
    def test_weekly_finite_cancellation_not_spurious_overflow(self):
        self.add(pnl=1e308,risk=1.);self.add(pnl=1e308,risk=1.);self.add('LOSS',-1e308,risk=1.)
        result=self.risk();self.assertTrue(result.allowed,result.reason);self.assertEqual(result.weekly_pnl_pct,1e308)
    def test_weekly_unrepresentable_total_blocks_with_unknown_metrics(self):
        self.add(pnl=1e308,risk=1.);self.add(pnl=1e308,risk=1.);self.blocked_risk()
    def test_readers_do_not_permanently_poison_instance_on_data_error(self):
        self.add(pnl='1_0');self.rejects_summary();self.blocked_drift();self.blocked_risk();self.assertEqual(self.ledger.open_trades(),[])

if __name__=='__main__':unittest.main()
