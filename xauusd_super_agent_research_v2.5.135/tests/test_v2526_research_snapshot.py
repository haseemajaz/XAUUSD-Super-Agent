"""Snapshot/clear/WAL recovery regressions. Synthetic SQLite, no broker fills."""
import ast
from contextlib import closing
import copy
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, timedelta, timezone

import app_paths
import database as db
import research_snapshot as snapshots
from test_v2524_web_resolution import setup

A='a'*64
ROOT=Path(__file__).resolve().parents[1]


def export_worker(path, folder, ready, start, result):
    try:
        db.DB_PATH=Path(path); db.DATA_DIR=Path(folder)
        db.bind_research_profile(A,'XAUUSDm')
        ready.put(True)
        if not start.wait(10): raise RuntimeError('start timeout')
        result.put(('ok',db.export_to_json()['bundle']['export_id']))
    except Exception as exc:result.put((type(exc).__name__,str(exc)))


def crash_export_worker(path, folder, after_replace):
    db.DB_PATH=Path(path);db.DATA_DIR=Path(folder);db.bind_research_profile(A,'XAUUSDm')
    original=app_paths._replace_with_retry
    def crash(source,destination):
        if destination.name=='research_export.json':
            if after_replace:original(source,destination)
            os._exit(72 if after_replace else 71)
        return original(source,destination)
    app_paths._replace_with_retry=crash
    db.export_to_json()
    os._exit(99)


def crash_clear_worker(path, folder):
    db.DB_PATH=Path(path);db.DATA_DIR=Path(folder);db.bind_research_profile(A,'XAUUSDm')
    original=db._raw_conn
    class Proxy:
        def __init__(self,conn):self.conn=conn;self.conn.execute('PRAGMA cache_size=5')
        def __getattr__(self,key):return getattr(self.conn,key)
        def execute(self,sql,*args):
            result=self.conn.execute(sql,*args)
            if sql=='DELETE FROM price_ticks':os._exit(73)
            return result
    db._raw_conn=lambda:Proxy(original())
    db.clear_research_data()
    os._exit(99)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.path=self.root/'scanner.db'
        for name,value in [('DB_PATH',self.path),('DATA_DIR',self.root)]:
            p=patch.object(db,name,value);p.start();self.addCleanup(p.stop)
        db.init_db();db.bind_research_profile(A,'XAUUSDm');self.sid=db.save_setup(setup())
        self.bundle=self.root/'research_export.json'

    def raw(self,query,args=()):
        with closing(sqlite3.connect(self.path)) as conn,conn:
            return conn.execute(query,args).fetchall()

    def packet(self):return json.loads(self.bundle.read_text())
    def publish(self):db.export_to_json();return self.packet()
    def reseal(self,packet):
        body={k:v for k,v in packet.items() if k!='checksum_sha256'}
        self.bundle.write_text(json.dumps(snapshots.seal_snapshot(body)))

    def test_single_bundle_carries_one_scope_revision_id_and_complete_sections(self):
        result=db.export_to_json();packet=db.read_research_export()['snapshot']
        self.assertEqual(result['bundle']['export_id'],packet['export_id'])
        self.assertTrue(result['bundle']['authoritative']);self.assertEqual(packet['source_counts']['setups'],1)
        self.assertEqual(len(packet['setups']),packet['analytics']['total'])
        self.assertEqual(packet['research_profile']['account_identity_sha256'],A)
        self.assertEqual(packet['state_revision'],db.get_db_stats()['research_state']['revision'])
        self.assertFalse(db.read_research_export()['validation']['live_market_evidence'])

    def test_analytics_derived_from_same_rows_without_second_database_read(self):
        with patch.object(db,'get_backtest_analytics',side_effect=AssertionError('second read')):
            packet=self.publish()
        self.assertEqual(packet['analytics']['total'],len(packet['setups']))

    def test_compatibility_mirrors_are_labeled_non_authoritative_with_shared_id(self):
        packet=self.publish()
        for name in ('setups_export.json','signals_export.json','analytics_export.json'):
            mirror=json.loads((self.root/name).read_text())
            self.assertFalse(mirror['authoritative']);self.assertEqual(mirror['export_id'],packet['export_id'])
            self.assertEqual(mirror['clear_epoch'],packet['clear_epoch'])
            self.assertEqual(mirror['state_revision'],packet['state_revision'])

    def test_mirror_failure_does_not_undo_or_misreport_valid_bundle(self):
        self.publish();original=db.atomic_write_json
        def fail(path,payload):
            if path.name=='signals_export.json':raise OSError('disk denied')
            return original(path,payload)
        with patch.object(db,'atomic_write_json',side_effect=fail),patch.object(db,'warn_rate_limited'):
            result=db.export_to_json()
        self.assertEqual(len(result['warnings']),1);self.assertIn('signals_export.json',result['warnings'][0])
        self.assertEqual(db.read_research_export()['snapshot']['export_id'],result['bundle']['export_id'])

    def test_authoritative_write_failure_leaves_entire_previous_bundle_unchanged(self):
        self.publish();before=self.bundle.read_bytes();db.save_setup(setup('later'))
        with patch.object(db,'atomic_write_json',side_effect=OSError('disk unavailable')),self.assertRaises(OSError):
            db.export_to_json()
        self.assertEqual(before,self.bundle.read_bytes())
        self.assertEqual(db.read_research_export()['validation']['status'],'HISTORICAL_SNAPSHOT')

    def test_rename_failure_preserves_previous_document_and_cleans_temporary(self):
        self.publish();before=self.bundle.read_bytes()
        with patch.object(app_paths,'_replace_with_retry',side_effect=PermissionError('replace denied')),self.assertRaises(PermissionError):
            db.export_to_json()
        self.assertEqual(before,self.bundle.read_bytes());self.assertFalse(list(self.root.glob('.research_export.json.*.tmp')))

    def test_nonfinite_legacy_data_cannot_replace_valid_bundle(self):
        self.publish();before=self.bundle.read_bytes()
        self.raw('UPDATE setups SET confidence=? WHERE id=?',(float('inf'),self.sid))
        with self.assertRaises(snapshots.ResearchExportError):db.export_to_json()
        self.assertEqual(before,self.bundle.read_bytes())

    def test_clear_invalidates_old_snapshot_and_id_reuse_does_not_revive_it(self):
        packet=self.publish();result=db.clear_research_data()
        self.assertTrue(result['exports_invalidated']);self.assertEqual(result['clear_epoch'],packet['clear_epoch']+1)
        self.assertTrue(self.bundle.exists())
        with self.assertRaisesRegex(snapshots.ResearchExportError,'predates'):db.read_research_export()
        new=db.save_setup(setup('new-after-clear'));self.assertEqual(new,self.sid)
        with self.assertRaises(snapshots.ResearchExportError):db.read_research_export()
        db.export_to_json();self.assertEqual(db.read_research_export()['snapshot']['setups'][0]['name'],'new-after-clear')

    def test_empty_clear_also_changes_epoch(self):
        db.clear_research_data();packet=self.publish();db.clear_research_data()
        self.assertGreater(db.get_db_stats()['research_state']['clear_epoch'],packet['clear_epoch'])
        with self.assertRaises(snapshots.ResearchExportError):db.read_research_export()

    def test_failed_clear_backup_keeps_rows_revision_and_snapshot_valid(self):
        self.publish();state=db.get_db_stats()['research_state']
        with patch.object(db,'_backup_snapshot',side_effect=OSError('backup denied')),self.assertRaises(OSError):db.clear_research_data()
        self.assertEqual(state,db.get_db_stats()['research_state'])
        self.assertEqual(db.read_research_export()['validation']['status'],'MATCHES_STORED_REVISION')

    def test_transaction_rollback_reverts_revision_as_well_as_rows(self):
        self.publish();state=db.get_db_stats()['research_state']
        with self.assertRaises(RuntimeError):
            with db._write_connection() as conn:
                conn.execute('UPDATE setups SET name="uncommitted" WHERE id=?',(self.sid,))
                raise RuntimeError('abort')
        self.assertEqual(state,db.get_db_stats()['research_state']);self.assertEqual(db.get_pending_setups()[0]['name'],'fixture')
        self.assertEqual(db.read_research_export()['validation']['status'],'MATCHES_STORED_REVISION')

    def test_all_research_table_mutations_increment_revision_transactionally(self):
        rev=db.get_db_stats()['research_state']['revision']
        db.save_all_signal({**setup(),'direction':'BULLISH','signal':'BUY'});db.save_tick(100)
        self.assertEqual(db.get_db_stats()['research_state']['revision'],rev+2)
        self.raw('UPDATE setups SET name="revised" WHERE id=?',(self.sid,));self.raw('DELETE FROM all_signals')
        self.assertEqual(db.get_db_stats()['research_state']['revision'],rev+4)

    def test_later_storage_writes_are_labeled_historical_not_live(self):
        self.publish();db.save_setup(setup('later'))
        result=db.read_research_export()
        self.assertEqual(result['validation']['status'],'HISTORICAL_SNAPSHOT')
        self.assertGreater(result['validation']['database_revision'],result['validation']['snapshot_revision'])
        self.assertEqual(len(result['snapshot']['setups']),1)

    def test_checksum_corruption_rejected_without_returning_rows(self):
        packet=self.publish();packet['setups'][0]['entry']=300
        self.bundle.write_text(json.dumps(packet))
        with self.assertRaisesRegex(snapshots.ResearchExportError,'checksum'):db.read_research_export()

    def test_recomputed_checksum_cannot_hide_contradictory_analytics(self):
        packet=self.publish();packet['analytics']['total']=999;self.reseal(packet)
        with self.assertRaisesRegex(snapshots.ResearchExportError,'analytics contradict'):db.read_research_export()

    def test_duplicate_json_keys_rejected(self):
        self.bundle.write_text('{"format": "a", "format": "b"}')
        with self.assertRaisesRegex(snapshots.ResearchExportError,'Duplicate JSON'):db.read_research_export()

    def test_nonfinite_invalid_utf8_truncated_and_nonmapping_json_rejected(self):
        for raw in (b'{"x":NaN}',b'{"x":Infinity}',b'{"x":1e999}',b'\xff',b'{"x":',b'[]'):
            with self.subTest(raw=raw):
                self.bundle.write_bytes(raw)
                with self.assertRaises(snapshots.ResearchExportError):db.read_research_export()

    def test_invalid_format_identity_counts_truncation_or_timestamp_rejected(self):
        original=self.publish()
        changes=[('format_version',True),('format_version',999),('export_id','bad'),('history_id','BAD'),
                 ('clear_epoch',False),('state_revision',-1),('signals_truncated',True),
                 ('exported_at','2026-01-01'),('exported_at',(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()),
                 ('source_counts',{'setups':0,'signals':0,'price_ticks':0})]
        for key,value in changes:
            with self.subTest(key=key,value=value):
                packet=copy.deepcopy(original);packet[key]=value;self.reseal(packet)
                with self.assertRaises(snapshots.ResearchExportError):db.read_research_export()

    def test_duplicate_or_invalid_setup_identifiers_rejected(self):
        original=self.publish()
        for change in ('duplicate','zero','bool'):
            packet=copy.deepcopy(original)
            if change=='duplicate':packet['setups']*=2;packet['source_counts']['setups']=2
            else:packet['setups'][0]['id']=0 if change=='zero' else True
            self.reseal(packet)
            with self.subTest(change=change),self.assertRaises(snapshots.ResearchExportError):db.read_research_export()

    def test_future_revision_and_foreign_profile_or_history_rejected(self):
        original=self.publish()
        for key,value in [('state_revision',original['state_revision']+1),('history_id','f'*32),
                          ('research_profile',{**original['research_profile'],'symbol':'OTHER'})]:
            packet=copy.deepcopy(original);packet[key]=value
            if key=='research_profile':packet['analytics']['research_profile']=value
            self.reseal(packet)
            with self.subTest(key=key),self.assertRaises(snapshots.ResearchExportError):db.read_research_export()

    def test_owned_snapshot_access_fails_after_verification_suspension(self):
        self.publish();db.suspend_research_binding()
        with self.assertRaises(db.ResearchProfileError):db.read_research_export()
        with self.assertRaises(db.ResearchProfileError):db.export_to_json()

    def test_backup_rollback_detects_snapshot_ahead_of_restored_database(self):
        backup=db.backup_database();db.save_setup(setup('after-backup'));self.publish()
        with closing(sqlite3.connect(backup)) as source,closing(sqlite3.connect(self.path)) as destination:
            source.backup(destination)
        db.init_db();db.bind_research_profile(A,'XAUUSDm')
        with self.assertRaisesRegex(snapshots.ResearchExportError,'ahead'):db.read_research_export()

    def test_reader_and_writer_enforce_same_size_limit(self):
        self.publish();before=self.bundle.read_bytes()
        with patch.object(snapshots,'MAX_SNAPSHOT_BYTES',20):
            with self.assertRaises(snapshots.ResearchExportError):db.read_research_export()
            with self.assertRaises(snapshots.ResearchExportError):db.export_to_json()
        self.assertEqual(before,self.bundle.read_bytes())

    def test_revision_counter_overflow_fails_write_without_corrupting_state(self):
        self.raw('UPDATE research_export_state SET revision=?',(2**63-1,))
        with self.assertRaises(sqlite3.IntegrityError):db.save_setup(setup('overflow'))
        self.assertEqual(db.get_db_stats()['total'],1)
        self.assertEqual(db.get_db_stats()['research_state']['revision'],2**63-1)

    def test_history_identity_and_counters_cannot_regress_or_be_replaced(self):
        for sql in ('DELETE FROM research_export_state','UPDATE research_export_state SET history_id="bad"',
                    'UPDATE research_export_state SET revision=0','INSERT OR REPLACE INTO research_export_state SELECT * FROM research_export_state'):
            with self.subTest(sql=sql),self.assertRaises(sqlite3.IntegrityError):self.raw(sql)
        state=db.get_db_stats()['research_state'];db.init_db();db.bind_research_profile(A,'XAUUSDm')
        self.assertEqual(state,db.get_db_stats()['research_state'])

    def test_missing_current_state_is_rejected_not_silently_regenerated(self):
        self.raw('DROP TRIGGER immutable_export_state_delete')
        self.raw('DELETE FROM research_export_state')
        with self.assertRaises(db.ResearchProfileError):db.init_db()
        self.assertEqual(self.raw('SELECT COUNT(*) FROM research_export_state')[0][0],0)
        self.assertEqual(self.raw('SELECT COUNT(*) FROM setups')[0][0],1)

    def test_clear_counter_cannot_exceed_stored_revision(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.raw('UPDATE research_export_state SET clear_epoch=revision+1')

    def test_export_writer_reservation_blocks_independent_mutation_until_publication(self):
        ready=threading.Event();done=threading.Event();errors=[];thread=None;original=db.atomic_write_json
        def writer():
            try:
                with closing(sqlite3.connect(self.path,timeout=5)) as conn,conn:
                    ready.set();conn.execute('UPDATE setups SET name="later-mutation" WHERE id=?',(self.sid,))
            except Exception as exc:errors.append(exc)
            finally:done.set()
        def intercepted(path,payload):
            nonlocal thread
            if path.name=='research_export.json':
                thread=threading.Thread(target=writer);thread.start();self.assertTrue(ready.wait(2))
                self.assertFalse(done.wait(.1))
            return original(path,payload)
        with patch.object(db,'atomic_write_json',side_effect=intercepted):db.export_to_json()
        thread.join(5);self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
        packet=db.read_research_export()['snapshot'];self.assertEqual(packet['setups'][0]['name'],'fixture')
        self.assertEqual(packet['analytics']['total'],len(packet['setups']))
        self.assertEqual(db.read_research_export()['validation']['status'],'HISTORICAL_SNAPSHOT')

    def test_independent_export_processes_cannot_interleave_publications(self):
        ctx=multiprocessing.get_context('spawn');ready=ctx.Queue();result=ctx.Queue();start=ctx.Event()
        workers=[ctx.Process(target=export_worker,args=(str(self.path),str(self.root),ready,start,result)) for _ in range(2)]
        for worker in workers:worker.start()
        for worker in workers:ready.get(timeout=15)
        start.set()
        for worker in workers:worker.join(15);self.assertFalse(worker.is_alive());self.assertEqual(worker.exitcode,0)
        results=[result.get(timeout=2) for worker in workers];self.assertTrue(all(r[0]=='ok' for r in results),results)
        packet=db.read_research_export()['snapshot'];self.assertIn(packet['export_id'],[r[1] for r in results])
        for name in ('setups_export.json','signals_export.json','analytics_export.json'):
            self.assertEqual(json.loads((self.root/name).read_text())['export_id'],packet['export_id'])

    def test_abrupt_exit_before_rename_retains_prior_complete_snapshot(self):
        self.publish();before=self.bundle.read_bytes();ctx=multiprocessing.get_context('spawn')
        worker=ctx.Process(target=crash_export_worker,args=(str(self.path),str(self.root),False));worker.start();worker.join(15)
        self.assertFalse(worker.is_alive());self.assertEqual(worker.exitcode,71)
        self.assertEqual(before,self.bundle.read_bytes());db.read_research_export()
        self.assertTrue(list(self.root.glob('.research_export.json.*.tmp')))
        db.export_to_json()  # Reservation/handles recovered; orphan isn't treated as authoritative.

    def test_abrupt_exit_after_rename_exposes_complete_new_snapshot_not_mixed_rows(self):
        old=self.publish()['export_id'];ctx=multiprocessing.get_context('spawn')
        worker=ctx.Process(target=crash_export_worker,args=(str(self.path),str(self.root),True));worker.start();worker.join(15)
        self.assertFalse(worker.is_alive());self.assertEqual(worker.exitcode,72)
        packet=db.read_research_export()['snapshot'];self.assertNotEqual(old,packet['export_id'])
        self.assertEqual(len(packet['setups']),packet['analytics']['total'])
        mirror=json.loads((self.root/'setups_export.json').read_text());self.assertEqual(mirror['export_id'],old)
        self.assertFalse(mirror['authoritative']);db.export_to_json()

    def test_abrupt_clear_exit_recovers_rows_counters_and_snapshot_from_uncommitted_wal(self):
        query='''INSERT INTO setups(fired_at,fired_ts,name,direction,timeframe,entry,stop_loss,take_profit,rr,confidence)
                 SELECT fired_at,fired_ts,?,direction,timeframe,entry,stop_loss,take_profit,rr,confidence FROM setups WHERE id=?'''
        with db._write_connection() as conn:
            conn.executemany(query,[(f'recovery-{i}',self.sid) for i in range(500)])
        self.publish();state=db.get_db_stats()['research_state'];total=db.get_db_stats()['total']
        ctx=multiprocessing.get_context('spawn');worker=ctx.Process(target=crash_clear_worker,args=(str(self.path),str(self.root)))
        worker.start();worker.join(15);self.assertFalse(worker.is_alive());self.assertEqual(worker.exitcode,73)
        wal=self.path.with_name(self.path.name+'-wal');self.assertTrue(wal.exists());self.assertGreater(wal.stat().st_size,32)
        self.assertEqual(db.get_db_stats()['total'],total);self.assertEqual(db.get_db_stats()['research_state'],state)
        self.assertEqual(db.read_research_export()['validation']['status'],'MATCHES_STORED_REVISION')
        db.clear_research_data();self.assertEqual(db.get_db_stats()['total'],0)
        with self.assertRaises(snapshots.ResearchExportError):db.read_research_export()

    def test_signal_limit_is_explicit_and_not_reported_as_complete_history(self):
        query='''INSERT INTO all_signals(fired_at,fired_ts,name,direction,timeframe,entry,stop_loss,take_profit,rr,confidence,signal)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?)'''
        stamp=datetime.now(timezone.utc).isoformat()
        with db._write_connection() as conn:
            conn.executemany(query,[(stamp,float(i),f'signal-{i}','BULLISH','M5',100.,99.,102.,2.,80.,'BUY') for i in range(10001)])
        packet=self.publish();self.assertEqual(len(packet['signals']),10000);self.assertEqual(packet['source_counts']['signals'],10001)
        self.assertTrue(packet['signals_truncated']);db.read_research_export()

    def test_v3_migration_keeps_owner_rows_and_backups_without_claiming_old_revision(self):
        legacy=self.root/'legacy.db'
        with closing(sqlite3.connect(legacy)) as conn,conn:
            conn.executescript(db.SCHEMA)
            conn.execute('CREATE TABLE research_profile(id INTEGER PRIMARY KEY,account_identity_sha256 TEXT,symbol TEXT,dataset_id TEXT,bound_utc TEXT,legacy_adoption INTEGER)')
            conn.execute('INSERT INTO research_profile VALUES(1,?,?,?,?,0)',(A,'XAUUSDm','e'*32,datetime.now(timezone.utc).isoformat()))
            conn.execute('PRAGMA user_version=3')
            conn.execute('INSERT INTO price_ticks(ts,price,bid,ask) VALUES(1,100,99,101)')
        with patch.object(db,'DB_PATH',legacy):
            db.init_db();db.bind_research_profile(A,'XAUUSDm')
            state=db.get_db_stats()['research_state'];self.assertEqual(state['revision'],0)
            self.assertEqual(db.get_db_stats()['research_profile']['dataset_id'],'e'*32)
            db.save_tick(101);self.assertEqual(db.get_db_stats()['research_state']['revision'],2)  # Insert + retention delete of the old quote.
        backup=list(self.root.glob('legacy_pre_migration_v3_*.db'));self.assertEqual(len(backup),1)
        with closing(sqlite3.connect(backup[0])) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0],3)
            self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='research_export_state'").fetchone())
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM price_ticks').fetchone()[0],1)

    def test_migration_state_failure_rolls_back_schema_version_and_new_table(self):
        legacy=self.root/'partial.db'
        with closing(sqlite3.connect(legacy)) as conn,conn:
            conn.executescript(db.SCHEMA)
            conn.execute('CREATE TABLE research_profile(id INTEGER PRIMARY KEY,account_identity_sha256 TEXT,symbol TEXT,dataset_id TEXT,bound_utc TEXT,legacy_adoption INTEGER)')
            conn.execute('PRAGMA user_version=3')
        original=db._raw_conn
        class Proxy:
            def __init__(self,conn):self.conn=conn
            def __getattr__(self,key):return getattr(self.conn,key)
            def execute(self,sql,*args):
                if 'CREATE TRIGGER' in sql and 'revision_price_ticks_delete' in sql:raise OSError('forced migration failure')
                return self.conn.execute(sql,*args)
        with patch.object(db,'DB_PATH',legacy),patch.object(db,'_raw_conn',side_effect=lambda:Proxy(original())),self.assertRaises(OSError):db.init_db()
        with closing(sqlite3.connect(legacy)) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0],3)
            self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='research_export_state'").fetchone())


class SnapshotApiTests(unittest.TestCase):
    def function(self,scope):
        node=next(n for n in ast.parse((ROOT/'server.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='api_db_export_snapshot')
        node.decorator_list=[];exec(compile(ast.Module(body=[node],type_ignores=[]),'<snapshot-api>','exec'),scope)
        return scope[node.name]

    def test_snapshot_endpoint_distinguishes_scope_missing_stale_and_internal_failures(self):
        function=self.function({'DB_AVAILABLE':True,'jsonify':lambda v:v})
        errors=[(db.ResearchProfileError('unverified'),503),(FileNotFoundError('missing'),404),
                (snapshots.ResearchExportError('stale'),409),(OSError('disk'),500)]
        for error,status in errors:
            with self.subTest(error=error),patch.object(db,'read_research_export',side_effect=error):
                body,actual=function();self.assertEqual(actual,status);self.assertFalse(body['ok']);self.assertNotIn('snapshot',body)

    def test_snapshot_endpoint_success_is_saved_snapshot_not_trade_approval(self):
        function=self.function({'DB_AVAILABLE':True,'jsonify':lambda v:v})
        result={'snapshot':{'export_id':'fixture'},'validation':{'live_market_evidence':False}}
        with patch.object(db,'read_research_export',return_value=result):body=function()
        self.assertTrue(body['ok']);self.assertFalse(body['validation']['live_market_evidence'])

    def test_snapshot_endpoint_unavailable_returns_503(self):
        body,status=self.function({'DB_AVAILABLE':False,'jsonify':lambda v:v})()
        self.assertEqual(status,503);self.assertFalse(body['ok'])


class LivePacketTests(unittest.TestCase):
    def make(self, **overrides):
        import time
        now=time.time()
        state={'connected':True,'error':'','last_scan_epoch':now,'last_quote_epoch':now,
               'account_identity_sha256':A,'symbol':'XAUUSDm','scan_count':4,
               'radar':{'candidates':[{'id':'completed-memory-cycle'}]},'fib_fvg_events':[{'event':'NEW_ZONE'}]}
        state.update(price=100.1,bid=100.,ask=100.2,spread=.2)
        state.update(overrides)
        scope={'Path':Path,'json':json,'jsonify':lambda value:value,'state':state,
               'state_lock':threading.Lock(),'time':__import__('time'),'SCAN_INTERVAL':10}
        from live_publication import safe_live_view
        scope['_live_view']=lambda **kw:safe_live_view(state,scan_interval=10,include_ai=kw.get('include_ai',False))
        node=next(n for n in ast.parse((ROOT/'server.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='_json_packet')
        exec(compile(ast.Module(body=[node],type_ignores=[]),'<live-packet>','exec'),scope)
        return scope['_json_packet'],state

    def test_disconnected_error_or_missing_quote_refuses_saved_file_fallback(self):
        for changes in ({'connected':False},{'error':'account mismatch'},{'last_quote_epoch':0}):
            with self.subTest(changes=changes):
                function,_=self.make(**changes)
                with patch.object(Path,'open',side_effect=AssertionError('disk fallback')):
                    body,status=function('data/latest_radar.json',{'candidates':[]})
                self.assertEqual(status,503);self.assertFalse(body['ready']);self.assertEqual(body['candidates'],[])

    def test_fresh_completed_packet_comes_from_memory_and_is_a_copy(self):
        function,state=self.make()
        with patch.object(Path,'open',side_effect=AssertionError('disk fallback')):
            body=function('data/latest_radar.json',{'candidates':[]})
        self.assertTrue(body['ready']);self.assertEqual(body['publication']['symbol'],'XAUUSDm')
        self.assertEqual(body['candidates'][0]['id'],'completed-memory-cycle')
        body['candidates'][0]['id']='changed';self.assertEqual(state['radar']['candidates'][0]['id'],'completed-memory-cycle')

    def test_polling_freshness_cannot_mask_stale_broker_observation(self):
        import time
        function,_=self.make(last_quote_epoch=time.time()-31)
        body,status=function('data/latest_radar.json',{'candidates':[]})
        self.assertEqual(status,503);self.assertIn('stale',body['message'])

    def test_future_nonfinite_or_old_cycle_timestamps_are_rejected(self):
        import time
        for changes in ({'last_quote_epoch':float('nan')},{'last_scan_epoch':float('inf')},
                        {'last_scan_epoch':time.time()+10},{'last_quote_epoch':time.time()+10},
                        {'last_scan_epoch':time.time()-31}):
            with self.subTest(changes=changes):
                function,_=self.make(**changes);body,status=function('data/latest_radar.json',{'candidates':[]})
                self.assertEqual(status,503);self.assertFalse(body['ready'])

    def test_unverified_identity_or_missing_symbol_fails_closed(self):
        for changes in ({'account_identity_sha256':'bad'},{'symbol':''}):
            function,_=self.make(**changes);body,status=function('data/latest_radar.json',{'candidates':[]})
            self.assertEqual(status,503);self.assertFalse(body['ready'])

    def test_event_endpoint_wraps_completed_in_memory_events(self):
        function,_=self.make();body=function('data/latest_fib_fvg_events.json',{'events':[]})
        self.assertEqual(body['event_count'],1);self.assertEqual(body['events'][0]['event'],'NEW_ZONE')
        self.assertEqual(body['publication']['scan_count'],4)

    def test_unknown_empty_or_nonfinite_packet_is_not_published_as_ready(self):
        function,_=self.make();body,status=function('data/unknown.json',{})
        self.assertEqual(status,404)
        for changes in ({'radar':{}},{'radar':{'value':float('inf')}}):
            function,_=self.make(**changes);body,status=function('data/latest_radar.json',{'candidates':[]})
            self.assertEqual(status,503);self.assertFalse(body['ready'])

    def test_all_named_packet_endpoints_use_completed_memory_state(self):
        mapping={'latest_radar.json':'radar','latest_candle_matrix.json':'candle_matrix',
                 'latest_fib_fvg.json':'fib_fvg','latest_fib_fvg_research.json':'fib_fvg_research',
                 'latest_smc_price_action.json':'smc_price_action','latest_ma_rsi.json':'ma_rsi',
                 'latest_gold_intelligence.json':'gold_intelligence'}
        function,state=self.make()
        for name,key in mapping.items():
            state[key]={'marker':key}
            with self.subTest(key=key):
                body=function('data/'+name,{})
                self.assertTrue(body['ready']);self.assertEqual(body['marker'],key)

    def test_scanner_saves_quote_timestamp_and_resolved_symbol_only_in_success_publication(self):
        source=(ROOT/'server.py').read_text();node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='scanner_loop')
        assignments={ast.unparse(target):ast.unparse(n.value) for n in ast.walk(node) if isinstance(n,ast.Assign) for target in n.targets}
        self.assertEqual(assignments["published['last_quote_epoch']"],"tick['time'].timestamp()")
        self.assertEqual(assignments["published['symbol']"],'session_symbol')


class AiExportConsistencyTests(unittest.TestCase):
    def test_live_ai_packet_rejects_identity_mismatch_in_completed_cache(self):
        function,state=LivePacketTests().make()
        state['ai_export_snapshot']={'symbol':'XAUUSDm','source':{'account_identity_sha256':'b'*64}}
        body,status=function('data/latest_ai_export_source.json',{})
        self.assertEqual(status,503);self.assertFalse(body['ready'])

    def test_valid_ai_packet_and_explicit_packet_readiness_are_preserved(self):
        function,state=LivePacketTests().make()
        state['ai_export_snapshot']={'symbol':'XAUUSDm','source':{'account_identity_sha256':A}}
        body=function('data/latest_ai_export_source.json',{})
        self.assertEqual(body['publication']['source'],'COMPLETED_WEB_SCANNER_CYCLE')
        state['radar']['ready']=False
        self.assertFalse(function('data/latest_radar.json',{})['ready'])

    def test_web_ai_endpoint_does_not_export_when_completed_cycle_is_unavailable(self):
        from types import SimpleNamespace
        function=self.endpoint({'request':SimpleNamespace(method='POST'),'_json_packet':lambda *a:({'ready':False},503),
                                'export_latest_to_desktop':MagicMock(),'jsonify':lambda v:v})
        body,status=function();self.assertEqual(status,503)

    def endpoint(self,scope):
        node=next(n for n in ast.parse((ROOT/'server.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='api_export_ai_analysis')
        node.decorator_list=[];exec(compile(ast.Module(body=[node],type_ignores=[]),'<ai-endpoint>','exec'),scope)
        return scope[node.name]

    def test_web_ai_endpoint_passes_memory_instead_of_reading_disk(self):
        from types import SimpleNamespace
        snapshot={'symbol':'XAUUSDm','publication':{'source':'COMPLETED_WEB_SCANNER_CYCLE'}}
        export=MagicMock(return_value=Path('/tmp/fixture.txt'))
        function=self.endpoint({'request':SimpleNamespace(method='POST'),
            '_json_packet':lambda *a:SimpleNamespace(get_json=lambda:snapshot),
            'export_latest_to_desktop':export,'jsonify':lambda v:v})
        self.assertTrue(function()['ok']);export.assert_called_once_with(snapshot=snapshot)

    def test_desktop_exports_do_not_collide_when_clock_is_frozen(self):
        import analysis_export as exporter
        snapshot={'symbol':'XAUUSDm','candles':{}}
        clock=MagicMock();clock.now.return_value=datetime(2026,1,1,tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder,patch.object(exporter,'datetime',clock):
            first=exporter.export_latest_to_desktop(output_directory=folder,snapshot=snapshot)
            second=exporter.export_latest_to_desktop(output_directory=folder,snapshot=snapshot)
            self.assertNotEqual(first,second);self.assertTrue(first.exists());self.assertTrue(second.exists())

    def test_failed_text_replace_leaves_no_partial_output_or_temporary(self):
        import analysis_export as exporter
        with tempfile.TemporaryDirectory() as folder,patch.object(app_paths,'_replace_with_retry',side_effect=OSError('rename denied')):
            with self.assertRaises(OSError):exporter.export_latest_to_desktop(output_directory=folder,snapshot={'symbol':'XAUUSDm','candles':{}})
            self.assertEqual(list(Path(folder).iterdir()),[])

    def test_file_export_is_labeled_historical_even_if_source_claims_live(self):
        import analysis_export as exporter
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.json'
            source.write_text(json.dumps({'symbol':'XAUUSDm','candles':{},'publication':{'source':'LIVE'}}))
            output=exporter.export_latest_to_desktop(source,folder)
            self.assertIn('HISTORICAL_FILE_SOURCE_NOT_LIVE_VERIFIED',output.read_text())

    def test_nonfinite_and_duplicate_ai_source_documents_are_rejected(self):
        import analysis_export as exporter
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.json'
            for text in ('{"symbol":"XAUUSDm","value":NaN}','{"symbol":"XAUUSDm","symbol":"OTHER"}'):
                source.write_text(text)
                with self.assertRaises(ValueError):exporter.export_latest_to_desktop(source,folder)
            self.assertFalse(list(Path(folder).glob('*.txt')))

    def test_text_publication_has_utf8_and_preserves_prior_document_on_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'test.txt';app_paths.atomic_write_text(path,'Gold — 金')
            self.assertEqual(path.read_text(),'Gold — 金')
            with patch.object(app_paths,'_replace_with_retry',side_effect=OSError('rename denied')),self.assertRaises(OSError):
                app_paths.atomic_write_text(path,'changed')
            self.assertEqual(path.read_text(),'Gold — 金');self.assertFalse(list(Path(folder).glob('*.tmp')))


if __name__=='__main__':unittest.main()
