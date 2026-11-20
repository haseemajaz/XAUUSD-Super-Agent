"""Native SDK failure states, failed construction and signal ownership."""
import ast
import importlib.util
import os
from pathlib import Path
import signal
import sqlite3
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, MagicMock, patch
import numpy as np
import pandas as pd
from trade_ledger import TradeLedger
from portfolio_risk import PortfolioRiskGuard, PortfolioRiskConfig
ROOT=Path(__file__).resolve().parents[1]


def feed_module():
    stub=SimpleNamespace(**{f'TIMEFRAME_{tf}':i for i,tf in enumerate(('M1','M5','M15','M30','H1','H4','D1','W1'))})
    stub.initialize=Mock(return_value=True)
    stub.terminal_info=Mock(return_value=SimpleNamespace(connected=True,company='fixture',build=1))
    stub.account_info=Mock(return_value=SimpleNamespace(login=1,server='fixture',balance=1,currency='USD'))
    stub.shutdown=Mock();stub.last_error=Mock(return_value='fixture error')
    stub.symbol_select=Mock(return_value=True)
    stub.symbol_info_tick=Mock(return_value=SimpleNamespace(bid=100.,ask=100.2,time=1700000000))
    stub.copy_rates_from_pos=Mock(return_value=None);stub.copy_ticks_range=Mock(return_value=None);stub.COPY_TICKS_ALL=0
    spec=importlib.util.spec_from_file_location('_resource_feed',ROOT/'mt5_feed.py');module=importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules,{'MetaTrader5':stub}):spec.loader.exec_module(module)
    return module,stub


class FeedFailureTests(unittest.TestCase):
    def setUp(self):
        self.module,self.sdk=feed_module();self.feed=self.module.MT5Feed(retries=1)
        self.sleep=patch.object(self.module.time,'sleep');self.sleep.start();self.addCleanup(self.sleep.stop)

    def assert_unready(self):
        self.assertFalse(self.feed._connected);self.assertFalse(self.feed._symbol_ok)

    def test_resolution_exception_cleans_initialized_session(self):
        with patch.object(self.feed,'_resolve_symbol',side_effect=ValueError('resolution failed')):
            with self.assertRaisesRegex(ValueError,'resolution failed'):self.feed.connect()
        self.assert_unready();self.sdk.shutdown.assert_called_once();self.assertFalse(self.feed._initialized)

    def test_terminal_observation_exception_cleans_session(self):
        self.sdk.terminal_info.side_effect=RuntimeError('terminal failed')
        with self.assertRaisesRegex(RuntimeError,'terminal failed'):self.feed.connect()
        self.assert_unready();self.sdk.shutdown.assert_called_once()

    def test_account_observation_exception_cleans_session(self):
        self.sdk.account_info.side_effect=RuntimeError('account failed')
        with self.assertRaisesRegex(RuntimeError,'account failed'):self.feed.connect()
        self.assert_unready();self.sdk.shutdown.assert_called_once()

    def test_keyboard_interrupt_after_initialize_cleans_session(self):
        self.sdk.account_info.side_effect=KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):self.feed.connect()
        self.assert_unready();self.sdk.shutdown.assert_called_once()

    def test_missing_account_is_not_ready_and_closes_session(self):
        self.sdk.account_info.return_value=None
        self.assertFalse(self.feed.connect());self.assert_unready();self.sdk.shutdown.assert_called_once()

    def test_disconnected_terminal_is_not_ready(self):
        self.sdk.terminal_info.return_value=SimpleNamespace(connected=False)
        self.assertFalse(self.feed.connect());self.assert_unready();self.sdk.shutdown.assert_called_once()

    def test_failed_initialize_clears_old_flags(self):
        self.feed._connected=True;self.feed._symbol_ok=True;self.sdk.initialize.return_value=False
        self.assertFalse(self.feed.connect());self.assert_unready()

    def test_shutdown_exception_invalidates_readiness_and_retains_cleanup_obligation(self):
        self.feed.connect();self.sdk.shutdown.side_effect=RuntimeError('shutdown failed')
        with self.assertRaises(RuntimeError):self.feed.disconnect()
        self.assert_unready();self.assertTrue(self.feed._initialized)
        self.sdk.shutdown.side_effect=None;self.feed.disconnect();self.assertFalse(self.feed._initialized)
        self.assertEqual(self.sdk.shutdown.call_count,2)

    def test_uninitialized_disconnect_does_not_shutdown_other_client(self):
        self.feed.disconnect();self.sdk.shutdown.assert_not_called();self.assert_unready()

    def test_successful_disconnect_is_idempotent(self):
        self.feed.connect();self.feed.disconnect();self.feed.disconnect();self.sdk.shutdown.assert_called_once()

    def test_cleanup_failure_does_not_mask_original_resolution_error(self):
        self.sdk.shutdown.side_effect=RuntimeError('cleanup failed')
        with patch.object(self.feed,'_resolve_symbol',side_effect=ValueError('original')),patch.object(self.module.traceback,'print_exc'):
            with self.assertRaisesRegex(ValueError,'original'):self.feed.connect()
        self.assert_unready();self.assertTrue(self.feed._initialized)

    def test_uncertain_shutdown_blocks_new_initialize_until_cleanup_succeeds(self):
        self.feed.connect();self.sdk.shutdown.side_effect=RuntimeError('cannot clean')
        with self.assertRaises(RuntimeError):self.feed.disconnect()
        before=self.sdk.initialize.call_count
        with self.assertRaises(RuntimeError):self.feed.connect()
        self.assertEqual(self.sdk.initialize.call_count,before);self.assert_unready()
        self.sdk.shutdown.side_effect=None;self.assertTrue(self.feed.connect())

    def test_health_query_exception_invalidates_flags(self):
        self.feed.connect();self.sdk.terminal_info.side_effect=RuntimeError('health read failed')
        with self.assertRaises(RuntimeError):self.feed.ensure_connected()
        self.assert_unready();self.assertTrue(self.feed._initialized)

    def test_no_symbol_is_connected_but_not_symbol_ready(self):
        with patch.object(self.feed,'_resolve_symbol',return_value=None):self.assertTrue(self.feed.connect())
        self.assertTrue(self.feed._connected);self.assertFalse(self.feed._symbol_ok)
        self.feed.disconnect()

    def test_feed_configuration_rejected_before_sdk_calls(self):
        for retries in (0,-1,True,np.bool_(True),1.5,'5',float('nan')):
            with self.assertRaises(ValueError):self.module.MT5Feed(retries=retries)
        for symbol in ('','   ',None,123):
            with self.assertRaises(ValueError):self.module.MT5Feed(symbol=symbol)
        self.sdk.initialize.assert_not_called()
        valid=self.module.MT5Feed(' XAUUSDm ',np.int64(2));self.assertEqual(valid.symbol,'XAUUSDm');self.assertEqual(valid.retries,2)

    def test_invalid_bar_count_rejected_before_sdk_calls(self):
        for bars in (0,-1,True,np.bool_(False),2.5,'500',float('inf')):
            with self.assertRaises(ValueError):self.feed.get_ohlcv('M5',bars=bars)
        self.sdk.initialize.assert_not_called();self.sdk.copy_rates_from_pos.assert_not_called()

    def test_invalid_closed_only_cannot_silently_select_forming_bar(self):
        for value in ('False','True',0,1,None,np.bool_(True)):
            with self.assertRaises(ValueError):self.feed.get_ohlcv('M5',closed_only=value)
        self.sdk.initialize.assert_not_called()

    def test_unsupported_timeframe_is_explicit_before_connection(self):
        for value in ('M2','',None,[],1):
            with self.assertRaises(ValueError):self.feed.get_ohlcv(value)
        self.sdk.initialize.assert_not_called()

    def test_valid_closed_and_forming_requests_use_exact_positions(self):
        self.sdk.copy_rates_from_pos.return_value=[{'time':1700000000,'open':100.,'high':101.,'low':99.,'close':100.,'tick_volume':1}]
        self.assertEqual(len(self.feed.get_ohlcv('M5',bars=np.int64(1))),1)
        self.assertEqual(self.sdk.copy_rates_from_pos.call_args.args[2],1)
        self.feed.get_ohlcv('M5',bars=1,closed_only=False)
        self.assertEqual(self.sdk.copy_rates_from_pos.call_args.args[2],0)

    def test_invalid_tick_ranges_rejected_before_connection(self):
        start=pd.Timestamp('2026-10-01T00:00:00Z');end=start+pd.Timedelta(seconds=1)
        for a,b in ((None,end),(pd.NaT,end),(start,pd.NaT),(True,end),(start,False),('2026-10-01',end),(end,start),(start,start)):
            with self.subTest(a=a,b=b):
                with self.assertRaises(ValueError):self.feed.get_ticks_range(a,b)
        self.sdk.initialize.assert_not_called();self.sdk.copy_ticks_range.assert_not_called()

    def test_valid_offset_tick_range_is_normalized_to_utc(self):
        self.sdk.copy_ticks_range.return_value=[]
        self.feed.get_ticks_range('2026-10-01T05:00:00+05:00','2026-10-01T05:00:01+05:00')
        _,a,b,_=self.sdk.copy_ticks_range.call_args.args
        self.assertEqual(a.hour,0);self.assertEqual(a.utcoffset().total_seconds(),0);self.assertEqual((b-a).total_seconds(),1)


class LedgerConstructionTests(unittest.TestCase):
    def test_real_malformed_database_connection_is_closed(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'bad.db';path.write_bytes(b'not a sqlite database');opened=[];real=sqlite3.connect
            def connect(*args,**kwargs):
                connection=real(*args,**kwargs);opened.append(connection);return connection
            with patch('trade_ledger.sqlite3.connect',side_effect=connect):
                with self.assertRaises(sqlite3.DatabaseError):TradeLedger(path)
            self.assertEqual(len(opened),1)
            with self.assertRaises(sqlite3.ProgrammingError):opened[0].execute('SELECT 1')
            self.assertEqual(path.read_bytes(),b'not a sqlite database')

    def test_version_read_interrupt_closes_connection(self):
        connection=MagicMock();connection.execute.side_effect=KeyboardInterrupt()
        with tempfile.TemporaryDirectory() as d,patch('trade_ledger.sqlite3.connect',return_value=connection):
            with self.assertRaises(KeyboardInterrupt):TradeLedger(Path(d)/'ledger.db')
        connection.close.assert_called_once()

    def test_cleanup_failure_preserves_database_error(self):
        connection=MagicMock();connection.execute.side_effect=sqlite3.DatabaseError('original');connection.close.side_effect=RuntimeError('cleanup')
        with tempfile.TemporaryDirectory() as d,patch('trade_ledger.sqlite3.connect',return_value=connection),patch('traceback.print_exc'):
            with self.assertRaisesRegex(sqlite3.DatabaseError,'original'):TradeLedger(Path(d)/'ledger.db')


def scanner_class(folder):
    tree=ast.parse((ROOT/'scanner.py').read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='XAUUSDScanner')
    defaults=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='DEFAULT_CONFIG' for x in n.targets))
    ledger=Mock();ledger.drain_audit_outbox.return_value=0;feed=Mock();dash=Mock();handlers={signal.SIGINT:signal.default_int_handler,signal.SIGTERM:signal.SIG_DFL}
    def set_handler(signum,handler):previous=handlers[signum];handlers[signum]=handler;return previous
    signals=SimpleNamespace(SIGINT=signal.SIGINT,SIGTERM=signal.SIGTERM,getsignal=Mock(side_effect=lambda n:handlers[n]),signal=Mock(side_effect=set_handler))
    scope={'DEFAULT_CONFIG':ast.literal_eval(defaults.value),'PROJECT_ROOT':Path(folder),'Path':Path,'threading':threading,'signal':signals,
        'MT5Feed':Mock(return_value=feed),'TradeLedger':Mock(return_value=ledger),'GUIDashboard':Mock(return_value=dash),
        'AlertDeduplicator':Mock(),'SignalFilter':Mock(),'RiskConfig':lambda **kw:SimpleNamespace(**kw),'RiskManager':Mock(),
        'AuditLogger':Mock(),'recover_zone_tracker':Mock(),'RegimeRouter':Mock(),'NewsGate':SimpleNamespace(from_csv=Mock()),
        'TradeChecker':Mock(),'DriftMonitor':Mock(),'PortfolioRiskGuard':PortfolioRiskGuard,'PortfolioRiskConfig':PortfolioRiskConfig,
        'HealthMonitor':Mock(),'time':__import__('time'),'VERSION':'2.5.29'}
    exec(compile(ast.Module(body=[cls],type_ignores=[]),'scanner.py','exec'),scope)
    return scope,feed,ledger,dash,signals,handlers


class ScannerResourceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.scope,self.feed,self.ledger,self.dash,self.signals,self.handlers=scanner_class(self.temp.name)
        self.cls=self.scope['XAUUSDScanner']

    def test_constructor_checker_failure_closes_ledger_and_feed(self):
        self.scope['TradeChecker'].side_effect=ValueError('checker failed')
        with self.assertRaisesRegex(ValueError,'checker failed'):self.cls()
        self.ledger.close.assert_called_once();self.feed.disconnect.assert_called_once();self.signals.signal.assert_not_called()

    def test_constructor_portfolio_validation_failure_closes_ledger(self):
        with self.assertRaisesRegex(ValueError,'max_open_trades'):self.cls({'max_open_trades':0})
        self.ledger.close.assert_called_once();self.signals.signal.assert_not_called()

    def test_constructor_early_failure_handles_unallocated_resources(self):
        self.scope['MT5Feed'].side_effect=ValueError('bad feed')
        with self.assertRaisesRegex(ValueError,'bad feed'):self.cls()
        self.ledger.close.assert_not_called();self.signals.signal.assert_not_called()

    def test_constructor_ledger_creation_failure_closes_existing_feed(self):
        self.scope['TradeLedger'].side_effect=sqlite3.DatabaseError('bad ledger')
        with self.assertRaisesRegex(sqlite3.DatabaseError,'bad ledger'):self.cls()
        self.feed.disconnect.assert_called_once();self.ledger.close.assert_not_called()

    def test_constructor_keyboard_interrupt_closes_allocated_resources(self):
        self.scope['DriftMonitor'].side_effect=KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):self.cls()
        self.feed.disconnect.assert_called_once();self.ledger.close.assert_called_once()

    def test_constructor_cleanup_and_gui_failure_do_not_mask_original(self):
        self.scope['TradeChecker'].side_effect=ValueError('original');self.feed.disconnect.side_effect=RuntimeError('native cleanup');self.dash.invalidate.side_effect=RuntimeError('GUI')
        with patch('traceback.print_exc'):
            with self.assertRaisesRegex(ValueError,'original'):self.cls()
        self.ledger.close.assert_called_once()

    def test_failed_cleanup_can_retry_without_reclosing_ledger(self):
        obj=self.cls();self.feed.disconnect.side_effect=RuntimeError('native cleanup failed')
        with patch('traceback.print_exc'):self.assertFalse(obj._close_resources())
        self.assertTrue(obj._resources_closed);self.ledger.close.assert_called_once()
        self.feed.disconnect.side_effect=None;self.assertTrue(obj._close_resources())
        self.assertEqual(self.feed.disconnect.call_count,2);self.ledger.close.assert_called_once()
        self.dash.invalidate.assert_called_once()

    def test_failed_gui_invalidation_can_retry_without_reclosing_resources(self):
        obj=self.cls();self.dash.invalidate.side_effect=RuntimeError('UI cleanup failed')
        with patch('traceback.print_exc'):self.assertFalse(obj._close_resources())
        self.dash.invalidate.side_effect=None;self.assertTrue(obj._close_resources())
        self.feed.disconnect.assert_called_once();self.ledger.close.assert_called_once()
        self.assertEqual(self.dash.invalidate.call_count,2)

    def test_construction_does_not_install_process_signal_handlers(self):
        obj=self.cls();self.signals.signal.assert_not_called();obj._close_resources()

    def test_successful_start_restores_handlers_and_closes_resources(self):
        obj=self.cls();original=dict(self.handlers);obj._start_loop=Mock(return_value='done')
        self.assertEqual(obj.start(),'done');self.assertEqual(self.handlers,original)
        self.ledger.close.assert_called_once();self.feed.disconnect.assert_called_once()

    def test_start_failure_restores_handlers_before_cleanup(self):
        obj=self.cls();original=dict(self.handlers);obj._start_loop=Mock(side_effect=ValueError('loop failed'))
        with self.assertRaisesRegex(ValueError,'loop failed'):obj.start()
        self.assertEqual(self.handlers,original);self.ledger.close.assert_called_once()

    def test_partial_signal_install_failure_restores_prior_handler(self):
        obj=self.cls();original=dict(self.handlers);real=self.signals.signal.side_effect
        def install(signum,handler):
            if signum==signal.SIGTERM:raise ValueError('signal installation failed')
            return real(signum,handler)
        self.signals.signal.side_effect=install
        with self.assertRaisesRegex(ValueError,'signal installation failed'):obj.start()
        self.assertEqual(self.handlers,original);self.ledger.close.assert_called_once();self.feed.connect.assert_not_called()

    def test_external_replacement_handler_is_not_overwritten(self):
        obj=self.cls();replacement=lambda *a:None
        def work():self.handlers[signal.SIGINT]=replacement
        obj._start_loop=work;obj.start();self.assertIs(self.handlers[signal.SIGINT],replacement)
        self.assertEqual(self.handlers[signal.SIGTERM],signal.SIG_DFL)

    def test_background_start_does_not_install_process_handlers(self):
        obj=self.cls();obj._start_loop=Mock();failures=[]
        def work():
            try:obj.start()
            except BaseException as exc:failures.append(exc)
        t=threading.Thread(target=work);t.start();t.join(5)
        self.assertFalse(t.is_alive());self.assertEqual(failures,[]);self.signals.signal.assert_not_called()
        self.ledger.close.assert_called_once()

    def test_closed_scanner_cannot_start_again(self):
        obj=self.cls();obj._start_loop=Mock();obj.start()
        with self.assertRaisesRegex(RuntimeError,'single-use'):obj.start()
        obj._start_loop.assert_called_once();self.ledger.close.assert_called_once()

    def test_concurrent_duplicate_start_cannot_close_active_resources(self):
        obj=self.cls();entered=threading.Event();release=threading.Event();failures=[]
        def loop():entered.set();release.wait(3)
        obj._start_loop=loop
        t=threading.Thread(target=obj.start);t.start();self.assertTrue(entered.wait(2))
        try:
            with self.assertRaisesRegex(RuntimeError,'single-use'):obj.start()
            self.ledger.close.assert_not_called();self.feed.disconnect.assert_not_called()
        finally:release.set();t.join(5)
        self.ledger.close.assert_called_once()

    def test_preclosed_instance_is_rejected_without_feed_initialization(self):
        obj=self.cls();obj._close_resources()
        with self.assertRaises(RuntimeError):obj.start()
        self.feed.connect.assert_not_called()
