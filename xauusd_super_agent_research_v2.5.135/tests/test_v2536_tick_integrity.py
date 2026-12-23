import contextlib
import hashlib
import io
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
import numpy as np
import pandas as pd
from tick_replay import replay_trade, validate_ticks
from tick_replay_cli import load_ticks, main


class TickIntegrityTests(unittest.TestCase):
    def ticks(self, bid=(99.9,100.0), ask=(100.1,100.2)):
        return pd.DataFrame({'bid':bid,'ask':ask},index=pd.date_range('2025-01-01',periods=len(bid),freq='s',tz='UTC'))

    def replay(self, ticks=None, **kwargs):
        ticks = self.ticks() if ticks is None else ticks
        args=dict(side='BUY',entry_not_before=pd.Timestamp('2025-01-01T00:00:00Z'),stop_loss=99,take_profit=102)
        args.update(kwargs)
        return replay_trade(ticks, **args)

    def load(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ticks.csv';path.write_text(text)
            return load_ticks(path)

    def test_naive_csv_clock_refused(self):
        with self.assertRaisesRegex(ValueError,'explicit-offset'):
            self.load('time,bid,ask\n2025-01-01 00:00:00,99,100\n')

    def test_numeric_time_not_guessed_as_nanoseconds(self):
        with self.assertRaises(ValueError):self.load('time,bid,ask\n1735689600,99,100\n')

    def test_csv_aliases_unique(self):
        for header in ('time,bid,BID,ask','time,bid,bid,ask','time, ,bid,ask'):
            with self.subTest(header=header),self.assertRaises(ValueError):
                self.load(header+'\n2025-01-01T00:00:00Z,99,99,100\n')

    def test_dual_clocks_refused(self):
        with self.assertRaises(ValueError):
            self.load('time,time_msc,bid,ask\n2025-01-01T00:00:00Z,1735689600000,99,100\n')

    def test_bad_csv_row_shape_refused(self):
        for row in ('1735689600000,99','1735689600000,99,100,extra'):
            with self.subTest(row=row),self.assertRaises(ValueError):self.load('time_msc,bid,ask\n'+row+'\n')

    def test_empty_csv_refused(self):
        with self.assertRaises(ValueError):self.load('time_msc,bid,ask\n')

    def test_nonintegral_epoch_refused(self):
        for value in ('1735689600000.5','NaN','1e12','True','99999999999999999999999'):
            with self.subTest(value=value),self.assertRaises((ValueError,OverflowError)):
                self.load(f'time_msc,bid,ask\n{value},99,100\n')

    def test_bad_quote_csv_refused_at_load(self):
        for quote in ('NaN,100','99,Infinity','-1,100','100,99','True,100'):
            with self.subTest(quote=quote),self.assertRaises(ValueError):self.load('time_msc,bid,ask\n1735689600000,'+quote+'\n')

    def test_source_hash_and_stable_equal_time_order(self):
        text='time_msc,bid,ask\n1735689601000,100,101\n1735689600000,99,100\n1735689600000,98,100\n'
        frame=self.load(text)
        self.assertEqual(frame['bid'].tolist(),[99.,98.,100.])
        self.assertTrue(frame.attrs['research_source']['rows_reordered'])
        self.assertEqual(frame.attrs['research_source']['sha256'],hashlib.sha256(text.encode()).hexdigest())

    def test_explicit_offsets_and_nanoseconds_preserved(self):
        frame=self.load('time,bid,ask\n2025-01-01T05:00:00.000000001+05:00,99,100\n')
        self.assertEqual(frame.index[0],pd.Timestamp('2025-01-01T00:00:00.000000001Z'))

    def test_direct_nonframe_and_duplicate_columns_refused(self):
        with self.assertRaises(ValueError):validate_ticks([])
        frame=self.ticks();frame.columns=['bid','bid']
        with self.assertRaises(ValueError):validate_ticks(frame)

    def test_direct_coercive_prices_refused(self):
        for value in (True,np.bool_(True),1+2j,np.complex128(1+2j),np.datetime64('2025-01-01'),[100],np.array([100])):
            frame=self.ticks().astype(object);frame.iat[0,0]=value
            with self.subTest(value=repr(value)),self.assertRaises(ValueError):validate_ticks(frame)

    def test_nat_and_unordered_direct_ticks_refused(self):
        frame=self.ticks();frame.index=pd.DatetimeIndex([pd.NaT,frame.index[1]])
        with self.assertRaises(ValueError):validate_ticks(frame)
        with self.assertRaises(ValueError):validate_ticks(self.ticks().iloc[::-1])

    def test_nonfinite_positive_configuration_refused(self):
        for field in ('stop_loss','take_profit'):
            for value in (math.inf,-math.inf,math.nan,True,0,-1):
                with self.subTest(field=field,value=value),self.assertRaises(ValueError):self.replay(**{field:value})
        with self.assertRaises(ValueError):self.replay(slippage_per_side=True)

    def test_invalid_configuration_refused_without_entry(self):
        with self.assertRaises(ValueError):self.replay(entry_not_before=pd.Timestamp('2026-01-01T00:00:00Z'),take_profit=math.inf)

    def test_incomplete_explicit_horizon_censored(self):
        result=self.replay(exit_not_after=pd.Timestamp('2025-01-01T00:01:00Z'))
        self.assertEqual((result.status,result.exit_reason),('CENSORED','DATA_END'))
        self.assertIsNone(result.pnl_r)

    def test_completed_horizon_and_early_target_retained(self):
        frame=self.ticks();self.assertEqual(self.replay(frame,exit_not_after=frame.index[-1]).exit_reason,'TIME')
        frame=self.ticks((99.9,102.1),(100.1,102.3))
        self.assertEqual(self.replay(frame,exit_not_after=pd.Timestamp('2026-01-01T00:00:00Z')).exit_reason,'TARGET')

    def test_sub_eight_decimal_prices_retained(self):
        entry=1.000000000123;target=1.000000000456
        frame=self.ticks((1.0000000001,1.0000000005),(entry,1.0000000006))
        result=self.replay(frame,stop_loss=.9999999999,take_profit=target)
        self.assertEqual(result.entry_price,entry);self.assertEqual(result.exit_price,target)
        self.assertEqual(result.pnl_price,target-entry)

    def test_invalid_executable_prices_and_overflow_refused(self):
        with self.assertRaises(ValueError):self.replay(side='SELL',slippage_per_side=101)
        with self.assertRaises(ValueError):self.replay(self.ticks((1e308,),(1.1e308,)),slippage_per_side=1e308,stop_loss=1,take_profit=1.7e308)
        with self.assertRaises(ValueError):self.replay(self.ticks((99.9,98),(100.1,98.2)),slippage_per_side=99,stop_loss=99,take_profit=300)

    def test_cli_failed_commit_preserves_old_result(self):
        # v2.5.168 (audit L1): a blocked atomic commit used to
        # raise PermissionError out of main() — that expectation
        # encoded the traceback behaviour. The write now fails
        # closed with a clean one-line refusal naming the output
        # path, exit 1, and the old result file byte-identical.
        with tempfile.TemporaryDirectory() as folder:
            ticks=Path(folder)/'ticks.csv';ticks.write_text('time_msc,bid,ask\n1735689600000,99.9,100.1\n')
            output=Path(folder)/'result.json';output.write_text('old result')
            args=['tick_replay_cli',str(ticks),'--side','BUY','--entry-not-before','2025-01-01T00:00:00Z','--stop','99','--target','102','--output',str(output)]
            err=io.StringIO()
            with patch.object(sys,'argv',args),patch('app_paths._replace_with_retry',side_effect=PermissionError('blocked')),contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as caught:main()
            self.assertEqual(caught.exception.code,1)
            self.assertIn('tick_replay: cannot write',err.getvalue())
            self.assertIn(str(output),err.getvalue())
            self.assertNotIn('Traceback',err.getvalue())
            self.assertEqual(output.read_text(),'old result')
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])
