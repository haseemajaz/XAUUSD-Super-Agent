"""Replay admission, snapshot ownership, gap chronology and lifecycle controls."""
import unittest
import json
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
import numpy as np
import pandas as pd
from event_backtester import BacktestConfig, EventBacktester
from signal_lifecycle import evaluate_signal
from tick_replay import replay_trade

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def pattern(side='BUY',**kw):
    values=dict(signal=side,entry=100.,stop_loss=99. if side=='BUY' else 101.,take_profit=102. if side=='BUY' else 98.,confidence=80.,name='audit')
    values.update(kw);return SimpleNamespace(**values)
def frame(rows=None):
    rows=rows or [(100.,100.5,99.5,100.)]*4
    return pd.DataFrame(rows,columns=['Open','High','Low','Close'],index=pd.date_range(NOW,periods=len(rows),freq='min'))
def engine(**kw):
    cfg=dict(warmup_bars=1,max_hold_bars=1,spread=0.,slippage=0.);cfg.update(kw)
    return EventBacktester(BacktestConfig(**cfg))
def life(**kw):
    v=dict(direction='BULLISH',entry=100.,stop_loss=99.,take_profit=102.,market_price=100.,timeframe='M1',signal_time=NOW,as_of=NOW);v.update(kw);return evaluate_signal(**v)

class ReplayAdmission(unittest.TestCase):
    def test_wrong_side_buy_not_rebased_into_trade(self):self.assertEqual(engine().run(frame(),lambda h:[pattern(stop_loss=101.,take_profit=99.)]),[])
    def test_wrong_side_sell_not_rebased_into_trade(self):self.assertEqual(engine().run(frame(),lambda h:[pattern('SELL',stop_loss=99.,take_profit=101.)]),[])
    def test_nonfinite_confidence_not_selected(self):
        for v in [float('nan'),float('inf'),-1,101,True,np.bool_(True),np.complex128(80),np.array([80.])]:
            with self.subTest(value=repr(v)):self.assertIsNone(engine()._select([pattern(confidence=v)])[0])
    def test_invalid_price_scalars_not_selected(self):
        for v in [True,np.bool_(True),np.complex128(100),np.array([100.]),float('nan'),float('inf'),0.,-1.]:
            with self.subTest(value=repr(v)):self.assertIsNone(engine()._select([pattern(entry=v)])[0])
    def test_invalid_candidate_does_not_hide_valid_runner_up(self):
        good=pattern(confidence=75.,name='good');selected=engine()._select([pattern(confidence=99.,stop_loss=101.),good])[0];self.assertEqual(selected.name,'good')
    def test_invalid_candidate_never_reaches_calibrator(self):
        class Calibrator:
            def predict(self,value):raise AssertionError('invalid candidate reached calibration')
        self.assertIsNone(EventBacktester(BacktestConfig(),Calibrator())._select([pattern(stop_loss=101.)])[0])
    def test_unrepresentable_rr_rejected(self):self.assertIsNone(engine()._select([pattern(entry=1e-300,stop_loss=5e-301,take_profit=1e308)])[0])
    def test_numeric_text_candidate_normalized_without_mutation(self):
        p=pattern(entry='100',stop_loss=Decimal('99'),take_profit='102',confidence='80');selected=engine()._select([p])[0]
        self.assertIsNotNone(selected);self.assertIs(type(selected.entry),float);self.assertEqual(p.entry,'100');self.assertIsNot(p,selected)
    def test_frozen_dataclass_candidate_control(self):
        from dataclasses import dataclass
        @dataclass(frozen=True)
        class Candidate:
            signal: str='BUY'
            entry: float=100.
            stop_loss: float=99.
            take_profit: float=102.
            confidence: float=80.
            name: str='frozen'
        p=Candidate();selected=engine()._select([p])[0];self.assertIsNotNone(selected);self.assertEqual(selected.entry,100.);self.assertIsNot(selected,p)
    def test_namedtuple_candidate_control(self):
        from collections import namedtuple
        Candidate=namedtuple('Candidate','signal entry stop_loss take_profit confidence name')
        p=Candidate('BUY',100.,99.,102.,80.,'tuple');selected=engine()._select([p])[0];self.assertIsNotNone(selected);self.assertEqual(selected.entry,100.);self.assertIsNot(selected,p)
    def test_watch_ignored(self):self.assertIsNone(engine()._select([pattern('WATCH')])[0])
    def test_valid_buy_and_sell_controls(self):
        for side in ['BUY','SELL']:
            with self.subTest(side=side):self.assertEqual(engine()._select([pattern(side)])[0].signal,side)
    def test_callback_cannot_mutate_future_execution_through_caller(self):
        f=frame();expected=engine().run(f,lambda h:[pattern()],signal_end=0)[0]
        def callback(h):
            f.loc[f.index[1],['Open','High','Low','Close']]=[110,111,109,110]
            return [pattern()]
        actual=engine().run(f,callback,signal_end=0)[0];self.assertEqual(actual.to_dict(),expected.to_dict());self.assertEqual(f.Open.iloc[1],110)
    def test_callback_history_mutation_not_retained_next_decision(self):
        seen=[]
        def callback(h):
            seen.append(float(h.Close.iloc[0]));h.loc[h.index[0],'Close']=99.;return []
        f=frame();engine().run(f,callback);self.assertEqual(seen,[100.]*3);self.assertEqual(f.Close.iloc[0],100.)
    def test_ohlc_bool_rejected_before_callback(self):
        f=frame().astype(object);f.loc[:,'Open']=True
        with self.assertRaises(ValueError):engine().run(f,lambda h:self.fail('callback invoked'))
    def test_ohlc_complex_rejected_before_callback(self):
        f=frame().astype(object);f.loc[:,'Open']=np.complex128(100)
        with self.assertRaises(ValueError):engine().run(f,lambda h:self.fail('callback invoked'))
    def test_duplicate_columns_rejected(self):
        f=frame();f=pd.concat([f,f[['Close']]],axis=1)
        with self.assertRaises(ValueError):engine().run(f,lambda h:[])
    def test_ohlc_numeric_text_normalized_for_callback(self):
        f=frame().astype(str);seen=[]
        engine().run(f,lambda h:seen.append(type(h.Close.iloc[-1])) or [])
        self.assertTrue(seen);self.assertTrue(all(issubclass(t,float) for t in seen));self.assertIs(type(f.Close.iloc[0]),str)
    def test_numeric_config_adapters_normalized(self):
        e=engine(spread='0.2',slippage=Decimal('0.1'),min_confidence='72',lot_size='0.01',contract_size='100')
        self.assertEqual(e.run(frame(),lambda h:[pattern()],signal_end=0)[0].entry,100.2)
    def test_integral_float_config_rejected_consistently(self):
        with self.assertRaises(ValueError):engine(warmup_bars=1.)
    def test_boolean_config_numbers_rejected(self):
        for key in ['spread','slippage','lot_size','contract_size','min_confidence','min_calibrated_probability','commission_per_lot_per_side']:
            with self.subTest(key=key),self.assertRaises(ValueError):engine(**{key:True})
    def test_nonboolean_flags_rejected(self):
        for key in ['allow_overlap','conservative_same_bar','censor_incomplete_horizon']:
            with self.subTest(key=key),self.assertRaises(ValueError):engine(**{key:'false'})
    def test_invalid_selection_mode_rejected_without_candidates(self):
        with self.assertRaises(ValueError):engine(selection_metric='typo').run(frame(),lambda h:[])
    def test_invalid_calibration_mode_rejected_without_candidates(self):
        with self.assertRaises(ValueError):engine(calibration_probability_mode='typo').run(frame(),lambda h:[])
    def test_fractional_or_boolean_decision_bounds_rejected(self):
        for key in ['signal_start','signal_end']:
            for v in [True,1.5]:
                with self.subTest(key=key,value=v),self.assertRaises(ValueError):engine().run(frame(),lambda h:[],**{key:v})
    def test_gap_buy_does_not_count_later_high_low(self):
        f=frame([(100,100.5,99.5,100),(100,100.5,99.5,100),(98,150,1,100),(100,101,99,100)])
        t=engine(max_hold_bars=3).run(f,lambda h:[pattern()],signal_end=0)[0]
        self.assertEqual(t.exit_reason,'STOP_GAP');self.assertEqual(t.mae_r,2.);self.assertEqual(t.mfe_r,.5)
    def test_gap_sell_does_not_count_later_high_low(self):
        f=frame([(100,100.5,99.5,100),(100,100.5,99.5,100),(102,150,1,100),(100,101,99,100)])
        t=engine(max_hold_bars=3).run(f,lambda h:[pattern('SELL')],signal_end=0)[0]
        self.assertEqual(t.exit_reason,'STOP_GAP');self.assertEqual(t.mae_r,2.);self.assertEqual(t.mfe_r,.5)
    def test_gap_target_buy_counts_open_not_post_exit_extremes(self):
        f=frame([(100,100.5,99.5,100),(100,100.5,99.5,100),(103,150,1,100),(100,101,99,100)])
        t=engine(max_hold_bars=3).run(f,lambda h:[pattern()],signal_end=0)[0]
        self.assertEqual(t.exit_reason,'TARGET_GAP');self.assertEqual(t.mae_r,.5);self.assertEqual(t.mfe_r,3.)
    def test_gap_target_sell_counts_open_not_post_exit_extremes(self):
        f=frame([(100,100.5,99.5,100),(100,100.5,99.5,100),(97,150,1,100),(100,101,99,100)])
        t=engine(max_hold_bars=3).run(f,lambda h:[pattern('SELL')],signal_end=0)[0]
        self.assertEqual(t.exit_reason,'TARGET_GAP');self.assertEqual(t.mae_r,.5);self.assertEqual(t.mfe_r,3.)
    def test_non_gap_bar_extrema_policy_retained(self):
        t=engine().run(frame(),lambda h:[pattern()],signal_end=0)[0];self.assertEqual(t.mae_r,.5);self.assertEqual(t.mfe_r,.5)

class LifecycleScalars(unittest.TestCase):
    def test_boolean_prices_invalid(self):self.assertEqual(life(entry=True,stop_loss=.5,take_profit=2,market_price=1)['status'],'INVALID')
    def test_complex_and_array_prices_invalid(self):
        for v in [np.complex128(100),np.array(100.)]:
            with self.subTest(value=repr(v)):self.assertEqual(life(entry=v)['status'],'INVALID')
    def test_boolean_thresholds_invalid(self):
        for key in ['min_live_rr','max_adverse_r']:
            with self.subTest(key=key):self.assertEqual(life(**{key:True})['status'],'INVALID')
    def test_unhashable_timeframe_returns_invalid(self):self.assertEqual(life(timeframe=[])['status'],'INVALID')
    def test_unrepresentable_live_rr_not_published(self):
        result=life(entry=1e-300,stop_loss=5e-301,take_profit=1e308,market_price=1e-300)
        self.assertFalse(result['accepted']);self.assertEqual(result['status'],'INVALID');json.dumps(result,allow_nan=False)
    def test_nat_timestamp_returns_invalid(self):self.assertEqual(life(signal_time=pd.NaT)['status'],'INVALID')
    def test_numeric_text_and_decimal_controls(self):self.assertTrue(life(entry='100',min_live_rr='1.25',max_adverse_r=Decimal('.5'))['accepted'])
    def test_non_directional_context_unchanged(self):self.assertEqual(life(direction='NEUTRAL',entry=None)['status'],'CONTEXT')
    def test_current_buy_and_sell_controls(self):
        self.assertTrue(life()['accepted']);self.assertTrue(life(direction='BEARISH',stop_loss=101,take_profit=98)['accepted'])

class TickScalarPeers(unittest.TestCase):
    def ticks(self):return pd.DataFrame({'bid':[100.,101.],'ask':[100.1,101.1]},index=pd.date_range(NOW,periods=2,freq='s'))
    def test_complex_and_array_levels_rejected(self):
        for key in ['stop_loss','take_profit','slippage_per_side']:
            for v in [np.complex128(99 if key=='stop_loss' else 102 if key=='take_profit' else 0),np.array(99 if key=='stop_loss' else 102 if key=='take_profit' else 0.)]:
                kw=dict(stop_loss=99.,take_profit=102.,slippage_per_side=0.);kw[key]=v
                with self.subTest(key=key,value=repr(v)),self.assertRaises(ValueError):replay_trade(self.ticks(),side='BUY',entry_not_before=NOW,**kw)
    def test_tick_numeric_adapter_control(self):
        result=replay_trade(self.ticks(),side='BUY',entry_not_before=NOW,stop_loss='99',take_profit=Decimal('102'),slippage_per_side='0');self.assertEqual(result.entry_price,100.1)


class CheckerScalarPeers(unittest.TestCase):
    class EmptyLedger:
        def __init__(self):self.reads=0
        def open_trades(self):self.reads+=1;return []
    def test_checker_complex_quote_rejected_before_ledger_access(self):
        from trade_checker import TradeChecker
        for key in ['bid','ask']:
            ledger=self.EmptyLedger();quote={'bid':100.,'ask':100.1};quote[key]=np.complex128(quote[key])
            with self.subTest(key=key),self.assertRaises(ValueError):TradeChecker(ledger).check_tick(quote,checked_at=NOW)
            self.assertEqual(ledger.reads,0)
    def test_checker_zero_dimensional_quote_rejected_before_ledger_access(self):
        from trade_checker import TradeChecker
        ledger=self.EmptyLedger()
        with self.assertRaises(ValueError):TradeChecker(ledger).check_tick({'bid':np.array(100.),'ask':100.1},checked_at=NOW)
        self.assertEqual(ledger.reads,0)
    def test_checker_boolean_configuration_rejected(self):
        from trade_checker import TradeChecker
        for key in ['expiry_hours','max_tick_age_seconds']:
            with self.subTest(key=key),self.assertRaises(ValueError):TradeChecker(self.EmptyLedger(),**{key:True})
    def test_checker_complex_configuration_rejected(self):
        from trade_checker import TradeChecker
        with self.assertRaises(ValueError):TradeChecker(self.EmptyLedger(),expiry_hours=np.complex128(24.))
    def test_checker_numeric_adapters_control(self):
        from trade_checker import TradeChecker
        ledger=self.EmptyLedger();checker=TradeChecker(ledger,expiry_hours='24',max_tick_age_seconds=Decimal('30'))
        self.assertEqual(checker.check_tick({'bid':'100','ask':Decimal('100.1')},checked_at=NOW),[]);self.assertEqual(ledger.reads,1)
    def test_checker_huge_integer_invalid_as_value_error(self):
        from trade_checker import TradeChecker
        with self.assertRaises(ValueError):TradeChecker(self.EmptyLedger()).check_tick({'bid':10**1000,'ask':10**1000},checked_at=NOW)

class ReplayEvidencePrecision(unittest.TestCase):
    def run_one(self,scale=1.,**config):
        f=frame([(100,100.5,99.5,100),(100,102,99.5,101),(100,101,99,100)])*scale
        p=pattern(entry=100*scale,stop_loss=99*scale,take_profit=102*scale)
        return engine(**config).run(f,lambda h:[p],signal_end=0)[0]
    def test_tiny_positive_prices_not_rounded_to_zero(self):
        t=self.run_one(1e-15);self.assertGreater(t.stop_loss,0);self.assertLess(t.stop_loss,t.entry);self.assertLess(t.entry,t.take_profit);self.assertEqual(t.exit_price,t.take_profit)
    def test_adjacent_float_plan_not_collapsed(self):
        entry=100.;stop=np.nextafter(entry,0.);target=np.nextafter(entry,float('inf'))
        f=frame([(entry,entry,entry,entry)]*3);t=engine().run(f,lambda h:[pattern(entry=entry,stop_loss=stop,take_profit=target)],signal_end=0)[0]
        self.assertLess(t.stop_loss,t.entry);self.assertLess(t.entry,t.take_profit)
    def test_small_nonzero_cash_not_rounded_to_flat(self):
        t=self.run_one(1e-12);self.assertGreater(t.pnl_cash,0);self.assertAlmostEqual(t.pnl_r,2.)
    def test_cash_intermediate_overflow_recovers_finite_result(self):
        t=self.run_one(1e100,contract_size=1e300,lot_size=1e-300);self.assertTrue(np.isfinite(t.pnl_cash));self.assertAlmostEqual(t.pnl_r,2.)
    def test_risk_cash_underflow_does_not_erase_r(self):
        t=self.run_one(1e-100,contract_size=1e-200,lot_size=1e-20);self.assertTrue(np.isfinite(t.pnl_r));self.assertAlmostEqual(t.pnl_r,2.)
    def test_unrepresentable_cash_fails_closed(self):
        with self.assertRaises(ValueError):self.run_one(1e100,contract_size=1e300,lot_size=1.)
    def test_unrepresentable_nonzero_r_underflow_fails_closed(self):
        f=frame([(1e-308,1e-308,1e-308,1e-308),(1e-308,1e-308,5e-309,5e-309),(1e-308,1e-308,1e-308,1e-308)])
        p=pattern('SELL',entry=1e-308,stop_loss=1e308,take_profit=5e-309)
        with self.assertRaises(ValueError):engine().run(f,lambda h:[p],signal_end=0)
    def test_unrepresentable_nonzero_cash_underflow_fails_closed(self):
        with self.assertRaises(ValueError):self.run_one(1e-100,contract_size=1e-200,lot_size=1e-100)
    def test_boolean_and_complex_spread_column_rejected(self):
        for value in [True,np.complex128(.1),np.array(.1)]:
            f=frame();f['Spread']=pd.Series([value]*len(f),index=f.index,dtype=object)
            with self.subTest(value=repr(value)),self.assertRaises(ValueError):engine(spread_column='Spread').run(f,lambda h:[pattern()],signal_end=0)
    def test_invalid_executable_exit_price_fails_closed(self):
        f=frame([(100,100.5,99.5,100),(100,100.5,99.5,100),(98,98.5,97.5,98)]);f['Spread']=[0.,0.,1000.]
        with self.assertRaises(ValueError):engine(spread_column='Spread',entry_level_mode='structural',max_hold_bars=2)._simulate_trade(f,0,pattern(),None,None,None,0)

if __name__=='__main__':unittest.main()

