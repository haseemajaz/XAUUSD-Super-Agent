from pathlib import Path
import subprocess,unittest,json
R=Path(__file__).resolve().parents[1]
class StoredOutcomesContracts(unittest.TestCase):
 def node(self,body):
  observation={'name':'sample','direction':'BUY','grade':'A','timeframe':'M5','outcome':'win','pnl_r':1.5}
  fixture={'analytics_contract':'stored-outcomes-v1','generated':'2026-01-01T00:00:00Z','ready':True,'total_trades':2,'wins':1,'losses':1,'expired':0,'pending':0,'errors':0,'win_rate':50,'total_r':0.5,'expectancy':0.25,'avg_win_r':1.5,'avg_loss_r':-1,'max_drawdown_r':1,'profit_factor':1.5,'by_strategy':{'sample':{'total':2,'wins':1,'losses':1,'win_rate':50,'total_r':.5}},'by_grade':{},'by_timeframe':{'M5':{'total':2,'wins':1,'win_rate':50,'total_r':.5}},'grade_cohorts':[{'scoring_policy':'unknown','resolution_method':'manual','total':2,'comparable':False,'by_grade':{}}],'recent_trades':[observation,{**observation,'outcome':'loss','pnl_r':-1}],'equity_curve':[{'cum_r':1.5},{'cum_r':0.5}]}
  js="const assert=require('assert'),api=require("+json.dumps(str(R/'static/stored_outcomes.js'))+");const d="+json.dumps(fixture)+";(async()=>{"+body+"})().catch(e=>{console.error(e);process.exit(1)});"
  p=subprocess.run(['node','-e',js],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr)
 def test_valid(self):self.node("assert.equal(api.classify(d,true).kind,'ready')")
 def test_null_pf_is_valid(self):self.node("d.profit_factor=null;assert.equal(api.classify(d,true).kind,'ready')")
 # v2.5.138 Bundle A (audit T1): a numeric profit_factor of 0 contradicts
 # this fixture's real gross win/loss (1.5 / 1.0); layer-2 reconciliation
 # now hides such packets. (Null pf stays valid: it is the legacy
 # "undefined" display state, not a numeric claim.)
 def test_zero_pf_is_valid(self):self.node("d.profit_factor=0;assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_http_failure(self):self.node("assert.equal(api.classify(d,false).kind,'unavailable')")
 def test_error_body(self):self.node("d.error='Unavailable';assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_non_object(self):self.node("for(const x of [null,[],true,'ready',4])assert.equal(api.classify(x,true).kind,'unavailable')")
 def test_ready_boolean(self):self.node("for(const x of ['true',1,null,undefined]){d.ready=x;assert.equal(api.classify(d,true).kind,'unavailable')}")
 def test_empty(self):self.node("assert.equal(api.classify({analytics_contract:'stored-outcomes-v1',ready:false,total:0},true).kind,'empty')")
 def test_pending_only(self):self.node("assert.equal(api.classify({analytics_contract:'stored-outcomes-v1',ready:false,total:3,pending:3,expired:0,errors:0},true).kind,'empty')")
 def test_empty_requires_count(self):self.node("assert.equal(api.classify({ready:false},true).kind,'unavailable')")
 def test_empty_error_not_empty(self):self.node("assert.equal(api.classify({ready:false,total:0,error:'DB unavailable'},true).kind,'unavailable')")
 def test_counts(self):self.node("for(const x of [-1,1.5,'2',Infinity]){d.total_trades=x;assert.equal(api.classify(d,true).kind,'unavailable')}")
 def test_ready_zero_count(self):self.node("d.total_trades=0;assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_nonfinite_metrics(self):self.node("for(const k of ['win_rate','total_r','expectancy','avg_win_r','max_drawdown_r']){const v=d[k];d[k]=NaN;assert.equal(api.classify(d,true).kind,'unavailable');d[k]=v}")
 def test_missing_metric(self):self.node("delete d.expectancy;assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_rate_range(self):self.node("d.win_rate=101;assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_negative_pf(self):self.node("d.profit_factor=-1;assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_missing_curve(self):self.node("d.equity_curve=[];assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_invalid_curve(self):self.node("d.equity_curve=[{cum_r:Infinity}];assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_bad_breakdown(self):self.node("d.by_strategy=[];assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_nested_breakdown_types(self):self.node("d.by_grade={A:{total:1,win_rate:'50',total_r:1}};assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_nested_observation_types(self):self.node("d.recent_trades=[{name:'x',direction:'BUY',grade:'A',timeframe:'M5',outcome:'win',pnl_r:'<img>'}];assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_classify_does_not_mutate(self):self.node("const s=JSON.stringify(d);api.classify(d,true);assert.equal(JSON.stringify(d),s)")
 def test_get_only_and_unchanged_payload(self):self.node("let args,got;const loader=api.createLoader({request:async(...a)=>{args=a;return {ok:true,json:async()=>d}},view:()=>{},render:x=>got=x});await loader.load();assert.equal(args[0],'/api/db/backtest');assert.equal(args[1].method,'GET');assert.equal(args[1].cache,'no-store');assert.strictEqual(got,d)")
 def test_single_flight(self):self.node("let release,calls=0;const loader=api.createLoader({request:()=>{calls++;return new Promise(r=>release=r)},view:()=>{},render:()=>{}});const a=loader.load(),b=loader.load();assert.strictEqual(a,b);await Promise.resolve();release({ok:true,json:async()=>d});await a;assert.equal(calls,1)")
 def test_loading_then_ready(self):self.node("const states=[];const l=api.createLoader({request:async()=>({ok:true,json:async()=>d}),view:k=>states.push(k),render:()=>{}});await l.load();assert.deepEqual(states,['loading','ready'])")
 def test_empty_never_renders(self):self.node("let rendered=false,last;const l=api.createLoader({request:async()=>({ok:true,json:async()=>({analytics_contract:'stored-outcomes-v1',ready:false,total:0})}),view:k=>last=k,render:()=>rendered=true});await l.load();assert.equal(last,'empty');assert.equal(rendered,false)")
 def test_render_error_hides_data(self):self.node("let last;const l=api.createLoader({request:async()=>({ok:true,json:async()=>d}),view:k=>last=k,render:()=>{throw Error('bad renderer')}});await l.load();assert.equal(last,'unavailable')")
 def test_sync_failure_can_retry(self):self.node("let calls=0;const l=api.createLoader({request:()=>{calls++;throw Error('offline')},view:()=>{},render:()=>{}});await l.load();await l.load();assert.equal(calls,2)")
 def test_invalid_json(self):self.node("let last;const l=api.createLoader({request:async()=>({ok:true,json:async()=>{throw Error('invalid JSON')}}),view:k=>last=k,render:()=>{}});await l.load();assert.equal(last,'unavailable')")
 def test_timeout(self):self.node("let msg;const l=api.createLoader({timeoutMs:2,request:(_,o)=>new Promise((r,j)=>o.signal.addEventListener('abort',()=>j(Object.assign(Error('timeout'),{name:'AbortError'})))),view:(k,m)=>msg=m,render:()=>{}});await l.load();assert(msg.includes('timed out'))")
 def test_old_callback_invalidated(self):self.node("let gate;const l=api.createLoader({request:async()=>({ok:true,json:async()=>d}),view:()=>{},render:(_,g)=>gate=g});await l.load();const old=gate;assert(old());const p=l.load();assert(!old());await p;assert(gate())")
 def test_gate_true_during_render(self):self.node("const l=api.createLoader({request:async()=>({ok:true,json:async()=>d}),view:()=>{},render:(_,g)=>assert(g())});await l.load()")
 def test_dom_states(self):
  h=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text());self.assertIn("data.hidden=!ready",h);self.assertIn("setAttribute('aria-busy',String(busy))",h)
 def test_no_legacy_startup_job_following(self):
  h=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text());self.assertIn('function btCheckExisting(){return btLoadResults();}',h)
 def test_existing_breakdowns_connected(self):
  h=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text());self.assertIn('btRenderGrades(d.by_grade||{},d.grade_cohorts)',h);self.assertIn('btRenderTF(d.by_timeframe||{})',h);self.assertIn('btRenderRecentTrades(d.recent_trades||[])',h)
 def test_null_pf_not_zero(self):self.assertIn("d.profit_factor===null?'Not defined'",((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text()))
 def test_full_names(self):
  h=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text());self.assertNotIn("esc(name.length>24?name.slice(0,24)",h);self.assertNotIn("esc(t.name.length>18?t.name.slice(0,18)",h)
 def test_absent_mc_hidden(self):self.assertIn("getElementById('bt-mc-block').hidden=!d.monte_carlo",((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text()))
 def test_static_helper_no_writes(self):
  s=(R/'static/stored_outcomes.js').read_text();self.assertNotIn("method:'POST'",s);self.assertNotIn('localStorage',s)
 def test_mobile_layout_and_focus(self):
  css=(R/'static/stored_outcomes.css').read_text();self.assertIn(':focus-visible',css);self.assertIn('min-height:44px',css);self.assertIn('@media(max-width:350px)',css)
 def test_current_guide(self):self.assertIn('Execution remains disabled',(R/'archive/START_HERE_v2.5.127.md').read_text())
if __name__=='__main__':unittest.main()
