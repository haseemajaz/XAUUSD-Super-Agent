import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from trade_ledger import TradeLedger
from trade_checker import TradeChecker
from risk_manager import RiskManager
from fixtures.signal_builders import pattern as risk_pattern, SPEC
import test_v2513_operational_boundaries as legacy_fixtures

UTC=timezone.utc
A='a'*64
B='b'*64


def pattern(name='ordered'):
    return SimpleNamespace(timeframe='M15',timestamp=datetime.now(UTC),name=name,
        signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=102.)


def plan():
    return SimpleNamespace(approved=True,reason='approved',entry=100.,stop_loss=99.,
        take_profit=102.,lots=.01,risk_amount=5.,risk_pct=.5)


class QuoteOrderingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.ledger=TradeLedger(Path(self.tmp.name)/'ledger.db');self.addCleanup(self.ledger.close)
        self.base=datetime.now(UTC)-timedelta(seconds=5)
        self.tid=self.open_trade('XAUUSD','first')

    def open_trade(self,symbol,name):
        p=pattern(name);rp=plan();sid=self.ledger.record_signal(symbol,p,rp,{})
        tid=self.ledger.open_paper_trade(sid,symbol,p,rp)
        self.ledger.db.execute('UPDATE trades SET opened_utc=? WHERE id=?',((self.base-timedelta(seconds=10)).isoformat(),tid));self.ledger.db.commit()
        return tid

    def row(self,tid=None):
        return self.ledger.db.execute('SELECT * FROM trades WHERE id=?',(self.tid if tid is None else tid,)).fetchone()

    def tick(self,price,seconds=0,symbol='XAUUSD'):
        return {'bid':price,'ask':price+.2,'time':self.base+timedelta(seconds=seconds),'symbol':symbol}

    def test_out_of_order_stop_does_not_close_trade(self):
        checker=TradeChecker(self.ledger)
        checker.check_tick(self.tick(101.,1))
        self.assertEqual(checker.check_tick(self.tick(98.,0)),[])
        self.assertEqual(self.row()['status'],'OPEN')
        self.assertEqual(self.row()['current_price'],101.)

    def test_late_monitor_does_not_replace_current_price(self):
        checker=TradeChecker(self.ledger)
        checker.check_tick(self.tick(101.,1));checker.check_tick(self.tick(100.2,0))
        self.assertEqual(self.row()['current_price'],101.)

    def test_duplicate_observation_is_not_another_check(self):
        checker=TradeChecker(self.ledger);tick=self.tick(101.,1)
        checker.check_tick(tick);self.assertEqual(checker.check_tick(tick),[])
        self.assertEqual(self.ledger.db.execute('SELECT COUNT(*) FROM trade_checks').fetchone()[0],1)

    def test_conflicting_same_time_quote_rejected(self):
        checker=TradeChecker(self.ledger);checker.check_tick(self.tick(101.,1))
        with self.assertRaises(ValueError):checker.check_tick(self.tick(98.,1))
        self.assertEqual(self.row()['status'],'OPEN')

    def test_foreign_symbol_quote_cannot_close_trade(self):
        TradeChecker(self.ledger).check_tick(self.tick(103.,1,'EURUSD'))
        self.assertEqual(self.row()['status'],'OPEN')

    def test_multi_symbol_requires_explicit_quote_symbol(self):
        other=self.open_trade('EURUSD','other')
        with self.assertRaises(ValueError):TradeChecker(self.ledger).check_tick({'bid':103.,'ask':103.2})
        self.assertEqual(self.row()['status'],'OPEN');self.assertEqual(self.row(other)['status'],'OPEN')

    def test_quote_only_updates_matching_symbol(self):
        other=self.open_trade('EURUSD','other')
        TradeChecker(self.ledger).check_tick(self.tick(103.,1))
        self.assertEqual(self.row()['status'],'WIN');self.assertEqual(self.row(other)['status'],'OPEN')

    def test_boolean_quote_rejected(self):
        import numpy as np
        for value in (True,np.bool_(True)):
            with self.assertRaises(ValueError):TradeChecker(self.ledger).check_tick({'bid':value,'ask':100.2})
        self.assertEqual(self.row()['status'],'OPEN')

    def test_submicrosecond_observations_are_explicitly_rejected(self):
        import pandas as pd
        stamp=pd.Timestamp(self.base).floor('s')+pd.Timedelta(nanoseconds=1)
        with self.assertRaises(ValueError):
            self.ledger.update_check(self.tid,101.,1.,0.,'MONITOR',observed_at=stamp)

    def test_atomic_close_obeys_persisted_watermark(self):
        stamp=self.base+timedelta(seconds=1)
        self.assertTrue(self.ledger.update_check(self.tid,101.,1.,0.,'MONITOR',observed_at=stamp))
        self.assertFalse(self.ledger.close_trade(self.tid,'LOSS',98.,-2.,'late',observed_at=self.base))
        self.assertEqual(self.row()['status'],'OPEN')

    def test_timestamp_free_override_of_tracked_quote_rejected(self):
        self.ledger.update_check(self.tid,101.,1.,0.,'MONITOR',observed_at=self.base)
        with self.assertRaises(ValueError):self.ledger.close_trade(self.tid,'LOSS',98.,-2.,'unfenced')

    def test_watermark_survives_reopen(self):
        self.ledger.update_check(self.tid,101.,1.,0.,'MONITOR',observed_at=self.base+timedelta(seconds=1))
        other=TradeLedger(self.ledger.path)
        try:
            self.assertFalse(other.update_check(self.tid,100.,0.,0.,'MONITOR',observed_at=self.base))
        finally:other.close()
        self.assertEqual(self.row()['current_price'],101.)


class BrokerPrecisionTests(unittest.TestCase):
    def module(self):return legacy_fixtures.BrokerAndPortfolioBoundaryTests().feed_module()

    def test_millisecond_timestamp_is_preserved(self):
        module,stub=self.module();sec=1700000000
        stub.terminal_info=lambda:SimpleNamespace(connected=True)
        stub.symbol_info_tick=lambda sym:SimpleNamespace(bid=100.,ask=100.2,time=sec,time_msc=sec*1000+123)
        feed=module.MT5Feed();feed._connected=True;feed._symbol_ok=True
        tick=feed.get_tick();self.assertEqual(tick['time'].microsecond,123000)
        self.assertEqual(tick['symbol'],'XAUUSD')

    def test_malformed_or_inconsistent_millisecond_times_rejected(self):
        module,_=self.module()
        for msc in (0,True,float('nan'),1700000000123.5,1700000001123):
            with self.subTest(msc=msc):
                self.assertFalse(module.valid_broker_tick(SimpleNamespace(bid=100.,ask=100.2,time=1700000000,time_msc=msc)))

    def test_boolean_broker_price_rejected(self):
        module,_=self.module()
        self.assertFalse(module.valid_broker_tick(SimpleNamespace(bid=True,ask=100.2,time=1700000000)))

    def test_disconnected_terminal_object_is_not_connected(self):
        module,stub=self.module();stub.terminal_info=lambda:SimpleNamespace(connected=False)
        feed=module.MT5Feed();feed._connected=True
        with patch.object(feed,'connect',return_value=False):self.assertFalse(feed.ensure_connected())

    def test_midpoint_does_not_overflow(self):
        module,stub=self.module();stub.terminal_info=lambda:SimpleNamespace(connected=True)
        stub.symbol_info_tick=lambda sym:SimpleNamespace(bid=1e308,ask=1.7e308,time=1700000000)
        feed=module.MT5Feed();feed._connected=True;feed._symbol_ok=True
        import math
        self.assertTrue(math.isfinite(feed.get_tick()['mid']))


class RuntimeProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.ledger=TradeLedger(Path(self.tmp.name)/'ledger.db');self.addCleanup(self.ledger.close)

    def test_profile_persists_and_rejects_other_account(self):
        self.assertTrue(self.ledger.bind_runtime_profile(A,'XAUUSD'))
        self.assertFalse(self.ledger.bind_runtime_profile(A,'XAUUSD'))
        with self.assertRaises(ValueError):self.ledger.bind_runtime_profile(B,'XAUUSD')
        other=TradeLedger(self.ledger.path)
        try:
            with self.assertRaises(ValueError):other.bind_runtime_profile(B,'XAUUSD')
        finally:other.close()

    def test_profile_rejects_symbol_switch(self):
        self.ledger.bind_runtime_profile(A,'XAUUSD')
        with self.assertRaises(ValueError):self.ledger.bind_runtime_profile(A,'GOLDm')

    def test_legacy_history_needs_explicit_adoption(self):
        self.ledger.record_signal('XAUUSD',pattern(),plan(),{})
        with self.assertRaises(ValueError):self.ledger.bind_runtime_profile(A,'XAUUSD')
        self.assertTrue(self.ledger.bind_runtime_profile(A,'XAUUSD',allow_legacy=True))

    def test_owned_profile_requires_matching_signal_context(self):
        self.ledger.bind_runtime_profile(A,'XAUUSD')
        with self.assertRaises(ValueError):self.ledger.record_signal('XAUUSD',pattern(),plan(),{})
        context={'runtime_profile':{'account_identity_sha256':A,'symbol':'XAUUSD'}}
        sid=self.ledger.record_signal('XAUUSD',pattern(),plan(),context,live_tick={'symbol':'XAUUSD','bid':100.,'ask':100.2,'time':datetime.now(UTC)})
        self.assertIsNotNone(sid)

    def test_account_fingerprint_is_distinct_and_no_raw_login(self):
        from runtime_identity import account_fingerprint
        source={'login':42,'server':'Demo','company':'Broker','currency':'USD'}
        first=account_fingerprint(source);source['login']=43
        self.assertNotEqual(first,account_fingerprint(source));self.assertEqual(len(first),64)

    def test_account_change_and_missing_identity_are_rejected(self):
        from runtime_identity import require_same_account
        with self.assertRaises(ValueError):require_same_account({'account_identity_sha256':A},{'account_identity_sha256':B})
        with self.assertRaises(ValueError):require_same_account({}, {'account_identity_sha256':A})

    def test_risk_state_owner_prevents_cross_account_reuse(self):
        path=Path(self.tmp.name)/'risk.json';manager=RiskManager(state_path=path)
        manager.bind_account_identity(A,10000)
        self.assertTrue(manager.build_plan(risk_pattern(),symbol='XAUUSD',equity=10000,spread=.2,symbol_spec=SPEC).approved)
        other=RiskManager(state_path=path)
        with self.assertRaises(ValueError):other.bind_account_identity(B,10000)
        self.assertEqual(json.loads(path.read_text())['account_identity_sha256'],A)

    def test_legacy_risk_adoption_preserves_loss_anchor(self):
        path=Path(self.tmp.name)/'risk.json';manager=RiskManager(state_path=path)
        manager.build_plan(risk_pattern(),symbol='XAUUSD',equity=10000,spread=.2,symbol_spec=SPEC)
        with self.assertRaises(ValueError):manager.bind_account_identity(A,9700)
        manager.bind_account_identity(A,9700,allow_legacy=True)
        self.assertEqual(json.loads(path.read_text())['day_start_equity'],10000)
        self.assertFalse(manager.build_plan(risk_pattern(),symbol='XAUUSD',equity=9700,spread=.2,symbol_spec=SPEC).approved)

    def test_unbound_manager_cannot_consume_owned_anchor(self):
        path=Path(self.tmp.name)/'risk.json';manager=RiskManager(state_path=path);manager.bind_account_identity(A,10000)
        other=RiskManager(state_path=path)
        self.assertFalse(other.build_plan(risk_pattern(),symbol='XAUUSD',equity=10000,spread=.2,symbol_spec=SPEC).approved)




def scanner_harness():
    import ast,math
    import runtime_identity
    source=Path(__file__).resolve().parents[1]/'scanner.py'
    module=ast.parse(source.read_text())
    scanner=next(node for node in module.body if isinstance(node,ast.ClassDef) and node.name=='XAUUSDScanner')
    methods=[node for node in scanner.body if isinstance(node,ast.FunctionDef) and node.name in {'_validate_runtime_account','_loop'}]
    wrapper=ast.ClassDef(name='Harness',bases=[],keywords=[],body=methods,decorator_list=[])
    tree=ast.fix_missing_locations(ast.Module(body=[wrapper],type_ignores=[]))
    scope={'math':math,'validate_identity_digest':runtime_identity.validate_identity_digest,
        'require_same_account':runtime_identity.require_same_account,'datetime':datetime,'timezone':UTC,
        'time':SimpleNamespace(time=lambda:0.,sleep=lambda _:None)}
    from scope_builder import merge_scope
    exec(compile(tree,str(source),'exec'),merge_scope(scope))
    return scope['Harness']()


class IntegrationRecoveryTests(unittest.TestCase):
    def test_scanner_guard_initializes_then_detects_missing_owned_anchor(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                harness=scanner_harness();harness.ledger=ledger
                path=Path(folder)/'risk.json';harness.risk=RiskManager(state_path=path)
                harness.feed=SimpleNamespace(symbol='XAUUSD');harness.cfg={'allow_legacy_profile_binding':False}
                account={'account_identity_sha256':A,'equity':10000}
                self.assertEqual(harness._validate_runtime_account(account),A)
                self.assertEqual(harness._validate_runtime_account(account),A)
                path.unlink()
                with self.assertRaises(ValueError):harness._validate_runtime_account(account)
                self.assertFalse(path.exists())
            finally:ledger.close()

    def test_account_switch_aborts_scanner_before_checker(self):
        harness=scanner_harness();harness._running=True;harness._scan_errors=0
        harness._flush_audit_outbox=lambda:None;calls=[];observations=[]
        def get_account():
            observations.append(True)
            if len(observations)==2:harness._running=False;return {'account_identity_sha256':B}
            return {'account_identity_sha256':A}
        harness.feed=SimpleNamespace(get_account=get_account,get_tick=lambda:{'bid':100.,'ask':100.2,'time':datetime.now(UTC),'symbol':'XAUUSD'})
        harness.health=SimpleNamespace(error=lambda:calls.append('error'))
        harness.checker=SimpleNamespace(check_tick=lambda tick:calls.append('checker'))
        # v2.5.157 Bundle C (audit I1): the deliberate abort's
        # traceback is a real operator diagnostic in production
        # (scanner._loop's generic handler prints it), but in
        # this test it is expected noise — GitHub's problem
        # matcher turns the printed ValueError into a CI error
        # annotation on an otherwise green run. Capture stderr
        # here so the deliberate traceback never prints; the
        # production handler is untouched. The assertion pins
        # the capture itself: the traceback must land in the
        # buffer (if the redirect were dropped it would print
        # to the suite log instead, and if the production
        # diagnostic were silenced the buffer would be empty).
        captured=io.StringIO()
        with redirect_stderr(captured):
            harness._loop()
        self.assertEqual(calls,['error'])
        self.assertIn("Traceback",captured.getvalue())

    def test_failed_close_rolls_back_watermark(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                tid=ledger.open_paper_trade(sid,'XAUUSD',p,rp);stamp=datetime.now(UTC)
                ledger.update_check(tid,101.,1.,0.,'MONITOR',observed_at=stamp)
                with patch.object(ledger,'_enqueue_audit',side_effect=RuntimeError('failed queue')):
                    with self.assertRaises(RuntimeError):ledger.close_trade(tid,'LOSS',98.,-2.,'stop',observed_at=stamp+timedelta(seconds=1))
                self.assertEqual(ledger.open_trades()[0]['current_price'],101.)
                row=ledger.db.execute('SELECT observed_utc FROM trade_quote_watermarks WHERE trade_id=?',(tid,)).fetchone()
                self.assertEqual(row[0],stamp.isoformat())
            finally:ledger.close()

    def test_schema_two_backup_and_upgrade_preserve_trade(self):
        import sqlite3
        from trade_ledger import SCHEMA_VERSION
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ledger.db';ledger=TradeLedger(path)
            p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
            tid=ledger.open_paper_trade(sid,'XAUUSD',p,rp)
            ledger.db.execute('DROP TABLE runtime_profile');ledger.db.execute('DROP TABLE trade_quote_watermarks')
            ledger.db.execute('PRAGMA user_version=2');ledger.db.commit();ledger.close()
            ledger=TradeLedger(path)
            try:
                self.assertEqual(ledger.db.execute('PRAGMA user_version').fetchone()[0],SCHEMA_VERSION)
                self.assertEqual(ledger.open_trades()[0]['id'],tid)
                self.assertIsNone(ledger.get_runtime_profile())
                backup=sqlite3.connect(ledger.migration_backup_path)
                try:
                    self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0],2)
                    self.assertIsNone(backup.execute("SELECT name FROM sqlite_master WHERE name='runtime_profile'").fetchone())
                finally:backup.close()
            finally:ledger.close()

    def test_boolean_saved_anchor_is_not_valid_equity(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'risk.json';path.write_text(json.dumps({'day':datetime.now(UTC).date().isoformat(),'day_start_equity':True}))
            manager=RiskManager(state_path=path)
            self.assertFalse(manager.build_plan(risk_pattern(),symbol='XAUUSD',equity=10000,spread=.2,symbol_spec=SPEC).approved)

    def test_bound_profile_and_signal_guard_are_atomic_across_connections(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ledger.db';first=TradeLedger(path);second=TradeLedger(path)
            try:
                first.bind_runtime_profile(A,'XAUUSD')
                with self.assertRaises(ValueError):second.record_signal('XAUUSD',pattern(),plan(),{'runtime_profile':{'account_identity_sha256':B,'symbol':'XAUUSD'}})
                self.assertEqual(first.db.execute('SELECT COUNT(*) FROM signals').fetchone()[0],0)
            finally:first.close();second.close()





class WebAndDeploymentBoundaryTests(unittest.TestCase):
    def web_abort(self,before,after):
        import ast,threading,time
        from runtime_identity import require_same_account, require_fresh_tick
        source=Path(__file__).resolve().parents[1]/'server.py'
        module=ast.parse(source.read_text());nodes=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name in {'scanner_loop','_invalidate_live_state','_publish_live_cycle'}]
        stop=threading.Event();calls=[];observations=[]
        def get_account():
            observations.append(True)
            if len(observations)==2:stop.set();return after
            return before
        feed=SimpleNamespace(symbol='XAUUSD',connect=lambda:True,get_account=get_account,
            get_tick=lambda:{'bid':100.,'ask':100.2,'mid':100.1,'symbol':'XAUUSD','time':datetime.now(UTC)},
            get_ohlcv=lambda *a,**kw:calls.append('ohlcv'),disconnect=lambda:calls.append('disconnect'))
        state={'connected':True,'signals':[{'name':'old'}],'candles':{'M1':[1]}}
        charts={'M1':[{'o':100.}]}
        scope={'MT5_AVAILABLE':True,'MT5Feed':lambda _:feed,'app_stop_event':stop,
            'state_lock':threading.Lock(),'chart_store_lock':threading.Lock(),'state':state,
            'chart_store':charts,'datetime':datetime,'timezone':UTC,'time':time,'require_same_account':require_same_account,'require_fresh_tick':require_fresh_tick}
        from scope_builder import merge_scope
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodes,type_ignores=[])),str(source),'exec'),merge_scope(scope))
        # v2.5.157 Bundle C (audit I1): as in the scanner abort
        # test above — the deliberate account-switch traceback
        # is a real operator diagnostic in production
        # (server.scanner_loop's generic handler prints it),
        # but in this test it is expected noise that GitHub's
        # problem matcher turns into a CI error annotation.
        # Capture stderr so it never prints; the production
        # handler is untouched. The assertion pins the capture
        # itself (see above). Covers both web abort tests,
        # which share this helper.
        captured=io.StringIO()
        with redirect_stderr(captured):
            scope['scanner_loop']()
        self.assertIn("Traceback",captured.getvalue())
        self.assertFalse(state['connected']);self.assertEqual(state['signals'],[])
        self.assertEqual(charts,{});self.assertNotIn('ohlcv',calls)
        return state

    def test_web_account_switch_clears_published_live_packets(self):
        state=self.web_abort({'account_identity_sha256':A},{'account_identity_sha256':B})
        self.assertIn('identity changed',state['error'])

    def test_web_missing_account_cannot_leave_live_signals_connected(self):
        state=self.web_abort({}, {})
        self.assertTrue(state['error'])

    def test_export_retains_validated_fingerprint_not_login(self):
        from analysis_export import build_export_snapshot
        result=build_export_snapshot(symbol='XAUUSD',df_map={},filtered={},
            intelligence=None,radar=None,candle_matrix=None,fib_fvg=None,
            source_metadata={'provider':'MT5','account_identity_sha256':A,'login':42})
        self.assertEqual(result['source']['account_identity_sha256'],A)
        self.assertNotIn('login',result['source'])
        with self.assertRaises(ValueError):build_export_snapshot(symbol='XAUUSD',df_map={},filtered={},
            intelligence=None,radar=None,candle_matrix=None,fib_fvg=None,
            source_metadata={'account_identity_sha256':'invalid'})

    def test_feed_account_is_fresh_finite_and_pseudonymous(self):
        module,stub=legacy_fixtures.BrokerAndPortfolioBoundaryTests().feed_module()
        account=SimpleNamespace(login=42,server='Demo',company='Broker',currency='USD',
            balance=10000.,equity=10000.,margin=0.,margin_free=10000.,profit=0.,leverage=100)
        stub.terminal_info=lambda:SimpleNamespace(connected=True);stub.account_info=lambda:account
        feed=module.MT5Feed();feed._connected=True
        result=feed.get_account();self.assertEqual(len(result['account_identity_sha256']),64)
        self.assertNotIn('login',result)
        account.equity=True;self.assertEqual(feed.get_account(),{})
        account.equity=10000.;account.margin=float('nan');self.assertEqual(feed.get_account(),{})
        account.margin=0.;account.equity=0.
        self.assertEqual(feed.get_account()['equity'],0.)

    def test_cli_exposes_profile_and_coverage_settings(self):
        import ast,argparse,sys
        source=Path(__file__).resolve().parents[1]/'scanner.py'
        node=next(n for n in ast.parse(source.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='parse_args')
        scope={'argparse':argparse};exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),str(source),'exec'),scope)
        with patch.object(sys,'argv',['scanner.py','--audit-log','audit.jsonl','--risk-state','risk.json','--adopt-legacy-profile','--news-require-coverage','--news-fail-closed']):
            args=scope['parse_args']()
        self.assertIs(args.adopt_legacy_profile,True);self.assertIs(args.news_require_coverage,True)
        self.assertEqual(args.risk_state,'risk.json');self.assertEqual(args.audit_log,'audit.jsonl')





class HorizonAndFreshnessTests(unittest.TestCase):
    def test_post_horizon_target_is_censored_not_a_win(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                tid=ledger.open_paper_trade(sid,'XAUUSD',p,rp);now=datetime.now(UTC)
                ledger.db.execute('UPDATE trades SET opened_utc=? WHERE id=?',((now-timedelta(hours=25)).isoformat(),tid));ledger.db.commit()
                TradeChecker(ledger).check_tick({'bid':103.,'ask':103.2,'time':now,'symbol':'XAUUSD'},checked_at=now)
                self.assertEqual(ledger.db.execute('SELECT status FROM trades WHERE id=?',(tid,)).fetchone()[0],'EXPIRED')
                self.assertEqual(ledger.summary()['completed'],0)
            finally:ledger.close()

    def test_in_horizon_target_survives_late_processing(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                tid=ledger.open_paper_trade(sid,'XAUUSD',p,rp);now=datetime.now(UTC)
                opened=now-timedelta(hours=24)+timedelta(seconds=2)
                ledger.db.execute('UPDATE trades SET opened_utc=? WHERE id=?',(opened.isoformat(),tid));ledger.db.commit()
                TradeChecker(ledger).check_tick({'bid':103.,'ask':103.2,'time':now,'symbol':'XAUUSD'},checked_at=now+timedelta(seconds=5))
                self.assertEqual(ledger.db.execute('SELECT status FROM trades WHERE id=?',(tid,)).fetchone()[0],'WIN')
            finally:ledger.close()

    def test_positive_censored_mark_cannot_reset_weekly_loss_cap(self):
        from portfolio_risk import PortfolioRiskGuard
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                ids=[]
                for name in ('loss','expired'):
                    p=pattern(name);rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                    ids.append(ledger.open_paper_trade(sid,'XAUUSD',p,rp))
                ledger.close_trade(ids[0],'LOSS',90.,-10.,'loss')
                ledger.close_trade(ids[1],'EXPIRED',120.,20.,'censored mark')
                decision=PortfolioRiskGuard(ledger).evaluate(plan())
                self.assertFalse(decision.allowed);self.assertEqual(decision.weekly_pnl_pct,-5.)
            finally:ledger.close()

    def test_web_freshness_guard_rejects_old_future_or_naive_ticks(self):
        from runtime_identity import require_fresh_tick
        now=datetime.now(UTC)
        for stamp in (now-timedelta(minutes=2),now+timedelta(minutes=2),now.replace(tzinfo=None)):
            with self.assertRaises(ValueError):require_fresh_tick({'time':stamp},as_of=now)
        self.assertEqual(require_fresh_tick({'time':now},as_of=now),now)



if __name__=='__main__':unittest.main()
