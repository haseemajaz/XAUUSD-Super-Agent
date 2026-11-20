from pathlib import Path
import re,unittest
R=Path(__file__).resolve().parents[1]
class AccountSummaryContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=(R/'dashboard.html').read_text();cls.css=(R/'static/account_summary.css').read_text();cls.js=(R/'static/account_summary.js').read_text();cls.panel=cls.html.split('<section id="acct"')[1].split('</section>')[0]
 def test_named_region(self):self.assertIn('aria-labelledby="account-heading"',self.panel);self.assertIn('>Account snapshot</h3>',self.panel)
 def test_associated_values(self):self.assertEqual(self.panel.count('<dt '),4);self.assertEqual(self.panel.count('<dd '),4);self.assertIn('<dl class="agrid"',self.panel)
 def test_existing_value_ids_retained(self):
  for n in ['ac-b','ac-e','ac-p','ac-f']:self.assertEqual(self.html.count('id="'+n+'"'),1)
 def test_privacy_native_button(self):self.assertIn('type="button" id="accountPrivacy"',self.panel);self.assertIn('aria-expanded="true" hidden',self.panel)
 def test_missing_script_safe_fallback(self):self.assertIn('hidden>Hide</button>',self.panel);self.assertNotIn('id="accountAmounts" hidden',self.panel)
 def test_mask_hidden_and_display_none(self):self.assertIn('amounts.hidden=masked',self.js);self.assertIn("amounts.style.display=masked?'none':''",self.js)
 def test_accurate_control_name(self):self.assertIn("masked?'Show account amounts':'Hide account amounts'",self.js)
 def test_reload_limitation_visible(self):self.assertIn('This resets on reload.',self.panel)
 def test_no_data_or_storage_operations(self):
  self.assertNotRegex(self.js,r'fetch\s*\(|localStorage|sessionStorage|rAcc\s*\(|innerHTML|textContent\s*=\s*acc')
 def test_readable_layout(self):self.assertIn('repeat(2,minmax(0,1fr))',self.css);self.assertIn('14px/1.5',self.css);self.assertIn('16px/1.5',self.css);self.assertIn('overflow-wrap:anywhere',self.css);self.assertIn('account-wide',self.css);self.assertIn('new MutationObserver(fitAmounts)',self.js)
 def test_touch_and_focus(self):self.assertIn('min-height:44px',self.css);self.assertIn(':focus-visible',self.css)
 def test_page_local_assets(self):
  for n in ['backtest.html','radar.html','xau_terminal.html']:self.assertNotIn('account_summary',(R/n).read_text())
