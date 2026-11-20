"""Display-only regression boundaries. Browser fixtures are in release evidence."""
import json, shutil, subprocess, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
@unittest.skipUnless(shutil.which('node'),'Node required for dashboard JavaScript contracts')
class DashboardBoundaryTests(unittest.TestCase):
    def run_js(self,body):
        p=subprocess.run(['node','-e',"const assert=require('assert'),v=require('./static/dashboard_view.js');const row=p=>({o:p,h:p,l:p,c:p,v:0});"+body],cwd=ROOT,text=True,capture_output=True)
        self.assertEqual(p.returncode,0,p.stderr)
    def test_flat_prices_get_nonzero_extent(self):self.run_js('for(const p of [1,100,2650]){const e=v.priceExtent([row(p)]);assert(e.min<p&&e.max>p)}')
    def test_extreme_prices_get_finite_extent(self):self.run_js('for(const p of [Number.MIN_VALUE,1e-300,1e200,Number.MAX_VALUE]){let e=v.priceExtent([row(p)]);assert(e&&Number.isFinite(e.min)&&Number.isFinite(e.max)&&e.max>e.min)}')
    def test_extreme_prices_have_bounded_labels(self):self.run_js('for(const p of [Number.MIN_VALUE,1e-300,1e200,Number.MAX_VALUE])assert(v.formatPrice(p).length<24)')
    def test_invalid_geometry_refused(self):self.run_js('assert.equal(v.priceExtent([{o:5,h:2,l:1,c:3,v:4}]),null)')
    def test_non_numeric_and_nonfinite_refused(self):self.run_js('for(const p of [NaN,Infinity,0,-1,"5"])assert.equal(v.priceExtent([row(p)]),null)')
    def test_invalid_volume_refused(self):self.run_js('assert(!v.candlesValid([{...row(5),v:-1}]))')
    def test_empty_candles_refused(self):self.run_js('for(const x of [null,[],{}])assert.equal(v.priceExtent(x),null)')
    def test_only_valid_levels_expand_extent(self):self.run_js('let e=v.priceExtent([row(100)],[50,200,NaN,Infinity,-1]);assert(e.min<50&&e.max>200)')
    def test_missing_price_label_is_explicit(self):self.run_js('assert.equal(v.formatPrice(NaN),"—")')
class DashboardSourceTests(unittest.TestCase):
    def setUp(self):self.html=((ROOT/'dashboard.html').read_text()+(ROOT/'static/dashboard_page.css').read_text()+(ROOT/'static/dashboard_page.js').read_text());self.css=(ROOT/'static/dashboard_refresh.css').read_text()
    def test_single_flight_has_finally_release(self):self.assertIn('if(fetchRender.inFlight)return;',self.html);self.assertIn('clearTimeout(timer);fetchRender.inFlight=false;',self.html)
    def test_missing_timeframe_not_retained(self):self.assertIn('G.candles=data.candles&&data.candles[G.cTF]||null;',self.html)
    def test_research_status_always_present(self):self.assertIn('Research only',self.html);self.assertIn('Execution disabled',self.html)
    def test_reduced_motion_and_focus(self):self.assertIn('prefers-reduced-motion:reduce',self.css);self.assertIn(':focus-visible',self.css)
    def test_mobile_reading_order_chart_first(self):self.assertLess(self.html.index('id="mid"'),self.html.index('id="left"'))
    def test_volume_scale_is_precomputed(self):self.assertIn('const maxVolume=vols.reduce(',self.html);self.assertNotIn('Math.max(...vols)',self.html)
    def test_nonfinite_setup_levels_not_drawn(self):self.assertIn('const p=signalCardNumber(price);if(p===null||p<=0)return;',self.html)
if __name__=='__main__':unittest.main()
