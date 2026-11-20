"""Drain all registered runtime work before releasing the directory lease."""
import os
import math
import threading
import time


class RuntimeWorkers:
    def __init__(self, lease, stop):
        self.lease = lease
        self.stop = stop
        self.pid = os.getpid()
        self._condition = threading.Condition()
        self._shutdown_guard = threading.Lock()
        self._shutdown_owner = None
        self._threads = []
        self._active = 0
        self._closing = False
        self._released = False
        # Strong references retain cleanup obligations after a worker exits.
        # Entries are [callable, label, completed]; only confirmed successes
        # are skipped on a subsequent shutdown retry.
        self._cleanups = []

    def _check_pid(self):
        if os.getpid() != self.pid:
            raise RuntimeError('Runtime workers cannot be reused after fork')

    def start(self, target, name):
        self._check_pid()
        if not callable(target):
            raise ValueError('Worker target must be callable')
        if not isinstance(name, str) or not name.strip():
            raise ValueError('Worker name must be a nonempty string')
        with self._condition:
            if self._closing:
                raise RuntimeError('Runtime is stopping; new work is blocked')
            # Bound the registry, but never discard a living worker.
            self._threads = [t for t in self._threads if t.is_alive()]
            thread = threading.Thread(target=target, name=name, daemon=True)
            self._threads.append(thread)
            try:
                thread.start()
            except BaseException:
                self._threads.remove(thread)
                raise
            return thread

    def register_cleanup(self, callback, name):
        """Register disposal before resource use; None/True means complete.

        False or an exception retains the obligation and blocks lease release.
        A still-registered worker may register while shutdown drains it; other
        late registrations are refused. Callbacks must be bounded/cooperative.
        """
        self._check_pid()
        if not callable(callback) or not isinstance(name, str) or not name.strip():
            raise ValueError('Cleanup requires a callable and a nonempty name')
        with self._condition:
            caller = threading.current_thread()
            if self._released or (self._closing and caller not in self._threads):
                raise RuntimeError('Runtime is stopping; cleanup registration is closed')
            self._cleanups.append([callback, name, False])

    def enter_request(self):
        self._check_pid()
        with self._condition:
            if self._closing:
                raise RuntimeError('Runtime is stopping; new requests are blocked')
            self._active += 1

    def leave_request(self):
        self._check_pid()
        with self._condition:
            if self._active <= 0:
                raise RuntimeError('Unbalanced runtime request release')
            self._active -= 1
            self._condition.notify_all()

    def shutdown(self, timeout=15.0):
        """Serialize cancellation/draining before lease release.

        The wait budget covers guard contention and worker/request draining.
        Cancellation callbacks must be bounded/cooperative: Python cannot
        interrupt an arbitrary stop callback safely. A reentrant attempt or
        exhausted contention budget returns False and never releases ownership.
        """
        self._check_pid()
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise ValueError('Shutdown timeout must be finite and nonnegative')
        try:
            timeout = float(timeout)
        except (ValueError, OverflowError) as exc:
            raise ValueError('Shutdown timeout exceeds supported range') from exc
        if not math.isfinite(timeout) or not 0 <= timeout <= threading.TIMEOUT_MAX:
            raise ValueError('Shutdown timeout exceeds the supported threading wait range')
        deadline = time.monotonic() + timeout
        caller = threading.current_thread()
        with self._condition:
            if self._released:
                return True
            if self._shutdown_owner is caller:
                return False
            # A worker must not wait on a coordinator that may be joining it.
            if self._shutdown_owner is not None and caller in self._threads:
                return False
            self._closing = True
        remaining = max(0.0, deadline - time.monotonic())
        if not self._shutdown_guard.acquire(timeout=min(remaining, threading.TIMEOUT_MAX)):
            return False
        try:
            with self._condition:
                if self._released:
                    return True
                self._shutdown_owner = caller
                threads = list(self._threads)
            # A failed callback retains ownership and permits an explicit retry.
            # Other shutdown callers cannot release the lease while it is live.
            self.stop()
            for thread in threads:
                if thread is not caller:
                    thread.join(max(0.0, deadline - time.monotonic()))
            with self._condition:
                while self._active and time.monotonic() < deadline:
                    self._condition.wait(max(0.0, deadline - time.monotonic()))
                if self._active or any(t.is_alive() for t in self._threads):
                    return False
                cleanups = list(self._cleanups)
            # No worker/request remains. Keep native cleanup outside the
            # condition lock; the shutdown guard still serializes retries.
            failures = []
            for entry in cleanups:
                callback, name, completed = entry
                if completed:
                    continue
                try:
                    if callback() is False:
                        raise RuntimeError('Runtime cleanup incomplete: ' + name)
                except BaseException as error:
                    failures.append(error)
                else:
                    entry[2] = True
            if failures:
                from app_paths import _note_cleanup_failure
                primary = failures[0]
                for secondary in failures[1:]:
                    _note_cleanup_failure(primary, secondary, context='Runtime resource cleanup')
                raise primary
            with self._condition:
                self.lease.close()
                self._released = True
                return True
        finally:
            with self._condition:
                self._shutdown_owner = None
                self._condition.notify_all()
            self._shutdown_guard.release()


# Synchronous scanner bodies use the same ownership/drain/disposal boundary
# as the web runtime, including partially constructed scanner instances.
from contextlib import contextmanager


@contextmanager
def scanner_runtime(lease, *, register_exit=None):
    from app_paths import _note_cleanup_failure
    import atexit
    lease.acquire()
    owner = None
    admitted = False
    primary = None
    try:
        owner = RuntimeWorkers(lease, lambda: None)
        (register_exit if register_exit is not None else atexit.register)(owner.shutdown)
        owner.enter_request()
        admitted = True
        yield owner
    except BaseException as error:
        primary = error
        raise
    finally:
        failures = []
        if admitted:
            try:
                owner.leave_request()
            except BaseException as error:
                failures.append(error)
        try:
            if owner is None:
                lease.close()
            elif not owner.shutdown():
                raise RuntimeError('Runtime remains active; ownership retained')
        except BaseException as error:
            failures.append(error)
        for error in failures:
            if primary is None:
                primary = error
            else:
                _note_cleanup_failure(primary, error, context='Scanner runtime exit')
        if failures and primary is failures[0]:
            raise primary
