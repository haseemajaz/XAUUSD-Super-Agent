"""Synthetic reporting boundary regressions; no broker performance claims."""
import contextlib
import csv
import hashlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np

from audit_log import AuditLogger
from demo_report import build_report, bootstrap_mean_interval, wilson_interval, max_drawdown_r, positive_concentration, main
from event_backtester import summarize
from research_statistics import finite_sum, finite_mean, drawdown, profit_factor

class FiniteStatisticsTests(unittest.TestCase):
    def test_mean_extreme_finite(self):
        self.assertEqual(finite_mean([sys.float_info.max]*3),sys.float_info.max)

    def test_mean_tiny_finite(self):
        self.assertEqual(finite_mean([5e-324]*4),5e-324)

    def test_mean_preserves_representable_tiny_cancellation(self):
        self.assertEqual(finite_mean([1e308,1e-320,-1e308]),1e-320/3)

    def test_sum_cancellation_across_overflow(self):
        self.assertEqual(finite_sum([1e308,1e308,-1e308]),1e308)

    def test_sum_overflow_refused(self):
        with self.assertRaises(ValueError): finite_sum([1e308,1e308])

    def test_compensated_sum_cancellation(self):
        self.assertEqual(finite_sum([1e16,1,-1e16]),1)

    def test_drawdown_with_unrepresentable_equity_peak(self):
        self.assertEqual(drawdown([1e308,1e308,-1e308]),1e308)

    def test_unrepresentable_drawdown_refused(self):
        with self.assertRaises(ValueError): drawdown([-1e308,-1e308])

    def test_profit_factor_gross_sum_overflow_avoided(self):
        self.assertEqual(profit_factor([1e308,1e308,-1e308]),2)

    def test_profit_factor_undefined_preserved(self):
        self.assertIsNone(profit_factor([1,0]))
        self.assertEqual(profit_factor([-1,0]),0)

    def test_profit_factor_unrepresentable_refused(self):
        with self.assertRaises(ValueError): profit_factor([1e308,-5e-324])

    def test_invalid_numeric_inputs_refused(self):
        for value in (True,np.bool_(False),math.nan,math.inf,None):
            with self.subTest(value=value), self.assertRaises(ValueError): finite_mean([value])

    def test_numeric_text_normalized(self):
        self.assertEqual(finite_sum(['1','-0.5']),.5)
        self.assertEqual(finite_mean(['1','3']),2)

    def test_empty_mean_refused(self):
        with self.assertRaises(ValueError): finite_mean([])
        self.assertEqual(finite_sum([]),0)
        self.assertEqual(drawdown([]),0)

class StatisticalHelperTests(unittest.TestCase):
    def test_bootstrap_large_finite(self):
        self.assertEqual(bootstrap_mean_interval([1e308]*3,samples=10),[1e308,1e308])

    def test_bootstrap_numeric_text(self):
        self.assertEqual(bootstrap_mean_interval(['2','2'],samples=10),[2,2])

    def test_bootstrap_unrounded_positive(self):
        self.assertEqual(bootstrap_mean_interval([1e-5]*3,samples=10),[0,0])
        self.assertEqual(bootstrap_mean_interval([1e-5]*3,samples=10,digits=None),[1e-5,1e-5])

    def test_bootstrap_reproducible(self):
        values=[-1,2,3,4]
        self.assertEqual(bootstrap_mean_interval(values,seed=-7,samples=100),bootstrap_mean_interval(values,seed=-7,samples=100))

    def test_empty_bootstrap_validates_configuration(self):
        for kwargs in ({'samples':1},{'samples':True},{'samples':2.0},{'seed':True},{'seed':'7'}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError): bootstrap_mean_interval([],**kwargs)

    def test_bootstrap_invalid_outcomes_refused(self):
        for value in (True,math.inf,math.nan):
            with self.subTest(value=value), self.assertRaises(ValueError): bootstrap_mean_interval([value],samples=10)

    def test_wilson_requires_integer_counts(self):
        for wins,total in ((True,1),(1,True),(.5,1),(1,1.5),(-1,1),(2,1)):
            with self.subTest(wins=wins,total=total), self.assertRaises(ValueError): wilson_interval(wins,total)

    def test_wilson_rejects_bad_z(self):
        for z in (True,math.nan,math.inf,1e308,0):
            with self.subTest(z=z), self.assertRaises(ValueError): wilson_interval(1,2,z=z)

    def test_wilson_zero_and_numeric_text_z(self):
        self.assertEqual(wilson_interval(0,0),[None,None])
        self.assertEqual(wilson_interval(1,2,z='1.96'),wilson_interval(1,2,z=1.96))

    def test_wilson_unrepresentable_count_refused(self):
        with self.assertRaises(ValueError): wilson_interval(1,10**400)

    def test_drawdown_unrounded_threshold(self):
        self.assertEqual(max_drawdown_r([-1.00004,2]),1)
        self.assertGreater(max_drawdown_r([-1.00004,2],digits=None),1)

    def test_concentration_unrounded_threshold(self):
        groups={'A':[.80004],'B':[.19996]}
        self.assertEqual(positive_concentration(groups),.8)
        self.assertGreater(positive_concentration(groups,digits=None),.8)

    def test_large_concentration_denominator_no_overflow(self):
        self.assertAlmostEqual(positive_concentration({'A':[1e308],'B':[1e308],'C':[1e308]},digits=None),1/3)

class BacktestSummaryTests(unittest.TestCase):
    def records(self,values,reason='TARGET'):
        return [SimpleNamespace(pnl_r=value,exit_reason=reason) for value in values]

    def test_nonfinite_not_silently_excluded(self):
        for value in (math.nan,math.inf,True):
            with self.subTest(value=value), self.assertRaises(ValueError): summarize(self.records([1,value]))

    def test_missing_resolved_outcome_refused(self):
        with self.assertRaises(ValueError): summarize(self.records([None]))

    def test_censored_numeric_outcome_refused(self):
        with self.assertRaises(ValueError): summarize(self.records([1],reason='DATA_END'))

    def test_valid_censored_outcome_preserved(self):
        result=summarize(self.records([None],reason='DATA_END')+self.records([1]))
        self.assertEqual(result['trades'],1);self.assertEqual(result['censored'],1)
        self.assertEqual(result['win_rate'],100)

    def test_finite_cancelling_summary(self):
        result=summarize(self.records([1e308,1e308,-1e308]))
        self.assertEqual(result['profit_factor'],2);self.assertEqual(result['total_r'],1e308)
        json.dumps(result,allow_nan=False)

    def test_unrepresentable_summary_refused(self):
        with self.assertRaises(ValueError): summarize(self.records([1e308,1e308]))

class ReportGateTests(unittest.TestCase):
    def files(self,tmp,values,regimes=None,payload=None):
        audit=Path(tmp)/'audit.jsonl';out=Path(tmp)/'outcomes.csv';logger=AuditLogger(audit)
        regimes=regimes or ['A']*len(values)
        for regime in regimes:
            row={'trade_plan':{'approved':True},'grade':'A','side':'BUY','filter_context':{'regime':{'name':regime}}}
            if payload:row.update(payload)
            logger.write('signal_decision',row)
        events=[json.loads(line) for line in audit.read_text().splitlines()]
        with out.open('w',newline='') as handle:
            writer=csv.writer(handle);writer.writerow(['event_hash','pnl_r'])
            writer.writerows((row['event_hash'],value) for row,value in zip(events,values))
        return audit,out

    def report(self,values,regimes=None,**kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            audit,out=self.files(tmp,values,regimes)
            settings=dict(min_outcomes=len(values),max_regime_concentration=1);settings.update(kwargs)
            return build_report(audit,out,**settings)

    def test_drawdown_does_not_round_into_pass(self):
        result=self.report([-1.00004,2,2,2],max_drawdown=1)
        self.assertFalse(result['acceptance_gates']['maximum_drawdown']['pass'])
        self.assertGreater(result['acceptance_gates']['maximum_drawdown']['actual'],1)
        self.assertEqual(result['overall']['max_drawdown_r'],1)

    def test_tiny_positive_expectancy_does_not_round_into_failure(self):
        result=self.report([1e-5]*4)
        self.assertEqual(result['acceptance_status'],'PASS')
        self.assertEqual(result['overall']['expectancy_r'],0)
        self.assertGreater(result['acceptance_gates']['positive_expectancy']['actual'],0)
        self.assertTrue(result['acceptance_uses_unrounded_metrics'])

    def test_concentration_does_not_round_into_pass(self):
        result=self.report([.80004,.19996],['A','B'],max_regime_concentration=.8)
        self.assertFalse(result['acceptance_gates']['regime_concentration']['pass'])
        self.assertEqual(result['regime_positive_r_concentration'],.8)

    def test_exact_inclusive_drawdown_limit(self):
        result=self.report([-1,2],max_drawdown=1)
        self.assertTrue(result['acceptance_gates']['maximum_drawdown']['pass'])

    def test_numeric_text_limits_normalized(self):
        result=self.report([1,1],max_drawdown='1',max_regime_concentration='1')
        self.assertEqual(result['acceptance_gates']['maximum_drawdown']['limit'],1)
        self.assertEqual(result['acceptance_status'],'PASS')

    def test_invalid_configuration_rejected_before_read(self):
        cases=({'max_drawdown':True},{'max_drawdown':math.nan},{'max_drawdown':-1},
               {'max_regime_concentration':True},{'max_regime_concentration':1.1},
               {'min_outcomes':True},{'min_outcomes':1.0},{'bootstrap_seed':True},{'bootstrap_seed':'7'})
        with patch('demo_report.load_jsonl') as read:
            for kwargs in cases:
                with self.subTest(kwargs=kwargs), self.assertRaises(ValueError): build_report('unused','unused',**kwargs)
            read.assert_not_called()

    def test_unrepresentable_report_fails_closed_and_serializes(self):
        result=self.report([1e308,1e308])
        self.assertEqual(result['acceptance_status'],'NOT_READY')
        self.assertFalse(result['numerical_statistics_valid'])
        self.assertIsNone(result['overall']['total_r'])
        self.assertTrue(result['data_errors']);json.dumps(result,allow_nan=False)

    def test_finite_intermediate_overflow_report_serializes(self):
        result=self.report([1e308,1e308,-1e308])
        self.assertTrue(result['numerical_statistics_valid'])
        self.assertEqual(result['overall']['profit_factor'],2)
        json.dumps(result,allow_nan=False)

    def test_malformed_hash_valid_metadata_does_not_crash(self):
        for payload in ({'grade':['A']},{'side':{'BUY':True}},{'grade':''}):
            with self.subTest(payload=payload), tempfile.TemporaryDirectory() as tmp:
                audit,out=self.files(tmp,[1],payload=payload)
                self.assertTrue(AuditLogger.verify(audit)['valid'])
                result=build_report(audit,out,min_outcomes=1)
                self.assertEqual(result['acceptance_status'],'NOT_READY');self.assertTrue(result['data_errors'])
                json.dumps(result,allow_nan=False)

    def test_missing_unknown_blank_rule_version_not_frozen(self):
        for rule in (None,'UNKNOWN',''):
            with self.subTest(rule=rule), tempfile.TemporaryDirectory() as tmp:
                audit,out=self.files(tmp,[1]);record=json.loads(audit.read_text());record.pop('event_hash')
                if rule is None: record.pop('rule_version')
                else: record['rule_version']=rule
                record['event_hash']=hashlib.sha256(json.dumps(record,sort_keys=True,default=str,allow_nan=False).encode()).hexdigest()
                audit.write_text(json.dumps(record)+'\n')
                out.write_text(f"event_hash,pnl_r\n{record['event_hash']},1\n")
                self.assertTrue(AuditLogger.verify(audit)['valid'])
                result=build_report(audit,out,min_outcomes=1)
                self.assertFalse(result['acceptance_gates']['single_frozen_rule_version']['pass'])
                self.assertEqual(result['acceptance_status'],'NOT_READY')

    def test_cli_invalid_settings_not_clamped(self):
        for args in (['--min-outcomes','0'],['--max-drawdown-r','-1'],['--max-regime-concentration','2'],['--max-drawdown-r','nan']):
            with self.subTest(args=args), patch('sys.argv',['demo_report',*args]), patch('demo_report.atomic_write_json') as write, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc: main()
                self.assertEqual(exc.exception.code,2);write.assert_not_called()
