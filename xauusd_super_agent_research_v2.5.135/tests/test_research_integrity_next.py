"""Focused regressions for H1 context, strict nested failures and scoring."""
import unittest
from unittest.mock import patch
import pandas as pd
import numpy as np
import patterns
from patterns import Pattern, PatternType, Direction
from detector_health import strict_detector_failures, DetectorFailure
from h1_context import collect_h1_context
from confluence_policy import score

def frame():
    idx=pd.date_range('2026-01-01',periods=220,freq='h',tz='UTC')
    close=np.linspace(2600,2700,len(idx))
    return pd.DataFrame({'Open':close,'High':close+2,'Low':close-2,'Close':close,'Volume':100.},index=idx)

class H1Tests(unittest.TestCase):
    def test_real_detector_and_closed_time(self):
        df=frame();result=collect_h1_context(df)
        self.assertEqual(result['status'],'AVAILABLE');self.assertEqual(result['direction'],'BULLISH')
        self.assertEqual(pd.Timestamp(result['decision_time_utc']),df.index[-1]+pd.Timedelta(hours=1))
    def test_neutral_explicit_and_invalid_closed(self):
        df=frame(); row=Pattern('bias',PatternType.HTF_BIAS,Direction.NEUTRAL,50,'H1',df.index[-1].to_pydatetime(),2700,2690,2710)
        with patch('h1_context.detect_htf_bias',return_value=[row]):
            self.assertEqual(collect_h1_context(df)['direction'],'NEUTRAL')
        for rows in ([],[row,row]):
            with patch('h1_context.detect_htf_bias',return_value=rows):self.assertEqual(collect_h1_context(df)['status'],'UNAVAILABLE')
        self.assertEqual(collect_h1_context(None)['status'],'UNAVAILABLE')
        row.direction='NEUTRAL'
        with patch('h1_context.detect_htf_bias',return_value=[row]):self.assertEqual(collect_h1_context(df)['status'],'UNAVAILABLE')
    def test_detector_exception_unavailable(self):
        with patch('h1_context.detect_htf_bias',side_effect=RuntimeError('internal')):
            self.assertEqual(collect_h1_context(frame())['status'],'UNAVAILABLE')

class DetectorTests(unittest.TestCase):
    def test_strict_adx_error_propagates_and_legacy_fallback(self):
        with patch('patterns.indicators.adx_components',side_effect=ValueError('synthetic')):
            with strict_detector_failures():
                with self.assertRaises(DetectorFailure) as caught:patterns.detect_indicators(frame(),'H1')
            self.assertEqual(caught.exception.component,'ADX')
            self.assertIsInstance(patterns.detect_indicators(frame(),'H1'),list)
    def test_strict_scope_restored_after_failure(self):
        from detector_health import nested_failure
        with self.assertRaises(DetectorFailure):
            with strict_detector_failures():nested_failure('test',ValueError())
        nested_failure('test',ValueError())

class ScoringTests(unittest.TestCase):
    def row(self,name,rr=2,**kwargs):return dict(timeframe='M5',direction='BULLISH',name=name,rr=rr,type='CANDLE',**kwargs)
    def test_single_observation_is_not_multiple_categories(self):
        result=score([self.row('RSI Volume Spike')],'BUY')
        self.assertEqual(result['score'],1);self.assertEqual(result['categories'],{'momentum':'RSI Volume Spike'});self.assertEqual(result['max_score'],13)
    def test_duplicate_and_invalid_values(self):
        one=self.row('RSI');self.assertEqual(score([one,dict(one)],'BUY')['score'],1)
        for val in (True,None,'2suffix',float('inf'),'٢'):
            self.assertEqual(score([self.row('RSI',val)],'BUY')['score'],0)
    def test_matching_is_order_independent_but_not_independence(self):
        a=self.row('RSI Volume Spike');b=self.row('RSI',type2='ignored');b['type']='OTHER'
        self.assertEqual(score([a,b],'BUY')['score'],2)
        self.assertEqual(score([a,b],'BUY'),score([b,a],'BUY'))

class ConfluenceAPITests(unittest.TestCase):
    def test_real_api_uses_shared_policy(self):
        import server
        rows=[{'timeframe':'M5','direction':'BULLISH','name':'RSI Volume Spike','type':'CANDLE','rr':2}]
        with server.app.test_request_context('/api/confluence'), patch.object(server,'_live_view',return_value={'ready':True,'signals':rows}):
            response=server.api_confluence();result=response.get_json()
        self.assertEqual(result['buy']['score'],1);self.assertEqual(result['buy']['max_score'],13)
        self.assertEqual(result['buy']['policy_version'],'exclusive-matching-v2');self.assertIsNone(result['buy']['grade'])
