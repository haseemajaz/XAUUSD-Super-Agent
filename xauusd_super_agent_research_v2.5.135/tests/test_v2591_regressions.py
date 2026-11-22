"""Launcher cleanup fault injection. No live terminal or broker access."""
import ast
import os
import signal
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from runtime_lease import RuntimeLease
from runtime_workers import RuntimeWorkers
from test_v2529_resource_failures import scanner_class
from test_v2528_runtime_ownership import functions

class BadTextError(Exception):
    def __str__(self): raise RuntimeError('broken error formatter')

class ScannerCleanupTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.scope,self.feed,self.ledger,self.dash,self.signals,self.handlers=scanner_class(tmp.name)
        self.obj=self.scope['XAUUSDScanner']()
    def caught(self,fn):
        try:fn()
        except BaseException as e:return e
        self.fail('expected failure')
    def check_all(self):
        self.feed.disconnect.assert_called_once();self.ledger.close.assert_called_once();self.dash.invalidate.assert_called_once()
    def test_diagnostic_failure_does_not_skip_ledger_or_dashboard(self):
        self.feed.disconnect.side_effect=OSError('feed')
        with patch('traceback.print_exc',side_effect=RuntimeError('stderr')):
            self.assertFalse(self.obj._close_resources())
        self.check_all();self.assertEqual(self.obj._cleanup_completed,{'ledger','dash'})
    def test_bad_error_formatting_does_not_skip_cleanup(self):
        self.feed.disconnect.side_effect=BadTextError()
        with patch('traceback.print_exc',side_effect=BadTextError()):self.assertFalse(self.obj._close_resources())
        self.check_all()
    def test_resource_interrupt_attempts_every_resource_then_propagates(self):
        error=KeyboardInterrupt('feed');self.feed.disconnect.side_effect=error
        self.assertIs(self.caught(self.obj._close_resources),error);self.check_all()
    def test_resource_exit_attempts_every_resource_then_propagates(self):
        error=SystemExit(7);self.feed.disconnect.side_effect=error
        self.assertIs(self.caught(self.obj._close_resources),error);self.check_all()
    def test_multiple_interrupts_preserve_first(self):
        error=KeyboardInterrupt('feed');self.feed.disconnect.side_effect=error;self.ledger.close.side_effect=SystemExit(8)
        self.assertIs(self.caught(self.obj._close_resources),error);self.check_all()
        self.assertTrue(error.__notes__)
    def test_diagnostic_interrupt_attempts_remaining_resources(self):
        error=KeyboardInterrupt('stderr');self.feed.disconnect.side_effect=OSError('feed')
        with patch('traceback.print_exc',side_effect=error):self.assertIs(self.caught(self.obj._close_resources),error)
        self.check_all()
    def test_interrupted_cleanup_retries_only_unfinished_resources(self):
        self.feed.disconnect.side_effect=KeyboardInterrupt();self.caught(self.obj._close_resources)
        self.feed.disconnect.side_effect=None;self.assertTrue(self.obj._close_resources())
        self.assertEqual(self.feed.disconnect.call_count,2);self.ledger.close.assert_called_once();self.dash.invalidate.assert_called_once()
    def test_constructor_primary_survives_cleanup_interrupt(self):
        error=ValueError('constructor');self.scope['TradeChecker'].side_effect=error;self.feed.disconnect.side_effect=KeyboardInterrupt('cleanup')
        self.assertIs(self.caught(self.scope['XAUUSDScanner']),error)
        self.ledger.close.assert_called_once();self.dash.invalidate.assert_called_once()
    def test_constructor_primary_survives_diagnostic_failure(self):
        error=ValueError('constructor');self.scope['TradeChecker'].side_effect=error;self.feed.disconnect.side_effect=OSError('cleanup')
        with patch('traceback.print_exc',side_effect=BadTextError()):self.assertIs(self.caught(self.scope['XAUUSDScanner']),error)
        self.ledger.close.assert_called_once()
    def test_loop_primary_survives_cleanup_interrupt(self):
        error=ValueError('loop');self.obj._start_loop=Mock(side_effect=error);self.feed.disconnect.side_effect=KeyboardInterrupt('cleanup')
        self.assertIs(self.caught(self.obj.start),error);self.check_all()
    def test_loop_interrupt_survives_cleanup_exit(self):
        error=KeyboardInterrupt('loop');self.obj._start_loop=Mock(side_effect=error);self.feed.disconnect.side_effect=SystemExit('cleanup')
        self.assertIs(self.caught(self.obj.start),error);self.check_all()
    def test_restore_failure_does_not_replace_loop_failure(self):
        error=ValueError('loop');self.obj._start_loop=Mock(side_effect=error);self.obj._restore_signal_handlers=Mock(side_effect=OSError('restore'))
        self.assertIs(self.caught(self.obj.start),error);self.check_all()
    def test_restore_failure_wins_over_resource_interrupt_without_body_error(self):
        error=OSError('restore');self.obj._start_loop=Mock();self.obj._restore_signal_handlers=Mock(side_effect=error);self.feed.disconnect.side_effect=KeyboardInterrupt()
        self.assertIs(self.caught(self.obj.start),error);self.check_all()
    def test_successful_loop_still_propagates_cleanup_interrupt(self):
        error=KeyboardInterrupt('cleanup');self.obj._start_loop=Mock(return_value='done');self.feed.disconnect.side_effect=error
        self.assertIs(self.caught(self.obj.start),error);self.check_all()
    def test_successful_loop_refuses_incomplete_cleanup(self):
        self.obj._start_loop=Mock(return_value='done');self.feed.disconnect.side_effect=OSError()
        with patch('traceback.print_exc',side_effect=OSError()):
            with self.assertRaisesRegex(RuntimeError,'cleanup incomplete'):self.obj.start()
        self.assertEqual(self.obj._cleanup_completed,{'ledger','dash'})
    def test_restore_diagnostic_failure_attempts_both_signals(self):
        self.obj._install_signal_handlers();original=self.signals.signal.side_effect
        def fail(sig,handler):
            if sig==signal.SIGTERM:raise OSError('restore')
            return original(sig,handler)
        self.signals.signal.side_effect=fail
        with patch('traceback.print_exc',side_effect=OSError('stderr')):self.obj._restore_signal_handlers()
        self.assertIs(self.handlers[signal.SIGINT],signal.default_int_handler)
        self.assertEqual(self.obj._signal_handlers,[(signal.SIGTERM,signal.SIG_DFL)])
    def test_failed_signal_restore_can_be_retried(self):
        self.obj._install_signal_handlers();original=self.signals.signal.side_effect;self.signals.signal.side_effect=OSError('restore')
        with patch('traceback.print_exc'):self.obj._restore_signal_handlers()
        self.assertEqual(len(self.obj._signal_handlers),2)
        self.signals.signal.side_effect=original;self.obj._restore_signal_handlers()
        self.assertEqual(self.handlers,{signal.SIGINT:signal.default_int_handler,signal.SIGTERM:signal.SIG_DFL});self.assertEqual(self.obj._signal_handlers,[])
    def test_restore_interrupt_attempts_other_signal_and_retains_retry(self):
        self.obj._install_signal_handlers();original=self.signals.signal.side_effect;error=KeyboardInterrupt()
        def fail(sig,handler):
            if sig==signal.SIGTERM:raise error
            return original(sig,handler)
        self.signals.signal.side_effect=fail;self.assertIs(self.caught(self.obj._restore_signal_handlers),error)
        self.assertIs(self.handlers[signal.SIGINT],signal.default_int_handler);self.assertEqual(len(self.obj._signal_handlers),1)
    def test_external_handler_replacement_remains_untouched(self):
        self.obj._install_signal_handlers();replacement=lambda *_:None;self.handlers[signal.SIGINT]=replacement
        self.obj._restore_signal_handlers();self.assertIs(self.handlers[signal.SIGINT],replacement);self.assertEqual(self.obj._signal_handlers,[])

class StartupCleanupTests(unittest.TestCase):
    def setUp(self):
        self.lease=Mock();self.workers=Mock();self.error=ValueError('init')
        self.scope={'runtime_workers':None,'runtime_start_lock':threading.Lock(),'RuntimeWorkers':Mock(return_value=self.workers),
            'DB_AVAILABLE':False,'DB_IMPORTED':True,'atexit':SimpleNamespace(register=Mock()),'request_shutdown':Mock(),
            'init_db':Mock(side_effect=self.error),'require_research_binding':Mock(),'AuditLogger':Mock(),
            'recover_zone_tracker':Mock(),'PROJECT_ROOT':Path('/tmp'),'os':os,'_auto_export_loop':Mock(),'scanner_loop':Mock()}
        functions('server.py',['start_runtime','_start_runtime_locked'],self.scope)
    def caught(self):
        try:self.scope['start_runtime'](self.lease)
        except BaseException as e:return e
        self.fail('expected error')
    def test_startup_error_survives_shutdown_error(self):
        self.workers.shutdown.side_effect=OSError('close');self.assertIs(self.caught(),self.error)
    def test_startup_error_survives_shutdown_interrupt(self):
        self.workers.shutdown.side_effect=KeyboardInterrupt();self.assertIs(self.caught(),self.error)
    def test_stop_callback_failure_still_attempts_worker_shutdown(self):
        self.scope['request_shutdown'].side_effect=SystemExit();self.assertIs(self.caught(),self.error);self.workers.shutdown.assert_called_once()
    def test_broken_secondary_error_text_cannot_mask_startup(self):
        self.workers.shutdown.side_effect=BadTextError();self.assertIs(self.caught(),self.error)
    def test_broken_primary_note_writer_cannot_mask_startup(self):
        self.error.add_note=Mock(side_effect=KeyboardInterrupt());self.workers.shutdown.side_effect=OSError();self.assertIs(self.caught(),self.error)
    def test_failed_worker_creation_closes_acquired_lease(self):
        self.scope['RuntimeWorkers'].side_effect=self.error;self.assertIs(self.caught(),self.error);self.lease.close.assert_called_once()
    def test_failed_worker_creation_preserves_primary_if_close_fails(self):
        self.scope['RuntimeWorkers'].side_effect=self.error;self.lease.close.side_effect=KeyboardInterrupt();self.assertIs(self.caught(),self.error);self.lease.close.assert_called_once()
    def test_failed_atexit_registration_drains_workers(self):
        self.scope['atexit'].register.side_effect=self.error;self.assertIs(self.caught(),self.error);self.workers.shutdown.assert_called_once();self.scope['init_db'].assert_not_called()
    def test_unsuccessful_drain_does_not_close_lease_directly(self):
        self.workers.shutdown.return_value=False;self.assertIs(self.caught(),self.error);self.lease.close.assert_not_called();self.assertIs(self.scope['runtime_workers'],self.workers)
    def test_acquisition_failure_does_not_touch_workers_or_database(self):
        self.lease.acquire.side_effect=self.error;self.assertIs(self.caught(),self.error);self.scope['RuntimeWorkers'].assert_not_called();self.lease.close.assert_not_called()
    def test_real_lease_retained_after_shutdown_fault_and_released_on_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            lease=RuntimeLease(Path(folder)/'lock');self.scope['RuntimeWorkers']=RuntimeWorkers
            self.scope['request_shutdown'].side_effect=OSError('stop');self.assertIs(self._caught_real(lease),self.error)
            workers=self.scope['runtime_workers'];self.assertFalse(workers._released)
            with self.assertRaises(RuntimeError):RuntimeLease(lease.path).acquire()
            self.scope['request_shutdown'].side_effect=None;self.assertTrue(workers.shutdown(0));self.assertTrue(workers._released)
            with RuntimeLease(lease.path):pass
    def _caught_real(self,lease):
        try:self.scope['start_runtime'](lease)
        except BaseException as e:return e
        self.fail('expected failure')

class EntrypointCleanupTests(unittest.TestCase):
    def caught(self,call):
        try:call()
        except BaseException as error:return error
        self.fail('expected failure')
    def main_tail(self,name):
        from test_v2529_resource_failures import ROOT
        from scope_builder import compile_production
        tree=ast.parse((ROOT/name).read_text())
        main=next(n for n in tree.body if isinstance(n,ast.If) and ast.unparse(n.test)=="__name__ == '__main__'")
        tail=[main.body[-1]]
        if name=='scanner.py' and isinstance(main.body[-2],ast.Expr) and 'atexit.register' in ast.unparse(main.body[-2]):
            tail.insert(0,main.body[-2])
        return compile_production(tail,ROOT/name)
    def scanner_case(self,primary,secondary,registration=False):
        with tempfile.TemporaryDirectory() as folder:
            lease=RuntimeLease(Path(folder)/'lock');lease.acquire()
            scanner=Mock();scanner.start.side_effect=primary
            register=Mock(side_effect=primary if registration else None)
            from runtime_workers import scanner_runtime
            # v2.5.141: the __main__ tail gained a DatabaseError guard
            # (Bundle A, F3); the exec scope carries the new names the
            # tail references. Assertions below are unchanged.
            import sqlite3, sys
            from app_paths import print_database_recovery_guidance
            scope={'scanner_runtime':scanner_runtime,'lease':lease,'atexit':SimpleNamespace(register=register),'XAUUSDScanner':Mock(return_value=scanner),'config':{},'sqlite3':sqlite3,'sys':sys,'print_database_recovery_guidance':print_database_recovery_guidance}
            try:
                with patch.object(lease,'close',side_effect=secondary) as close:
                    seen=self.caught(lambda:exec(self.main_tail('scanner.py'),scope))
                    self.assertIs(seen,primary);close.assert_called_once()
                    self.assertIsNotNone(lease._handle)
            finally:lease.close()
    def test_scanner_cli_body_error_survives_close_error(self):self.scanner_case(ValueError('body'),OSError('close'))
    def test_scanner_cli_body_interrupt_survives_close_exit(self):self.scanner_case(KeyboardInterrupt('body'),SystemExit(9))
    def test_scanner_cli_registration_failure_still_closes_lease(self):self.scanner_case(ValueError('register'),OSError('close'),True)
    def server_case(self,primary,secondary):
        import sys
        app=Mock();app.run.side_effect=primary;workers=Mock();workers.shutdown.side_effect=secondary
        scope={'app':app,'workers':workers,'os':os,'sys':sys}
        seen=self.caught(lambda:exec(self.main_tail('server.py'),scope))
        self.assertIs(seen,primary if primary is not None else secondary);workers.shutdown.assert_called_once()
    def test_server_cli_error_survives_shutdown_error(self):self.server_case(ValueError('app'),OSError('shutdown'))
    def test_server_cli_interrupt_survives_shutdown_exit(self):self.server_case(KeyboardInterrupt('app'),SystemExit(9))
    def test_server_cli_cleanup_only_error_still_propagates(self):self.server_case(None,OSError('shutdown'))

if __name__=='__main__':unittest.main()
