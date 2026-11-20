import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from audit_log import AuditLogger
from news_gate import NewsEvent, NewsGate
from trade_checker import TradeChecker
from trade_ledger import TradeLedger

UTC = timezone.utc


class OperationalBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = TradeLedger(Path(self.tmp.name) / 'ledger.db')
        self.addCleanup(self.ledger.close)
        self.pattern = SimpleNamespace(
            timeframe='M15', timestamp=datetime.now(UTC), name='Boundary',
            signal='BUY', confidence=80, entry=100., stop_loss=99., take_profit=102.)
        self.plan = SimpleNamespace(approved=True, reason='approved', entry=100.,
            stop_loss=99., take_profit=102., lots=.01, risk_amount=1., risk_pct=.5)
        self.sid = self.ledger.record_signal('XAUUSD', self.pattern, self.plan, {})

    def open_trade(self):
        return self.ledger.open_paper_trade(self.sid, 'XAUUSD', self.pattern, self.plan)

    def status(self, trade_id):
        return self.ledger.db.execute('SELECT status FROM trades WHERE id=?', (trade_id,)).fetchone()[0]

    def test_crossed_tick_rejected_without_mutating_ledger(self):
        tid = self.open_trade()
        with self.assertRaises(ValueError):
            TradeChecker(self.ledger).check_tick({'bid':103., 'ask':100.})
        self.assertEqual(self.status(tid), 'OPEN')

    def test_unused_quote_side_still_validated(self):
        tid = self.open_trade()
        with self.assertRaises(ValueError):
            TradeChecker(self.ledger).check_tick({'bid':103., 'ask':float('inf')})
        self.assertEqual(self.status(tid), 'OPEN')

    def test_stale_tick_cannot_close_trade(self):
        tid = self.open_trade()
        with self.assertRaises(ValueError):
            TradeChecker(self.ledger).check_tick({'bid':103., 'ask':103.2,
                'time':datetime.now(UTC)-timedelta(minutes=5)})
        self.assertEqual(self.status(tid), 'OPEN')

    def test_future_tick_cannot_close_trade(self):
        tid = self.open_trade()
        with self.assertRaises(ValueError):
            TradeChecker(self.ledger).check_tick({'bid':103., 'ask':103.2,
                'time':datetime.now(UTC)+timedelta(minutes=5)})
        self.assertEqual(self.status(tid), 'OPEN')

    def test_pre_open_tick_ignored(self):
        tid = self.open_trade()
        self.ledger.db.execute("UPDATE trades SET opened_utc=? WHERE id=?",
            ((datetime.now(UTC)-timedelta(seconds=1)).isoformat(),tid))
        self.ledger.db.commit()
        TradeChecker(self.ledger).check_tick({'bid':103., 'ask':103.2,
            'time':datetime.now(UTC)-timedelta(seconds=2)})
        self.assertEqual(self.status(tid), 'OPEN')

    def test_future_open_timestamp_is_error_even_at_target(self):
        tid = self.open_trade()
        TradeChecker(self.ledger).check_tick({'bid':103., 'ask':103.2},
            checked_at=datetime(2020,1,1,tzinfo=UTC))
        self.assertEqual(self.status(tid), 'ERROR')

    def test_malformed_open_timestamp_is_error_even_at_stop(self):
        tid = self.open_trade()
        self.ledger.db.execute('UPDATE trades SET opened_utc=? WHERE id=?',('broken',tid))
        self.ledger.db.commit()
        TradeChecker(self.ledger).check_tick({'bid':98., 'ask':98.2})
        self.assertEqual(self.status(tid), 'ERROR')

    def test_signal_approval_cannot_be_reused_for_another_symbol(self):
        with self.assertRaises(ValueError):
            self.ledger.open_paper_trade(self.sid, 'EURUSD', self.pattern, self.plan)
        self.assertEqual(len(self.ledger.open_trades()), 0)

    def test_signal_approval_cannot_be_reused_for_other_pattern(self):
        self.pattern.name = 'Unapproved'
        with self.assertRaises(ValueError):
            self.open_trade()
        self.assertEqual(len(self.ledger.open_trades()), 0)

    def test_plan_declared_identity_must_match(self):
        self.plan.side = 'SELL'
        self.plan.symbol = 'XAUUSD'
        with self.assertRaises(ValueError):
            self.open_trade()

    def test_persisted_portfolio_block_prevents_open(self):
        self.ledger.record_signal('XAUUSD',self.pattern,self.plan,
            {'portfolio_risk':{'allowed':False,'reason':'risk limit'}})
        self.assertIsNone(self.open_trade())

    def test_news_generator_is_not_consumed_by_validation(self):
        event = NewsEvent(datetime.now(UTC), 'USD','HIGH','CPI')
        gate = NewsGate((x for x in [event]))
        self.assertTrue(gate.evaluate(event.time_utc).blocked)

    def test_news_event_labels_normalized(self):
        event = NewsEvent(datetime.now(UTC), ' usd ',' high ','CPI')
        self.assertTrue(NewsGate([event]).evaluate(event.time_utc).blocked)

    def test_news_csv_rejects_ambiguous_naive_timestamp(self):
        path = Path(self.tmp.name)/'news.csv'
        path.write_text('time_utc,currency,impact,title\n2026-10-07T12:00:00,USD,HIGH,CPI\n')
        with self.assertRaises(ValueError):
            NewsGate.from_csv(path)

    def test_news_csv_missing_headers_is_not_available_empty_calendar(self):
        path = Path(self.tmp.name)/'news.csv'
        path.write_text('wrong,headers\n')
        with self.assertRaises(ValueError):
            NewsGate.from_csv(path)

    def test_audit_append_handles_missing_final_newline(self):
        path = Path(self.tmp.name)/'audit.jsonl'
        logger = AuditLogger(path)
        logger.write('first', {'value':1})
        path.write_text(path.read_text().rstrip('\n'))
        logger.write('second', {'value':2})
        self.assertEqual(AuditLogger.verify(path)['records'],2)

    def test_audit_non_object_root_raises_validation_error(self):
        path = Path(self.tmp.name)/'bad.jsonl'
        path.write_text('[]\n')
        with self.assertRaises(ValueError):
            AuditLogger.verify(path)


if __name__ == '__main__':
    unittest.main()

class BrokerAndPortfolioBoundaryTests(unittest.TestCase):
    def feed_module(self):
        # Load extension dependencies outside patch.dict's module rollback.
        import pandas
        import numpy
        import importlib.util
        import sys
        from unittest.mock import patch
        stub = SimpleNamespace(**{f'TIMEFRAME_{tf}':i for i,tf in enumerate(
            ('M1','M5','M15','M30','H1','H4','D1','W1'))})
        spec = importlib.util.spec_from_file_location('_v2513_test_feed',
            Path(__file__).resolve().parents[1]/'mt5_feed.py')
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'MetaTrader5':stub}):
            spec.loader.exec_module(module)
        return module, stub

    def test_symbol_resolution_rejects_nonfinite_quotes(self):
        from unittest.mock import patch
        module, stub = self.feed_module()
        stub.symbol_select = lambda *args: True
        stub.symbol_info_tick = lambda sym: SimpleNamespace(bid=100., ask=float('inf'),time=1700000000)
        with patch.object(module.time,'sleep'):
            self.assertIsNone(module.MT5Feed()._resolve_symbol())

    def test_broker_tick_timestamp_and_quote_validation(self):
        module, _ = self.feed_module()
        for stamp in (float('inf'),float('nan'),1e300,0,-1):
            self.assertFalse(module.valid_broker_tick(SimpleNamespace(bid=100.,ask=100.2,time=stamp)))
        self.assertTrue(module.valid_broker_tick(SimpleNamespace(bid=100.,ask=100.2,time=1700000000)))
        self.assertFalse(module.valid_broker_tick(SimpleNamespace(bid=101.,ask=100.,time=1700000000)))

    def test_invalid_portfolio_aggregate_fails_closed(self):
        from portfolio_risk import PortfolioRiskGuard, PortfolioRiskConfig
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder)/'risk.db')
            try:
                ledger.db.execute("INSERT INTO signals(signal_id,created_utc) VALUES ('legacy',?)",(datetime.now(UTC).isoformat(),))
                ledger.db.execute("""INSERT INTO trades(signal_id,status,side,symbol,opened_utc,risk_pct,pnl_r,closed_utc)
                    VALUES ('legacy','WIN','BUY','XAUUSD',?,.5,?,?)""",
                    (datetime.now(UTC).isoformat(),float('inf'),datetime.now(UTC).isoformat()))
                ledger.db.commit()
                result = PortfolioRiskGuard(ledger,PortfolioRiskConfig(max_trades_per_session=100)).evaluate(
                    SimpleNamespace(approved=True,risk_pct=.5))
                self.assertFalse(result.allowed)
                self.assertIn('non-finite',result.reason)
            finally:
                ledger.close()

    def test_portfolio_approval_must_be_boolean(self):
        from portfolio_risk import PortfolioRiskGuard
        with tempfile.TemporaryDirectory() as folder:
            ledger = TradeLedger(Path(folder)/'risk.db')
            try:
                decision = PortfolioRiskGuard(ledger).evaluate(SimpleNamespace(approved='False',risk_pct=.5))
                self.assertFalse(decision.allowed)
            finally:
                ledger.close()

class WALRecoveryTests(unittest.TestCase):
    def forced_kill_recovery(self, commit):
        import subprocess
        import sys
        import time
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'recovery.db'
            ready = Path(folder)/'ready'
            ledger = TradeLedger(path)
            ledger.close()
            script = '''import sqlite3,sys,time
from pathlib import Path
db=sqlite3.connect(sys.argv[1])
db.execute('PRAGMA journal_mode=WAL')
db.execute('PRAGMA synchronous=FULL')
db.execute('PRAGMA wal_autocheckpoint=0')
db.execute("INSERT INTO signals(signal_id,created_utc) VALUES ('recovery','2026-10-07T00:00:00+00:00')")
if sys.argv[3]=='commit': db.commit()
Path(sys.argv[2]).write_text('ready')
time.sleep(60)
'''
            proc = subprocess.Popen([sys.executable,'-c',script,str(path),str(ready),'commit' if commit else 'rollback'])
            try:
                deadline=time.monotonic()+10
                while not ready.exists() and time.monotonic()<deadline:
                    if proc.poll() is not None:
                        self.fail('Recovery worker exited before readiness')
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                proc.kill()
                proc.wait(timeout=5)
                ledger=TradeLedger(path)
                try:
                    self.assertEqual(ledger.db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                    count=ledger.db.execute("SELECT COUNT(*) FROM signals WHERE signal_id='recovery'").fetchone()[0]
                    self.assertEqual(count,1 if commit else 0)
                finally:
                    ledger.close()
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)

    def test_forced_kill_preserves_committed_wal_write(self):
        self.forced_kill_recovery(True)

    def test_forced_kill_rolls_back_uncommitted_wal_write(self):
        self.forced_kill_recovery(False)

class DailyRiskStateBoundaryTests(unittest.TestCase):
    def test_corrupt_saved_anchor_blocks_without_overwriting_evidence(self):
        from risk_manager import RiskManager
        from test_risk_manager import pattern, SPEC
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json'
            original='{"day":"2026-10-07","day_start_equity":0}'
            path.write_text(original)
            plan=RiskManager(state_path=path).build_plan(pattern(),symbol='XAUUSD',
                equity=10000,spread=.2,symbol_spec=SPEC)
            self.assertFalse(plan.approved)
            self.assertIn('state',plan.reason.lower())
            self.assertEqual(path.read_text(),original)

    def test_failed_anchor_persistence_does_not_mark_anchor_saved(self):
        from risk_manager import RiskManager
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            manager=RiskManager(state_path=Path(folder)/'state.json')
            with patch.object(manager,'_save_state',side_effect=OSError('disk full')) as save:
                for _ in range(2):
                    with self.assertRaises(OSError):
                        manager._update_day_anchor(10000)
                self.assertEqual(save.call_count,2)
                self.assertIsNone(manager._day)
                self.assertIsNone(manager._day_start_equity)
