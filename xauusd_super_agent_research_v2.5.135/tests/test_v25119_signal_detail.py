from pathlib import Path
import re,unittest
R=Path(__file__).resolve().parents[1]
class SignalDetailContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.html=(R/'dashboard.html').read_text();cls.css=(R/'static/signal_detail.css').read_text();cls.js=(R/'static/signal_detail.js').read_text()
 def test_named_section(self):self.assertIn('<section id="btcard" aria-labelledby="signal-detail-heading">',self.html)
 def test_heading(self):self.assertIn('id="signal-detail-heading">Signal detail',self.html)
 def test_price_units(self):
  for s in ['Entry · USD','Stop loss · USD','Take profit · USD']:self.assertIn(s,self.html)
 def test_direction_arrows_removed(self):self.assertNotIn('Stop Loss ↓',self.html);self.assertNotIn('Take Profit ↑',self.html)
 def test_semantic_definitions(self):
  m=re.search(r'<dl class="lgrid">(.*?)</dl>',self.html,re.S).group(1);self.assertEqual(m.count('<dt '),5);self.assertEqual(m.count('<dd '),5)
 def test_runtime_ids_unique(self):
  for n in ['btcard','bpill','bname','bstrat','lv-e','lv-s','lv-t','lv-r','lv-f','cnfp','cnfb','bnotes','bcontext']:self.assertEqual(self.html.count('id="'+n+'"'),1)
 def test_score_caveat(self):self.assertIn('not a calibrated win probability',self.html)
 def test_research_caveat(self):self.assertIn('not an order or trade approval. Execution disabled.',self.html)
 def test_native_context(self):self.assertIn('<details id="signal-full-context" hidden><summary>Full research context</summary>',self.html)
 def test_context_text_safe(self):self.assertIn('setText(context,full)',self.js);self.assertNotIn('innerHTML',self.js)
 def test_full_context_not_retruncated(self):self.assertNotIn('substring',self.js);self.assertNotIn('slice(',self.js)
 def test_states(self):
  for s in ['unavailable','selected','empty','No research signal selected','Missing data is not a no-signal result']:self.assertIn(s,self.js)
 def test_existing_freshness(self):self.assertIn('XauLiveSafety?.isFresh(state?.state)===true',self.js)
 def test_no_external_effects(self):
  for s in ['fetch(','localStorage','sessionStorage','setInterval','setTimeout','G.sel=','state.sel=']:self.assertNotIn(s,self.js)
 def test_observer_not_polling(self):self.assertIn('MutationObserver',self.js);self.assertIn("attributeFilter:['class']",self.js)
 def test_context_and_fallback(self):self.assertIn('key!==lastSelection',self.js);self.assertIn('#btcard[data-detail-state] #bcontext',self.css)
 def test_long_levels(self):self.assertIn("textContent.length>18",self.js);self.assertIn('signal-wide .lgrid',self.css);self.assertIn('overflow-wrap:anywhere',self.css)
 def test_page_local(self):
  for n in ['backtest.html','radar.html','xau_terminal.html']:self.assertNotIn('signal_detail',(R/n).read_text())
