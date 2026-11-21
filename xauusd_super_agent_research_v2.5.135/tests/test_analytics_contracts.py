"""Analytics contracts & historical cohorts (consolidated v2.5.138, T6).

Merges the former test_history_cohort_revision.py (setup validation,
historical cohorts) and test_analytics_contract_revision.py (stored-
outcomes JS contract) into one subsystem module. Every test method is
preserved verbatim; the shared `signal`/`trade` builders moved to
tests/fixtures/trade_builders.py.
"""
import json, subprocess, unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import database, server
from confluence_policy import confidence_value
from database import _analytics_from_trades
from fixtures.trade_builders import signal, trade

ROOT = Path(__file__).resolve().parents[1]
JS = str(ROOT / 'static/stored_outcomes.js')

class ConfidenceValidation(unittest.TestCase):
 def test_invalid_directional_confidence_withholds_only_affected_timeframe(self):
  for invalid in (None,'bad','80x',True,-1,101,float('nan'),float('inf')):
   rows=[signal('Support-Flip'),signal('EMA Stack'),signal('RSI'),signal('bad',invalid,'BEARISH',rr=1),signal('Support-Flip',tf='H1'),signal('EMA Stack',tf='H1'),signal('RSI',tf='H1')]
   saved=[]
   with patch.object(server,'DB_AVAILABLE',True),patch.object(server,'save_setup',side_effect=lambda s,**kw:saved.append(s) or 1):server._save_best_setups_to_db(rows,[],datetime.now(timezone.utc))
   self.assertEqual([s['timeframe'] for s in saved],['H1'],repr(invalid))
 def test_parser(self):
  self.assertEqual(confidence_value(' 80.5 '),80.5)
  for v in (None,True,'80x',-1,101,float('nan')):self.assertIsNone(confidence_value(v))
 def test_full_decimal_string_selection(self):
  rows=[signal('Support-Flip','80'),signal('EMA Stack','75'),signal('RSI','90')];saved=[]
  with patch.object(server,'DB_AVAILABLE',True),patch.object(server,'save_setup',side_effect=lambda s,**kw:saved.append(s) or 1):server._save_best_setups_to_db(rows,[],datetime.now(timezone.utc))
  self.assertEqual(len(saved),1);self.assertEqual(saved[0]['name'],'Support-Flip')

class HistoricalCohorts(unittest.TestCase):
 def test_mixed_policy_not_aggregated(self):
  rows=[trade(1,2,'unknown'),trade(2,-1),trade(3,-1)];d=database._analytics_from_trades(rows,{})
  self.assertEqual(d['by_grade'],{});self.assertEqual(sum(x['total'] for x in d['grade_cohorts']),3)
  new=next(x for x in d['grade_cohorts'] if x['scoring_policy']=='exclusive-matching-v2');old=next(x for x in d['grade_cohorts'] if x['scoring_policy']=='unknown')
  self.assertEqual(new['by_grade']['A']['total'],2);self.assertFalse(old['comparable']);self.assertEqual(old['by_grade'],{})
  self.assertEqual(d['curve_order'],'setup_firing_time');self.assertEqual(d['max_drawdown_r'],2);self.assertEqual([x['cum_r'] for x in d['equity_curve']],[2,1,0])
 def test_single_policy_method_grade_compatibility(self):
  d=database._analytics_from_trades([trade(1,2),trade(2,-1)],{})
  self.assertEqual(d['by_grade']['A']['total'],2);self.assertEqual(d['grade_cohorts'][0]['by_grade'],d['by_grade'])
 def test_method_boundaries_and_unknown_are_hidden(self):
  d=database._analytics_from_trades([trade(1,2),trade(2,-1,method='manual')],{})
  self.assertEqual(d['by_grade'],{});legacy=next(c for c in d['grade_cohorts'] if c['resolution_method']=='manual');self.assertFalse(legacy['comparable']);self.assertEqual(legacy['by_grade'],{})
 def test_not_rewriting_input(self):
  rows=[trade(1,2,'unknown')];before=[dict(x) for x in rows];database._analytics_from_trades(rows,{});self.assertEqual(rows,before)


class AnalyticsContract(unittest.TestCase):
 def check_js(self,data,body):
  code='const assert=require("assert"), api=require('+json.dumps(JS)+'); let d='+json.dumps(data,allow_nan=False)+'; (async()=>{'+body+'})().catch(e=>{console.error(e);process.exit(1)});'
  p=subprocess.run(['node','-e',code],text=True,capture_output=True); self.assertEqual(p.returncode,0,p.stderr)
 def packet(self,pnls):
  return _analytics_from_trades([trade(i+1,p) for i,p in enumerate(pnls)],{},generated_at='2026-01-01T01:00:00+00:00')
 def test_absent_averages_and_expectancy(self):
  loss=self.packet([-1,-2]);win=self.packet([2,1]);mixed=self.packet([2,-1])
  self.assertIsNone(loss['avg_win_r']); self.assertEqual(loss['avg_loss_r'],-1.5);self.assertEqual(loss['expectancy'],-1.5)
  self.assertIsNone(win['avg_loss_r']);self.assertEqual(win['avg_win_r'],1.5);self.assertEqual(win['expectancy'],1.5)
  self.assertEqual((mixed['avg_win_r'],mixed['avg_loss_r'],mixed['expectancy']),(2.,-1.,.5))
  for d in (loss,win,mixed):self.check_js(d,"assert.equal(api.classify(d,true).kind,'ready')")
 def test_lengths_and_rounding_from_real_producer(self):
  for n in (1,3,49,50,51,200,201):
   # The test helper's textual minutes become invalid above 9; the contract does not use those timestamps for ordering.
   d=self.packet([1 if i%3 else -1 for i in range(n)])
   self.check_js(d,"assert.equal(api.classify(d,true).kind,'ready');assert.equal(d.recent_trades.length,Math.min(50,d.total_trades));assert.equal(d.equity_curve.length,Math.min(200,d.total_trades))")
 def test_reject_inconsistent_counts_and_rates(self):
  d=self.packet([2,-1])
  for mutation in ['d.wins=100','d.losses=0','d.win_rate=99',"d.by_strategy['RSI Signal'].total=1",'d.by_timeframe.M5.wins=2','d.grade_cohorts[0].total=1',"d.by_strategy['RSI Signal'].losses=0",'d.grade_cohorts.push(structuredClone(d.grade_cohorts[0]))',"d.recent_trades.forEach(x=>x.outcome='win')"]:
   with self.subTest(mutation=mutation):self.check_js(d,mutation+";assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_incomplete_lists_and_contract_rejected(self):
  d=self.packet([2,-1])
  for mutation in ["d.analytics_contract='other'",'delete d.generated','d.recent_trades=[]','d.equity_curve.pop()','d.by_strategy={}','d.by_timeframe={}','d.avg_win_r=null','d.avg_loss_r=null']:
   with self.subTest(mutation=mutation):self.check_js(d,mutation+";assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_empty_consistency(self):
  d=self.packet([]);self.check_js(d,"assert.equal(api.classify(d,true).kind,'empty');delete d.analytics_contract;assert.equal(api.classify(d,true).kind,'unavailable')")
  self.check_js({'ready':False,'analytics_contract':'stored-outcomes-v1','total':3,'pending':1,'expired':0,'errors':0},"assert.equal(api.classify(d,true).kind,'unavailable')")
 def test_invalidation_and_old_callback_cannot_override_new(self):
  d=self.packet([2,-1])
  self.check_js(d,"""let wait=[],events=[],gate;const l=api.createLoader({request:(_,o)=>new Promise(resolve=>wait.push({resolve,signal:o.signal})),view:(k)=>events.push(k),render:(_,g)=>{events.push('render');gate=g}});
    const a=l.load();await Promise.resolve();l.invalidate();assert(wait[0].signal.aborted);assert.equal(events.at(-1),'unavailable');
    const b=l.load();await Promise.resolve();assert.equal(wait.length,2);wait[1].resolve({ok:true,json:async()=>d});await b;const currentGate=gate;assert(currentGate());
    wait[0].resolve({ok:true,json:async()=>d});await a;assert(currentGate());assert.deepEqual(events,['loading','unavailable','loading','render','ready']);
    const c=l.load();await Promise.resolve();assert.equal(wait.length,3);wait[2].resolve({ok:true,json:async()=>d});await c;assert(!currentGate());""")
 def test_late_failed_request_does_not_erase_ready(self):
  self.check_js(self.packet([2,-1]),"""let wait=[],events=[];const l=api.createLoader({request:()=>new Promise((resolve,reject)=>wait.push({resolve,reject})),view:k=>events.push(k),render:()=>{}});
   const a=l.load();await Promise.resolve();l.invalidate();const b=l.load();await Promise.resolve();wait[1].resolve({ok:true,json:async()=>d});await b;wait[0].reject(Error('late failure'));await a;assert.equal(events.at(-1),'ready');""")

if __name__ == '__main__':
    unittest.main()
