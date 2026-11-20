"""Paper-only synthetic regressions; not real MT5 execution validation."""
import ast
import json
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from audit_log import AuditLogger
from portfolio_risk import PortfolioRiskGuard
from runtime_identity import require_fresh_tick
from trade_ledger import TradeLedger

UTC=timezone.utc


class AdmissionLineageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.ledger=TradeLedger(self.root/'ledger.db');self.addCleanup(self.ledger.close)
        self.now=datetime.now(UTC);self.clock=[self.now]
        self.ledger.bind_runtime_profile('a'*64,'XAUUSD')
        self.p=SimpleNamespace(timeframe='M5',timestamp=self.now-timedelta(minutes=1),name='live-fixture',signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=102.)
        self.plan=SimpleNamespace(approved=True,reason='ok',entry=100.,stop_loss=99.,take_profit=102.,lots=.01,risk_amount=5.,risk_pct=.5)
        self.context={'runtime_profile':{'account_identity_sha256':'a'*64,'symbol':'XAUUSD'}}
        self.tick={'symbol':'XAUUSD','bid':100.,'ask':100.2,'time':self.now}
        self.sid=self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context,live_tick=self.tick)
        clock=self.clock
        class Clock(datetime):
            @classmethod
            def now(cls,tz=None):return clock[0] if tz is not None else clock[0].replace(tzinfo=None)
        self.Clock=Clock

    def admit(self,guard=None):
        with patch('trade_ledger.datetime',self.Clock):
            return self.ledger.admit_paper_trade(self.sid,'XAUUSD',self.p,self.plan,portfolio_guard=guard)

    def saved(self):return dict(self.ledger.db.execute('SELECT * FROM signals WHERE signal_id=?',(self.sid,)).fetchone())
    def context_saved(self):return json.loads(self.saved()['context_json'])
    def mutate(self,key,value,remove=False):
        context=self.context_saved()
        if remove:context.pop(key,None)
        else:context[key]=value
        self.ledger.db.execute('UPDATE signals SET context_json=? WHERE signal_id=?',(json.dumps(context),self.sid));self.ledger.db.commit()
    def outbox_count(self):return self.ledger.db.execute('SELECT COUNT(*) FROM audit_outbox').fetchone()[0]

    def test_live_owned_approval_requires_explicit_quote(self):
        self.p.name='missing-quote'
        with self.assertRaisesRegex(ValueError,'live_tick'):
            self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context)
        self.assertEqual(self.ledger.db.execute('SELECT COUNT(*) FROM signals').fetchone()[0],1)

    def test_quote_metadata_is_reserved(self):
        with self.assertRaisesRegex(ValueError,'reserved'):
            self.ledger.record_signal('XAUUSD',self.p,self.plan,{**self.context,'ledger_live_quote':{}},live_tick=self.tick)

    def test_numpy_boolean_quote_rejected(self):
        import numpy as np
        for field in ('bid','ask'):
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context,live_tick={**self.tick,field:np.bool_(True)})
    def test_numpy_boolean_plan_numeric_fields_rejected(self):
        import numpy as np
        for field in ('entry','lots','risk_amount','risk_pct'):
            plan=SimpleNamespace(**vars(self.plan));setattr(plan,field,np.bool_(True))
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.ledger.record_signal('XAUUSD',self.p,plan,self.context,live_tick=self.tick)
    def test_submicrosecond_quote_timestamp_rejected(self):
        import pandas as pd
        stamp=pd.Timestamp(self.now).floor('s')+pd.Timedelta(nanoseconds=1)
        with self.assertRaisesRegex(ValueError,'microsecond'):
            self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context,live_tick={**self.tick,'time':stamp})

    def test_saved_quote_is_exact_broker_observation(self):
        quote=self.context_saved()['ledger_live_quote']
        self.assertEqual(quote['observed_utc'],self.now.isoformat());self.assertEqual(quote['bid'],100.)
        self.assertEqual(quote['policy'],'BROKER_QUOTE_30S_V1')

    def test_old_owned_pending_approval_missing_quote_is_denied_and_audited(self):
        self.mutate('ledger_live_quote',None,remove=True);before=self.outbox_count()
        result=self.admit();self.assertIsNone(result.trade_id)
        self.assertFalse(result.context['paper_admission']['admitted'])
        self.assertIn('fresh bound',result.context['paper_admission']['reason'])
        self.assertEqual(self.context_saved(),result.context);self.assertEqual(self.outbox_count(),before+1)

    def test_expired_pending_quote_denied_inside_transaction(self):
        self.clock[0]+=timedelta(seconds=31);result=self.admit()
        self.assertIsNone(result.trade_id);self.assertEqual(len(self.ledger.open_trades()),0)
        self.assertFalse(self.ledger.db.in_transaction)

    def test_quote_expiration_boundary(self):
        signal=self.saved();context=self.context_saved()
        self.assertIsNone(self.ledger._live_admission_reason(signal,context,self.now+timedelta(seconds=30)))
        self.assertIsNotNone(self.ledger._live_admission_reason(signal,context,self.now+timedelta(seconds=30,microseconds=1)))

    def test_future_quote_after_clock_rollback_is_denied(self):
        self.clock[0]-=timedelta(seconds=2);self.assertIsNone(self.admit().trade_id)

    def test_crossed_persisted_quote_denied(self):
        quote=self.context_saved()['ledger_live_quote'];quote['ask']=99.;self.mutate('ledger_live_quote',quote)
        self.assertIsNone(self.admit().trade_id)

    def test_nonfinite_persisted_quote_denied(self):
        quote=self.context_saved()['ledger_live_quote'];quote['bid']='NaN';self.mutate('ledger_live_quote',quote)
        self.assertIsNone(self.admit().trade_id)

    def test_boolean_persisted_quote_denied(self):
        quote=self.context_saved()['ledger_live_quote'];quote['ask']=True;self.mutate('ledger_live_quote',quote)
        self.assertIsNone(self.admit().trade_id)

    def test_naive_persisted_quote_denied(self):
        quote=self.context_saved()['ledger_live_quote'];quote['observed_utc']=self.now.replace(tzinfo=None).isoformat();self.mutate('ledger_live_quote',quote)
        self.assertIsNone(self.admit().trade_id)

    def test_changed_policy_cannot_extend_expiry(self):
        quote=self.context_saved()['ledger_live_quote'];quote['policy']='BROKER_QUOTE_1DAY';self.mutate('ledger_live_quote',quote)
        self.assertIsNone(self.admit().trade_id)

    def test_extra_ttl_field_cannot_extend_expiry(self):
        quote=self.context_saved()['ledger_live_quote'];quote['max_age_seconds']=86400;self.mutate('ledger_live_quote',quote)
        self.assertIsNone(self.admit().trade_id)

    def test_wrong_symbol_quote_denied(self):
        quote=self.context_saved()['ledger_live_quote'];quote['symbol']='EURUSD';self.mutate('ledger_live_quote',quote)
        self.assertIsNone(self.admit().trade_id)

    def test_malformed_quote_shapes_denied(self):
        for value in ({},[],True,'bad'):
            with self.subTest(value=value):
                self.mutate('ledger_live_quote',value);self.assertIsNone(self.admit().trade_id)

    def test_signal_expiry_cannot_be_bypassed_by_fresh_quote(self):
        self.p.timestamp=self.now-timedelta(days=2);self.sid=self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context,live_tick=self.tick)
        result=self.admit();self.assertIsNone(result.trade_id);self.assertIn('expired',result.context['paper_admission']['reason'])

    def test_future_signal_cannot_be_bypassed_by_fresh_quote(self):
        self.p.timestamp=self.now+timedelta(minutes=1);self.sid=self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context,live_tick=self.tick)
        self.assertIsNone(self.admit().trade_id)

    def test_unsupported_live_timeframe_denied(self):
        self.p.timeframe='XYZ';self.sid=self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context,live_tick=self.tick)
        self.assertIsNone(self.admit().trade_id)

    def test_signal_timestamp_corruption_denied(self):
        self.ledger.db.execute('UPDATE signals SET data_time=? WHERE signal_id=?',(self.now.replace(tzinfo=None).isoformat(),self.sid));self.ledger.db.commit()
        # v2.5.23: corrupt identity fails before an admission decision is inferred.
        with self.assertRaisesRegex(ValueError, 'identity'):
            self.admit()
        self.assertEqual(len(self.ledger.open_trades()), 0)

    def test_quote_ages_out_during_portfolio_evaluation(self):
        guard=PortfolioRiskGuard(self.ledger);original=guard._evaluate
        def slow(plan,now):
            result=original(plan,now);self.clock[0]+=timedelta(seconds=31);return result
        with patch.object(guard,'_evaluate',side_effect=slow):result=self.admit(guard)
        self.assertIsNone(result.trade_id);self.assertFalse(result.context['paper_admission']['admitted'])

    def test_signal_ages_out_during_portfolio_evaluation(self):
        self.p.timeframe='M1';self.p.timestamp=self.now-timedelta(seconds=179)
        self.sid=self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context,live_tick=self.tick)
        guard=PortfolioRiskGuard(self.ledger);original=guard._evaluate
        def slow(plan,now):
            result=original(plan,now);self.clock[0]+=timedelta(seconds=2);return result
        with patch.object(guard,'_evaluate',side_effect=slow):self.assertIsNone(self.admit(guard).trade_id)

    def test_quote_age_rechecked_after_real_sqlite_lock_wait(self):
        blocker=sqlite3.connect(self.ledger.path);blocker.execute('BEGIN IMMEDIATE')
        entered=threading.Event();done=threading.Event();values=[]
        def worker():
            entered.set()
            try:values.append(self.admit())
            except Exception as exc:values.append(exc)
            finally:done.set()
        thread=threading.Thread(target=worker);thread.start()
        try:
            self.assertTrue(entered.wait(2));self.assertFalse(done.wait(.1))
            self.clock[0]+=timedelta(seconds=31);blocker.commit();thread.join(5)
            self.assertTrue(done.is_set());self.assertEqual(len(values),1)
            self.assertIsNone(values[0].trade_id);self.assertEqual(len(self.ledger.open_trades()),0)
        finally:
            blocker.rollback();blocker.close();thread.join(5)

    def test_record_quote_rechecked_after_sqlite_lock_wait(self):
        blocker=sqlite3.connect(self.ledger.path);blocker.execute('BEGIN IMMEDIATE');entered=threading.Event();done=threading.Event();values=[]
        p=SimpleNamespace(**vars(self.p));p.name='lock-record'
        def guard(tick,**kwargs):return require_fresh_tick(tick,as_of=self.clock[0])
        def worker():
            entered.set()
            try:values.append(self.ledger.record_signal('XAUUSD',p,self.plan,self.context,live_tick=self.tick))
            except Exception as exc:values.append(exc)
            finally:done.set()
        with patch('trade_ledger.require_fresh_tick',side_effect=guard):
            thread=threading.Thread(target=worker);thread.start()
            try:
                self.assertTrue(entered.wait(2));self.assertFalse(done.wait(.1));self.clock[0]+=timedelta(seconds=31)
                blocker.commit();thread.join(5)
                self.assertTrue(done.is_set());self.assertIsInstance(values[0],ValueError)
                self.assertEqual(self.ledger.db.execute('SELECT COUNT(*) FROM signals').fetchone()[0],1)
            finally:blocker.rollback();blocker.close();thread.join(5)

    def test_expired_quote_can_be_explicitly_redecided_before_open(self):
        self.clock[0]+=timedelta(seconds=31);self.assertIsNone(self.admit().trade_id)
        new_tick={**self.tick,'time':datetime.now(UTC)}
        self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context,live_tick=new_tick)
        self.clock[0]=new_tick['time'];self.assertIsNotNone(self.admit().trade_id)

    def test_invalid_live_tick_inputs_do_not_overwrite_pending_decision(self):
        before=self.saved()
        for changes in ({'symbol':'EURUSD'},{'bid':float('nan')},{'ask':99.},{'bid':True},{'time':self.now-timedelta(days=1)}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context,live_tick={**self.tick,**changes})
            self.assertEqual(self.saved(),before)

    def test_denial_audit_failure_rolls_back_without_opening(self):
        before=self.saved();self.clock[0]+=timedelta(seconds=31)
        with patch.object(self.ledger,'_enqueue_audit',side_effect=RuntimeError('audit queue failed')):
            with self.assertRaises(RuntimeError):self.admit()
        self.assertEqual(self.saved(),before);self.assertFalse(self.ledger.db.in_transaction)
        self.assertEqual(len(self.ledger.open_trades()),0)

    def test_repeat_admission_preserves_original_snapshot_and_outbox(self):
        first=self.admit();before=self.saved();count=self.outbox_count();second=self.admit()
        self.assertIsNotNone(first.trade_id);self.assertIsNone(second.trade_id)
        self.assertEqual(second.context,first.context);self.assertEqual(self.saved(),before);self.assertEqual(self.outbox_count(),count)

    def test_repeat_after_quote_expiry_does_not_revoke_admitted_trade(self):
        first=self.admit();self.clock[0]+=timedelta(days=1);second=self.admit()
        self.assertIsNone(second.trade_id);self.assertEqual(second.context,first.context)
        self.assertEqual(len(self.ledger.open_trades()),1)

    def test_rerecord_blocked_decision_cannot_overwrite_open_trade_lineage(self):
        self.admit();before=self.saved();count=self.outbox_count();self.plan.approved=False
        self.assertEqual(self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context),self.sid)
        self.assertEqual(self.saved(),before);self.assertEqual(self.outbox_count(),count)

    def test_rerecord_changed_levels_cannot_overwrite_open_trade_lineage(self):
        self.admit();before=self.saved();self.p.take_profit=105.;self.plan.take_profit=105.
        self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context,live_tick=self.tick)
        self.assertEqual(self.saved(),before)
        with self.assertRaisesRegex(ValueError,'Plan changed'):self.admit()

    def test_closed_trade_lineage_remains_immutable(self):
        first=self.admit();self.ledger.close_trade(first.trade_id,'WIN',102.,2.,'fixture')
        before=self.saved();count=self.outbox_count();self.plan.approved=False
        self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context)
        self.plan.approved=True;self.assertIsNone(self.admit().trade_id)
        self.assertEqual(self.saved(),before);self.assertEqual(self.outbox_count(),count)

    def test_concurrent_duplicate_attempts_produce_one_admission_event(self):
        values=[];errors=[]
        def worker():
            try:values.append(self.ledger.admit_paper_trade(self.sid,'XAUUSD',self.p,self.plan))
            except Exception as exc:errors.append(exc)
        threads=[threading.Thread(target=worker) for _ in range(8)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(5)
        self.assertFalse(errors);self.assertEqual(len(values),8)
        self.assertEqual(sum(v.trade_id is not None for v in values),1)
        self.assertTrue(all(v.context['paper_admission']['admitted'] for v in values))
        self.assertEqual(self.ledger.db.execute("SELECT COUNT(*) FROM audit_outbox WHERE event_type='signal_decision'").fetchone()[0],1)

    def test_audited_original_decision_survives_repeat_and_close(self):
        first=self.admit();self.admit();self.plan.approved=False
        self.ledger.record_signal('XAUUSD',self.p,self.plan,self.context)
        self.ledger.close_trade(first.trade_id,'WIN',102.,2.,'fixture')
        logger=AuditLogger(self.root/'audit.jsonl');self.ledger.drain_audit_outbox(logger)
        records=AuditLogger.read_verified(logger.path)
        decisions=[r for r in records if r['event_type']=='signal_decision']
        self.assertEqual(len(decisions),1);self.assertTrue(decisions[0]['filter_context']['paper_admission']['admitted'])
        self.assertEqual(sum(r['event_type']=='paper_trade_closed' for r in records),1)


class AdmissionCompatibilityTests(unittest.TestCase):
    def test_offline_unbound_library_calls_retain_compatibility(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                p=SimpleNamespace(timeframe='M5',timestamp=datetime(2020,1,1,tzinfo=UTC),name='offline',signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=102.)
                plan=SimpleNamespace(approved=True,reason='offline',entry=100.,stop_loss=99.,take_profit=102.,lots=.01,risk_amount=5.,risk_pct=.5)
                sid=ledger.record_signal('XAUUSD',p,plan,{})
                self.assertIsNotNone(ledger.admit_paper_trade(sid,'XAUUSD',p,plan).trade_id)
            finally:ledger.close()

    def test_slow_evaluation_crossing_session_blocks_old_portfolio_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                clock=[datetime(2026,10,7,20,59,59,tzinfo=UTC)]
                class Clock(datetime):
                    @classmethod
                    def now(cls,tz=None):return clock[0]
                p=SimpleNamespace(timeframe='M5',timestamp=clock[0],name='session',signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=102.)
                plan=SimpleNamespace(approved=True,reason='ok',entry=100.,stop_loss=99.,take_profit=102.,lots=.01,risk_amount=5.,risk_pct=.5)
                sid=ledger.record_signal('XAUUSD',p,plan,{});guard=PortfolioRiskGuard(ledger);original=guard._evaluate
                def slow(plan,now):
                    result=original(plan,now);clock[0]+=timedelta(seconds=2);return result
                with patch('trade_ledger.datetime',Clock),patch.object(guard,'_evaluate',side_effect=slow):
                    result=ledger.admit_paper_trade(sid,'XAUUSD',p,plan,portfolio_guard=guard)
                self.assertIsNone(result.trade_id);self.assertIn('session/day',result.context['paper_admission']['reason'])
            finally:ledger.close()

    def test_scanner_passes_actual_tick_to_persistence(self):
        root=Path(__file__).resolve().parents[1];tree=ast.parse((root/'scanner.py').read_text())
        call=next(n for n in ast.walk(tree) if isinstance(n,ast.Call) and ast.unparse(n.func)=='self.ledger.record_signal')
        value=next(k.value for k in call.keywords if k.arg=='live_tick')
        self.assertEqual(ast.unparse(value),'tick')


if __name__=='__main__':unittest.main()
