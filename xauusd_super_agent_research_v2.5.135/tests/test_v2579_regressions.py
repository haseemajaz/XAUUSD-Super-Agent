"""Real-scalar risk/health boundaries; no broker, no orders, no policy tuning."""
import json
import tempfile
import unittest
import warnings
from datetime import datetime, timezone, timedelta, tzinfo
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from health_monitor import HealthMonitor
from risk_manager import RiskManager, RiskConfig
from portfolio_risk import PortfolioRiskGuard, PortfolioRiskConfig
from runtime_identity import require_fresh_tick
from trade_ledger import TradeLedger

NOW = datetime(2026, 10, 15, 12, tzinfo=timezone.utc)
IDENTITY = 'a' * 64
SPEC = dict(trade_tick_size=.01, trade_tick_value=1., trade_tick_value_loss=1.,
            volume_min=.01, volume_max=100., volume_step=.01)
RISK_FIELDS = ('risk_pct','max_daily_loss_pct','max_spread_price','min_rr','max_spread_to_stop')
PORTFOLIO_FIELDS = ('max_open_risk_pct','max_weekly_loss_pct','loss_cooldown_hours')
class NullOffset(tzinfo):
    def utcoffset(self, dt): return None
    def dst(self, dt): return None

def pattern():
    return SimpleNamespace(_grade='A', signal='BUY', entry=3000., stop_loss=2990., take_profit=3020.)

def bad_values():
    return [True, np.bool_(True), complex(.5,2), np.complex128(.5+2j),
            np.array(.5), np.array([.5]), np.timedelta64(1,'s'),
            np.datetime64('2026-10-15'), datetime(2026,10,15),
            float('nan'), float('inf'), -float('inf'), 10**400]

class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'risk.json'
        self.warn=warnings.catch_warnings();self.warn.__enter__();warnings.simplefilter('ignore')
        self.addCleanup(self.warn.__exit__,None,None,None)
    def health(self):
        h=HealthMonitor();h.tick(NOW);h.cycle(2);h.error();h.error();h.error();return h
    def config_rejects(self, value):
        for field in RISK_FIELDS:
            with self.subTest(field=field),self.assertRaises(ValueError):
                RiskManager(RiskConfig(**{field:value}),self.path)
        self.assertFalse(self.path.exists())
    def portfolio_config_rejects(self,value):
        for field in PORTFOLIO_FIELDS:
            with self.subTest(field=field),self.assertRaises(ValueError):
                PortfolioRiskGuard(None,PortfolioRiskConfig(**{field:value}))
    def plan(self,m,equity=10000):
        return m.build_plan(pattern(),symbol='XAUUSD',equity=equity,spread=.2,symbol_spec=SPEC)
    def test_false_tick_does_not_refresh_feed(self):
        for value in (False,0,0.,'',[],{}):
            h=self.health()
            with self.subTest(value=value),self.assertRaises(ValueError):h.tick(value)
            self.assertEqual(h.last_tick_utc,NOW)
    def test_null_offset_tick_rejected_without_mutation(self):
        h=self.health()
        with self.assertRaises(ValueError):h.tick(NOW.replace(tzinfo=NullOffset()))
        self.assertEqual(h.last_tick_utc,NOW)
    def test_naive_tick_still_rejected(self):
        with self.assertRaises(ValueError):HealthMonitor().tick(NOW.replace(tzinfo=None))
    def test_explicit_none_tick_uses_clock(self):
        h=HealthMonitor()
        before=datetime.now(timezone.utc);h.tick(None);after=datetime.now(timezone.utc)
        self.assertLessEqual(before,h.last_tick_utc);self.assertLessEqual(h.last_tick_utc,after)
    def test_offset_tick_normalizes_to_utc(self):
        h=HealthMonitor();h.tick(NOW.astimezone(timezone(timedelta(hours=5))))
        self.assertEqual(h.last_tick_utc,NOW);self.assertEqual(h.last_tick_utc.tzinfo,timezone.utc)
    def test_invalid_cycles_preserve_error_history_and_latency(self):
        for value in bad_values()+[-1,None,[]]:
            h=self.health();before=h.snapshot(as_of=NOW)
            with self.subTest(kind=type(value).__name__),self.assertRaises(ValueError):h.cycle(value)
            self.assertEqual(h.snapshot(as_of=NOW),before)
            self.assertIn('repeated scanner errors',before['issues'])
    def test_zero_cycle_is_valid_and_clears_errors(self):
        h=self.health();h.cycle(0);self.assertEqual(h.consecutive_errors,0)
        self.assertEqual(h.last_cycle_seconds,0.);self.assertTrue(h.snapshot(as_of=NOW)['healthy'])
    def test_valid_numeric_cycle_adapters(self):
        for value in ('0.5',Decimal('.5'),Fraction(1,2),np.float64(.5)):
            h=self.health();h.cycle(value);self.assertEqual(h.last_cycle_seconds,.5);self.assertEqual(h.consecutive_errors,0)
    def test_invalid_thresholds_rejected(self):
        for field in ('max_tick_age_seconds','max_cycle_seconds'):
            for value in bad_values()+[0,-1,None]:
                with self.subTest(field=field,kind=type(value).__name__),self.assertRaises(ValueError):HealthMonitor(**{field:value})
    def test_valid_numeric_threshold_adapters(self):
        for value in ('30',Decimal(30),Fraction(30),np.float64(30)):
            h=HealthMonitor(value,value);self.assertEqual(h.max_tick_age,30.);self.assertEqual(h.max_cycle,30.)
    def test_stale_and_future_health_rules_unchanged(self):
        h=HealthMonitor();h.tick(NOW)
        self.assertTrue(h.snapshot(as_of=NOW+timedelta(seconds=30))['healthy'])
        self.assertIn('tick feed stale',h.snapshot(as_of=NOW+timedelta(seconds=31))['issues'])
        self.assertIn('tick timestamp is in the future',h.snapshot(as_of=NOW-timedelta(seconds=2))['issues'])
    def test_risk_config_complex_rejected(self):self.config_rejects(np.complex128(.5+2j))
    def test_risk_config_arrays_rejected(self):self.config_rejects(np.array(.5))
    def test_risk_config_temporal_rejected(self):self.config_rejects(np.timedelta64(1,'s'))
    def test_risk_config_range_overflow_is_value_error(self):self.config_rejects(10**400)
    def test_risk_config_other_invalid_scalars(self):
        for value in bad_values():self.config_rejects(value)
    def test_risk_config_numeric_text_preserved(self):
        m=RiskManager(RiskConfig(risk_pct='.5',max_daily_loss_pct='2',max_spread_price='.6',min_rr='2',max_spread_to_stop='.2'),self.path)
        self.assertTrue(self.plan(m).approved);self.assertEqual(m.config.risk_pct,.5)
    def test_risk_config_decimal_fraction_preserved(self):
        m=RiskManager(RiskConfig(risk_pct=Decimal('.5'),min_rr=Fraction(2)),self.path)
        self.assertTrue(self.plan(m).approved)
    def test_binding_invalid_equity_never_creates_anchor(self):
        for value in bad_values()+[0,-1,None]:
            m=RiskManager(state_path=self.path)
            with self.subTest(kind=type(value).__name__),self.assertRaises(ValueError):m.bind_account_identity(IDENTITY,value)
            self.assertIsNone(m._expected_account_identity);self.assertIsNone(m._day_start_equity)
            self.assertFalse(self.path.exists())
    def test_binding_invalid_equity_preserves_existing_anchor(self):
        m=RiskManager(state_path=self.path);m.bind_account_identity(IDENTITY,10000)
        before=self.path.read_bytes()
        for value in bad_values():
            with self.subTest(kind=type(value).__name__),self.assertRaises(ValueError):m.bind_account_identity(IDENTITY,value)
            self.assertEqual(self.path.read_bytes(),before);self.assertEqual(m._day_start_equity,10000)
    def test_binding_numeric_text_preserved(self):
        m=RiskManager(state_path=self.path);m.bind_account_identity(IDENTITY,'10000')
        self.assertEqual(json.loads(self.path.read_text())['day_start_equity'],10000.)
    def test_binding_legacy_adoption_does_not_reset_losses(self):
        m=RiskManager(state_path=self.path);self.assertTrue(self.plan(m).approved)
        m.bind_account_identity(IDENTITY,9700,allow_legacy=True)
        self.assertEqual(m._day_start_equity,10000.);self.assertFalse(self.plan(m,9700).approved)
    def test_huge_saved_anchor_fails_closed_without_rewrite(self):
        text='{"day":"'+datetime.now(timezone.utc).date().isoformat()+'","day_start_equity":'+str(10**400)+'}'
        self.path.write_text(text);m=RiskManager(state_path=self.path)
        self.assertIsNotNone(m._state_error);self.assertIsNone(m._day_start_equity)
        result=self.plan(m);self.assertFalse(result.approved);self.assertIn('Persisted daily-risk',result.reason)
        self.assertEqual(self.path.read_text(),text)
    def test_huge_saved_anchor_blocks_identity_adoption(self):
        text='{"day":"'+datetime.now(timezone.utc).date().isoformat()+'","day_start_equity":'+str(10**400)+'}'
        self.path.write_text(text);m=RiskManager(state_path=self.path)
        with self.assertRaises(ValueError):m.bind_account_identity(IDENTITY,10000,allow_legacy=True)
        self.assertEqual(self.path.read_text(),text);self.assertIsNone(m._expected_account_identity)
    def test_externally_replaced_huge_anchor_blocks_next_plan(self):
        m=RiskManager(state_path=self.path);self.assertTrue(self.plan(m).approved)
        data=json.loads(self.path.read_text());data['day_start_equity']=10**400
        text=json.dumps(data);self.path.write_text(text)
        self.assertFalse(self.plan(m).approved);self.assertEqual(self.path.read_text(),text)
    def test_legacy_numeric_text_saved_anchor_preserved(self):
        data={'day':datetime.now(timezone.utc).date().isoformat(),'day_start_equity':'10000'}
        text=json.dumps(data);self.path.write_text(text);m=RiskManager(state_path=self.path)
        self.assertFalse(self.plan(m,9700).approved);self.assertEqual(self.path.read_text(),text)
    def test_portfolio_config_complex_rejected(self):self.portfolio_config_rejects(np.complex128(1+2j))
    def test_portfolio_config_array_rejected(self):self.portfolio_config_rejects(np.array(1.))
    def test_portfolio_config_overflow_is_value_error(self):self.portfolio_config_rejects(10**400)
    def test_portfolio_config_other_invalid_scalars(self):
        for value in bad_values():self.portfolio_config_rejects(value)
    def test_portfolio_config_numeric_adapters_preserved(self):
        g=PortfolioRiskGuard(None,PortfolioRiskConfig(max_open_risk_pct='1',max_weekly_loss_pct=Decimal('4'),loss_cooldown_hours=Fraction(0)))
        self.assertEqual(g.config.max_open_risk_pct,1.);self.assertEqual(g.config.max_weekly_loss_pct,4.);self.assertEqual(g.config.loss_cooldown_hours,0.)
    def test_portfolio_invalid_plan_risk_is_blocked_not_raised(self):
        ledger=TradeLedger(Path(self.tmp.name)/'ledger.db');self.addCleanup(ledger.close)
        guard=PortfolioRiskGuard(ledger)
        for value in bad_values()+[0,-1,None]:
            with self.subTest(kind=type(value).__name__):
                result=guard.evaluate(SimpleNamespace(approved=True,risk_pct=value),now=NOW)
                self.assertFalse(result.allowed);self.assertIn('invalid',result.reason)
        self.assertEqual(ledger.db.execute('SELECT COUNT(*) FROM trades').fetchone()[0],0)
    def test_portfolio_valid_plan_numeric_adapters_preserved(self):
        ledger=TradeLedger(Path(self.tmp.name)/'ledger.db');self.addCleanup(ledger.close)
        for value in ('.5',Decimal('.5'),Fraction(1,2),np.float64(.5)):
            self.assertTrue(PortfolioRiskGuard(ledger).evaluate(SimpleNamespace(approved=True,risk_pct=value),now=NOW).allowed)
    def test_freshness_invalid_threshold_rejected(self):
        tick={'time':NOW}
        for value in bad_values()+[0,-1,None]:
            with self.subTest(kind=type(value).__name__),self.assertRaises(ValueError):require_fresh_tick(tick,as_of=NOW,max_age_seconds=value)
        self.assertEqual(tick,{'time':NOW})
    def test_freshness_valid_numeric_adapters_preserved(self):
        for value in ('30',Decimal(30),Fraction(30),np.float64(30)):
            self.assertEqual(require_fresh_tick({'time':NOW},as_of=NOW,max_age_seconds=value),NOW)
    def test_freshness_age_boundaries_preserved(self):
        for age in (-1,0,30):self.assertEqual(require_fresh_tick({'time':NOW},as_of=NOW+timedelta(seconds=age)),NOW)
        for age in (-1.001,30.001):
            with self.assertRaises(ValueError):require_fresh_tick({'time':NOW},as_of=NOW+timedelta(seconds=age))
    def test_health_invalid_update_cannot_erase_slow_cycle(self):
        h=self.health();h.cycle(31);h.error();h.error();h.error()
        with self.assertRaises(ValueError):h.cycle(np.complex128(0+1j))
        state=h.snapshot(as_of=NOW);self.assertIn('scanner cycle slow',state['issues']);self.assertIn('repeated scanner errors',state['issues'])
    def test_valid_risk_loss_limit_stays_effective_after_restart(self):
        first=RiskManager(state_path=self.path);self.assertTrue(self.plan(first).approved)
        before=self.path.read_bytes();second=RiskManager(state_path=self.path)
        self.assertFalse(self.plan(second,9700).approved);self.assertEqual(self.path.read_bytes(),before)

class CooldownRangeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.ledger=TradeLedger(Path(self.tmp.name)/'ledger.db');self.addCleanup(self.ledger.close)
    def losses(self):
        for i in range(3):
            opened=(NOW-timedelta(hours=2,minutes=i)).isoformat()
            closed=(NOW-timedelta(minutes=10+i)).isoformat()
            with self.ledger.db:
                self.ledger.db.execute('INSERT INTO signals(signal_id,created_utc) VALUES (?,?)',(str(i),opened))
                self.ledger.db.execute('INSERT INTO trades(signal_id,status,side,symbol,opened_utc,closed_utc,risk_pct,pnl_r,session) VALUES (?,?,?,?,?,?,?,?,?)',(str(i),'LOSS','BUY','XAUUSD',opened,closed,.5,-1.,'NEW_YORK'))
    def evaluate(self,hours,now=NOW):
        return PortfolioRiskGuard(self.ledger,PortfolioRiskConfig(loss_cooldown_hours=hours,max_trades_per_session=10)).evaluate(SimpleNamespace(approved=True,risk_pct=.5),now=now)
    def test_oversized_finite_cooldown_blocks_without_crashing(self):
        self.losses()
        before=[tuple(row) for row in self.ledger.db.execute('SELECT * FROM trades')]
        for hours in (1e12,1e20,1e308):
            with self.subTest(hours=hours):
                result=self.evaluate(hours);self.assertFalse(result.allowed)
                self.assertEqual(result.reason,'3 losses: cooldown active')
                self.assertEqual(result.consecutive_losses,3)
        self.assertEqual([tuple(row) for row in self.ledger.db.execute('SELECT * FROM trades')],before)
    def test_cooldown_range_fix_preserves_activation_and_exact_expiry(self):
        self.assertTrue(self.evaluate(1e308).allowed) # no loss streak, no cooldown
        self.losses()
        self.assertTrue(self.evaluate(0.).allowed)
        self.assertFalse(self.evaluate(2.).allowed)
        self.assertFalse(self.evaluate(2.,NOW+timedelta(hours=1,minutes=49,seconds=59,microseconds=999999)).allowed)
        self.assertTrue(self.evaluate(2.,NOW+timedelta(hours=1,minutes=50)).allowed)

if __name__=='__main__':unittest.main()
