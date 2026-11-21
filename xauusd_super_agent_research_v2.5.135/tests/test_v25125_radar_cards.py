from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]
class RadarCardContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text());cls.js=(R/'static/radar_cards.js').read_text();cls.css=(R/'static/radar_cards.css').read_text()
 def test_safe_raw_id(self):self.assertIn('data-radar-id="${esc(typeof o.id==="string"?o.id:"")}"',self.html)
 def test_semantic_heading(self):self.assertIn("createElement('h4')",self.js)
 def test_labelled_ranking(self):self.assertIn("'Grade ' + parts[0] + ' · Score '",self.js)
 def test_ranking_caveat(self):self.assertIn('not win probabilities or trade approval',self.js)
 def test_semantic_levels(self):self.assertIn("createElement('dl')",self.js);self.assertIn("createElement('dt')",self.js)
 def test_target_split_and_fallback(self):self.assertIn("indexOf(' · ')",self.js);self.assertIn('Target · USD / risk–reward',self.js)
 def test_units(self):
  for x in ['Entry zone · USD','Trigger · USD','Invalidation · USD','Distance · ATR','ETA estimate · candles']:self.assertIn(x,self.js)
 def test_no_numeric_reformatting(self):
  for x in ['parseFloat','toFixed','Number(']:self.assertNotIn(x,self.js)
 def test_context_native(self):self.assertIn("createElement('details')",self.js);self.assertIn("createElement('summary')",self.js)
 def test_context_all_eight(self):self.assertIn('chips.length === 8',self.js);self.assertIn('Research context · 8 fields',self.js)
 def test_unique_id_only(self):self.assertIn('count === 1',self.js);self.assertIn('valid.has(id)',self.js)
 def test_bounded_state(self):self.assertIn('expanded.delete(id)',self.js);self.assertIn('expanded.clear()',self.js)
 def test_strict_freshness(self):self.assertIn('isFresh(G?.state) === true',self.js)
 def test_focus_not_stolen(self):self.assertIn('document.activeElement === document.body',self.js);self.assertIn('preventScroll: true',self.js)
 def test_focus_pointer_and_blur(self):self.assertIn("'pointerdown'",self.js);self.assertIn("'blur'",self.js)
 def test_no_research_side_effects(self):
  for x in ['fetch(', 'setInterval(', 'setTimeout(', 'localStorage','sessionStorage','G.sel=','G.opportunities=','innerHTML']:self.assertNotIn(x,self.js)
 def test_focus_and_size(self):self.assertIn(':focus-visible',self.css);self.assertIn('min-height:44px',self.css)
 def test_current_guide(self):
  t=(R/'archive/START_HERE_v2.5.125.md').read_text();self.assertIn('complete app',t);self.assertIn('SETUP_WINDOWS.bat',t);self.assertIn('not a standalone compiled Windows installer',t)
 def test_readme_entry(self):self.assertIn('Current delivery — v2.5.138',(R/'README.md').read_text())
 def test_page_local(self):
  for x in ['radar.html','backtest.html','xau_terminal.html']:self.assertNotIn('radar_cards',(R/x).read_text())
