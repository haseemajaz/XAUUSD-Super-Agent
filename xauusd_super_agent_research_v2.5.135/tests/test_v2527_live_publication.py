"""Synthetic Python endpoint/publication and real JS function regressions."""
import ast
import copy
from datetime import datetime,timezone
import io,json,os,threading,time,subprocess
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from live_publication import safe_live_view
ROOT=Path(__file__).resolve().parents[1]
A='a'*64


def sample(**overrides):
    now=time.time()
    result={'connected':True,'error':'','price':100.001234,'bid':100.,'ask':100.002468,'spread':.002468,
        'last_scan_epoch':now,'last_quote_epoch':now,'scan_count':1,'account_identity_sha256':A,
        'symbol':'XAUUSDm','account':{'account_identity_sha256':A},'timestamp':'now',
        'signals':[{'name':'signal'}],'opportunities':[{'id':'candidate'}],'opportunity_events':[],
        'radar':{'candidates':[{'id':'candidate'}]},'ma_rsi':{},'smc_price_action':{},'fib_fvg':{},
        'candles':{'M1':[{'t':datetime.now(timezone.utc).isoformat(),'o':100.,'h':101.,'l':99.,'c':100.,'v':1.}]},
        'ai_export_snapshot':{'internal':'large cached evidence'}}
    result.update(overrides);return result


def functions(scope,*names):
    tree=ast.parse((ROOT/'server.py').read_text());nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    for n in nodes:n.decorator_list=[]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),'<server-functions>','exec'),scope)
    return scope


class LiveViewTests(unittest.TestCase):
    def test_fresh_view_copies_valid_quote_scope_and_preserves_precision(self):
        raw=sample();view=safe_live_view(raw,scan_interval=10)
        self.assertTrue(view['ready']);self.assertFalse(view['stale']);self.assertEqual(view['price'],100.001234)
        self.assertEqual(view['publication']['symbol'],'XAUUSDm');view['signals'][0]['name']='mutated'
        self.assertEqual(raw['signals'][0]['name'],'signal');self.assertFalse(view['execution_enabled'])

    def test_stale_quote_cannot_be_hidden_by_a_fresh_scanner_poll(self):
        raw=sample(last_quote_epoch=time.time()-31)
        view=safe_live_view(raw,scan_interval=10)
        self.assertFalse(view['connected']);self.assertEqual(view['price'],0);self.assertEqual(view['signals'],[])
        self.assertEqual(view['account'],{});self.assertEqual(view['radar'],{});self.assertIsNone(view['publication'])

    def test_error_disconnected_and_invalid_scope_do_not_return_old_decisions(self):
        for changes in ({'connected':False},{'error':'account mismatch'},{'symbol':''},
                        {'account_identity_sha256':'bad'},{'account':{'account_identity_sha256':'b'*64}},{'scan_count':0}):
            with self.subTest(changes=changes):
                view=safe_live_view(sample(**changes),scan_interval=10)
                self.assertFalse(view['ready']);self.assertEqual(view['bid'],0);self.assertEqual(view['opportunities'],[])

    def test_future_naive_boolean_nonfinite_times_and_invalid_configuration_rejected(self):
        for changes in ({'last_quote_epoch':time.time()+3},{'last_scan_epoch':time.time()+3},
                        {'last_quote_epoch':float('nan')},{'last_scan_epoch':True},{'last_scan_epoch':'today'}):
            self.assertFalse(safe_live_view(sample(**changes),scan_interval=10)['ready'])
        for interval in (0,-1,True,float('inf'),'10'):
            self.assertFalse(safe_live_view(sample(),scan_interval=interval)['ready'])

    def test_scan_age_policy_and_independent_thirty_second_quote_cap(self):
        now=time.time()
        self.assertTrue(safe_live_view(sample(last_scan_epoch=now-20),scan_interval=10,as_of=now)['ready'])
        self.assertFalse(safe_live_view(sample(last_scan_epoch=now-31),scan_interval=10,as_of=now)['ready'])
        self.assertFalse(safe_live_view(sample(last_quote_epoch=now-31),scan_interval=30,as_of=now)['ready'])

    def test_invalid_or_contradictory_quote_geometry_is_blocked(self):
        for changes in ({'ask':99.},{'price':float('inf')},{'bid':0.},{'spread':-.1},
                        {'price':101.},{'spread':1.},{'price':True}):
            with self.subTest(changes=changes):self.assertFalse(safe_live_view(sample(**changes),scan_interval=10)['ready'])

    def test_internal_ai_evidence_is_omitted_from_normal_state_response(self):
        raw=sample();self.assertNotIn('ai_export_snapshot',safe_live_view(raw,scan_interval=10))
        self.assertIn('ai_export_snapshot',safe_live_view(raw,scan_interval=10,include_ai=True))

    def test_nonfinite_nested_payload_and_diagnostics_fail_closed(self):
        raw=sample(radar={'score':float('nan')},diag={'count':float('nan')})
        view=safe_live_view(raw,scan_interval=10)
        self.assertFalse(view['ready']);json.dumps(view,allow_nan=False);self.assertEqual(view['diag'],{})

    def test_missing_arrays_are_empty_and_malformed_payload_shapes_fail_closed(self):
        raw=sample();raw.pop('signals')
        self.assertEqual(safe_live_view(raw,scan_interval=10)['signals'],[])
        for changes in ({'signals':{}},{'radar':[]},{'opportunities':None}):
            self.assertFalse(safe_live_view(sample(**changes),scan_interval=10)['ready'])
        self.assertFalse(safe_live_view(None,scan_interval=10)['ready'])


class PublicationEndpointTests(unittest.TestCase):
    def scope(self,raw=None):
        self.raw=raw or sample();self.charts=copy.deepcopy(self.raw['candles'])
        scope={'state':self.raw,'state_lock':threading.Lock(),'chart_store':self.charts,
            'chart_store_lock':threading.Lock(),'SCAN_INTERVAL':10,'jsonify':lambda value:value,
            'TIMEFRAMES':['M1','M5'],'request':SimpleNamespace(args={}),
            'time':time,'io':io,'csv':__import__('csv'),'os':os,'VERSION':'2.5.27',
            'bt_lock':threading.Lock(),'bt_state':{'running':False},'app_stop_event':SimpleNamespace(is_set=lambda:False),
            'DB_AVAILABLE':False,'_cors_origins':set()}
        names=('_live_view','_publish_live_cycle','_invalidate_live_state','api_state','api_terminal_snapshot',
               'api_chart','api_opportunities','api_opportunities_summary','api_opportunities_export',
               'api_confluence','api_regime','api_system_status')
        return functions(scope,*names)

    def test_state_terminal_opportunities_and_status_agree_on_stale_quote(self):
        s=self.scope(sample(last_quote_epoch=time.time()-60))
        for name in ('api_state','api_terminal_snapshot'):
            result=s[name]();self.assertFalse(result['connected']);self.assertEqual(result['price'],0);self.assertTrue(result['stale'])
        self.assertEqual(s['api_opportunities']()['opportunities'],[])
        self.assertEqual(s['api_opportunities_summary']()['total'],0)
        self.assertTrue(s['api_system_status']()['stale']);self.assertNotEqual(s['api_system_status']()['health'],'healthy')

    def test_chart_has_resolved_symbol_publication_context_and_unrounded_prices(self):
        raw=sample();raw['candles']['M1'][0].update(o=100.001234,h=100.003456,l=100.000001,c=100.002345)
        s=self.scope(raw);result=s['api_chart']('M1')
        self.assertEqual(result['symbol'],'XAUUSDm');self.assertTrue(result['ready']);self.assertEqual(result['candles'][0]['o'],100.001234)
        self.assertEqual(result['publication']['account_identity_sha256'],A)

    def test_chart_after_staleness_returns_no_bars_without_exposing_cached_account(self):
        s=self.scope(sample(last_quote_epoch=time.time()-31));result=s['api_chart']('M1')
        self.assertEqual(result['candles'],[]);self.assertFalse(result['ready']);self.assertEqual(result['symbol'],'')

    def test_invalid_chart_timeframe_or_bar_query_is_still_rejected(self):
        s=self.scope();self.assertEqual(s['api_chart']('NOPE')[1],400)
        s['request'].args={'bars':'bad'};self.assertEqual(s['api_chart']('M1')[1],400)

    def test_stale_csv_regime_and_confluence_never_compute_from_old_evidence(self):
        s=self.scope(sample(connected=False))
        self.assertEqual(s['api_opportunities_export']()[1],503)
        self.assertIn('error',s['api_regime']());self.assertEqual(s['api_confluence']()[1],503);self.assertIn('error',s['api_confluence']()[0])

    def test_invalidation_clears_quotes_account_charts_and_internal_source(self):
        s=self.scope();s['_invalidate_live_state']('failed cycle')
        self.assertEqual(s['state']['price'],0);self.assertEqual(s['state']['account'],{})
        self.assertEqual(s['state']['ai_export_snapshot'],{});self.assertEqual(s['chart_store'],{})

    def test_atomic_publication_replaces_both_stores_with_one_identifier(self):
        s=self.scope();new=sample(price=200.,bid=199.9,ask=200.1,spread=.2)
        chart=copy.deepcopy(new['candles']);chart['M1'][0]['o']=100.0000123;new['candles']['M1'][0]['o']=100.0000123
        s['_publish_live_cycle'](new,chart)
        view,bars=s['_live_view'](include_charts=True)
        self.assertEqual(view['price'],200.);self.assertEqual(bars['M1'][0]['o'],100.0000123)
        self.assertEqual(len(view['publication']['publication_id']),32);self.assertEqual(view['scan_count'],2)

    def test_missing_opportunity_list_cannot_retain_an_old_snapshot(self):
        s=self.scope();before=copy.deepcopy(s['state']);charts=copy.deepcopy(s['chart_store'])
        new=sample();new.pop('opportunities')
        with self.assertRaisesRegex(ValueError,'without an opportunity list'):
            s['_publish_live_cycle'](new,new['candles'])
        self.assertEqual(s['state'],before);self.assertEqual(s['chart_store'],charts)

    def test_invalid_prepare_does_not_partially_change_either_store(self):
        s=self.scope();before=copy.deepcopy(s['state']);charts=copy.deepcopy(s['chart_store'])
        new=sample();new['candles']['M1'][0]['h']=0
        with self.assertRaises(ValueError):s['_publish_live_cycle'](new,new['candles'])
        self.assertEqual(s['state'],before);self.assertEqual(s['chart_store'],charts)

    def test_lock_wait_rechecks_quote_freshness_before_changing_stores(self):
        s=self.scope();before=copy.deepcopy(s['state']);charts=copy.deepcopy(s['chart_store'])
        now=time.time();published=sample()
        with patch('live_publication.time.time',side_effect=[now,now+35]),self.assertRaisesRegex(ValueError,'waiting'):
            s['_publish_live_cycle'](published,copy.deepcopy(published['candles']))
        self.assertEqual(s['state'],before);self.assertEqual(s['chart_store'],charts)

    def test_real_flask_client_masks_stale_views_and_refuses_csv_export(self):
        from flask import Flask,jsonify,request
        scope=self.scope(sample(last_quote_epoch=time.time()-60))
        app=Flask('synthetic-live-test',static_folder=str(ROOT/'static'))
        scope.update(app=app,jsonify=jsonify,request=request)
        tree=ast.parse((ROOT/'server.py').read_text())
        names={'api_state','api_chart','api_terminal_snapshot','api_opportunities_export'}
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        exec(compile(ast.Module(body=nodes,type_ignores=[]),'<real-routes>','exec'),scope)
        with app.test_client() as client:
            for path in ('/api/state','/api/terminal/snapshot'):
                response=client.get(path);self.assertEqual(response.status_code,200)
                self.assertFalse(response.json['connected']);self.assertEqual(response.json['price'],0)
            self.assertEqual(client.get('/api/chart/M1').json['candles'],[])
            self.assertEqual(client.get('/api/opportunities/export.csv').status_code,503)
            self.assertEqual(client.get('/api/chart/M1?bars=bad').status_code,400)
            response=client.get('/static/live_safety.js')
            try:self.assertEqual(response.status_code,200)
            finally:response.close()

    def test_real_flask_client_retains_fresh_precision_and_hides_internal_evidence(self):
        from flask import Flask,jsonify,request
        scope=self.scope();app=Flask('synthetic-fresh-test');scope.update(app=app,jsonify=jsonify,request=request)
        nodes=[n for n in ast.parse((ROOT/'server.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='api_state']
        exec(compile(ast.Module(body=nodes,type_ignores=[]),'<real-routes>','exec'),scope)
        with app.test_client() as client:
            data=client.get('/api/state').json
            self.assertTrue(data['ready']);self.assertEqual(data['price'],100.001234)
            self.assertNotIn('ai_export_snapshot',data)

    def test_shutdown_masks_cached_live_view_and_rejects_new_publication(self):
        s=self.scope();s['app_stop_event']=SimpleNamespace(is_set=lambda:True)
        self.assertFalse(s['_live_view']()['ready']);self.assertEqual(s['_live_view']()['price'],0)
        with self.assertRaisesRegex(ValueError,'shutdown'):s['_publish_live_cycle'](sample(),self.charts)

    def test_disconnect_failure_reports_original_error_without_undefined_traceback(self):
        source=ast.parse((ROOT/'server.py').read_text());loop=next(n for n in source.body if isinstance(n,ast.FunctionDef) and n.name=='scanner_loop')
        node=next(n for n in ast.walk(loop) if isinstance(n,ast.Try) and any('feed.disconnect()' in ast.unparse(x) for x in n.body))
        def fail():raise OSError('synthetic disconnect failure')
        with self.assertRaisesRegex(OSError,'synthetic disconnect failure'):
            exec(compile(ast.Module(body=[node],type_ignores=[]),'<cleanup>','exec'),{'feed':SimpleNamespace(disconnect=fail),'primary':None})

    def test_concurrent_reader_cannot_pair_new_chart_with_old_quote(self):
        s=self.scope();errors=[];stop=threading.Event()
        def writer():
            for i in range(50):
                n=sample(price=200+i,bid=199.9+i,ask=200.1+i,spread=.2)
                n['candles']['M1'][0].update(o=200+i,h=201+i,l=199+i,c=200+i)
                s['_publish_live_cycle'](n,n['candles'])
                time.sleep(.001)
            stop.set()
        # Seed the same observable invariant before racing.
        n=sample();n['candles']['M1'][0]['o']=n['price'];s['_publish_live_cycle'](n,n['candles'])
        worker=threading.Thread(target=writer);worker.start();reads=0
        while not stop.is_set():
            v,c=s['_live_view'](include_charts=True);reads+=1
            if v['price']!=c['M1'][0]['o']:errors.append((v['price'],c['M1'][0]['o']))
        worker.join(5);self.assertFalse(worker.is_alive());self.assertGreater(reads,0);self.assertEqual(errors,[])

    def test_scanner_chart_maps_no_longer_force_price_rounding(self):
        source=(ROOT/'server.py').read_text()
        self.assertNotIn('round(float(r["Open"]),',source);self.assertNotIn('round(float(r["Close"]),',source)


class BrowserSafetyTests(unittest.TestCase):
    def run_js(self,code):
        import shutil
        if shutil.which('node') is None:self.skipTest('Node.js required for browser-function regression tests')
        result=subprocess.run(['node','-e',code],cwd=ROOT,text=True,capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_shared_js_freshness_geometry_scope_and_crossing_rules(self):
        self.run_js('''const assert=require('assert'),f=require('./static/live_safety.js');const n=Date.now()/1000;
        const pub={publication_id:'c'.repeat(32),last_scan_epoch:n,last_quote_epoch:n,max_scan_age_seconds:30,account_identity_sha256:'a'.repeat(64),symbol:'XAUUSDm',scan_count:1};
        const s={connected:true,ready:true,stale:false,price:100,bid:99.9,ask:100.1,spread:.2,symbol:'XAUUSDm',account_identity_sha256:'a'.repeat(64),publication:pub};
        assert(f.isFresh(s));assert(!f.isFresh({...s,connected:false}));assert(!f.isFresh({...s,price:Infinity}));
        assert(!f.isFresh({...s,symbol:'OTHER'}));assert(!f.isFresh({...s,publication:{...pub,last_quote_epoch:n-31}}));
        assert(!f.isFresh({...s,publication:{...pub,last_scan_epoch:n+4}}));
        assert(!f.alertHit('cross',null,101,100));assert(f.alertHit('cross',99,101,100));
        assert(!f.alertHit('unknown',99,101,100));assert(f.alertHit('above',null,101,100));
        assert.strictEqual(f.observationKey(s),f.observationKey({...s}));''')

    def harness(self):
        return '''const fs=require('fs'),vm=require('vm'),assert=require('assert');
        const html=fs.readFileSync('xau_terminal.html','utf8'),scripts=[...html.matchAll(/<script[^>]*>([\\s\\S]*?)<\\/script>/g)].map(x=>x[1]).join('\\n')+fs.readFileSync('static/terminal_page.js','utf8');
        const named=name=>{let start=scripts.indexOf('function '+name+'(');if(scripts.slice(start-6,start)==='async ')start-=6;const rest=scripts.slice(start),end=rest.search(/\\n(?=(?:async )?function |setInterval\\()/);return end<0?rest:rest.slice(0,end);};
        const elements=new Map();const document={getElementById(id){if(!elements.has(id))elements.set(id,{textContent:'',className:'',dataset:{},classList:{remove(){},add(){},toggle(){},contains(){return false}}});return elements.get(id)}};
        const S={state:null,charts:[],active:0,tf:['M1'],alerts:[{active:true,condition:'above',price:99,last:90,scope:{account:'a'.repeat(64),symbol:'XAUUSDm'}}],replay:false,last:0};
        const context={S,document,window:{XauLiveSafety:require('./static/live_safety.js'),XauQuoteView:require('./static/terminal_quote_view.js'),XauStudySafety:require('./static/terminal_study_safety.js')},renderAlerts(){},saveWorkspace(){},toast(){context.fired++},fmt:n=>String(n),fired:0,AbortController,setTimeout,clearTimeout,Number,Date};
        vm.createContext(context);for(const name of ['validDrawingScope','sameDrawingScope','alertLevel','currentAlertScope','renderTerminalContext','renderCursorStatus','renderCandleData','markUnavailable','checkAlerts','poll'])vm.runInContext(named(name),context);
        const fresh=()=>{const n=Date.now()/1000;return {connected:true,ready:true,stale:false,price:100,bid:99.9,ask:100.1,spread:.2,symbol:'XAUUSDm',account_identity_sha256:'a'.repeat(64),scan_count:1,publication:{publication_id:'c'.repeat(32),scan_count:1,last_scan_epoch:n,last_quote_epoch:n,max_scan_age_seconds:30,account_identity_sha256:'a'.repeat(64),symbol:'XAUUSDm'}}};
        '''

    def test_actual_terminal_alert_function_never_fires_offline_or_in_replay(self):
        self.run_js(self.harness()+'''S.state={connected:false};context.checkAlerts(100);assert(S.alerts[0].active);assert.strictEqual(context.fired,0);
        S.state=fresh();S.replay=true;context.checkAlerts(100);assert(S.alerts[0].active);S.replay=false;context.checkAlerts(100);assert(!S.alerts[0].active);''')

    def test_actual_unavailable_handler_clears_price_and_crossing_baselines(self):
        self.run_js(self.harness()+'''S.state=fresh();S.last=100;S.quoteKey='old';S.alerts[0].condition='cross';context.markUnavailable('STALE');
        assert.strictEqual(S.last,0);assert.strictEqual(S.state,null);assert.strictEqual(S.alerts[0].last,null);
        S.state=fresh();context.checkAlerts(100);assert(S.alerts[0].active);assert.strictEqual(context.fired,0);''')

    def test_actual_poll_is_single_flight_and_clears_network_failure(self):
        self.run_js(self.harness()+'''context.updateSide=()=>{};let resolve1,calls=0;
        context.fetch=()=>new Promise(resolve=>{calls++;resolve1=resolve});
        const p1=context.poll(),p2=context.poll();const current=fresh();current.price=102;current.bid=101.9;current.ask=102.1;
        (async()=>{await p2;assert.strictEqual(calls,1);resolve1({ok:true,json:async()=>current});await p1;assert.strictEqual(S.last,102);
        context.fetch=async()=>{throw Error('offline')};await context.poll();assert.strictEqual(S.last,0);assert.strictEqual(S.state,null);assert.strictEqual(context.poll.busy,false);})();''')

    def test_actual_poll_does_not_check_alerts_for_duplicate_broker_observations(self):
        self.run_js(self.harness()+'''context.updateSide=()=>{};let count=0;context.checkAlerts=()=>{count++};const data=fresh();
        context.fetch=async()=>({ok:true,json:async()=>data});(async()=>{await context.poll();await context.poll();assert.strictEqual(count,1);})();''')

    def test_actual_chart_load_ignores_old_timeframe_response(self):
        self.run_js(self.harness()+'''context.updateSide=()=>{};
        const text=scripts.slice(scripts.indexOf(' async load(tf)'),scripts.indexOf(' compute()',scripts.indexOf(' async load(tf)'))).trim().replace(/^async load/,'async function load');vm.runInContext(text,context);
        let resolve1,resolve2,calls=0;context.fetch=()=>new Promise(resolve=>{if(++calls===1)resolve1=resolve;else resolve2=resolve});
        const c={data:[],view:60,ctx:{clearRect(){}},el:{querySelector:()=>({textContent:'',classList:{add(){},toggle(){}}})},compute(){},draw(){}};
        S.state=fresh();const a=context.load.call(c,'M1'),b=context.load.call(c,'M5'),p=S.state.publication;
        (async()=>{resolve2({ok:true,json:async()=>({ready:true,stale:false,closed_only:true,timeframe:'M5',symbol:'XAUUSDm',publication:p,candles:[{t:'new',o:200,h:201,l:199,c:200,v:1}]})});await b;
        resolve1({ok:true,json:async()=>({ready:true,stale:false,closed_only:true,timeframe:'M1',symbol:'XAUUSDm',publication:p,candles:[{t:'old',o:100,h:101,l:99,c:100,v:1}]})});await a;
        assert.strictEqual(c.tf,'M5');assert.strictEqual(c.data[0].c,200);})();''')

    def test_actual_time_labels_parse_existing_utc_offsets_without_extra_z(self):
        self.run_js(self.harness()+'''const line=scripts.split('\\n').find(x=>x.startsWith('function esc(v)'));
        vm.runInContext(line,context);const input='2026-01-01 05:00:00+05:00';
        assert.strictEqual(context.timeLabel(input),new Date('2026-01-01T05:00:00+05:00').toLocaleString([],{month:'short',day:'2-digit',hour:'2-digit',minute:'2-digit'}));
        assert.strictEqual(context.timeLabel('2026-01-01 05:00:00'),'2026-01-01 05:00:00');''')

    def test_actual_dashboard_pause_clears_selection_chart_and_healthy_status(self):
        self.run_js('''const fs=require('fs'),vm=require('vm'),assert=require('assert');
        const html=fs.readFileSync('dashboard.html','utf8'),scripts=[...html.matchAll(/<script[^>]*>([\\s\\S]*?)<\\/script>/g)].map(x=>x[1]).join('\\n')+fs.readFileSync('static/dashboard_page.js','utf8');
        const named=name=>{const rest=scripts.slice(scripts.indexOf('function '+name+'(')),end=rest.search(/\\n(?=(?:async )?function |setInterval\\()/);return end<0?rest:rest.slice(0,end);};
        const elements=new Map(),make=()=>({textContent:'',className:'',style:{},children:new Map(),querySelector(sel){if(!this.children.has(sel))this.children.set(sel,make());return this.children.get(sel)}}),document={getElementById(id){if(!elements.has(id))elements.set(id,make());return elements.get(id)}};
        const G={state:{connected:true},signals:[1],opportunities:[1],candles:[1],sel:{name:'old'},pSK:new Set(['old'])};
        const context={G,document,canvas:{width:10,height:10,attrs:{},setAttribute(k,v){this.attrs[k]=v}},ctx:{clearRect(){context.cleared=true}},rOps:data=>context.ops=data,rTop(){},rBias(){},rTFC(){},rSL(){},rSP(){},rPC(){},rSetups(){},rAcc(x){context.account=x},renderOpportunityRadar(){},window:{ResearchAlert:{hide(){context.alertHidden=true}}}};
        vm.createContext(context);vm.runInContext(named('clearSelectedSetup'),context);vm.runInContext(named('chartUnavailable'),context);vm.runInContext(named('pauseDashboard'),context);context.pauseDashboard('STALE');
        assert.strictEqual(G.state,null);assert.strictEqual(G.candles,null);assert.strictEqual(G.sel,null);assert.strictEqual(G.pSK.size,0);assert.strictEqual(context.ops.connected,false);assert.strictEqual(context.account,null);assert.strictEqual(context.alertHidden,true);assert.strictEqual(context.cleared,true);assert.strictEqual(context.canvas.attrs['aria-hidden'],'true');assert.strictEqual(document.getElementById('chart-empty').style.display,'flex');''')

    def test_client_sources_include_timeout_watchdog_and_chart_request_versioning(self):
        terminal=((ROOT/'xau_terminal.html').read_text()+(ROOT/'static/terminal_page.js').read_text());dashboard=((ROOT/'dashboard.html').read_text()+(ROOT/'static/dashboard_page.css').read_text()+(ROOT/'static/dashboard_page.js').read_text())
        for source in (terminal,dashboard):
            self.assertIn('/static/live_safety.js',source);self.assertIn('new AbortController()',source);self.assertIn('1000)',source)
        self.assertIn('requestId!==this.loadRequest',terminal);self.assertIn('seq!==fetchRender.latest',dashboard)
        self.assertIn('G.sel=null',dashboard);self.assertIn('G.candles=null',dashboard)


if __name__=='__main__':unittest.main()
