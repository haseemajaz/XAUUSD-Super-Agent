"""Deterministic WAL reader/writer interleavings and exact UTC time tests."""
from contextlib import closing
from datetime import timedelta
import sqlite3
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import test_v2551_stored_outcomes as evidence
import test_v2549_close_outcomes as closure
from portfolio_risk import PortfolioRiskConfig, PortfolioRiskGuard
from trade_checker import TradeChecker
from ledger_identity import stored_stamp
from test_v2545_transaction_quarantine import FaultConnection

NOW=evidence.NOW
class FrozenCursor:
    def __init__(self,rows):self.rows=list(rows)
    def __iter__(self):return iter(self.rows)
    def fetchall(self):result=self.rows;self.rows=[];return result
    def fetchone(self):return self.rows.pop(0) if self.rows else None

class ReadHook:
    """Commit a second connection after the first trade read is materialized."""
    def __init__(self,conn,callback):self.conn=conn;self.callback=callback;self.reads=0;self.armed=True
    def __getattr__(self,name):return getattr(self.conn,name)
    def execute(self,sql,*args):
        cursor=self.conn.execute(sql,*args)
        if sql.lstrip().upper().startswith('SELECT'):
            self.reads+=1
            if self.armed and 'trades' in sql.lower():
                self.armed=False;rows=cursor.fetchall();self.callback();return FrozenCursor(rows)
        return cursor

class SnapshotTests(unittest.TestCase):
    setUp=evidence.StoredOutcomeTests.setUp
    add=evidence.StoredOutcomeTests.add
    risk=evidence.StoredOutcomeTests.risk
    def raw(self,sql,args=()):
        with closing(sqlite3.connect(self.path)) as c,c:return c.execute(sql,args).fetchall()
    def hooked(self,callback):return patch.object(self.ledger,'db',ReadHook(self.ledger.db,callback))
    def loss_guard(self):
        return PortfolioRiskGuard(self.ledger,PortfolioRiskConfig(max_trades_per_session=100,max_weekly_loss_pct=100,max_consecutive_losses=1))
    def test_risk_weekly_metrics_use_validated_snapshot(self):
        self.add(pnl=2.)
        with self.hooked(lambda:self.raw("UPDATE trades SET status='LOSS',pnl_r=-2")):result=self.risk()
        self.assertEqual(result.weekly_pnl_pct,1.);self.assertEqual(self.risk().weekly_pnl_pct,-1.)
    def test_risk_loss_cap_cannot_be_cleared_mid_read(self):
        self.add('LOSS',-10.)
        with self.hooked(lambda:self.raw("UPDATE trades SET status='WIN',pnl_r=10")):result=self.risk()
        self.assertFalse(result.allowed);self.assertIn('Weekly loss',result.reason);self.assertTrue(self.risk().allowed)
    def test_risk_open_exposure_uses_same_snapshot(self):
        self.add('OPEN',None,risk=.5)
        with self.hooked(lambda:self.raw('UPDATE trades SET risk_pct=.95')):result=self.risk()
        self.assertTrue(result.allowed);self.assertEqual(result.open_risk_pct,.5);self.assertFalse(self.risk().allowed)
    def test_risk_insert_after_snapshot_not_mixed_into_counts(self):
        self.add('OPEN',None,risk=.2)
        def insert():
            self.raw("INSERT INTO signals(signal_id,created_utc) VALUES('later',?)",(NOW.isoformat(),))
            self.raw("INSERT INTO trades(signal_id,status,side,symbol,opened_utc,risk_pct) VALUES('later','OPEN','BUY','XAUUSD',?,.95)",(NOW.isoformat(),))
        with self.hooked(insert):result=self.risk()
        self.assertTrue(result.allowed);self.assertEqual(result.open_risk_pct,.2);self.assertEqual(result.session_trades,0)
    def test_invalid_snapshot_not_healed_by_later_writer(self):
        self.add(pnl='1_0')
        with self.hooked(lambda:self.raw('UPDATE trades SET pnl_r=2')):result=self.risk()
        self.assertFalse(result.allowed);self.assertTrue(self.risk().allowed)
    def test_valid_snapshot_not_replaced_by_contradictory_later_outcome(self):
        self.add(pnl=2.)
        with self.hooked(lambda:self.raw('UPDATE trades SET pnl_r=-2')):result=self.risk()
        self.assertTrue(result.allowed);self.assertEqual(result.weekly_pnl_pct,1.);self.assertFalse(self.risk().allowed)
    def test_summary_status_and_outcomes_are_one_snapshot(self):
        self.add('OPEN',None)
        with self.hooked(lambda:self.raw("UPDATE trades SET status='WIN',pnl_r=2,closed_utc=?",(NOW.isoformat(),))):result=self.ledger.summary()
        self.assertEqual(result['trade_status'],{'OPEN':1});self.assertEqual(result['completed'],0);self.assertEqual(result['total_r'],0.)
    def test_summary_empty_snapshot_not_mixed_with_new_trade(self):
        def insert():
            self.raw("INSERT INTO signals(signal_id,created_utc) VALUES('later',?)",(NOW.isoformat(),))
            self.raw("INSERT INTO trades(signal_id,status,side,symbol,opened_utc,pnl_r) VALUES('later','WIN','BUY','XAUUSD',?,2)",(NOW.isoformat(),))
        with self.hooked(insert):result=self.ledger.summary()
        self.assertEqual(result['trade_status'],{});self.assertEqual(result['completed'],0)
    def test_summary_candle_and_logic_counts_share_snapshot(self):
        self.add(pnl=2.)
        def insert():
            self.raw("INSERT INTO candles(symbol,timeframe,open_time,close_time,recorded_utc) VALUES('XAUUSD','M5',?,?,?)",(NOW.isoformat(),NOW.isoformat(),NOW.isoformat()))
            self.raw("INSERT INTO candle_logic(candle_id,logic_name,matched) VALUES(1,'fixture',0)")
        with self.hooked(insert):result=self.ledger.summary()
        self.assertEqual((result['candles'],result['logic_evaluations']),(0,0));self.assertEqual(self.ledger.summary()['candles'],1)
    def test_summary_invalid_snapshot_not_repaired_mid_read(self):
        self.add(pnl='1_0')
        with self.hooked(lambda:self.raw('UPDATE trades SET pnl_r=2')),self.assertRaises(ValueError):self.ledger.summary()
    def test_summary_valid_snapshot_not_aborted_by_later_corruption(self):
        self.add(pnl=2.)
        with self.hooked(lambda:self.raw("UPDATE trades SET pnl_r='1_0'")):result=self.ledger.summary()
        self.assertEqual(result['total_r'],2.)
    def test_risk_uses_single_select_statement(self):
        self.add(pnl=2.);hook=ReadHook(self.ledger.db,lambda:None)
        with patch.object(self.ledger,'db',hook):self.risk()
        self.assertEqual(hook.reads,1)
    def test_summary_uses_single_select_statement(self):
        self.add(pnl=2.);hook=ReadHook(self.ledger.db,lambda:None)
        with patch.object(self.ledger,'db',hook):self.ledger.summary()
        self.assertEqual(hook.reads,1)
    def test_reads_do_not_commit_or_rollback(self):
        self.add(pnl=2.);fault=FaultConnection(self.ledger.db)
        with patch.object(self.ledger,'db',fault):self.risk();self.ledger.summary()
        self.assertEqual((fault.commit_calls,fault.rollback_calls),(0,0))
    def test_summary_inside_caller_transaction_preserves_ownership(self):
        self.add(pnl=2.);self.ledger.db.execute('BEGIN IMMEDIATE');self.ledger.db.execute('UPDATE trades SET pnl_r=3')
        self.assertEqual(self.ledger.summary()['total_r'],3.);self.assertTrue(self.ledger.db.in_transaction)
        self.ledger.db.rollback();self.assertEqual(self.ledger.summary()['total_r'],2.)
    def test_risk_inside_admission_transaction_preserves_ownership(self):
        self.add(pnl=2.);self.ledger.db.execute('BEGIN IMMEDIATE');self.ledger.db.execute('UPDATE trades SET pnl_r=3')
        self.assertEqual(self.risk().weekly_pnl_pct,1.5);self.assertTrue(self.ledger.db.in_transaction)
        self.ledger.db.rollback();self.assertEqual(self.risk().weekly_pnl_pct,1.)
    def test_standalone_reads_leave_no_transaction(self):
        self.risk();self.ledger.summary();self.assertFalse(self.ledger.db.in_transaction)
    def test_later_loss_within_same_second_controls_cooldown(self):
        self.add('LOSS',-1.);self.add(pnl=1.)
        second=NOW-timedelta(seconds=10)
        self.raw('UPDATE trades SET closed_utc=? WHERE id=1',((second+timedelta(microseconds=900001)).isoformat(),))
        self.raw('UPDATE trades SET closed_utc=? WHERE id=2',((second+timedelta(microseconds=100001)).isoformat(),))
        result=self.loss_guard().evaluate(SimpleNamespace(approved=True,risk_pct=.1),NOW)
        self.assertFalse(result.allowed);self.assertEqual(result.consecutive_losses,1);self.assertIn('cooldown',result.reason)
    def test_later_win_within_same_second_ends_loss_streak(self):
        self.add(pnl=1.);self.add('LOSS',-1.)
        second=NOW-timedelta(seconds=10)
        self.raw('UPDATE trades SET closed_utc=? WHERE id=1',((second+timedelta(microseconds=900001)).isoformat(),))
        self.raw('UPDATE trades SET closed_utc=? WHERE id=2',((second+timedelta(microseconds=100001)).isoformat(),))
        result=self.loss_guard().evaluate(SimpleNamespace(approved=True,risk_pct=.1),NOW)
        self.assertTrue(result.allowed);self.assertEqual(result.consecutive_losses,0)
    def test_equal_close_times_keep_id_tie_breaker(self):
        self.add('LOSS',-1.);self.add(pnl=1.);self.assertTrue(self.loss_guard().evaluate(SimpleNamespace(approved=True,risk_pct=.1),NOW).allowed)
    def test_subsecond_sort_normalizes_offsets(self):
        self.add('LOSS',-1.);self.add(pnl=1.)
        self.raw("UPDATE trades SET closed_utc='2026-10-11T16:59:50.900001+05:00' WHERE id=1")
        self.raw("UPDATE trades SET closed_utc='2026-10-11T11:59:50.100001Z' WHERE id=2")
        self.assertFalse(self.loss_guard().evaluate(SimpleNamespace(approved=True,risk_pct=.1),NOW).allowed)
    def test_weekly_utc_boundary_still_excludes_prior_week(self):
        self.add('LOSS',-10.);self.raw("UPDATE trades SET opened_utc='2026-10-04T00:00:00Z',closed_utc='2026-10-05T00:30:00+05:00'")
        self.assertEqual(self.risk().weekly_pnl_pct,0.)
    def test_session_uses_utc_not_stored_offset_date(self):
        self.add('OPEN',None);self.raw("UPDATE trades SET opened_utc='2026-10-11T15:00:00+05:00'")
        self.assertEqual(self.risk().session_trades,0)
    def test_risk_rejects_submicrosecond_close_not_truncated(self):
        self.add();self.raw("UPDATE trades SET closed_utc='2026-10-11T11:00:00.1234567Z'");self.assertFalse(self.risk().allowed)
    def test_risk_rejects_submicrosecond_open_not_truncated(self):
        self.add();self.raw("UPDATE trades SET opened_utc='2026-10-11T10:00:00.1234567Z'");self.assertFalse(self.risk().allowed)
    def test_legacy_naive_utc_time_remains_supported(self):
        self.add();self.raw("UPDATE trades SET opened_utc='2026-10-11T10:00:00.123456',closed_utc='2026-10-11T11:00:00.123456'");self.assertTrue(self.risk().allowed)
    def test_microsecond_time_remains_supported(self):
        self.add();self.raw("UPDATE trades SET closed_utc='2026-10-11T11:00:00.123456Z'");self.assertTrue(self.risk().allowed)
    def test_strict_identity_parser_still_rejects_naive(self):
        with self.assertRaises(ValueError):stored_stamp('2026-10-11T11:00:00')
    def test_open_trade_with_closed_timestamp_blocks_as_contradictory(self):
        self.add('OPEN',None);self.raw('UPDATE trades SET closed_utc=?',((NOW-timedelta(hours=1)).isoformat(),))
        result=self.risk();self.assertFalse(result.allowed);self.assertIsNone(result.weekly_pnl_pct)
    def test_open_trade_with_final_pnl_blocks_as_contradictory(self):
        self.add('OPEN',2.);result=self.risk();self.assertFalse(result.allowed);self.assertIsNone(result.open_risk_pct)
    def test_read_failure_preserves_error_without_transaction_side_effects(self):
        original=self.ledger.db
        class Broken:
            def __getattr__(self,name):return getattr(original,name)
            def execute(self,*args):raise OSError('fixture read')
        with patch.object(self.ledger,'db',Broken()),self.assertRaisesRegex(OSError,'fixture read'):self.risk()
        self.assertIsNone(self.ledger.unavailable_reason);self.assertFalse(original.in_transaction)

class ClosurePrecisionTests(unittest.TestCase):
    setUp=closure.CloseOutcomeTests.setUp
    raw=closure.CloseOutcomeTests.raw
    change=closure.CloseOutcomeTests.change
    close=closure.CloseOutcomeTests.close
    def nano(self):return (self.base-timedelta(seconds=1)).strftime('%Y-%m-%dT%H:%M:%S')+'.1234567Z'
    def test_close_rejects_submicrosecond_stored_opening(self):
        self.change(opened_utc=self.nano())
        with self.assertRaises(ValueError):self.close()
    def test_monitor_rejects_submicrosecond_stored_opening(self):
        self.change(opened_utc=self.nano())
        with self.assertRaises(ValueError):self.ledger.update_check(self.tid,101.,1.,0.,'MONITOR',observed_at=self.base)
    def test_checker_records_precision_error_not_profitable_close(self):
        self.change(opened_utc=self.nano());events=TradeChecker(self.ledger).check_tick({'bid':104.,'ask':104.2,'time':self.base,'symbol':'XAUUSD'},checked_at=self.base)
        self.assertEqual(events,[(self.tid,'ERROR')]);self.assertEqual(self.raw('SELECT status FROM trades')[0][0],'ERROR')

if __name__=='__main__':unittest.main()
