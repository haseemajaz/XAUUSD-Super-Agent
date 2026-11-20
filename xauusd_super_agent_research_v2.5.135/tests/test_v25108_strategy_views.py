"""Presentation-only strategy card contracts; browser suite exercises the real DOM."""
from pathlib import Path
from html.parser import HTMLParser
import unittest,subprocess
ROOT=Path(__file__).resolve().parents[1]
class Tags(HTMLParser):
 def __init__(self):super().__init__();self.tags=[]
 def handle_starttag(self,t,a):self.tags.append((t,dict(a)))
class StrategyViews(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=(ROOT/'backtest.html').read_text();cls.js=(ROOT/'static/analytics_strategy.js').read_text();cls.css=(ROOT/'static/analytics_readability.css').read_text();p=Tags();p.feed(cls.html);cls.tags=p.tags
 def attrs(self,id):return next(a for t,a in self.tags if a.get('id')==id)
 def test_new_assets_page_local(self):
  for asset in ['analytics_strategy.js','analytics_readability.css']:
   self.assertIn('/static/'+asset,self.html)
   for file in ['dashboard.html','radar.html','xau_terminal.html']:self.assertNotIn(asset,(ROOT/file).read_text())
 def test_native_buttons(self):self.assertEqual([t for t,a in self.tags if a.get('id') in ['strategyTableBtn','strategyCardsBtn']],['button','button'])
 def test_fallback_table_selected(self):self.assertEqual(self.attrs('strategyTableBtn')['aria-pressed'],'true');self.assertNotIn('hidden',self.attrs('strategyTableView'))
 def test_unavailable_asset_controls_hidden(self):self.assertIn('hidden',self.attrs('strategyViewControls'));self.assertIn('hidden',self.attrs('strategyCardsView'))
 def test_control_relationships(self):
  for view in ['Table','Cards']:self.assertEqual(self.attrs('strategy'+view+'Btn')['aria-controls'],'strategy'+view+'View')
 def test_named_group(self):self.assertEqual(self.attrs('strategyViewControls')['role'],'group');self.assertIn('aria-label',self.attrs('strategyViewControls'))
 def test_live_status(self):self.assertEqual(self.attrs('strategyViewStatus')['role'],'status')
 def test_table_headers(self):self.assertEqual(len([a for t,a in self.tags if t=='th' and a.get('scope')=='col']),7)
 def test_named_cards_region(self):self.assertEqual(self.attrs('strategyCardsView')['aria-labelledby'],'strategyHeading')
 def test_scroll_hint(self):self.assertIn('Scroll horizontally to see all columns.',self.html);self.assertIn('aria-describedby="strategyTableHint"',self.html)
 def test_original_table_body(self):self.assertEqual(self.html.count('id="strat-tbody"'),1)
 def test_exact_display_fields(self):
  for c,label in [(1,'Trades'),(2,'Win Rate'),(4,'Total R'),(5,'Avg R/trade'),(6,'Observed R')]:self.assertIn("column:"+str(c)+",label:'"+label+"'",self.js)
 def test_no_business_or_network_access(self):
  for code in ['fetch(','.by_strategy','localStorage','sessionStorage','S.','G.','loadResults(','toFixed(','Math.','setInterval(']:self.assertNotIn(code,self.js)
 def test_safe_text_only(self):self.assertNotIn('innerHTML',self.js);self.assertNotIn('outerHTML',self.js);self.assertIn('heading.textContent=item.name',self.js)
 def test_mutation_source_scoped(self):self.assertIn('.observe(rows,{',self.js);self.assertIn('row.cells.length===7',self.js)
 def test_unchanged_signature_guard(self):self.assertIn('if(next===signature)return',self.js);self.assertIn('if(status.textContent!==text)',self.js)
 def test_mobile_initial_choice_only(self):self.assertEqual(self.js.count('matchMedia'),1);self.assertNotIn("addEventListener('resize'",self.js)
 def test_no_keyboard_override(self):self.assertNotIn('keydown',self.js);self.assertNotIn('.focus(',self.js)
 def test_semantic_definition_lists(self):
  for tag in ['article','h3','dl','dt','dd']:self.assertIn("createElement('"+tag+"')",self.js)
 def test_touch_and_focus(self):self.assertIn('min-height:44px',self.css);self.assertIn('min-width:72px',self.css);self.assertIn(':focus-visible',self.css)
 def test_hidden_strong_contract(self):self.assertIn('[hidden]{display:none!important}',self.css)
 def test_long_values_and_grids(self):self.assertIn('overflow-wrap:anywhere',self.css);self.assertIn('minmax(0,1fr)',self.css)
 def test_narrow_long_values_full_width(self):self.assertIn('text.length>10',self.js);self.assertIn('.strategy-card-long{grid-column:1/-1}',self.css)
 def test_script_syntax(self):self.assertEqual(subprocess.run(['node','--check',str(ROOT/'static/analytics_strategy.js')],capture_output=True).returncode,0)
if __name__=='__main__':unittest.main()
