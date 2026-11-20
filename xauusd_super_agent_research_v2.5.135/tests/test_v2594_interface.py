"""UI regressions; synthetic Chromium feature/fault checks accompany release evidence."""
import json,re,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class InterfaceTests(unittest.TestCase):
 def terminal(self):return ((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text())
 def run_data(self,chart,body):
  source=self.terminal();fn=source[source.index('function renderCandleData()'):source.index('function showCandleData()')]
  setup="const assert=require('assert'),S={active:0,replay:false,charts:["+json.dumps(chart)+"]};const elements={};const document={getElementById(id){return elements[id]||(elements[id]={})}};const esc=v=>String(v??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c]));"
  p=subprocess.run(['node','-e',setup+fn+body],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr)
 def candles(self,n=12):return {'tf':'M5','data':[{'t':f'row-{i}','o':100+i,'h':102+i,'l':99+i,'c':101+i,'v':i} for i in range(n)]}
 def test_empty_data_is_explicit(self):self.run_data({'tf':'M5','data':[]},"renderCandleData();assert(elements.candleDataRows.innerHTML.includes('Waiting'));assert(elements.candleDataStatus.textContent.includes('No verified'))")
 def test_latest_ten_only(self):self.run_data(self.candles(),"renderCandleData();assert.equal((elements.candleDataRows.innerHTML.match(/<tr>/g)||[]).length,10);assert(!elements.candleDataRows.innerHTML.includes('row-1<'))")
 def test_newest_first(self):self.run_data(self.candles(),"renderCandleData();assert(elements.candleDataRows.innerHTML.indexOf('row-11')<elements.candleDataRows.innerHTML.indexOf('row-10'))")
 def test_native_precision_not_rounded(self):
  c=self.candles(1);c['data'][0]['o']=123.456789;self.run_data(c,"renderCandleData();assert(elements.candleDataRows.innerHTML.includes('123.456789'))")
 def test_timestamp_is_escaped(self):
  c=self.candles(1);c['data'][0]['t']='<img src=x>';self.run_data(c,"renderCandleData();assert(!elements.candleDataRows.innerHTML.includes('<img'));assert(elements.candleDataRows.innerHTML.includes('&lt;img'))")
 def test_historical_replay_is_labelled(self):self.run_data(self.candles(1),"S.replay=true;renderCandleData();assert(elements.candleDataStatus.textContent.includes('Historical replay'))")
 def test_absent_chart_safe(self):self.run_data(None,"renderCandleData();assert(elements.candleDataRows.innerHTML.includes('Waiting'))")
 def test_source_rows_not_reordered(self):self.run_data(self.candles(),"const before=JSON.stringify(S.charts);renderCandleData();assert.equal(JSON.stringify(S.charts),before)")
 def test_table_is_locally_scrollable_and_named(self):
  s=self.terminal();self.assertIn('class="candle-table-scroll ws-table"',s);self.assertIn('aria-label="Latest closed candles, scroll horizontally"',s);self.assertIn('scope="col"',s)
 def test_refresh_preserves_replay(self):
  s=self.terminal();f=s[s.index('async function refreshCharts()'):s.index("document.addEventListener('click'",s.index('async function refreshCharts()'))];self.assertLess(f.index('if(S.replay)'),f.index('await poll()'));self.assertIn('finally{refreshCharts.busy=false',f)
 def test_focus_has_escape_and_pressed_state(self):
  s=self.terminal();self.assertIn('aria-pressed="false"',s);self.assertIn("toggleFocus(false)",s);self.assertIn("b.setAttribute('aria-pressed',String(active))",s)
 def test_empty_success_clears_chart_metadata(self):
  s=self.terminal();segment=s[s.index('if(!this.data.length){this.calc={}'):s.index('}else{this.compute();this.draw();}updateSide();')];self.assertIn(".clearRect(",segment);self.assertIn("querySelector('.legend').textContent=''",segment);self.assertIn("querySelector('.chart-meta').textContent=''",segment)
if __name__=='__main__':unittest.main()
