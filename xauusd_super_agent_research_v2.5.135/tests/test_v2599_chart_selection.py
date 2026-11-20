"""Presentation-only ownership controls; actual JavaScript executed via Node."""
import json
from pathlib import Path
import subprocess
import unittest
ROOT=Path(__file__).resolve().parents[1]
HTML=((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text())
CSS=(ROOT/'static/workspace_ui.css').read_text()
HELPERS=HTML[HTML.index('function activateChart('):HTML.index('function syncTFButtons(')]
class ChartSelectionTests(unittest.TestCase):
 def run_js(self,code):
  pre='''const assert=require('assert');let calls=[];const S={active:0,layout:4,tf:['M1','M5','M15','H1']};const select={dataset:{},value:'',innerHTML:''};const charts=Array.from({length:4},()=>({attrs:{},active:false,classList:{toggle(k,v){this.owner.active=v}},setAttribute(k,v){this.attrs[k]=v}}));charts.forEach(x=>x.classList.owner=x);const document={getElementById(id){assert.equal(id,'activeChartSelect');return select},querySelectorAll(q){assert.equal(q,'.chart');return charts}};function esc(s){return s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')}function syncTFButtons(){calls.push('sync');syncChartSelection()}function updateSide(){calls.push('side')};'''
  r=subprocess.run(['node','-e',pre+HELPERS+code],capture_output=True,text=True)
  self.assertEqual(r.returncode,0,r.stderr)
 def test_activate_valid(self):self.run_js("assert.equal(activateChart(2),true);assert.equal(S.active,2);assert.deepEqual(calls,['sync','side'])")
 def test_reject_negative(self):self.run_js("assert.equal(activateChart(-1),false);assert.equal(S.active,0);assert.equal(calls.length,0)")
 def test_reject_hidden(self):self.run_js("S.layout=2;assert.equal(activateChart(2),false);assert.equal(calls.length,0)")
 def test_reject_fraction(self):self.run_js("assert.equal(activateChart(.5),false);assert.equal(calls.length,0)")
 def test_reject_string(self):self.run_js("assert.equal(activateChart('1'),false);assert.equal(calls.length,0)")
 def test_reject_nonfinite(self):self.run_js("for(const x of [NaN,Infinity,null,undefined])assert.equal(activateChart(x),false);assert.equal(calls.length,0)")
 def test_options_visible_only(self):self.run_js("S.layout=2;syncChartSelection();assert.equal((select.innerHTML.match(/<option/g)||[]).length,2);assert(!select.innerHTML.includes('M15'))")
 def test_option_labels(self):self.run_js("syncChartSelection();assert(select.innerHTML.includes('Chart 4 · H1'))")
 def test_selected_value(self):self.run_js("activateChart(3);assert.equal(select.value,'3')")
 def test_one_active_region(self):self.run_js("activateChart(1);assert.equal(charts.filter(x=>x.active).length,1);assert.equal(charts[1].attrs['aria-current'],'true');assert.equal(charts[0].attrs['aria-current'],'false')")
 def test_region_names(self):self.run_js("syncChartSelection();assert.equal(charts[2].attrs['aria-label'],'Chart 3 · XAUUSD · M15')")
 def test_tf_updates_options(self):self.run_js("syncChartSelection();S.tf[1]='H4';syncChartSelection();assert(select.innerHTML.includes('Chart 2 · H4'));assert.equal(charts[1].attrs['aria-label'],'Chart 2 · XAUUSD · H4')")
 def test_same_options_not_rebuilt(self):self.run_js("syncChartSelection();select.innerHTML='sentinel';syncChartSelection();assert.equal(select.innerHTML,'sentinel')")
 def test_layout_updates_options(self):self.run_js("syncChartSelection();S.layout=1;syncChartSelection();assert.equal((select.innerHTML.match(/<option/g)||[]).length,1)")
 def test_labels_escape_text(self):self.run_js("S.tf[0]='<unsafe>';syncChartSelection();assert(!select.innerHTML.includes('<unsafe>'));assert(select.innerHTML.includes('&lt;unsafe&gt;'))")
 def test_native_labelled_selector(self):
  self.assertIn('for="activeChartSelect"',HTML);self.assertIn('aria-describedby="activeChartHelp"',HTML);self.assertIn('onchange="activateChart(Number(this.value))"',HTML)
 def test_marker_and_region_markup(self):
  self.assertIn('class="active-chart-marker">Active</span>',HTML);self.assertIn('role="region" aria-label="Chart ${i+1}',HTML)
 def test_overlay_does_not_intercept(self):
  rule=CSS[CSS.index('body[data-workspace-page="terminal"] .chart.active::after'):].split('}',1)[0]
  self.assertIn('pointer-events:none',rule);self.assertIn('border:2px solid var(--blue)',rule);self.assertIn('z-index:5',rule)
 def test_pointer_uses_same_helper(self):self.assertIn("this.el.addEventListener('click',()=>activateChart(this.index))",HTML)
 def test_selector_has_touch_target(self):self.assertIn('.active-chart-control select{width:100%;min-width:0;min-height:44px',CSS)
