"""Backup publication/retention fixtures; no broker or production histories."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import errno
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
import database as db
try:
    import sqlite_backup as backup
except ImportError:
    backup=None

ROOT=Path(__file__).resolve().parents[1]
REAL_CONNECT=sqlite3.connect


def setup():return {'name':'fixture','direction':'BUY','timeframe':'M5','entry':100.,'sl':99.,'tp':102.,'rr':2.,'confidence':80.}


@unittest.skipIf(backup is None,'new backup helper not present in baseline')
class AtomicBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.target=self.root/'recovery.db'
        self.source=REAL_CONNECT(self.root/'source.db');self.addCleanup(self.source.close)
        self.source.execute('PRAGMA journal_mode=WAL');self.source.execute('CREATE TABLE evidence(id INTEGER,value TEXT)')
        self.source.execute("INSERT INTO evidence VALUES(1,'committed')");self.source.execute('PRAGMA user_version=3');self.source.commit()

    def assert_clean(self):self.assertEqual(list(self.root.glob('.*.sqlite.tmp*')),[])

    def test_wal_source_copy_is_standalone_and_complete(self):
        path=backup.publish_sqlite_backup(self.source,self.target)
        with closing(REAL_CONNECT(path)) as reader:
            self.assertEqual(reader.execute('PRAGMA journal_mode').fetchone()[0],'delete')
            self.assertEqual(reader.execute('PRAGMA user_version').fetchone()[0],3)
            self.assertEqual(reader.execute('SELECT * FROM evidence').fetchall(),[(1,'committed')])
        self.assertFalse(Path(str(path)+'-wal').exists());self.assert_clean()

    def test_active_source_transaction_refused_before_creating_copy(self):
        self.source.execute('BEGIN IMMEDIATE')
        with self.assertRaises(RuntimeError):backup.publish_sqlite_backup(self.source,self.target)
        self.source.rollback();self.assertFalse(self.target.exists());self.assert_clean()

    def test_existing_backup_never_overwritten(self):
        self.target.write_bytes(b'original backup')
        with self.assertRaises(FileExistsError):backup.publish_sqlite_backup(self.source,self.target)
        self.assertEqual(self.target.read_bytes(),b'original backup');self.assert_clean()

    def test_dangling_symlink_target_is_not_followed(self):
        try:self.target.symlink_to(self.root/'absent.db')
        except OSError:self.skipTest('symlink unavailable')
        with self.assertRaises(FileExistsError):backup.publish_sqlite_backup(self.source,self.target)
        self.assertTrue(self.target.is_symlink());self.assert_clean()

    def test_partial_copy_failure_never_publishes_final_name(self):
        class Partial:
            in_transaction=False
            def backup(self,destination):
                destination.execute('CREATE TABLE partial(id INTEGER)');destination.commit();raise OSError('partial copy')
        with self.assertRaises(OSError):backup.publish_sqlite_backup(Partial(),self.target)
        self.assertFalse(self.target.exists());self.assert_clean()

    def test_integrity_failure_never_publishes(self):
        class BadCheck(sqlite3.Connection):
            def execute(self,sql,*args):
                if sql=='PRAGMA quick_check':return Mock(fetchall=lambda:[('not ok',)])
                return super().execute(sql,*args)
        with patch('sqlite_backup.sqlite3.connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=BadCheck))):
            with self.assertRaises(RuntimeError):backup.publish_sqlite_backup(self.source,self.target)
        self.assertFalse(self.target.exists());self.assert_clean()

    def test_file_fsync_failure_aborts_publication(self):
        with patch('sqlite_backup.os.fsync',side_effect=OSError('sync failed')):
            with self.assertRaises(OSError):backup.publish_sqlite_backup(self.source,self.target)
        self.assertFalse(self.target.exists());self.assert_clean()

    def test_link_failure_has_no_nonatomic_fallback(self):
        with patch('sqlite_backup.os.link',side_effect=OSError(errno.ENOTSUP,'unsupported')),patch('sqlite_backup.time.sleep') as delay:
            with self.assertRaises(OSError):backup.publish_sqlite_backup(self.source,self.target)
            delay.assert_not_called()
        self.assertFalse(self.target.exists());self.assert_clean()

    def test_raced_destination_is_never_overwritten(self):
        original=backup._link_no_overwrite
        def race(stage,target):target.write_bytes(b'other writer');original(stage,target)
        with patch.object(backup,'_link_no_overwrite',side_effect=race):
            with self.assertRaises(FileExistsError):backup.publish_sqlite_backup(self.source,self.target)
        self.assertEqual(self.target.read_bytes(),b'other writer');self.assert_clean()

    def test_final_name_is_absent_until_closed_validated_copy_is_ready(self):
        original=backup._link_no_overwrite;observed=[]
        def inspect(stage,target):
            observed.append(not target.exists())
            with closing(REAL_CONNECT(stage)) as reader:
                self.assertEqual(reader.execute('SELECT * FROM evidence').fetchall(),[(1,'committed')])
                self.assertEqual(reader.execute('PRAGMA journal_mode').fetchone()[0],'delete')
            original(stage,target)
        with patch.object(backup,'_link_no_overwrite',side_effect=inspect):backup.publish_sqlite_backup(self.source,self.target)
        self.assertEqual(observed,[True]);self.assert_clean()

    def test_transient_windows_link_error_retries_without_overwrite(self):
        original=backup.os.link;calls=[]
        def link(stage,target):
            calls.append(True)
            if len(calls)<3:
                error=PermissionError('sharing');error.winerror=32;raise error
            return original(stage,target)
        with patch('sqlite_backup.os.link',side_effect=link),patch('sqlite_backup.time.sleep') as delay:
            backup.publish_sqlite_backup(self.source,self.target)
            self.assertEqual([call.args[0] for call in delay.call_args_list],[.05,.1])
        self.assertTrue(self.target.exists());self.assert_clean()

    def test_existing_target_error_is_never_retried(self):
        with patch('sqlite_backup.os.link',side_effect=FileExistsError('exists')),patch('sqlite_backup.time.sleep') as delay:
            with self.assertRaises(FileExistsError):backup.publish_sqlite_backup(self.source,self.target)
            delay.assert_not_called()
        self.assert_clean()


class BackupIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.path=self.root/'scanner.db'
        self.paths=patch.multiple(db,DATA_DIR=self.root,DB_PATH=self.path);self.paths.start();self.addCleanup(self.paths.stop)
        db.init_db();db.save_setup(setup())

    def test_same_clock_automatic_backups_are_distinct(self):
        class Frozen:
            @staticmethod
            def now(*args):return datetime(2026,1,1,tzinfo=timezone.utc)
        with patch.object(db,'datetime',Frozen):a=db.backup_database();b=db.backup_database()
        self.assertNotEqual(a,b);self.assertTrue(a.exists());self.assertTrue(b.exists())

    def test_clear_retention_protects_new_backup_against_future_mtime(self):
        older=self.root/'scanner_backup_future.db'
        with closing(REAL_CONNECT(older)) as conn:conn.execute('CREATE TABLE old(id INTEGER)')
        os.utime(older,(4102444800,4102444800))
        with patch.dict(os.environ,{'XAUUSD_BACKUP_RETENTION':'1'}):result=db.clear_research_data()
        saved=Path(result['backup_path']);self.assertTrue(saved.exists());self.assertFalse(older.exists())
        with closing(REAL_CONNECT(saved)) as conn:self.assertEqual(conn.execute('SELECT COUNT(*) FROM setups').fetchone()[0],1)
        self.assertEqual(db.get_db_stats()['total'],0)

    def test_retention_skips_directories_and_symlinks(self):
        directory=self.root/'scanner_backup_directory.db';directory.mkdir();os.utime(directory,(1,1))
        external=self.root/'external.db';external.write_bytes(b'retained')
        link=self.root/'scanner_backup_link.db'
        try:link.symlink_to(external)
        except OSError:self.skipTest('symlink unavailable')
        with patch.dict(os.environ,{'XAUUSD_BACKUP_RETENTION':'1'}):saved=db.backup_database()
        self.assertTrue(saved.exists());self.assertTrue(directory.is_dir());self.assertTrue(link.is_symlink())
        self.assertEqual(external.read_bytes(),b'retained')

    def test_old_retention_permission_failure_does_not_invalidate_new_copy(self):
        old=self.root/'scanner_backup_old.db';old.write_bytes(b'old');os.utime(old,(1,1))
        original=Path.unlink
        def unlink(path,*a,**k):
            if path==old:raise PermissionError('retention denied')
            return original(path,*a,**k)
        with patch.dict(os.environ,{'XAUUSD_BACKUP_RETENTION':'1'}),patch.object(Path,'unlink',unlink),patch.object(db,'warn_rate_limited') as warning:
            saved=db.backup_database();self.assertTrue(saved.exists());self.assertTrue(old.exists());warning.assert_called()

    def test_failed_copy_leaves_no_final_backup_and_preserves_rows(self):
        class Partial(sqlite3.Connection):
            def backup(self,target,*a,**k):target.execute('CREATE TABLE partial(id INTEGER)');target.commit();raise OSError('failed copy')
        with patch('database.sqlite3.connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=Partial))):
            with self.assertRaises(OSError):db.clear_research_data()
        self.assertEqual(list(self.root.glob('scanner_backup_*.db')),[])
        self.assertEqual(list(self.root.glob('.*.sqlite.tmp*')),[])
        self.assertEqual(db.get_db_stats()['total'],1)

    @unittest.skipIf(backup is None,'new helper not present in baseline')
    def test_failed_publication_blocks_clear_before_delete(self):
        with patch('sqlite_backup.os.link',side_effect=OSError('publication denied')):
            with self.assertRaises(OSError):db.clear_research_data()
        self.assertEqual(db.get_db_stats()['total'],1);self.assertEqual(list(self.root.glob('scanner_backup_*.db')),[])

    def test_hidden_orphan_not_counted_as_completed_backup(self):
        hidden=self.root/'.scanner_backup_orphan.db.incomplete.sqlite.tmp';hidden.write_bytes(b'incomplete')
        with patch.dict(os.environ,{'XAUUSD_BACKUP_RETENTION':'1'}):saved=db.backup_database()
        self.assertTrue(hidden.exists());self.assertTrue(saved.exists())

    @unittest.skipIf(backup is None,'new helper not present in baseline')
    def test_web_migration_backup_holds_writer_reservation(self):
        legacy=self.root/'legacy.db'
        with closing(REAL_CONNECT(legacy)) as conn:
            conn.executescript(db.SCHEMA);conn.execute('CREATE TABLE fixture_history(value TEXT)')
            conn.execute("INSERT INTO fixture_history VALUES('before')");conn.execute('PRAGMA user_version=2');conn.commit()
        observed=[]
        class Observe(sqlite3.Connection):
            def backup(self,target,*a,**k):
                with closing(REAL_CONNECT(legacy,timeout=0)) as writer:
                    try:writer.execute("UPDATE fixture_history SET value='crossed'");writer.commit();observed.append(False)
                    except sqlite3.OperationalError:observed.append(True)
                return super().backup(target,*a,**k)
        with patch.object(db,'DB_PATH',legacy),patch('database.sqlite3.connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=Observe))):db.init_db()
        self.assertEqual(observed,[True])
        with closing(REAL_CONNECT(legacy)) as reader:self.assertEqual(reader.execute('SELECT value FROM fixture_history').fetchone()[0],'before')

    def test_standalone_backup_holds_writer_reservation(self):
        observed=[];path=self.path
        class Observe(sqlite3.Connection):
            def backup(self,target,*args,**kwargs):
                with closing(REAL_CONNECT(path,timeout=0)) as writer:
                    try:writer.execute("UPDATE setups SET notes='crossed'");writer.commit();observed.append(False)
                    except sqlite3.OperationalError:observed.append(True)
                return super().backup(target,*args,**kwargs)
        with patch('database.sqlite3.connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=Observe))):saved=db.backup_database()
        self.assertEqual(observed,[True]);self.assertTrue(saved.exists())


class InterruptedBackupTests(unittest.TestCase):
    def child(self,folder,after_publication=False):
        common=r'''import os,sqlite3
from pathlib import Path
import database as db
root=Path(__import__('sys').argv[1]);db.DATA_DIR=root;db.DB_PATH=root/'scanner.db'
db.init_db();db.save_setup({'name':'child','direction':'BUY','timeframe':'M5','entry':100.,'sl':99.,'tp':102.,'rr':2.,'confidence':80.})
'''
        if after_publication:
            body=r'''original=db.publish_sqlite_backup
def published(source,target):
    result=original(source,target)
    os._exit(72)
db.publish_sqlite_backup=published
db.clear_research_data()
'''
        else:
            body=r'''original=sqlite3.connect
class CrashCopy(sqlite3.Connection):
    def backup(self,target,*a,**k):
        target.execute('CREATE TABLE partial(id INTEGER)');target.commit();os._exit(71)
sqlite3.connect=lambda *a,**k:original(*a,**dict(k,factory=CrashCopy))
db.backup_database()
'''
        result=subprocess.run([sys.executable,'-c',common+body,str(folder)],cwd=ROOT,text=True,capture_output=True,timeout=15)
        return result

    def test_exit_during_partial_copy_never_leaves_final_named_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);result=self.child(root)
            self.assertEqual(result.returncode,71,result.stderr)
            self.assertEqual(list(root.glob('scanner_backup_*.db')),[])
            with closing(REAL_CONNECT(root/'scanner.db')) as conn:self.assertEqual(conn.execute('SELECT COUNT(*) FROM setups').fetchone()[0],1)
            if backup is not None:self.assertTrue(list(root.glob('.*.sqlite.tmp*')))

    @unittest.skipIf(backup is None,'new helper not present in baseline')
    def test_exit_after_publication_keeps_complete_backup_and_unmodified_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);result=self.child(root,True);self.assertEqual(result.returncode,72,result.stderr)
            copies=list(root.glob('scanner_backup_*.db'));self.assertEqual(len(copies),1)
            for path in (copies[0],root/'scanner.db'):
                with closing(REAL_CONNECT(path)) as conn:
                    self.assertEqual(conn.execute('PRAGMA quick_check').fetchone()[0],'ok')
                    self.assertEqual(conn.execute('SELECT COUNT(*) FROM setups').fetchone()[0],1)
