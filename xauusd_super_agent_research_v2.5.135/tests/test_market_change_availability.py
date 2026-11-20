"""Synthetic checks of market-change provenance and invalidation."""
import ast
import threading
import time
import unittest
from pathlib import Path
from live_publication import safe_live_view

ROOT=Path(__file__).resolve().parents[1]
TREE=ast.parse((ROOT/'server.py').read_text())

def assignment(key):
    return next(n for n in ast.walk(TREE) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Subscript) and isinstance(t.value,ast.Name) and t.value.id=='published' and isinstance(t.slice,ast.Constant) and t.slice.value==key for t in n.targets))

def raw(**kw):
    now=time.time();r={'connected':True,'error':'','price':100.5,'bid':100.,'ask':101.,'spread':1.,'last_scan_epoch':now,'last_quote_epoch':now,'scan_count':1,'account_identity_sha256':'a'*64,'symbol':'XAUUSD','account':{},'signals':[]};r.update(kw);return r

class MarketChangeTests(unittest.TestCase):
 def test_first_published_scan_has_no_previous_baseline(self):
    code=compile(ast.fix_missing_locations(ast.Module(body=[assignment('change_baseline_known')],type_ignores=[])),'<baseline>','exec')
    scope={'published':{},'prev_price':0.};exec(code,scope);self.assertIs(scope['published']['change_baseline_known'],False)
 def test_subsequent_published_scan_has_baseline(self):
    code=compile(ast.fix_missing_locations(ast.Module(body=[assignment('change_baseline_known')],type_ignores=[])),'<baseline>','exec')
    scope={'published':{},'prev_price':100.};exec(code,scope);self.assertIs(scope['published']['change_baseline_known'],True)
 def test_previous_price_is_updated_after_publication_call(self):
    publish=[n.lineno for n in ast.walk(TREE) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_publish_live_cycle']
    prev=[n.lineno for n in ast.walk(TREE) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='prev_price' for t in n.targets) and isinstance(n.value,ast.Name) and n.value.id=='cur']
    self.assertEqual(len(publish),1);self.assertEqual(len(prev),1);self.assertGreater(prev[0],publish[0])
 def test_public_view_preserves_explicit_baseline_flag(self):
    for value in (True,False):
        with self.subTest(value=value):
            view=safe_live_view(raw(change_baseline_known=value,change=0.,change_pct=0.),scan_interval=10);self.assertTrue(view['ready']);self.assertIs(view['change_baseline_known'],value)
 def test_invalidation_resets_availability_and_price(self):
    fn=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name=='_invalidate_live_state');scope={'state':{'change_baseline_known':True,'price':100.},'state_lock':threading.Lock(),'chart_store_lock':threading.Lock(),'chart_store':{'M1':[1]},'DB_AVAILABLE':False}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'<server>','exec'),scope);scope['_invalidate_live_state']('offline');self.assertIs(scope['state']['change_baseline_known'],False);self.assertEqual(scope['state']['price'],0.);self.assertEqual(scope['chart_store'],{})
 def test_unavailable_view_never_returns_old_flag_as_live_data(self):
    view=safe_live_view(raw(change_baseline_known=True,connected=False),scan_interval=10);self.assertFalse(view['ready']);self.assertIsNone(view.get('change_baseline_known'))

if __name__=='__main__':unittest.main()
