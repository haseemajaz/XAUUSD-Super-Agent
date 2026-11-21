"""Regression tests for incomplete web cycles and confluence availability."""
import ast, copy, tempfile, threading, time, unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import test_v2517_startup_hotfix as fixtures
from test_v2517_startup_hotfix import run_nodes, sample
import test_v2527_live_publication as endpoint_fixtures
from patterns import Direction
from signal_lifecycle import evaluate_signal
from runtime_identity import require_same_account, require_fresh_tick
from audit_log import AuditLogger

ROOT=Path(__file__).resolve().parents[1]

class WebCycleCoverage(unittest.TestCase):
    frame = fixtures.WholeCycleIntegrationTests.frame
    packet = fixtures.WholeCycleIntegrationTests.packet
    scope_packets = fixtures.WholeCycleIntegrationTests.scope_packets
    def run_cycle(self, missing=None, fail=None, many=False):
        nodes=[n for n in ast.parse((ROOT/'server.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name in {'scanner_loop','_invalidate_live_state','_publish_live_cycle'}]
        with tempfile.TemporaryDirectory() as folder:
            stop=threading.Event(); account={'account_identity_sha256':'a'*64}
            def frames(tf,**kwargs):return None if tf==missing else self.frame(tf)
            feed=SimpleNamespace(symbol='XAUUSDm',connect=lambda:True,disconnect=lambda:None,get_account=lambda:account,
                get_tick=lambda:{'bid':100.,'ask':100.2,'mid':100.1,'spread':.2,'time':datetime.now(timezone.utc),'symbol':'XAUUSDm'},get_ohlcv=frames)
            def scan(df,tf):
                if tf==fail:raise ValueError('synthetic detector error')
                if fail=='nested' and tf=='H1':
                    from detector_health import nested_failure
                    nested_failure('ADX',ValueError('synthetic detector error'))
                if not many:return []
                rows=[sample(Direction.BULLISH) for _ in range(45 if tf=='M5' else 1)]
                for x in rows:x.timeframe=tf
                return rows
            state={'scan_count':0};scope={'MT5_AVAILABLE':True,'MT5Feed':lambda _:feed,'app_stop_event':SimpleNamespace(is_set=stop.is_set,wait=lambda _:stop.set() or True),
                'AuditLogger':AuditLogger,'os':__import__('os'),'PROJECT_ROOT':Path(folder),'state_lock':threading.Lock(),'chart_store_lock':threading.Lock(),'state':state,'chart_store':{},'datetime':datetime,'timezone':timezone.utc,'time':time,
                'require_same_account':require_same_account,'require_fresh_tick':require_fresh_tick,'TIMEFRAMES':['M5','H1'],
                'BARS_TO_FETCH':60,'BARS_FOR_CHART':30,'MIN_BARS_REQUIRED':50,'SCAN_INTERVAL':1,'DB_AVAILABLE':False,
                'data_path':lambda name:Path(folder)/name,'scan_all':scan,'evaluate_signal':evaluate_signal,
                'build_opportunity_radar':lambda *a,**kw:[],'state_change_events':lambda *a:({},[])}
            self.scope_packets(scope,folder);run_nodes(nodes,scope,'server.py');scope['scanner_loop']()
            return copy.deepcopy(state),copy.deepcopy(scope['chart_store'])
    def test_missing_timeframe_withholds_cycle(self):
        state,charts=self.run_cycle(missing='H1');self.assertFalse(state['connected']);self.assertIn('H1',state['error']);self.assertEqual(charts,{})
    def test_detector_exception_withholds_cycle(self):
        state,charts=self.run_cycle(fail='H1');self.assertFalse(state['connected']);self.assertIn('Pattern analysis failed on H1',state['error']);self.assertEqual(charts,{})
    def test_nested_detector_failure_withholds_and_identifies_component(self):
        state,charts=self.run_cycle(fail="nested");self.assertFalse(state["connected"]);self.assertIn("H1: ADX detector",state["error"]);self.assertEqual(charts,{})
    def test_all_eligible_signals_survive_publication(self):
        state,_=self.run_cycle(many=True);self.assertTrue(state['connected']);self.assertEqual(len(state['signals']),46);self.assertEqual(state['signals'][-1]['timeframe'],'H1');self.assertEqual(state['timeframes_requested'],2)

class ConfluenceAvailability(unittest.TestCase):
    def test_unavailable_cycle_is_not_an_f_grade(self):
        s=endpoint_fixtures.PublicationEndpointTests().scope();s['state']['connected']=False
        result,status=s['api_confluence']();self.assertEqual(status,503);self.assertIn('error',result);self.assertNotIn('buy',result)
    def test_empty_fresh_cycle_has_no_grade_or_score(self):
        s=endpoint_fixtures.PublicationEndpointTests().scope();s['state']['signals']=[]
        result=s['api_confluence']();self.assertIsNone(result['buy']['grade']);self.assertIsNone(result['buy']['score']);self.assertEqual(result['buy']['action'],'No current signals')

class PublicationRetryIntegration(unittest.TestCase):
    def test_failed_publication_does_not_consume_opportunity_transition(self):
        from opportunity_radar import state_change_events
        fixture = fixtures.WholeCycleIntegrationTests()
        nodes=[n for n in ast.parse((ROOT/'server.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name in {'scanner_loop','_invalidate_live_state','_publish_live_cycle'}]
        with tempfile.TemporaryDirectory() as folder:
            stop=threading.Event(); waits=[]; account={'account_identity_sha256':'a'*64}
            def wait(_):
                waits.append(1)
                if len(waits)>=2: stop.set(); return True
                return False
            feed=SimpleNamespace(symbol='XAUUSDm',connect=lambda:True,disconnect=lambda:None,get_account=lambda:account,
                get_tick=lambda:{'bid':100.,'ask':100.2,'mid':100.1,'spread':.2,'time':datetime.now(timezone.utc),'symbol':'XAUUSDm'},get_ohlcv=lambda tf,**kw:fixture.frame(tf))
            state={'scan_count':0};scope={'MT5_AVAILABLE':True,'MT5Feed':lambda _:feed,'app_stop_event':SimpleNamespace(is_set=stop.is_set,wait=wait),
                'AuditLogger':AuditLogger,'os':__import__('os'),'PROJECT_ROOT':Path(folder),'state_lock':threading.Lock(),'chart_store_lock':threading.Lock(),'state':state,'chart_store':{},'datetime':datetime,'timezone':timezone.utc,'time':time,
                'require_same_account':require_same_account,'require_fresh_tick':require_fresh_tick,'TIMEFRAMES':['M5','H1'],
                'BARS_TO_FETCH':60,'BARS_FOR_CHART':30,'MIN_BARS_REQUIRED':50,'SCAN_INTERVAL':1,'DB_AVAILABLE':False,
                'data_path':lambda name:Path(folder)/name,'scan_all':lambda *a:[],'evaluate_signal':evaluate_signal,
                'build_opportunity_radar':lambda *a,**kw:[{'id':'test','state':'TRIGGERED','timeframe':'M5','direction':'BUY','thesis':'Synthetic','score':80}],
                'state_change_events':state_change_events}
            fixture.scope_packets(scope,folder);run_nodes(nodes,scope,'server.py')
            publish=scope['_publish_live_cycle'];attempts=[]
            def failing_once(*args):
                attempts.append(1)
                if len(attempts)==1: raise RuntimeError('synthetic publication failure')
                return publish(*args)
            scope['_publish_live_cycle']=failing_once;scope['scanner_loop']()
            self.assertEqual(len(attempts),2);self.assertTrue(state['connected'])
            self.assertEqual([(e['id'],e['from'],e['to']) for e in state['opportunity_events']], [('test','NEW','TRIGGERED')])
