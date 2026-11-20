"""Exact-operand arithmetic and fail-closed boundary controls; synthetic only."""
import math
import random
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
import numpy as np
from research_statistics import (finite_number, finite_mean, finite_sum, profit_factor,
                                 drawdown, finite_equity, stored_number)
from drift_monitor import DriftMonitor
from trade_ledger import TradeLedger
from demo_report import wilson_interval, bootstrap_mean_interval

UP = math.nextafter(100., math.inf)
TINY = math.ulp(0.)

def exact_mean(values):
    return float(sum(map(Fraction.from_float, values), Fraction()) / len(values))

def exact_factor(values):
    return float(sum((Fraction.from_float(x) for x in values if x > 0), Fraction()) /
                 -sum((Fraction.from_float(x) for x in values if x < 0), Fraction()))

def drift(values, **options):
    with tempfile.TemporaryDirectory() as tmp:
        ledger = TradeLedger(Path(tmp)/'ledger.db')
        try:
            with ledger.db:
                for i, value in enumerate(values):
                    ledger.db.execute('INSERT INTO signals(signal_id,created_utc,pattern) VALUES(?,?,?)',
                                      (str(i), '2026-01-01T00:00:00Z', 'x'))
                    ledger.db.execute('INSERT INTO trades(signal_id,status,side,symbol,pattern,opened_utc,closed_utc,pnl_r) VALUES(?,?,?,?,?,?,?,?)',
                                      (str(i),'WIN' if value > 0 else 'LOSS','BUY','XAUUSD','x',
                                       '2026-01-01T00:00:00Z','2026-01-01T01:00:00Z',value))
            return DriftMonitor(ledger, **options).evaluate('x',as_of=datetime(2026,2,1,tzinfo=timezone.utc))
        finally:
            ledger.close()

class ExactStatisticsTests(unittest.TestCase):
    def test_mean_adjacent_float_double_rounding(self):
        self.assertEqual(finite_mean([UP, UP, 100.]), exact_mean([UP, UP, 100.]))

    def test_mean_rounding_in_both_directions(self):
        for values in ([UP, UP, 100.,100.,UP,100.,UP],
                       [UP,UP,100.,UP,UP,100.,100.,100.,UP,100.]):
            with self.subTest(values=values):
                self.assertEqual(finite_mean(values),exact_mean(values))

    def test_mean_seeded_exact_rational_oracle(self):
        rng=random.Random(2576)
        for _ in range(150):
            values=[rng.choice([100.,UP,math.nextafter(100.,-math.inf),-100.,-UP]) for _ in range(rng.randrange(1,30))]
            with self.subTest(values=values):
                self.assertEqual(finite_mean(values),exact_mean(values))

    def test_mean_positive_underflow_refused(self):
        with self.assertRaises(ValueError): finite_mean([TINY,0.,0.])

    def test_mean_negative_underflow_refused(self):
        with self.assertRaises(ValueError): finite_mean([-TINY,0.,0.])

    def test_mean_cancellation_underflow_refused(self):
        with self.assertRaises(ValueError): finite_mean([1.,-1.,TINY])

    def test_mean_genuine_zero_preserved(self):
        self.assertEqual(finite_mean([1.,-1.,0.]),0.)

    def test_mean_representable_subnormal_preserved(self):
        self.assertEqual(finite_mean([TINY,TINY]),TINY)
        self.assertEqual(finite_mean([TINY,2*TINY]),2*TINY)

    def test_mean_overflowing_gross_sum_preserved(self):
        self.assertEqual(finite_mean([sys.float_info.max]*4),sys.float_info.max)
        self.assertEqual(finite_mean([1e308,1e-320,-1e308]),1e-320/3)

    def test_profit_factor_exact_gross_ratio(self):
        for values in ([100.,UP,100.,-100.,-100.],[UP,100.,100.,-UP,-UP],
                       [100.,100.,100.,-100.,-UP]):
            with self.subTest(values=values): self.assertEqual(profit_factor(values),exact_factor(values))

    def test_profit_factor_positive_underflow_refused(self):
        with self.assertRaises(ValueError): profit_factor([1e-308,-1e308])

    def test_profit_factor_nonrepresentable_overflow_refused(self):
        with self.assertRaises(ValueError): profit_factor([1e308,-TINY])

    def test_profit_factor_representable_subnormal(self):
        self.assertEqual(profit_factor([TINY,-1.]),TINY)

    def test_profit_factor_overflowing_gross_sums(self):
        self.assertEqual(profit_factor([1e308,1e308,1e308,-1e308,-1e308]),1.5)

    def test_profit_factor_seeded_exact_rational_oracle(self):
        rng=random.Random(2576)
        for _ in range(150):
            values=[rng.choice([100.,UP,math.nextafter(100.,-math.inf)]) for _ in range(rng.randrange(1,15))]
            values += [-rng.choice([100.,UP]) for _ in range(rng.randrange(1,15))]
            with self.subTest(values=values): self.assertEqual(profit_factor(values),exact_factor(values))

    def test_profit_factor_no_losses_and_loss_only(self):
        self.assertIsNone(profit_factor([]));self.assertIsNone(profit_factor([1.,0.]))
        self.assertEqual(profit_factor([-1.,0.]),0.)

    def test_real_scalar_numeric_adapters_preserved(self):
        for value in (3,3.,np.int64(3),np.float64(3),'3',Decimal('3'),Fraction(3,1)):
            with self.subTest(value=value): self.assertEqual(finite_number(value),3.)

    def test_array_scalars_rejected(self):
        for value in (np.array(3.),np.array([3.])):
            with self.subTest(value=repr(value)),self.assertRaises(ValueError): finite_number(value)

    def test_complex_scalars_rejected(self):
        for value in (complex(3),np.complex64(3),np.complex128(3)):
            with self.subTest(value=repr(value)),self.assertRaises(ValueError): finite_number(value)

    def test_temporal_scalars_rejected(self):
        for value in (datetime(2026,1,1),timedelta(seconds=3),np.datetime64('2026-01-01'),np.timedelta64(3,'s')):
            with self.subTest(value=repr(value)),self.assertRaises(ValueError): finite_number(value)

    def test_boolean_and_nonfinite_scalars_rejected(self):
        for value in (True,np.bool_(True),math.nan,math.inf,-math.inf,None):
            with self.subTest(value=repr(value)),self.assertRaises(ValueError): finite_number(value)

    def test_shared_consumers_refuse_complex_evidence(self):
        for fn in (finite_mean,finite_sum,profit_factor,drawdown,finite_equity):
            with self.subTest(fn=fn.__name__),self.assertRaises(ValueError): fn([np.complex128(3)])

    def test_native_stored_evidence_remains_strict(self):
        for value in ('3',Decimal('3'),np.int64(3),True):
            with self.subTest(value=repr(value)),self.assertRaises(ValueError): stored_number(value)

    def test_wilson_refuses_complex_and_array_z(self):
        for z in (np.complex128(2),np.array(2.)):
            with self.subTest(z=repr(z)),self.assertRaises(ValueError): wilson_interval(3,5,z=z)

    def test_bootstrap_does_not_invent_zero_mean(self):
        with self.assertRaises(ValueError): bootstrap_mean_interval([TINY,0.,0.],samples=100,seed=1,digits=None)

class DriftBoundaryTests(unittest.TestCase):
    def test_minimum_requires_genuine_integer(self):
        for value in (True,np.bool_(True),1.,'1',np.array(1)):
            with self.subTest(value=repr(value)),self.assertRaises(ValueError): DriftMonitor(None,min_trades=value)

    def test_all_count_fields_accept_numpy_integer(self):
        result=DriftMonitor(None,min_trades=np.int64(1),recent_trades=np.int64(2),baseline_trades=np.int64(3))
        self.assertEqual((result.min_trades,result.recent_trades,result.baseline_trades),(1,2,3))

    def test_thresholds_refuse_nonreal_scalars(self):
        for field in ('min_expectancy_r','min_win_rate'):
            for value in (np.bool_(True),np.complex128(3),np.array(3.)):
                with self.subTest(field=field,value=repr(value)),self.assertRaises(ValueError): DriftMonitor(None,**{field:value})

    def test_recent_underflow_quarantined(self):
        result=drift([TINY,-1.,1.],min_trades=3,recent_trades=3,min_expectancy_r=0,min_win_rate=0)
        self.assertTrue(result.quarantined);self.assertIsNone(result.expectancy_r)
        self.assertIn('statistics',result.reason.lower());self.assertEqual(result.total_sample_size,3)

    def test_baseline_underflow_quarantined(self):
        result=drift([TINY,-1.,1.,1.],min_trades=1,recent_trades=1,min_expectancy_r=0,min_win_rate=0)
        self.assertTrue(result.quarantined);self.assertIsNone(result.baseline_expectancy_r)
        self.assertIn('statistics',result.reason.lower());self.assertEqual(result.total_sample_size,4)

    def test_threshold_uses_correctly_rounded_mean(self):
        result=drift([UP,UP,100.],min_trades=3,recent_trades=3,min_expectancy_r=UP,min_win_rate=0)
        self.assertEqual(result.expectancy_r,UP);self.assertFalse(result.quarantined)

    def test_exact_zero_still_healthy_when_permitted(self):
        result=drift([1.,-1.],min_trades=2,recent_trades=2,min_expectancy_r=0,min_win_rate=0)
        self.assertEqual(result.expectancy_r,0.);self.assertFalse(result.quarantined)

    def test_threshold_adapters_preserved(self):
        result=DriftMonitor(None,min_expectancy_r=Decimal('0.1'),min_win_rate='25')
        self.assertEqual(result.min_expectancy,.1);self.assertEqual(result.min_win_rate,25.)

    def test_comparison_overflow_stays_quarantined(self):
        result=drift([-1e308,1e308],min_trades=1,recent_trades=1)
        self.assertTrue(result.quarantined)

class ConsumerFailClosedTests(unittest.TestCase):
    def report(self, values):
        import csv, json
        from audit_log import AuditLogger
        from demo_report import build_report
        with tempfile.TemporaryDirectory() as tmp:
            audit=Path(tmp)/'audit.jsonl';outcomes=Path(tmp)/'outcomes.csv'
            logger=AuditLogger(audit)
            for _ in values:
                logger.write('signal_decision',{'trade_plan':{'approved':True},'grade':'A','side':'BUY',
                                               'filter_context':{'regime':{'name':'A'}}})
            events=[json.loads(line) for line in audit.read_text().splitlines()]
            with outcomes.open('w',newline='') as handle:
                writer=csv.writer(handle);writer.writerow(['event_hash','pnl_r'])
                writer.writerows((event['event_hash'],value) for event,value in zip(events,values))
            return build_report(audit,outcomes,min_outcomes=len(values),max_regime_concentration=1)

    def test_report_mean_underflow_not_ready(self):
        result=self.report([TINY,0.,0.])
        self.assertFalse(result['numerical_statistics_valid'])
        self.assertEqual(result['acceptance_status'],'NOT_READY')
        self.assertIsNone(result['overall']['expectancy_r'])

    def test_report_factor_underflow_not_ready(self):
        result=self.report([1e-308,-1e308])
        self.assertFalse(result['numerical_statistics_valid'])
        self.assertEqual(result['acceptance_status'],'NOT_READY')
        self.assertIsNone(result['overall']['profit_factor'])

    def test_backtest_mean_underflow_refused(self):
        from event_backtester import summarize
        from types import SimpleNamespace
        with self.assertRaises(ValueError):
            summarize([SimpleNamespace(pnl_r=x,exit_reason='TIME') for x in [TINY,0.,0.]])

    def test_backtest_factor_underflow_refused(self):
        from event_backtester import summarize
        from types import SimpleNamespace
        with self.assertRaises(ValueError):
            summarize([SimpleNamespace(pnl_r=x,exit_reason='TIME') for x in [1e-308,-1e308]])

if __name__=='__main__': unittest.main()
