from pathlib import Path
import unittest,re
R=Path(__file__).resolve().parents[1]
class StrategyFilterContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.html=(R/'dashboard.html').read_text();cls.css=(R/'static/strategy_filters.css').read_text();cls.js=(R/'static/strategy_filters.js').read_text()
 def test_named_section(self):self.assertIn('id="strategy-filters" aria-labelledby="strategy-filter-heading"',self.html)
 def test_named_group(self):self.assertIn('role="group" aria-label="Signal list strategy filters"',self.html)
 def test_original_callbacks(self):
  for k in ['ALL','S1','S2','S3','S4','SMC','BW','VOL','KZ','FIB','PROB']:self.assertIn('onclick="fS(\''+k+'\',this)"',self.html)
 def test_original_count(self):self.assertEqual(len(re.findall(r'<button class="stab',self.html)),11)
 def test_native_actions(self):
  for k in ['prev','next']:self.assertIn('type="button" id="strategy-'+k+'"',self.html)
 def test_fallback_hidden(self):self.assertIn('id="strategy-scroll-actions" hidden',self.html);self.assertIn('#strategy-scroll-actions[hidden]',self.css)
 def test_boundary_semantics(self):self.assertIn("setAttribute('aria-disabled'",self.js);self.assertIn("getAttribute('aria-disabled')==='true'",self.js)
 def test_focus_reveal(self):self.assertIn("addEventListener('focusin'",self.js);self.assertIn('reveal(b)',self.js)
 def test_selection_reveal(self):self.assertIn("reveal(rail.querySelector('.stab.active'))",self.js)
 def test_no_outer_scroll(self):self.assertNotIn('scrollIntoView',self.js);self.assertIn('rail.scrollLeft',self.js)
 def test_no_research_operations(self):self.assertNotRegex(self.js,r'fetch\s*\(|localStorage|sessionStorage|setInterval|\bG\.|\bfS\(|\.click\(')
 def test_no_markup_injection(self):self.assertNotIn('innerHTML',self.js);self.assertIn('hint.textContent=text',self.js)
 def test_resize_fallback(self):self.assertIn('ResizeObserver',self.js);self.assertIn("addEventListener('resize',sync)",self.js)
 def test_no_motion_dependency(self):self.assertIn("behavior:'auto'",self.js);self.assertIn('transition:none',self.css)
 def test_visible_track_targets(self):self.assertIn('scrollbar-width:thin',self.css);self.assertIn('min-width:44px',self.css)
 def test_local_assets(self):
  for n in ['radar.html','backtest.html','xau_terminal.html']:self.assertNotIn('strategy_filters',(R/n).read_text())
