"""Static contracts for Active selection; browser_selection_refresh.cjs tests behavior."""
from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]
class SelectionRefreshContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text());cls.nav=(R/'static/review_navigation.js').read_text();cls.detail=(R/'static/signal_detail.js').read_text();cls.css=(R/'static/active_observations.css').read_text()
 def test_active_navigation(self):
  self.assertIn('aria-label="Active observation selection"',self.html);self.assertIn('id="active-review-selection" role="status"',self.html)
 def test_active_link_hidden_until_valid(self):self.assertIn('data-review-target="detail" hidden',self.html)
 def test_selection_feedback_is_not_color_only(self):
  self.assertIn("'active-current','Selected for signal detail'",self.html);self.assertIn('data-selected="true"',self.css)
 def test_shared_identity(self):
  self.assertIn("['name','timeframe','timestamp','signal','entry','sl','tp']",self.html);self.assertIn('sameSignal(s,G.sel)',self.html)
 def test_canonical_current_observation(self):self.assertIn('const current=G.signals.find(x=>sameSignal(x,s))',self.html)
 def test_refresh_uses_matching_current_data(self):
  self.assertIn("['direction','confidence','rr','notes','context'].some",self.html);self.assertIn('else rCL(current)',self.html)
 def test_context_identity_survives_value_refresh(self):self.assertIn('key!==lastSelection',self.detail)
 def test_no_new_automatic_navigation(self):self.assertIn("kind === 'detail' && !selection().selected",self.nav);self.assertIn('target.focus({preventScroll: true})',self.nav)
