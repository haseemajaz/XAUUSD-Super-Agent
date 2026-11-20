"""Presentation contracts; runtime navigation behavior is covered in browser123.js."""
from pathlib import Path
import unittest
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
class Elements(HTMLParser):
 def __init__(self,html):
  super().__init__();self.nodes=[];self.feed(html)
 def handle_starttag(self,tag,attrs):self.nodes.append((tag,dict(attrs)))
class ReviewNavigationContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=(ROOT/'dashboard.html').read_text();cls.nodes=Elements(cls.html).nodes
  cls.js=(ROOT/'static/review_navigation.js').read_text();cls.css=(ROOT/'static/review_navigation.css').read_text()
 def test_three_unique_destinations(self):
  for id in ['signal-detail-heading','signal-list-heading','session-history-heading']:
   nodes=[a for t,a in self.nodes if a.get('id')==id];self.assertEqual(len(nodes),1);self.assertEqual(nodes[0].get('tabindex'),'-1')
 def test_native_links_and_valid_fragments(self):
  ids={a.get('id') for t,a in self.nodes}
  for t,a in self.nodes:
   if 'data-review-target' in a:self.assertEqual(t,'a');self.assertIn(a['href'][1:],ids)
 def test_detail_links_wait_for_verified_selection(self):
  links=[a for t,a in self.nodes if a.get('data-review-target')=='detail'];self.assertEqual(len(links),3)
  self.assertTrue(all('hidden' in a for a in links))
 def test_history_fallback_not_dead(self):
  self.assertTrue(all('hidden' in a for t,a in self.nodes if a.get('data-review-target')=='history'))
 def test_semantic_navigation_names(self):
  self.assertEqual({a.get('aria-label') for t,a in self.nodes if t=='nav' and a.get('class') in ['review-jump','review-return']},{'Continue reviewing','Research signal selection','History selection'})
 def test_atomic_selection_feedback(self):
  for id in ['signal-review-selection']:
   n=next(a for t,a in self.nodes if a.get('id')==id);self.assertEqual(n.get('role'),'status');self.assertEqual(n.get('aria-atomic'),'true')
  history=next(a for t,a in self.nodes if a.get('id')=='history-review-selection');self.assertNotIn('aria-live',history)
 def test_exact_identity(self):self.assertIn("['name', 'timeframe', 'timestamp', 'signal', 'entry', 'sl', 'tp']",self.js)
 def test_strict_freshness(self):self.assertIn('isFresh(state?.state) === true',self.js)
 def test_click_time_guard(self):self.assertIn("kind === 'detail' && !selection().selected",self.js)
 def test_original_tab_activation(self):self.assertIn('historyTab.click()',self.js)
 def test_focus_and_opt_in_scroll(self):self.assertIn('target.focus({preventScroll: true})',self.js);self.assertIn("behavior: 'instant'",self.js)
 def test_modified_clicks(self):self.assertIn('event.metaKey || event.ctrlKey || event.shiftKey || event.altKey',self.js)
 def test_no_requests_timers_storage_or_research_writes(self):
  for token in ['fetch(', 'setInterval(', 'setTimeout(', 'localStorage', 'sessionStorage', 'G.sel=', 'G.signals=', 'G.state=', 'innerHTML']:
   self.assertNotIn(token,self.js)
 def test_safe_text_and_idempotence(self):self.assertIn('node.textContent !== value',self.js)
 def test_theme_and_focus(self):self.assertIn('var(--panel)',self.css);self.assertIn(':focus-visible',self.css);self.assertIn('min-height:44px',self.css)
 def test_page_local(self):
  for n in ['radar.html','backtest.html','xau_terminal.html']:self.assertNotIn('review_navigation',(ROOT/n).read_text())
