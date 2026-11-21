"""Synthetic/AST integration regressions, not Windows/MT5 broker validation."""
import ast
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pandas as pd
from audit_log import AuditLogger
from health_monitor import HealthMonitor
from live_readiness import candle_readiness, require_live_frames, frame_identity, research_for_frames
from runtime_identity import require_fresh_tick, require_same_account
from signal_lifecycle import evaluate_signal
import test_v2517_startup_hotfix as fixtures

UTC = timezone.utc
NOW = datetime(2026, 10, 7, 12, 0, tzinfo=UTC)


def frame(tf='M5', now=NOW):
    minutes = {'M1': 1, 'M5': 5, 'H1': 60, 'H4': 240, 'D1': 1440, 'W1': 10080}[tf]
    index = pd.date_range(end=pd.Timestamp(now).floor("min")-pd.Timedelta(minutes=minutes), periods=60, freq=f'{minutes}min')
    return pd.DataFrame({'Open':100., 'High':101., 'Low':99., 'Close':100.2, 'Volume':10.}, index=index)


class LiveFrameTests(unittest.TestCase):
    def test_current_closed_frame_ready(self):
        packet = require_live_frames({'M5':frame()}, as_of=NOW, required=['M5'])
        self.assertEqual(packet['status'], 'READY')
        self.assertEqual(packet['frames']['M5']['close_age_seconds'], 0)

    def test_fresh_tick_does_not_excuse_old_candles(self):
        require_fresh_tick({'time':NOW}, as_of=NOW)
        with self.assertRaisesRegex(ValueError, 'stale'):
            require_live_frames({'M5':frame(now=NOW-timedelta(days=2))}, as_of=NOW)

    def test_forming_bar_rejected(self):
        with self.assertRaisesRegex(ValueError, 'forming'):
            require_live_frames({'M5':frame(now=NOW+timedelta(minutes=1))}, as_of=NOW)

    def test_future_bar_rejected(self):
        with self.assertRaises(ValueError):
            require_live_frames({'M5':frame(now=NOW+timedelta(days=1))}, as_of=NOW)

    def test_naive_evaluation_rejected(self):
        with self.assertRaises(ValueError):
            require_live_frames({'M5':frame()}, as_of=NOW.replace(tzinfo=None))

    def test_naive_bar_index_rejected(self):
        df=frame();df.index=df.index.tz_localize(None)
        with self.assertRaises(ValueError):require_live_frames({'M5':df}, as_of=NOW)

    def test_duplicate_and_reverse_rejected(self):
        for df in (pd.concat([frame(),frame().tail(1)]),frame().iloc[::-1]):
            with self.assertRaises(ValueError):require_live_frames({'M5':df}, as_of=NOW)

    def test_nat_bar_rejected(self):
        df=frame();df.index=pd.DatetimeIndex(list(df.index[:-1])+[pd.NaT])
        with self.assertRaises(ValueError):require_live_frames({'M5':df}, as_of=NOW)

    def test_ohlc_and_volume_fail_before_analysis(self):
        for column,value in [('High',98.),('Close',float('nan')),('Volume',float('inf')),('Volume',-1)]:
            df=frame();df.loc[df.index[0],column]=value
            with self.assertRaises(ValueError):require_live_frames({'M5':df}, as_of=NOW)

    def test_timeframe_mislabelling_rejected(self):
        with self.assertRaisesRegex(ValueError, 'spaced closer'):
            require_live_frames({'H1':frame('M5')}, as_of=NOW)

    def test_unknown_timeframe_rejected(self):
        with self.assertRaises(ValueError):require_live_frames({'XYZ':frame()}, as_of=NOW)

    def test_missing_required_htf_rejected(self):
        with self.assertRaisesRegex(ValueError,'H1'):
            require_live_frames({'M5':frame()}, as_of=NOW, required=['M5','H1'])

    def test_none_and_empty_frames_rejected(self):
        for frames in ({},{'M5':None},{'M5':frame().iloc[:0]}):
            with self.assertRaises(ValueError):require_live_frames(frames, as_of=NOW)

    def test_utc_offset_equivalence(self):
        now=NOW.astimezone(timezone(timedelta(hours=5)));df=frame();df.index=df.index.tz_convert('Asia/Karachi')
        self.assertEqual(require_live_frames({'M5':df},as_of=now)['frames']['M5']['close_age_seconds'],0)

    def test_scheduled_gaps_not_misclassified_as_bad_spacing(self):
        df=frame();df.index=pd.DatetimeIndex(list(df.index[:30]-pd.Timedelta(days=3))+list(df.index[30:]))
        self.assertEqual(require_live_frames({'M5':df},as_of=NOW)['status'],'READY')

    def test_daily_weekend_allowance_but_not_indefinite(self):
        self.assertGreater(candle_readiness('D1', NOW-timedelta(days=3),as_of=NOW)['close_age_seconds'],0)
        with self.assertRaises(ValueError):candle_readiness('D1',NOW-timedelta(days=6),as_of=NOW)

    def test_during_long_cycle_cutoff_becomes_stale(self):
        frames={'M1':frame('M1')}
        require_live_frames(frames,as_of=NOW)
        with self.assertRaises(ValueError):require_live_frames(frames,as_of=NOW+timedelta(minutes=3),validate_contents=False)


class ResearchBindingTests(unittest.TestCase):
    def setUp(self):self.frames={'M5':frame()};self.builder=MagicMock(return_value={'timeframes':{},'generated_utc':'fixed'})
    def test_identical_frames_reuse_report(self):
        report=research_for_frames(self.frames,{},self.builder)
        self.assertIs(research_for_frames(self.frames,report,self.builder),report)
        self.assertEqual(self.builder.call_count,1)
    def test_new_bar_invalidates_cache(self):
        report=research_for_frames(self.frames,{},self.builder);new=frame(now=NOW+timedelta(minutes=5))
        updated=research_for_frames({'M5':new},report,self.builder)
        self.assertNotEqual(updated['source_frames'],report['source_frames']);self.assertEqual(self.builder.call_count,2)
    def test_historical_price_correction_invalidates_without_new_cutoff(self):
        report=research_for_frames(self.frames,{},self.builder);df=frame();df.loc[df.index[0],'Close']=100.3
        updated=research_for_frames({'M5':df},report,self.builder)
        self.assertEqual(updated['source_frames']['last_bar_open_utc'],report['source_frames']['last_bar_open_utc'])
        self.assertNotEqual(updated['source_frames']['frame_set_sha256'],report['source_frames']['frame_set_sha256'])
    def test_volume_correction_invalidates(self):
        before=frame_identity(self.frames);df=frame();df.loc[df.index[0],'Volume']=11
        self.assertNotEqual(frame_identity({'M5':df})['frame_set_sha256'],before['frame_set_sha256'])
    def test_removed_timeframe_invalidates(self):
        report=research_for_frames({**self.frames,'H1':frame('H1')},{},self.builder)
        updated=research_for_frames(self.frames,report,self.builder)
        self.assertEqual(set(updated['source_frames']['frame_sha256']),{'M5'});self.assertEqual(self.builder.call_count,2)
    def test_legacy_unbound_report_rebuilt(self):
        updated=research_for_frames(self.frames,{'timeframes':{}},self.builder)
        self.assertIn('source_frames',updated);self.builder.assert_called_once()
    def test_failed_builder_never_relabels_old_evidence(self):
        old=research_for_frames(self.frames,{},self.builder);before=dict(old['source_frames'])
        self.builder.side_effect=RuntimeError('research failed')
        with self.assertRaises(RuntimeError):research_for_frames({'M5':frame(now=NOW+timedelta(minutes=5))},old,self.builder)
        self.assertEqual(old['source_frames'],before)
    def test_historical_analysis_not_forced_to_current_wall_clock(self):
        self.assertIn('source_frames',research_for_frames(self.frames,{},self.builder))


class HealthAndLifecycleTests(unittest.TestCase):
    def test_cycle_reset_does_not_hide_stale_candle(self):
        health=HealthMonitor();health.tick(NOW);health.candle('M5',NOW-timedelta(days=2));health.error();health.cycle(1)
        status=health.snapshot(as_of=NOW)
        self.assertFalse(status['healthy']);self.assertEqual(status['consecutive_errors'],0)
        self.assertIn('M5 closed-candle evidence is stale',status['issues'])
    def test_forming_candle_not_healthy(self):
        health=HealthMonitor();health.tick(NOW);health.candle('M5',NOW)
        self.assertFalse(health.snapshot(as_of=NOW)['healthy'])
    def test_health_rejects_ambiguous_candle(self):
        with self.assertRaises(ValueError):HealthMonitor().candle('M5',NOW.replace(tzinfo=None))
    def test_health_rejects_ambiguous_evaluation(self):
        with self.assertRaises(ValueError):HealthMonitor().snapshot(as_of=NOW.replace(tzinfo=None))
    def test_health_snapshot_does_not_expose_mutable_candle_state(self):
        health=HealthMonitor();health.tick(NOW);health.candle('M5',NOW-timedelta(minutes=5))
        status=health.snapshot(as_of=NOW);status['last_candles'].clear()
        self.assertIn('M5',health.last_candles)
    def lifecycle(self,**kw):
        values=dict(direction='BULLISH',entry=100,stop_loss=99,take_profit=103,market_price=100,timeframe='M5',signal_time=NOW-timedelta(minutes=1),as_of=NOW)
        values.update(kw);return evaluate_signal(**values)
    def test_naive_signal_rejected(self):self.assertFalse(self.lifecycle(signal_time=NOW.replace(tzinfo=None))['accepted'])
    def test_naive_asof_rejected(self):self.assertFalse(self.lifecycle(as_of=NOW.replace(tzinfo=None))['accepted'])
    def test_equivalent_offset_signal_accepted(self):self.assertTrue(self.lifecycle(signal_time=(NOW-timedelta(minutes=1)).astimezone(timezone(timedelta(hours=5))))['accepted'])


class ScannerBoundaryTests(unittest.TestCase):
    def run_web(self, age=0, expire_at=None):
        with tempfile.TemporaryDirectory() as folder:
            stop=threading.Event();account={'account_identity_sha256':'a'*64}
            feed=SimpleNamespace(symbol='XAUUSDm',connect=lambda:True,disconnect=lambda:None,get_account=lambda:account,
                get_tick=lambda:{'bid':100.,'ask':100.2,'mid':100.1,'spread':.2,'time':datetime.now(UTC),'symbol':'XAUUSDm'},
                get_ohlcv=lambda tf,**kw:frame(tf,datetime.now(UTC)-timedelta(days=age)))
            guard_calls=[]
            def quote_guard(tick):
                guard_calls.append(1)
                if len(guard_calls)==expire_at:raise ValueError('synthetic quote expired during cycle')
                return require_fresh_tick(tick)
            scan=MagicMock(return_value=[]);state={'scan_count':0};scope={'MT5_AVAILABLE':True,'MT5Feed':lambda _:feed,
                'app_stop_event':SimpleNamespace(is_set=stop.is_set,wait=lambda _:stop.set() or True),
                'AuditLogger':AuditLogger,'os':__import__('os'),'PROJECT_ROOT':Path(folder),
                'state_lock':threading.Lock(),'chart_store_lock':threading.Lock(),'state':state,'chart_store':{},
                'datetime':datetime,'timezone':UTC,'time':time,'require_same_account':require_same_account,'require_fresh_tick':quote_guard,
                'TIMEFRAMES':['M5','H1'],'BARS_TO_FETCH':60,'BARS_FOR_CHART':30,'MIN_BARS_REQUIRED':50,'SCAN_INTERVAL':1,'DB_AVAILABLE':False,
                'data_path':lambda name:Path(folder)/name,'scan_all':scan,'evaluate_signal':evaluate_signal,
                'build_opportunity_radar':lambda *a,**kw:[],'state_change_events':lambda *a:({},[])}
            fixtures.WholeCycleIntegrationTests().scope_packets(scope,folder)
            export=MagicMock();scope['save_export_snapshot']=export
            source=ast.parse((fixtures.ROOT/'server.py').read_text())
            nodes=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in {'scanner_loop','_invalidate_live_state','_publish_live_cycle'}]
            fixtures.run_nodes(nodes,scope,'server.py')
            with patch('traceback.print_exc'):scope['scanner_loop']()
            return state,scope,scan,export
    def test_web_stale_candles_block_before_pattern_scan(self):
        state,scope,scan,export=self.run_web(age=2)
        self.assertFalse(state['connected']);self.assertEqual(state['scan_count'],0);scan.assert_not_called();export.assert_not_called()
    def test_web_quote_expired_before_export_blocks_publication(self):
        state,scope,scan,export=self.run_web(expire_at=2)
        self.assertFalse(state['connected']);self.assertEqual(state['scan_count'],0);export.assert_not_called()
    def test_web_quote_expired_after_export_invalidates_ui(self):
        state,scope,scan,export=self.run_web(expire_at=3)
        self.assertFalse(state['connected']);self.assertEqual(state['scan_count'],0);export.assert_called_once()
        self.assertEqual(scope['chart_store'],{})
    def test_web_ready_packet_includes_bound_research_and_readiness(self):
        state,scope,scan,export=self.run_web()
        self.assertTrue(state['connected']);packet=export.call_args.args[0]
        self.assertEqual(packet['live_readiness']['status'],'READY')
        self.assertEqual(set(state['fib_fvg_research']['source_frames']['frame_sha256']),{'M5','H1'})
    def check_admission_expiry(self, fail_at):
        import test_v2518_integration_integrity as admission_fixtures
        captured=[];original=fixtures.run_nodes
        def execute(nodes, scope, filename=None):
            captured.append(scope)
            scope['self'].ledger.admit_paper_trade=MagicMock(return_value=SimpleNamespace(trade_id=1))
            scope['self'].ledger.record_signal=MagicMock(return_value=1)
            scope['fire_alert']=MagicMock()
            return original(nodes,scope,filename)
        results=[NOW]*(fail_at-1)+[ValueError('quote expired before publication')]
        with patch.object(fixtures,'run_nodes',side_effect=execute), patch('runtime_identity.require_fresh_tick',side_effect=results):
            with self.assertRaisesRegex(ValueError,'quote expired'):
                admission_fixtures.AdmissionPublicationTests().run_admission()
        scope=captured[0];scope['self'].ledger.record_signal.assert_called_once()
        scope['fire_alert'].assert_not_called()
        p=scope['filtered']['M5'][0]
        self.assertTrue(scope['self'].dedup.can_alert(p))
        return scope
    def test_paper_quote_expired_after_account_check_cannot_be_admitted(self):
        scope=self.check_admission_expiry(2)
        scope['self'].ledger.admit_paper_trade.assert_not_called()
    def test_paper_quote_expired_during_flush_cannot_fire_alert(self):
        scope=self.check_admission_expiry(3)
        scope['self'].ledger.admit_paper_trade.assert_called_once()

    def test_paper_stale_candles_block_before_pattern_scan(self):
        import test_v2516_profile_quote_integrity as earlier
        harness=earlier.scanner_harness();scope=harness._loop.__func__.__globals__;scan=MagicMock()
        account={'account_identity_sha256':'a'*64,'equity':10000}
        harness.feed=SimpleNamespace(symbol='XAUUSDm',get_account=lambda:account,
            get_tick=lambda:{'bid':100.,'ask':100.2,'time':datetime.now(UTC),'symbol':'XAUUSDm'},
            get_ohlcv=lambda *a,**kw:frame(now=datetime.now(UTC)-timedelta(days=2)))
        harness._running=True;harness._scan_errors=0;harness._health_counter=0
        harness._flush_audit_outbox=lambda:None;harness._validate_runtime_account=lambda _:None;harness._fetch_htf_data=lambda:{}
        harness.checker=SimpleNamespace(check_tick=lambda _:[]);harness.health=SimpleNamespace(tick=MagicMock(),error=MagicMock())
        harness.dash=SimpleNamespace(invalidate=MagicMock(),update=MagicMock())
        harness.cfg={'timeframes':['M5'],'htf_timeframes':[],'bars':60};scope['scan_all']=scan
        scope['time']=SimpleNamespace(time=lambda:0.,sleep=lambda _:setattr(harness,'_running',False))
        with patch('traceback.print_exc'):harness._loop()
        scan.assert_not_called();harness.dash.update.assert_not_called();harness.dash.invalidate.assert_called_once();harness.health.error.assert_called_once()


if __name__=='__main__':unittest.main()
