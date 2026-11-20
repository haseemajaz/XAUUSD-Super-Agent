from pathlib import Path
import unittest,re
R=Path(__file__).resolve().parents[1]
class SignalListContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.html=(R/'dashboard.html').read_text();cls.css=(R/'static/signal_list.css').read_text();cls.js=(R/'static/signal_list.js').read_text()
 def test_named_section(self):self.assertIn('<section id="signal-list-panel" aria-labelledby="signal-list-heading">',self.html)
 def test_native_buttons(self):self.assertEqual(len(re.findall(r'<button type="button" class="tftab',self.html)),5)
 def test_existing_timeframe_handlers(self):
  for tf in ['ALL','M1','M5','M15','H1']:self.assertIn('onclick="sL(\''+tf+'\',this)"',self.html)
 def test_count_ids_retained(self):
  for n in ['cA','c1','c5','c15','cH','ssct','siglist','sigwrap']:self.assertEqual(self.html.count('id="'+n+'"'),1)
 def test_filter_group(self):self.assertIn('role="group" aria-label="Signal list timeframe filters"',self.html)
 def test_heading(self):self.assertIn('>Research signals</h3>',self.html);self.assertIn('16px/1.5',self.css)
 def test_live_summary(self):self.assertIn('id="signal-filter-summary" role="status" hidden',self.html);self.assertIn('if(summary.textContent!==next)',self.js)
 def test_clear_fallback(self):self.assertIn('aria-label="Clear signal list filters" hidden',self.html)
 def test_clear_uses_existing_handlers(self):self.assertIn('allTF.click()',self.js);self.assertIn('allStrategies.click()',self.js);self.assertNotIn('G.aTF=',self.js);self.assertNotIn('G.aStrat=',self.js)
 def test_clear_focus_recovery(self):self.assertIn('allTF?.focus({preventScroll:true})',self.js)
 def test_freshness_gate(self):self.assertIn('XauLiveSafety?.isFresh(state?.state)===true',self.js)
 def test_distinct_states(self):
  for t in ['Waiting for verified research data','No signals match these list filters','No signals in this scanner cycle']:self.assertIn(t,self.js)
 def test_no_data_or_execution_operations(self):self.assertNotRegex(self.js,r'fetch\s*\(|localStorage|sessionStorage|setInterval|\.sort\(|filter\(|G\.cTF\s*=|G\.sel\s*=')
 def test_literal_text(self):self.assertNotIn('innerHTML',self.js);self.assertIn('heading.textContent=title',self.js)
 def test_existing_limit_disclosed(self):self.assertIn('Only the first 30 matching signals',self.html);self.assertIn('list.querySelectorAll(\'.sc\').length',self.js)
 def test_page_local_assets(self):
  for n in ['radar.html','backtest.html','xau_terminal.html']:self.assertNotIn('signal_list',(R/n).read_text())
