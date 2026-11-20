"""Deterministic shutdown/lease race tests with synthetic workers."""
import math
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
from runtime_workers import RuntimeWorkers
from runtime_lease import RuntimeLease


class ShutdownSerializationTests(unittest.TestCase):
    def workers(self, stop=lambda:None):
        lease=Mock();return RuntimeWorkers(lease,stop),lease

    def test_competing_stop_cannot_release_while_callback_active(self):
        entered=threading.Event();release=threading.Event();results=[]
        def stop():
            if threading.current_thread().name=='first':
                entered.set();release.wait(2)
        workers,lease=self.workers(stop)
        first=threading.Thread(target=lambda:results.append(workers.shutdown(2)),name='first')
        first.start()
        try:
            self.assertTrue(entered.wait(1))
            self.assertFalse(workers.shutdown(.01))
            lease.close.assert_not_called()
        finally:release.set();first.join(2)
        self.assertFalse(first.is_alive());self.assertEqual(results,[True]);lease.close.assert_called_once()

    def test_real_lease_retained_during_competing_callback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'runtime.lock';lease=RuntimeLease(path).acquire()
            entered=threading.Event();release=threading.Event()
            def stop():
                if threading.current_thread().name=='first':entered.set();release.wait(2)
            workers=RuntimeWorkers(lease,stop)
            first=threading.Thread(target=lambda:workers.shutdown(2),name='first');first.start()
            try:
                self.assertTrue(entered.wait(1));workers.shutdown(.01)
                with self.assertRaises(RuntimeError):RuntimeLease(path).acquire()
            finally:release.set();first.join(2);lease.close()
            with RuntimeLease(path):pass

    def test_reentrant_stop_does_not_release_outer_callback_lease(self):
        observations=[];calls=[]
        workers,lease=self.workers()
        def stop():
            calls.append(True)
            if len(calls)==1:
                observations.append(workers.shutdown(0))
                observations.append(lease.close.call_count)
        workers.stop=stop
        self.assertTrue(workers.shutdown(1))
        self.assertEqual(observations,[False,0]);self.assertEqual(len(calls),1)
        lease.close.assert_called_once()

    def test_concurrent_success_calls_stop_and_close_once(self):
        entered=threading.Event();release=threading.Event();results=[]
        stop=Mock(side_effect=lambda:(entered.set(),release.wait(2)))
        workers,lease=self.workers(stop)
        a=threading.Thread(target=lambda:results.append(workers.shutdown(2)));a.start()
        self.assertTrue(entered.wait(1))
        b=threading.Thread(target=lambda:results.append(workers.shutdown(2)));b.start()
        time.sleep(.02);release.set();a.join(2);b.join(2)
        self.assertFalse(a.is_alive());self.assertFalse(b.is_alive())
        self.assertEqual(results,[True,True]);stop.assert_called_once();lease.close.assert_called_once()

    def test_failed_stop_releases_guard_but_not_lease(self):
        workers,lease=self.workers(Mock(side_effect=RuntimeError('cancel failed')))
        with self.assertRaises(RuntimeError):workers.shutdown(0)
        lease.close.assert_not_called();self.assertIsNone(workers._shutdown_owner)
        workers.stop=Mock();self.assertTrue(workers.shutdown(0));lease.close.assert_called_once()

    def test_base_exception_does_not_poison_retry(self):
        workers,lease=self.workers(Mock(side_effect=KeyboardInterrupt()))
        with self.assertRaises(KeyboardInterrupt):workers.shutdown(0)
        lease.close.assert_not_called();workers.stop=lambda:None
        self.assertTrue(workers.shutdown(0))

    def test_failed_close_releases_guard_for_retry(self):
        workers,lease=self.workers();lease.close.side_effect=OSError('close failed')
        with self.assertRaises(OSError):workers.shutdown(0)
        self.assertFalse(workers._released);self.assertIsNone(workers._shutdown_owner)
        lease.close.side_effect=None;self.assertTrue(workers.shutdown(0));self.assertEqual(lease.close.call_count,2)

    def test_timeout_above_platform_range_rejected_before_stop(self):
        stop=Mock();workers,lease=self.workers(stop)
        for value in (threading.TIMEOUT_MAX*2,1e300,10**1000):
            with self.subTest(value_type=type(value)),self.assertRaises(ValueError):workers.shutdown(value)
        stop.assert_not_called();lease.close.assert_not_called();self.assertFalse(workers._closing)

    def test_bad_timeouts_do_not_change_runtime_state(self):
        workers,lease=self.workers()
        for value in (True,-1,math.inf,math.nan,'1',None):
            with self.subTest(value=value),self.assertRaises(ValueError):workers.shutdown(value)
        self.assertFalse(workers._closing);lease.close.assert_not_called()

    def test_invalid_target_rejected_before_thread_creation(self):
        workers,lease=self.workers()
        with patch('runtime_workers.threading.Thread') as constructor:
            for target in (None,1,'not callable'):
                with self.subTest(target=target),self.assertRaises(ValueError):workers.start(target,'worker')
            constructor.assert_not_called()
        self.assertEqual(workers._threads,[]);self.assertTrue(workers.shutdown(0))

    def test_invalid_worker_names_rejected(self):
        workers,lease=self.workers()
        for name in (None,'','  ',1):
            with self.subTest(name=name),self.assertRaises(ValueError):workers.start(lambda:None,name)
        self.assertEqual(workers._threads,[])

    def test_worker_shutdown_under_external_drain_retains_ownership(self):
        ready=threading.Event();go=threading.Event();results=[]
        workers,lease=self.workers(go.set)
        def work():ready.set();go.wait(2);results.append(workers.shutdown(1))
        thread=workers.start(work,'self-shutdown');self.assertTrue(ready.wait(1))
        self.assertTrue(workers.shutdown(.2));thread.join(1)
        self.assertEqual(results,[False]);lease.close.assert_called_once()

    def test_request_drain_and_blocked_new_work_under_contention(self):
        entered=threading.Event();release=threading.Event()
        workers,lease=self.workers(lambda:(entered.set(),release.wait(2)))
        workers.enter_request();results=[]
        first=threading.Thread(target=lambda:results.append(workers.shutdown(2)));first.start()
        try:
            self.assertTrue(entered.wait(1));self.assertFalse(workers.shutdown(0))
            with self.assertRaises(RuntimeError):workers.enter_request()
            with self.assertRaises(RuntimeError):workers.start(lambda:None,'late')
            lease.close.assert_not_called();workers.leave_request()
        finally:release.set();first.join(2)
        self.assertEqual(results,[True])

    def test_zero_budget_can_release_already_drained_runtime(self):
        stop=Mock();workers,lease=self.workers(stop)
        self.assertTrue(workers.shutdown(0));self.assertTrue(workers.shutdown(0))
        stop.assert_called_once();lease.close.assert_called_once()

    def test_timeout_retry_keeps_live_worker_registered(self):
        release=threading.Event();workers,lease=self.workers()
        thread=workers.start(lambda:release.wait(2),'stuck')
        try:
            self.assertFalse(workers.shutdown(.01));lease.close.assert_not_called()
            self.assertIn(thread,workers._threads)
        finally:release.set();thread.join(2)
        self.assertTrue(workers.shutdown(1));lease.close.assert_called_once()
