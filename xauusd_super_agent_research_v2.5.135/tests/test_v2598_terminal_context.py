"""Presentation-only replay/feed context and quote/chart separation."""
from pathlib import Path
from html.parser import HTMLParser
import subprocess,unittest
R=Path(__file__).resolve().parents[1]
class Nodes(HTMLParser):
 def __init__(self):super().__init__();self.nodes=[]
 def handle_starttag(self,t,a):self.nodes.append((t,dict(a)))
class TerminalContextTests(unittest.TestCase):
 def source(self):return ((R/'xau_terminal.html').read_text()+(R/'static/terminal_page.js').read_text())
 def nodes(self):p=Nodes();p.feed(self.source());return p.nodes
 def run_context(self,body):
  s=self.source();f=s[s.index('function renderTerminalContext('):s.index('function syncReplayPresentation()')]
  setup="""const assert=require('assert'),S={state:null,replay:false,active:0,charts:[{data:[1]}]},nodes={};function node(id){return nodes[id]||(nodes[id]={textContent:'',dataset:{},classList:{toggle:(k,v)=>node(id)[k]=v}})};const document={getElementById:node};const window={XauLiveSafety:{isFresh:s=>s.fresh===true}};"""
  p=subprocess.run(['node','-e',setup+f+body],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr)
 def test_initial_connecting(self):self.run_context("renderTerminalContext();assert.equal(node('statusText').textContent,'CONNECTING')")
 def test_fresh_live_label(self):self.run_context("S.state={fresh:true};renderTerminalContext();assert.equal(node('statusText').textContent,'MT5 LIVE')")
 def test_fresh_live_dot(self):self.run_context("S.state={fresh:true};renderTerminalContext();assert.equal(node('statusDot').live,true)")
 def test_fresh_mode(self):self.run_context("S.state={fresh:true};renderTerminalContext();assert.equal(node('feedStatus').dataset.mode,'live')")
 def test_replay_immediate_label(self):self.run_context("S.state={fresh:true};S.replay=true;renderTerminalContext();assert.equal(node('statusText').textContent,'REPLAY · ALERTS PAUSED')")
 def test_replay_no_live_dot(self):self.run_context("S.state={fresh:true};S.replay=true;renderTerminalContext();assert.equal(node('statusDot').live,false)")
 def test_replay_mode(self):self.run_context("S.replay=true;renderTerminalContext();assert.equal(node('feedStatus').dataset.mode,'replay')")
 def test_replay_quote_label(self):self.run_context("S.state={fresh:true};S.replay=true;renderTerminalContext();assert.equal(node('quoteContext').textContent,'Latest broker quote · not replayed')")
 def test_replay_footer(self):self.run_context("S.replay=true;renderTerminalContext();assert.equal(node('candleSource').textContent,'Historical chart candles')")
 def test_replay_chart_context(self):self.run_context("S.replay=true;renderTerminalContext();assert.equal(node('chartContext').textContent,'Active chart · historical replay')")
 def test_stale_stays_non_live(self):self.run_context("S.state={fresh:false};renderTerminalContext('WAITING / STALE');assert.equal(node('statusDot').live,false);assert.equal(node('statusText').textContent,'WAITING / STALE')")
 def test_offline_message_preserved(self):self.run_context("renderTerminalContext('OFFLINE');S.replay=true;renderTerminalContext();S.replay=false;renderTerminalContext();assert.equal(node('statusText').textContent,'OFFLINE')")
 def test_close_live_restored(self):self.run_context("S.state={fresh:true};S.replay=true;renderTerminalContext();S.replay=false;renderTerminalContext();assert.equal(node('statusDot').live,true);assert.equal(node('statusText').textContent,'MT5 LIVE')")
 def test_close_footer_restored(self):self.run_context("S.replay=true;renderTerminalContext();S.replay=false;renderTerminalContext();assert.equal(node('candleSource').textContent,'MT5 closed candles')")
 def test_empty_chart_context(self):self.run_context("S.charts[0].data=[];renderTerminalContext();assert.equal(node('chartContext').textContent,'Waiting for verified candles')")
 def test_missing_chart_safe(self):self.run_context("S.charts=[];renderTerminalContext();assert.equal(node('chartContext').textContent,'Waiting for verified candles')")
 def test_unavailable_quote_label(self):self.run_context("renderTerminalContext('OFFLINE');assert.equal(node('quoteContext').textContent,'Broker quote unavailable')")
 def test_unavailable_replay_quote_label(self):self.run_context("S.replay=true;renderTerminalContext('OFFLINE');assert.equal(node('quoteContext').textContent,'Broker quote unavailable · replay retained')")
 def test_status_is_atomic_live_region(self):self.assertTrue(any(a.get('id')=='feedStatus' and a.get('role')=='status' and a.get('aria-live')=='polite' and a.get('aria-atomic')=='true' for _,a in self.nodes()))
 def test_decorative_dot_hidden(self):self.assertTrue(any(a.get('id')=='statusDot' and a.get('aria-hidden')=='true' for _,a in self.nodes()))
 def test_toggle_context_synchronous(self):self.assertIn('S.replay=!S.replay;renderTerminalContext();syncReplayPresentation();',self.source())
 def test_atr_in_chart_section(self):
  s=self.source();a=s.index('Latest broker quote</div>');b=s.index('Active chart summary');c=s.index('id="mAtr"');self.assertLess(a,b);self.assertLess(b,c)
 def test_mobile_header_grid(self):self.assertIn('.top{display:grid;grid-template-columns:minmax(0,1fr) auto;', (R/'static/workspace_ui.css').read_text())
 def test_replay_semantic_border(self):self.assertIn('.feed-status[data-mode=replay]{border-color:var(--orange)}', (R/'static/workspace_ui.css').read_text())
if __name__=='__main__':unittest.main()
