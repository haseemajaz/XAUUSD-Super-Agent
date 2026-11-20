from pathlib import Path
import re,unittest
R=Path(__file__).resolve().parents[1]
class CategoryContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.html=(R/'dashboard.html').read_text();cls.css=(R/'static/signal_categories.css').read_text()
 def test_native_details(self):self.assertIn('<details id="pattern-activity">',self.html)
 def test_summary(self):self.assertIn('<summary><span>Signal categories</span>',self.html)
 def test_total_unique(self):self.assertEqual(self.html.count('id="ptot"'),1)
 def test_sixteen_items(self):self.assertEqual(self.html.count('class="pp" role="listitem"'),16)
 def test_all_runtime_ids(self):
  for k in ['s1','s2','s3','s4','ch','ca','sr','sm','ind','bw','vol','sess','kz','fib','htf','prob']:self.assertEqual(self.html.count('id="p-'+k+'"'),1)
 def test_bad_aliases_removed(self):
  for k in ['in','vo','se']:self.assertNotIn('id="p-'+k+'"',self.html)
 def test_full_labels(self):
  for label in ['Candlestick patterns','Higher-timeframe bias','Indicators','Bill Williams','Session']:self.assertIn(label,self.html)
 def test_scope(self):self.assertIn('full verified signal snapshot, not chart or list filters',self.html)
 def test_not_approval(self):self.assertIn('Not probabilities or trade approvals',self.html)
 def test_unavailable_not_zero(self):self.assertIn('unavailable, not a confirmed zero',self.html)
 def test_verified_gate(self):self.assertIn('#feed-banner[data-state="verified"]',self.css)
 def test_hidden_until_verified(self):self.assertIn('#pattern-activity #ptot,#pattern-scope,#pattern-activity #pbar{display:none}',self.css)
 def test_wrapped_grid(self):self.assertIn('grid-template-columns:repeat(auto-fit',self.css);self.assertIn('overflow:visible',self.css)
 def test_long_values(self):self.assertIn('overflow-wrap:anywhere',self.css);self.assertIn('16px/1.5',self.css)
 def test_no_script(self):self.assertNotIn('signal_categories.js',self.html)
 def test_local_styles(self):
  for n in ['backtest.html','radar.html','xau_terminal.html']:self.assertNotIn('signal_categories',(R/n).read_text())
