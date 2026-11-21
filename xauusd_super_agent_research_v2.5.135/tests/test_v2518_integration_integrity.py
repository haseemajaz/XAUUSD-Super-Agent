import ast
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
from fib_fvg_tracker import update_zone_tracker
from fib_fvg_analysis import _fvg_map
from patterns import Pattern,PatternType,Direction,build_market_context
import test_v2517_startup_hotfix as previous

ROOT=Path(__file__).resolve().parents[1]
UTC=timezone.utc

def gui_module():
    spec=importlib.util.spec_from_file_location('_gui_v2518_test',ROOT/'gui_dashboard.py')
    module=importlib.util.module_from_spec(spec)
    tk=MagicMock();tk.TclError=RuntimeError
    for name in ('Tk','Frame','Label','Button','Scrollbar','Text','StringVar'):
        getattr(tk,name).side_effect=lambda *a,**kw:MagicMock()
    for name in ('Treeview','Scrollbar','Style'):
        getattr(tk.ttk,name).side_effect=lambda *a,**kw:MagicMock()
    with patch.dict(sys.modules,{'tkinter':tk}):spec.loader.exec_module(module)
    return module

def dashboard():
    module=gui_module();dash=module.GUIDashboard();dash.root=MagicMock();dash._build_ui()
    return module,dash

def pattern():return Pattern('current',PatternType.CHART,Direction.BULLISH,85,'M5',datetime.now(UTC)-timedelta(seconds=2),100.,99.,102.)

def frame():
    size=260;idx=pd.date_range('2026-01-01',periods=size,freq='5min',tz='UTC')
    c=100.+np.arange(size)*.01+np.sin(np.arange(size)/6)*.3
    return pd.DataFrame({'Open':c-.02,'High':c+.2,'Low':c-.2,'Close':c,'Volume':100.+np.arange(size)%15},index=idx)

def zone_packet(low=100.001,high=100.003):
    return {'timeframes':{'H1':{'fair_value_gaps':[{'type':'BULLISH','formed_time':'2026-01-01T10:00:00+00:00','low':low,'high':high,'status':'OPEN'}]}}}

class DashboardIntegrationTests(unittest.TestCase):
    def test_empty_current_scan_clears_previous_best_trade(self):
        _,dash=dashboard();dash._refresh_guidance({'M5':[pattern()]})
        dash._refresh_guidance({'M5':[]})
        self.assertEqual(dash._b_entry.set.call_args.args[0],'—')
        self.assertEqual(dash.best_sig.config.call_args.kwargs['text'],'—')

    def test_empty_context_clears_previous_context_text(self):
        _,dash=dashboard();ctx=build_market_context(frame(),'M5')
        dash._refresh_guidance({'M5':[]},{'M5':ctx});dash._refresh_guidance({'M5':[]},{})
        self.assertIn('No current',dash.guide_context.config.call_args.kwargs['text'])

    def test_stale_tick_is_not_live(self):
        _,dash=dashboard();dash._refresh_status({'time':datetime.now(UTC)-timedelta(minutes=5)})
        self.assertNotIn('LIVE',dash.lbl_status.config.call_args.kwargs['text'])

    def test_naive_tick_is_not_live(self):
        _,dash=dashboard();dash._refresh_status({'time':datetime.now()})
        self.assertNotIn('LIVE',dash.lbl_status.config.call_args.kwargs['text'])

    def test_stale_refresh_removes_current_signal_display(self):
        _,dash=dashboard();dash.update({'time':datetime.now(UTC)-timedelta(minutes=5)},{'M5':[pattern()]})
        dash._refresh()
        self.assertEqual(dash.best_sig.config.call_args.kwargs['text'],'—')
        dash.tree.insert.assert_not_called()

    def test_feed_invalidation_clears_live_buffers_not_history(self):
        _,dash=dashboard();dash.update({'time':datetime.now(UTC)},{'M5':[pattern()]},{'equity':100.})
        dash.invalidate('feed unavailable')
        self.assertEqual(dash._tick,{});self.assertEqual(dash._scan_res,{})
        self.assertEqual(len(dash._history),1)
        self.assertIn('feed unavailable',dash._error)

    def test_refresh_error_is_visible_and_logged(self):
        module,dash=dashboard();dash._refresh_topbar=MagicMock(side_effect=ValueError('broken widget data'))
        with patch.object(module,'warn_rate_limited') as warning:dash._refresh()
        warning.assert_called_once();self.assertIn('UI UPDATE FAILED',dash.lbl_status.config.call_args.kwargs['text'])

    def test_closed_root_stops_refresh_rescheduling(self):
        module,dash=dashboard();module.tk.TclError=RuntimeError
        dash.running=True;dash.root.after.side_effect=RuntimeError('destroyed window')
        dash._schedule_refresh();self.assertFalse(dash.running)

    def test_gui_start_reports_constructor_failure(self):
        module=gui_module();module.tk.Tk.side_effect=RuntimeError('no display')
        dash=module.GUIDashboard()
        with self.assertRaisesRegex(RuntimeError,'no display'):dash.start()
        dash._thread.join(timeout=2);self.assertFalse(dash.running)

    def test_real_context_refresh_calls_every_panel(self):
        _,dash=dashboard();p=pattern();ctx=build_market_context(frame(),'M5')
        dash.update({'bid':100.,'ask':100.2,'mid':100.1,'spread':.2,'time':datetime.now(UTC)},
            {'M5':[p]},{'equity':100.,'profit':0.,'free_margin':90.,'leverage':100},{'M5':ctx})
        dash._refresh();self.assertIn('LIVE',dash.lbl_status.config.call_args.kwargs['text'])
        self.assertEqual(dash._b_entry.set.call_args.args[0],'$100.00')
        dash.hist_text.insert.assert_called()

class TrackerIntegrityTests(unittest.TestCase):
    def test_close_zones_do_not_collide(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder);p=zone_packet();p['timeframes']['H1']['fair_value_gaps'].append(zone_packet(100.002,100.004)['timeframes']['H1']['fair_value_gaps'][0])
            result=update_zone_tracker(p,path/'state.json',path/'events.json')
            self.assertEqual(len(result['state']['zones']),2)
            self.assertEqual(len({e['id'] for e in result['latest_events']['events']}),2)

    def test_relative_read_uses_same_project_path_as_write(self):
        import app_paths
        with tempfile.TemporaryDirectory() as folder,tempfile.TemporaryDirectory() as elsewhere:
            old=os.getcwd()
            try:
                os.chdir(elsewhere)
                with patch.object(app_paths,'PROJECT_ROOT',Path(folder)):
                    first=update_zone_tracker(zone_packet(),'state.json','events.json')
                    second=update_zone_tracker(zone_packet(),'state.json','events.json')
                self.assertEqual(first['latest_events']['event_count'],1)
                self.assertEqual(second['latest_events']['event_count'],0)
            finally:os.chdir(old)

    def test_corrupt_state_does_not_silently_reset(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';path.write_text('{broken')
            with self.assertRaises(ValueError):update_zone_tracker(zone_packet(),path,Path(folder)/'events.json')
            self.assertEqual(path.read_text(),'{broken')

    def test_state_permission_error_is_not_treated_as_no_history(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(Path,'read_text',side_effect=PermissionError('denied')):
            with self.assertRaises(PermissionError):update_zone_tracker(zone_packet(),Path(folder)/'state.json',Path(folder)/'events.json')

    def test_duplicate_state_keys_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';path.write_text('{"zones":{},"zones":{},"event_history":[]}')
            with self.assertRaises(ValueError):update_zone_tracker(zone_packet(),path,Path(folder)/'events.json')

    def test_invalid_cycle_count_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            for value in (False,0,-1,1.5,float('nan')):
                with self.subTest(value=value),self.assertRaises(ValueError):update_zone_tracker(zone_packet(),Path(folder)/'state.json',Path(folder)/'events.json',expire_after_cycles=value)

    def test_invalid_zone_geometry_rejected_before_write(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json'
            for low,high in ((2.,1.),(0.,1.),(1.,1.),(float('nan'),2.),(True,2.)):
                with self.subTest(low=low),self.assertRaises(ValueError):update_zone_tracker(zone_packet(low,high),path,Path(folder)/'events.json')
            self.assertFalse(path.exists())

    def test_naive_tracker_clock_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):update_zone_tracker(zone_packet(),Path(folder)/'state.json',Path(folder)/'events.json',now=datetime.now())

    def test_subcent_fvg_map_retains_geometry(self):
        df=frame().iloc[:3].copy()
        df.iloc[0]=[100.,100.001,99.999,100.,10.]
        df.iloc[1]=[100.001,100.004,100.,100.003,10.]
        df.iloc[2]=[100.003,100.005,100.003,100.004,10.]
        row=_fvg_map(df,100.004,.01)[0]
        self.assertEqual(row['low'],100.001);self.assertEqual(row['high'],100.003)
        self.assertLess(row['low'],row['high']);self.assertGreater(row['gap_size'],0)

class AlertPublicationTests(unittest.TestCase):
    def test_cooldown_inspection_does_not_consume_it(self):
        from alerts import AlertDeduplicator
        d=AlertDeduplicator();p=pattern()
        self.assertTrue(d.can_alert(p));self.assertTrue(d.can_alert(p))
        d.register(p);self.assertFalse(d.can_alert(p))

    def test_scanner_disables_predecision_filter_dedup(self):
        node=previous.node_from('scanner.py',lambda n:isinstance(n,ast.Call) and ast.unparse(n.func)=='self.sf.process')
        keywords={kw.arg:kw.value for kw in node.keywords}
        self.assertIn('apply_dedup',keywords);self.assertIs(keywords['apply_dedup'].value,False)
        self.assertIn('as_of',keywords)

    def test_blocked_candle_gate_does_not_consume_alert_cooldown(self):
        from alerts import AlertDeduplicator
        p=pattern();p._grade='A';d=AlertDeduplicator()
        node=previous.node_from('scanner.py',lambda n:isinstance(n,ast.For) and isinstance(n.iter,ast.Call) and ast.unparse(n.iter)=='filtered.items()')
        scope={'filtered':{'M5':[p]},'self':SimpleNamespace(dedup=d,audit=SimpleNamespace(write=lambda *a:None)),
            'candle_gate':lambda *a:(False,'blocked'),'candle_matrix':SimpleNamespace(to_dict=lambda:{})}
        previous.run_nodes([node],scope,'scanner.py')
        self.assertTrue(d.should_alert(p))

    def test_scanner_logs_only_through_fire_alert(self):
        loop=previous.node_from('scanner.py',lambda n:isinstance(n,ast.FunctionDef) and n.name=='_loop')
        calls=[n.func.id for n in ast.walk(loop) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)]
        self.assertNotIn('log_signal',calls)

    def test_invalid_cooldown_rejected(self):
        from alerts import AlertDeduplicator
        for value in (True,0,-1,float('nan'),float('inf')):
            with self.subTest(value=value),self.assertRaises(ValueError):AlertDeduplicator(value)


class ExtendedRecoveryTests(unittest.TestCase):
    def test_valid_legacy_zone_migrates_without_new_event_and_retains_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';events=Path(folder)/'events.json';stamp='2026-01-01T10:00:00+00:00'
            old={'generated_utc':stamp,'zones':{'legacy123':{'id':'legacy123','timeframe':'H1','direction':'BULLISH','formed_time':stamp,
                'low':100.001,'high':100.003,'state':'OPEN','missing_cycles':0,'first_seen_utc':stamp}},'event_history':[]}
            path.write_text(json.dumps(old));before=path.read_bytes()
            result=update_zone_tracker(zone_packet(),path,events)
            self.assertEqual(result['latest_events']['event_count'],0)
            row=next(iter(result['state']['zones'].values()));self.assertEqual(row['legacy_id'],'legacy123')
            self.assertEqual(row['first_seen_utc'],stamp)
            self.assertEqual(Path(str(path)+'.pre-v2518.bak').read_bytes(),before)
            self.assertEqual(result['state']['schema_version'],3)
            self.assertEqual(update_zone_tracker(zone_packet(),path,events)['latest_events']['event_count'],0)

    def test_newer_tracker_schema_rejected_without_mutation(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';path.write_text('{"schema_version":99,"zones":{},"event_history":[]}')
            before=path.read_bytes()
            with self.assertRaises(ValueError):update_zone_tracker(zone_packet(),path,Path(folder)/'events.json')
            self.assertEqual(path.read_bytes(),before)

    def test_tracker_inversion_requires_boolean(self):
        with tempfile.TemporaryDirectory() as folder:
            p=zone_packet();p['timeframes']['H1']['fair_value_gaps'][0]['inverted']='False'
            with self.assertRaises(ValueError):update_zone_tracker(p,Path(folder)/'state.json',Path(folder)/'events.json')

    def test_invalid_second_zone_does_not_partially_update_state(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';events=Path(folder)/'events.json'
            update_zone_tracker(zone_packet(),path,events);before=path.read_bytes()
            p=zone_packet();p['timeframes']['H1']['fair_value_gaps'].append({'type':'BULLISH','low':2,'high':1})
            with self.assertRaises(ValueError):update_zone_tracker(p,path,events)
            self.assertEqual(path.read_bytes(),before)

    def test_tracker_duplicate_zone_and_same_paths_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';p=zone_packet();p['timeframes']['H1']['fair_value_gaps']*=2
            with self.assertRaises(ValueError):update_zone_tracker(p,path,Path(folder)/'events.json')
            with self.assertRaises(ValueError):update_zone_tracker(zone_packet(),path,path)
            self.assertFalse(path.exists())

    def test_canonical_formation_time_does_not_duplicate_offset_alias(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';events=Path(folder)/'events.json'
            update_zone_tracker(zone_packet(),path,events)
            p=zone_packet();p['timeframes']['H1']['fair_value_gaps'][0]['formed_time']='2026-01-01T15:00:00+05:00'
            result=update_zone_tracker(p,path,events)
            self.assertEqual(result['latest_events']['event_count'],0)
            self.assertEqual(len(result['state']['zones']),1)

    def test_htf_collection_cannot_persist_before_account_recheck(self):
        node=previous.node_from('scanner.py',lambda n:isinstance(n,ast.FunctionDef) and n.name=='_fetch_htf_data')
        scope={};previous.run_nodes([node],scope,'scanner.py')
        harness=SimpleNamespace(cfg={'htf_timeframes':['H1']},feed=SimpleNamespace(get_ohlcv=lambda *a,**kw:frame()),_record_latest_candle=MagicMock())
        self.assertIsNotNone(scope['_fetch_htf_data'](harness)['H1'])
        harness._record_latest_candle.assert_not_called()

    def test_scanner_no_quote_invalidates_gui_immediately(self):
        import test_v2516_profile_quote_integrity as fixtures
        harness=fixtures.scanner_harness();scope=harness._loop.__func__.__globals__
        harness._running=True;harness._scan_errors=0;harness._flush_audit_outbox=lambda:None
        harness.feed=SimpleNamespace(get_account=lambda:{},get_tick=lambda:{})
        harness.dash=SimpleNamespace(invalidate=MagicMock());harness.health=SimpleNamespace(error=MagicMock())
        scope['time']=SimpleNamespace(time=lambda:0.,sleep=lambda _:setattr(harness,'_running',False))
        harness._loop();harness.dash.invalidate.assert_called_once_with('Broker quote unavailable')

    def test_gui_timeout_cancels_late_construction(self):
        module=gui_module();dash=module.GUIDashboard()
        dash._ready=SimpleNamespace(clear=lambda:None,wait=lambda _:False,set=lambda:None)
        with patch.object(module.threading,'Thread'):
            with self.assertRaisesRegex(RuntimeError,'10 seconds'):dash.start()
        self.assertTrue(dash._startup_cancelled.is_set())
        dash._run();self.assertFalse(dash.running)
        module.tk.Tk.return_value.mainloop.assert_not_called()

    def test_alert_cooldown_uses_monotonic_not_wall_clock(self):
        from alerts import AlertDeduplicator
        d=AlertDeduplicator(1);p=pattern()
        with patch('alerts.time.monotonic',return_value=100.):d.register(p)
        with patch('alerts.time.monotonic',return_value=120.),patch('alerts.time.time',return_value=1e20):
            self.assertFalse(d.can_alert(p))
        with patch('alerts.time.monotonic',return_value=161.):self.assertTrue(d.can_alert(p))

class RealPacketPipelineTests(unittest.TestCase):
    def test_real_builders_export_and_tracker_roundtrip_without_nan(self):
        from candle_matrix import build_candle_matrix
        from fib_fvg_analysis import build_fib_fvg_analysis
        from fib_fvg_research import build_fib_fvg_research
        from smc_price_action import build_smc_price_action
        from ma_rsi_analysis import build_ma_rsi_analysis
        from gold_intelligence import build_gold_intelligence
        from trade_radar import scan_trade_radar
        from analysis_export import build_export_snapshot,save_export_snapshot
        from patterns import scan_all
        frames={'M5':frame(),'H1':frame().set_axis(pd.date_range('2026-01-01',periods=260,freq='1h',tz='UTC'))}
        matrix=build_candle_matrix(frames,list(frames));fib=build_fib_fvg_analysis(frames)
        smc=build_smc_price_action(frames);ma=build_ma_rsi_analysis(frames);gold=build_gold_intelligence(frames)
        radar=scan_trade_radar(frames,matrix,intelligence=gold,fib_fvg=fib,smc_price_action=smc,ma_rsi=ma)
        research=build_fib_fvg_research(frames);signals={tf:scan_all(df,tf) for tf,df in frames.items()}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder);tracker=update_zone_tracker(fib,path/'state.json',path/'events.json')
            snapshot=build_export_snapshot(symbol='XAUUSDm',df_map=frames,filtered=signals,intelligence=gold,radar=radar,
                candle_matrix=matrix,fib_fvg=fib,smc_price_action=smc,ma_rsi=ma,fib_fvg_tracker=tracker,fib_fvg_research=research)
            save_export_snapshot(snapshot,path/'export.json')
            text=(path/'export.json').read_text();self.assertNotIn('NaN',text);self.assertNotIn('Infinity',text)
            self.assertEqual(json.loads(text)['symbol'],'XAUUSDm')
            self.assertEqual(update_zone_tracker(fib,path/'state.json',path/'events.json')['latest_events']['event_count'],0)


class DetectorBoundaryTests(unittest.TestCase):
    def test_broken_resistance_is_not_a_sell_setup(self):
        from patterns import detect_sr
        results=detect_sr(frame(),'M5');cur=float(frame()['Close'].iloc[-1])
        for p in results:
            if p.name.startswith('Resistance'):
                self.assertGreaterEqual(p.key_levels[0],cur)
                self.assertLess(p.take_profit,p.entry);self.assertGreater(p.stop_loss,p.entry)

    def test_broken_support_is_not_a_buy_setup(self):
        from patterns import detect_sr
        df=frame();mirror=df.copy()
        for col,source in (('Open','Open'),('Close','Close'),('High','Low'),('Low','High')):
            mirror[col]=200.-df[source]
        cur=float(mirror['Close'].iloc[-1])
        for p in detect_sr(mirror,'M5'):
            if p.name.startswith('Support'):
                self.assertLessEqual(p.key_levels[0],cur)
                self.assertLess(p.stop_loss,p.entry);self.assertGreater(p.take_profit,p.entry)

    def test_pattern_guard_rejects_nonfinite_wrong_side_and_boolean_prices(self):
        from patterns import valid_pattern_geometry
        self.assertTrue(valid_pattern_geometry(pattern()))
        for stop in (101.,float('nan'),True):
            p=pattern();p.stop_loss=stop;self.assertFalse(valid_pattern_geometry(p))

    def test_filter_rejects_wrong_side_even_at_permissive_threshold(self):
        from signal_filter import SignalFilter
        p=pattern();p.stop_loss=101.;p.take_profit=99.
        sf=SignalFilter(min_confidence=0,min_grade='C')
        filtered,*_=sf.process({'M5':[p]},{'H1':frame()},as_of=datetime(2026,1,1,8,tzinfo=UTC),apply_dedup=False)
        self.assertEqual(filtered['M5'],[])


class AdmissionPublicationTests(unittest.TestCase):
    def run_admission(self,approved=True,fail_flush=False):
        from alerts import AlertDeduplicator
        from runtime_identity import require_same_account
        node=previous.node_from('scanner.py',lambda n:isinstance(n,ast.For) and isinstance(n.iter,ast.Call) and ast.unparse(n.iter)=='filtered.items()')
        p=pattern();p._grade='A';calls=[];dedup=AlertDeduplicator()
        original=dedup.register
        def register(p):calls.append('register');original(p)
        dedup.register=register
        def flush():
            calls.append('flush')
            if fail_flush:raise RuntimeError('publication failed')
        account={'account_identity_sha256':'a'*64,'equity':10000}
        harness=SimpleNamespace(dedup=dedup,audit=SimpleNamespace(write=lambda *a:None),
            drift=SimpleNamespace(evaluate=lambda _:SimpleNamespace(quarantined=False)),
            cfg={'scan_interval':1,'news_require_coverage':False,'alert_sound':False,'alert_desktop':False},
            feed=SimpleNamespace(symbol='XAUUSDm',get_account=lambda:account,get_symbol_spec=lambda:{}),_account=account,
            _validate_runtime_account=lambda _:None,risk=SimpleNamespace(build_plan=lambda *a,**kw:SimpleNamespace(approved=approved)),
            portfolio_risk=SimpleNamespace(evaluate=lambda _:SimpleNamespace(allowed=True,reason='allowed')),
            ledger=SimpleNamespace(record_signal=lambda *a,**kw:1,admit_paper_trade=lambda *a,**kw:calls.append('admit') or SimpleNamespace(trade_id=1)),
            _flush_audit_outbox=flush)
        scope={'filtered':{'M5':[p]},'self':harness,'candle_gate':lambda *a:(True,'ok'),'candle_matrix':None,
            'vote_result':SimpleNamespace(side='BUY'),'news_decision':SimpleNamespace(blocked=False,reason='ok',source_available=True),
            'tick':{'time':datetime.now(UTC),'spread':.2},'datetime':datetime,'timezone':UTC,
            'evaluate_trade_logic':lambda *a,**kw:SimpleNamespace(status='READY',to_dict=lambda:{}),
            'session_context':lambda *a:{},'volatility_context':lambda *a:{},'multi_timeframe_context':lambda *a:{},
            'all_candle_frames':{},'regime':{'atr':1.},'htf_bias':{},'kz_active':False,'kz_name':'',
            'confluence':{},'route_reasons':[],'require_same_account':require_same_account,
            'format_signal_report':lambda *a:'fixture','format_trade_plan':lambda *a:'fixture',
            'fire_alert':lambda *a,**kw:calls.append('alert')}
        if fail_flush:
            with self.assertRaisesRegex(RuntimeError,'publication failed'):previous.run_nodes([node],scope,'scanner.py')
        else:previous.run_nodes([node],scope,'scanner.py')
        return calls,dedup,p

    def test_denied_plan_does_not_reserve_cooldown(self):
        calls,dedup,p=self.run_admission(False)
        self.assertEqual(calls,['flush']);self.assertTrue(dedup.can_alert(p))

    def test_cooldown_and_alert_follow_admission_and_publication(self):
        calls,dedup,p=self.run_admission(True)
        self.assertEqual(calls,['admit','flush','register','alert']);self.assertFalse(dedup.can_alert(p))

    def test_publication_failure_does_not_fire_alert_or_reserve_cooldown(self):
        calls,dedup,p=self.run_admission(True,True)
        self.assertEqual(calls,['admit','flush']);self.assertTrue(dedup.can_alert(p))


class BackupBoundaryTests(unittest.TestCase):
    def test_conflicting_tracker_backup_blocks_migration(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';old='{"zones":{},"event_history":[]}'
            path.write_text(old);Path(str(path)+'.pre-v2518.bak').write_text('partial backup')
            with self.assertRaisesRegex(ValueError,'backup differs'):
                update_zone_tracker(zone_packet(),path,Path(folder)/'events.json')
            self.assertEqual(path.read_text(),old)

if __name__=='__main__':unittest.main()
