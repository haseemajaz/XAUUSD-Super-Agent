"""Synthetic web-research regressions; no real MT5 feed or broker fills."""
import ast
import copy
import json
import multiprocessing
import sqlite3
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import database as db
from ledger_identity import stamp_text
import test_v2517_startup_hotfix as fixtures
from runtime_identity import require_fresh_tick, require_same_account

UTC=timezone.utc


def setup(name='fixture',side='BUY'):
    return {'name':name,'direction':side,'timeframe':'M5','entry':100.,
            'sl':99. if side=='BUY' else 101.,'tp':102. if side=='BUY' else 98.,
            'rr':2.,'confidence':80.}


def dedup_worker(path,ready,start,result):
    try:
        db.DB_PATH=Path(path);db.init_db();ready.put(True)
        if not start.wait(10):raise RuntimeError('start timeout')
        result.put(db.save_setup(setup(),dedup_window=900))
    except Exception as exc:result.put(('error',repr(exc)))


class WebDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.path=self.root/'scanner.db'
        for attribute,value in [('DB_PATH',self.path),('DATA_DIR',self.root)]:
            patcher=patch.object(db,attribute,value);patcher.start();self.addCleanup(patcher.stop)
        db.init_db();self.now=time.time();self.fired=self.now-10
        self.sid=db.save_setup(setup());self.sql('UPDATE setups SET fired_ts=? WHERE id=?',(self.fired,self.sid))
    def sql(self,query,args=()):
        conn=db.get_conn()
        try:
            with conn:return conn.execute(query,args).fetchall()
        finally:conn.close()
    def row(self,sid=None):return dict(self.sql('SELECT * FROM setups WHERE id=?',(self.sid if sid is None else sid,))[0])
    def quote(self,ts,bid=100.,ask=100.2,basis='broker_observed',observed=None):
        observed=stamp_text(datetime.fromtimestamp(ts,UTC)) if observed is None else observed
        self.sql('INSERT INTO price_ticks(ts,price,bid,ask,received_ts,observed_utc,time_basis) VALUES(?,?,?,?,?,?,?)',
                 (ts,(bid+ask)/2,bid,ask,self.now,observed,basis))
    def resolve(self):
        with patch('database.time.time',return_value=self.now):db.resolve_pending_via_ticks()

    def test_terminal_outcome_cannot_be_overwritten(self):
        self.assertTrue(db.resolve_setup(self.sid,'win',102.,2.));before=self.row()
        self.assertFalse(db.resolve_setup(self.sid,'loss',99.,-1.));self.assertEqual(self.row(),before)
    def test_pending_cannot_be_reopened_through_resolve(self):
        with self.assertRaises(ValueError):db.resolve_setup(self.sid,'pending',100.,0.)
        self.assertEqual(self.row()['outcome'],'pending')
    def test_nonfinite_and_boolean_resolution_values_rejected(self):
        for value in (float('nan'),float('inf'),True,np.bool_(True)):
            with self.subTest(value=value),self.assertRaises(ValueError):db.resolve_setup(self.sid,'win',102.,value)
    def test_close_return_must_match_actual_geometry(self):
        with self.assertRaisesRegex(ValueError,'geometry'):db.resolve_setup(self.sid,'win',102.,999.)
        self.assertEqual(self.row()['outcome'],'pending')
    def test_close_sign_and_observation_count_validated(self):
        for kw in ({'pnl_r':-2.},{'bars':-1},{'bars':True},{'max_adv':-1}):
            values=dict(sid=self.sid,outcome='win',exit_price=102.,pnl_r=2.);values.update(kw)
            with self.subTest(kw=kw),self.assertRaises(ValueError):db.resolve_setup(**values)
    def test_exit_distance_is_not_missing_from_recorded_excursions(self):
        db.resolve_setup(self.sid,'win',102.,2.)
        self.assertEqual(self.row()['max_favorable'],2.)
    def test_error_outcome_cannot_store_future_resolution_timestamp(self):
        with self.assertRaises(ValueError):
            db.resolve_setup(self.sid,'error',0.,0.,observed_at=datetime.now(UTC)+timedelta(days=1))
        self.assertEqual(self.row()['outcome'],'pending')
    def test_stored_exit_uses_observation_not_resolution_clock(self):
        stamp=datetime.fromtimestamp(self.fired+1,UTC)
        db.resolve_setup(self.sid,'win',102.,2.,observed_at=stamp)
        self.assertEqual(datetime.fromisoformat(self.row()['exit_ts']),stamp)
    def test_pre_entry_exit_observation_rejected(self):
        with self.assertRaises(ValueError):db.resolve_setup(self.sid,'win',102.,2.,observed_at=datetime.fromtimestamp(self.fired-1,UTC))
    def test_future_tick_cannot_resolve(self):
        self.quote(self.now+100,bid=102.,ask=102.2);self.resolve();self.assertEqual(self.row()['outcome'],'pending')
    def test_receipt_time_and_legacy_ticks_do_not_resolve(self):
        for basis in ('legacy_receipt','receipt_time_only'):
            self.quote(self.fired+1,bid=102.,ask=102.2,basis=basis)
        self.resolve();self.assertEqual(self.row()['outcome'],'pending')
    def test_mid_only_quote_does_not_resolve(self):
        self.quote(self.fired+1,bid=0.,ask=0.);self.resolve();self.assertEqual(self.row()['outcome'],'pending')
    def test_crossed_quote_does_not_resolve(self):
        self.quote(self.fired+1,bid=102.,ask=100.);self.resolve();self.assertEqual(self.row()['outcome'],'pending')
    def test_timestamp_mismatch_and_naive_metadata_ignored(self):
        self.quote(self.fired+1,bid=102.,ask=102.2,observed=stamp_text(datetime.fromtimestamp(self.fired+2,UTC)))
        self.quote(self.fired+2,bid=102.,ask=102.2,observed=datetime.fromtimestamp(self.fired+2).isoformat())
        self.resolve();self.assertEqual(self.row()['outcome'],'pending')
    def test_buy_target_requires_bid(self):
        self.quote(self.fired+1,bid=101.9,ask=102.1);self.resolve();self.assertEqual(self.row()['outcome'],'pending')
    def test_sell_target_requires_ask(self):
        self.sid=db.save_setup(setup('sell','SELL'));self.sql('UPDATE setups SET fired_ts=? WHERE id=?',(self.fired,self.sid))
        self.quote(self.fired+1,bid=97.9,ask=98.1);self.resolve();self.assertEqual(self.row()['outcome'],'pending')
    def test_bid_only_bars_never_invent_sell_exit(self):
        feed=SimpleNamespace(get_ohlcv=MagicMock(side_effect=AssertionError('bar resolution must not run')))
        with patch('database.time.time',return_value=self.now):db.resolve_pending_via_ticks(feed)
        feed.get_ohlcv.assert_not_called();self.assertEqual(self.row()['outcome'],'pending')
    def test_gap_stop_uses_actual_observed_side_and_return(self):
        self.quote(self.fired+1,bid=98.,ask=98.2);self.resolve();row=self.row()
        self.assertEqual(row['outcome'],'loss');self.assertEqual(row['exit_price'],98.)
        self.assertEqual(row['pnl_r'],-2.);self.assertEqual(row['max_adverse'],2.)
    def test_sell_gap_stop_uses_ask(self):
        self.sid=db.save_setup(setup('sell','SELL'));self.sql('UPDATE setups SET fired_ts=? WHERE id=?',(self.fired,self.sid))
        self.quote(self.fired+1,bid=101.8,ask=102.);self.resolve()
        self.assertEqual(self.row()['exit_price'],102.);self.assertEqual(self.row()['pnl_r'],-2.)
    def test_target_fill_uses_conservative_limit_boundary(self):
        self.quote(self.fired+1,bid=104.,ask=104.2);self.resolve();row=self.row()
        self.assertEqual(row['exit_price'],102.);self.assertEqual(row['pnl_r'],2.)
        self.assertEqual(row['resolution_method'],'sampled_bid_ask')
    def test_valid_in_window_outcome_processed_before_timeout(self):
        self.fired=self.now-86410;self.sql('UPDATE setups SET fired_ts=? WHERE id=?',(self.fired,self.sid))
        self.quote(self.fired+60,bid=102.,ask=102.2);self.resolve();self.assertEqual(self.row()['outcome'],'win')
    def test_after_horizon_ticks_do_not_turn_expiry_into_win(self):
        self.fired=self.now-86410;self.sql('UPDATE setups SET fired_ts=? WHERE id=?',(self.fired,self.sid))
        self.quote(self.fired+86401,bid=102.,ask=102.2);self.resolve()
        self.assertEqual(self.row()['outcome'],'expired');self.assertEqual(self.row()['pnl_r'],0.)
        self.assertAlmostEqual(datetime.fromisoformat(self.row()['exit_ts']).timestamp(),self.fired+86400,places=5)
    def test_invalid_and_future_pending_setup_marked_data_error(self):
        self.sql('UPDATE setups SET fired_ts=? WHERE id=?',(self.now+100,self.sid));self.resolve()
        self.assertEqual(self.row()['outcome'],'error');self.assertEqual(db.get_db_stats()['errors'],1)
        self.assertEqual(db.get_backtest_analytics()['errors'],1)
    def test_broker_tick_persists_timestamp_separately_from_receipt(self):
        stamp=datetime.now(UTC)-timedelta(seconds=5);rid=db.save_tick(100.1,100.,100.2,observed_at=stamp)
        row=dict(self.sql('SELECT * FROM price_ticks WHERE id=?',(rid,))[0])
        self.assertAlmostEqual(row['ts'],stamp.timestamp());self.assertGreater(row['received_ts'],row['ts'])
        self.assertEqual(row['time_basis'],'broker_observed');self.assertEqual(row['observed_utc'],stamp_text(stamp))
    def test_identical_broker_quote_repeat_is_noop(self):
        stamp=datetime.now(UTC);first=db.save_tick(100.1,100.,100.2,observed_at=stamp)
        self.assertIsNone(db.save_tick(100.1,100.,100.2,observed_at=stamp));self.assertIsNotNone(first)
        self.assertEqual(self.sql('SELECT COUNT(*) n FROM price_ticks')[0]['n'],1)
    def test_changed_broker_quote_same_timestamp_rejected(self):
        stamp=datetime.now(UTC);db.save_tick(100.1,100.,100.2,observed_at=stamp)
        with self.assertRaisesRegex(ValueError,'Conflicting'):db.save_tick(100.2,100.1,100.3,observed_at=stamp)
    def test_invalid_broker_metadata_rejected(self):
        now=datetime.now(UTC)
        for changes in ({'observed_at':now.replace(tzinfo=None)},{'observed_at':now-timedelta(minutes=1)},{'bid':0.},{'price':999.},{'bid':np.bool_(True)}):
            values=dict(price=100.1,bid=100.,ask=100.2,observed_at=now);values.update(changes)
            with self.subTest(changes=changes),self.assertRaises(ValueError):db.save_tick(**values)
    def test_submicrosecond_broker_tick_rejected(self):
        import pandas as pd
        stamp=pd.Timestamp.now(tz='UTC').floor('s')+pd.Timedelta(nanoseconds=1)
        with self.assertRaises(ValueError):db.save_tick(100.1,100.,100.2,observed_at=stamp)
    def test_quote_without_observation_is_explicitly_receipt_only(self):
        rid=db.save_tick(100.1,100.,100.2);row=dict(self.sql('SELECT * FROM price_ticks WHERE id=?',(rid,))[0])
        self.assertEqual(row['time_basis'],'receipt_time_only');self.assertEqual(row['observed_utc'],'')
    def test_all_signal_validation_prevents_nonfinite_rows(self):
        sig={**setup(),'direction':'BULLISH','signal':'BUY','type':'CHART'}
        for key,value in [('confidence',float('nan')),('entry',True),('rr',999.)]:
            with self.subTest(key=key),self.assertRaises(ValueError):db.save_all_signal({**sig,key:value})
        self.assertEqual(self.sql('SELECT COUNT(*) n FROM all_signals')[0]['n'],0)
    def test_signal_direction_and_side_must_agree(self):
        with self.assertRaises(ValueError):db.save_all_signal({**setup(),'direction':'BULLISH','signal':'SELL'})
    def test_reported_rr_cannot_override_geometry(self):
        with self.assertRaises(ValueError):db.save_setup({**setup(),'rr':999.})
    def test_actual_pattern_packet_rounding_accepted_without_losing_geometry(self):
        from patterns import Pattern, PatternType, Direction
        p=Pattern('ratio-fixture',PatternType.CHART,Direction.BULLISH,80.,'M5',datetime.now(UTC),100.,99.,101.3333)
        self.assertEqual(p.rr,1.3)
        source=ast.parse((fixtures.ROOT/'server.py').read_text())
        node=next(n for n in ast.walk(source) if isinstance(n,ast.Assign) and isinstance(n.value,ast.Dict)
                  and any(isinstance(t,ast.Name) and t.id=='signal' for t in n.targets)
                  and any(isinstance(k,ast.Constant) and k.value=='direction' for k in n.value.keys))
        scope={'p':p,'raw_notes':'fixture','ctx_hdr':''};fixtures.run_nodes([node],scope)
        sig=scope['signal'];rid=db.save_all_signal(sig)
        actual=self.sql('SELECT rr FROM all_signals WHERE id=?',(rid,))[0]['rr']
        self.assertAlmostEqual(actual,1.3333)
        sid=db.save_setup({**sig,'direction':'BUY'})
        self.assertAlmostEqual(self.row(sid)['rr'],1.3333)
    def test_nearby_rr_must_be_an_actual_supported_display_format(self):
        for rr in (1.31,1.32,1.34):
            with self.subTest(rr=rr),self.assertRaises(ValueError):
                db.save_setup({**setup('ratio'),'tp':101.3333,'rr':rr})

    def test_concurrent_process_setup_dedup_is_atomic(self):
        # Use a new name so the setup created in setUp is not the duplicate sentinel.
        self.sql('DELETE FROM setups');ready=multiprocessing.Queue();results=multiprocessing.Queue();start=multiprocessing.Event()
        processes=[multiprocessing.Process(target=dedup_worker,args=(str(self.path),ready,start,results)) for _ in range(3)]
        try:
            for process in processes:process.start()
            for _ in processes:ready.get(timeout=10)
            start.set();values=[results.get(timeout=10) for _ in processes]
            for process in processes:process.join(10);self.assertEqual(process.exitcode,0)
            self.assertEqual(sum(isinstance(v,int) for v in values),1,values)
            self.assertEqual(sum(v is None for v in values),2,values)
            self.assertEqual(db.get_db_stats()['total'],1)
        finally:
            start.set()
            for process in processes:
                if process.is_alive():process.kill();process.join(5)
            ready.close();results.close()
    def test_clear_backup_blocks_independent_writer_until_delete_commits(self):
        entered=threading.Event();done=threading.Event();errors=[];original=db._backup_snapshot;thread=None
        def writer():
            conn=sqlite3.connect(self.path,timeout=5)
            try:
                entered.set()
                conn.execute("INSERT INTO all_signals(fired_at,fired_ts,name,direction,timeframe,entry,stop_loss,take_profit,confidence) VALUES(?,?,?,?,?,?,?,?,?)",('later',self.now,'later','BULLISH','M5',100.,99.,102.,80.));conn.commit()
            except Exception as exc:errors.append(exc)
            finally:conn.close();done.set()
        def backup():
            nonlocal thread
            thread=threading.Thread(target=writer);thread.start()
            self.assertTrue(entered.wait(2));self.assertFalse(done.wait(.1))
            return original()
        with patch.object(db,'_backup_snapshot',side_effect=backup):result=db.clear_research_data()
        thread.join(5);self.assertTrue(done.is_set());self.assertFalse(errors)
        self.assertEqual(db.get_db_stats()['total'],0);self.assertEqual(db.get_db_stats()['all_signals'],1)
        backup_conn=sqlite3.connect(result['backup_path'])
        try:
            self.assertEqual(backup_conn.execute('SELECT COUNT(*) FROM setups').fetchone()[0],1)
            self.assertEqual(backup_conn.execute('SELECT COUNT(*) FROM all_signals').fetchone()[0],0)
        finally:backup_conn.close()
    def test_backup_failure_does_not_clear_data(self):
        with patch.object(db,'_backup_snapshot',side_effect=PermissionError('backup denied')):
            with self.assertRaises(PermissionError):db.clear_research_data()
        self.assertEqual(db.get_db_stats()['total'],1)
    def test_failed_write_rolls_back_and_closes_connection(self):
        connection=db.get_conn()
        class Proxy:
            closed=False
            def __getattr__(self,name):return getattr(connection,name)
            def close(self):self.closed=True;connection.close()
        proxy=Proxy()
        with patch.object(db,'get_conn',return_value=proxy):
            with self.assertRaises(ValueError):db.save_setup({**setup('bad-json'),'confluence_cats':[float('nan')]})
        self.assertTrue(proxy.closed);self.assertEqual(db.get_db_stats()['total'],1)
    def test_analytics_labels_model_and_legacy_counts(self):
        db.resolve_setup(self.sid,'win',102.,2.,method='old_live')
        analytics=db.get_backtest_analytics()
        self.assertIn('NOT_BROKER_FILLS',analytics['resolution_model']);self.assertEqual(analytics['legacy_outcomes_unrevalidated'],1)


class SchemaMigrationTests(unittest.TestCase):
    def fixture(self,path,version=1):
        conn=sqlite3.connect(path)
        conn.execute('CREATE TABLE price_ticks(id INTEGER PRIMARY KEY AUTOINCREMENT,ts REAL NOT NULL,price REAL NOT NULL,bid REAL NOT NULL DEFAULT 0,ask REAL NOT NULL DEFAULT 0)')
        conn.execute('INSERT INTO price_ticks(ts,price,bid,ask) VALUES(?,?,?,?)',(12345.,100.1,100.,100.2))
        conn.execute(f'PRAGMA user_version={version}');conn.commit();conn.close()
    def test_v1_migration_backed_up_and_legacy_timestamp_not_reinterpreted(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'scanner.db';self.fixture(path)
            with patch.object(db,'DB_PATH',path):db.init_db()
            conn=sqlite3.connect(path);conn.row_factory=sqlite3.Row
            try:
                row=dict(conn.execute('SELECT * FROM price_ticks').fetchone())
                self.assertEqual(row['ts'],12345.);self.assertEqual(row['time_basis'],'legacy_receipt')
                self.assertEqual(row['observed_utc'],'');self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0],db.SCHEMA_VERSION)
            finally:conn.close()
            backups=list(Path(folder).glob('scanner_pre_migration_v1_*.db'));self.assertEqual(len(backups),1)
            old=sqlite3.connect(backups[0])
            try:self.assertEqual(old.execute('PRAGMA user_version').fetchone()[0],1);self.assertEqual(old.execute('SELECT ts FROM price_ticks').fetchone()[0],12345.)
            finally:old.close()
    def test_newer_schema_rejected_without_file_or_table_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'future.db';self.fixture(path,99);before=path.read_bytes()
            with patch.object(db,'DB_PATH',path),self.assertRaises(RuntimeError):db.init_db()
            self.assertEqual(path.read_bytes(),before)
            conn=sqlite3.connect(path)
            try:self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='setups'").fetchone())
            finally:conn.close()
    def test_partial_migration_failure_rolls_back_version_and_columns(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'scanner.db';self.fixture(path);conn=sqlite3.connect(path);conn.row_factory=sqlite3.Row
            class Proxy:
                def __getattr__(self,name):return getattr(conn,name)
                def execute(self,sql,*args):
                    if 'ALTER TABLE' in sql and 'observed_utc' in sql:raise RuntimeError('forced migration failure')
                    return conn.execute(sql,*args)
            raw_conn = db._raw_conn
            connections = 0
            def migration_connection():
                nonlocal connections
                connections += 1
                return Proxy() if connections == 1 else raw_conn()
            with patch.object(db,'DB_PATH',path),patch.object(db,'_raw_conn',side_effect=migration_connection):
                with self.assertRaisesRegex(RuntimeError, 'forced migration failure'):db.init_db()
            check=sqlite3.connect(path)
            try:
                self.assertEqual(check.execute('PRAGMA user_version').fetchone()[0],1)
                self.assertNotIn('received_ts',[r[1] for r in check.execute('PRAGMA table_info(price_ticks)')])
                self.assertIsNone(check.execute("SELECT name FROM sqlite_master WHERE name='setups'").fetchone())
            finally:check.close()


class WebIntegrationTests(unittest.TestCase):
    def function(self,name,scope):
        node=copy.deepcopy(fixtures.node_from('server.py',lambda n:isinstance(n,ast.FunctionDef) and n.name==name));node.decorator_list=[]
        fixtures.run_nodes([node],scope);return scope[name]
    def test_db_mutation_failure_has_http_500_not_success(self):
        scope={'DB_AVAILABLE':True,'jsonify':lambda value:value,'export_to_json':MagicMock(side_effect=OSError('disk denied'))}
        body,status=self.function('api_db_export',scope)();self.assertEqual(status,500);self.assertFalse(body['ok'])
    def test_unavailable_db_mutation_has_http_503(self):
        body,status=self.function('api_db_export',{'DB_AVAILABLE':False,'jsonify':lambda value:value})()
        self.assertEqual(status,503);self.assertFalse(body['ok'])
    def test_clear_rejects_nonmapping_confirmation_without_deletion(self):
        clear=MagicMock();scope={'DB_AVAILABLE':True,'jsonify':lambda value:value,'clear_research_data':clear,'request':SimpleNamespace(is_json=True,get_data=lambda:b'["CLEAR"]')}
        body,status=self.function('api_db_clear',scope)();self.assertEqual(status,400);clear.assert_not_called()
    def test_scanner_passes_broker_timestamp_and_atomic_dedup(self):
        source=ast.parse((fixtures.ROOT/'server.py').read_text())
        tick=next(n for n in ast.walk(source) if isinstance(n,ast.Call) and ast.unparse(n.func)=='save_tick')
        self.assertEqual(ast.unparse(next(k.value for k in tick.keywords if k.arg=='observed_at')),"tick['time']")
        save=next(n for n in ast.walk(source) if isinstance(n,ast.Call) and ast.unparse(n.func)=='save_setup')
        self.assertEqual(next(k.value.value for k in save.keywords if k.arg=='dedup_window'),900)
    def test_best_setup_write_error_propagates_instead_of_print_only(self):
        signal={**setup(),'direction':'BULLISH','signal':'BUY','type':'CHART'}
        scope={'DB_AVAILABLE':True,'_score_conf':lambda *a:(3,['a','b','c']),'save_setup':MagicMock(side_effect=OSError('disk denied'))}
        with self.assertRaises(OSError):self.function('_save_best_setups_to_db',scope)([signal])
    def test_actual_scanner_db_failure_invalidates_publication(self):
        with tempfile.TemporaryDirectory() as folder:
            stop=threading.Event();account={'account_identity_sha256':'a'*64};state={'scan_count':0}
            feed=SimpleNamespace(symbol='XAUUSDm',connect=lambda:True,disconnect=lambda:None,get_account=lambda:account,
                get_tick=lambda:{'bid':100.,'ask':100.2,'mid':100.1,'spread':.2,'time':datetime.now(UTC),'symbol':'XAUUSDm'},
                get_ohlcv=lambda tf,**kw:fixtures.WholeCycleIntegrationTests().frame(tf))
            scope={'MT5_AVAILABLE':True,'MT5Feed':lambda _:feed,'AuditLogger':__import__('audit_log').AuditLogger,
                'os':__import__('os'),'PROJECT_ROOT':Path(folder),'app_stop_event':SimpleNamespace(is_set=stop.is_set,wait=lambda _:stop.set() or True),
                'state':state,'state_lock':threading.Lock(),'chart_store':{},'chart_store_lock':threading.Lock(),
                'datetime':datetime,'timezone':UTC,'time':time,'require_same_account':require_same_account,'require_fresh_tick':require_fresh_tick,
                'TIMEFRAMES':['M5','H1'],'BARS_TO_FETCH':60,'BARS_FOR_CHART':30,'MIN_BARS_REQUIRED':50,'SCAN_INTERVAL':1,'DB_AVAILABLE':True,'bind_research_profile':MagicMock(),
                'data_path':lambda name:Path(folder)/name,'scan_all':lambda *a:[],
                'build_opportunity_radar':lambda *a,**kw:[],'state_change_events':lambda *a:({},[]),
                'save_all_signal':MagicMock(),'save_tick':MagicMock(side_effect=OSError('synthetic persistence failure')),
                '_save_best_setups_to_db':MagicMock(),'resolve_pending_via_ticks':MagicMock(),'warn_rate_limited':MagicMock()}
            fixtures.WholeCycleIntegrationTests().scope_packets(scope,folder)
            source=ast.parse((fixtures.ROOT/'server.py').read_text());nodes=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in {'scanner_loop','_invalidate_live_state','_publish_live_cycle'}]
            fixtures.run_nodes(nodes,scope)
            with patch('traceback.print_exc'):scope['scanner_loop']()
            self.assertFalse(state['connected']);self.assertEqual(state['scan_count'],0)
            self.assertIn('persistence failure',state['error']);scope['_save_best_setups_to_db'].assert_not_called()


if __name__=='__main__':unittest.main()
