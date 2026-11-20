"""Synthetic publication consistency; no live broker or market data."""
import copy
import unittest
import test_v2527_live_publication as fixtures

_UNSET = object()

class ChartSnapshotConsistency(unittest.TestCase):
    def setUp(self):
        self.scope=fixtures.PublicationEndpointTests().scope()
        self.before=copy.deepcopy(self.scope['state']);self.before_charts=copy.deepcopy(self.scope['chart_store'])
        self.full=[{'t':f'2026-01-01T00:0{i}:00+00:00','o':100.+i,'h':102.+i,'l':99.+i,'c':101.+i,'v':10.25+i} for i in range(3)]
        self.raw=fixtures.sample(candles={'M1':copy.deepcopy(self.full[-2:])});self.charts={'M1':copy.deepcopy(self.full)}
    def reject(self,raw=_UNSET,charts=_UNSET):
        with self.assertRaises(ValueError):self.scope['_publish_live_cycle'](self.raw if raw is _UNSET else raw,self.charts if charts is _UNSET else charts)
        self.assertEqual(self.scope['state'],self.before);self.assertEqual(self.scope['chart_store'],self.before_charts)
    def test_consistent_recent_suffix_publishes_both_snapshots(self):
        self.scope['_publish_live_cycle'](self.raw,self.charts);view,bars=self.scope['_live_view'](include_charts=True)
        self.assertTrue(view['ready']);self.assertEqual(view['candles']['M1'],bars['M1'][-2:]);self.assertEqual(view['candles']['M1'][-1]['v'],12.25)
        self.raw['candles']['M1'][-1]['c']=777;self.assertNotEqual(self.scope['state']['candles']['M1'][-1]['c'],777)
    def test_mismatched_dashboard_ohlc_rejected_without_mutation(self):
        self.raw['candles']['M1'][-1]['c']=102.5;self.reject()
    def test_mismatched_dashboard_volume_rejected_without_mutation(self):
        self.raw['candles']['M1'][-1]['v']=999.;self.reject()
    def test_both_snapshot_maps_must_have_same_nonempty_timeframes(self):
        for raw,chart in [(fixtures.sample(candles={}),self.charts),(self.raw,{}),(self.raw,{'M5':self.full}), (fixtures.sample(candles={'M1':[]}),{'M1':[]})]:
            with self.subTest(raw=raw['candles'],chart=chart):self.reject(raw,chart)
    def test_short_snapshot_must_be_a_suffix_not_a_prefix(self):
        self.raw['candles']['M1']=copy.deepcopy(self.full[:2]);self.reject()
    def test_dashboard_duplicate_or_unordered_time_rejected(self):
        for value in [self.full[1]['t'],self.full[0]['t'],'not a time','2026-01-01T00:02:00']:
            with self.subTest(value=value):
                self.raw['candles']['M1'][-1]['t']=value;self.reject()
    def test_bad_dashboard_values_cannot_hide_behind_valid_terminal(self):
        for field,value in [('o',True),('c','101'),('h',0),('v',-1),('v',float('nan'))]:
            with self.subTest(field=field,value=value):
                raw=copy.deepcopy(self.raw);raw['candles']['M1'][-1][field]=value;self.reject(raw)
    def test_non_mapping_and_non_list_frames_rejected(self):
        for bad in [None,[],{'M1':None},{'M1':'x'},{'M1':[None]}]:
            with self.subTest(bad=bad):self.reject(charts=bad)

    def test_different_timestamp_spelling_and_submicrosecond_values_rejected(self):
        for stamp in ['2026-01-01T01:02:00+01:00', '2026-01-01T00:02:00.000000001+00:00']:
            with self.subTest(stamp=stamp):
                raw=copy.deepcopy(self.raw);raw['candles']['M1'][-1]['t']=stamp;self.reject(raw)
    def test_large_integers_are_compared_without_float_rounding(self):
        a=2**53; raw=copy.deepcopy(self.raw); charts=copy.deepcopy(self.charts)
        for row in (raw['candles']['M1'][-1], charts['M1'][-1]):
            row.update(o=a,h=a+2,l=a-2,c=a,v=1)
        raw['candles']['M1'][-1]['o']=a+1
        self.reject(raw,charts)
