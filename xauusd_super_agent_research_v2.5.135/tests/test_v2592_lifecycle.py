"""Ownership must outlive incomplete resource disposal; synthetic faults only."""
import ast,os,sys,tempfile,threading,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import runtime_workers as rw
from runtime_lease import RuntimeLease
from test_v2529_resource_failures import scanner_class
from test_v2528_runtime_ownership import functions

class CleanupOwnershipTests(unittest.TestCase):
 def setUp(self):
  self.lease=Mock();self.workers=rw.RuntimeWorkers(self.lease,Mock())
 def test_pending_cleanup_refuses_release(self):
  close=Mock(return_value=False);self.workers.register_cleanup(close,'feed')
  with self.assertRaises(RuntimeError):self.workers.shutdown(0)
  self.lease.close.assert_not_called();self.assertFalse(self.workers._released)
 def test_failed_cleanup_refuses_release(self):
  error=OSError('native shutdown');self.workers.register_cleanup(Mock(side_effect=error),'feed')
  try:self.workers.shutdown(0)
  except BaseException as seen:self.assertIs(seen,error)
  else:self.fail('false shutdown success')
  self.lease.close.assert_not_called()
 def test_failed_cleanup_is_retained_for_explicit_retry(self):
  close=Mock(side_effect=[OSError('first'),None]);self.workers.register_cleanup(close,'feed')
  with self.assertRaises(OSError):self.workers.shutdown(0)
  self.assertTrue(self.workers.shutdown(0));self.assertEqual(close.call_count,2);self.lease.close.assert_called_once()
 def test_successful_cleanup_not_repeated_after_other_cleanup_fails(self):
  first=Mock();second=Mock(side_effect=[OSError('close'),None]);self.workers.register_cleanup(first,'ledger');self.workers.register_cleanup(second,'feed')
  with self.assertRaises(OSError):self.workers.shutdown(0)
  self.assertTrue(self.workers.shutdown(0));first.assert_called_once();self.assertEqual(second.call_count,2)
 def test_all_cleanups_attempted_after_interrupt(self):
  first=Mock(side_effect=KeyboardInterrupt());second=Mock();self.workers.register_cleanup(first,'feed');self.workers.register_cleanup(second,'ledger')
  with self.assertRaises(KeyboardInterrupt):self.workers.shutdown(0)
  second.assert_called_once();self.lease.close.assert_not_called()
 def test_primary_cleanup_error_wins_over_secondary_exit(self):
  error=OSError('first');self.workers.register_cleanup(Mock(side_effect=error),'feed');self.workers.register_cleanup(Mock(side_effect=SystemExit()),'ledger')
  try:self.workers.shutdown(0)
  except BaseException as seen:self.assertIs(seen,error)
  else:self.fail('expected error')
 def test_cleanup_waits_for_active_request(self):
  close=Mock();self.workers.register_cleanup(close,'feed');self.workers.enter_request();self.assertFalse(self.workers.shutdown(0));close.assert_not_called()
  self.workers.leave_request();self.assertTrue(self.workers.shutdown(0));close.assert_called_once()
 def test_cleanup_waits_for_live_worker(self):
  ready=threading.Event();done=threading.Event();close=Mock();self.workers.register_cleanup(close,'feed')
  thread=self.workers.start(lambda:(ready.set(),done.wait(3)),'fixture');self.assertTrue(ready.wait(2))
  try:self.assertFalse(self.workers.shutdown(0));close.assert_not_called()
  finally:done.set();thread.join(3)
  self.assertTrue(self.workers.shutdown(1));close.assert_called_once()
 def test_live_worker_can_register_cleanup_during_shutdown(self):
  ready=threading.Event();go=threading.Event();errors=[];close=Mock()
  def worker():
   ready.set();go.wait(3)
   try:self.workers.register_cleanup(close,'feed')
   except BaseException as error:errors.append(error)
  thread=self.workers.start(worker,'fixture');self.assertTrue(ready.wait(2));self.assertFalse(self.workers.shutdown(0));go.set();thread.join(3)
  self.assertEqual(errors,[]);self.assertTrue(self.workers.shutdown(1));close.assert_called_once()
 def test_registration_rejected_after_release(self):
  self.assertTrue(self.workers.shutdown(0))
  with self.assertRaises(RuntimeError):self.workers.register_cleanup(Mock(),'late')
 def test_bad_registration_validated_without_changing_ownership(self):
  for cb,label in [(None,'feed'),(Mock(),''),(Mock(),False)]:
   with self.subTest(label=label):
    with self.assertRaises(ValueError):self.workers.register_cleanup(cb,label)
  self.lease.close.assert_not_called()
 def test_forked_registry_rejected(self):
  with patch.object(rw.os,'getpid',return_value=self.workers.pid+1):
   with self.assertRaises(RuntimeError):self.workers.register_cleanup(Mock(),'feed')
 def test_lease_close_failure_does_not_repeat_finished_resource_cleanup(self):
  close=Mock();self.workers.register_cleanup(close,'feed');self.lease.close.side_effect=[OSError('lease'),None]
  with self.assertRaises(OSError):self.workers.shutdown(0)
  self.assertTrue(self.workers.shutdown(0));close.assert_called_once()
 def test_real_competitor_blocked_until_resource_cleanup_confirmed(self):
  with tempfile.TemporaryDirectory() as folder:
   lease=RuntimeLease(Path(folder)/'lock');lease.acquire();owner=rw.RuntimeWorkers(lease,lambda:None);close=Mock(return_value=False)
   try:
    owner.register_cleanup(close,'feed')
    with self.assertRaises(RuntimeError):owner.shutdown(0)
    with self.assertRaises(RuntimeError):RuntimeLease(lease.path).acquire()
    close.return_value=True;self.assertTrue(owner.shutdown(0))
    with RuntimeLease(lease.path):pass
   finally:lease.close()

class ScannerOwnerTests(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
  self.scope,self.feed,self.ledger,self.dash,self.signals,self.handlers=scanner_class(tmp.name);self.cls=self.scope['XAUUSDScanner'];self.lease=Mock();self.owner=rw.RuntimeWorkers(self.lease,lambda:None)
 def test_clean_loop_incomplete_disposal_is_not_success(self):
  obj=self.cls();obj._start_loop=Mock(return_value='done');self.feed.disconnect.side_effect=OSError('feed')
  with patch('traceback.print_exc'):
   with self.assertRaises(RuntimeError):obj.start()
 def test_constructor_registers_before_allocating_resources(self):
  owner=Mock();owner.register_cleanup.side_effect=RuntimeError('closing')
  with self.assertRaises(RuntimeError):self.cls(runtime_owner=owner)
  self.scope['MT5Feed'].assert_not_called();self.scope['TradeLedger'].assert_not_called()
 def test_failed_constructor_retains_partial_scanner_for_cleanup(self):
  primary=ValueError('checker');self.scope['TradeChecker'].side_effect=primary;self.feed.disconnect.side_effect=OSError('feed')
  with patch('traceback.print_exc'):
   try:self.cls(runtime_owner=self.owner)
   except BaseException as seen:self.assertIs(seen,primary)
   else:self.fail('expected construction failure')
   with self.assertRaises(RuntimeError):self.owner.shutdown(0)
  self.lease.close.assert_not_called();self.feed.disconnect.side_effect=None;self.assertTrue(self.owner.shutdown(0));self.ledger.close.assert_called_once()
 def test_owner_blocks_release_after_failed_scanner_start_cleanup(self):
  obj=self.cls(runtime_owner=self.owner);obj._start_loop=Mock();self.feed.disconnect.side_effect=OSError('feed')
  with patch('traceback.print_exc'):
   with self.assertRaises(RuntimeError):obj.start()
   with self.assertRaises(RuntimeError):self.owner.shutdown(0)
  self.lease.close.assert_not_called()
 def test_owner_retries_pending_signal_restoration(self):
  obj=self.cls(runtime_owner=self.owner);obj._install_signal_handlers();original=self.signals.signal.side_effect;self.signals.signal.side_effect=OSError('signal')
  with patch('traceback.print_exc'):
   with self.assertRaises(RuntimeError):self.owner.shutdown(0)
  self.lease.close.assert_not_called();self.signals.signal.side_effect=original;self.assertTrue(self.owner.shutdown(0));self.assertEqual(obj._signal_handlers,[])
 def test_body_error_survives_incomplete_disposal(self):
  obj=self.cls();primary=ValueError('body');obj._start_loop=Mock(side_effect=primary);self.feed.disconnect.side_effect=OSError('feed')
  with patch('traceback.print_exc'):
   try:obj.start()
   except BaseException as seen:self.assertIs(seen,primary)
   else:self.fail('expected body failure')

class ScannerContextTests(unittest.TestCase):
 def test_context_keeps_lease_during_body(self):
  with tempfile.TemporaryDirectory() as folder:
   lease=RuntimeLease(Path(folder)/'lock')
   with rw.scanner_runtime(lease,register_exit=Mock()) as owner:
    with self.assertRaises(RuntimeError):RuntimeLease(lease.path).acquire()
    self.assertFalse(owner.shutdown(0))
   with RuntimeLease(lease.path):pass
 def test_context_preserves_body_error_and_retains_failed_cleanup(self):
  lease=Mock();registered=[];primary=ValueError('body');close=Mock(return_value=False)
  try:
   with rw.scanner_runtime(lease,register_exit=registered.append) as owner:
    owner.register_cleanup(close,'feed');raise primary
  except BaseException as seen:self.assertIs(seen,primary)
  else:self.fail('expected error')
  lease.close.assert_not_called();close.return_value=True;self.assertTrue(registered[0](0));lease.close.assert_called_once()
 def test_context_registration_failure_still_releases_unused_lease(self):
  lease=Mock();primary=OSError('atexit')
  try:
   with rw.scanner_runtime(lease,register_exit=Mock(side_effect=primary)):self.fail('body entered')
  except BaseException as seen:self.assertIs(seen,primary)
  lease.close.assert_called_once()

class ServerFeedOwnerTests(unittest.TestCase):
 def scope(self,feed,owner):
  stop=threading.Event();feed.connect.side_effect=lambda:(stop.set() or True)
  scope={'MT5_AVAILABLE':True,'MT5Feed':lambda _:feed,'app_stop_event':stop,'runtime_workers':owner,'sys':sys,'traceback':__import__('traceback')}
  functions('server.py',['scanner_loop'],scope);return scope
 def test_server_retains_feed_cleanup_after_worker_exits(self):
  lease=Mock();owner=rw.RuntimeWorkers(lease,lambda:None);feed=Mock();feed.disconnect.side_effect=OSError('native')
  scope=self.scope(feed,owner)
  with patch('traceback.print_exc'):
   try:scope['scanner_loop']()
   except OSError:pass
   with self.assertRaises(OSError):owner.shutdown(0)
  lease.close.assert_not_called();feed.disconnect.side_effect=None;self.assertTrue(owner.shutdown(0))
 def test_server_connect_error_preserved_across_cleanup_interrupt(self):
  owner=rw.RuntimeWorkers(Mock(),lambda:None);feed=Mock();scope=self.scope(feed,owner);primary=ValueError('connect');feed.connect.side_effect=primary;feed.disconnect.side_effect=KeyboardInterrupt()
  try:scope['scanner_loop']()
  except BaseException as seen:self.assertIs(seen,primary)
  else:self.fail('expected connection error')
 def test_server_successful_disconnect_still_allows_shutdown(self):
  lease=Mock();owner=rw.RuntimeWorkers(lease,lambda:None);feed=Mock();scope=self.scope(feed,owner);scope['scanner_loop']();self.assertTrue(owner.shutdown(0));lease.close.assert_called_once()

if __name__=='__main__':unittest.main()
