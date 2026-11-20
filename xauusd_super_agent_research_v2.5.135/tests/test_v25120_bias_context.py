from pathlib import Path
import re,unittest
R=Path(__file__).resolve().parents[1]
class BiasContextContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.html=(R/'dashboard.html').read_text();cls.css=(R/'static/bias_context.css').read_text();cls.js=(R/'static/bias_context.js').read_text()
 def test_named_context(self):self.assertIn('<section id="bias-overview" aria-labelledby="bias-context-heading">',self.html)
 def test_context_heading(self):self.assertIn('>Directional context</h3>',self.html)
 def test_action_heading(self):self.assertIn('>Open chart timeframe</h4>',self.html)
 def test_four_native_buttons(self):self.assertEqual(len(re.findall(r'<button type="button" class="tfc"',self.html)),4)
 def test_original_callback(self):
  for tf in ['M1','M5','M15','H1']:self.assertIn('onclick="selTF(\''+tf+'\')"',self.html)
 def test_unique_runtime_ids(self):
  for tf in ['M1','M5','M15','H1']:
   for p in ['tsg-','tcnt-']:self.assertEqual(self.html.count('id="'+p+tf+'"'),1)
 def test_named_group(self):self.assertIn('aria-labelledby="bias-timeframe-heading" aria-describedby="bias-scope"',self.html)
 def test_full_snapshot_scope(self):self.assertIn('full verified signal snapshot, not list filters',self.html)
 def test_non_approval(self):self.assertIn('context, not trade approval',self.html)
 def test_existing_bias_classification(self):self.assertIn("legacy.classList.contains('bull')",self.js);self.assertIn("legacy.classList.contains('bear')",self.js)
 def test_existing_freshness(self):self.assertIn('XauLiveSafety?.isFresh(state?.state)===true',self.js)
 def test_unknown_not_zero(self):self.assertIn("fresh?String(rows.length):'—'",self.js);self.assertIn('Missing data is not a confirmed zero',self.js)
 def test_verified_empty(self):self.assertIn('No directional signals',self.js)
 def test_pressed_state(self):self.assertIn("state?.cTF===tf",self.js);self.assertIn("aria-pressed",self.js)
 def test_no_api_state_mutation(self):
  for x in ['fetch(','localStorage','sessionStorage','setInterval','setTimeout','G.cTF=','G.sel=','preventDefault','addEventListener(\'click\'']:self.assertNotIn(x,self.js)
 def test_native_only_keyboard(self):self.assertNotIn('keydown',self.js);self.assertIn('focus-visible',self.css)
 def test_no_markup_injection(self):self.assertNotIn('innerHTML',self.js);self.assertIn('node.textContent=value',self.js)
 def test_page_local(self):
  for n in ['backtest.html','radar.html','xau_terminal.html']:self.assertNotIn('bias_context',(R/n).read_text())
