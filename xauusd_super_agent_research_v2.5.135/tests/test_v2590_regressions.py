"""Lease release/quarantine and MT5 error preservation; no live SDK use."""
import errno,os,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from runtime_lease import RuntimeLease
from runtime_workers import RuntimeWorkers

class Handle:
    def __init__(self):
        self.closed=False;self.errors=[];self.close_calls=0;self.close_before_error=False;self.no_close=False
    def fileno(self):return 101
    def close(self):
        self.close_calls+=1
        if self.close_before_error:self.closed=True
        if self.errors:raise self.errors.pop(0)
        if not self.no_close:self.closed=True
    def seek(self,*a):return 0
    def tell(self):return 1
    def write(self,*a):return 1
    def flush(self):pass

class LeaseFailureTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.lease=RuntimeLease(Path(self.temp.name)/'runtime.lock');self.handle=Handle()
        self.open=self.enterContext(patch.object(Path,'open',return_value=self.handle))
        self.flock=self.enterContext(patch('fcntl.flock',return_value=None))
        self.addCleanup(self.dispose)
    def dispose(self):
        self.flock.side_effect=None;self.handle.errors=[];self.handle.no_close=False
        try:self.lease.close()
        except BaseException:pass
    def own(self):self.lease.acquire();return self.handle
    def observed(self,call):
        try:call()
        except BaseException as e:return e
        self.fail('expected error')
    def test_close_failure_retains_handle_for_retry(self):
        self.own();error=OSError('close');self.handle.errors=[error]
        self.assertIs(self.observed(self.lease.close),error);self.assertIs(self.lease._handle,self.handle)
        self.lease.close();self.assertTrue(self.handle.closed);self.assertIsNone(self.lease._handle)
    def test_close_failure_blocks_reentrant_acquire(self):
        self.own();self.handle.errors=[OSError('close')];self.observed(self.lease.close);calls=self.open.call_count
        with self.assertRaises(RuntimeError):self.lease.acquire()
        self.assertEqual(self.open.call_count,calls)
    def test_retry_shutdown_cannot_report_success_while_handle_open(self):
        self.own();self.handle.errors=[OSError('first'),OSError('second')];workers=RuntimeWorkers(self.lease,lambda:None)
        self.observed(lambda:workers.shutdown(0));self.assertFalse(workers._released)
        with self.assertRaises(OSError):workers.shutdown(0)
        self.assertFalse(workers._released);self.assertFalse(self.handle.closed)
        self.assertTrue(workers.shutdown(0));self.assertTrue(self.handle.closed)
    def test_unlock_error_wins_over_close_error(self):
        self.own();primary=OSError('unlock');self.flock.side_effect=primary;self.handle.errors=[OSError('close')]
        self.assertIs(self.observed(self.lease.close),primary);self.assertTrue(getattr(primary,'__notes__',[]));self.assertIs(self.lease._handle,self.handle)
    def test_unlock_interrupt_wins_over_close_error(self):
        self.own();primary=KeyboardInterrupt('unlock');self.flock.side_effect=primary;self.handle.errors=[OSError('close')]
        self.assertIs(self.observed(self.lease.close),primary)
    def test_unlock_error_wins_over_close_interrupt(self):
        self.own();primary=OSError('unlock');self.flock.side_effect=primary;self.handle.errors=[KeyboardInterrupt('close')]
        self.assertIs(self.observed(self.lease.close),primary)
    def test_unlock_failure_still_closes_and_clears_control(self):
        self.own();primary=OSError('unlock');self.flock.side_effect=primary
        self.assertIs(self.observed(self.lease.close),primary);self.assertTrue(self.handle.closed);self.assertIsNone(self.lease._handle)
    def test_close_interrupt_retains_handle(self):
        self.own();primary=KeyboardInterrupt('close');self.handle.errors=[primary]
        self.assertIs(self.observed(self.lease.close),primary);self.assertIs(self.lease._handle,self.handle)
    def test_closed_then_raised_can_be_cleared(self):
        self.own();primary=OSError('close after closed');self.handle.close_before_error=True;self.handle.errors=[primary]
        self.assertIs(self.observed(self.lease.close),primary);self.assertTrue(self.handle.closed);self.assertIsNone(self.lease._handle)
    def test_close_return_without_closing_is_refused(self):
        self.own();self.handle.no_close=True
        with self.assertRaises(RuntimeError):self.lease.close()
        self.assertIs(self.lease._handle,self.handle)
        with self.assertRaises(RuntimeError):self.lease.acquire()
    def test_body_error_wins_over_release_error(self):
        self.own();primary=ValueError('body');self.handle.errors=[OSError('close')]
        def call():
            with self.lease:raise primary
        self.assertIs(self.observed(call),primary);self.assertTrue(getattr(primary,'__notes__',[]))
    def test_body_interrupt_wins_over_release_error(self):
        self.own();primary=KeyboardInterrupt('body');self.handle.errors=[OSError('close')]
        def call():
            with self.lease:raise primary
        self.assertIs(self.observed(call),primary)
    def test_body_error_wins_over_release_interrupt(self):
        self.own();primary=ValueError('body');self.handle.errors=[KeyboardInterrupt('close')]
        def call():
            with self.lease:raise primary
        self.assertIs(self.observed(call),primary)
    def acquire_failure(self,primary,secondary):
        self.flock.side_effect=primary;self.handle.errors=[secondary]
        caught=self.observed(self.lease.acquire);self.assertIs(caught,primary);self.assertTrue(getattr(caught,'__notes__',[]))
        self.assertIs(self.lease._handle,self.handle);self.flock.side_effect=None
        with self.assertRaises(RuntimeError):self.lease.acquire()
        self.lease.close();self.assertTrue(self.handle.closed)
    def test_acquisition_error_wins_over_failed_close(self):self.acquire_failure(ValueError('acquire'),OSError('close'))
    def test_acquisition_interrupt_wins_over_failed_close(self):self.acquire_failure(KeyboardInterrupt('acquire'),OSError('close'))
    def test_acquisition_oserror_wins_over_failed_close(self):self.acquire_failure(OSError(errno.EIO,'acquire'),OSError('close'))
    def test_acquisition_error_wins_over_close_interrupt(self):self.acquire_failure(ValueError('acquire'),KeyboardInterrupt('close'))
    def test_contention_keeps_friendly_error_when_cleanup_fails(self):
        primary=OSError(errno.EAGAIN,'busy');self.flock.side_effect=primary;self.handle.errors=[OSError('close')]
        caught=self.observed(self.lease.acquire);self.assertIsInstance(caught,RuntimeError);self.assertIs(caught.__cause__,primary)
        self.assertIn('Another live scanner',str(caught));self.assertIs(self.lease._handle,self.handle)
    def test_detach_failed_close_blocks_child_reuse(self):
        self.own();self.handle.errors=[OSError('detach close')];self.observed(self.lease._detach_after_fork)
        self.assertIs(self.lease._handle,self.handle)
        with self.assertRaises(RuntimeError):self.lease.acquire()
        before=self.flock.call_count;self.lease.close();self.assertEqual(self.flock.call_count,before)
    def test_detach_never_explicitly_unlocks_control(self):
        self.own();before=self.flock.call_count;self.lease._detach_after_fork()
        self.assertEqual(self.flock.call_count,before);self.assertTrue(self.handle.closed);self.assertIsNone(self.lease._handle)
    def test_successful_close_is_idempotent_control(self):
        self.own();self.lease.close();self.lease.close();self.assertEqual(self.handle.close_calls,1)
    def test_reentrant_acquire_control(self):
        self.own();self.assertIs(self.lease.acquire(),self.lease);self.assertEqual(self.open.call_count,1)
    def test_close_unacquired_control(self):self.lease.close();self.assertEqual(self.handle.close_calls,0)
    def test_windows_locking_seam_retains_failed_close(self):
        import runtime_lease
        sdk=SimpleNamespace(LK_NBLCK=1,LK_UNLCK=2,locking=Mock())
        with patch.object(runtime_lease.os,'name','nt'),patch.dict(sys.modules,{'msvcrt':sdk}):
            self.own();self.handle.errors=[OSError('close')];self.observed(self.lease.close)
            self.assertIs(self.lease._handle,self.handle)
            with self.assertRaises(RuntimeError):self.lease.acquire()
            self.lease.close();self.assertTrue(self.handle.closed)

class NativeLeaseProofTests(unittest.TestCase):
    def test_real_lock_stays_contended_after_failed_release_and_retry(self):
        import fcntl
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'runtime.lock';lease=RuntimeLease(path).acquire();real=lease._handle
            class Wrapper:
                def __init__(self):self.fail=True
                @property
                def closed(self):return real.closed
                def fileno(self):return real.fileno()
                def close(self):
                    if self.fail:raise OSError('close denied')
                    real.close()
            wrapped=Wrapper();lease._handle=wrapped;original=fcntl.flock
            def flock(fd,operation):
                if fd==real.fileno() and operation==fcntl.LOCK_UN:raise OSError('unlock denied')
                return original(fd,operation)
            try:
                with patch('fcntl.flock',side_effect=flock):
                    workers=RuntimeWorkers(lease,lambda:None)
                    with self.assertRaises(OSError):workers.shutdown(0)
                    with self.assertRaises(OSError):workers.shutdown(0)
                    self.assertFalse(workers._released)
                    with self.assertRaises(RuntimeError):RuntimeLease(path).acquire()
            finally:
                wrapped.fail=False
                if not real.closed:lease._handle=wrapped;lease.close()
            with RuntimeLease(path):pass

class FeedCleanupTests(unittest.TestCase):
    def setUp(self):
        # Reuse the retained synthetic SDK loader, never a native broker session.
        from test_v2529_resource_failures import feed_module
        self.module,self.sdk=feed_module();self.feed=self.module.MT5Feed(retries=1)
        self.enterContext(patch.object(self.module.time,'sleep'))
    def run_fault(self,primary,secondary=None,diagnostic=None):
        self.sdk.account_info.side_effect=primary;self.sdk.shutdown.side_effect=secondary
        with patch.object(self.module.traceback,'print_exc',side_effect=diagnostic):
            try:self.feed.connect()
            except BaseException as caught:self.assertIs(caught,primary)
            else:self.fail('expected primary')
        self.assertFalse(self.feed._connected);self.assertFalse(self.feed._symbol_ok)
        self.assertEqual(self.feed._initialized,secondary is not None)
        self.sdk.shutdown.side_effect=None;self.feed.disconnect();self.assertFalse(self.feed._initialized)
    def test_cleanup_interrupt_does_not_mask_primary(self):self.run_fault(ValueError('primary'),KeyboardInterrupt('cleanup'))
    def test_cleanup_exit_does_not_mask_primary(self):self.run_fault(ValueError('primary'),SystemExit('cleanup'))
    def test_cleanup_error_and_print_failure_do_not_mask_primary(self):self.run_fault(ValueError('primary'),OSError('cleanup'),OSError('print'))
    def test_print_interrupt_does_not_mask_primary(self):self.run_fault(ValueError('primary'),OSError('cleanup'),KeyboardInterrupt('print'))
    def test_primary_interrupt_preserved_through_cleanup_interrupt(self):self.run_fault(KeyboardInterrupt('primary'),SystemExit('cleanup'))
    def test_ordinary_cleanup_failure_control(self):self.run_fault(ValueError('primary'),OSError('cleanup'))
    def test_successful_cleanup_control(self):self.run_fault(ValueError('primary'))

if __name__=='__main__':unittest.main()
