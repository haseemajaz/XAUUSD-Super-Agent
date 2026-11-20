"""Ownership binding durability/compatibility using synthetic temporary SQLite."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import database as db

REAL_CONNECT=sqlite3.connect
IDENTITY='a'*64
SYMBOL='XAUUSDm'


def fixture():return {'name':'fixture','direction':'BUY','timeframe':'M5','entry':100.,'sl':99.,'tp':102.,'rr':2.,'confidence':80.}


class BindingBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.path=self.root/'scanner.db'
        self.paths=patch.multiple(db,DATA_DIR=self.root,DB_PATH=self.path);self.paths.start();self.addCleanup(self.paths.stop)
        db.init_db();self.key=db._profile_key()
        self.addCleanup(lambda:db._verified_profiles.pop(self.key,None));self.addCleanup(lambda:db._live_required.discard(self.key))

    def raw(self,sql,args=()):
        with closing(REAL_CONNECT(self.path)) as conn,conn:return conn.execute(sql,args).fetchall()

    def bind(self,**kwargs):return db.bind_research_profile(IDENTITY,SYMBOL,**kwargs)

    def assert_unverified(self):
        self.assertNotIn(self.key,db._verified_profiles)
        with self.assertRaises(db.ResearchProfileError):db.get_db_stats()

    def fault_connection(self,cls):
        def connection():
            conn=REAL_CONNECT(self.path,factory=cls);conn.row_factory=sqlite3.Row;return conn
        return patch.object(db,'_raw_conn',side_effect=connection)

    def test_new_binding_close_failure_does_not_publish_verification(self):
        class BadClose(sqlite3.Connection):
            def close(self):super().close();raise OSError('close after commit')
        with self.fault_connection(BadClose),self.assertRaisesRegex(OSError,'close after commit'):self.bind()
        self.assertEqual(len(self.raw('SELECT * FROM research_profile')),1)
        self.assert_unverified()

    def test_existing_binding_close_failure_revokes_previous_verification(self):
        self.bind()
        class BadClose(sqlite3.Connection):
            def close(self):super().close();raise OSError('close existing binding')
        with self.fault_connection(BadClose),self.assertRaises(OSError):self.bind()
        self.assert_unverified()

    def test_retry_after_close_failure_reuses_persisted_generation(self):
        class BadClose(sqlite3.Connection):
            def close(self):super().close();raise OSError('close')
        with self.fault_connection(BadClose),self.assertRaises(OSError):self.bind()
        self.assert_unverified();persisted=self.raw('SELECT dataset_id FROM research_profile')[0][0]
        result=self.bind();self.assertEqual(result['dataset_id'],persisted)
        self.assertEqual(db.get_db_stats()['research_profile']['status'],'VERIFIED_CURRENT_PROCESS')

    def test_commit_failure_before_commit_keeps_binding_unverified(self):
        class BadCommit(sqlite3.Connection):
            def commit(self):raise sqlite3.OperationalError('before commit')
        with self.fault_connection(BadCommit),self.assertRaisesRegex(sqlite3.OperationalError,'before commit'):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_commit_reports_failure_after_persistence_requires_explicit_rebind(self):
        class LateCommit(sqlite3.Connection):
            def commit(self):super().commit();raise sqlite3.OperationalError('after commit')
        with self.fault_connection(LateCommit),self.assertRaises(sqlite3.OperationalError):self.bind()
        self.assert_unverified();persisted=self.raw('SELECT dataset_id FROM research_profile')[0][0]
        self.assertEqual(self.bind()['dataset_id'],persisted)

    def test_commit_and_cleanup_failure_preserves_primary_and_revokes_scope(self):
        error=sqlite3.OperationalError('primary late commit')
        class LateCommit(sqlite3.Connection):
            def commit(self):super().commit();raise error
            def rollback(self):raise OSError('secondary rollback')
            def close(self):super().close();raise RuntimeError('secondary close')
        with self.fault_connection(LateCommit):
            try:self.bind()
            except BaseException as seen:self.assertIs(seen,error)
            else:self.fail('expected commit failure')
        self.assert_unverified();self.assertIn('rollback',' '.join(error.__notes__))
        self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(1,)])

    def test_allocation_failure_revokes_previous_scope(self):
        self.bind()
        with patch.object(db,'_raw_conn',side_effect=OSError('allocation')),self.assertRaises(OSError):self.bind()
        self.assert_unverified()

    def test_begin_failure_never_publishes_verification(self):
        class BadBegin(sqlite3.Connection):
            def execute(self,sql,*args):
                if sql=='BEGIN IMMEDIATE':raise sqlite3.OperationalError('begin')
                return super().execute(sql,*args)
        with self.fault_connection(BadBegin),self.assertRaises(sqlite3.OperationalError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_future_unbound_schema_cannot_be_assigned_owner(self):
        self.raw('PRAGMA user_version=99')
        with self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])
        self.assertEqual(self.raw('PRAGMA user_version'),[(99,)])

    def test_older_schema_requires_initialization_before_binding(self):
        self.raw('PRAGMA user_version=3')
        with self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_zero_version_cannot_be_claimed_as_initialized(self):
        self.raw('PRAGMA user_version=0')
        with self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_future_bound_schema_does_not_reverify_previous_owner(self):
        prior=self.bind();self.raw('PRAGMA user_version=99')
        with self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT dataset_id FROM research_profile'),[(prior['dataset_id'],)])

    def test_malformed_export_history_blocks_binding_before_owner_insert(self):
        self.raw('DROP TRIGGER immutable_export_history');self.raw("UPDATE research_export_state SET history_id='invalid'")
        with self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_invalid_export_counters_block_binding(self):
        with closing(REAL_CONNECT(self.path)) as conn,conn:
            conn.execute('PRAGMA ignore_check_constraints=ON');conn.execute('UPDATE research_export_state SET clear_epoch=2,revision=1')
        with self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_missing_export_state_is_controlled_scope_refusal(self):
        self.raw('DROP TABLE research_export_state')
        with self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_missing_core_table_cannot_reverify_existing_profile(self):
        prior=self.bind();self.raw('DROP TABLE price_ticks')
        with self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified()
        self.assertEqual(self.raw('SELECT dataset_id FROM research_profile'),[(prior['dataset_id'],)])

    def test_known_paper_tables_block_hybrid_binding(self):
        self.raw('CREATE TABLE trades(id INTEGER)')
        with self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_unsupported_schema_refused_before_writer_reservation(self):
        self.raw('PRAGMA user_version=99');statements=[]
        class Observe(sqlite3.Connection):
            def execute(self,sql,*args):statements.append(sql);return super().execute(sql,*args)
        with self.fault_connection(Observe),self.assertRaises(db.ResearchProfileError):self.bind()
        self.assertNotIn('BEGIN IMMEDIATE',statements)
        self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_version_changed_between_preflight_and_reservation_is_refused(self):
        path=self.path;changed=[]
        class Change(sqlite3.Connection):
            def execute(self,sql,*args):
                if sql=='BEGIN IMMEDIATE' and not changed:
                    changed.append(True)
                    with closing(REAL_CONNECT(path)) as other:other.execute('PRAGMA user_version=99')
                return super().execute(sql,*args)
        with self.fault_connection(Change),self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_export_state_changed_before_reservation_is_refused(self):
        path=self.path;changed=[]
        class Change(sqlite3.Connection):
            def execute(self,sql,*args):
                if sql=='BEGIN IMMEDIATE' and not changed:
                    changed.append(True)
                    with closing(REAL_CONNECT(path)) as other,other:
                        other.execute('DROP TRIGGER immutable_export_history');other.execute("UPDATE research_export_state SET history_id='bad'")
                return super().execute(sql,*args)
        with self.fault_connection(Change),self.assertRaises(db.ResearchProfileError):self.bind()
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])

    def test_legacy_future_schema_is_not_backed_up_or_adopted(self):
        db.save_setup(fixture());self.raw('PRAGMA user_version=99')
        with self.assertRaises(db.ResearchProfileError):self.bind(allow_legacy=True)
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM setups'),[(1,)])
        self.assertEqual(list(self.root.glob('scanner_pre_profile_bind_*.db')),[])

    def test_source_close_failure_after_legacy_copy_keeps_adoption_closed(self):
        db.save_setup(fixture());created=[]
        class BadClose(sqlite3.Connection):
            def close(self):super().close();raise OSError('source close')
        def connection():
            created.append(True)
            conn=REAL_CONNECT(self.path,factory=BadClose) if len(created)==2 else db_raw()
            conn.row_factory=sqlite3.Row;return conn
        db_raw=db._raw_conn
        with patch.object(db,'_raw_conn',side_effect=connection),self.assertRaises(OSError):self.bind(allow_legacy=True)
        self.assert_unverified();self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(0,)])
        self.assertEqual(self.raw('SELECT COUNT(*) FROM setups'),[(1,)])
        self.assertEqual(len(list(self.root.glob('scanner_pre_profile_bind_*.db'))),1)

    def test_valid_repeated_binding_preserves_generation_and_returns_detached_metadata(self):
        first=self.bind();second=self.bind();self.assertEqual(first['dataset_id'],second['dataset_id'])
        second['dataset_id']='bad';self.assertEqual(db.get_db_stats()['research_profile']['dataset_id'],first['dataset_id'])
        self.assertEqual(self.raw('SELECT COUNT(*) FROM research_profile'),[(1,)])

    def test_guarded_read_refuses_known_hybrid_even_with_cached_owner(self):
        self.bind();self.raw('CREATE TABLE candles(id INTEGER)')
        with self.assertRaises(db.ResearchProfileError):db.get_db_stats()
        with self.assertRaises(db.ResearchProfileError):db.save_setup(fixture())
        self.assertEqual(self.raw('SELECT COUNT(*) FROM setups'),[(0,)])

    def test_guarded_read_missing_export_table_is_controlled_refusal(self):
        self.bind();self.raw('DROP TABLE research_export_state')
        with self.assertRaises(db.ResearchProfileError):db.get_db_stats()
