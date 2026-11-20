"""Overview Radar presentation contracts, complemented by browser124.js."""
from pathlib import Path
import unittest,re
R=Path(__file__).resolve().parents[1]
class OverviewRadarContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=(R/'dashboard.html').read_text();cls.js=(R/'static/overview_radar.js').read_text();cls.css=(R/'static/overview_radar.css').read_text()
 def test_named_section(self):self.assertIn('<section class="radar-summary" aria-labelledby="overview-radar-heading">',self.html)
 def test_heading(self):self.assertIn('id="overview-radar-heading">Opportunity Radar</h3>',self.html)
 def test_native_filter_callbacks(self):
  for value in ['ALL','ACTIONABLE','RELEASE']:self.assertIn('onclick="setRadarFilter(\''+value+'\',this)"',self.html)
 def test_filter_group(self):self.assertIn('aria-labelledby="overview-radar-filter-heading"',self.html)
 def test_classifications(self):self.assertIn('research classifications, not permission to trade',self.html)
 def test_score_caveat(self):self.assertIn('Scores are not win probabilities',self.html)
 def test_export_route(self):self.assertIn('href="/api/opportunities/export.csv"',self.html)
 def test_export_scope(self):self.assertIn('full current snapshot, not just this display filter',self.html)
 def test_fallback_hidden(self):
  self.assertIn('id="overview-radar-clear" hidden',self.html);self.assertIn('aria-atomic="true" hidden',self.html)
 def test_export_guard(self):
  self.assertIn("csv.removeAttribute('href')",self.js);self.assertIn('event.preventDefault(); update()',self.js)
 def test_live_feedback(self):self.assertIn('id="overview-radar-summary" role="status"',self.html)
 def test_strict_freshness(self):self.assertIn('isFresh(state?.state) === true',self.js)
 def test_reset_original(self):self.assertIn('all.click(); update(); all.focus({preventScroll: true})',self.js)
 def test_pressed_state(self):self.assertIn("button.setAttribute('aria-pressed', pressed)",self.js)
 def test_empty_variants(self):
  for x in ['No scenarios match this Radar filter','No scenarios in this scanner cycle','Waiting for verified research data']:self.assertIn(x,self.js)
 def test_no_research_side_effects(self):
  for token in ['fetch(', 'setInterval(', 'setTimeout(', 'localStorage','sessionStorage','G.opportunities=','G.signals=','G.sel=','innerHTML']:self.assertNotIn(token,self.js)
 def test_no_numeric_reformatting(self):
  for token in ['parseFloat','toFixed','Number(']:self.assertNotIn(token,self.js)
 def test_css_accessibility(self):
  for token in ['min-height:44px',':focus-visible','overflow-wrap:anywhere','[hidden]']:self.assertIn(token,self.css)
 def test_page_local(self):
  for n in ['radar.html','backtest.html','xau_terminal.html']:self.assertNotIn('overview_radar',(R/n).read_text())
