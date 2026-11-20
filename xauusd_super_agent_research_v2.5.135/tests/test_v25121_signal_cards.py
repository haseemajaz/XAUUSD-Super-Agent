from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]
class SignalCardContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.html=(R/'dashboard.html').read_text();cls.css=(R/'static/signal_cards.css').read_text();cls.js=(R/'static/signal_cards.js').read_text()
 def test_stylesheet(self):self.assertIn('/static/signal_cards.css',self.html)
 def test_helper(self):self.assertIn('/static/signal_cards.js',self.html)
 def test_explanation(self):self.assertIn('not win probabilities',self.html)
 def test_description(self):self.assertIn('aria-describedby="signal-card-help"',self.html)
 def test_semantic_levels(self):self.assertIn("createElement('dl')",self.js);self.assertIn("createElement('dt')",self.js);self.assertIn("createElement('dd')",self.js)
 def test_usd(self):self.assertIn('Entry · USD',self.js);self.assertIn('Stop loss · USD',self.js);self.assertIn('Take profit · USD',self.js)
 def test_ratio(self):self.assertIn('Risk / reward',self.js)
 def test_original_values(self):self.assertIn('raw.children',self.js);self.assertNotIn('parseFloat',self.js)
 def test_score_label(self):self.assertIn("'Score '+(score.textContent",self.js)
 def test_selected(self):self.assertIn('aria-pressed',self.js);self.assertIn('Selected · Details shown above',self.js)
 def test_direction_match(self):self.assertIn('selected.direction',self.js)
 def test_freshness(self):self.assertIn('XauLiveSafety?.isFresh(G.state)===true',self.js)
 def test_no_new_network(self):
  for x in ['fetch(','XMLHttpRequest','setInterval','setTimeout','localStorage','sessionStorage']:self.assertNotIn(x,self.js)
 def test_no_new_callbacks(self):
  for x in ["addEventListener('click'",'keydown','preventDefault','G.sel=','G.signals=']:self.assertNotIn(x,self.js)
 def test_no_html_injection(self):self.assertNotIn('innerHTML',self.js)
 def test_wide_values(self):self.assertIn('data-card-wide',self.css)
 def test_focus(self):self.assertIn('focus-visible',self.css)
 def test_page_local(self):
  for n in ['radar.html','backtest.html','xau_terminal.html']:self.assertNotIn('signal_cards',(R/n).read_text())
