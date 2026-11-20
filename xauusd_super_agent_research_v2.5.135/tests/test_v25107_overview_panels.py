"""Native Overview tab presentation and keyboard-index regressions."""
from pathlib import Path
import unittest,json,subprocess
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
class Elements(HTMLParser):
 def __init__(self):super().__init__();self.tags=[]
 def handle_starttag(self,tag,attrs):self.tags.append((tag,dict(attrs)))
class OverviewPanels(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=((ROOT/'dashboard.html').read_text()+(ROOT/'static/dashboard_page.css').read_text()+(ROOT/'static/dashboard_page.js').read_text());cls.css=(ROOT/'static/dashboard_refresh.css').read_text().split('/* v2.5.107:')[1];cls.js=(ROOT/'static/overview_panels.js').read_text();p=Elements();p.feed(cls.html);cls.tabs=[a for t,a in p.tags if a.get('role')=='tab'];cls.panels=[a for t,a in p.tags if a.get('role')=='tabpanel'];cls.tags=p.tags
 def node(self,code):
  r=subprocess.run(['node','-e',code],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr);return json.loads(r.stdout)
 def target(self,index,key,count=5):
  code=self.js[:self.js.index('document.addEventListener')];return self.node(code+'\nconsole.log(JSON.stringify(overviewPanelTargetIndex('+json.dumps(index)+','+json.dumps(key)+','+json.dumps(count)+')));')
 def test_native_buttons(self):self.assertEqual(len([a for t,a in self.tags if t=='button' and a.get('role')=='tab']),5)
 def test_named_tablist(self):self.assertIn('role="tablist" aria-label="Research panels"',self.html)
 def test_control_relationships(self):self.assertEqual([t['aria-controls'] for t in self.tabs],[p['id'] for p in self.panels])
 def test_panel_relationships(self):self.assertEqual([t['id'] for t in self.tabs],[p['aria-labelledby'] for p in self.panels])
 def test_initial_selection(self):self.assertEqual([t['aria-selected'] for t in self.tabs],['true','false','false','false','false'])
 def test_initial_roving_focus(self):self.assertEqual([t['tabindex'] for t in self.tabs],['0','-1','-1','-1','-1'])
 def test_initial_hidden_panels(self):self.assertEqual(['hidden' in p for p in self.panels],[False,True,True,True,True])
 def test_original_badge_ids(self):
  for id in ['tab-badge-radar','tab-badge-setups','tab-badge-active']:self.assertEqual(self.html.count('id="'+id+'"'),1)
 def test_unmodified_native_handlers(self):
  for name in ['radar','setups','backtest','active','alerts']:self.assertIn('onclick="switchTab(\''+name+'\',this)"',self.html)
 def test_next(self):self.assertEqual(self.target(1,'ArrowRight'),2)
 def test_next_wrap(self):self.assertEqual(self.target(4,'ArrowRight'),0)
 def test_previous(self):self.assertEqual(self.target(3,'ArrowLeft'),2)
 def test_previous_wrap(self):self.assertEqual(self.target(0,'ArrowLeft'),4)
 def test_home(self):self.assertEqual(self.target(3,'Home'),0)
 def test_end(self):self.assertEqual(self.target(0,'End'),4)
 def test_unhandled_native_activation(self):self.assertEqual(self.target(0,'Enter'),-1);self.assertEqual(self.target(0,' '),-1)
 def test_empty_or_invalid_index(self):self.assertEqual(self.target(0,'Home',0),-1);self.assertEqual(self.target(-1,'End'),-1);self.assertEqual(self.target(5,'End'),-1)
 def test_modified_keys_excluded(self):self.assertIn('e.altKey||e.ctrlKey||e.metaKey||e.shiftKey',self.js)
 def test_generic_helper_does_not_conflict(self):
  helper=(ROOT/'static/dashboard_view.js').read_text();self.assertNotIn('.rpanel-tab',helper)
 def test_keyboard_no_direct_state_or_storage(self):
  for f in ['G.','fetch(','localStorage','saveWorkspace(','setInterval(']:self.assertNotIn(f,self.js)
 def test_visible_targets_and_hidden_contract(self):self.assertIn('min-height:48px',self.css);self.assertIn('.rpanel-content[hidden]{display:none!important}',self.css)
 def test_existing_panels_not_recreated(self):self.assertNotIn('innerHTML',self.js);self.assertNotIn('remove(',self.js)
 def test_saved_history_empty_copy_matches_action(self):
  idle=self.html[self.html.index('id="bt-idle"'):self.html.index('id="bt-data"')];self.assertIn('successful read of completed observations',idle);self.assertIn('Refresh does not start a live MT5 backtest',self.html);self.assertNotIn('Run Backtest',idle)
 def test_saved_error_escapes_message_and_uses_refresh(self):
  fn=self.html[self.html.index('function btSetResultsView('):self.html.index('function btLoadResults(')];self.assertIn("textContent=message||''",fn);self.assertNotIn('innerHTML',fn);self.assertIn("busy?'Checking…':'Refresh'",fn);self.assertIn("btSetResultsView('unavailable',msg)",fn)
 def test_switcher_updates_semantics_and_preserves_state(self):
  fn=self.html[self.html.index('function switchTab('):self.html.index('function esc(')]
  setup=r'''const names=['radar','setups','backtest','active','alerts'];const make=(id)=>({id,hidden:false,attrs:{'aria-controls':'tab-'+id},classes:new Set(),getAttribute(k){return this.attrs[k]},setAttribute(k,v){this.attrs[k]=v},classList:{}});const tabs=names.map(make),panels=names.map(n=>make('tab-'+n));for(const e of [...tabs,...panels])e.classList.toggle=(c,on)=>on?e.classes.add(c):e.classes.delete(c);const G={activeTab:'radar',signals:[1,2],account:{balance:100},candles:[1,2,3]};const document={getElementById(id){return panels.find(p=>p.id===id)},querySelectorAll(sel){return sel==='.rpanel-tab'?tabs:panels}};'''
  body=r'''const before=JSON.stringify({...G,activeTab:null}),out=[];for(let i=0;i<5;i++){switchTab(names[i],tabs[i]);out.push({selected:tabs.map(t=>t.attrs['aria-selected']),stops:tabs.map(t=>t.tabIndex),hidden:panels.map(p=>p.hidden),active:G.activeTab})}const selected=G.activeTab;switchTab('bad',tabs[0]);switchTab('radar',tabs[1]);console.log(JSON.stringify({out,unchanged:before===JSON.stringify({...G,activeTab:null}),guard:G.activeTab===selected}));'''
  d=self.node(setup+fn+body);self.assertTrue(d['unchanged']);self.assertTrue(d['guard'])
  for i,row in enumerate(d['out']):self.assertEqual(row['selected'],['true' if j==i else 'false' for j in range(5)]);self.assertEqual(row['stops'],[0 if j==i else -1 for j in range(5)]);self.assertEqual(row['hidden'],[j!=i for j in range(5)])
if __name__=='__main__':unittest.main()
