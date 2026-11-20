from pathlib import Path
import re,unittest
R=Path(__file__).resolve().parents[1]
class MarketSnapshotContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.html=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text());cls.css=(R/'static/market_snapshot.css').read_text()
 def test_named_section(self):self.assertIn('<section id="quote-strip" aria-labelledby="market-snapshot-heading">',self.html)
 def test_heading(self):self.assertIn('<h2 id="market-snapshot-heading">Market snapshot</h2>',self.html)
 def test_mid_label(self):self.assertIn('Mid price · USD',self.html)
 def test_change_baseline(self):self.assertIn('Since prior scan',self.html)
 def test_server_time_label(self):self.assertIn('<span>Server time</span>',self.html)
 def test_time_caveat(self):self.assertIn('Server time is server-local. Session window is a browser-clock timer, not feed health.',self.html)
 def test_six_definitions(self):
  m=re.search(r'<dl class="quote-metrics">(.*?)</dl>',self.html,re.S).group(1);self.assertEqual(m.count('<dt '),6);self.assertEqual(m.count('<dd '),6)
 def test_runtime_ids_unique(self):
  for n in ['pv','pc','bv','av','spv','sesv','kzv','scv','cts']:self.assertEqual(self.html.count('id="'+n+'"'),1)
 def test_native_quote_precision_renderer(self):self.assertIn('d.bid?"$"+d.bid',self.html);self.assertIn('d.ask?"$"+d.ask',self.html)
 def test_neutral_quotes(self):self.assertIn('color:var(--text)!important',self.css)
 def test_no_directions_on_bids(self):self.assertIn('<dd class="tsv" id="bv">',self.html);self.assertIn('<dd class="tsv" id="av">',self.html)
 def test_verified_gate(self):self.assertIn('#feed-banner[data-state="verified"]',self.css)
 def test_missing_not_zero(self):self.assertIn('Missing quotes are not zero prices.',self.html)
 def test_responsive_long_values(self):self.assertIn('overflow-wrap:anywhere',self.css);self.assertIn('@media(max-width:350px)',self.css)
 def test_no_new_script(self):self.assertNotIn('market_snapshot.js',self.html)
 def test_page_local_styles(self):
  for n in ['backtest.html','radar.html','xau_terminal.html']:self.assertNotIn('market_snapshot',(R/n).read_text())
