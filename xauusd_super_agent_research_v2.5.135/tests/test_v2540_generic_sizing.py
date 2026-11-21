"""Generic sizing/API/browser regression fixtures, not native broker evidence."""
import ast
from decimal import Decimal
import json
import math
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from flask import Flask,request,jsonify

ROOT=Path(__file__).resolve().parents[1]
from scope_builder import compile_production


class GenericSizingEndpointTests(unittest.TestCase):
    def setUp(self):
        app=Flask('generic-sizing');app.logger.disabled=True
        node=next(n for n in ast.parse((ROOT/'server.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='api_position_size');node.decorator_list=[]
        scope={'request':request,'jsonify':jsonify,'math':math}
        exec(compile_production([node],ROOT/'server.py'),scope)
        app.add_url_rule('/api/position-size',view_func=scope['api_position_size'])
        self.client=app.test_client()

    def size(self,**updates):
        values={'balance':1000,'entry':100,'sl':99};values.update(updates)
        response=self.client.get('/api/position-size',query_string=values)
        packet=response.get_json();json.dumps(packet,allow_nan=False)
        return response.status_code,packet

    def test_basic_budget_and_grid(self):
        status,p=self.size();self.assertEqual(status,200);self.assertTrue(p['approved'])
        self.assertEqual(p['lot_size'],.1);self.assertEqual(p['risk_actual'],10)

    def test_zero_distance_stop_is_invalid(self):
        status,p=self.size(sl=100);self.assertEqual(status,400);self.assertFalse(p['approved'])
        self.assertEqual(p['lot_size'],0)

    def test_nonpositive_required_inputs_are_400_not_success(self):
        for field in ('balance','entry','sl','pip_size','pip_value','min_lot','max_lot','lot_step','risk_pct'):
            for value in (0,-1):
                with self.subTest(field=field,value=value):
                    status,p=self.size(**{field:value});self.assertEqual(status,400);self.assertFalse(p['approved'])

    def test_bad_nonnumeric_and_nonfinite_inputs_are_controlled(self):
        for value in ('bad','nan','inf','True',''):
            with self.subTest(value=value):
                status,p=self.size(balance=value);self.assertEqual(status,400);self.assertFalse(p['approved'])

    def test_percentage_above_100_and_reversed_limits_rejected(self):
        for kwargs in ({'risk_pct':101},{'min_lot':.1,'max_lot':.01}):
            status,p=self.size(**kwargs);self.assertEqual(status,400);self.assertFalse(p['approved'])

    def test_zero_distance_cannot_receive_epsilon_lot(self):
        status,p=self.size(sl=100,min_lot=1e-13,lot_step=1e-13)
        self.assertEqual(status,400);self.assertFalse(p['approved'])

    def test_epsilon_does_not_cross_budget_or_cap(self):
        status,p=self.size(balance=1e-11,pip_size=1,pip_value=1,min_lot=1e-12,lot_step=1e-12)
        self.assertEqual(status,200);self.assertFalse(p['approved']);self.assertEqual(p['lot_size'],0)
        status,p=self.size(min_lot=.001,max_lot=.0099999999999,lot_step=.01)
        self.assertEqual(status,200);self.assertFalse(p['approved']);self.assertEqual(p['lot_size'],0)

    def test_sub_eight_decimal_lot_and_risk_are_preserved(self):
        status,p=self.size(min_lot=1e-9,max_lot=1e-9,lot_step=1e-9)
        self.assertEqual(status,200);self.assertTrue(p['approved']);self.assertEqual(p['lot_size'],1e-9)
        self.assertEqual(p['risk_actual'],1e-7);self.assertGreater(p['micro_lots'],0)

    def test_sub_cent_budget_and_risk_are_preserved(self):
        status,p=self.size(balance=.1,pip_size=1,pip_value=.1,min_lot=.001,lot_step=.001)
        self.assertEqual(status,200);self.assertTrue(p['approved'])
        self.assertEqual(p['risk_usd'],.001);self.assertEqual(p['risk_actual'],.001)

    def test_sub_five_decimal_stop_distance_is_preserved(self):
        status,p=self.size(entry=1.000000123,sl=1.00000012)
        self.assertEqual(status,200);self.assertGreater(p['sl_distance'],0);self.assertGreater(p['sl_pips'],0)

    def test_grid_caps_and_risk_invariants_across_steps(self):
        for step in (.01,.03,.1,.25,1e-9):
            for cap in (.009,.015,.029,.03,.11,.23,.499,1.01):
                with self.subTest(step=step,cap=cap):
                    status,p=self.size(min_lot=min(step,cap),lot_step=step,max_lot=cap)
                    self.assertEqual(status,200)
                    if p['approved']:
                        lots=Decimal(str(p['lot_size']))
                        self.assertEqual(lots%Decimal(str(step)),0)
                        self.assertLessEqual(lots,Decimal(str(cap)))
                        self.assertLessEqual(p['risk_actual'],p['risk_usd'])
                        self.assertGreater(p['lot_size'],0)
                    else:self.assertEqual(p['lot_size'],0);self.assertEqual(p['risk_actual'],0)

    def test_large_balance_budget_does_not_overflow_prematurely(self):
        status,p=self.size(balance=1e308,risk_pct=100)
        self.assertEqual(status,200);self.assertEqual(p['risk_usd'],1e308)
        self.assertTrue(p['approved']);self.assertLessEqual(p['risk_actual'],p['risk_usd'])

    def test_underflow_and_unreportable_ratios_fail_closed(self):
        for updates in ({'balance':5e-324,'risk_pct':1},{'entry':1e308,'sl':1,'pip_size':5e-324}):
            status,p=self.size(**updates);self.assertEqual(status,400);self.assertFalse(p['approved'])

    def test_duplicate_sizing_query_is_rejected(self):
        response=self.client.get('/api/position-size?balance=1000&entry=100&sl=99&risk_pct=1&risk_pct=50')
        self.assertEqual(response.status_code,400);self.assertFalse(response.get_json()['approved'])

    def test_generic_estimate_never_enables_execution(self):
        status,p=self.size();self.assertEqual(status,200);self.assertFalse(p['execution_enabled'])
        self.assertEqual(p['model'],'generic_pip_value_estimate');self.assertIn('broker',p['warning'])

    def test_helper_failure_is_500_and_finite_not_success(self):
        try:
            import generic_position_sizing  # noqa: F401 (import is the availability assertion)
        except ImportError:self.fail('strict sizing helper is unavailable')
        with patch('generic_position_sizing.estimate_position_size',side_effect=RuntimeError('fixture')),patch('traceback.print_exc') as trace:
            status,p=self.size();self.assertEqual(status,500);self.assertFalse(p['approved']);trace.assert_called_once()

    def test_helper_rejects_coercive_native_types_and_unknown_fields(self):
        from generic_position_sizing import estimate_position_size
        import numpy as np
        for value in (True,np.bool_(True),np.array([1000]),1000+1j):
            with self.subTest(kind=type(value)),self.assertRaises(ValueError):
                estimate_position_size(balance=value,entry=100,sl=99)
        with self.assertRaises(ValueError):estimate_position_size(balance=1000,entry=100,sl=99,unknown=1)


class GenericSizingBrowserTests(unittest.TestCase):
    def run_js(self,body):
        code=self.harness()+'''\n(async()=>{'''+body+'''\n})().catch(e=>{console.error(e);process.exit(1)});'''
        result=subprocess.run(['node','-e',code],cwd=ROOT,text=True,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)

    def harness(self):
        return r'''const fs=require('fs'),vm=require('vm'),assert=require('assert');
        const html=fs.readFileSync('static/dashboard_page.js','utf8'); // v2.5.136: dashboard script extracted from dashboard.html
        const section=html.slice(html.indexOf('// ── Position size calculator'),html.indexOf('// Recalculate when signal is clicked'));
        const elements=new Map(['ps-risk','ps-pv','ps-lot','ps-sl','ps-usd'].map(id=>[id,{value:'1',textContent:'old size'}]));
        const document={getElementById:id=>elements.get(id)||null};
        const n=Date.now()/1000;
        const state={connected:true,ready:true,stale:false,price:100,bid:99.9,ask:100.1,spread:.2,symbol:'XAUUSDm',account_identity_sha256:'a'.repeat(64),account:{balance:1000},publication:{publication_id:'c'.repeat(32),last_scan_epoch:n,last_quote_epoch:n,max_scan_age_seconds:30,account_identity_sha256:'a'.repeat(64),symbol:'XAUUSDm',scan_count:1}};
        const G={sel:{entry:100,sl:99},state};
        const context={G,document,URLSearchParams,window:{XauLiveSafety:require('./static/live_safety.js')}};
        vm.createContext(context);vm.runInContext(section,context);
        const valid=(lots=.1)=>({approved:true,lot_size:lots,sl_pips:100,risk_usd:10,risk_actual:lots*100});
        const packet=d=>({ok:true,json:async()=>d});
        const unavailable=()=>assert.strictEqual(elements.get('ps-lot').textContent,'Unavailable');
        '''

    def test_invalid_controls_never_default_to_one_percent(self):
        self.run_js('''let calls=0;context.fetch=async()=>{calls++;return packet(valid())};
        for(const value of ['0','bad','1bad','','-1','101']){elements.get('ps-risk').value=value;await context.calcPositionSize();unavailable();}assert.strictEqual(calls,0);''')

    def test_errors_and_malformed_responses_clear_old_size(self):
        self.run_js('''for(const response of [{ok:false,json:async()=>({error:'blocked'})},packet({}),packet({approved:true,lot_size:0,sl_pips:100,risk_usd:10,risk_actual:0}),packet({...valid(),risk_actual:11}),packet({...valid(),lot_size:Infinity})]){
        elements.get('ps-lot').textContent='old size';context.fetch=async()=>response;await context.calcPositionSize();unavailable();}
        context.fetch=async()=>{throw Error('offline')};await context.calcPositionSize();unavailable();''')

    def test_missing_selection_or_balance_clears_old_size(self):
        self.run_js('''G.sel=null;await context.calcPositionSize();unavailable();G.sel={entry:100,sl:99};G.state.account.balance=0;await context.calcPositionSize();unavailable();''')

    def test_reversed_response_order_cannot_overwrite_new_size(self):
        self.run_js('''let one,two,calls=0;context.fetch=()=>new Promise(resolve=>{if(++calls===1)one=resolve;else two=resolve});
        const a=context.calcPositionSize();elements.get('ps-risk').value='2';const b=context.calcPositionSize();
        two(packet(valid(.08)));await b;const current=elements.get('ps-lot').textContent;
        one(packet(valid(.02)));await a;assert.strictEqual(elements.get('ps-lot').textContent,current);assert(current.includes('0.08'));''')

    def test_changed_selection_and_inputs_invalidate_pending_response(self):
        self.run_js('''let resolve;context.fetch=()=>new Promise(r=>resolve=r);
        let promise=context.calcPositionSize();G.sel={entry:102,sl:101};resolve(packet(valid()));await promise;unavailable();
        promise=context.calcPositionSize();elements.get('ps-pv').value='2';resolve(packet(valid()));await promise;unavailable();''')

    def test_account_change_and_quote_staleness_invalidate_result(self):
        self.run_js('''let resolve;context.fetch=()=>new Promise(r=>resolve=r);
        let promise=context.calcPositionSize();G.state.account_identity_sha256='b'.repeat(64);resolve(packet(valid()));await promise;unavailable();
        G.state.account_identity_sha256='a'.repeat(64);promise=context.calcPositionSize();G.state.publication.last_quote_epoch=n-60;resolve(packet(valid()));await promise;unavailable();''')

    def test_small_size_and_risk_are_displayed_as_estimates(self):
        self.run_js('''context.fetch=async()=>packet(valid(1e-9));await context.calcPositionSize();assert(elements.get('ps-lot').textContent.includes('1e-9'));assert(elements.get('ps-lot').textContent.includes('estimate'));assert(elements.get('ps-usd').textContent.includes('1e-7'));''')

    def test_optional_widget_absence_does_not_throw(self):
        self.run_js('''elements.clear();await context.calcPositionSize();''')

    def test_selected_setup_clear_invalidates_sizing_immediately(self):
        self.run_js(r'''const scripts=html; // v2.5.136: html var holds the extracted dashboard_page.js source
        const rest=scripts.slice(scripts.indexOf('function clearSelectedSetup(')),end=rest.search(/\n(?=(?:async )?function |setInterval\()/);
        vm.runInContext(end<0?rest:rest.slice(0,end),context);context.clearSelectedSetup();unavailable();''')

    def test_account_currency_is_not_silently_labeled_usd(self):
        self.run_js("context.fetch=async()=>packet(valid());G.state.account.currency='EUR';await context.calcPositionSize();assert(elements.get('ps-usd').textContent.includes('EUR'));assert(!elements.get('ps-usd').textContent.includes('$'));")
