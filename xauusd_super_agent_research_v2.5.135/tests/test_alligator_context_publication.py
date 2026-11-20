"""Component tests using synthetic candles; no MT5 or broker acceptance implied."""
import time, unittest
from unittest.mock import patch
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import pandas as pd
from patterns import Direction,PatternType
from alligator_context import collect_alligator_context
from live_publication import safe_live_view
ROOT=Path(__file__).resolve().parents[1]
def frame(kind='flat',tf='M5'):
    minutes={'M1':1,'M5':5,'M15':15,'H1':60}[tf]
    idx=pd.date_range(end=pd.Timestamp('2026-10-07T12:00Z')-pd.Timedelta(minutes=minutes),periods=80,freq=f'{minutes}min')
    values={'flat':np.full(80,100.),'up':np.linspace(90,110,80),'down':np.linspace(110,90,80),'turn':np.r_[np.linspace(90,110,70),np.linspace(110,102,10)]}[kind]
    return pd.DataFrame({'Open':values,'High':values+1,'Low':values-1,'Close':values,'Volume':10.},index=idx)
def packet(context):
    now=time.time();return {'connected':True,'error':'','last_scan_epoch':now,'last_quote_epoch':now,'scan_count':1,'account_identity_sha256':'a'*64,'symbol':'XAUUSD','account':{},'price':100.,'bid':99.,'ask':101.,'spread':2.,'signals':[{'name':'directional'}],'research_context':[],'alligator_context':context}
class AlligatorContextTests(unittest.TestCase):
    def test_real_detector_labels_in_four_timeframes(self):
        cases=[('flat','Alligator SLEEPING — DO NOT TRADE','NEUTRAL'),('up','Alligator EATING UP (Strong Uptrend)','BULLISH'),('down','Alligator EATING DOWN (Strong Downtrend)','BEARISH'),('turn','Alligator AWAKENING','BEARISH')]
        for tf in ('M1','M5','M15','H1'):
            for shape,label,direction in cases:
                with self.subTest(tf=tf,shape=shape):
                    rows=collect_alligator_context(frame(shape,tf),tf);self.assertEqual(len(rows),1)
                    self.assertEqual(rows[0],{'name':label,'type':'BILLWILLIAMS','direction':direction,'timeframe':tf,'decision_time_utc':'2026-10-07T12:00:00+00:00'})
    def test_short_unsupported_and_naive_candles(self):
        self.assertEqual(collect_alligator_context(frame().iloc[-20:],'M5'),[]);self.assertEqual(collect_alligator_context(frame(),'H4'),[])
        d=frame();d.index=d.index.tz_localize(None)
        with self.assertRaises(ValueError):collect_alligator_context(d,'M5')
    def test_bad_geometry_is_not_published(self):
        d=frame();d['High']=0.;self.assertEqual(collect_alligator_context(d,'M5'),[])
    def test_publication_separate_copied_and_stale_cleared(self):
        rows=collect_alligator_context(frame(),'M5');raw=packet(rows);view=safe_live_view(raw,scan_interval=10)
        self.assertTrue(view['ready']);self.assertEqual(view['alligator_context'],rows);self.assertEqual(view['signals'],[{'name':'directional'}])
        view['alligator_context'][0]['name']='changed';self.assertNotEqual(raw['alligator_context'][0]['name'],'changed')
        raw['last_quote_epoch']-=31;view=safe_live_view(raw,scan_interval=10);self.assertFalse(view['ready']);self.assertEqual(view['alligator_context'],[])
    def test_scanner_publication_and_invalidation_with_real_detector(self):
        from test_v2527_live_publication import PublicationEndpointTests, sample
        scope=PublicationEndpointTests().scope();candidate=sample()
        candidate['alligator_context']=collect_alligator_context(frame('flat'),'M5')
        scope['_publish_live_cycle'](candidate,candidate['candles'])
        view=scope['api_state']()
        self.assertTrue(view['ready']);self.assertEqual(view['alligator_context'][0]['direction'],'NEUTRAL')
        self.assertEqual(view['signals'],candidate['signals'])
        scope['_invalidate_live_state']('synthetic scanner failure')
        self.assertEqual(scope['api_state']()['alligator_context'],[])
        self.assertEqual(scope['state']['alligator_context'],[])
    def test_invalid_context_array_fails_closed(self):
        self.assertFalse(safe_live_view(packet({}),scan_interval=10)['ready'])
    def test_wiring_and_directional_list_are_separate(self):
        text=(ROOT/'server.py').read_text();self.assertIn('alligator_context.extend(collect_alligator_context(df, tf))',text);self.assertIn('published["alligator_context"] = alligator_context',text);self.assertNotIn('all_signals.extend(alligator_context)',text);self.assertIn('published["signals"]    = all_signals[:40]',text)
