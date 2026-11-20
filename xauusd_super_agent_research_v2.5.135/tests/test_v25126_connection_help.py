from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]
class ConnectionHelpContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=(R/'dashboard.html').read_text(); cls.js=(R/'static/connection_help.js').read_text(); cls.css=(R/'static/connection_help.css').read_text()
 def test_native_dialog(self): self.assertIn('<dialog id="diag-panel"',self.html); self.assertIn('</dialog>',self.html)
 def test_dialog_label(self): self.assertIn('aria-labelledby="diag-title" aria-describedby="diag-intro"',self.html)
 def test_explicit_open(self): self.assertIn('id="connectionHelpOpen"',self.html);self.assertIn('aria-haspopup="dialog"',self.html)
 def test_native_fallback(self): self.assertIn("onclick=\"document.getElementById('diag-panel').showModal()\"",self.html)
 def test_close_methods(self): self.assertEqual(self.html.count('<form method="dialog">'),2)
 def test_top_close_focus(self): self.assertIn('class="diag-close" autofocus aria-label="Close connection help"',self.html)
 def test_no_legacy_automatic_overlay(self): self.assertNotIn('getElementById("diag-panel").classList',self.html)
 def test_polite_status(self): self.assertIn('id="diag-msg" role="status" aria-live="polite"',self.html)
 def test_safe_text(self): self.assertIn('message.textContent = text',self.js);self.assertNotIn('innerHTML',self.js)
 def test_no_network(self):
  for token in ['fetch(', 'XMLHttpRequest','WebSocket','sendBeacon']: self.assertNotIn(token,self.js)
 def test_no_persistence(self):
  for token in ['localStorage','sessionStorage','document.cookie']:self.assertNotIn(token,self.js)
 def test_no_timers(self):
  for token in ['setInterval','setTimeout']: self.assertNotIn(token,self.js)
 def test_no_research_mutation(self):
  for token in ['G.', 'execute','order_send','POST','/api/']:self.assertNotIn(token,self.js)
 def test_closed_update_guard(self): self.assertIn('if (dialog.open) refresh()',self.js)
 def test_no_redundant_status_replacement(self): self.assertIn('if (message.textContent !== text)',self.js)
 def test_research_only(self): self.assertIn('Do not enable algorithmic trading just to follow this guide.',self.html)
 def test_no_invented_retry_cadence(self): self.assertNotIn('Retrying every 15s',self.html);self.assertNotIn('automatically every 3 seconds',self.html)
 def test_return_focus(self): self.assertIn('opener.focus({preventScroll: true})',self.js)
 def test_mobile_size_and_focus(self): self.assertIn('min-height:44px',self.css);self.assertIn(':focus-visible',self.css);self.assertIn('100dvh',self.css)
 def test_current_release_guide(self):
  text=(R/'archive/START_HERE_v2.5.126.md').read_text();self.assertIn('complete app',text);self.assertIn('Execution remains disabled',text)
if __name__=='__main__':unittest.main()
