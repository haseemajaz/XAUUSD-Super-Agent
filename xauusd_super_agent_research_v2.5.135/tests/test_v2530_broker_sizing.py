"""Broker type preservation, symbol family and lot/risk precision regressions."""
from decimal import Decimal
import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import numpy as np
from broker_spec import normalize_symbol_spec, FLOAT_FIELDS, INTEGER_FIELDS
from risk_manager import RiskManager, RiskConfig, _round_down
from patterns import Pattern, PatternType, Direction
from datetime import datetime, timezone
from test_v2529_resource_failures import feed_module


def spec(**updates):
    values={'trade_tick_size':.01,'trade_tick_value':1.,'trade_tick_value_loss':1.,'volume_min':.01,
        'volume_max':10.,'volume_step':.01,'volume_limit':0.,'point':.01,
        'trade_stops_level':0,'trade_freeze_level':0,'trade_contract_size':100.,'digits':2}
    values.update(updates);return values


def pattern(**updates):
    values={'entry':100.,'stop_loss':99.,'take_profit':102.,'signal':'BUY','_grade':'A','rr':2.}
    values.update(updates);return SimpleNamespace(**values)


class RiskSizingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.rm=RiskManager(state_path=Path(self.temp.name)/'risk.json')

    def plan(self, p=None, s=None, **kw):
        args={'symbol':'XAUUSD','equity':10000.,'spread':0.,'symbol_spec':spec() if s is None else s}
        args.update(kw);return self.rm.build_plan(pattern() if p is None else p,**args)

    def test_off_grid_volume_max_is_floored_after_cap(self):
        result=self.plan(s=spec(volume_max=.015))
        self.assertTrue(result.approved);self.assertEqual(result.lots,.01)

    def test_off_grid_volume_limit_is_floored_after_cap(self):
        result=self.plan(s=spec(volume_limit=.025))
        self.assertTrue(result.approved);self.assertEqual(result.lots,.02)

    def test_cap_below_minimum_is_rejected(self):
        result=self.plan(s=spec(volume_limit=.005));self.assertFalse(result.approved);self.assertIn('Minimum lot',result.reason)

    def test_caps_are_never_rounded_up_to_next_step(self):
        for step in (.01,.03,.1,.25):
            for cap in (.01,.015,.029,.03,.04,.11,.23,.499,.9,1.01):
                with self.subTest(step=step,cap=cap):
                    result=self.plan(s=spec(volume_min=step,volume_step=step,volume_max=max(cap,step),volume_limit=cap))
                    if result.approved:
                        self.assertLessEqual(result.lots,cap)
                        self.assertEqual(Decimal(str(result.lots)) % Decimal(str(step)),0)
                        self.assertLessEqual(result.risk_amount,50.)

    def test_sub_eight_decimal_lot_is_not_rounded_to_zero(self):
        result=self.plan(s=spec(volume_min=1e-9,volume_max=1e-9,volume_step=1e-9))
        self.assertTrue(result.approved);self.assertEqual(result.lots,1e-9);self.assertGreater(result.risk_amount,0)

    def test_sub_cent_risk_and_small_percent_are_preserved(self):
        result=self.plan(s=spec(volume_max=.01,trade_tick_value=.0001,trade_tick_value_loss=.0001))
        self.assertTrue(result.approved);self.assertEqual(result.risk_amount,.0001);self.assertGreater(result.risk_pct,0)
        self.assertEqual(result.risk_amount,result.lots*(1/.01*.0001))
        self.assertAlmostEqual(result.risk_pct,result.risk_amount/10000*100,places=16)
        json.dumps(result.to_dict(),allow_nan=False)

    def test_small_positive_risk_survives_real_paper_ledger_and_portfolio_gate(self):
        from trade_ledger import TradeLedger
        from portfolio_risk import PortfolioRiskGuard
        result=self.plan(s=spec(volume_max=.01,trade_tick_value=.0001,trade_tick_value_loss=.0001))
        p=Pattern('small-risk',PatternType.CANDLE,Direction.BULLISH,90.,'M5',datetime.now(timezone.utc),100.,99.,102.)
        p._grade='A'
        ledger=TradeLedger(Path(self.temp.name)/'ledger.db')
        try:
            sid=ledger.record_signal('XAUUSD',p,result,{})
            tid=ledger.open_paper_trade(sid,'XAUUSD',p,result)
            self.assertIsNotNone(tid)
            row=ledger.db.execute('SELECT lots,risk_amount,risk_pct FROM trades WHERE id=?',(tid,)).fetchone()
            self.assertEqual(row['lots'],result.lots)
            self.assertEqual(row['risk_amount'],result.risk_amount)
            self.assertEqual(row['risk_pct'],result.risk_pct)
            self.assertGreater(row['risk_pct'],0)
            decision=PortfolioRiskGuard(ledger).evaluate(result)
            self.assertTrue(decision.allowed)
            self.assertGreater(decision.open_risk_pct,0)
            self.assertEqual(decision.open_risk_pct,result.risk_pct)
            self.assertTrue(ledger.close_trade(tid,'LOSS',99.5,-.5,'precision fixture'))
            decision=PortfolioRiskGuard(ledger).evaluate(result)
            self.assertLess(decision.weekly_pnl_pct,0)
            self.assertEqual(decision.weekly_pnl_pct,-.5*result.risk_pct)
        finally:ledger.close()

    def test_returned_risk_matches_returned_lots_for_buy_sell(self):
        for p in (pattern(),pattern(signal='SELL',stop_loss=101.,take_profit=98.)):
            result=self.plan(p,spread=.02)
            self.assertTrue(result.approved)
            executable=p.entry+.01 if p.signal=='BUY' else p.entry-.01
            expected=result.lots*abs(executable-p.stop_loss)/.01
            self.assertAlmostEqual(result.risk_amount,expected,places=12)
            self.assertAlmostEqual(result.risk_pct,expected/10000*100,places=12)

    def test_forged_rr_cannot_override_level_geometry(self):
        result=self.plan(pattern(take_profit=100.96,rr=20.))
        self.assertFalse(result.approved);self.assertLess(result.rr,1.);self.assertIn('R:R',result.reason)

    def test_real_pattern_rounded_rr_cannot_cross_minimum(self):
        p=Pattern('fixture',PatternType.CANDLE,Direction.BULLISH,90.,'M5',datetime.now(timezone.utc),100.,99.,101.96)
        p._grade='A';self.assertEqual(p.rr,2.)
        result=self.plan(p);self.assertFalse(result.approved);self.assertAlmostEqual(result.rr,1.96,places=12)

    def test_exact_two_rr_remains_eligible(self):
        result=self.plan();self.assertTrue(result.approved);self.assertEqual(result.rr,2.)

    def test_plan_rr_is_exact_structural_not_reported_or_execution_probability(self):
        result=self.plan(pattern(take_profit=102.34,rr=2.3))
        self.assertTrue(result.approved);self.assertAlmostEqual(result.rr,2.34,places=12)

    def test_boolean_trade_prices_equity_and_spread_are_rejected(self):
        for value in (True,False,np.bool_(True)):
            for name in ('entry','stop_loss','take_profit'):
                result=self.plan(pattern(**{name:value}));self.assertFalse(result.approved)
                json.dumps(result.to_dict(),allow_nan=False)
            self.assertFalse(self.plan(equity=value).approved);self.assertFalse(self.plan(spread=value).approved)

    def test_missing_text_and_nonfinite_levels_return_finite_rejected_plans(self):
        for value in (None,'100',{},float('nan'),float('inf')):
            result=self.plan(pattern(entry=value));self.assertFalse(result.approved)
            json.dumps(result.to_dict(),allow_nan=False)

    def test_nonpositive_trade_prices_cannot_pass_geometry(self):
        for p in (pattern(entry=1,stop_loss=-1,take_profit=5,rr=2),pattern(entry=1,stop_loss=0,take_profit=5,rr=4)):
            self.assertFalse(self.plan(p).approved)

    def test_wrong_symbol_spec_is_rejected(self):
        result=self.plan(s=spec(symbol='EURUSD'));self.assertFalse(result.approved);self.assertIn('symbol',result.reason)
        self.assertTrue(self.plan(s=spec(symbol='XAUUSD')).approved)

    def test_boolean_broker_fields_never_become_valid_numbers(self):
        for field in FLOAT_FIELDS+INTEGER_FIELDS:
            for value in (True,np.bool_(True)):
                with self.subTest(field=field,value=value):self.assertFalse(self.plan(s=spec(**{field:value})).approved)

    def test_fractional_stops_freeze_and_digits_are_rejected(self):
        for field in INTEGER_FIELDS:self.assertFalse(self.plan(s=spec(**{field:.5})).approved)

    def test_loss_tick_value_fallback_only_for_zero_or_absent(self):
        s=spec(trade_tick_value_loss=0.);self.assertTrue(self.plan(s=s).approved)
        del s['trade_tick_value_loss'];self.assertTrue(self.plan(s=s).approved)
        for invalid in (None,False,'1',-1,float('nan')):
            self.assertFalse(self.plan(s=spec(trade_tick_value_loss=invalid)).approved)

    def test_positive_stop_level_requires_actual_point_not_tick_fallback(self):
        s=spec(trade_stops_level=1,point=0.)
        self.assertFalse(self.plan(s=s).approved)
        del s['point'];self.assertFalse(self.plan(s=s).approved)

    def test_non_mapping_and_incomplete_spec_are_rejected_without_exception(self):
        for s in ('bad',[1],{'trade_tick_size':.01},{}):self.assertFalse(self.plan(s=s).approved)

    def test_nonfinite_derived_stop_risk_is_rejected_without_round_overflow(self):
        result=self.plan(s=spec(trade_tick_size=1e-308,trade_tick_value=1e308,trade_tick_value_loss=1e308))
        self.assertFalse(result.approved);json.dumps(result.to_dict(),allow_nan=False)

    def test_nonfinite_derived_minimum_distance_is_rejected(self):
        result=self.plan(s=spec(point=1e308,trade_stops_level=2))
        self.assertFalse(result.approved);self.assertIn('derived',result.reason)

    def test_underflow_risk_budget_is_rejected(self):
        result=self.plan(equity=5e-324);self.assertFalse(result.approved);self.assertIn('risk budget',result.reason)

    def test_boolean_numpy_risk_config_is_rejected(self):
        with self.assertRaises(ValueError):RiskManager(RiskConfig(risk_pct=np.bool_(True)),Path(self.temp.name)/'bool.json')

    def test_boolean_numpy_portfolio_risk_and_configuration_are_rejected(self):
        from trade_ledger import TradeLedger
        from portfolio_risk import PortfolioRiskGuard, PortfolioRiskConfig
        ledger=TradeLedger(Path(self.temp.name)/'bool_portfolio.db')
        try:
            self.assertFalse(PortfolioRiskGuard(ledger).evaluate(SimpleNamespace(approved=True,risk_pct=np.bool_(True))).allowed)
            with self.assertRaises(ValueError):PortfolioRiskGuard(ledger,PortfolioRiskConfig(max_open_risk_pct=np.bool_(True)))
        finally:ledger.close()

    def test_interrupted_anchor_write_restores_prior_in_memory_anchor(self):
        before=self.rm._day,self.rm._day_start_equity
        with patch.object(self.rm,'_save_state',side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):self.rm._update_day_anchor(10000.)
        self.assertEqual((self.rm._day,self.rm._day_start_equity),before)


class RoundingTests(unittest.TestCase):
    def test_below_grid_volume_is_not_promoted_by_absolute_epsilon(self):
        self.assertEqual(_round_down(.01-5e-13,.01),0.)

    def test_decimal_step_floor_is_exact_for_common_non_power_steps(self):
        self.assertEqual(_round_down(1.,.03),.99);self.assertEqual(_round_down(.9,.1),.9)

    def test_tiny_steps_and_full_finite_exponent_span(self):
        self.assertEqual(_round_down(1e-9,1e-9),1e-9)
        self.assertTrue(math.isfinite(_round_down(1e308,1e-308)))

    def test_invalid_rounding_inputs_are_explicitly_rejected(self):
        for value,step in ((True,.01),(.1,False),(-.1,.01),(.1,0),(.1,-1),(float('inf'),.01),(.1,float('nan'))):
            with self.assertRaises(ValueError):_round_down(value,step)


class NativeSpecAndSymbolTests(unittest.TestCase):
    def setUp(self):
        self.module,self.sdk=feed_module();self.feed=self.module.MT5Feed()
        self.feed.ensure_connected=Mock(return_value=True);self.feed.ensure_symbol=Mock(return_value=True)
        self.sdk.symbol_info=Mock(return_value=SimpleNamespace(**spec()))

    def test_native_spec_contains_resolved_symbol_and_preserves_precision(self):
        self.feed.symbol='XAUUSDm';self.sdk.symbol_info.return_value=SimpleNamespace(**spec(volume_step=1e-9,volume_min=1e-9))
        result=self.feed.get_symbol_spec();self.assertEqual(result['symbol'],'XAUUSDm');self.assertEqual(result['volume_step'],1e-9)
        json.dumps(result,allow_nan=False)

    def test_native_spec_rejects_bad_types_before_coercion(self):
        for field in FLOAT_FIELDS+INTEGER_FIELDS:
            with self.subTest(field=field),patch('builtins.print'):
                self.sdk.symbol_info.return_value=SimpleNamespace(**spec(**{field:True}))
                self.assertEqual(self.feed.get_symbol_spec(),{})

    def test_native_spec_missing_fields_return_unavailable(self):
        self.sdk.symbol_info.return_value=SimpleNamespace(trade_tick_size=.01)
        with patch('builtins.print'):self.assertEqual(self.feed.get_symbol_spec(),{})

    def test_native_spec_nan_negative_and_fractional_constraints_are_unavailable(self):
        for updates in ({'point':float('nan')},{'volume_step':-1},{'trade_stops_level':.9},{'digits':2.9}):
            self.sdk.symbol_info.return_value=SimpleNamespace(**spec(**updates))
            with patch('builtins.print'):self.assertEqual(self.feed.get_symbol_spec(),{})

    def test_native_spec_unavailable_does_not_fabricate_defaults(self):
        self.sdk.symbol_info.return_value=None;self.assertEqual(self.feed.get_symbol_spec(),{})

    def test_configured_non_gold_symbol_never_falls_back_to_gold(self):
        feed=self.module.MT5Feed('EURUSD')
        self.sdk.symbol_select.side_effect=lambda name,selected:name=='XAUUSD'
        self.sdk.symbol_info_tick.side_effect=lambda name:SimpleNamespace(bid=100.,ask=100.2,time=1700000000) if name=='XAUUSD' else None
        with patch.object(self.module.time,'sleep'):self.assertIsNone(feed._resolve_symbol())
        self.assertEqual({c.args[0] for c in self.sdk.symbol_info_tick.call_args_list},{'EURUSD'})

    def test_gold_alias_family_resolution_still_works(self):
        self.sdk.symbol_select.side_effect=lambda name,selected:name=='XAUUSDm'
        self.sdk.symbol_info_tick.side_effect=lambda name:SimpleNamespace(bid=100.,ask=100.2,time=1700000000) if name=='XAUUSDm' else None
        with patch.object(self.module.time,'sleep'):self.assertEqual(self.feed._resolve_symbol(),'XAUUSDm')

    def test_unknown_custom_gold_symbol_is_exact_only(self):
        feed=self.module.MT5Feed('XAUUSD.custom');self.sdk.symbol_select.return_value=False;self.sdk.symbol_info_tick.return_value=None
        self.assertIsNone(feed._resolve_symbol())
        self.assertEqual({c.args[0] for c in self.sdk.symbol_info_tick.call_args_list},{'XAUUSD.custom'})

    def test_valid_exact_non_gold_symbol_is_retained(self):
        feed=self.module.MT5Feed('EURUSD')
        with patch.object(self.module.time,'sleep'):self.assertEqual(feed._resolve_symbol(),'EURUSD')
        self.assertEqual(self.sdk.symbol_select.call_args.args[0],'EURUSD')

    def test_shared_normalizer_rejects_bad_numeric_text_and_nonfinite(self):
        for field in FLOAT_FIELDS+INTEGER_FIELDS:
            for value in ('1',None,float('inf'),float('nan'),-1):
                with self.subTest(field=field,value=value):
                    with self.assertRaises(ValueError):normalize_symbol_spec(spec(**{field:value}))

    def test_shared_normalizer_native_and_partial_inputs(self):
        normalized=normalize_symbol_spec(spec(),require_native_fields=True)
        self.assertEqual(normalized['digits'],2);self.assertIsInstance(normalized['digits'],int)
        minimal={k:spec()[k] for k in ('trade_tick_size','trade_tick_value','volume_min','volume_max','volume_step')}
        self.assertEqual(normalize_symbol_spec(minimal)['volume_step'],.01)
        with self.assertRaises(ValueError):normalize_symbol_spec(minimal,require_native_fields=True)
