from pathlib import Path
import re,unittest
R=Path(__file__).resolve().parents[1]
class ChartControlsContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.html=(R/'dashboard.html').read_text();cls.css=(R/'static/chart_controls.css').read_text()
 def test_timeframe_group(self):self.assertIn('role="group" aria-labelledby="chart-timeframe-label"',self.html)
 def test_overlay_group(self):self.assertIn('role="group" aria-labelledby="chart-overlays-label"',self.html)
 def test_native_timeframes(self):self.assertEqual(len(re.findall('type="button" class="ctb',self.html)),4)
 def test_native_toggles(self):self.assertEqual(len(re.findall('type="button" class="togbtn',self.html)),3)
 def test_original_timeframe_handlers(self):
  for tf in ['M1','M5','M15','H1']:self.assertIn('onclick="sC(\''+tf+'\',this)"',self.html)
 def test_original_toggle_handlers(self):
  for h in ['tgEMA','tgVol','tgLvl']:self.assertIn('onclick="'+h+'(this)"',self.html)
 def test_unique_control_ids(self):
  for n in ['chart-hd','cst','chart-timeframe-label','chart-overlays-label','tEMA','tVol','tLvl']:self.assertEqual(self.html.count('id="'+n+'"'),1)
 def test_state_matches_original_class(self):self.assertIn(".togbtn.on .chart-toggle-state::after{content:'On'}",self.css)
 def test_off_text(self):self.assertIn(".chart-toggle-state::after{content:'Off'}",self.css)
 def test_state_decorative_accessible_pressed_retained(self):self.assertEqual(self.html.count('class="chart-toggle-state" aria-hidden="true"'),3);self.assertIn('dashboard_view.js',self.html)
 def test_touch_targets(self):self.assertIn('min-height:44px',self.css);self.assertIn('min-height:76px',self.css)
 def test_chart_preserved(self):self.assertIn('id="cc" role="img"',self.html);self.assertIn('id="lvl-lbs"',self.html);self.assertIn('#chart-area:has(#chart-empty:not(',self.css);self.assertIn('#mid:has(#tEMA:not(.on)) .chart-key',self.css)
 def test_local_css(self):
  for n in ['radar.html','backtest.html','xau_terminal.html']:self.assertNotIn('chart_controls',(R/n).read_text())
 def test_no_new_javascript(self):self.assertNotIn('chart_controls.js',self.html)
 def test_visible_focus(self):self.assertIn('button:focus-visible',self.css)
 def test_chart_not_squeezed(self):self.assertIn('min-height:320px;flex:none',self.css);self.assertIn('#app #mid{height:auto',self.css)
