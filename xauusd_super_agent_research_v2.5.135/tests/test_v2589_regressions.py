"""Fault-injected cleanup/diagnostic contracts; only temporary local data."""
import json,os,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import app_paths
import data_manager
import fib_fvg_tracker as tracker
import sqlite_backup as backup
import database as db

class HostileError(OSError):
    def __str__(self):raise RuntimeError('error formatting failed')

class AtomicCleanupTests(unittest.TestCase):
    def run_fault(self,kind,primary=None,cleanup=None,outer=False,normal_cleanup=False):
        primary=primary if primary is not None else RuntimeError('operation failed')
        cleanup=cleanup if cleanup is not None else PermissionError('cleanup denied')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);dest=root/'state.json';dest.write_bytes(b'ORIGINAL');original=Path.unlink;attempts=[]
            def unlink(p,*a,**k):
                if p.name.endswith('.tmp') or p.name.endswith('.bak'):
                    attempts.append(p)
                    if not normal_cleanup:raise cleanup
                return original(p,*a,**k)
            def call():
                if kind=='json':return app_paths.atomic_write_json(dest,{'value':1})
                if kind=='text':return app_paths.atomic_write_text(dest,'new text')
                if kind=='bytes':return data_manager._atomic_bytes(dest,b'new bytes')
                if kind=='legacy':return tracker._backup_legacy(dest)
            patches=[patch.object(Path,'unlink',unlink)]
            fail=patch('fib_fvg_tracker.os.fsync',side_effect=primary) if kind=='legacy' else patch.object(app_paths,'_replace_with_retry',side_effect=primary)
            def invoke():
                with patches[0],fail:
                    try:call()
                    except BaseException as error:return error
                self.fail('operation unexpectedly succeeded')
            if outer:
                try:raise LookupError('outer handled exception')
                except LookupError:caught=invoke()
            else:caught=invoke()
            self.assertIs(caught,primary)
            self.assertEqual(dest.read_bytes(),b'ORIGINAL');self.assertEqual(len(attempts),1)
            if not normal_cleanup:self.assertTrue(getattr(caught,'__notes__',[]))
            else:self.assertFalse(list(root.glob('*.bak')));self.assertFalse(list(root.glob('.*.tmp')))

    def test_json_replace_failure_keeps_primary(self):self.run_fault('json')
    def test_text_replace_failure_keeps_primary(self):self.run_fault('text')
    def test_bytes_replace_failure_keeps_primary(self):self.run_fault('bytes')
    def test_legacy_backup_fsync_failure_keeps_primary(self):self.run_fault('legacy')
    def test_json_primary_interrupt_preserved(self):self.run_fault('json',KeyboardInterrupt('primary'))
    def test_text_primary_system_exit_preserved(self):self.run_fault('text',SystemExit('primary'))
    def test_bytes_primary_interrupt_preserved(self):self.run_fault('bytes',KeyboardInterrupt('primary'))
    def test_legacy_primary_interrupt_preserved(self):self.run_fault('legacy',KeyboardInterrupt('primary'))
    def test_json_secondary_interrupt_cannot_mask_primary(self):self.run_fault('json',cleanup=KeyboardInterrupt('secondary'))
    def test_text_secondary_interrupt_cannot_mask_primary(self):self.run_fault('text',cleanup=KeyboardInterrupt('secondary'))
    def test_bytes_secondary_interrupt_cannot_mask_primary(self):self.run_fault('bytes',cleanup=KeyboardInterrupt('secondary'))
    def test_legacy_secondary_interrupt_cannot_mask_primary(self):self.run_fault('legacy',cleanup=KeyboardInterrupt('secondary'))
    def test_json_hostile_error_formatting_preserves_primary(self):self.run_fault('json',cleanup=HostileError())
    def test_text_hostile_error_formatting_preserves_primary(self):self.run_fault('text',cleanup=HostileError())
    def test_bytes_hostile_error_formatting_preserves_primary(self):self.run_fault('bytes',cleanup=HostileError())
    def test_legacy_hostile_error_formatting_preserves_primary(self):self.run_fault('legacy',cleanup=HostileError())
    def test_outer_handler_does_not_replace_json_primary(self):self.run_fault('json',outer=True)
    def test_outer_handler_does_not_replace_text_primary(self):self.run_fault('text',outer=True)
    def test_outer_handler_does_not_replace_bytes_primary(self):self.run_fault('bytes',outer=True)
    def test_clean_json_failure_control(self):self.run_fault('json',normal_cleanup=True)
    def test_clean_text_failure_control(self):self.run_fault('text',normal_cleanup=True)
    def test_clean_bytes_failure_control(self):self.run_fault('bytes',normal_cleanup=True)
    def test_clean_legacy_failure_control(self):self.run_fault('legacy',normal_cleanup=True)
    def test_cleanup_only_failure_is_not_silenced_by_outer_handler(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state.json';cleanup=PermissionError('cleanup only')
            try:raise LookupError('outer')
            except LookupError:
                with patch.object(app_paths,'_replace_with_retry',return_value=None),patch.object(Path,'unlink',side_effect=cleanup):
                    with self.assertRaises(PermissionError) as caught:app_paths.atomic_write_json(p,{'value':1})
            self.assertIs(caught.exception,cleanup)
    def test_successful_json_text_bytes_controls(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state';app_paths.atomic_write_json(p,{'value':1});self.assertEqual(json.loads(p.read_text()),{'value':1})
            app_paths.atomic_write_text(p,'text');self.assertEqual(p.read_text(),'text')
            data_manager._atomic_bytes(p,b'bytes');self.assertEqual(p.read_bytes(),b'bytes');self.assertFalse(list(Path(d).glob('.*.tmp')))

class BackupCleanupTests(unittest.TestCase):
    def run_fault(self,primary=None,diagnostic=None,cleanup=None,all_fail=False):
        cleanup=cleanup if cleanup is not None else PermissionError('unlink denied')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);target=root/'backup.db';source=sqlite3.connect(':memory:')
            self.addCleanup(source.close);source.execute('CREATE TABLE evidence(value INTEGER)');source.execute('INSERT INTO evidence VALUES(7)');source.commit()
            original=Path.unlink;attempts=[]
            def unlink(p,*a,**k):
                if '.sqlite.tmp' in p.name:
                    suffix=p.name.split('.sqlite.tmp',1)[1];attempts.append(suffix)
                    if suffix=='' or all_fail:raise cleanup
                return original(p,*a,**k)
            class FailedSource:
                in_transaction=False
                def backup(self,destination):raise primary
            writer=FailedSource() if primary is not None else source
            with patch.object(Path,'unlink',unlink),patch.object(backup,'warn_rate_limited',side_effect=diagnostic) as warn:
                try:result=backup.publish_sqlite_backup(writer,target);caught=None
                except BaseException as error:result=None;caught=error
            self.assertEqual(attempts,['','-wal','-shm','-journal'])
            if primary is not None:self.assertIs(caught,primary);self.assertFalse(target.exists());self.assertTrue(getattr(caught,'__notes__',[]))
            elif isinstance(cleanup,Exception) and (diagnostic is None or isinstance(diagnostic,Exception)):
                self.assertIsNone(caught);self.assertEqual(result,target);self.assertTrue(target.exists())
                reader=sqlite3.connect(target)
                try:self.assertEqual(reader.execute('SELECT value FROM evidence').fetchall(),[(7,)])
                finally:reader.close()
            else:self.assertIs(caught,diagnostic if diagnostic is not None and not isinstance(diagnostic,Exception) else cleanup);self.assertTrue(target.exists())
            return warn.call_count
    def test_primary_not_masked_by_logging_oserror(self):self.run_fault(RuntimeError('primary'),OSError('logging'))
    def test_primary_not_masked_by_logging_interrupt(self):self.run_fault(RuntimeError('primary'),KeyboardInterrupt('logging'))
    def test_primary_interrupt_not_masked_by_logging_error(self):self.run_fault(KeyboardInterrupt('primary'),OSError('logging'))
    def test_primary_not_masked_by_unlink_interrupt(self):self.run_fault(RuntimeError('primary'),cleanup=KeyboardInterrupt('unlink'))
    def test_all_suffixes_attempted_after_logging_failure(self):self.assertEqual(self.run_fault(RuntimeError('primary'),OSError('logging'),all_fail=True),4)
    def test_published_backup_not_reported_failed_by_logger(self):self.run_fault(diagnostic=OSError('logging'))
    def test_published_backup_all_suffixes_attempted(self):self.assertEqual(self.run_fault(diagnostic=RuntimeError('logging'),all_fail=True),4)
    def test_logging_interrupt_after_success_still_propagates(self):self.run_fault(diagnostic=KeyboardInterrupt('logging'))
    def test_unlink_interrupt_after_success_still_propagates(self):self.run_fault(cleanup=KeyboardInterrupt('unlink'))
    def test_primary_not_masked_by_hostile_cleanup_formatting(self):self.run_fault(RuntimeError('primary'),cleanup=HostileError())
    def test_cleanup_warning_success_control(self):self.run_fault()
    def test_existing_target_control(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'backup.db';p.write_bytes(b'EXISTING');source=sqlite3.connect(':memory:')
            try:
                with self.assertRaises(FileExistsError):backup.publish_sqlite_backup(source,p)
                self.assertEqual(p.read_bytes(),b'EXISTING')
            finally:source.close()

class PublicationDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        paths=patch.multiple(db,DATA_DIR=self.root,DB_PATH=self.root/'scanner.db');paths.start();self.addCleanup(paths.stop);db.init_db()
    def test_mirror_logging_failure_does_not_undo_authoritative_export(self):
        original=db.atomic_write_json
        def write(path,payload):
            if path.name=='signals_export.json':raise OSError('mirror write failed')
            return original(path,payload)
        with patch.object(db,'atomic_write_json',side_effect=write),patch.object(db,'warn_rate_limited',side_effect=OSError('logger failed')):
            result=db.export_to_json()
        self.assertEqual(len(result['warnings']),1);self.assertTrue(result['bundle']['authoritative'])
        self.assertEqual(db.read_research_export()['snapshot']['export_id'],result['bundle']['export_id'])
        self.assertTrue((self.root/'analytics_export.json').exists())
    def test_mirror_logging_interrupt_not_silenced(self):
        original=db.atomic_write_json
        def write(path,payload):
            if path.name=='signals_export.json':raise OSError('mirror write failed')
            return original(path,payload)
        with patch.object(db,'atomic_write_json',side_effect=write),patch.object(db,'warn_rate_limited',side_effect=KeyboardInterrupt('stop')):
            with self.assertRaises(KeyboardInterrupt):db.export_to_json()
        self.assertTrue((self.root/'research_export.json').exists())
    def test_retention_logging_failure_keeps_published_backup_success(self):
        old=self.root/'scanner_backup_old.db';old.write_bytes(b'OLD');os.utime(old,(1,1));original=Path.unlink
        def unlink(p,*a,**k):
            if p==old:raise PermissionError('retention denied')
            return original(p,*a,**k)
        with patch.dict(os.environ,{'XAUUSD_BACKUP_RETENTION':'1'}),patch.object(Path,'unlink',unlink),patch.object(db,'warn_rate_limited',side_effect=OSError('logger failed')):
            result=db.backup_database()
        self.assertTrue(result.exists());self.assertEqual(old.read_bytes(),b'OLD')
    def test_retention_stat_logging_failure_keeps_published_backup_success(self):
        old=self.root/'scanner_backup_old.db';old.write_bytes(b'OLD');original=Path.lstat
        def lstat(p,*a,**k):
            if p==old:raise PermissionError('stat denied')
            return original(p,*a,**k)
        with patch.dict(os.environ,{'XAUUSD_BACKUP_RETENTION':'1'}),patch.object(Path,'lstat',lstat),patch.object(db,'warn_rate_limited',side_effect=OSError('logger failed')):
            result=db.backup_database()
        self.assertTrue(result.exists());self.assertEqual(old.read_bytes(),b'OLD')
    def test_mirror_exception_formatting_cannot_invalidate_export(self):
        original=db.atomic_write_json
        def write(path,payload):
            if path.name=='signals_export.json':raise HostileError()
            return original(path,payload)
        with patch.object(db,'atomic_write_json',side_effect=write),patch.object(db,'warn_rate_limited'):
            result=db.export_to_json()
        self.assertTrue(result['bundle']['authoritative']);self.assertEqual(len(result['warnings']),1)
        self.assertIn('unavailable',result['warnings'][0])
    def test_retention_unlink_error_formatting_cannot_invalidate_backup(self):
        old=self.root/'scanner_backup_old.db';old.write_bytes(b'OLD');os.utime(old,(1,1));original=Path.unlink
        def unlink(p,*a,**k):
            if p==old:raise HostileError()
            return original(p,*a,**k)
        with patch.dict(os.environ,{'XAUUSD_BACKUP_RETENTION':'1'}),patch.object(Path,'unlink',unlink),patch.object(db,'warn_rate_limited'):
            result=db.backup_database()
        self.assertTrue(result.exists());self.assertEqual(old.read_bytes(),b'OLD')
    def test_retention_stat_error_formatting_cannot_invalidate_backup(self):
        old=self.root/'scanner_backup_old.db';old.write_bytes(b'OLD');original=Path.lstat
        def lstat(p,*a,**k):
            if p==old:raise HostileError()
            return original(p,*a,**k)
        with patch.dict(os.environ,{'XAUUSD_BACKUP_RETENTION':'1'}),patch.object(Path,'lstat',lstat),patch.object(db,'warn_rate_limited'):
            result=db.backup_database()
        self.assertTrue(result.exists());self.assertEqual(old.read_bytes(),b'OLD')
    def test_authoritative_write_failure_is_still_an_error(self):
        with patch.object(db,'atomic_write_json',side_effect=OSError('authoritative write failed')):
            with self.assertRaises(OSError):db.export_to_json()
        self.assertFalse((self.root/'research_export.json').exists())

if __name__=='__main__':unittest.main()
