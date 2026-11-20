"""Actual saved-alert view/renderer regressions; trigger rules stay separate."""
import json,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class AlertPresentation(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.s=((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text());cls.css=(ROOT/'static/workspace_ui.css').read_text()
  helpers=cls.s[cls.s.index('function alertListView('):cls.s.index('function createAlert()')]
  escape=cls.s[cls.s.index('function esc('):cls.s.index('function timeLabel(')]
  js=escape+helpers+r'''
const validDrawingScope=()=>false, sameDrawingScope=()=>false;const window={XauLiveSafety:{isFresh:()=>false,publicationKey:()=>null}};const S={state:null,replay:false,alerts:[{condition:'cross',price:2661,tf:'M1',active:false,note:'<script>x</script> & "note"'},{condition:'above',price:2670,tf:'M5',active:true,note:'Watch'},{condition:'below',price:2640,tf:'H1',active:false,note:'Inactive'}]},before=JSON.stringify(S.alerts);
const all=alertListView('all'),active=alertListView('active'),inactive=alertListView('inactive'),invalid=alertListView('invalid');const initial=S.alerts;S.alerts=[];const empty=alertListView('all');S.alerts=initial;
let writes=0,summaryText='',focuses=0,fallback=0;
const elements={alertFilter:{value:'all',focus(){fallback++}},alertRows:{innerHTML:'',querySelectorAll(){return [{dataset:{alertIndex:'1',alertAction:'toggle'},focus(){focuses++}}]}},alertCount:{textContent:''},alertSummary:{get textContent(){return summaryText},set textContent(v){writes++;summaryText=v}}};
const document={activeElement:{dataset:{},closest(){return null}},getElementById(id){return elements[id]}};
renderAlerts();const html=elements.alertRows.innerHTML;const count=elements.alertCount.textContent;renderAlerts();const stableWrites=writes;elements.alertFilter.value='active';renderAlerts();const filtered=elements.alertRows.innerHTML;
document.activeElement={dataset:{alertIndex:'1',alertAction:'toggle'},closest(){return true}};renderAlerts();document.activeElement.dataset.alertAction='delete';renderAlerts();S.alerts=[];document.activeElement={};renderAlerts();const emptyHtml=elements.alertRows.innerHTML;
console.log(JSON.stringify({all,active,inactive,invalid,empty,summary:alertSummaryText(all),emptySummary:alertSummaryText(empty),labels:['cross','above','below','unknown'].map(alertConditionLabel),unchanged:JSON.stringify(initial)===before,html,filtered,count,stableWrites,focuses,fallback,emptyHtml}));
'''
  cls.a=json.loads(subprocess.run(['node','-e',js],capture_output=True,text=True,check=True).stdout)
 def test_all_items(self):self.assertEqual(len(self.a['all']['items']),3)
 def test_active_original_index(self):self.assertEqual([x['index'] for x in self.a['active']['items']],[1])
 def test_inactive_original_indices(self):self.assertEqual([x['index'] for x in self.a['inactive']['items']],[0,2])
 def test_unknown_filter_all(self):self.assertEqual(self.a['invalid']['items'],self.a['all']['items'])
 def test_global_counts(self):self.assertEqual([self.a['all'][k] for k in ['total','active','inactive']],[3,1,2])
 def test_summary(self):self.assertEqual(self.a['summary'],'3 saved · 1 active · 2 inactive')
 def test_empty_items(self):self.assertEqual(self.a['empty']['items'],[])
 def test_empty_summary(self):self.assertEqual(self.a['emptySummary'],'0 saved · 0 active · 0 inactive')
 def test_cross_label(self):self.assertEqual(self.a['labels'][0],'Crosses')
 def test_direction_labels(self):self.assertEqual(self.a['labels'][1:3],['Above','Below'])
 def test_unknown_condition_label(self):self.assertEqual(self.a['labels'][3],'Price')
 def test_presentation_does_not_mutate_alerts(self):self.assertTrue(self.a['unchanged'])
 def test_inactive_label(self):self.assertIn('>INACTIVE</span>',self.a['html'])
 def test_inactive_not_mislabelled_fired(self):self.assertNotIn('FIRED',self.a['html'])
 def test_notes_escaped(self):self.assertNotIn('<script>',self.a['html']);self.assertIn('&lt;script&gt;',self.a['html']);self.assertIn('&quot;note&quot;',self.a['html'])
 def test_specific_action_names(self):self.assertIn('aria-label="Pause alert at 2670.00 on M5"',self.a['html']);self.assertIn('aria-label="Delete alert at 2661.00 on M1"',self.a['html'])
 def test_filtered_handlers_original_index(self):self.assertIn('onclick="toggleAlert(1)"',self.a['filtered']);self.assertIn('onclick="removeAlert(1)"',self.a['filtered']);self.assertNotIn('toggleAlert(0)',self.a['filtered'])
 def test_badge_counts_active(self):self.assertEqual(self.a['count'],1)
 def test_unchanged_summary_not_reannounced(self):self.assertEqual(self.a['stableWrites'],1)
 def test_toggle_focus_restored(self):self.assertEqual(self.a['focuses'],1)
 def test_delete_focus_falls_back_to_filter(self):self.assertEqual(self.a['fallback'],1)
 def test_empty_list_help(self):self.assertIn('No saved alerts',self.a['emptyHtml']);self.assertIn('Create an alert above',self.a['emptyHtml'])
 def test_long_notes_wrap(self):self.assertIn('white-space:pre-wrap;overflow-wrap:anywhere',self.css)
 def test_filter_and_inactive_help(self):self.assertIn('for="alertFilter"',self.s);self.assertIn('Inactive includes paused or previously triggered alerts.',self.s)
if __name__=='__main__':unittest.main()
