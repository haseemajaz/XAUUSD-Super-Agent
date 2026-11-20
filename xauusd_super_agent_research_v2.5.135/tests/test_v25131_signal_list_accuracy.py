"""Signal-list display contracts; browser_signal_list_accuracy.cjs exercises behavior."""
from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]
class SignalListAccuracy(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text());cls.js=(R/'static/signal_cards.js').read_text();cls.css=(R/'static/signal_cards.css').read_text()
 def test_missing_price_not_zero(self):
  self.assertIn('if(n===null||n<=0)return "—";',self.html)
  self.assertIn('if(n<0.005)return "< $0.01";',self.html)
 def test_nonfinite_values_rejected(self):self.assertIn('Number.isFinite(n)?n:null',self.html)
 def test_missing_values_explicit(self):self.assertIn("formatted==='—'?'Not available':formatted",self.js)
 def test_missing_style(self):self.assertIn('signal-value-missing',self.css)
 def test_current_identity_matches_selection(self):self.assertIn('sameSignal(card.xauSignal,selected)',self.js);self.assertIn('card.xauSignal.direction===selected.direction',self.js)
 def test_render_signature_includes_freshness(self):self.assertIn('JSON.stringify([fresh,G.aTF,G.aStrat,sigs.length,uniq.length,shown])',self.html)
 def test_current_card_payload_is_attached(self):self.assertIn('card.xauSignal=shown[i]',self.html)
 def test_restores_focus_only_for_matching_card(self):self.assertIn('sameSignal(card.xauSignal,focusSignal)',self.html);self.assertIn('focus({preventScroll:true})',self.html)
 def test_ratio_text_escaped(self):self.assertIn('esc(String(s.rr))',self.html)
 def test_score_text_escaped(self):self.assertIn('esc(String(s.confidence))',self.html)
