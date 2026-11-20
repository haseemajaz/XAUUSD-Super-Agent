"""Exact native portfolio operands, finite reporting, and existing risk policies."""
import itertools,json,math,tempfile,unittest
from datetime import datetime,timezone,timedelta
from decimal import Decimal,localcontext
from pathlib import Path
from types import SimpleNamespace
from portfolio_risk import PortfolioRiskGuard,PortfolioRiskConfig
from trade_ledger import TradeLedger
NOW=datetime(2026,10,15,12,tzinfo=timezone.utc)
TINY=math.ulp(0.)

class PortfolioArithmeticTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.ledger=TradeLedger(Path(self.tmp.name)/'ledger.db');self.addCleanup(self.ledger.close);self.index=0
    def add(self,status='LOSS',risk=.5,pnl=-1.,opened=None,closed=None):
        self.index+=1;key=str(self.index)
        opened=(NOW-timedelta(hours=1)).isoformat() if opened is None else opened
        closed=None if status=='OPEN' else NOW.isoformat() if closed is None else closed
        with self.ledger.db:
            self.ledger.db.execute('INSERT INTO signals(signal_id,created_utc) VALUES (?,?)',(key,opened))
            self.ledger.db.execute('INSERT INTO trades(signal_id,status,side,symbol,opened_utc,closed_utc,risk_pct,pnl_r,session) VALUES (?,?,?,?,?,?,?,?,?)',(key,status,'BUY','XAUUSD',opened,closed,risk,pnl,'NEW_YORK'))
    def clear(self):
        with self.ledger.db:self.ledger.db.execute('DELETE FROM trades')
    def evaluate(self,plan_risk=.1,approved=True,now=NOW,**changes):
        values=dict(max_open_risk_pct=10.,max_weekly_loss_pct=4.,max_open_trades=1000,max_trades_per_session=1000,max_consecutive_losses=1000)
        values.update(changes)
        return PortfolioRiskGuard(self.ledger,PortfolioRiskConfig(**values)).evaluate(SimpleNamespace(approved=approved,risk_pct=plan_risk),now=now)
    def unknown(self,result):
        self.assertFalse(result.allowed);self.assertIsNone(result.open_risk_pct);self.assertIsNone(result.weekly_pnl_pct)
    def micro_losses(self,count):
        for _ in range(count):self.add(risk=1e-200,pnl=-1e-124)
    def overflow_cancel(self):
        self.add('WIN',2.,1e308);self.add('LOSS',2.,-1e308)
    def test_proposed_positive_tail_cannot_hide_above_open_cap(self):
        self.add('OPEN',1.,None);r=self.evaluate(TINY,max_open_risk_pct=1.)
        self.assertFalse(r.allowed);self.assertIn('Open risk',r.reason);self.assertEqual(r.open_risk_pct,1.)
    def test_existing_positive_tail_cannot_hide_above_open_cap(self):
        self.add('OPEN',1.,None);self.add('OPEN',TINY,None)
        self.assertFalse(self.evaluate(TINY,max_open_risk_pct=1.).allowed)
    def test_ordinary_float_operand_boundary_is_not_rounded_down(self):
        self.add('OPEN',.9,None)
        self.assertFalse(self.evaluate(.1,max_open_risk_pct=1.).allowed)
    def test_exactly_representable_open_cap_equality_is_allowed(self):
        self.add('OPEN',.5,None)
        self.assertTrue(self.evaluate(.5,max_open_risk_pct=1.).allowed)
    def test_weekly_loss_cap_equality_stays_inclusive(self):
        self.add(risk=.5,pnl=-1.)
        self.assertFalse(self.evaluate(max_weekly_loss_pct=.5).allowed)
    def test_product_underflow_cannot_erase_accumulated_loss_limit(self):
        self.micro_losses(6);r=self.evaluate(max_weekly_loss_pct=TINY)
        self.assertFalse(r.allowed);self.assertIn('Weekly loss',r.reason);self.assertEqual(r.weekly_pnl_pct,-TINY)
    def test_rounded_subnormal_metric_does_not_falsely_trigger_exact_limit(self):
        self.micro_losses(4);r=self.evaluate(max_weekly_loss_pct=TINY)
        self.assertTrue(r.allowed,r.reason);self.assertEqual(r.weekly_pnl_pct,-TINY)
    def test_nonzero_negative_aggregate_cannot_be_reported_as_zero(self):
        self.add(risk=1e-200,pnl=-1e-200);r=self.evaluate();self.unknown(r);self.assertIn('below reporting range',r.reason)
    def test_nonzero_positive_aggregate_cannot_be_reported_as_zero(self):
        self.add('WIN',1e-200,1e-200);self.unknown(self.evaluate())
    def test_true_zero_after_tiny_product_cancellation_is_valid(self):
        self.add('WIN',1e-200,1e-200);self.add('LOSS',1e-200,-1e-200)
        r=self.evaluate();self.assertTrue(r.allowed,r.reason);self.assertEqual(r.weekly_pnl_pct,0.)
    def test_recoverable_product_overflow_has_valid_zero_total(self):
        self.overflow_cancel();r=self.evaluate();self.assertTrue(r.allowed,r.reason);self.assertEqual(r.weekly_pnl_pct,0.)
    def test_recoverable_product_overflow_preserves_loss_residual(self):
        self.overflow_cancel();self.add();r=self.evaluate(max_weekly_loss_pct=.25)
        self.assertFalse(r.allowed);self.assertIn('Weekly loss',r.reason);self.assertEqual(r.weekly_pnl_pct,-.5)
    def test_recoverable_product_overflow_preserves_positive_residual(self):
        self.overflow_cancel();self.add('WIN',1.,1e308)
        r=self.evaluate();self.assertTrue(r.allowed,r.reason);self.assertEqual(r.weekly_pnl_pct,1e308)
    def test_truly_unrepresentable_positive_total_fails_closed(self):
        self.add('WIN',2.,1e308);self.unknown(self.evaluate())
    def test_truly_unrepresentable_negative_total_fails_closed(self):
        self.add('LOSS',2.,-1e308);self.unknown(self.evaluate())
    def test_weighted_arithmetic_is_row_order_invariant(self):
        for rows in itertools.permutations([('WIN',2.,1e308),('LOSS',2.,-1e308),('LOSS',.5,-1.)]):
            self.clear()
            for row in rows:self.add(*row)
            r=self.evaluate(max_weekly_loss_pct=.25);self.assertFalse(r.allowed);self.assertEqual(r.weekly_pnl_pct,-.5)
    def test_products_sum_before_reporting_matches_independent_decimal(self):
        rows=[('WIN',.1,1.1),('LOSS',.3,-.7),('WIN',.2,.9)]
        for row in rows:self.add(*row)
        with localcontext() as ctx:
            ctx.prec=4000
            expected=float(sum((Decimal.from_float(risk)*Decimal.from_float(pnl) for _,risk,pnl in rows),Decimal(0)))
        r=self.evaluate();self.assertTrue(r.allowed,r.reason);self.assertEqual(r.weekly_pnl_pct,expected)
    def test_positive_expired_mark_remains_censored_before_multiplication(self):
        self.add('EXPIRED',2.,1e308);r=self.evaluate();self.assertTrue(r.allowed);self.assertEqual(r.weekly_pnl_pct,0.)
    def test_negative_expired_mark_remains_in_weekly_loss(self):
        self.add('EXPIRED',.5,-2.);r=self.evaluate(max_weekly_loss_pct=.5)
        self.assertFalse(r.allowed);self.assertEqual(r.weekly_pnl_pct,-1.)
    def test_positive_expired_mark_cannot_offset_resolved_loss(self):
        self.add('EXPIRED',2.,1e308);self.add();r=self.evaluate(max_weekly_loss_pct=.25)
        self.assertFalse(r.allowed);self.assertEqual(r.weekly_pnl_pct,-.5)
    def test_error_zero_remains_neutral(self):
        self.add('ERROR',.5,0.);r=self.evaluate();self.assertTrue(r.allowed);self.assertEqual(r.weekly_pnl_pct,0.)
    def test_closed_rows_outside_week_do_not_enter_weighted_total(self):
        self.add('WIN',2.,1e308,opened='2026-10-10T11:00:00+00:00',closed='2026-10-10T12:00:00+00:00')
        r=self.evaluate();self.assertTrue(r.allowed);self.assertEqual(r.weekly_pnl_pct,0.)
    def test_open_rows_from_prior_week_still_count_as_exposure(self):
        self.add('OPEN',1.,None,opened='2026-10-01T11:00:00+00:00')
        self.assertFalse(self.evaluate(TINY,max_open_risk_pct=1.).allowed)
    def test_week_boundary_includes_exact_monday_close(self):
        self.add(opened='2026-10-11T23:00:00+00:00',closed='2026-10-12T00:00:00+00:00')
        self.assertEqual(self.evaluate().weekly_pnl_pct,-.5)
    def test_offset_close_before_monday_is_excluded(self):
        self.add(opened='2026-10-11T20:00:00+00:00',closed='2026-10-12T00:59:59+01:00')
        self.assertEqual(self.evaluate().weekly_pnl_pct,0.)
    def test_invalid_stored_text_risk_is_not_coerced_by_fraction(self):
        self.add('OPEN','0_5',None);self.unknown(self.evaluate())
    def test_invalid_stored_blob_risk_is_not_coerced_by_fraction(self):
        self.add('LOSS',b'.5',-1.);self.unknown(self.evaluate())
    def test_invalid_stored_outcome_sign_stays_fail_closed(self):
        self.add('WIN',.5,-1.);self.unknown(self.evaluate())
    def test_future_close_stays_fail_closed(self):
        self.add(closed=(NOW+timedelta(seconds=1)).isoformat());self.unknown(self.evaluate())
    def test_open_count_limit_unchanged(self):
        self.add('OPEN',.1,None);r=self.evaluate(max_open_trades=1)
        self.assertFalse(r.allowed);self.assertIn('open trades',r.reason)
    def test_session_trade_limit_unchanged(self):
        self.add(opened=NOW.isoformat());r=self.evaluate(max_trades_per_session=1)
        self.assertFalse(r.allowed);self.assertIn('trades in',r.reason)
    def test_loss_streak_cooldown_unchanged(self):
        for _ in range(3):self.add()
        r=self.evaluate(max_consecutive_losses=3,loss_cooldown_hours=2)
        self.assertFalse(r.allowed);self.assertIn('cooldown',r.reason);self.assertEqual(r.consecutive_losses,3)
    def test_large_cooldown_without_loss_streak_does_not_activate(self):
        self.assertTrue(self.evaluate(max_consecutive_losses=1,loss_cooldown_hours=1e308).allowed)
    def test_read_only_calculation_preserves_ledger_dump(self):
        self.overflow_cancel();before=list(self.ledger.db.iterdump());self.assertTrue(self.evaluate().allowed)
        self.assertEqual(list(self.ledger.db.iterdump()),before)
    def test_invalid_aggregate_does_not_poison_ledger_instance(self):
        self.add('WIN',2.,1e308);self.unknown(self.evaluate());self.clear();self.assertTrue(self.evaluate().allowed)
    def test_unapproved_plan_stays_blocked_with_primary_reason(self):
        self.add('LOSS',2.,-1e308);r=self.evaluate(approved=False)
        self.unknown(r);self.assertEqual(r.reason,'Individual trade risk plan is blocked')
    def test_supported_plan_numeric_adapter_preserved(self):
        self.assertTrue(self.evaluate('.5').allowed)
        self.assertFalse(self.evaluate(True).allowed)
    def test_json_diagnostics_remain_finite_native_values(self):
        self.overflow_cancel();r=self.evaluate()
        packet=dict(allowed=r.allowed,open_risk_pct=r.open_risk_pct,weekly_pnl_pct=r.weekly_pnl_pct)
        self.assertIs(type(r.weekly_pnl_pct),float);json.dumps(packet,allow_nan=False)
    def test_exact_exposure_is_independent_of_open_row_order(self):
        for risks in itertools.permutations((.5,.5,TINY)):
            self.clear()
            for risk in risks:self.add('OPEN',risk,None)
            self.assertFalse(self.evaluate(TINY,max_open_risk_pct=1.).allowed)
    def test_representable_minimum_weekly_loss_is_not_zero(self):
        self.add('LOSS',1.,-TINY);r=self.evaluate(max_weekly_loss_pct=TINY)
        self.assertFalse(r.allowed);self.assertEqual(r.weekly_pnl_pct,-TINY)

if __name__=='__main__':unittest.main()
