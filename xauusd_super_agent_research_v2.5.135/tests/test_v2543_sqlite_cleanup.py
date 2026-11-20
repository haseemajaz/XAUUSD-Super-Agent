"""Failure attribution and close attempts; no real broker/account data."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch
import database as db
import sqlite_backup as backup
from trade_ledger import TradeLedger
try:
    from sqlite_resources import managed_sqlite_connection
except ImportError:
    managed_sqlite_connection=None
REAL_CONNECT=sqlite3.connect


def broken_connection():
    conn=Mock()
    conn.rollback.side_effect=OSError('secondary rollback')
    conn.close.side_effect=RuntimeError('secondary close')
    return conn


class WebFailureAttributionTests(unittest.TestCase):
    def assert_primary(self, error, work):
        try:work()
        except BaseException as seen:self.assertIs(seen,error)
        else:self.fail('expected primary error')

    def test_setup_error_survives_close_error(self):
        conn=broken_connection();error=sqlite3.OperationalError('primary setup');conn.execute.side_effect=error
        with patch.object(db.sqlite3,'connect',return_value=conn):self.assert_primary(error,db._raw_conn)
        conn.close.assert_called_once()

    def test_setup_interrupt_survives_close_error(self):
        conn=broken_connection();error=KeyboardInterrupt('primary interrupt');conn.execute.side_effect=error
        with patch.object(db.sqlite3,'connect',return_value=conn):self.assert_primary(error,db._raw_conn)
        conn.close.assert_called_once()

    def test_guard_error_survives_close_error(self):
        conn=broken_connection();error=db.ResearchProfileError('primary scope')
        with patch.object(db,'_raw_conn',return_value=conn),patch.object(db,'_guard_profile',side_effect=error):self.assert_primary(error,db.get_conn)
        conn.close.assert_called_once()

    def test_read_guard_error_survives_rollback_and_close(self):
        conn=broken_connection();error=db.ResearchProfileError('primary read guard')
        def work():
            with db._read_connection():self.fail('guard allowed yield')
        with patch.object(db,'_raw_conn',return_value=conn),patch.object(db,'_guard_profile',side_effect=error):self.assert_primary(error,work)
        conn.rollback.assert_called_once();conn.close.assert_called_once()

    def test_read_body_error_survives_rollback_and_close(self):
        conn=broken_connection();error=ValueError('primary read body')
        def work():
            with db._read_connection():raise error
        with patch.object(db,'_raw_conn',return_value=conn),patch.object(db,'_guard_profile',return_value={}):self.assert_primary(error,work)
        conn.rollback.assert_called_once();conn.close.assert_called_once()

    def test_read_begin_error_survives_cleanup(self):
        conn=broken_connection();error=sqlite3.OperationalError('primary begin');conn.execute.side_effect=error
        def work():
            with db._read_connection():self.fail('begin failed but yielded')
        with patch.object(db,'_raw_conn',return_value=conn):self.assert_primary(error,work)
        conn.close.assert_called_once()

    def test_write_body_error_still_attempts_close_after_failed_rollback(self):
        conn=broken_connection();error=ValueError('primary write body')
        def work():
            with db._write_connection():raise error
        with patch.object(db,'get_conn',return_value=conn),patch.object(db,'_guard_profile',return_value={}):self.assert_primary(error,work)
        conn.rollback.assert_called_once();conn.close.assert_called_once()

    def test_write_begin_error_survives_cleanup(self):
        conn=broken_connection();error=sqlite3.OperationalError('primary write begin');conn.execute.side_effect=error
        def work():
            with db._write_connection():self.fail('begin failed but yielded')
        with patch.object(db,'get_conn',return_value=conn):self.assert_primary(error,work)
        conn.close.assert_called_once()

    def test_commit_error_survives_rollback_and_close(self):
        conn=broken_connection();error=sqlite3.OperationalError('primary commit');conn.commit.side_effect=error
        def work():
            with db._write_connection():pass
        with patch.object(db,'get_conn',return_value=conn),patch.object(db,'_guard_profile',return_value={}):self.assert_primary(error,work)
        conn.commit.assert_called_once();conn.rollback.assert_called_once();conn.close.assert_called_once()

    def test_initialization_error_survives_cleanup(self):
        conn=broken_connection();error=sqlite3.DatabaseError('primary initialization');conn.execute.side_effect=error
        with patch.object(db,'_raw_conn',return_value=conn):self.assert_primary(error,db.init_db)
        conn.rollback.assert_called_once();conn.close.assert_called_once()

    def test_binding_scope_error_survives_cleanup(self):
        conn=broken_connection();error=db.ResearchProfileError('primary binding')
        with patch.object(db,'_raw_conn',return_value=conn),patch.object(db,'_binding_state',return_value={}),patch.object(db,'_stored_profile',side_effect=error):self.assert_primary(error,lambda:db.bind_research_profile('a'*64,'XAUUSD'))
        conn.rollback.assert_called_once();conn.close.assert_called_once()

    def test_normal_read_rollback_error_not_hidden_by_close(self):
        conn=broken_connection();error=conn.rollback.side_effect
        def work():
            with db._read_connection():pass
        with patch.object(db,'_raw_conn',return_value=conn),patch.object(db,'_guard_profile',return_value={}):self.assert_primary(error,work)
        conn.close.assert_called_once()

    def test_successful_write_close_failure_is_not_silenced(self):
        conn=Mock();error=RuntimeError('close after commit');conn.close.side_effect=error
        def work():
            with db._write_connection():pass
        with patch.object(db,'get_conn',return_value=conn),patch.object(db,'_guard_profile',return_value={}):self.assert_primary(error,work)
        conn.commit.assert_called_once();conn.rollback.assert_not_called();conn.close.assert_called_once()

    def test_normal_read_close_error_still_propagates(self):
        conn=Mock();error=RuntimeError('close after read');conn.close.side_effect=error
        def work():
            with db._read_connection():pass
        with patch.object(db,'_raw_conn',return_value=conn),patch.object(db,'_guard_profile',return_value={}):self.assert_primary(error,work)
        conn.rollback.assert_called_once();conn.close.assert_called_once()

    def test_failed_source_copy_keeps_primary_despite_source_close_error(self):
        conn=broken_connection();error=OSError('primary publication')
        with patch.object(db,'get_conn',return_value=conn),patch.object(db,'publish_sqlite_backup',side_effect=error):self.assert_primary(error,db._backup_snapshot)
        conn.close.assert_called_once()


class BackupAndPaperCleanupTests(unittest.TestCase):
    def test_failed_copy_keeps_primary_when_destination_close_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'backup.db';error=ValueError('primary copy')
            class Partial:
                in_transaction=False
                def backup(self,destination):raise error
            class BadClose(sqlite3.Connection):
                def close(self):super().close();raise RuntimeError('secondary destination close')
            with patch.object(backup.sqlite3,'connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=BadClose))):
                try:backup.publish_sqlite_backup(Partial(),target)
                except BaseException as seen:self.assertIs(seen,error)
                else:self.fail('expected copy failure')
            self.assertFalse(target.exists());self.assertEqual(list(Path(folder).glob('.*.sqlite.tmp*')),[])

    def test_paper_constructor_primary_survives_cleanup_interrupt(self):
        conn=Mock();error=sqlite3.DatabaseError('primary paper initialization');conn.execute.side_effect=error
        conn.rollback.side_effect=KeyboardInterrupt('secondary cleanup interrupt');conn.close.side_effect=RuntimeError('secondary close')
        with tempfile.TemporaryDirectory() as folder,patch('trade_ledger.sqlite3.connect',return_value=conn):
            try:TradeLedger(Path(folder)/'paper.db')
            except BaseException as seen:self.assertIs(seen,error)
            else:self.fail('expected paper failure')
        conn.rollback.assert_called_once();conn.close.assert_called_once()

    def test_failed_clear_rolls_back_rows_even_when_close_reports_failure(self):
        with tempfile.TemporaryDirectory() as folder,patch.multiple(db,DATA_DIR=Path(folder),DB_PATH=Path(folder)/'scanner.db'):
            db.init_db();db.save_setup({'name':'fixture','direction':'BUY','timeframe':'M5','entry':100.,'sl':99.,'tp':102.,'rr':2.,'confidence':80.})
            error=RuntimeError('primary before clear');conn=db.get_conn()
            class Proxy:
                def __getattr__(self,key):return getattr(conn,key)
                def close(self):conn.close();raise OSError('secondary real close')
            with patch.object(db,'get_conn',return_value=Proxy()),patch.object(db,'_backup_snapshot',side_effect=error):
                try:db.clear_research_data()
                except BaseException as seen:self.assertIs(seen,error)
                else:self.fail('expected clear failure')
            self.assertEqual(db.get_db_stats()['total'],1)

    def test_successful_backup_destination_close_error_prevents_publication(self):
        with tempfile.TemporaryDirectory() as folder:
            source=REAL_CONNECT(Path(folder)/'source.db');self.addCleanup(source.close)
            source.execute('CREATE TABLE evidence(id INTEGER)');source.commit();target=Path(folder)/'backup.db'
            class BadClose(sqlite3.Connection):
                def close(self):super().close();raise RuntimeError('close failed')
            with patch.object(backup.sqlite3,'connect',side_effect=lambda *a,**k:REAL_CONNECT(*a,**dict(k,factory=BadClose))):
                with self.assertRaisesRegex(RuntimeError,'close failed'):backup.publish_sqlite_backup(source,target)
            self.assertFalse(target.exists())


@unittest.skipIf(managed_sqlite_connection is None,'new cleanup helper absent in baseline')
class SharedCleanupTests(unittest.TestCase):
    def test_primary_identity_and_notes_preserved_for_multiple_failures(self):
        conn=broken_connection();error=ValueError('primary')
        try:
            with managed_sqlite_connection(conn,rollback_on_error=True):raise error
        except BaseException as seen:self.assertIs(seen,error)
        conn.rollback.assert_called_once();conn.close.assert_called_once()
        notes=' '.join(error.__notes__);self.assertIn('rollback',notes);self.assertIn('close',notes)

    def test_cleanup_only_failure_raises_first_after_all_attempts(self):
        conn=broken_connection();error=conn.rollback.side_effect
        try:
            with managed_sqlite_connection(conn,rollback_on_exit=True):pass
        except BaseException as seen:self.assertIs(seen,error)
        else:self.fail('cleanup failure hidden')
        conn.close.assert_called_once();self.assertIn('close',' '.join(error.__notes__))

    def test_successful_scope_has_one_close_and_no_unrequested_rollback(self):
        conn=Mock()
        with managed_sqlite_connection(conn) as owned:self.assertIs(owned,conn)
        conn.close.assert_called_once();conn.rollback.assert_not_called()

    def test_secondary_interrupt_does_not_skip_close_or_replace_primary(self):
        conn=Mock();conn.rollback.side_effect=KeyboardInterrupt('cleanup');error=SystemExit(7)
        try:
            with managed_sqlite_connection(conn,rollback_on_error=True):raise error
        except BaseException as seen:self.assertIs(seen,error)
        conn.close.assert_called_once();self.assertIn('KeyboardInterrupt',' '.join(error.__notes__))

    def test_broken_error_formatting_does_not_interrupt_cleanup(self):
        class BrokenError(RuntimeError):
            def __str__(self):raise RuntimeError('formatting failed')
        conn=Mock();conn.rollback.side_effect=BrokenError();error=ValueError('primary')
        try:
            with managed_sqlite_connection(conn,rollback_on_error=True):raise error
        except BaseException as seen:self.assertIs(seen,error)
        conn.close.assert_called_once()
