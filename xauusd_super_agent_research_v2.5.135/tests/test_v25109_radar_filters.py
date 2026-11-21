"""Radar watchlist presentation contracts; integration behavior covered in browser harness."""
from pathlib import Path
from html.parser import HTMLParser
import unittest,subprocess
ROOT=Path(__file__).resolve().parents[1]
class Tags(HTMLParser):
 def __init__(self):super().__init__();self.tags=[]
 def handle_starttag(self,t,a):self.tags.append((t,dict(a)))
class RadarFilters(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=(ROOT/'radar.html').read_text();cls.js=(ROOT/'static/radar_filters.js').read_text();cls.css=(ROOT/'static/radar_filters.css').read_text();p=Tags();p.feed(cls.html);cls.tags=p.tags;cls.html=cls.html+(ROOT/'static/radar_page.js').read_text()+(ROOT/'static/radar_page.css').read_text()
 def attrs(self,id):return next(a for t,a in self.tags if a.get('id')==id)
 def test_unique_original_controls(self):
  for id in ['tfFilter','sideFilter','gradeFilter']:self.assertEqual(self.html.count('id="'+id+'"'),1)
 def test_visible_labels_associated(self):self.assertEqual([a['for'] for t,a in self.tags if t=='label' and 'radar-filter-field' in a.get('class','')],['tfFilter','sideFilter','gradeFilter'])
 def test_accessible_names_retained(self):
  for id,label in [('tfFilter','Timeframe filter'),('sideFilter','Direction filter'),('gradeFilter','Grade filter')]:self.assertEqual(self.attrs(id)['aria-label'],label)
 def test_original_change_handlers(self):
  for id in ['tfFilter','sideFilter','gradeFilter']:self.assertEqual(self.attrs(id)['onchange'],'renderCards()')
 def test_reset_original_handler(self):self.assertEqual(self.attrs('radarResetFilters')['onclick'],'resetFilters()')
 def test_named_group(self):self.assertIn('role="group" aria-label="Watchlist filters"',self.html)
 def test_summary_status(self):self.assertEqual(self.attrs('radarFilterSummary')['role'],'status');self.assertIn('hidden',self.attrs('radarFilterSummary'))
 def test_missing_helper_fallback(self):self.assertNotIn('disabled',self.attrs('radarResetFilters'))
 def test_page_local_assets(self):
  for asset in ['radar_filters.css','radar_filters.js']:
   self.assertIn('/static/'+asset,self.html)
   for file in ['dashboard.html','xau_terminal.html','backtest.html']:self.assertNotIn(asset,(ROOT/file).read_text())
 def test_no_business_data_or_network(self):
  for code in ['DATA','radarPublication','fetch(','localStorage','sessionStorage','renderCards(','resetFilters(','setInterval(','toFixed(']:self.assertNotIn(code,self.js)
 def test_no_new_keyboard_override(self):self.assertNotIn('keydown',self.js);self.assertNotIn('preventDefault',self.js)
 def test_summary_literal_text(self):self.assertIn('summary.textContent=text',self.js);self.assertNotIn('innerHTML',self.js)
 def test_unchanged_summary_deduplicated(self):self.assertIn('if(summary.textContent!==text)',self.js)
 def test_reset_noop_disabled(self):self.assertIn('reset.disabled=active.length===0',self.js)
 def test_watch_native_render_for_reset(self):self.assertIn('.observe(cards,{childList:true})',self.js)
 def test_watch_timeframe_options(self):self.assertIn('.observe(fields[0].control,{childList:true})',self.js)
 def test_independent_availability_summary(self):self.assertIn('No filters applied',self.js);self.assertNotIn('Showing all',self.js)
 def test_filter_predicates_retained(self):self.assertIn('(!tf||x.timeframe===tf)&&(!side||x.direction===side)&&(!grade||x.grade===grade)',self.html)
 def test_clear_native_focus(self):self.assertIn("resetFilters();document.getElementById('tfFilter').focus()",self.html)
 def test_three_distinct_empty_messages(self):
  for phrase in ['Waiting for verified research data','No candidates in this scanner cycle','No candidates match these filters']:self.assertIn(phrase,self.html)
 def test_no_zero_implies_failure(self):self.assertIn('A verified no-setup result is valid.',self.html)
 def test_mobile_two_columns(self):self.assertIn('@media(max-width:650px)',self.css);self.assertIn('repeat(2,minmax(0,1fr))',self.css)
 def test_targets_and_boundaries(self):self.assertIn('min-height:44px',self.css);self.assertIn('outline:3px solid var(--blue)',self.css);self.assertIn('appearance:auto',self.css)
 def test_long_summary_wraps(self):self.assertIn('overflow-wrap:anywhere',self.css)
 def test_disable_focus_restored(self):self.assertIn('document.activeElement===reset',self.js);self.assertIn('fields[0].control.focus({preventScroll:true})',self.js)
 def test_compact_defaults_keep_filter_values(self):self.assertEqual(self.html.split('const $=')[0].count('<option value="">All</option>'),2);self.assertIn('<option value="">Both</option>',self.html);self.assertIn('value="">All</option>',self.html)
 def test_mobile_workflow_row(self):self.assertIn('.cardTop .chip:nth-child(4){grid-column:1/-1',self.css);self.assertIn('.level span{text-transform:none;letter-spacing:0',self.css)
 def test_script_syntax(self):self.assertEqual(subprocess.run(['node','--check',str(ROOT/'static/radar_filters.js')],capture_output=True).returncode,0)
if __name__=='__main__':unittest.main()
