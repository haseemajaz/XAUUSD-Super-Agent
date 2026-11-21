from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]
class HistoryAndFeedContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text());cls.history=cls.html.split('function addLog(s){',1)[1].split('function rOps(data){',1)[0];cls.ops=cls.html.split('function rOps(data){',1)[1].split('// ── Main fetch',1)[0];cls.js=(R/'static/session_history.js').read_text()
 def test_history_data_is_literal(self):self.assertNotIn('innerHTML',self.history);self.assertIn('el.textContent=String(value',self.history)
 def test_direction_is_not_implicitly_sell(self):self.assertIn('s.direction==="BEARISH"?"sell":"watch"',self.history);self.assertIn('Direction: ',self.history)
 def test_history_prices_are_validated(self):self.assertEqual(self.history.count('signalCardPrice('),3)
 def test_score_range_and_ratio(self):self.assertIn('score>=0&&score<=100',self.history);self.assertIn('ratio!==null&&ratio>0',self.history)
 def test_history_both_caps(self):self.assertIn('G.aLog.length>80',self.history);self.assertIn('for(let i=80;i<items.length;i++)',self.history)
 def test_eviction_focus(self):self.assertIn('session-history-heading")?.focus({preventScroll:true})',self.history)
 def test_explains_retention(self):self.assertIn('Up to 80 recent entries are kept',self.html)
 def test_human_readable_missing(self):self.assertIn("value==='—'?'Not available':value",self.js)
 def test_unverified_metrics_hidden(self):self.assertIn('!stale&&Number.isInteger(requested)',self.ops);self.assertIn('!stale&&typeof duration',self.ops);self.assertIn('Metrics require a verified feed',self.html)
 def test_duration_zero_permitted(self):self.assertIn('duration>=0',self.ops)
 def test_future_age_not_presented(self):self.assertIn('stamp<=now',self.ops)
 def test_signal_list_score_range(self):self.assertIn('validScore=score!==null&&score>=0&&score<=100',self.html)
 def test_current_safety(self):self.assertIn('Execution remains disabled',(R/'archive/START_HERE_v2.5.135.md').read_text())
