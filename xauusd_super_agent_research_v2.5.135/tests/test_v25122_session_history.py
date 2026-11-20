from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]
class SessionHistoryContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.html=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text());cls.css=(R/'static/session_history.css').read_text();cls.js=(R/'static/session_history.js').read_text()
 def test_heading(self):self.assertIn('Session signal history</h3>',self.html)
 def test_scope(self):self.assertIn('not executed trades. Reload clears',self.html)
 def test_described(self):self.assertIn('aria-describedby="session-history-scope session-history-status"',self.html)
 def test_identity_reference(self):self.assertIn('item.xauHistorySignal=s;',self.html)
 def test_original_callback(self):self.assertIn('item.className="ai "+dir;item.onclick=()=>clickS(s);',self.html)
 def test_exact_identity(self):self.assertIn("['name','timeframe','timestamp','signal','entry','sl','tp']",self.js)
 def test_freshness(self):self.assertIn('XauLiveSafety?.isFresh(G.state)===true',self.js)
 def test_native_button(self):self.assertIn("button.type='button'",self.js)
 def test_single_callback(self):self.assertIn('event.stopPropagation();item.click()',self.js)
 def test_disabled_stale(self):self.assertIn('button.disabled=!available',self.js)
 def test_semantic_prices(self):self.assertIn("createElement('dl')",self.js);self.assertIn('Take profit · USD',self.js)
 def test_original_price_strings(self):self.assertNotIn('parseFloat',self.js)
 def test_score(self):self.assertIn('not win probabilities',self.js)
 def test_empty(self):self.assertIn('No session history yet',self.js)
 def test_missing(self):self.assertIn('Missing data is not a confirmed no-signal result',self.js)
 def test_no_network_or_state(self):
  for x in ['fetch(','setInterval','setTimeout','localStorage','sessionStorage','G.aLog=','G.sel=','G.signals=']:self.assertNotIn(x,self.js)
 def test_safe_text(self):self.assertNotIn('innerHTML',self.js);self.assertIn('focus-visible',self.css)
 def test_page_local(self):
  for n in ['radar.html','backtest.html','xau_terminal.html']:self.assertNotIn('session_history',(R/n).read_text())
