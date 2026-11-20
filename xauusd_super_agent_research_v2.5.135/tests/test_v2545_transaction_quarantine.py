"""Persistent SQLite fault injection; synthetic data, never real MT5 orders."""
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock
from trade_ledger import TradeLedger
from portfolio_risk import PortfolioRiskGuard
from drift_monitor import DriftMonitor

NOW=datetime.now(timezone.utc)


class FaultConnection:
    def __init__(self,conn):
        self.conn=conn;self.rollback_mode='ok';self.commit_mode='ok';self.close_mode='ok';self.begin_mode='ok';self.state_error=False
        self.close_calls=0;self.rollback_calls=0;self.commit_calls=0
    def __getattr__(self,name):return getattr(self.conn,name)
    @property
    def in_transaction(self):
        if self.state_error:raise OSError('cannot inspect transaction')
        return self.conn.in_transaction
    def execute(self,sql,*args):
        if sql=='BEGIN IMMEDIATE':
            if self.begin_mode=='before':raise OSError('primary begin')
            result=self.conn.execute(sql,*args)
            if self.begin_mode=='after':raise OSError('primary after begin')
            return result
        return self.conn.execute(sql,*args)
    def commit(self):
        self.commit_calls+=1
        if self.commit_mode=='before':raise OSError('primary commit')
        if self.commit_mode=='noop':return
        self.conn.commit()
        if self.commit_mode=='after':raise OSError('primary after commit')
    def rollback(self):
        self.rollback_calls+=1
        if self.rollback_mode=='raise':raise OSError('secondary rollback')
        if self.rollback_mode=='interrupt':raise KeyboardInterrupt('secondary rollback interrupt')
        if self.rollback_mode=='noop':return
        self.conn.rollback()
        if self.rollback_mode=='after':raise OSError('secondary after rollback')
    def close(self):
        self.close_calls+=1
        if self.close_mode=='raise':raise OSError('secondary close')
        self.conn.close()
        if self.close_mode=='after':raise OSError('secondary after close')
    def __enter__(self):return self.conn.__enter__()
    def __exit__(self,*args):return self.conn.__exit__(*args)


class PersistentTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'ledger.db';self.ledger=TradeLedger(self.path)
        self.fault=FaultConnection(self.ledger.db);self.ledger.db=self.fault
        self.addCleanup(self.cleanup)
        self.p=SimpleNamespace(timeframe='M5',timestamp=NOW,name='fixture',signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=102.)
        self.plan=SimpleNamespace(approved=True,reason='ok',entry=100.,stop_loss=99.,take_profit=102.,lots=.01,risk_amount=5.,risk_pct=.5)

    def cleanup(self):
        self.fault.close_mode='ok';self.fault.state_error=False;self.fault.conn.close()

    def insert_pending(self):self.ledger.db.execute("INSERT INTO signals(signal_id,created_utc) VALUES('pending',?)",(NOW.isoformat(),))
    def persisted(self):
        with closing(sqlite3.connect(self.path)) as conn:return conn.execute('SELECT COUNT(*) FROM signals').fetchone()[0]
    def failure(self,error=None):
        error=error or ValueError('primary body')
        try:
            with self.ledger._lock,self.ledger._admission_transaction():
                self.insert_pending();raise error
        except BaseException as seen:return seen
        self.fail('expected failure')
    def assert_quarantined(self):
        with self.assertRaisesRegex(RuntimeError,'restart|reopen'):self.ledger.summary()

    def test_rollback_failure_preserves_body_error(self):
        self.fault.rollback_mode='raise';error=ValueError('primary body')
        self.assertIs(self.failure(error),error);self.assertIn('rollback',' '.join(error.__notes__))

    def test_rollback_failure_quarantines_connection_and_attempts_close(self):
        self.fault.rollback_mode='raise';self.failure();self.assert_quarantined();self.assertEqual(self.fault.close_calls,1)
        self.assertEqual(self.persisted(),0)

    def test_failed_rollback_cannot_be_committed_by_later_event(self):
        self.fault.rollback_mode='raise';self.fault.close_mode='raise';self.failure()
        with self.assertRaisesRegex(RuntimeError,'restart|reopen'):self.ledger.add_event_once(999,'fixture','none')
        self.assertEqual(self.persisted(),0)

    def test_silent_rollback_noop_is_detected_and_closed(self):
        self.fault.rollback_mode='noop';error=ValueError('primary body');self.assertIs(self.failure(error),error)
        self.assert_quarantined();self.assertEqual(self.persisted(),0);self.assertEqual(self.fault.close_calls,1)

    def test_secondary_cleanup_interrupt_does_not_replace_primary(self):
        self.fault.rollback_mode='interrupt';error=SystemExit(7);self.assertIs(self.failure(error),error)
        self.assert_quarantined();self.assertEqual(self.fault.close_calls,1)

    def test_failed_close_does_not_unquarantine_instance(self):
        self.fault.rollback_mode='raise';self.fault.close_mode='raise';error=ValueError('primary');self.assertIs(self.failure(error),error)
        self.assert_quarantined();self.assertIn('close',' '.join(error.__notes__))
        self.fault.rollback_mode='ok';self.fault.close_mode='ok';self.assert_quarantined()

    def test_close_can_be_retried_after_quarantine(self):
        self.fault.rollback_mode='raise';self.fault.close_mode='raise';self.failure();self.assertEqual(self.fault.close_calls,1)
        self.fault.close_mode='ok';self.ledger.close();self.assertEqual(self.fault.close_calls,2);self.assert_quarantined()

    def test_close_error_after_native_close_keeps_primary(self):
        self.fault.rollback_mode='raise';self.fault.close_mode='after';error=ValueError('primary');self.assertIs(self.failure(error),error)
        self.assert_quarantined();self.assertEqual(self.persisted(),0)

    def test_rollback_error_after_native_rollback_still_quarantines(self):
        self.fault.rollback_mode='after';self.failure();self.assert_quarantined();self.assertEqual(self.persisted(),0)

    def test_successful_body_rollback_keeps_ledger_usable(self):
        error=ValueError('body');self.assertIs(self.failure(error),error);self.assertEqual(self.persisted(),0)
        self.assertEqual(self.ledger.summary()['completed'],0);self.assertEqual(self.fault.close_calls,0)
        self.assertTrue(self.ledger.bind_runtime_profile('a'*64,'XAUUSD'))

    def test_primary_keyboard_interrupt_rolls_back_without_quarantine(self):
        error=KeyboardInterrupt('body');self.assertIs(self.failure(error),error)
        self.assertFalse(self.fault.in_transaction);self.assertEqual(self.ledger.summary()['completed'],0)

    def test_commit_failure_before_persistence_requires_reopen(self):
        self.fault.commit_mode='before'
        with self.assertRaisesRegex(OSError,'primary commit'):
            with self.ledger._lock,self.ledger._admission_transaction():self.insert_pending()
        self.assert_quarantined();self.assertEqual(self.persisted(),0)

    def test_late_commit_failure_can_persist_but_never_reuses_instance(self):
        self.fault.commit_mode='after'
        with self.assertRaisesRegex(OSError,'primary after commit'):
            with self.ledger._lock,self.ledger._admission_transaction():self.insert_pending()
        self.assertEqual(self.persisted(),1);self.assert_quarantined()
        other=TradeLedger(self.path)
        try:self.assertEqual(other.db.execute('SELECT COUNT(*) FROM signals').fetchone()[0],1)
        finally:other.close()

    def test_commit_failure_with_failed_rollback_and_close_keeps_commit_error(self):
        self.fault.commit_mode='before';self.fault.rollback_mode='raise';self.fault.close_mode='raise'
        with self.assertRaisesRegex(OSError,'primary commit') as caught:
            with self.ledger._lock,self.ledger._admission_transaction():self.insert_pending()
        self.assert_quarantined();notes=' '.join(caught.exception.__notes__);self.assertIn('rollback',notes);self.assertIn('close',notes)
        self.assertEqual(self.persisted(),0)

    def test_commit_returning_with_active_transaction_is_refused(self):
        self.fault.commit_mode='noop'
        with self.assertRaisesRegex(RuntimeError,'transaction'):
            with self.ledger._lock,self.ledger._admission_transaction():self.insert_pending()
        self.assert_quarantined();self.assertEqual(self.persisted(),0)

    def test_begin_failure_before_reservation_keeps_instance_usable(self):
        self.fault.begin_mode='before'
        with self.assertRaisesRegex(OSError,'primary begin'):
            with self.ledger._lock,self.ledger._admission_transaction():self.fail('yielded')
        self.assertFalse(self.fault.in_transaction);self.assertEqual(self.ledger.summary()['completed'],0)

    def test_begin_failure_after_reservation_does_not_leave_transaction_open(self):
        self.fault.begin_mode='after'
        with self.assertRaisesRegex(OSError,'primary after begin'):
            with self.ledger._lock,self.ledger._admission_transaction():self.fail('yielded')
        self.assertFalse(self.fault.in_transaction);self.assertEqual(self.ledger.summary()['completed'],0)

    def test_begin_failure_and_failed_rollback_quarantines(self):
        self.fault.begin_mode='after';self.fault.rollback_mode='raise'
        with self.assertRaisesRegex(OSError,'primary after begin'):
            with self.ledger._lock,self.ledger._admission_transaction():self.fail('yielded')
        self.assert_quarantined();self.assertEqual(self.fault.close_calls,1)

    def test_quarantine_blocks_public_read_and_write_consumers(self):
        self.fault.rollback_mode='raise';self.fault.close_mode='raise';self.failure()
        calls=[self.ledger.summary,self.ledger.open_trades,self.ledger.get_runtime_profile,
            lambda:PortfolioRiskGuard(self.ledger).evaluate(self.plan),lambda:DriftMonitor(self.ledger).evaluate('fixture'),
            lambda:self.ledger.bind_runtime_profile('a'*64,'XAUUSD'),
            lambda:self.ledger.record_signal('XAUUSD',self.p,self.plan,{}),
            lambda:self.ledger.record_candle('XAUUSD','M1',NOW,NOW+timedelta(minutes=1),{'Open':100.,'High':101.,'Low':99.,'Close':100.,'Volume':1.},[]),
            lambda:self.ledger.admit_paper_trade('pending','XAUUSD',self.p,self.plan),
            lambda:self.ledger.update_check(999,100.,0.,0.,'hold'),
            lambda:self.ledger.close_trade(999,'WIN',102.,2.,'fixture'),
            lambda:self.ledger.add_event_once(999,'fixture','none'),
            lambda:self.ledger.drain_audit_outbox(Mock())]
        for number,call in enumerate(calls):
            with self.subTest(number=number),self.assertRaisesRegex(RuntimeError,'restart|reopen'):call()
        self.assertEqual(self.persisted(),0)

    def test_fresh_instance_after_rollback_failure_has_no_pending_signal(self):
        self.fault.rollback_mode='raise';self.failure();self.assert_quarantined()
        other=TradeLedger(self.path)
        try:self.assertEqual(other.db.execute('SELECT COUNT(*) FROM signals').fetchone()[0],0)
        finally:other.close()

    def test_event_insert_refuses_preexisting_privileged_transaction(self):
        self.insert_pending();self.assertTrue(self.fault.in_transaction)
        with self.assertRaisesRegex(RuntimeError,'own.*transaction'):self.ledger.add_event_once(999,'fixture','none')
        self.assertTrue(self.fault.in_transaction);self.assertEqual(self.persisted(),0)
        self.fault.conn.rollback();self.assertFalse(self.ledger.add_event_once(999,'fixture','none'))

    def test_event_insert_failure_rollback_preserves_primary(self):
        self.fault.rollback_mode='raise';error=ValueError('primary event');original=self.fault.execute
        def execute(sql,*args):
            if 'INSERT OR IGNORE INTO trade_events' in sql:self.insert_pending();raise error
            return original(sql,*args)
        self.fault.execute=execute
        try:self.ledger.add_event_once(999,'fixture','none')
        except BaseException as seen:self.assertIs(seen,error)
        else:self.fail('expected event failure')
        self.assert_quarantined();self.assertEqual(self.persisted(),0)

    def test_successful_close_prevents_further_public_use(self):
        self.ledger.close();self.assert_quarantined()

    def test_post_rollback_state_inspection_failure_quarantines(self):
        original=self.fault.rollback
        def rollback():original();self.fault.state_error=True
        self.fault.rollback=rollback;error=ValueError('primary');self.assertIs(self.failure(error),error)
        self.assert_quarantined();self.assertEqual(self.fault.close_calls,1)
