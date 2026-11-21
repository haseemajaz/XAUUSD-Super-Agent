"""Synthetic closed-candle and publication checks; not a broker acceptance test."""
import time, unittest
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
from session_context import collect_session_context
from live_publication import safe_live_view

ROOT=Path(__file__).resolve().parents[1]
def frame(tf,hour):
    minutes={'M1':1,'M5':5,'M15':15,'H1':60}[tf]
    end=pd.Timestamp(datetime(2026,10,7,hour,tzinfo=timezone.utc))-pd.Timedelta(minutes=minutes)
    idx=pd.date_range(end=end,periods=60,freq=f'{minutes}min')
    return pd.DataFrame({'Open':100.,'High':101.,'Low':99.,'Close':100.2,'Volume':10.},index=idx)
def live(context):
    now=time.time();return dict(connected=True,error='',last_scan_epoch=now,last_quote_epoch=now,scan_count=1,account_identity_sha256='a'*64,symbol='XAUUSD',account={},price=100.,bid=99.,ask=101.,spread=2.,signals=[{'name':'directional'}],research_context=context)
class SessionContextTests(unittest.TestCase):
    def test_every_session_and_frame_even_below_signal_threshold(self):
        for tf in ('M1','M5','M15','H1'):
            for hour,label in [(0,'Asian Session (Consolidation)'),(7,'London Open Session'),(9,'London Session (Outside Opening Window)'),(12,'London/NY Overlap (Peak Liquidity)'),(17,'NY Session'),(21,'Dead Zone (Avoid Trading)'),(22,'Asian Session (Consolidation)')]:
                with self.subTest(tf=tf,hour=hour):
                    rows=collect_session_context(frame(tf,hour),tf)
                    self.assertEqual(len(rows),1);self.assertEqual(rows[0]['name'],label);self.assertEqual(rows[0]['timeframe'],tf);self.assertEqual(rows[0]['direction'],'NEUTRAL');self.assertEqual(rows[0]['decision_time_utc'],datetime(2026,10,7,hour,tzinfo=timezone.utc).isoformat())
    def test_aware_timestamp_and_enough_bars_required(self):
        df=frame('M5',12);df.index=df.index.tz_localize(None)
        with self.assertRaises(ValueError):collect_session_context(df,'M5')
        self.assertEqual(collect_session_context(frame('M5',12).iloc[-10:],'M5'),[])
        self.assertEqual(collect_session_context(frame('M5',12),'H4'),[])
    def test_atomic_view_separates_context_and_clears_stale(self):
        row=collect_session_context(frame('M5',12),'M5');packet=live(row);view=safe_live_view(packet,scan_interval=10)
        self.assertTrue(view['ready']);self.assertEqual(view['research_context'],row);self.assertEqual(len(view['signals']),1)
        view['research_context'][0]['name']='changed';self.assertNotEqual(packet['research_context'][0]['name'],'changed')
        packet['last_quote_epoch']-=60;view=safe_live_view(packet,scan_interval=10);self.assertFalse(view['ready']);self.assertEqual(view['research_context'],[]);self.assertEqual(view['signals'],[])
    def test_bad_context_shape_fails_closed(self):
        self.assertFalse(safe_live_view(live({}),scan_interval=10)['ready'])
    def test_scanner_keeps_context_out_of_directional_list(self):
        text=(ROOT/'server.py').read_text();self.assertIn('session_context.extend(collect_session_context(df, tf))',text)
        self.assertIn('published["research_context"] = session_context',text)
        self.assertIn('published["signals"]    = all_signals  # Complete set used by aggregate calculations.',text)
        self.assertNotIn('all_signals.extend(session_context)',text)
