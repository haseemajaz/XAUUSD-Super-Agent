"""Presentation-only indicator cards: actual helpers, not formula replacements."""
import json,re,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class IndicatorPresentation(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.s=((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text());cls.css=(ROOT/'static/workspace_ui.css').read_text()
  constants=cls.s[cls.s.index('const INDICATORS='):cls.s.index('const S=')]
  helpers=cls.s[cls.s.index('const INDICATOR_NOTES='):cls.s.index('function renderIndicatorLists()')]
  js="const COLORS={blue:'blue',gold:'gold',purple:'purple',cyan:'cyan',orange:'orange'},S={indicators:new Set()};"+constants+helpers+"""
const empty=indicatorSelectionText('none');S.indicators=new Set(['ema20','rsi']);const one=indicatorSelectionText('rsi'),selected=indicatorCard(INDICATORS[0]);S.indicators=new Set(['ema20','ema50','volume']);const many=indicatorSelectionText('volume'),off=indicatorCard(INDICATORS[2]),before=JSON.stringify([...S.indicators]),group=indicatorGroup('study','Lower study','Choose one.');const after=JSON.stringify([...S.indicators]);console.log(JSON.stringify({empty,one,many,selected,off,before,after,group,ids:INDICATORS.map(x=>x.id),notes:INDICATOR_NOTES,cards:INDICATORS.map(indicatorCard).join('')}));
"""
  r=subprocess.run(['node','-e',js],capture_output=True,text=True,check=True);cls.a=json.loads(r.stdout)
 def test_empty_summary(self):self.assertEqual(self.a['empty'],'0 price overlays · Lower study: None')
 def test_single_summary(self):self.assertEqual(self.a['one'],'1 price overlay · Lower study: RSI 14')
 def test_multiple_summary(self):self.assertEqual(self.a['many'],'2 price overlays · Lower study: Tick volume')
 def test_all_descriptions_present(self):self.assertEqual(set(self.a['ids']),set(self.a['notes']))
 def test_selected_native_checkbox(self):self.assertRegex(self.a['selected'],r'type="checkbox"[^>]+checked')
 def test_unselected_not_checked(self):self.assertNotIn('checked',self.a['off'])
 def test_explicit_state_text(self):self.assertIn('>On</span>',self.a['selected']);self.assertIn('>Off</span>',self.a['off'])
 def test_described_checkbox(self):self.assertIn('aria-describedby="indicator-note-ema20"',self.a['selected']);self.assertIn('id="indicator-note-ema20"',self.a['selected'])
 def test_unique_note_ids(self):ids=re.findall(r' id="([^"]+)"',self.a['cards']);self.assertEqual(len(ids),9);self.assertEqual(len(ids),len(set(ids)))
 def test_group_scope(self):self.assertIn('<fieldset',self.a['group']);self.assertIn('<legend>Lower study</legend>',self.a['group']);self.assertEqual(self.a['group'].count('type="checkbox"'),4)
 def test_helpers_do_not_mutate_selection(self):self.assertEqual(self.a['before'],self.a['after'])
 def test_modal_scope_description(self):self.assertIn('aria-describedby="indicatorScope"',self.s);self.assertIn('Applies to every XAUUSD chart.',self.s)
 def test_lower_study_rule_visible(self):self.assertIn('Selecting another replaces it; clear the selected study to hide the lower panel.',self.s)
 def test_summary_plain_text(self):self.assertIn("getElementById('indicatorSelection').textContent=indicatorSelectionText(lower)",self.s)
 def test_dialog_scroll_region(self):self.assertIn('indicator-dialog-body{padding:20px 24px;overflow-y:auto;min-height:0',self.css);self.assertIn('max-height:min(88dvh,900px)',self.css)
 def test_narrow_navigation_wraps(self):self.assertIn('.ws-links{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))',self.css);self.assertIn('white-space:normal;padding:8px 4px',self.css)
if __name__=='__main__':unittest.main()
