"""UI-only navigation and candle readout contracts, executing actual helpers."""
from pathlib import Path
import subprocess
import unittest
ROOT=Path(__file__).resolve().parents[1];HTML=((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text());CSS=(ROOT/'static/workspace_ui.css').read_text()
HELPERS=HTML[HTML.index('function goToActiveChart('):HTML.index('function updateSide(')]
class ChartNavigationTests(unittest.TestCase):
 def js(self,code):
  pre='''const assert=require('assert');const trace=[],readout={dataset:{},textContent:''},menu={open:true};const S={active:0,layout:4,tf:['M1','M5','M15','H1'],replay:false,charts:[]};for(let i=0;i<4;i++)S.charts.push({index:i,tf:S.tf[i],data:[{o:1+i,h:3+i,l:.5+i,c:2+i,v:10.4+i}],el:{focus(x){trace.push(['focus',i,x])},scrollIntoView(x){trace.push(['scroll',i,x])}}});const document={getElementById(id){if(id==='cursorStatus')return readout;if(id==='chartMore')return menu;throw Error(id)}};const fmt=(n)=>Number.isFinite(n)?n.toFixed(2):'—';'''
  p=subprocess.run(['node','-e',pre+HELPERS+code],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr)
 def test_jump_active(self):self.js("S.active=3;assert(goToActiveChart());assert.equal(trace[0][1],3)")
 def test_jump_closes_menu(self):self.js("goToActiveChart();assert.equal(menu.open,false)")
 def test_jump_focus_before_scroll(self):self.js("goToActiveChart();assert.deepEqual(trace.map(x=>x[0]),['focus','scroll'])")
 def test_jump_focus_no_initial_scroll(self):self.js("goToActiveChart();assert.deepEqual(trace[0][2],{preventScroll:true})")
 def test_jump_instant_scrolling(self):self.js("goToActiveChart();assert.deepEqual(trace[1][2],{block:'start',behavior:'instant'})")
 def test_jump_missing_chart(self):self.js("S.charts=[];assert.equal(goToActiveChart(),false);assert(menu.open);assert.equal(trace.length,0)")
 def test_jump_hidden_chart(self):self.js("S.layout=1;S.active=2;assert.equal(goToActiveChart(),false);assert.equal(trace.length,0)")
 def test_jump_does_not_change_selection(self):self.js("S.active=2;goToActiveChart();assert.equal(S.active,2)")
 def test_latest_default(self):self.js("renderCursorStatus();assert(readout.textContent.startsWith('Latest loaded · Chart 1 · M1'));assert.equal(readout.dataset.mode,'latest')")
 def test_active_latest_values(self):self.js("S.active=3;renderCursorStatus();assert(readout.textContent.includes('Chart 4 · H1'));assert(readout.textContent.includes('O 4.00'));assert(readout.textContent.includes('V 13'))")
 def test_hover_provenance(self):self.js("renderCursorStatus(S.charts[2],0);assert(readout.textContent.startsWith('Hovered · Chart 3 · M15'));assert.equal(readout.dataset.mode,'hover');assert.equal(S.active,0)")
 def test_leave_resets(self):self.js("renderCursorStatus(S.charts[2],0);renderCursorStatus();assert(readout.textContent.startsWith('Latest loaded · Chart 1 · M1'))")
 def test_selection_resets(self):self.js("renderCursorStatus(S.charts[2],0);S.active=3;renderCursorStatus();assert(readout.textContent.startsWith('Latest loaded · Chart 4 · H1'))")
 def test_missing_candle_clears_numbers(self):
  self.assertIn("renderCursorStatus();renderCandleData();renderTerminalContext(message||'WAITING');}",HTML)
  self.js("renderCursorStatus();S.charts[0].data=[];renderCursorStatus();assert(readout.textContent.endsWith('No loaded candle'));assert(!readout.textContent.includes('O 1.00'))")
 def test_missing_chart(self):self.js("S.charts=[];renderCursorStatus();assert(readout.textContent.includes('Chart 1 · M1'));assert(readout.textContent.endsWith('No loaded candle'))")
 def test_invalid_hover_uses_active(self):self.js("for(const i of [-1,.5,NaN,8]){renderCursorStatus(S.charts[2],i);assert(readout.textContent.startsWith('Latest loaded · Chart 1'))}")
 def test_hidden_hover_uses_active(self):self.js("S.layout=1;renderCursorStatus(S.charts[2],0);assert(readout.textContent.startsWith('Latest loaded · Chart 1'))")
 def test_replay_label_active_only(self):self.js("S.replay=true;renderCursorStatus();assert(readout.textContent.includes(' · Replay'));renderCursorStatus(S.charts[2],0);assert(!readout.textContent.includes(' · Replay'))")
 def test_replay_values_follow_retained_data(self):self.js("S.replay=true;S.charts[0].data.push({o:11,h:13,l:10,c:12,v:20});renderCursorStatus();assert(readout.textContent.includes('O 11.00'));assert(readout.textContent.includes('C 12.00'))")
 def test_plain_text_only(self):self.assertNotIn('innerHTML',HELPERS);self.assertIn('el.textContent=',HELPERS)
 def test_keyboard_focus_target(self):self.assertIn('data-index="${i}" tabindex="-1" role="region"',HTML)
 def test_jump_native_control(self):self.assertIn('id="goToActiveChart" onclick="goToActiveChart()">Go to active chart</button>',HTML)
 def test_footer_group_not_live(self):self.assertIn('class="cursor-readout" role="group" aria-label="Chart candle details"',HTML);self.assertNotIn('aria-live',HTML[HTML.index('id="cursorStatus"'):HTML.index('id="cursorStatus"')+160])
 def test_readout_responsive_and_focus_inset(self):self.assertIn('overflow-wrap:anywhere',CSS);self.assertIn('.chart:focus-visible{outline:3px solid var(--blue);outline-offset:-4px}',CSS)
