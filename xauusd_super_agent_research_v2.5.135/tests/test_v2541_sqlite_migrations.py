"""Real SQLite migration rollback and injected connection-cleanup regressions."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import database as web
import trade_ledger as paper

REAL_CONNECT=sqlite3.connect


def catalog(path):
    with closing(REAL_CONNECT(path)) as conn:
        return conn.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall(),conn.execute('PRAGMA user_version').fetchone()[0]


def legacy(path):
    ledger=paper.TradeLedger(path)
    ledger.db.execute('DROP TABLE audit_outbox');ledger.db.execute('PRAGMA user_version=1')
    ledger.db.execute('CREATE TABLE fixture_history(id INTEGER PRIMARY KEY, note TEXT)')
    ledger.db.execute("INSERT INTO fixture_history VALUES(1,'original')");ledger.db.commit();ledger.close()


class PaperMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.path=self.root/'ledger.db'

    def test_failed_post_schema_migration_rolls_back_entire_catalog(self):
        legacy(self.path);before=catalog(self.path)
        with patch.object(paper.TradeLedger,'_migrate',side_effect=OSError('migration failed')):
            with self.assertRaises(OSError):paper.TradeLedger(self.path)
        self.assertEqual(catalog(self.path),before)

    def test_late_schema_failure_on_fresh_database_leaves_no_tables(self):
        script=paper.SCHEMA+'\nCREATE TABLE injected(id INTEGER); CREATE INDEX broken ON nonexistent(id);'
        with patch.object(paper,'SCHEMA',script):
            with self.assertRaises(sqlite3.OperationalError):paper.TradeLedger(self.path)
        self.assertEqual(catalog(self.path),([],0))

    def test_failed_version_stamp_rolls_back_all_ddl(self):
        class VersionFailure(sqlite3.Connection):
            def execute(self,sql,*args):
                if sql.startswith('PRAGMA user_version='):raise OSError('version failed')
                return super().execute(sql,*args)
        with patch('trade_ledger.sqlite3.connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=VersionFailure))):
            with self.assertRaises(OSError):paper.TradeLedger(self.path)
        self.assertEqual(catalog(self.path),([],0))

    def test_partial_alter_failure_rolls_back_first_added_column(self):
        with closing(REAL_CONNECT(self.path)) as conn:
            conn.execute('''CREATE TABLE trades(id INTEGER PRIMARY KEY,signal_id TEXT UNIQUE,status TEXT,side TEXT,symbol TEXT,timeframe TEXT,pattern TEXT,opened_utc TEXT,entry REAL,stop_loss REAL,take_profit REAL,lots REAL,current_price REAL,mfe_r REAL,mae_r REAL,closed_utc TEXT,exit_price REAL,pnl_r REAL,close_reason TEXT)''')
        before=catalog(self.path)
        class AlterFailure(sqlite3.Connection):
            def execute(self,sql,*args):
                if sql.startswith('ALTER TABLE trades') and 'risk_pct' in sql:raise OSError('second alter failed')
                return super().execute(sql,*args)
        with patch('trade_ledger.sqlite3.connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=AlterFailure))):
            with self.assertRaises(OSError):paper.TradeLedger(self.path)
        self.assertEqual(catalog(self.path),before)

    def test_schema_and_migration_own_one_transaction(self):
        observed=[];original=paper.TradeLedger._migrate
        def migrate(ledger):observed.append(ledger.db.in_transaction);original(ledger)
        with patch.object(paper.TradeLedger,'_migrate',migrate):
            ledger=paper.TradeLedger(self.path);ledger.close()
        self.assertEqual(observed,[True])

    def test_trigger_and_quoted_semicolons_are_complete_statements(self):
        extra="""CREATE TABLE probe(id INTEGER PRIMARY KEY,value TEXT);CREATE TRIGGER probe_after AFTER INSERT ON probe BEGIN UPDATE probe SET value='first;second' WHERE id=NEW.id; END;"""
        with patch.object(paper,'SCHEMA',paper.SCHEMA+extra):
            ledger=paper.TradeLedger(self.path)
        try:
            with ledger.db:ledger.db.execute("INSERT INTO probe VALUES(1,'before')")
            self.assertEqual(ledger.db.execute('SELECT value FROM probe').fetchone()[0],'first;second')
        finally:ledger.close()

    def test_incomplete_schema_is_rejected_and_rolled_back(self):
        with patch.object(paper,'SCHEMA',paper.SCHEMA+"CREATE TABLE broken(value TEXT DEFAULT 'unterminated"):
            with self.assertRaises((ValueError,sqlite3.Error)):paper.TradeLedger(self.path)
        self.assertEqual(catalog(self.path),([],0))

    def test_known_web_schemas_rejected_before_mutation(self):
        for version in (0,1,2,3):
            path=self.root/f'web{version}.db'
            with closing(REAL_CONNECT(path)) as conn:
                conn.execute('CREATE TABLE setups(id INTEGER PRIMARY KEY,note TEXT)')
                conn.execute('INSERT INTO setups VALUES(1,"retained")');conn.execute(f'PRAGMA user_version={version}');conn.commit()
            before=path.read_bytes()
            with self.subTest(version=version),self.assertRaises(RuntimeError):
                ledger=paper.TradeLedger(path);ledger.close()
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(list(self.root.glob(f'web{version}_pre_migration*')),[])

    def test_newer_schema_rejected_before_journal_or_schema_changes(self):
        with closing(REAL_CONNECT(self.path)) as conn:conn.execute('PRAGMA user_version=999')
        before=self.path.read_bytes()
        with self.assertRaisesRegex(RuntimeError,'newer'):paper.TradeLedger(self.path)
        self.assertEqual(self.path.read_bytes(),before)

    def test_pre_migration_backup_cannot_be_crossed_by_another_writer(self):
        legacy(self.path);blocked=[]
        path=self.path
        class ObservedBackup(sqlite3.Connection):
            def backup(self,target,*args,**kwargs):
                with closing(REAL_CONNECT(path,timeout=0)) as writer:
                    try:
                        writer.execute("UPDATE fixture_history SET note='crossed'");writer.commit();blocked.append(False)
                    except sqlite3.OperationalError:blocked.append(True)
                return super().backup(target,*args,**kwargs)
        with patch('trade_ledger.sqlite3.connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=ObservedBackup))):
            ledger=paper.TradeLedger(self.path)
        try:
            self.assertEqual(blocked,[True])
            self.assertEqual(ledger.db.execute('SELECT note FROM fixture_history').fetchone()[0],'original')
            with closing(REAL_CONNECT(ledger.migration_backup_path)) as backup:
                self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0],1)
                self.assertIsNone(backup.execute("SELECT name FROM sqlite_master WHERE name='audit_outbox'").fetchone())
                self.assertEqual(backup.execute('SELECT note FROM fixture_history').fetchone()[0],'original')
        finally:ledger.close()

    def test_failed_backup_is_removed_and_source_catalog_preserved(self):
        legacy(self.path);before=catalog(self.path)
        class FailedBackup(sqlite3.Connection):
            def backup(self,target,*args,**kwargs):
                target.execute('CREATE TABLE partial_copy(id INTEGER)');target.commit()
                raise OSError('backup failed')
        with patch('trade_ledger.sqlite3.connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=FailedBackup))):
            with self.assertRaises(OSError):paper.TradeLedger(self.path)
        self.assertEqual(catalog(self.path),before)
        self.assertEqual(list(self.root.glob('ledger_pre_migration*')),[])

    def test_same_clock_retry_retains_distinct_pre_migration_backups(self):
        legacy(self.path);before=catalog(self.path)
        class Frozen:
            @staticmethod
            def now(*args):return datetime(2026,1,1,tzinfo=timezone.utc)
        with patch.object(paper,'datetime',Frozen),patch.object(paper.TradeLedger,'_migrate',side_effect=OSError('forced')):
            for _ in range(2):
                with self.assertRaises(OSError):paper.TradeLedger(self.path)
        backups=list(self.root.glob('ledger_pre_migration_v1_*.db'))
        self.assertEqual(len(backups),2);self.assertEqual(catalog(self.path),before)
        for backup in backups:self.assertEqual(catalog(backup),before)

    def test_successful_migration_keeps_full_sync_foreign_keys_and_version(self):
        ledger=paper.TradeLedger(self.path)
        try:
            self.assertEqual(ledger.db.execute('PRAGMA journal_mode').fetchone()[0],'wal')
            self.assertEqual(ledger.db.execute('PRAGMA synchronous').fetchone()[0],2)
            self.assertEqual(ledger.db.execute('PRAGMA foreign_keys').fetchone()[0],1)
            self.assertEqual(ledger.db.execute('PRAGMA user_version').fetchone()[0],3)
            self.assertFalse(ledger.db.in_transaction);self.assertIsNone(ledger.migration_backup_path)
        finally:ledger.close()

    def test_commit_failure_rolls_back_schema_and_closes_main_connection(self):
        closed=[]
        class FailedCommit(sqlite3.Connection):
            def commit(self):raise OSError('commit failed')
            def close(self):closed.append(True);return super().close()
        with patch('trade_ledger.sqlite3.connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=FailedCommit))):
            with self.assertRaises(OSError):
                ledger=paper.TradeLedger(self.path);ledger.close()
        self.assertEqual(catalog(self.path),([],0));self.assertEqual(closed,[True])

    def test_interrupted_migration_rolls_back_ddl_and_history(self):
        legacy(self.path);before=catalog(self.path)
        def interrupted(ledger):
            ledger.db.execute("UPDATE fixture_history SET note='interrupted'")
            raise KeyboardInterrupt()
        with patch.object(paper.TradeLedger,'_migrate',interrupted):
            with self.assertRaises(KeyboardInterrupt):paper.TradeLedger(self.path)
        self.assertEqual(catalog(self.path),before)
        with closing(REAL_CONNECT(self.path)) as conn:
            self.assertEqual(conn.execute('SELECT note FROM fixture_history').fetchone()[0],'original')

    def test_other_reader_cannot_observe_half_migrated_catalog(self):
        legacy(self.path);before=catalog(self.path)
        entered=threading.Event();release=threading.Event();errors=[]
        original=paper.TradeLedger._migrate
        def held(ledger):
            entered.set()
            if not release.wait(2):raise RuntimeError('fixture timeout')
            original(ledger)
        def migrate():
            try:
                ledger=paper.TradeLedger(self.path);ledger.close()
            except BaseException as exc:errors.append(exc)
        with patch.object(paper.TradeLedger,'_migrate',held):
            worker=threading.Thread(target=migrate);worker.start()
            try:
                self.assertTrue(entered.wait(1))
                self.assertEqual(catalog(self.path),before)
            finally:release.set();worker.join(3)
        self.assertFalse(worker.is_alive());self.assertEqual(errors,[])
        self.assertEqual(catalog(self.path)[1],3)


class WebConnectionCleanupTests(unittest.TestCase):
    def test_connection_pragma_failure_closes_allocated_handle(self):
        conn=Mock();conn.execute.side_effect=OSError('pragma failed')
        with patch('database.sqlite3.connect',return_value=conn):
            with self.assertRaises(OSError):web._raw_conn()
        conn.close.assert_called_once()

    def test_connection_base_exception_still_closes_allocated_handle(self):
        conn=Mock();conn.execute.side_effect=KeyboardInterrupt()
        with patch('database.sqlite3.connect',return_value=conn):
            with self.assertRaises(KeyboardInterrupt):web._raw_conn()
        conn.close.assert_called_once()

    def test_read_rollback_failure_still_closes_handle(self):
        conn=Mock();conn.rollback.side_effect=RuntimeError('rollback failed')
        with patch.object(web,'_raw_conn',return_value=conn),patch.object(web,'_guard_profile',return_value={}):
            with self.assertRaisesRegex(RuntimeError,'rollback failed'):
                with web._read_connection():pass
        conn.close.assert_called_once()

    def test_guard_failure_with_rollback_failure_still_closes(self):
        conn=Mock();conn.rollback.side_effect=RuntimeError('rollback failed')
        with patch.object(web,'_raw_conn',return_value=conn),patch.object(web,'_guard_profile',side_effect=web.ResearchProfileError('guard failed')):
            with self.assertRaisesRegex(web.ResearchProfileError,'guard failed'):
                with web._read_connection():self.fail('guard should block yield')
        conn.close.assert_called_once()
