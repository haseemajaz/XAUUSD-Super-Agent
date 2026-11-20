"""Synthetic SQLite check/milestone atomicity and concurrent snapshot regressions."""
from contextlib import closing
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from trade_ledger import TradeLedger
from trade_checker import TradeChecker
from test_v2545_transaction_quarantine import FaultConnection

HAS_ACK=hasattr(TradeLedger,'record_management_check')


class CheckAtomicityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'ledger.db';self.ledger=TradeLedger(self.path);self.addCleanup(self.ledger.close)
        self.p=SimpleNamespace(timeframe='M5',timestamp=datetime.now(timezone.utc),name='fixture',signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=104.)
        self.plan=SimpleNamespace(approved=True,reason='ok',entry=100.,stop_loss=99.,take_profit=104.,lots=.01,risk_amount=5.,risk_pct=.5)
        sid=self.ledger.record_signal('XAUUSD',self.p,self.plan,{})
        self.tid=self.ledger.open_paper_trade(sid,'XAUUSD',self.p,self.plan);self.base=datetime.now(timezone.utc)
        self.checker=TradeChecker(self.ledger)

    def tick(self,price=101.2,seconds=1):return {'bid':price,'ask':price+.2,'symbol':'XAUUSD','time':self.base+timedelta(seconds=seconds)}
    def check(self,tick=None):
        tick=tick or self.tick();return self.checker.check_tick(tick,checked_at=tick['time'])
    def raw(self,sql,args=()):
        with closing(sqlite3.connect(self.path)) as conn,conn:return conn.execute(sql,args).fetchall()
    def counts(self):return tuple(self.raw('SELECT COUNT(*) FROM '+table)[0][0] for table in ('trade_checks','trade_events','trade_quote_watermarks'))
    def event_types(self):return [row[0] for row in self.raw('SELECT event_type FROM trade_events ORDER BY event_type')]
    def error_on_event(self,which=1,error=None):
        original=self.ledger.db;hits=[];error=error or OSError('milestone insert failed')
        class Proxy:
            def __getattr__(self,name):return getattr(original,name)
            def execute(self,sql,*args):
                if 'INSERT OR IGNORE INTO trade_events' in sql:
                    hits.append(True)
                    if len(hits)==which:raise error
                return original.execute(sql,*args)
        return patch.object(self.ledger,'db',Proxy())

    def test_first_event_failure_rolls_back_check_peak_and_watermark(self):
        with self.error_on_event(),self.assertRaises(OSError):self.check()
        self.assertEqual(self.counts(),(0,0,0))
        self.assertEqual(self.raw('SELECT current_price,mfe_r,mae_r FROM trades'),[(100.,0.,0.)])

    def test_same_quote_replay_recovers_after_failed_event(self):
        tick=self.tick()
        with self.error_on_event(),self.assertRaises(OSError):self.check(tick)
        self.assertEqual(self.check(tick),[(self.tid,'BREAKEVEN_ELIGIBLE'),(self.tid,'MONITOR')])
        self.assertEqual(self.counts(),(1,1,1))

    def test_second_event_failure_rolls_back_first_event_and_check(self):
        with self.error_on_event(2),self.assertRaises(OSError):self.check(self.tick(102.2))
        self.assertEqual(self.counts(),(0,0,0));self.assertEqual(self.event_types(),[])

    def test_same_quote_replays_both_events_after_second_insert_failure(self):
        tick=self.tick(102.2)
        with self.error_on_event(2),self.assertRaises(OSError):self.check(tick)
        self.assertEqual(self.check(tick),[(self.tid,'BREAKEVEN_ELIGIBLE'),(self.tid,'PARTIAL_2R_ELIGIBLE'),(self.tid,'MONITOR')])
        self.assertEqual(self.counts(),(1,2,1))

    def test_checker_uses_merged_persisted_peak_not_stale_snapshot(self):
        original=self.ledger.open_trades
        def snapshot():
            rows=original();self.ledger.update_check(self.tid,102.2,2.2,0.,'MONITOR',observed_at=self.base+timedelta(seconds=1));return rows
        with patch.object(self.ledger,'open_trades',side_effect=snapshot):events=self.check(self.tick(100.5,2))
        self.assertEqual(events,[(self.tid,'BREAKEVEN_ELIGIBLE'),(self.tid,'PARTIAL_2R_ELIGIBLE'),(self.tid,'MONITOR')])
        self.assertEqual(self.raw('SELECT mfe_r FROM trades'),[(2.2,)])

    def test_merged_adverse_peak_is_retained_in_durable_check(self):
        self.ledger.update_check(self.tid,99.5,0.,.5,'MONITOR',observed_at=self.base)
        self.check(self.tick(100.2))
        self.assertEqual(self.raw('SELECT mae_r FROM trade_checks ORDER BY id DESC LIMIT 1'),[(.5,)])

    def test_below_threshold_has_no_event(self):
        self.assertEqual(self.check(self.tick(100.5)),[(self.tid,'MONITOR')]);self.assertEqual(self.counts(),(1,0,1))

    def test_one_r_boundary_has_only_breakeven(self):
        self.assertEqual(self.check(self.tick(101.)),[(self.tid,'BREAKEVEN_ELIGIBLE'),(self.tid,'MONITOR')])
        self.assertEqual(self.event_types(),['BREAKEVEN_ELIGIBLE'])

    def test_two_r_boundary_has_both_milestones(self):
        self.assertEqual(self.check(self.tick(102.)),[(self.tid,'BREAKEVEN_ELIGIBLE'),(self.tid,'PARTIAL_2R_ELIGIBLE'),(self.tid,'MONITOR')])
        self.assertEqual(self.counts(),(1,2,1))

    def test_same_observation_is_not_another_check_or_event(self):
        tick=self.tick(102.2);self.check(tick);self.assertEqual(self.check(tick),[]);self.assertEqual(self.counts(),(1,2,1))

    def test_later_quote_does_not_repeat_milestones(self):
        self.check(self.tick(102.2));self.assertEqual(self.check(self.tick(102.3,2)),[(self.tid,'MONITOR')]);self.assertEqual(self.counts(),(2,2,1))

    def test_two_connections_report_each_milestone_once(self):
        other=TradeLedger(self.path);barrier=threading.Barrier(2);results=[];errors=[]
        first_open=self.ledger.open_trades;second_open=other.open_trades
        def snapshot(method):
            def wrapped():rows=method();barrier.wait(3);return rows
            return wrapped
        tick=self.tick(102.2)
        def work(checker):
            try:results.append(checker.check_tick(tick,checked_at=tick['time']))
            except BaseException as error:errors.append(error)
        with patch.object(self.ledger,'open_trades',side_effect=snapshot(first_open)),patch.object(other,'open_trades',side_effect=snapshot(second_open)):
            threads=[threading.Thread(target=work,args=(checker,)) for checker in (self.checker,TradeChecker(other))]
            try:
                for thread in threads:thread.start()
                for thread in threads:thread.join(5);self.assertFalse(thread.is_alive())
                self.assertEqual(errors,[]);flat=[event for batch in results for event in batch]
                self.assertEqual(flat.count((self.tid,'BREAKEVEN_ELIGIBLE')),1);self.assertEqual(flat.count((self.tid,'PARTIAL_2R_ELIGIBLE')),1)
                self.assertEqual(self.counts(),(1,2,1))
            finally:
                for thread in threads:thread.join(5)
                other.close()

    def test_trade_closed_after_snapshot_cannot_add_monitor_or_events(self):
        original=self.ledger.open_trades
        def snapshot():
            rows=original();self.ledger.close_trade(self.tid,'ERROR',0.,0.,'fixture');return rows
        with patch.object(self.ledger,'open_trades',side_effect=snapshot):self.assertEqual(self.check(),[])
        self.assertEqual(self.counts(),(0,0,0))

    def test_event_interrupt_rolls_back_entire_observation(self):
        error=KeyboardInterrupt('event interrupt')
        with self.error_on_event(error=error):
            try:self.check()
            except BaseException as seen:self.assertIs(seen,error)
            else:self.fail('expected interrupt')
        self.assertEqual(self.counts(),(0,0,0));self.assertIsNone(self.ledger.unavailable_reason)

    def test_failed_watermark_write_rolls_back_observation(self):
        with patch.object(self.ledger,'_store_quote_watermark',side_effect=OSError('watermark')):
            with self.assertRaises(OSError):self.check()
        self.assertEqual(self.counts(),(0,0,0))

    def test_early_commit_failure_leaves_no_check_or_event(self):
        fault=FaultConnection(self.ledger.db);fault.commit_mode='before';self.ledger.db=fault
        with self.assertRaises(OSError):self.check(self.tick(102.2))
        self.assertEqual(self.counts(),(0,0,0));self.assertIsNotNone(self.ledger.unavailable_reason)

    def test_late_commit_error_persists_check_and_milestones_together(self):
        fault=FaultConnection(self.ledger.db);fault.commit_mode='after';self.ledger.db=fault
        with self.assertRaises(OSError):self.check(self.tick(102.2))
        self.assertEqual(self.counts(),(1,2,1));self.assertIsNotNone(self.ledger.unavailable_reason)

    def test_infinite_existing_mfe_cannot_be_persisted_as_valid_check(self):
        self.raw('UPDATE trades SET mfe_r=? WHERE id=?',(float('inf'),self.tid))
        with self.assertRaises(ValueError):self.ledger.update_check(self.tid,100.5,.5,0.,'MONITOR',observed_at=self.base)
        self.assertEqual(self.counts(),(0,0,0))

    def test_infinite_existing_mae_cannot_be_persisted_as_valid_check(self):
        self.raw('UPDATE trades SET mae_r=? WHERE id=?',(float('inf'),self.tid))
        with self.assertRaises(ValueError):self.ledger.update_check(self.tid,100.5,.5,0.,'MONITOR',observed_at=self.base)
        self.assertEqual(self.counts(),(0,0,0))

    def test_negative_existing_peak_is_not_silently_healed(self):
        self.raw('UPDATE trades SET mfe_r=-1 WHERE id=?',(self.tid,))
        with self.assertRaises(ValueError):self.ledger.update_check(self.tid,100.5,.5,0.,'MONITOR',observed_at=self.base)
        self.assertEqual(self.raw('SELECT mfe_r FROM trades'),[(-1.,)]);self.assertEqual(self.counts(),(0,0,0))

    def test_text_nan_existing_peak_is_rejected(self):
        self.raw("UPDATE trades SET mfe_r='nan' WHERE id=?",(self.tid,))
        with self.assertRaises(ValueError):self.ledger.update_check(self.tid,100.5,.5,0.,'MONITOR',observed_at=self.base)
        self.assertEqual(self.counts(),(0,0,0))

    def test_python_parseable_text_peak_is_not_accepted_by_sqlite_max(self):
        self.raw("UPDATE trades SET mfe_r='1_0' WHERE id=?",(self.tid,))
        self.assertEqual(self.raw('SELECT typeof(mfe_r) FROM trades'),[('text',)])
        with self.assertRaises(ValueError):self.ledger.update_check(self.tid,100.5,20.,0.,'MONITOR',observed_at=self.base)
        self.assertEqual(self.counts(),(0,0,0));self.assertEqual(self.raw('SELECT mfe_r FROM trades'),[('1_0',)])

    def test_legacy_null_peak_defaults_remain_supported(self):
        self.raw('UPDATE trades SET mfe_r=NULL,mae_r=NULL WHERE id=?',(self.tid,))
        self.assertIs(self.ledger.update_check(self.tid,100.5,.5,0.,'MONITOR',observed_at=self.base),True)
        self.assertEqual(self.raw('SELECT mfe_r,mae_r FROM trades'),[(.5,0.)]);self.assertEqual(self.counts(),(1,0,1))

    def test_legacy_update_check_keeps_boolean_and_no_implicit_events(self):
        self.assertIs(self.ledger.update_check(self.tid,102.2,2.2,0.,'MONITOR',observed_at=self.base),True)
        self.assertIs(self.ledger.update_check(self.tid,102.2,2.2,0.,'MONITOR',observed_at=self.base),False)
        self.assertEqual(self.counts(),(1,0,1))

    @unittest.skipUnless(HAS_ACK,'new atomic acknowledgement API absent in baseline')
    def test_atomic_acknowledgement_is_immutable_and_duplicate_is_empty(self):
        result=self.ledger.record_management_check(self.tid,102.2,2.2,0.,'MONITOR',observed_at=self.base)
        self.assertTrue(result.updated);self.assertEqual(result.event_types,('BREAKEVEN_ELIGIBLE','PARTIAL_2R_ELIGIBLE'))
        with self.assertRaises(FrozenInstanceError):result.updated=False
        duplicate=self.ledger.record_management_check(self.tid,102.2,2.2,0.,'MONITOR',observed_at=self.base)
        self.assertFalse(duplicate.updated);self.assertEqual(duplicate.event_types,())

    def test_check_and_two_milestones_use_one_commit(self):
        fault=FaultConnection(self.ledger.db);self.ledger.db=fault
        self.check(self.tick(102.2));self.assertEqual(fault.commit_calls,1);self.assertEqual(self.counts(),(1,2,1))

    def test_sell_milestones_keep_ask_side_accounting(self):
        self.ledger.close_trade(self.tid,'ERROR',0.,0.,'fixture replacement')
        p=SimpleNamespace(**vars(self.p));p.name='sell';p.signal='SELL';p.stop_loss=101.;p.take_profit=96.
        plan=SimpleNamespace(**vars(self.plan));plan.stop_loss=101.;plan.take_profit=96.
        sid=self.ledger.record_signal('XAUUSD',p,plan,{});tid=self.ledger.open_paper_trade(sid,'XAUUSD',p,plan)
        tick={'bid':97.8,'ask':98.,'time':datetime.now(timezone.utc),'symbol':'XAUUSD'}
        self.assertEqual(self.check(tick),[(tid,'BREAKEVEN_ELIGIBLE'),(tid,'PARTIAL_2R_ELIGIBLE'),(tid,'MONITOR')])
        self.assertEqual(self.raw('SELECT mfe_r,current_price FROM trades WHERE id=?',(tid,)),[(2.,98.)])
