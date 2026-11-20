"""Actual candle renderer/view tests plus scoped mobile-header contracts."""
import json,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class Presentation(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.s=((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text());cls.css=(ROOT/'static/workspace_ui.css').read_text()
  fn=cls.s[cls.s.index('function renderCandleData()'):cls.s.index('function showCandleData()')];view=cls.s[cls.s.index('function setCandleDataView('):cls.s.index('function toggleFocus(force)')]
  setup=r"""const S={active:0,replay:false,charts:[{tf:'M5',data:Array.from({length:12},(_,i)=>({t:'source-'+i,o:123.456789012345,h:130,l:120,c:124.0000000001,v:i}))}]};const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));let writes=0,text='';const elements={candleDataStatus:{get textContent(){return text},set textContent(x){writes++;text=x}}};const document={getElementById(id){return elements[id]||(elements[id]={attrs:{},setAttribute(k,v){this.attrs[k]=v}})}};"""
  body=r"""const before=JSON.stringify(S);renderCandleData();const html=elements.candleCardRows.innerHTML,table=elements.candleDataRows.innerHTML;renderCandleData();const stableWrites=writes;setCandleDataView('cards');const cards=[elements.candleTableView.hidden,elements.candleCardsView.hidden,elements.candleCardsBtn.attrs['aria-pressed'],elements.candleTableBtn.attrs['aria-pressed']];setCandleDataView('invalid');const invalid=elements.candleTableView.hidden;setCandleDataView('table');const tableState=[elements.candleTableView.hidden,elements.candleCardsView.hidden,elements.candleTableBtn.attrs['aria-pressed']];const unchanged=before===JSON.stringify(S);S.replay=true;renderCandleData();const replay=text;S.charts[0].data=[{t:'<img src=x> & "source"',o:'<script>x</script>',h:2,l:0,c:1,v:0}];renderCandleData();const escaped=elements.candleCardRows.innerHTML;S.charts[0].data=[];renderCandleData();const empty=elements.candleCardRows.innerHTML;S.charts=[];renderCandleData();const absent=elements.candleCardRows.innerHTML;console.log(JSON.stringify({html,table,stableWrites,cards,invalid,tableState,unchanged,replay,escaped,empty,absent}));"""
  cls.a=json.loads(subprocess.run(['node','-e',setup+fn+view+body],capture_output=True,text=True,check=True).stdout)
 def test_ten_cards(self):self.assertEqual(self.a['html'].count('<article '),10)
 def test_newest_first(self):self.assertLess(self.a['html'].index('source-11'),self.a['html'].index('source-10'))
 def test_older_omitted(self):self.assertNotIn('source-1<',self.a['html'])
 def test_open_precision(self):self.assertIn('123.456789012345',self.a['html'])
 def test_close_precision(self):self.assertIn('124.0000000001',self.a['html'])
 def test_all_field_labels(self):
  for label in ['Open','High','Low','Close','Tick volume']:self.assertEqual(self.a['html'].count('<dt>'+label+'</dt>'),10)
 def test_source_timestamp(self):self.assertIn('source-11</h3>',self.a['html'])
 def test_newest_badge(self):self.assertEqual(self.a['html'].count('>Newest</span>'),1)
 def test_ordinal_badges(self):self.assertIn('>#10</span>',self.a['html'])
 def test_named_chart(self):self.assertIn('aria-label="Newest candle on M5"',self.a['html'])
 def test_escaped_timestamp(self):self.assertNotIn('<img',self.a['escaped']);self.assertIn('&lt;img',self.a['escaped'])
 def test_escaped_value(self):self.assertNotIn('<script>',self.a['escaped']);self.assertIn('&lt;script&gt;',self.a['escaped'])
 def test_zero_volume(self):self.assertIn('<dt>Tick volume</dt><dd>0</dd>',self.a['escaped'])
 def test_empty(self):self.assertIn('No loaded candles',self.a['empty']);self.assertIn('Waiting for a verified',self.a['empty'])
 def test_absent(self):self.assertEqual(self.a['empty'],self.a['absent'])
 def test_status_not_reannounced(self):self.assertEqual(self.a['stableWrites'],1)
 def test_cards_selected(self):self.assertEqual(self.a['cards'],[True,False,'true','false'])
 def test_invalid_view_ignored(self):self.assertTrue(self.a['invalid'])
 def test_table_selected(self):self.assertEqual(self.a['tableState'],[False,True,'true'])
 def test_source_unchanged(self):self.assertTrue(self.a['unchanged'])
 def test_replay_label(self):self.assertIn('Historical replay',self.a['replay'])
 def test_table_retained(self):self.assertEqual(self.a['table'].count('<tr>'),10);self.assertIn('123.456789012345',self.a['table'])
 def test_labels_and_default(self):self.assertIn('aria-label="Candle data view"',self.s);self.assertIn('id="candleCardsView" hidden',self.s)
 def test_responsive_wrapping_and_targets(self):self.assertIn('min-height:44px',self.css);self.assertIn('.candle-data-card dd',self.css);self.assertIn('overflow-wrap:anywhere',self.css)
 def test_mobile_scope(self):self.assertIn('@media(max-width:650px){\n body[data-workspace-page=terminal] .top{grid-template-columns:minmax(0,1fr) minmax(90px,112px)',self.css)
 def test_panel_stays_first_row(self):self.assertIn('.top #panelBtn{grid-column:2;grid-row:1;justify-self:end}',self.css)
 def test_feed_stays_visible_second_row(self):self.assertIn('.top .feed-status{grid-column:2;grid-row:2;',self.css)
 def test_header_safety_labels_preserved(self):self.assertIn('id="quoteContext">Latest broker quote',self.s);self.assertIn('id="feedStatus" data-mode="waiting" role="status"',self.s);self.assertIn('Research only · Execution disabled',self.s)
if __name__=='__main__':unittest.main()
