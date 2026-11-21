"""UI-only regressions. Browser fault/visual coverage is recorded in release evidence."""
import re,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class WorkspaceTests(unittest.TestCase):
 def js(self,source,body):
  result=subprocess.run(['node','-e',source+'\n'+body],capture_output=True,text=True)
  self.assertEqual(result.returncode,0,result.stderr)
 def terminal_funcs(self):
  s=((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text());return s[s.index('function validDrawingScope('):s.index('function ema(')]
 def terminal_setup(self,raw):
  import json
  return "const assert=require('assert');let calls=[];const toast=(...x)=>calls.push(x);const TF=['M1','M5','M15','H1'];const COLORS={blue:'blue'};const INDICATORS=[{id:'ema20'},{id:'volume'}];const S={layout:1,tf:['M1','M5','M15','H1'],indicators:new Set(['ema20']),drawings:{},alerts:[]};const localStorage={getItem:()=>"+json.dumps(raw)+",setItem(){}};"+self.terminal_funcs()
 def test_null_preferences(self):self.js(self.terminal_setup('null'),"loadLocal();assert.equal(S.layout,1)")
 def test_malformed_preferences(self):self.js(self.terminal_setup('{broken'),"loadLocal();assert.equal(S.layout,1)")
 def test_invalid_layout_refused(self):self.js(self.terminal_setup('{"layout":99}'),"loadLocal();assert.equal(S.layout,1)")
 def test_valid_layout_retained(self):self.js(self.terminal_setup('{"layout":4}'),"loadLocal();assert.equal(S.layout,4)")
 def test_invalid_timeframe_refused(self):self.js(self.terminal_setup('{"tf":["oops","M15"]}'),"loadLocal();assert.deepEqual(S.tf,['M1','M15','M15','H1'])")
 def test_unknown_indicators_refused(self):self.js(self.terminal_setup('{"indicators":["bad","volume"]}'),"loadLocal();assert.deepEqual([...S.indicators],['volume'])")
 def test_drawing_shape_refused(self):self.js(self.terminal_setup('{"drawings":{"M1":[null,{"type":"rect","a":{"i":2,"p":100}}]}}'),"loadLocal();assert.equal(S.drawings.M1.length,0)")
 def test_alert_shape_refused(self):self.js(self.terminal_setup('{"alerts":[null,{"price":100,"condition":"bad","tf":"M1"}]}'),"loadLocal();assert.equal(S.alerts.length,0)")
 def test_legacy_alert_is_retained_but_disarmed(self):self.js(self.terminal_setup('{"alerts":[{"price":100,"condition":"cross","tf":"M1","active":true,"last":1}]}'),"loadLocal();assert.equal(S.alerts[0].last,null);assert(!S.alerts[0].active)")
 def test_storage_denial_nonfatal(self):self.js(self.terminal_setup('{}'),"localStorage.setItem=()=>{throw Error('denied')};assert.equal(saveWorkspace(),false);assert.equal(calls.length,1);saveWorkspace();assert.equal(calls.length,1)")
 def test_storage_success(self):self.js(self.terminal_setup('{}'),"assert.equal(saveWorkspace(),true);assert.equal(calls[0][0],'Workspace saved')")
 def test_closed_bar_fixture_survives_minute_rollover(self):
  import pandas as pd
  from types import SimpleNamespace
  from unittest.mock import patch
  import test_v2517_startup_hotfix as fixtures
  from live_readiness import candle_readiness
  # The scanner captured as_of just before minute rollover, before a later feed fetch.
  as_of=pd.Timestamp('2026-10-21T12:00:59.999999Z')
  proxy=SimpleNamespace(**vars(pd));proxy.Timestamp=SimpleNamespace(now=lambda **kw:pd.Timestamp('2026-10-21T12:01:00Z'))
  for tf in ['M5','H1']:
   with patch.dict('sys.modules',{'pandas':proxy}):frame=fixtures.WholeCycleIntegrationTests().frame(tf)
   self.assertGreaterEqual(candle_readiness(tf,frame.index[-1],as_of=as_of)['close_age_seconds'],0)
 def test_all_routes_have_navigation(self):
  for name in ['dashboard.html','xau_terminal.html','backtest.html','radar.html']:
   s=(ROOT/name).read_text();self.assertIn('aria-label="Research workspace"',s);self.assertIn('/static/workspace_ui.css',s);self.assertIn('/static/workspace_ui.js',s)
 def test_backtest_viewport(self):self.assertIn('name="viewport"',(ROOT/'backtest.html').read_text())
 def test_radar_requires_coherent_publication(self):
  s=(ROOT/'radar.html').read_text()+(ROOT/'static/radar_page.js').read_text();self.assertIn("packet.ready!==true",s);self.assertIn('publication.publication_id',s);self.assertIn('clearRadar',s)
 def test_no_automatic_notification_prompt(self):self.assertNotIn('Notification.requestPermission()', ((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text()))
 def test_keyboard_excludes_editable_fields(self):self.assertIn("e.target.closest('input,textarea,select,[contenteditable=\"true\"]')",((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text()))
 def test_local_assets_exist(self):
  for file in ['dashboard.html','xau_terminal.html','backtest.html','radar.html']:
   for ref in re.findall(r'(?:src|href)="(/static/[^\"]+)"',(ROOT/file).read_text()):self.assertTrue((ROOT/ref.lstrip('/')).is_file(),ref)
 def test_theme_choices_and_safe_persistence(self):
  s=(ROOT/'static/workspace_ui.js').read_text();self.assertIn("['system','light','dark']",s);self.assertIn("catch(_){}",s);self.assertIn("prefers-color-scheme",s)
 def test_modal_accessible_name(self):self.assertIn('aria-labelledby="indicatorTitle"',((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text()))
 def test_execution_remains_disabled(self):self.assertRegex((ROOT/'backtest.html').read_text(),r'id="run-btn" disabled')
if __name__=='__main__':unittest.main()
