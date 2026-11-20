"""Display-only lower-study scaling and control contracts; calculations unchanged."""
from pathlib import Path
import subprocess, unittest
R=Path(__file__).resolve().parents[1]
class StudyPresentationTests(unittest.TestCase):
 def source(self):return ((R/'xau_terminal.html').read_text()+(R/'static/terminal_page.js').read_text())
 def scale(self,body):
  s=self.source();fn=s[s.index(' studyScale(g,id){'):s.index('\n studies(c,g){')].strip().replace('studyScale(g,id){','function studyScale(g,id){',1)
  setup="const assert=require('assert');const context={h:500,calc:{}},g={top:100,priceH:200,start:0,end:3,rows:[{v:0},{v:20},{v:50}]};const run=id=>studyScale.call(context,g,id);"
  p=subprocess.run(['node','-e',fn+setup+body],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr)
 def test_macd_includes_signal(self):self.scale("context.calc={macd:[.1,.1,.1],signal:[10,10,10]};let q=run('macd');assert(q.hi>10);assert(q.lo<0)")
 def test_macd_negative_includes_zero(self):self.scale("context.calc={macd:[-5,-4,-3],signal:[-1,-2,-1]};let q=run('macd');assert(q.hi>0);assert(q.lo<-5)")
 def test_flat_zero_finite(self):self.scale("context.calc={macd:[0,0,0],signal:[0,0,0]};let q=run('macd');assert(q.lo<q.hi);assert(Number.isFinite(q.y(0)))")
 def test_flat_nonzero_finite(self):self.scale("context.calc.atr=[2,2,2];let q=run('atr');assert(q.lo<2&&q.hi>2);assert(Number.isFinite(q.y(2)))")
 def test_null_atr_unavailable(self):self.scale("context.calc.atr=[null,null,null];assert.equal(run('atr').ready,false)")
 def test_absent_series_unavailable(self):self.scale("assert.equal(run('atr').ready,false)")
 def test_nonfinite_ignored(self):self.scale("context.calc.atr=[NaN,Infinity,2];let q=run('atr');assert(q.ready);assert(Number.isFinite(q.hi))")
 def test_rsi_fixed_bounds(self):self.scale("context.calc.rsi=[25,50,80];let q=run('rsi');assert.equal(q.lo,0);assert.equal(q.hi,100)")
 def test_rsi_null_not_available(self):self.scale("context.calc.rsi=[null,null,null];assert.equal(run('rsi').ready,false)")
 def test_volume_zero_baseline(self):self.scale("let q=run('volume');assert.equal(q.lo,0);assert.equal(q.hi,50)")
 def test_volume_flat_zero_finite(self):self.scale("g.rows=[{v:0},{v:0}];let q=run('volume');assert.equal(q.hi,1);assert(Number.isFinite(q.y(0)))")
 def test_range_slice_only(self):self.scale("context.calc.atr=[999,1,2];g.start=1;let q=run('atr');assert(q.hi<10)")
 def test_input_arrays_not_mutated(self):self.scale("context.calc={macd:[1,2,3],signal:[4,5,6]};const before=JSON.stringify(context.calc);run('macd');assert.equal(JSON.stringify(context.calc),before)")
 def test_data_map_inside_pane(self):self.scale("context.calc={macd:[-3,0,3],signal:[5,1,-1]};let q=run('macd');for(let v of [-3,0,3,5,1,-1])assert(q.y(v)>=q.plotTop&&q.y(v)<=q.plotBottom)")
 def test_no_plot_room_unavailable(self):self.scale("context.h=300;context.calc.atr=[1,2,3];assert.equal(run('atr').ready,false)")
 def test_focus_replacement_restored(self):
  s=self.source();self.assertIn('document.activeElement',s);self.assertIn('focusId&&focusList',s);self.assertIn('focus({preventScroll:true})',s)
 def test_layout_pressed_contract(self):
  s=self.source()
  for n in [1,2,4]:self.assertIn(f'data-layout="{n}"',s)
  self.assertIn("setAttribute('aria-pressed'",s)
 def test_compact_rsi_labels_not_crowded(self):self.assertIn('q.plotBottom-q.plotTop<90?[70,30]:[100,70,30,0]',self.source())
 def test_study_minimum_reserved_height(self):self.assertIn('bottom=study?Math.max(128,this.h*.28):24',self.source())
 def test_macd_signal_key_and_missing_history(self):
  s=self.source();self.assertIn('Signal9 ',s);self.assertIn('Study unavailable or more candles needed.',s);self.assertIn("dashed?[5,3]:[]",s)
if __name__=='__main__':unittest.main()
