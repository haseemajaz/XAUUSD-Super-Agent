"""Strict research input/scoring boundary tests; synthetic broker-free fixtures."""
import contextlib
import hashlib
import io
import json
import math
import os
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pandas as pd
import numpy as np

from ledger_identity import stored_stamp
from calibration import calibration_metrics
from news_gate import NewsGate,NewsEvent
from research_backtest import load_ohlc,load_research_inputs,research_signal_function,main

HEADER='time,Open,High,Low,Close\n'
ROW='2026-01-01T00:00:00Z,1,3,.5,1.5\n'

class OHLCInputTests(unittest.TestCase):
    def load(self,text,**kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'bars.csv';p.write_text(text,encoding='utf-8');return load_ohlc(p,**kwargs)

    def test_naive_time_refused(self):
        with self.assertRaises(ValueError):self.load(HEADER+ROW.replace('Z',''))

    def test_missing_nat_or_epoch_time_refused(self):
        for stamp in ('','NaT','1767225600','2026-01-01'):
            with self.subTest(stamp=stamp),self.assertRaises(ValueError): self.load(HEADER+json.dumps(stamp)+',1,3,.5,1.5\n')

    def test_offset_normalization(self):
        frame=self.load(HEADER+ROW.replace('00:00:00Z','05:00:00+05:00'))
        self.assertEqual(frame.index[0],pd.Timestamp('2026-01-01T00:00:00Z'))

    def test_microsecond_and_minute_timestamps(self):
        for stamp in ('2026-01-01T00:00:00.123456Z','2026-01-01T00:00:00,123456Z','2026-01-01T00:00Z'):
            with self.subTest(stamp=stamp): self.assertEqual(len(self.load(HEADER+json.dumps(stamp)+',1,3,.5,1.5\n')),1)

    def test_submicrosecond_truncation_refused(self):
        for stamp in ('2026-01-01T00:00:00.123456789Z','2026-01-01T00:00:00,123456789Z','2026-01-01T00:00.123456789Z'):
            with self.subTest(stamp=stamp),self.assertRaises(ValueError): self.load(HEADER+json.dumps(stamp)+',1,3,.5,1.5\n')

    def test_duplicate_headers_refused(self):
        for header in ('time,Open,High,Low,Close,Close','time,Open,High,Low,Close,close','time,Open,High,Low,Close, Close '):
            with self.subTest(header=header),self.assertRaises(ValueError):self.load(header+'\n'+ROW.rstrip()+',2\n')

    def test_empty_or_missing_headers_refused(self):
        for text in ('', 'time,Open,High,Low,\n'+ROW,'time,Open,High,Close\n2026-01-01T00:00Z,1,3,1.5\n'):
            with self.subTest(text=text),self.assertRaises(ValueError):self.load(text)

    def test_ambiguous_time_columns_refused(self):
        with self.assertRaises(ValueError):self.load('time,date,Open,High,Low,Close\n2026-01-01T00:00Z,2027-01-01T00:00Z,1,3,.5,1.5\n')

    def test_extra_missing_and_unterminated_columns_refused(self):
        for text in (HEADER+ROW.rstrip()+',extra\n',HEADER+'2026-01-01T00:00Z,1,3,.5\n',HEADER+'"2026-01-01T00:00Z,1,3,.5,1.5\n'):
            with self.subTest(text=text),self.assertRaises((ValueError,__import__('csv').Error)):self.load(text)

    def test_empty_dataset_refused(self):
        with self.assertRaises(ValueError):self.load(HEADER)

    def test_duplicate_utc_instants_refused(self):
        with self.assertRaises(ValueError):self.load(HEADER+ROW+ROW.replace('00:00:00Z','05:00:00+05:00'))

    def test_unordered_valid_rows_sorted_and_disclosed(self):
        frame=self.load(HEADER+ROW.replace('00:00:00','00:15:00')+ROW)
        self.assertTrue(frame.index.is_monotonic_increasing)
        self.assertTrue(frame.attrs['research_source']['rows_reordered'])

    def test_nonfinite_or_nonnumeric_prices_refused(self):
        for value in ('nan','inf','True','bad',''):
            with self.subTest(value=value),self.assertRaises(ValueError):self.load(HEADER+ROW.replace('1.5',value))

    def test_invalid_price_geometry_refused(self):
        for row in ('2026-01-01T00:00Z,1,.9,.5,1.5\n','2026-01-01T00:00Z,1,3,0,1.5\n','2026-01-01T00:00Z,-1,3,.5,1.5\n'):
            with self.subTest(row=row),self.assertRaises(ValueError):self.load(HEADER+row)

    def test_optional_volume_and_spread_validation(self):
        for column,value in (('Volume','-1'),('Spread','-1'),('Spread','nan'),('Volume','True')):
            with self.subTest(column=column,value=value),self.assertRaises(ValueError):self.load(HEADER.rstrip()+','+column+'\n'+ROW.rstrip()+','+value+'\n')
        frame=self.load(HEADER.rstrip()+',Volume,Spread\n'+ROW.rstrip()+',0,0\n')
        self.assertEqual(frame.Volume.iloc[0],0)

    def test_custom_spread_normalized_and_bound(self):
        frame=self.load(HEADER.rstrip()+', Cost \n'+ROW.rstrip()+',.2\n',spread_column='cost')
        self.assertEqual(frame.attrs['spread_column'],'Cost');self.assertEqual(frame.Cost.iloc[0],.2)

    def test_requested_spread_must_exist_and_be_valid(self):
        with self.assertRaises(ValueError):self.load(HEADER+ROW,spread_column='Missing')
        with self.assertRaises(ValueError):self.load(HEADER.rstrip()+',Cost\n'+ROW.rstrip()+',-1\n',spread_column='Cost')

    def test_bom_case_and_header_spaces(self):
        frame=self.load('\ufeff TIME , open , HIGH , Low , Close \n'+ROW)
        self.assertEqual(list(frame.columns),['Open','High','Low','Close'])

    def test_source_hash_binds_exact_read_snapshot(self):
        text=HEADER+ROW;frame=self.load(text)
        self.assertEqual(frame.attrs['research_source']['sha256'],hashlib.sha256(text.encode()).hexdigest())
        self.assertFalse(frame.attrs['research_source']['closed_candles_verified'])

    def test_extra_named_columns_preserved(self):
        frame=self.load(HEADER.rstrip()+',Label\n'+ROW.rstrip()+',research\n')
        self.assertEqual(frame.Label.iloc[0],'research')

class ResearchBoundaryTests(unittest.TestCase):
    def setup(self,tmp):
        p=Path(tmp)/'bars.csv';p.write_text(HEADER+ROW+ROW.replace('00:00:00','00:15:00'))
        return p

    def test_timeframe_case_normalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup(tmp);base,frames,_=load_research_inputs(p,' m15 ')
            self.assertEqual(base,'M15');self.assertEqual(list(frames),['M15'])

    def test_invalid_timeframes_rejected_before_read(self):
        for tf in ('BAD','',None):
            with self.subTest(tf=tf),patch('research_backtest.load_ohlc') as load:
                with self.assertRaises(ValueError):load_research_inputs('unused',tf)
                load.assert_not_called()

    def test_duplicate_timeframes_rejected_before_read(self):
        for extras in (['m15=x'],['H1=x','h1=y']):
            with self.subTest(extras=extras),patch('research_backtest.load_ohlc') as load:
                with self.assertRaises(ValueError):load_research_inputs('unused','M15',extras)
                load.assert_not_called()

    def test_malformed_frame_declarations_refused(self):
        for extras in (['H1'],['BAD=x'],['H1='],[None]):
            with self.subTest(extras=extras),self.assertRaises(ValueError):load_research_inputs('unused','M15',extras)

    def test_higher_frame_bad_geometry_cannot_enter_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=self.setup(tmp);bad=Path(tmp)/'bad.csv';bad.write_text(HEADER+ROW.replace(',3,',',.9,'))
            with self.assertRaises(ValueError):load_research_inputs(base,'M15',[f'H1={bad}'])

    def test_explicit_missing_news_calendar_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup(tmp)
            with self.assertRaises(ValueError):load_research_inputs(p,'M15',news_calendar=str(Path(tmp)/'missing.csv'))

    def test_single_frame_news_gate_at_bar_close(self):
        history=pd.DataFrame(index=pd.DatetimeIndex([pd.Timestamp('2026-01-01T00:00Z')]))
        gate=NewsGate([NewsEvent(datetime(2026,1,1,0,15,tzinfo=timezone.utc),'USD','HIGH','release')],minutes_before=0,minutes_after=0)
        fn=research_signal_function({'M15':history},'M15',news_gate=gate)
        with patch('research_backtest.run_detectors',return_value=['candidate']) as detector:
            self.assertEqual(fn(history),[]);detector.assert_not_called()

    def test_single_frame_without_block_preserves_detector_path(self):
        history=pd.DataFrame(index=pd.DatetimeIndex([pd.Timestamp('2026-01-01T00:00Z')]))
        fn=research_signal_function({'M15':history},'M15',news_gate=NewsGate([]),include_experimental=True)
        with patch('research_backtest.run_detectors',return_value=['candidate']) as detector:
            self.assertEqual(fn(history),['candidate']);detector.assert_called_once_with(history,'M15',include_experimental=True)

    def test_mtf_news_and_canonical_base_forwarded(self):
        frames={'M15':object(),'H1':object()};gate=object()
        with patch('research_backtest.MTFDecisionFunction') as engine:
            research_signal_function(frames,'M15',news_gate=gate)
            self.assertIs(engine.call_args.kwargs['news_gate'],gate)
            self.assertEqual(engine.call_args.kwargs['base_timeframe'],'M15')

    def test_real_cli_records_frame_hashes_and_normalized_timeframe(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup(tmp);out=Path(tmp)/'out.json'
            with patch('sys.argv',['research_backtest',str(p),'--timeframe','m15','--output',str(out)]),contextlib.redirect_stdout(io.StringIO()):main()
            result=json.loads(out.read_text())
            self.assertEqual(result['provenance']['timeframe'],'M15')
            self.assertEqual(result['provenance']['source_frames']['M15']['sha256'],hashlib.sha256(p.read_bytes()).hexdigest())

    def test_real_cli_single_frame_calendar_is_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup(tmp);out=Path(tmp)/'out.json';calendar=Path(tmp)/'news.csv'
            calendar.write_text('time_utc,currency,impact,title\n2026-01-01T00:15:00Z,USD,HIGH,release\n')
            seen=[]
            def run(frame,signal_fn):
                seen.append(signal_fn(frame.iloc[:1]));return []
            with patch('sys.argv',['research_backtest',str(p),'--news-calendar',str(calendar),'--output',str(out)]),patch('research_backtest.EventBacktester') as engine,patch('research_backtest.run_detectors',return_value=['candidate']) as detector,contextlib.redirect_stdout(io.StringIO()):
                engine.return_value.run.side_effect=run;main()
                detector.assert_not_called()
            self.assertEqual(seen,[[]])
            self.assertTrue(json.loads(out.read_text())['provenance']['news_calendar_requested'])

    def test_walk_forward_declared_trial_zero_is_explicit_auto(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup(tmp);out=Path(tmp)/'out.json'
            for argument,expected in (('0',None),('5',5)):
                with self.subTest(argument=argument),patch('sys.argv',['research_backtest',str(p),'--walk-forward','--declared-trials',argument,'--output',str(out)]),patch('research_backtest.run_walk_forward',return_value=[]) as run,contextlib.redirect_stdout(io.StringIO()):
                    main();self.assertEqual(run.call_args.kwargs['declared_trials'],expected)

    def test_cli_input_errors_do_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup(tmp)
            for args in (['--frame',f'M15={p}'],['--news-calendar',str(Path(tmp)/'absent')],['--declared-trials','-1']):
                with self.subTest(args=args),patch('sys.argv',['research_backtest',str(p),*args]),patch('research_backtest.atomic_write_json') as write,contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as exc:main()
                    self.assertEqual(exc.exception.code,2);write.assert_not_called()

    def test_atomic_output_replacement_failure_preserves_previous(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup(tmp);out=Path(tmp)/'out.json';out.write_text('previous evidence')
            # v2.5.169 Bundle A: main() now catches OSError around the
            # output write and prints a clean one-line refusal, exit
            # 1 — the old assertRaises(OSError) encoded the traceback
            # behaviour, same as test_v2536's blocked-commit
            # expectation updated in v2.5.168. The previous file
            # must still be byte-identical and no .tmp left behind.
            with patch('sys.argv',['research_backtest',str(p),'--output',str(out)]),patch('app_paths._replace_with_retry',side_effect=OSError('synthetic write failure')),contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as cm:main()
            self.assertEqual(cm.exception.code,1)
            self.assertIn("research_backtest: cannot write",err.getvalue())
            self.assertIn(str(out),err.getvalue())
            self.assertNotIn("Traceback",err.getvalue())
            self.assertEqual(out.read_text(),'previous evidence');self.assertEqual(list(Path(tmp).glob('*.tmp')),[])

    def test_atomic_output_rejects_nonfinite_trade_details(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup(tmp);out=Path(tmp)/'out.json';out.write_text('previous evidence')
            trade=SimpleNamespace(pnl_r=1,exit_reason='TARGET',to_dict=lambda:{'pnl_r':1,'confidence':math.nan})
            with patch('sys.argv',['research_backtest',str(p),'--output',str(out)]),patch('research_backtest.EventBacktester') as engine:
                engine.return_value.run.return_value=[trade]
                with self.assertRaises(ValueError):main()
            self.assertEqual(out.read_text(),'previous evidence')

    def test_cwd_relative_output_contract_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup(tmp);old=os.getcwd()
            try:
                os.chdir(tmp)
                with patch('sys.argv',['research_backtest',str(p),'--output','nested/out.json']),contextlib.redirect_stdout(io.StringIO()):main()
                self.assertTrue((Path(tmp)/'nested/out.json').exists())
            finally:os.chdir(old)

class StrictCalibrationScoringTests(unittest.TestCase):
    def test_invalid_row_cannot_silently_shrink_sample(self):
        good={'probability':.9,'won':True}
        for bad in ({'probability':math.nan,'won':False},{'probability':1.1,'won':False},{'probability':.5,'won':'False'},{'probability':.5},None):
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,'row 1'):calibration_metrics([good,bad])

    def test_boolean_probability_refused(self):
        for probability in (True,np.bool_(False)):
            with self.subTest(probability=probability),self.assertRaises(ValueError):calibration_metrics([{'probability':probability,'won':True}])

    def test_boolean_fractional_or_invalid_bins_refused(self):
        for bins in (True,1.0,0,-1):
            with self.subTest(bins=bins),self.assertRaises(ValueError):calibration_metrics([],bins=bins)

    def test_valid_text_probability_and_binary_outcomes(self):
        result=calibration_metrics([{'probability':'.8','won':1},{'probability':'.6','won':0}])
        self.assertEqual(result['samples'],2);self.assertAlmostEqual(result['brier_score'],.2)

    def test_empty_and_generator_scoring_preserved(self):
        self.assertIsNone(calibration_metrics([])['brier_score'])
        result=calibration_metrics(iter([{'probability':1,'won':True}]))
        self.assertEqual(result['samples'],1);self.assertEqual(result['brier_score'],0)

    def test_probability_endpoints_remain_finite(self):
        result=calibration_metrics([{'probability':0,'won':True},{'probability':1,'won':False}])
        self.assertEqual(result['brier_score'],1);self.assertTrue(math.isfinite(result['log_loss']))


class StoredTimestampPrecisionTests(unittest.TestCase):
    def test_alternate_iso_fraction_syntax_cannot_truncate(self):
        for stamp in ('2026-01-01T00:00:00,123456789Z','20260101T000000.123456789+00:00',
                      '2026-01-01T00:00.123456789Z','2026-01-01T00.123456789Z'):
            with self.subTest(stamp=stamp),self.assertRaises(ValueError):stored_stamp(stamp)

    def test_valid_microsecond_legacy_syntax_preserved(self):
        for stamp in ('2026-01-01T00:00:00,123456Z','20260101T000000.123456+00:00'):
            with self.subTest(stamp=stamp):self.assertEqual(stored_stamp(stamp).microsecond,123456)

    def test_submicrosecond_timezone_offset_refused(self):
        with self.assertRaises(ValueError):stored_stamp('2026-01-01T00:00:00+00:00:00.123456789')
