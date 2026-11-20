"""Docked replay and labelled alerts; no playback or alert-rule changes."""
from pathlib import Path
from html.parser import HTMLParser
import subprocess,unittest
R=Path(__file__).resolve().parents[1]
class Nodes(HTMLParser):
 def __init__(self):super().__init__();self.nodes=[]
 def handle_starttag(self,tag,attrs):self.nodes.append((tag,dict(attrs)))
class ReplayPresentationTests(unittest.TestCase):
 def source(self):return ((R/'xau_terminal.html').read_text()+(R/'static/terminal_page.js').read_text())
 def nodes(self):p=Nodes();p.feed(self.source());return p.nodes
 def focus(self,body):
  s=self.source();f=s[s.index('function syncReplayPresentation()'):s.index('function toggleReplay()')]
  setup='''const assert=require('assert'),S={replay:true};let scheduled,classes=[],focused=[],scroll;const prior={isConnected:true,getClientRects:()=>[1],focus:o=>focused.push(['prior',o])},summary={focus:o=>focused.push(['summary',o])},previous={focus:o=>focused.push(['previous',o])},bar={querySelector:s=>previous,scrollIntoView:o=>scroll=o};const document={activeElement:prior,body:{classList:{toggle:(...x)=>classes.push(x)}},getElementById:id=>bar,querySelector:s=>summary};function requestAnimationFrame(f){scheduled=f}'''
  p=subprocess.run(['node','-e',setup+f+body],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr)
 def test_open_sets_body_class(self):self.focus("syncReplayPresentation();assert.deepEqual(classes,[['replay-active',true]])")
 def test_open_focus_deferred(self):self.focus("syncReplayPresentation();assert.equal(focused.length,0);assert.equal(typeof scheduled,'function')")
 def test_previous_focus_without_scroll(self):self.focus("syncReplayPresentation();scheduled();assert.deepEqual(focused,[['previous',{preventScroll:true}]])")
 def test_dock_scrolled_nearest(self):self.focus("syncReplayPresentation();scheduled();assert.deepEqual(scroll,{block:'nearest',behavior:'instant'})")
 def test_closed_before_frame_no_focus(self):self.focus("syncReplayPresentation();S.replay=false;scheduled();assert.equal(focused.length,0)")
 def test_close_resets_class(self):self.focus("S.replay=false;syncReplayPresentation();assert.deepEqual(classes,[['replay-active',false]])")
 def test_close_prior_restored(self):self.focus("syncReplayPresentation();S.replay=false;syncReplayPresentation();assert.equal(focused[0][0],'prior')")
 def test_disconnected_prior_fallback(self):self.focus("syncReplayPresentation();prior.isConnected=false;S.replay=false;syncReplayPresentation();assert.equal(focused[0][0],'summary')")
 def test_hidden_prior_fallback(self):self.focus("syncReplayPresentation();prior.getClientRects=()=>[];S.replay=false;syncReplayPresentation();assert.equal(focused[0][0],'summary')")
 def test_closed_details_fallback(self):self.focus("syncReplayPresentation();prior.closest=()=>({});S.replay=false;syncReplayPresentation();assert.equal(focused[0][0],'summary')")
 def test_body_prior_fallback(self):self.focus("document.activeElement=document.body;syncReplayPresentation();S.replay=false;syncReplayPresentation();assert.equal(focused[0][0],'summary')")
 def test_close_clears_reference(self):self.focus("syncReplayPresentation();S.replay=false;syncReplayPresentation();assert.equal(syncReplayPresentation.returnFocus,null)")
 def test_time_ticks_follow_plot_width(self):self.assertIn('const ticks=Math.max(2,Math.min(6,Math.floor((this.w-g.left-g.right)/125)+1));',self.source())
 def test_replay_named_region(self):self.assertTrue(any(a.get('id')=='replayBar' and a.get('role')=='region' and a.get('aria-label')=='Historical chart replay' for _,a in self.nodes()))
 def test_scrubber_visible_label(self):self.assertTrue(any(t=='label' and a.get('for')=='replayRange' for t,a in self.nodes()))
 def test_previous_named(self):self.assertTrue(any(a.get('onclick')=='stepReplay(-1)' and a.get('aria-label')=='Previous candle' for _,a in self.nodes()))
 def test_next_named(self):self.assertTrue(any(a.get('onclick')=='stepReplay(1)' and a.get('aria-label')=='Next candle' for _,a in self.nodes()))
 def test_alert_labels(self):
  for id in ['alertCondition','alertPrice','alertNote']:self.assertTrue(any(t=='label' and a.get('for')==id for t,a in self.nodes()))
 def test_alert_help_bound(self):self.assertTrue(any(a.get('id')=='alertPrice' and a.get('aria-describedby')=='alertHelp' for _,a in self.nodes()))
 def test_replay_follows_panels_precedes_footer(self):
  s=self.source();self.assertLess(s.index('id="rightPanel"'),s.index('id="replayBar"'));self.assertLess(s.index('id="replayBar"'),s.index('<footer class="footer">'))
 def test_replay_docked_css(self):
  css=(R/'static/workspace_ui.css').read_text();self.assertIn('.replay{position:static;left:auto;bottom:auto;transform:none;',css)
 def test_replay_touch_target_css(self):self.assertIn('.replay button{min-width:44px;min-height:44px;', (R/'static/workspace_ui.css').read_text())
if __name__=='__main__':unittest.main()
