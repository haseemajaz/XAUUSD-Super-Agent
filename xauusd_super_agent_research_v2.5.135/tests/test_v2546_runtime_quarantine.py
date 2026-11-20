"""Actual scanner-loop and checker methods; synthetic SQLite, no MT5 orders."""
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from trade_ledger import TradeLedger, LedgerUnavailableError
from trade_checker import TradeChecker
from test_v2516_profile_quote_integrity import scanner_harness
from test_v2529_resource_failures import scanner_class
from test_v2515_recovery_integrity import pattern, plan


class ScannerFatalTests(unittest.TestCase):
    def harness(self,error,reason=None):
        h=scanner_harness();h._running=True;h._stop_requested=False;h._stop_event=threading.Event();h._scan_errors=0
        h.ledger=SimpleNamespace(unavailable_reason=reason)
        h.health=SimpleNamespace(error=Mock());h.dash=SimpleNamespace(invalidate=Mock(),update=Mock())
        h.feed=SimpleNamespace(get_account=Mock(),get_tick=Mock(),connect=Mock(),disconnect=Mock())
        h.checker=SimpleNamespace(check_tick=Mock())
        h._flush_audit_outbox=Mock(side_effect=error)
        h._wait_for_stop=Mock(side_effect=lambda _:setattr(h,'_running',False))
        return h

    def assert_primary(self,h,error):
        with patch('traceback.print_exc'):
            try:h._loop()
            except BaseException as seen:self.assertIs(seen,error)
            else:self.fail('fatal loop returned success')

    def assert_stopped(self,h):
        self.assertFalse(h._running);self.assertTrue(h._stop_requested);self.assertTrue(h._stop_event.is_set())
        h._wait_for_stop.assert_not_called();h.feed.get_account.assert_not_called();h.feed.connect.assert_not_called()
        h.checker.check_tick.assert_not_called();h.dash.update.assert_not_called()

    def test_typed_unavailable_error_stops_without_retry(self):
        error=LedgerUnavailableError('restart/reopen required');h=self.harness(error)
        self.assert_primary(h,error);self.assert_stopped(h)

    def test_original_commit_error_with_unavailable_status_stops_immediately(self):
        error=OSError('primary commit');h=self.harness(error,'Uncertain transaction; reopen')
        self.assert_primary(h,error);self.assert_stopped(h);self.assertIs(h._last_fatal_error,error)

    def test_fatal_invalidates_dashboard_and_records_health_error(self):
        error=LedgerUnavailableError('fatal');h=self.harness(error)
        self.assert_primary(h,error);h.dash.invalidate.assert_called_once();h.health.error.assert_called_once()

    def test_healthy_ledger_recoverable_error_still_uses_backoff(self):
        error=ValueError('recoverable validation');h=self.harness(error)
        with patch('traceback.print_exc'):h._loop()
        h._wait_for_stop.assert_called_once_with(5);self.assertFalse(h._stop_requested)
        h.dash.invalidate.assert_called_once_with(error);h.health.error.assert_called_once()

    def test_fatal_dashboard_failure_keeps_original_and_stops(self):
        error=OSError('primary commit');h=self.harness(error,'reopen');h.dash.invalidate.side_effect=ValueError('secondary GUI')
        self.assert_primary(h,error);self.assert_stopped(h);self.assertIn('dashboard',' '.join(error.__notes__))
        h.health.error.assert_called_once()

    def test_fatal_health_failure_keeps_original_and_stops(self):
        error=LedgerUnavailableError('fatal');h=self.harness(error);h.health.error.side_effect=ValueError('secondary health')
        self.assert_primary(h,error);self.assert_stopped(h);self.assertIn('health',' '.join(error.__notes__))

    def test_diagnostic_interrupt_does_not_replace_primary(self):
        error=LedgerUnavailableError('fatal');h=self.harness(error);h.health.error.side_effect=KeyboardInterrupt('secondary diagnostic')
        self.assert_primary(h,error);self.assert_stopped(h);self.assertIn('KeyboardInterrupt',' '.join(error.__notes__))

    def test_failed_gui_invalidation_stops_instead_of_continuing_stale_view(self):
        error=ValueError('primary validation');h=self.harness(error);h.dash.invalidate.side_effect=OSError('secondary GUI')
        self.assert_primary(h,error);self.assert_stopped(h)

    def test_ledger_status_inspection_failure_stops_preserving_original(self):
        error=OSError('primary')
        class Status:
            @property
            def unavailable_reason(self):raise ValueError('status inspection')
        h=self.harness(error);h.ledger=Status();self.assert_primary(h,error);self.assert_stopped(h)
        self.assertIn('ledger status',' '.join(error.__notes__))

    def test_stop_event_failure_cannot_replace_primary(self):
        error=LedgerUnavailableError('fatal');h=self.harness(error);h._stop_event=SimpleNamespace(set=Mock(side_effect=OSError('secondary event')))
        self.assert_primary(h,error);self.assertFalse(h._running);self.assertTrue(h._stop_requested)
        h._wait_for_stop.assert_not_called();self.assertIn('stop event',' '.join(error.__notes__))

    def test_fatal_console_only_loop_still_stops_and_raises(self):
        error=LedgerUnavailableError('fatal');h=self.harness(error);h.dash=None
        self.assert_primary(h,error);self.assertFalse(h._running);self.assertTrue(h._stop_requested);h._wait_for_stop.assert_not_called()

    def test_real_quarantined_ledger_exposes_safe_status_and_stops(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                original=OSError('primary persisted transaction')
                ledger._quarantine_connection(original,'synthetic uncertain outcome')
                self.assertIsInstance(ledger.unavailable_reason,str)
                h=self.harness(original);h.ledger=ledger;self.assert_primary(h,original);self.assert_stopped(h)
            finally:ledger.close()

    def test_healthy_status_is_none_and_closed_status_remains_available(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db');self.assertIsNone(ledger.unavailable_reason)
            ledger.close();self.assertIn('reopen',ledger.unavailable_reason)

    def test_start_finally_restores_handlers_and_disposes_after_fatal_loop(self):
        with tempfile.TemporaryDirectory() as folder:
            scope,feed,ledger,dash,signals,handlers=scanner_class(folder);cls=scope['XAUUSDScanner'];obj=cls();before=dict(handlers)
            error=OSError('primary fatal');ledger.unavailable_reason='reopen';obj._flush_audit_outbox=Mock(side_effect=error)
            obj._running=True;obj._wait_for_stop=Mock(side_effect=lambda _:setattr(obj,'_running',False));obj._start_loop=lambda:obj._loop()
            with patch('traceback.print_exc'):
                try:obj.start()
                except BaseException as seen:self.assertIs(seen,error)
                else:self.fail('fatal start returned success')
            self.assertEqual(handlers,before);ledger.close.assert_called_once();feed.disconnect.assert_called_once()
            self.assertTrue(obj._resources_closed);self.assertFalse(obj._running)
            obj._wait_for_stop.assert_not_called()


    def test_cleanup_preserves_specific_fatal_stop_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            scope,feed,ledger,dash,signals,handlers=scanner_class(folder);obj=scope['XAUUSDScanner']()
            obj._stop_reason='Fatal ledger quarantine; restart/reopen and inspect'
            self.assertTrue(obj._close_resources())
            dash.invalidate.assert_called_once_with(obj._stop_reason)
            feed.disconnect.assert_called_once();ledger.close.assert_called_once()

    def test_failed_resource_cleanup_does_not_mask_fatal_primary(self):
        with tempfile.TemporaryDirectory() as folder:
            scope,feed,ledger,dash,signals,handlers=scanner_class(folder);obj=scope['XAUUSDScanner']()
            error=OSError('primary fatal');ledger.unavailable_reason='reopen';obj._flush_audit_outbox=Mock(side_effect=error)
            obj._running=True;obj._start_loop=lambda:obj._loop()
            obj._wait_for_stop=Mock(side_effect=lambda _:setattr(obj,'_running',False))
            feed.disconnect.side_effect=OSError('native close');ledger.close.side_effect=RuntimeError('ledger close')
            with patch('traceback.print_exc'):
                try:obj.start()
                except BaseException as seen:self.assertIs(seen,error)
                else:self.fail('fatal start returned success')
            self.assertEqual(obj._cleanup_completed,{'dash'});self.assertIn('reopen',dash.invalidate.call_args.args[0])
            feed.disconnect.side_effect=None;ledger.close.side_effect=None;self.assertTrue(obj._close_resources())
            self.assertIs(obj._last_fatal_error,error)

    def test_malformed_availability_status_stops_fail_closed(self):
        error=OSError('primary');h=self.harness(error,{'invalid':'status'})
        self.assert_primary(h,error);self.assert_stopped(h)
        self.assertIn('ledger status',' '.join(error.__notes__))


class ConfirmedCheckerEvents(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.ledger=TradeLedger(Path(self.temp.name)/'ledger.db');self.addCleanup(self.ledger.close)
        self.p=pattern();self.plan=plan();sid=self.ledger.record_signal('XAUUSD',self.p,self.plan,{})
        self.tid=self.ledger.open_paper_trade(sid,'XAUUSD',self.p,self.plan);self.checker=TradeChecker(self.ledger)
        self.tick={'bid':100.,'ask':100.2,'time':datetime.now(timezone.utc),'symbol':'XAUUSD'}

    def mutate(self,sql):self.ledger.db.execute(sql,(self.tid,));self.ledger.db.commit()
    def check(self):return self.checker.check_tick(self.tick,checked_at=self.tick['time'])
    def status(self):return self.ledger.db.execute('SELECT status FROM trades WHERE id=?',(self.tid,)).fetchone()[0]

    def test_invalid_side_confirmed_close_reports_error_event(self):
        self.mutate("UPDATE trades SET side='NEUTRAL' WHERE id=?")
        self.assertEqual(self.check(),[(self.tid,'ERROR')]);self.assertEqual(self.status(),'ERROR')

    def test_invalid_geometry_confirmed_close_reports_error_event(self):
        self.mutate('UPDATE trades SET take_profit=98 WHERE id=?')
        self.assertEqual(self.check(),[(self.tid,'ERROR')]);self.assertEqual(self.status(),'ERROR')

    def test_invalid_peak_confirmed_close_reports_error_event(self):
        self.mutate('UPDATE trades SET mfe_r=-1 WHERE id=?')
        self.assertEqual(self.check(),[(self.tid,'ERROR')]);self.assertEqual(self.status(),'ERROR')

    def test_rejected_side_close_does_not_report_event(self):
        self.mutate("UPDATE trades SET side='NEUTRAL' WHERE id=?")
        with patch.object(self.ledger,'close_trade',return_value=False):self.assertEqual(self.check(),[])
        self.assertEqual(self.status(),'OPEN')

    def test_rejected_geometry_close_does_not_report_event(self):
        self.mutate('UPDATE trades SET take_profit=98 WHERE id=?')
        with patch.object(self.ledger,'close_trade',return_value=False):self.assertEqual(self.check(),[])
        self.assertEqual(self.status(),'OPEN')

    def test_close_exception_propagates_without_success_event(self):
        self.mutate('UPDATE trades SET take_profit=98 WHERE id=?');error=OSError('uncertain close')
        with patch.object(self.ledger,'close_trade',side_effect=error):
            try:self.check()
            except BaseException as seen:self.assertIs(seen,error)
            else:self.fail('close failure reported success')
        self.assertEqual(self.status(),'OPEN')

    def test_error_closure_is_reported_once(self):
        self.mutate('UPDATE trades SET take_profit=98 WHERE id=?')
        self.assertEqual(self.check(),[(self.tid,'ERROR')]);self.assertEqual(self.check(),[])

    def test_error_event_agrees_with_durable_outbox(self):
        self.mutate("UPDATE trades SET side='NEUTRAL' WHERE id=?")
        self.assertEqual(self.check(),[(self.tid,'ERROR')])
        rows=self.ledger.db.execute("SELECT event_type FROM audit_outbox WHERE trade_id=?",(self.tid,)).fetchall()
        self.assertEqual(sum(row[0]=='paper_trade_closed' for row in rows),1)
