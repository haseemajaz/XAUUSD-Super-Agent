"""Synthetic regressions for setup validation and historical cohorts."""
import unittest
from unittest.mock import patch
from datetime import datetime,timezone
import database,server
from confluence_policy import confidence_value

def signal(name,confidence=80,direction='BULLISH',tf='M5',rr=2):
 return {'name':name,'direction':direction,'timeframe':tf,'confidence':confidence,'rr':rr,'type':'INDICATOR','entry':100.,'sl':99.,'tp':102.,'signal':'BUY' if direction=='BULLISH' else 'SELL','notes':''}

def trade(i,pnl,policy='exclusive-matching-v2',method='sampled_bid_ask'):
 return {'id':i,'name':'RSI','direction':'BUY','timeframe':'M5','grade':'A','confidence':80,'entry':100.,'stop_loss':99.,'take_profit':102.,'rr':2.,'resolution_method':method,'exit_ts':f'2026-01-01T00:0{i+3}:00+00:00','fired_at':f'2026-01-01T00:0{i}:00+00:00','fired_ts':i,'outcome':'win' if pnl>0 else 'loss','pnl_r':pnl,'scoring_policy':policy}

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
