"""Presentation-only controls; browser canvas/layout checks in release evidence."""
from pathlib import Path
import subprocess,unittest
R=Path(__file__).resolve().parents[1]
class PresentationTests(unittest.TestCase):
 def source(self):return ((R/'xau_terminal.html').read_text()+(R/'static/terminal_page.js').read_text())
 def lower(self,body):
  s=self.source();fn=s[s.index('const LOWER_STUDIES='):s.index('function renderIndicatorLists()')]
  setup="const assert=require('assert'),S={indicators:new Set(),charts:[{draw(){draws++}}]};let draws=0,renders=0,saves=0;function renderIndicatorLists(){renders++;normalizeStudySelection()}function saveWorkspace(){saves++}"
  p=subprocess.run(['node','-e',setup+fn+body],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr)
 def test_none_default(self):self.lower("assert.equal(currentLowerStudy(),'none')")
 def test_existing_volume_precedence_preserved(self):self.lower("S.indicators=new Set(['rsi','volume','ema20']);normalizeStudySelection();assert.deepEqual([...S.indicators],['volume','ema20'])")
 def test_existing_rsi_precedence_preserved(self):self.lower("S.indicators=new Set(['atr','macd','rsi']);assert.equal(normalizeStudySelection(),'rsi');assert.equal(S.indicators.size,1)")
 def test_each_lower_exclusive(self):self.lower("for(const id of LOWER_STUDIES){setLowerStudy(id);assert.equal(currentLowerStudy(),id);assert.equal(S.indicators.size,1)}")
 def test_none_removes_lower_only(self):self.lower("S.indicators=new Set(['ema20','bb','volume']);setLowerStudy('none');assert.deepEqual([...S.indicators],['ema20','bb'])")
 def test_invalid_selection_ignored(self):self.lower("S.indicators.add('volume');setLowerStudy('unknown');assert.equal(currentLowerStudy(),'volume');assert.equal(saves,0)")
 def test_selection_redraws_and_saves(self):self.lower("setLowerStudy('rsi');assert.equal(draws,1);assert.equal(renders,1);assert.equal(saves,1)")
 def test_normalization_does_not_save(self):self.lower("S.indicators=new Set(['rsi','volume']);normalizeStudySelection();assert.equal(saves,0)")
 def test_overlay_selection_preserved(self):self.lower("S.indicators=new Set(['ema20','ema50','sma200','bb','vwap','volume']);setLowerStudy('atr');assert.equal(S.indicators.size,6);assert(S.indicators.has('vwap'))")
 def test_lower_selector_named_and_bound(self):
  s=self.source();self.assertIn('for="lowerStudySelect"',s);self.assertIn('onchange="setLowerStudy(this.value)"',s)
 def test_tabs_have_relationships(self):
  s=self.source()
  for id in ['market','indicators','objects','alerts','data']:
   self.assertIn(f'aria-controls="pane-{id}"',s);self.assertIn(f'aria-labelledby="tab-{id}"',s)
 def test_tabs_support_navigation_keys(self):
  s=self.source()
  for key in ['ArrowLeft','ArrowRight','Home','End']:self.assertIn(f"e.key==='{key}'",s)
 def test_panel_states_separate_by_viewport(self):
  s=self.source();self.assertIn('desktopPanelOpen=true,mobilePanelOpen=false',s);self.assertIn("desktopPanelQuery.addEventListener('change',syncPanelView)",s)
 def test_data_and_alert_open_panel(self):
  s=self.source();self.assertIn("function showCandleData(){selectPane('data');setPanelOpen(true)",s);self.assertIn('function addAlertAtLast(){setPanelOpen(true)',s)
 def test_legend_measured_before_plot(self):
  s=self.source();self.assertIn('this.legend(this.range());const c=this.ctx,g=this.geom()',s);self.assertIn("offsetTop+this.el.querySelector('.legend').offsetHeight+16",s);self.assertIn('BB 20, 2',s)
 def test_missing_legend_value_not_zero(self):self.assertIn("v==null?'—':fmt(v)",self.source())
 def test_bollinger_in_plot_extent(self):self.assertIn("for(const arr of [this.calc.bbL,this.calc.bbU])",self.source())
 def test_shared_appearance_accessible(self):
  for name in ['dashboard.html','xau_terminal.html','radar.html','backtest.html']:
   s=(R/name).read_text();self.assertIn('class="ws-theme-label">Appearance</span>',s);self.assertIn('id="workspaceTheme" aria-label="Appearance"',s)
if __name__=='__main__':unittest.main()
