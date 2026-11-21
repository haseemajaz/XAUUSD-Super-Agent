"""Persistent web research ownership; synthetic identities, no broker connection."""
import ast
from contextlib import closing
import json
import multiprocessing
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import database as db
from fixtures.signal_builders import setup

A = 'a'*64
B = 'b'*64
ROOT = Path(__file__).resolve().parents[1]


def scope_worker(path, identity, ready, start, result):
    try:
        db.DB_PATH = Path(path)
        ready.put(True)
        if not start.wait(10):
            raise RuntimeError('start timeout')
        owner = db.bind_research_profile(identity, 'XAUUSDm')
        db.save_setup(setup(identity[0]))
        result.put(('ok', owner['dataset_id']))
    except Exception as exc:
        result.put((type(exc).__name__, str(exc)))


def unverified_worker(path, result):
    db.DB_PATH = Path(path)
    try:
        db.get_db_stats()
        result.put('unexpected access')
    except Exception as exc:
        result.put(type(exc).__name__)


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); self.path = self.root/'scanner.db'
        for name, value in [('DB_PATH', self.path), ('DATA_DIR', self.root)]:
            p = patch.object(db, name, value); p.start(); self.addCleanup(p.stop)
        db.init_db()

    def raw(self, sql, args=()):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            return conn.execute(sql, args).fetchall()

    def test_empty_binding_persists_hash_exact_symbol_and_generation(self):
        owner = db.bind_research_profile(A, 'XAUUSDm')
        self.assertEqual(owner['account_identity_sha256'], A)
        self.assertEqual(owner['symbol'], 'XAUUSDm')
        self.assertEqual(len(owner['dataset_id']), 32)
        self.assertFalse(owner['legacy_adoption']); self.assertIsNone(owner['backup_path'])
        self.assertEqual(db.get_db_stats()['research_profile']['status'], 'VERIFIED_CURRENT_PROCESS')

    def test_restart_requires_fresh_binding_and_same_owner_restores_access(self):
        owner = db.bind_research_profile(A, 'XAUUSDm'); db.save_setup(setup())
        db.init_db()
        with self.assertRaises(db.ResearchProfileError): db.get_pending_setups()
        again = db.bind_research_profile(A, 'XAUUSDm')
        self.assertEqual(owner['dataset_id'], again['dataset_id'])
        self.assertEqual(db.get_db_stats()['total'], 1)

    def test_different_account_after_restart_cannot_adopt_or_write(self):
        db.bind_research_profile(A, 'XAUUSDm'); db.save_setup(setup()); db.init_db()
        for adopt in (False, True):
            with self.subTest(adopt=adopt), self.assertRaises(db.ResearchProfileError):
                db.bind_research_profile(B, 'XAUUSDm', allow_legacy=adopt)
        with self.assertRaises(db.ResearchProfileError): db.save_tick(100)
        self.assertEqual(self.raw('SELECT COUNT(*) FROM setups')[0][0], 1)
        self.assertEqual(self.raw('SELECT COUNT(*) FROM price_ticks')[0][0], 0)

    def test_different_symbol_suffix_case_or_whitespace_is_not_same_scope(self):
        db.bind_research_profile(A, 'XAUUSDm')
        for symbol in ('XAUUSD', 'xauusdm', 'XAUUSDm ', ''):
            with self.subTest(symbol=symbol), self.assertRaises((db.ResearchProfileError, ValueError)):
                db.bind_research_profile(A, symbol, allow_legacy=True)
        with self.assertRaises(db.ResearchProfileError): db.get_db_stats()

    def test_legacy_default_refuses_without_assigning_or_erasing_rows(self):
        db.save_setup(setup()); db.require_research_binding()
        with self.assertRaises(db.ResearchProfileError): db.bind_research_profile(A, 'XAUUSDm')
        self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile')[0][0], 0)
        self.assertEqual(self.raw('SELECT COUNT(*) FROM setups')[0][0], 1)
        self.assertFalse(list(self.root.glob('scanner_pre_profile_bind_*.db')))

    def test_explicit_legacy_adoption_freezes_unowned_backup_and_preserves_rows(self):
        sid = db.save_setup(setup()); before = self.raw('SELECT * FROM setups')
        owner = db.bind_research_profile(A, 'XAUUSDm', allow_legacy=True)
        self.assertTrue(owner['legacy_adoption'])
        backup = Path(owner['backup_path']); self.assertTrue(backup.exists())
        with closing(sqlite3.connect(backup)) as conn, conn:
            self.assertEqual(conn.execute('SELECT * FROM setups').fetchall(), before)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM research_profile').fetchone()[0], 0)
        self.assertEqual(db.get_pending_setups()[0]['id'], sid)
        self.assertEqual(self.raw('SELECT * FROM setups'), before)
        with patch.dict(os.environ, {'XAUUSD_BACKUP_RETENTION':'1'}):
            db.backup_database(); db.backup_database()
        self.assertTrue(backup.exists())

    def test_backup_failure_aborts_adoption_and_keeps_reads_blocked(self):
        db.save_setup(setup()); connect = sqlite3.connect
        def failing(path, *a, **kw):
            if 'pre_profile_bind' in str(path): raise OSError('backup unavailable')
            return connect(path, *a, **kw)
        with patch.object(db.sqlite3, 'connect', side_effect=failing), self.assertRaises(OSError):
            db.bind_research_profile(A, 'XAUUSDm', allow_legacy=True)
        self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile')[0][0], 0)
        self.assertEqual(self.raw('SELECT COUNT(*) FROM setups')[0][0], 1)
        with self.assertRaises(db.ResearchProfileError): db.get_pending_setups()

    def test_tick_only_history_also_requires_explicit_adoption(self):
        db.save_tick(100)
        with self.assertRaises(db.ResearchProfileError): db.bind_research_profile(A, 'XAUUSDm')
        self.assertEqual(self.raw('SELECT COUNT(*) FROM price_ticks')[0][0], 1)

    def test_signal_only_history_also_requires_explicit_adoption(self):
        db.save_all_signal({**setup(), 'direction':'BULLISH', 'signal':'BUY'})
        with self.assertRaises(db.ResearchProfileError): db.bind_research_profile(A, 'XAUUSDm')

    def test_all_public_paths_fail_closed_when_verification_suspended(self):
        db.bind_research_profile(A, 'XAUUSDm'); sid = db.save_setup(setup())
        db.suspend_research_binding()
        calls = [lambda:db.save_setup(setup('later')), lambda:db.save_tick(100),
                 lambda:db.save_all_signal({**setup(), 'direction':'BULLISH','signal':'BUY'}),
                 lambda:db.resolve_setup(sid,'win',102,2), lambda:db.setup_already_fired('fixture','BUY','M5',100),
                 db.get_pending_setups, lambda:db.get_ticks_since(0), db.resolve_pending_via_ticks,
                 db.get_backtest_analytics, db.get_db_stats, db.get_signals, db.export_to_json,
                 db.backup_database, db.clear_research_data, db.get_conn]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(db.ResearchProfileError): call()
        self.assertEqual(self.raw('SELECT outcome FROM setups'), [('pending',)])
        self.assertFalse(list(self.root.glob('*export.json')))

    def test_clearing_history_never_clears_or_reassigns_owner(self):
        owner=db.bind_research_profile(A,'XAUUSDm'); db.save_setup(setup())
        result=db.clear_research_data()
        self.assertEqual(db.get_db_stats()['total'],0)
        self.assertEqual(db.get_db_stats()['research_profile']['dataset_id'],owner['dataset_id'])
        with closing(sqlite3.connect(result['backup_path'])) as conn, conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM setups').fetchone()[0],1)
            self.assertEqual(conn.execute('SELECT dataset_id FROM research_profile').fetchone()[0],owner['dataset_id'])
        with self.assertRaises(db.ResearchProfileError):db.bind_research_profile(B,'XAUUSDm',allow_legacy=True)

    def test_owner_update_and_delete_are_blocked_by_sql_triggers(self):
        db.bind_research_profile(A,'XAUUSDm')
        for sql in ('DELETE FROM research_profile','UPDATE research_profile SET symbol="OTHER"'):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):self.raw(sql)

    def test_sql_replace_cannot_bypass_profile_immutability(self):
        db.bind_research_profile(A,'XAUUSDm')
        with self.assertRaises(sqlite3.IntegrityError):
            self.raw('INSERT OR REPLACE INTO research_profile SELECT * FROM research_profile')
        self.assertEqual(db.get_db_stats()['research_profile']['account_identity_sha256'],A)

    def test_actual_scanner_rejects_wrong_owner_before_analysis_or_writes(self):
        import threading
        import time
        import test_v2517_startup_hotfix as fixtures
        from runtime_identity import require_fresh_tick, require_same_account
        db.bind_research_profile(A,'XAUUSDm'); db.save_setup(setup())
        stop=threading.Event();account={'account_identity_sha256':B};state={'scan_count':0}
        fetch=MagicMock()
        feed=SimpleNamespace(symbol='XAUUSDm',connect=lambda:True,disconnect=lambda:None,
            get_account=lambda:account,get_ohlcv=fetch,
            get_tick=lambda:{'bid':100.,'ask':100.2,'mid':100.1,'spread':.2,
                             'time':datetime.now(timezone.utc),'symbol':'XAUUSDm'})
        scope={'MT5_AVAILABLE':True,'MT5Feed':lambda _:feed,'AuditLogger':__import__('audit_log').AuditLogger,
            'os':os,'PROJECT_ROOT':self.root,'app_stop_event':SimpleNamespace(is_set=stop.is_set,wait=lambda _:stop.set() or True),
            'state':state,'state_lock':threading.Lock(),'chart_store':{'M5':[1]},'chart_store_lock':threading.Lock(),
            'datetime':datetime,'timezone':timezone,'time':time,'require_same_account':require_same_account,
            'require_fresh_tick':require_fresh_tick,'TIMEFRAMES':['M5','H1'],'BARS_TO_FETCH':60,
            'BARS_FOR_CHART':30,'MIN_BARS_REQUIRED':50,'SCAN_INTERVAL':1,'DB_AVAILABLE':True,
            'bind_research_profile':db.bind_research_profile,'suspend_research_binding':db.suspend_research_binding,
            'save_tick':MagicMock(),'save_all_signal':MagicMock(),'_save_best_setups_to_db':MagicMock(),
            'resolve_pending_via_ticks':MagicMock(),'warn_rate_limited':MagicMock()}
        nodes=[n for n in ast.parse((ROOT/'server.py').read_text()).body
               if isinstance(n,ast.FunctionDef) and n.name in {'scanner_loop','_invalidate_live_state','_publish_live_cycle'}]
        fixtures.run_nodes(nodes,scope,'server.py')
        with patch('traceback.print_exc'):scope['scanner_loop']()
        fetch.assert_not_called();scope['save_tick'].assert_not_called();scope['save_all_signal'].assert_not_called()
        self.assertEqual(state['scan_count'],0);self.assertFalse(state['connected']);self.assertEqual(scope['chart_store'],{})
        self.assertIn('different account/symbol',state['error'])
        self.assertEqual(self.raw('SELECT outcome FROM setups'),[('pending',)])
        with self.assertRaises(db.ResearchProfileError):db.get_db_stats()

    def test_privileged_metadata_replacement_is_detected_by_cached_generation(self):
        db.bind_research_profile(A,'XAUUSDm')
        self.raw('DROP TRIGGER immutable_research_profile_update')
        self.raw('UPDATE research_profile SET dataset_id=?',('c'*32,))
        with self.assertRaises(db.ResearchProfileError):db.save_setup(setup())

    def test_privileged_owner_deletion_does_not_downgrade_to_offline(self):
        db.bind_research_profile(A,'XAUUSDm')
        self.raw('DROP TRIGGER immutable_research_profile_delete'); self.raw('DELETE FROM research_profile')
        with self.assertRaises(db.ResearchProfileError):db.get_db_stats()

    def test_public_metadata_copy_cannot_mutate_verification(self):
        owner=db.bind_research_profile(A,'XAUUSDm'); owner['symbol']='OTHER'
        stats=db.get_db_stats();stats['research_profile']['dataset_id']='bad'
        self.assertEqual(db.get_db_stats()['research_profile']['symbol'],'XAUUSDm')
        db.save_setup(setup())

    def test_invalid_binding_parameters_latch_closed(self):
        for identity, symbol, adopt in [('A'*64,'XAUUSDm',False),(None,'XAUUSDm',False),(A,42,False),(A,'XAUUSDm',1)]:
            with self.subTest(identity=identity,symbol=symbol,adopt=adopt),self.assertRaises(ValueError):
                db.bind_research_profile(identity,symbol,allow_legacy=adopt)
        with self.assertRaises(db.ResearchProfileError):db.get_db_stats()

    def test_exports_and_analytics_include_scope_and_adoption_label(self):
        db.save_setup(setup()); owner=db.bind_research_profile(A,'XAUUSDm',allow_legacy=True)
        db.export_to_json()
        for name in ('setups_export.json','signals_export.json','analytics_export.json'):
            packet=json.loads((self.root/name).read_text())
            self.assertEqual(packet['research_profile']['dataset_id'],owner['dataset_id'])
            self.assertTrue(packet['research_profile']['legacy_adoption'])
        self.assertEqual(db.get_signals()['research_profile']['symbol'],'XAUUSDm')

    def test_unbound_offline_library_access_is_explicitly_labelled_not_live(self):
        db.save_setup(setup())
        self.assertEqual(db.get_db_stats()['research_profile']['status'],'OFFLINE_UNBOUND')
        self.assertEqual(db.get_backtest_analytics()['research_profile']['status'],'OFFLINE_UNBOUND')

    def test_independent_database_path_has_independent_scope(self):
        first=db.bind_research_profile(A,'XAUUSDm')
        with patch.object(db,'DB_PATH',self.root/'other.db'):
            db.init_db(); second=db.bind_research_profile(B,'XAUUSDm'); db.save_setup(setup())
            self.assertNotEqual(first['dataset_id'],second['dataset_id'])
        self.assertEqual(db.get_db_stats()['total'],0)

    def test_spawned_process_must_verify_owner(self):
        db.bind_research_profile(A,'XAUUSDm')
        ctx=multiprocessing.get_context('spawn');result=ctx.Queue()
        child=ctx.Process(target=unverified_worker,args=(str(self.path),result));child.start();child.join(15)
        self.assertFalse(child.is_alive());self.assertEqual(child.exitcode,0)
        self.assertEqual(result.get(timeout=2),'ResearchProfileError')

    def test_competing_process_accounts_cannot_both_claim_empty_database(self):
        ctx=multiprocessing.get_context('spawn');ready=ctx.Queue();result=ctx.Queue();start=ctx.Event()
        workers=[ctx.Process(target=scope_worker,args=(str(self.path),identity,ready,start,result)) for identity in (A,B)]
        for p in workers:p.start()
        for p in workers:ready.get(timeout=15)
        start.set()
        for p in workers:p.join(15);self.assertFalse(p.is_alive());self.assertEqual(p.exitcode,0)
        outcomes=[result.get(timeout=2) for p in workers]
        self.assertEqual(sorted(x[0] for x in outcomes),['ResearchProfileError','ok'])
        self.assertEqual(self.raw('SELECT COUNT(*) FROM setups')[0][0],1)
        self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile')[0][0],1)

    def test_forked_process_cannot_inherit_parent_verification(self):
        if 'fork' not in multiprocessing.get_all_start_methods():self.skipTest('fork unavailable')
        db.bind_research_profile(A,'XAUUSDm')
        ctx=multiprocessing.get_context('fork');result=ctx.Queue()
        child=ctx.Process(target=unverified_worker,args=(str(self.path),result));child.start();child.join(15)
        self.assertFalse(child.is_alive());self.assertEqual(child.exitcode,0)
        self.assertEqual(result.get(timeout=2),'ResearchProfileError')

    def test_v2_upgrade_backs_up_without_inventing_owner(self):
        other=self.root/'legacy.db'
        with closing(sqlite3.connect(other)) as conn, conn:
            conn.executescript(db.SCHEMA);conn.execute('PRAGMA user_version=2')
            conn.execute("INSERT INTO price_ticks(ts,price,bid,ask) VALUES(1,100,99,101)")
        with patch.object(db,'DB_PATH',other):
            db.init_db();db.require_research_binding()
            with self.assertRaises(db.ResearchProfileError):db.bind_research_profile(A,'XAUUSDm')
        backups=list(self.root.glob('legacy_pre_migration_v2_*.db'));self.assertEqual(len(backups),1)
        with closing(sqlite3.connect(backups[0])) as conn, conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0],2)
            self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='research_profile'").fetchone())
        with closing(sqlite3.connect(other)) as conn, conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0],db.SCHEMA_VERSION)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM research_profile').fetchone()[0],0)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM price_ticks').fetchone()[0],1)

    def test_paper_database_or_incomplete_v3_rejected_before_file_changes(self):
        for table in ('trades','price_ticks'):
            with self.subTest(table=table):
                wrong=self.root/f'{table}.db'
                with closing(sqlite3.connect(wrong)) as conn, conn:
                    conn.execute(f'CREATE TABLE {table}(id INTEGER)');conn.execute('PRAGMA user_version=3')
                before=wrong.read_bytes()
                with patch.object(db,'DB_PATH',wrong),self.assertRaises(RuntimeError):db.init_db()
                self.assertEqual(wrong.read_bytes(),before)

    def test_malformed_metadata_fails_read_and_initialization(self):
        db.bind_research_profile(A,'XAUUSDm');self.raw('DROP TRIGGER immutable_research_profile_update')
        self.raw('UPDATE research_profile SET bound_utc="2026-01-01"')
        with self.assertRaises(db.ResearchProfileError):db.get_db_stats()
        with self.assertRaises(db.ResearchProfileError):db.init_db()


class ServerProfileTests(unittest.TestCase):
    def function(self,name,scope):
        node=next(n for n in ast.parse((ROOT/'server.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name==name)
        from scope_builder import compile_production, merge_scope
        node.decorator_list=[];exec(compile_production([node],ROOT/'server.py'),merge_scope(scope))
        return scope[name]

    def test_database_apis_return_unavailable_for_unverified_scope(self):
        for name, dep in [('api_db_stats','get_db_stats'),('api_db_backtest','get_backtest_analytics'),('api_db_export','export_to_json'),('api_db_clear','clear_research_data')]:
            scope={'DB_AVAILABLE':True,'jsonify':lambda x:x,dep:MagicMock(side_effect=db.ResearchProfileError('scope blocked')),
                   'request':SimpleNamespace(is_json=True,get_data=lambda:b'{"confirm":"CLEAR"}')}
            with self.subTest(endpoint=name):
                body,status=self.function(name,scope)();self.assertEqual(status,503);self.assertIn('scope blocked',body['error'])

    def test_signals_api_uses_guarded_reader_and_distinguishes_bad_query(self):
        scope={'DB_AVAILABLE':True,'jsonify':lambda x:x,'TIMEFRAMES':['M5'],
               'request':SimpleNamespace(args={'limit':'10','tf':'M5'})}
        function=self.function('api_db_signals',scope)
        with patch.object(db,'get_signals',side_effect=db.ResearchProfileError('scope blocked')):
            body,status=function();self.assertEqual(status,503);self.assertEqual(body['signals'],[])
        scope['request'].args={'limit':'bad'}
        body,status=function();self.assertEqual(status,400)

    def test_live_invalidation_suspends_database_scope(self):
        import threading
        suspend=MagicMock();scope={'DB_AVAILABLE':True,'suspend_research_binding':suspend,
            'state':{},'state_lock':threading.Lock(),'chart_store':{'M5':[1]},'chart_store_lock':threading.Lock()}
        self.function('_invalidate_live_state',scope)('feed lost');suspend.assert_called_once()
        self.assertFalse(scope['state']['connected']);self.assertEqual(scope['chart_store'],{})

    def test_scanner_binding_precedes_frame_analysis_and_persistence(self):
        # v2.5.136 (One Engine): frame fetching lives in scan_engine.fetch_frames;
        # the invariant is unchanged — profile binding in scanner_loop precedes
        # the fetch call (and therefore every get_ohlcv) and persistence.
        source=(ROOT/'server.py').read_text();node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='scanner_loop')
        calls={}
        for n in ast.walk(node):
            if isinstance(n,ast.Call):
                label=n.func.id if isinstance(n.func,ast.Name) else n.func.attr if isinstance(n.func,ast.Attribute) else ''
                calls.setdefault(label,[]).append(n.lineno)
        self.assertLess(min(calls['bind_research_profile']),min(calls['fetch_frames']))
        self.assertLess(min(calls['bind_research_profile']),min(calls['save_tick']))
        engine_tree=ast.parse((ROOT/'scan_engine.py').read_text())
        fetch_node=next(n for n in engine_tree.body if isinstance(n,ast.FunctionDef) and n.name=='fetch_frames')
        self.assertTrue(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='get_ohlcv' for n in ast.walk(fetch_node)))
        self.assertIn('require_research_binding()',source)
        self.assertIn('--adopt-legacy-research-profile',source)


if __name__=='__main__':unittest.main()
