"""Synthetic boundary regressions; not broker/demo validation."""
import csv
import json
import math
import os
import sys
import pandas as pd
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from calibration import BinnedCalibrator, HierarchicalBinnedCalibrator
from event_backtester import EventBacktester, BacktestConfig
from drift_monitor import DriftMonitor
from trade_ledger import TradeLedger
from audit_log import AuditLogger
from demo_report import build_report


def pattern(**kwargs):
    return SimpleNamespace(**dict(dict(name='x', timeframe='M5', signal='BUY', confidence=80,
                                      entry=10, stop_loss=9, take_profit=12), **kwargs))

class CalibrationIntegrityTests(unittest.TestCase):
    def test_nonfinite_edges(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value), self.assertRaises(ValueError):
                BinnedCalibrator((0, value, 101))

    def test_boolean_configuration(self):
        for kwargs in ({'edges':(False,101)}, {'prior_wins':True}, {'prior_total':True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                BinnedCalibrator(**kwargs)

    def test_fit_confidence_domain(self):
        for value in (True, -1, 100.5, 101, math.nan, math.inf):
            with self.subTest(value=value), self.assertRaises(ValueError):
                BinnedCalibrator().fit([{'confidence':value,'won':True}])

    def test_prediction_domain(self):
        model=BinnedCalibrator().fit([])
        for value in (True,-1,100.5,101,1000,math.nan):
            with self.subTest(value=value), self.assertRaises(ValueError): model.predict(value)
        self.assertEqual(model.predict(100), .5)

    def test_extreme_z_refused(self):
        for value in (True, 1e308):
            with self.subTest(value=value), self.assertRaises(ValueError):
                BinnedCalibrator().fit([]).predict_estimate(80,z=value)

    def test_in_memory_probability_tamper_refused(self):
        model=BinnedCalibrator().fit([]);model.bins[-2].probability=.99
        with self.assertRaises(ValueError): model.predict(85)

    def test_load_invalid_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'model.json';BinnedCalibrator().fit([]).save(path)
            original=json.loads(path.read_text())
            variants=[]
            for field,value in [('probability',.99),('wins',-1),('total',True),('wins',1),('low',10)]:
                data=json.loads(json.dumps(original));data['bins'][0][field]=value;variants.append(data)
            data=json.loads(json.dumps(original));data['bins'].pop();variants.append(data)
            for data in variants:
                with self.subTest(data=data):
                    path.write_text(json.dumps(data))
                    with self.assertRaises(ValueError): BinnedCalibrator.load(path)

    def test_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'model.json';path.write_text('{"edges":[],"edges":[0,101]}')
            with self.assertRaisesRegex(ValueError,'Duplicate'): BinnedCalibrator.load(path)

    def test_nonfinite_json_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'model.json';path.write_text('{"edges":[0,NaN,101]}')
            with self.assertRaisesRegex(ValueError,'Non-finite'): BinnedCalibrator.load(path)

    def test_atomic_save_failure_preserves_previous_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'model.json';model=BinnedCalibrator().fit([]);model.save(path);before=path.read_bytes()
            with patch('app_paths._replace_with_retry',side_effect=OSError('synthetic disk failure')):
                with self.assertRaises(OSError): model.save(path)
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(list(Path(tmp).glob('*.tmp')),[])

    def test_save_preserves_cwd_relative_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            old=os.getcwd()
            try:
                os.chdir(tmp)
                BinnedCalibrator().fit([]).save('nested/model.json')
                self.assertEqual(BinnedCalibrator.load('nested/model.json').predict(80),.5)
                self.assertTrue((Path(tmp)/'nested/model.json').exists())
            finally: os.chdir(old)

    def test_unfitted_save_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError): BinnedCalibrator().save(Path(tmp)/'model.json')

    def test_group_keys_do_not_collide(self):
        rows=[dict(pattern='A|B',timeframe='C',confidence=80,won=True)]*2
        rows += [dict(pattern='A',timeframe='B|C',confidence=80,won=False)]*2
        model=HierarchicalBinnedCalibrator(min_group_samples=2).fit(rows)
        self.assertEqual(len(model.group_models),2)
        self.assertGreater(model.predict_pattern(pattern(name='A|B',timeframe='C')),
                           model.predict_pattern(pattern(name='A',timeframe='B|C')))

    def test_group_configuration(self):
        for fields in ('pattern', (), ('pattern','pattern'), ('',)):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                HierarchicalBinnedCalibrator(group_fields=fields)

    def test_custom_group_fields_and_generator(self):
        model=HierarchicalBinnedCalibrator(group_fields=('session',),min_group_samples=1)
        model.fit(iter([dict(session='London',confidence=80,won=True)]))
        self.assertNotEqual(model.model_scope(pattern(session='London')),'GLOBAL')

    def test_failed_refit_preserves_model(self):
        model=HierarchicalBinnedCalibrator(min_group_samples=1).fit([dict(pattern='x',timeframe='M5',confidence=80,won=True)])
        before=model.predict(80)
        with self.assertRaises(ValueError): model.fit([dict(confidence=math.nan,won=True)])
        self.assertEqual(model.predict(80),before)

class SelectedBinTests(unittest.TestCase):
    def select(self, model, **kwargs):
        return EventBacktester(BacktestConfig(min_confidence=0,**kwargs),model)._select([pattern()])

    def test_actual_engine_emits_no_prior_only_trades(self):
        frame=pd.DataFrame(dict(Open=[10]*4,High=[13]*4,Low=[8]*4,Close=[10]*4),
                           index=pd.date_range('2026-01-01',periods=4,freq='5min',tz='UTC'))
        config=BacktestConfig(warmup_bars=2,spread=0,slippage=0,max_hold_bars=1)
        self.assertEqual(EventBacktester(config,BinnedCalibrator().fit([])).run(frame,lambda history:[pattern()]),[])

    def test_numeric_custom_probability_normalized(self):
        model=SimpleNamespace(predict=lambda c:'0.9',sample_count=lambda p:20)
        self.assertEqual(self.select(model)[1],.9)

    def test_prior_only_binned_is_blocked(self):
        self.assertIsNone(self.select(BinnedCalibrator().fit([]))[0])

    def test_other_bins_cannot_supply_evidence(self):
        model=HierarchicalBinnedCalibrator(min_group_samples=20).fit(
            [dict(pattern='x',timeframe='M5',confidence=60,won=True)]*30)
        self.assertIsNone(self.select(model)[0])

    def test_explicit_zero_sample_optout_preserved(self):
        self.assertIsNotNone(self.select(BinnedCalibrator().fit([]),min_calibration_samples=0)[0])

    def test_selected_bin_count_used(self):
        model=BinnedCalibrator().fit([dict(confidence=80,won=True)]*5+[dict(confidence=60,won=True)]*30)
        self.assertIsNone(self.select(model,min_calibration_samples=6)[0])
        result=self.select(model,min_calibration_samples=5)
        self.assertEqual(result[-1],5)

    def test_probability_requirement_needs_calibrator(self):
        self.assertIsNone(self.select(None,min_calibrated_probability=.5)[0])

    def test_invalid_custom_probability_refused(self):
        for value in (math.nan,math.inf,1.5,True):
            model=SimpleNamespace(predict=lambda c:value,sample_count=lambda p:20)
            with self.subTest(value=value), self.assertRaises(ValueError): self.select(model)

    def test_unknown_evidence_count_fails_closed(self):
        model=SimpleNamespace(predict=lambda c:.9)
        self.assertIsNone(self.select(model)[0])

    def test_invalid_custom_count_refused(self):
        for value in (True,-1,1.5):
            model=SimpleNamespace(predict=lambda c:.9,sample_count=lambda p:value)
            with self.subTest(value=value), self.assertRaises(ValueError): self.select(model)

class DriftIntegrityTests(unittest.TestCase):
    def evaluate(self, rows, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            ledger=TradeLedger(Path(tmp)/'ledger.db')
            try:
                with ledger.db:
                    for index,(status,pnl,opened,closed) in enumerate(rows):
                        ledger.db.execute('INSERT INTO signals(signal_id,created_utc,pattern) VALUES(?,?,?)',(str(index),opened,'x'))
                        ledger.db.execute('INSERT INTO trades(signal_id,status,side,symbol,pattern,opened_utc,closed_utc,pnl_r) VALUES(?,?,?,?,?,?,?,?)',
                                          (str(index),status,'BUY','XAUUSD','x',opened,closed,pnl))
                return DriftMonitor(ledger,**kwargs).evaluate('x',as_of=datetime(2026,2,1,tzinfo=timezone.utc))
            finally: ledger.close()

    def row(self,status='WIN',pnl=1,opened='2026-01-01T00:00:00Z',closed='2026-01-01T01:00:00Z'):
        return status,pnl,opened,closed

    def test_naive_evaluation_time_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger=TradeLedger(Path(tmp)/'ledger.db')
            try:
                with self.assertRaises(ValueError): DriftMonitor(ledger).evaluate('x',as_of=datetime(2026,1,1))
            finally: ledger.close()

    def test_boolean_and_nonfinite_thresholds_refused(self):
        for kwargs in ({'min_win_rate':True},{'min_expectancy_r':False},{'min_trades':math.inf}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError): DriftMonitor(None,**kwargs)

    def test_sparse_invalid_evidence_quarantined(self):
        for pnl in (math.inf,math.nan,None,-1):
            with self.subTest(pnl=pnl): self.assertTrue(self.evaluate([self.row(pnl=pnl)]).quarantined)

    def test_status_sign_contradictions(self):
        for status,pnl in (('WIN',0),('LOSS',0),('LOSS',1)):
            with self.subTest(status=status,pnl=pnl):self.assertTrue(self.evaluate([self.row(status,pnl)],min_trades=1).quarantined)

    def test_invalid_close_chronology(self):
        for closed in (None,'2026-01-01','2025-12-31T00:00:00Z','2027-01-01T00:00:00Z'):
            with self.subTest(closed=closed):self.assertTrue(self.evaluate([self.row(closed=closed)]).quarantined)

    def test_utc_order_not_lexicographic(self):
        rows=[self.row('LOSS',-1,closed='2026-01-01T04:00:00+02:00'),
              self.row('WIN',1,closed='2026-01-01T03:00:00Z')]
        result=self.evaluate(rows,min_trades=1,recent_trades=1)
        self.assertEqual(result.expectancy_r,1)
        self.assertEqual(result.baseline_expectancy_r,-1)

    def test_large_finite_means(self):
        result=self.evaluate([self.row(pnl=1e308)]*4,min_trades=2,recent_trades=2)
        self.assertFalse(result.quarantined)
        self.assertTrue(math.isfinite(result.baseline_expectancy_r))

    def test_maximum_finite_mean_does_not_overflow(self):
        result=self.evaluate([self.row(pnl=sys.float_info.max)]*6,min_trades=3,recent_trades=3)
        self.assertEqual(result.expectancy_r,sys.float_info.max)
        self.assertEqual(result.baseline_expectancy_r,sys.float_info.max)
        self.assertFalse(result.quarantined)

    def test_invalid_baseline_is_not_hidden(self):
        rows=[self.row(pnl=math.inf),self.row(closed='2026-01-02T01:00:00Z')]
        self.assertTrue(self.evaluate(rows,min_trades=1,recent_trades=1).quarantined)

    def test_nonresolved_rows_excluded(self):
        result=self.evaluate([self.row(),self.row('ERROR',math.inf,closed=None)],min_trades=1)
        self.assertFalse(result.quarantined)
        self.assertEqual(result.total_sample_size,1)

    def test_finite_comparison_overflow_is_quarantined(self):
        rows=[self.row('LOSS',-1e308),self.row(pnl=1e308,closed='2026-01-02T01:00:00Z')]
        result=self.evaluate(rows,min_trades=1,recent_trades=1)
        self.assertTrue(result.quarantined)
        self.assertIsNone(result.expectancy_change_r)

class DemoCSVIntegrityTests(unittest.TestCase):
    def setup_files(self,tmp):
        audit=Path(tmp)/'audit.jsonl';outcomes=Path(tmp)/'outcomes.csv'
        logger=AuditLogger(audit)
        for _ in range(4):logger.write('signal_decision',{'trade_plan':{'approved':True},'grade':'A','side':'BUY'})
        events=[json.loads(x) for x in audit.read_text().splitlines()]
        return audit,outcomes,[x['event_hash'] for x in events]

    def test_csv_order_does_not_change_curve(self):
        with tempfile.TemporaryDirectory() as tmp:
            audit,path,hashes=self.setup_files(tmp)
            rows=list(zip(hashes,[-2,1,-2,5]));reports=[]
            for ordering in (rows,list(reversed(rows)),[rows[3],rows[0],rows[2],rows[1]]):
                with path.open('w',newline='') as handle:
                    writer=csv.writer(handle);writer.writerow(['event_hash','pnl_r']);writer.writerows(ordering)
                reports.append(build_report(audit,path,min_outcomes=4))
            self.assertTrue(all(x['overall']==reports[0]['overall'] for x in reports))
            self.assertEqual(reports[0]['overall']['max_drawdown_r'],3)
            self.assertIn('NOT_REALIZED_CLOSE_TIME',reports[0]['outcome_ordering'])

    def test_bad_headers_and_column_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            audit,path,hashes=self.setup_files(tmp)
            for text in (f'event_hash,pnl_r,pnl_r\n{hashes[0]},-1,5\n',
                         f'event_hash,pnl_r\n{hashes[0]},1,extra\n',
                         f'event_hash,pnl_r,note\n{hashes[0]},1\n',
                         'other,pnl_r\nx,1\n', 'event_hash,pnl_r\n"unterminated,1'):
                with self.subTest(text=text):
                    path.write_text(text);report=build_report(audit,path,min_outcomes=1)
                    self.assertEqual(report['acceptance_status'],'NOT_READY')
                    self.assertTrue(report['data_errors'])

    def test_io_failure_becomes_data_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            audit,path,_=self.setup_files(tmp);path.mkdir()
            report=build_report(audit,path,min_outcomes=1)
            self.assertEqual(report['acceptance_status'],'NOT_READY')
            self.assertTrue(report['data_errors'])

    def test_decode_errors_become_data_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            audit,path,_=self.setup_files(tmp);path.write_bytes(b'\xff')
            self.assertTrue(build_report(audit,path,min_outcomes=1)['data_errors'])
