from pathlib import Path
import unittest,re
R=Path(__file__).resolve().parents[1]
class NavigationReadabilityContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.pages={n:(R/n).read_text() for n in ['dashboard.html','radar.html','backtest.html','xau_terminal.html']};cls.css=(R/'static/navigation_readability.css').read_text();cls.js=(R/'static/account_summary.js').read_text();cls.accountcss=(R/'static/account_summary.css').read_text()
 def test_local_stylesheet_on_all_routes(self):
  for p in self.pages.values():self.assertEqual(p.count('/static/navigation_readability.css'),1)
 def test_full_chart_accessible_name(self):
  for p in self.pages.values():self.assertIn('aria-label="Chart studio"',p)
 def test_full_radar_accessible_name(self):
  for p in self.pages.values():self.assertIn('aria-label="Radar lab"',p)
 def test_compact_labels_decorative(self):
  for p in self.pages.values():self.assertIn('hidden aria-hidden="true">Chart</span>',p);self.assertIn('hidden aria-hidden="true">Radar</span>',p)
 def test_css_failure_full_label_fallback(self):
  for p in self.pages.values():self.assertIn('class="ws-link-full">Chart studio</span>',p);self.assertIn('class="ws-link-full">Radar lab</span>',p)
 def test_compact_breakpoint(self):self.assertIn('@media(max-width:480px)',self.css)
 def test_no_small_font_workaround(self):self.assertNotIn('font-size',self.css)
 def test_single_line_targets(self):self.assertIn('min-height:44px',self.css);self.assertIn('white-space:nowrap',self.css)
 def test_focus_visible(self):self.assertIn(':focus-visible',self.css);self.assertIn('outline:3px',self.css)
 def test_overview_skip_link(self):self.assertIn('class="ws-skip" href="#main"',self.pages['dashboard.html']);self.assertNotIn('class="skip-link"',self.pages['dashboard.html']);self.assertLess(self.pages['dashboard.html'].index('class="ws-skip"'),self.pages['dashboard.html'].index('<nav class="ws-nav"'))
 def test_overview_main_focus_target(self):self.assertIn('<div id="main" role="main" tabindex="-1">',self.pages['dashboard.html']);self.assertEqual(self.pages['dashboard.html'].count('role="main"'),1)
 def test_privacy_disclosure_expanded_state(self):self.assertIn('aria-controls="accountAmounts" aria-expanded="true"',self.pages['dashboard.html']);self.assertIn("button.setAttribute('aria-expanded',String(!masked))",self.js)
 def test_privacy_no_pressed_action_ambiguity(self):self.assertNotIn('aria-pressed',self.js);self.assertIn('[aria-expanded=false]',self.accountcss)
 def test_account_heading_override(self):self.assertIn('font:700 16px/1.5 var(--font-ui)!important',self.accountcss)
