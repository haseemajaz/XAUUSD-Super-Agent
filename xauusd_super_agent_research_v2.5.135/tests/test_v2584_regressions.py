"""Range-only advisory sizing recovery; synthetic inputs and temporary anchors."""
import json
import math
import tempfile
import unittest
from datetime import datetime,timezone
from decimal import Decimal,localcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from risk_manager import RiskManager,RiskConfig,_round_down
import risk_manager as risk_module
TINY=math.ulp(0.)

def pattern(side='BUY',**kw):
    return SimpleNamespace(**dict(dict(signal=side,entry=100.,stop_loss=98. if side=='BUY' else 102.,take_profit=104. if side=='BUY' else 96.,_grade='A'),**kw))

def spec(**kw):
    return dict(dict(trade_tick_size=1.,trade_tick_value=1.,volume_min=.01,volume_max=100.,volume_step=.01),**kw)

class SizingRangeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'risk.json'

    def plan(self,cfg=None,p=None,**kw):
        m=RiskManager(cfg,self.path)
        args=dict(symbol='XAUUSD',equity=10000.,spread=0.,symbol_spec=spec());args.update(kw)
        result=m.build_plan(pattern() if p is None else p,**args)
        json.dumps(result.to_dict(),allow_nan=False)
        return result

    def recovered_spec(self,**kw):return spec(trade_tick_size=TINY,trade_tick_value=TINY,**kw)

    def test_per_lot_intermediate_overflow_recovers_buy(self):
        p=self.plan(symbol_spec=self.recovered_spec())
        self.assertTrue(p.approved);self.assertEqual((p.lots,p.risk_amount,p.risk_pct),(25.,50.,.5))

    def test_per_lot_intermediate_overflow_recovers_sell(self):
        p=self.plan(p=pattern('SELL'),symbol_spec=self.recovered_spec())
        self.assertTrue(p.approved);self.assertEqual((p.lots,p.risk_amount,p.risk_pct),(25.,50.,.5))

    def test_loss_tick_value_precedence_remains(self):
        p=self.plan(symbol_spec=spec(trade_tick_size=TINY,trade_tick_value=1e308,trade_tick_value_loss=TINY))
        self.assertTrue(p.approved);self.assertEqual(p.risk_amount,50.)

    def test_zero_loss_tick_value_falls_back(self):
        p=self.plan(symbol_spec=self.recovered_spec(trade_tick_value_loss=0.))
        self.assertTrue(p.approved);self.assertEqual(p.risk_amount,50.)

    def test_half_spread_risk_policy_preserved(self):
        p=self.plan(symbol_spec=self.recovered_spec(),spread=.2)
        self.assertTrue(p.approved);self.assertLessEqual(p.risk_amount,50.);self.assertLess(p.lots,25.)

    def test_optional_half_spread_exclusion_preserved(self):
        p=self.plan(RiskConfig(include_half_spread_in_risk=False),symbol_spec=self.recovered_spec(),spread=.2)
        self.assertTrue(p.approved);self.assertEqual(p.lots,25.)

    def test_risk_budget_and_percentage_underflow_recovers(self):
        p=self.plan(RiskConfig(risk_pct=TINY),equity=1e308,symbol_spec=spec(trade_tick_value=1e-20,volume_min=1.,volume_max=1e6,volume_step=1.))
        self.assertTrue(p.approved);self.assertEqual(p.lots,247.);self.assertEqual(p.risk_pct,TINY)
        with localcontext() as c:
            c.prec=3000;budget=Decimal.from_float(1e308)*Decimal.from_float(TINY)/100
            self.assertLessEqual(Decimal.from_float(p.risk_amount),budget)

    def test_overflowing_raw_lots_capped_before_conversion(self):
        p=self.plan(symbol_spec=spec(trade_tick_size=2.,trade_tick_value=TINY))
        self.assertTrue(p.approved);self.assertEqual(p.lots,100.);self.assertEqual(p.risk_amount,100*TINY);self.assertEqual(p.risk_pct,TINY)

    def test_finite_volume_limit_caps_overflowing_raw_lots(self):
        p=self.plan(equity=100.,symbol_spec=spec(trade_tick_size=2.,trade_tick_value=TINY,volume_limit=10.))
        self.assertTrue(p.approved);self.assertEqual(p.lots,10.);self.assertEqual(p.risk_pct,10*TINY)

    def test_broker_max_caps_overflowing_raw_lots(self):
        p=self.plan(equity=100.,symbol_spec=spec(trade_tick_size=2.,trade_tick_value=TINY,volume_max=5.))
        self.assertTrue(p.approved);self.assertEqual(p.lots,5.);self.assertEqual(p.risk_pct,5*TINY)

    def test_true_budget_underflow_remains_blocked(self):
        p=self.plan(RiskConfig(risk_pct=TINY),equity=TINY)
        self.assertFalse(p.approved);self.assertEqual(p.reason,'Invalid derived risk budget')

    def test_true_per_lot_overflow_remains_blocked(self):
        p=self.plan(symbol_spec=spec(trade_tick_size=TINY,trade_tick_value=1.))
        self.assertFalse(p.approved);self.assertEqual(p.reason,'Invalid derived stop risk or tick value')

    def test_true_per_lot_underflow_remains_blocked(self):
        p=self.plan(symbol_spec=spec(trade_tick_size=1e308,trade_tick_value=TINY))
        self.assertFalse(p.approved);self.assertEqual(p.reason,'Invalid derived stop risk or tick value')

    def test_unreportable_final_risk_percentage_remains_blocked(self):
        p=self.plan(equity=1e308,symbol_spec=spec(trade_tick_size=2.,trade_tick_value=TINY))
        self.assertFalse(p.approved);self.assertEqual(p.reason,'Invalid derived advisory risk')

    def test_raw_lot_underflow_remains_blocked(self):
        p=self.plan(RiskConfig(risk_pct=100.),equity=TINY,symbol_spec=spec(trade_tick_value=5e307))
        self.assertFalse(p.approved);self.assertEqual(p.reason,'Invalid derived lot count')

    def test_broker_minimum_still_blocks_recovered_case(self):
        p=self.plan(symbol_spec=self.recovered_spec(volume_min=100.))
        self.assertFalse(p.approved);self.assertIn('Minimum lot',p.reason)

    def test_wrong_symbol_still_blocks_recovered_case(self):
        p=self.plan(symbol_spec=self.recovered_spec(symbol='EURUSD'))
        self.assertFalse(p.approved);self.assertIn('symbol',p.reason)

    def test_grade_still_blocks_before_range_recovery(self):
        p=self.plan(p=pattern(_grade='C'),symbol_spec=self.recovered_spec())
        self.assertFalse(p.approved);self.assertIn('Grade',p.reason)

    def test_excessive_spread_still_blocks(self):
        p=self.plan(spread=1.,symbol_spec=self.recovered_spec())
        self.assertFalse(p.approved);self.assertIn('Spread',p.reason)

    def test_daily_loss_anchor_not_reset_by_recovery(self):
        self.assertTrue(self.plan().approved);before=self.path.read_bytes()
        p=self.plan(equity=9700.,symbol_spec=self.recovered_spec())
        self.assertFalse(p.approved);self.assertIn('Daily equity loss',p.reason);self.assertEqual(self.path.read_bytes(),before)

    def test_corrupt_anchor_not_repaired_by_recovery(self):
        self.path.write_text('{broken');before=self.path.read_bytes()
        p=self.plan(symbol_spec=self.recovered_spec())
        self.assertFalse(p.approved);self.assertEqual(self.path.read_bytes(),before)

    def test_bound_missing_anchor_not_reinitialized(self):
        m=RiskManager(state_path=self.path);m.bind_account_identity('a'*64,10000.);self.path.unlink()
        p=m.build_plan(pattern(),symbol='XAUUSD',equity=10000.,spread=0.,symbol_spec=self.recovered_spec())
        self.assertFalse(p.approved);self.assertFalse(self.path.exists())

    def test_ordinary_outputs_do_not_use_fallback(self):
        with patch('risk_manager._range_product_ratio',side_effect=AssertionError('fallback used'),create=True):
            p=self.plan()
        self.assertTrue(p.approved);self.assertEqual((p.lots,p.risk_amount,p.risk_pct),(25.,50.,.5))

    def test_decimal_lot_grid_policy_is_unchanged(self):
        self.assertEqual(_round_down(1.,.03),.99)
        self.assertEqual(_round_down(.01-5e-13,.01),0.)
        p=self.plan(symbol_spec=self.recovered_spec(volume_step=.03))
        self.assertTrue(p.approved);self.assertEqual(p.lots,24.99)

    def test_input_mapping_not_mutated(self):
        broker=self.recovered_spec();before=dict(broker);self.plan(symbol_spec=broker);self.assertEqual(broker,before)

    def test_invalid_native_inputs_do_not_create_anchor(self):
        for v in (True,np.array(10000.),10000+2j,10**400):
            with self.subTest(type=type(v).__name__):self.assertFalse(self.plan(equity=v).approved)
        self.assertFalse(self.path.exists())

@unittest.skipUnless(hasattr(risk_module,'_range_product_ratio'), 'new private range helper absent on baseline')
class ExactFallbackTests(unittest.TestCase):
    def oracle(self,a,b,d):
        with localcontext() as c:
            c.prec=4000
            try:return float(Decimal.from_float(a)*Decimal.from_float(b)/Decimal.from_float(d))
            except OverflowError:return math.inf

    def check(self,a,b,d):self.assertEqual(risk_module._range_product_ratio(a,b,d),self.oracle(a,b,d))

    def test_budget_recovery(self):
        self.check(1e308,TINY,100.)

    def test_per_lot_recovery(self):
        self.check(2.,TINY,TINY)

    def test_percentage_recovery(self):
        self.check(100*TINY,100.,10000.)

    def test_true_overflow(self):
        self.check(1e308,1e308,TINY)

    def test_true_underflow(self):
        self.check(TINY,TINY,100.)

    def test_large_finite(self):
        self.check(1e308,100.,100.)

    def test_tiny_finite(self):
        self.check(TINY,100.,100.)

    def test_ordinary(self):
        self.check(10000.,.5,100.)

    def test_extreme_seeded_decimal_oracle(self):
        values=(TINY,2*TINY,1e-308,1e-200,1e-20,1.,100.,1e200,1e308)
        for a in values:
            for b in values:
                for d in (TINY,1.,100.,1e308):
                    with self.subTest(a=a,b=b,d=d):self.check(a,b,d)
