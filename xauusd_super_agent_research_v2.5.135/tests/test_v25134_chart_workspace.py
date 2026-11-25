from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class ChartWorkspaceContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.css=(ROOT/'static/chart_controls.css').read_text()
  cls.html=(ROOT/'dashboard.html').read_text()
 def test_container_based_wide_layout(self):
  self.assertIn('container-type:inline-size',self.css);self.assertIn('@container (min-width:640px)',self.css)
 def test_chart_controls_are_still_native(self):
  for call in ["sC('M1',this)","sC('M5',this)","sC('M15',this)","sC('H1',this)",'tgEMA(this)','tgVol(this)','tgLvl(this)']:self.assertIn(call,self.html)
 def test_detail_visible_for_available_chart(self):self.assertIn('#app #cst{display:block}',self.css)
 def test_stale_detail_hidden_when_chart_unavailable(self):self.assertIn('#mid:has(#chart-empty:not([style*="display: none"])) #cst{display:none!important}',self.css)
 def test_button_targets_retained(self):self.assertIn('min-height:44px',self.css)
 def test_current_version_and_safety_notes(self):
  self.assertIn('2.5.144',(ROOT/'build_info.py').read_text());self.assertIn('Execution remains disabled',(ROOT/'archive/START_HERE_v2.5.134.md').read_text())
