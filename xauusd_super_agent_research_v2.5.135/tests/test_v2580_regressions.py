"""Calendar scalar domains, broker integer fidelity and fail-closed range errors."""
from datetime import datetime,timezone,timedelta
from decimal import Decimal
from fractions import Fraction
import hashlib,json,math,tempfile,unittest,warnings
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import numpy as np
from news_gate import NewsGate,NewsEvent
from risk_manager import RiskManager,_round_down
from broker_spec import normalize_symbol_spec,broker_number,FLOAT_FIELDS,INTEGER_FIELDS
from test_v2529_resource_failures import feed_module

NOW=datetime(2026,10,15,12,tzinfo=timezone.utc)
def spec(**changes):
    s=dict(trade_tick_size=.01,trade_tick_value=1.,trade_tick_value_loss=1.,volume_min=.01,
           volume_max=100.,volume_step=.01,volume_limit=0.,point=.01,
           trade_stops_level=0,trade_freeze_level=0,trade_contract_size=100.,digits=2)
    s.update(changes);return s
def pattern(**changes):
    p=dict(_grade='A',signal='BUY',entry=3000.,stop_loss=2990.,take_profit=3020.)
    p.update(changes);return SimpleNamespace(**p)

class CalendarBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.warnings=warnings.catch_warnings();self.warnings.__enter__();warnings.simplefilter('ignore')
        self.addCleanup(self.warnings.__exit__,None,None,None)
        self.event=NewsEvent(NOW+timedelta(minutes=10),'USD','HIGH','fixture')
    def rejects(self,field,value):
        with self.assertRaises(ValueError):NewsGate([self.event],**{field:value})
    def test_complex_before_cannot_disable_event_block(self):self.rejects('minutes_before',np.complex128(0+30j))
    def test_complex_after_cannot_disable_event_block(self):self.rejects('minutes_after',np.complex128(0+30j))
    def test_complex_maximum_source_age_rejected(self):self.rejects('max_source_age_hours',np.complex128(24+2j))
    def test_scalar_array_before_rejected(self):self.rejects('minutes_before',np.array(30.))
    def test_scalar_array_after_rejected(self):self.rejects('minutes_after',np.array(30.))
    def test_scalar_array_source_age_rejected(self):self.rejects('max_source_age_hours',np.array(24.))
    def test_all_three_fields_reject_invalid_scalar_domains(self):
        bad=[True,np.bool_(True),30+2j,np.complex64(30+2j),np.array(30.),np.array([30.]),
             np.timedelta64(30,'m'),np.datetime64('2026-10-15'),NOW,None,[],{},float('nan'),float('inf'),10**400]
        for field in ('minutes_before','minutes_after','max_source_age_hours'):
            for value in bad:
                with self.subTest(field=field,kind=type(value).__name__):self.rejects(field,value)
    def test_supported_numeric_adapters_are_preserved(self):
        for value in ('30',Decimal(30),Fraction(30),np.float64(30),np.int64(30)):
            with self.subTest(kind=type(value).__name__):
                gate=NewsGate([self.event],minutes_before=value,minutes_after=value,max_source_age_hours=value)
                self.assertEqual(gate.before,timedelta(minutes=30));self.assertEqual(gate.after,gate.before)
                self.assertEqual(gate.max_source_age_hours,30.);self.assertTrue(gate.evaluate(NOW).blocked)
    def test_zero_windows_only_block_exact_event(self):
        gate=NewsGate([self.event],minutes_before=0,minutes_after=0)
        self.assertTrue(gate.evaluate(self.event.time_utc).blocked)
        self.assertFalse(gate.evaluate(self.event.time_utc-timedelta(microseconds=1)).blocked)
        self.assertFalse(gate.evaluate(self.event.time_utc+timedelta(microseconds=1)).blocked)
    def test_window_inclusivity_and_microsecond_edges_preserved(self):
        gate=NewsGate([self.event],minutes_before=30,minutes_after=20)
        for offset,blocked in [(-30,True),(20,True),(-31,False),(21,False)]:
            self.assertEqual(gate.evaluate(self.event.time_utc+timedelta(minutes=offset)).blocked,blocked)
        self.assertFalse(gate.evaluate(self.event.time_utc-timedelta(minutes=30,microseconds=1)).blocked)
        self.assertFalse(gate.evaluate(self.event.time_utc+timedelta(minutes=20,microseconds=1)).blocked)
    def test_fractional_window_microsecond_rounding_preserved(self):
        value=Fraction(1,120000000) # half a microsecond; use the historical timedelta adapter
        gate=NewsGate([self.event],minutes_before=value,minutes_after=value)
        self.assertEqual(gate.before,timedelta(minutes=float(value)))
        self.assertEqual(gate.after,timedelta(minutes=float(value)))
    def test_nonnegative_and_positive_domains_remain_distinct(self):
        for field in ('minutes_before','minutes_after'):
            self.rejects(field,-1)
        for value in (0,-1):self.rejects('max_source_age_hours',value)
    def test_oversized_finite_windows_still_rejected(self):
        for field in ('minutes_before','minutes_after'):
            with self.subTest(field=field):self.rejects(field,1e308)
    def test_unavailable_calendar_still_fails_closed(self):
        result=NewsGate([],source_available=False,fail_closed_if_unavailable=True).evaluate(NOW)
        self.assertTrue(result.blocked);self.assertFalse(result.source_available)
    def test_source_age_limit_boundary_and_future_allowance_preserved(self):
        def gate(created):
            return NewsGate([],require_coverage=True,max_source_age_hours=24,
                            coverage_metadata=dict(created_utc=created.isoformat(),coverage_start_utc=(NOW-timedelta(days=2)).isoformat(),coverage_end_utc=(NOW+timedelta(days=2)).isoformat()))
        self.assertTrue(gate(NOW-timedelta(hours=24)).evaluate(NOW).source_available)
        self.assertFalse(gate(NOW-timedelta(hours=24,microseconds=1)).evaluate(NOW).source_available)
        self.assertTrue(gate(NOW+timedelta(seconds=1)).evaluate(NOW).source_available)
        self.assertFalse(gate(NOW+timedelta(seconds=1,microseconds=1)).evaluate(NOW).source_available)
    def test_csv_rejected_configuration_does_not_rewrite_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'calendar.csv';content=b'time_utc,currency,impact,title\n2026-10-15T12:10:00Z,USD,HIGH,fixture\n';p.write_bytes(content)
            meta=p.with_suffix('.metadata.json');metadata=dict(created_utc=NOW.isoformat(),coverage_start_utc=(NOW-timedelta(days=1)).isoformat(),coverage_end_utc=(NOW+timedelta(days=1)).isoformat(),csv_sha256=hashlib.sha256(content).hexdigest());meta.write_text(json.dumps(metadata));before=meta.read_bytes()
            with self.assertRaises(ValueError):NewsGate.from_csv(p,minutes_before=np.complex128(0+30j))
            self.assertEqual(p.read_bytes(),content);self.assertEqual(meta.read_bytes(),before)
    def test_currency_impact_filters_and_caller_events_preserved(self):
        events=[self.event,NewsEvent(NOW,'EUR','HIGH','other'),NewsEvent(NOW,'USD','LOW','low')]
        before=list(events);gate=NewsGate(events,minutes_before='5')
        self.assertFalse(gate.evaluate(NOW).blocked);self.assertEqual(events,before)

class BrokerIntegerTests(unittest.TestCase):
    def test_native_integer_constraints_above_float_exact_range_preserved(self):
        for field in INTEGER_FIELDS:
            for value in (2**53+1,2**54+3,np.int64(2**53+1),np.uint64(2**63+1)):
                with self.subTest(field=field,value=str(value)):
                    result=normalize_symbol_spec(spec(**{field:value}));self.assertEqual(result[field],int(value));self.assertIs(type(result[field]),int)
    def test_integral_fraction_constraints_preserved_without_float_roundtrip(self):
        for field in INTEGER_FIELDS:
            value=Fraction(2**53+1,1)
            with self.subTest(field=field):self.assertEqual(normalize_symbol_spec(spec(**{field:value}))[field],value.numerator)
    def test_fractional_rational_cannot_round_to_an_accepted_integer(self):
        for field in INTEGER_FIELDS:
            for value in (Fraction(2**54+1,2),Fraction(2**54-1,2),Fraction(10**100+1,2)):
                with self.subTest(field=field,value=str(value)),self.assertRaises(ValueError):normalize_symbol_spec(spec(**{field:value}))
    def test_small_and_integral_float_constraints_preserved(self):
        for field in INTEGER_FIELDS:
            for value in (0,1.,np.float64(2),Fraction(3,1)):
                self.assertEqual(normalize_symbol_spec(spec(**{field:value}))[field],int(value))
    def test_float_constraint_meaning_is_not_reconstructed_from_lost_precision(self):
        value=float(2**53+1)
        result=normalize_symbol_spec(spec(trade_stops_level=value));self.assertEqual(result['trade_stops_level'],int(value))
    def test_huge_broker_scalar_has_validation_exception(self):
        with self.assertRaises(ValueError):broker_number(10**400,'trade_tick_size')
    def test_huge_fields_rejected_by_shared_normalizer(self):
        for field in FLOAT_FIELDS+INTEGER_FIELDS:
            with self.subTest(field=field),self.assertRaises(ValueError):normalize_symbol_spec(spec(**{field:10**400}))
    def test_broker_native_only_contract_is_not_broadened(self):
        for field in FLOAT_FIELDS+INTEGER_FIELDS:
            for value in ('1',Decimal(1),True,np.bool_(True),np.array(1.),1+2j):
                with self.subTest(field=field,kind=type(value).__name__),self.assertRaises(ValueError):normalize_symbol_spec(spec(**{field:value}))
    def test_negative_native_rational_cannot_underflow_into_valid_broker_zero(self):
        value=Fraction(-1,10**400)
        for field in ('volume_limit','trade_tick_value_loss','point','trade_contract_size'):
            with self.subTest(field=field,api='scalar'),self.assertRaises(ValueError):broker_number(value,field)
            with self.subTest(field=field,api='normalizer'),self.assertRaises(ValueError):normalize_symbol_spec(spec(**{field:value}))
    def test_spec_caller_mapping_is_not_mutated(self):
        source=spec(trade_stops_level=2**53+1);before=dict(source);result=normalize_symbol_spec(source)
        self.assertEqual(source,before);self.assertIsNot(source,result)
    def test_native_feed_preserves_large_integer_constraints(self):
        module,sdk=feed_module();feed=module.MT5Feed();feed.ensure_connected=Mock(return_value=True);feed.ensure_symbol=Mock(return_value=True)
        sdk.symbol_info=Mock(return_value=SimpleNamespace(**spec(trade_stops_level=2**53+1,trade_freeze_level=2**54+3)))
        result=feed.get_symbol_spec();self.assertEqual(result['trade_stops_level'],2**53+1);self.assertEqual(result['trade_freeze_level'],2**54+3)
    def test_native_feed_refuses_fractional_constraint_instead_of_rounding(self):
        module,sdk=feed_module();feed=module.MT5Feed();feed.ensure_connected=Mock(return_value=True);feed.ensure_symbol=Mock(return_value=True)
        sdk.symbol_info=Mock(return_value=SimpleNamespace(**spec(trade_stops_level=Fraction(2**54+1,2))))
        with patch('builtins.print'):self.assertEqual(feed.get_symbol_spec(),{})
    def test_broker_float_fields_still_normalize_to_floats(self):
        source=spec(trade_contract_size=100);result=normalize_symbol_spec(source)
        self.assertIs(type(result['trade_contract_size']),float)
        json.dumps(result,allow_nan=False)

class PlanRangeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'risk.json';self.manager=RiskManager(state_path=self.path)
    def plan(self,p=None,**kw):
        args=dict(symbol='XAUUSD',equity=10000.,spread=.2,symbol_spec=spec());args.update(kw)
        return self.manager.build_plan(pattern() if p is None else p,**args)
    def test_oversized_native_trade_levels_return_blocked_plan(self):
        for field in ('entry','stop_loss','take_profit'):
            with self.subTest(field=field):
                result=self.plan(pattern(**{field:10**400}));self.assertFalse(result.approved)
                self.assertIn('finite real range',result.reason);json.dumps(result.to_dict(),allow_nan=False)
        self.assertFalse(self.path.exists())
    def test_oversized_native_equity_returns_blocked_plan(self):
        result=self.plan(equity=10**400);self.assertFalse(result.approved);self.assertIn('finite real range',result.reason);self.assertFalse(self.path.exists())
    def test_oversized_native_spread_returns_blocked_plan(self):
        result=self.plan(spread=10**400);self.assertFalse(result.approved);self.assertIn('finite real range',result.reason);self.assertFalse(self.path.exists())
    def test_invalid_oversized_input_does_not_rewrite_existing_anchor(self):
        self.assertTrue(self.plan().approved);before=self.path.read_bytes()
        for kw in ({'equity':10**400},{'spread':10**400}):
            result=self.plan(**kw);self.assertFalse(result.approved);self.assertEqual(self.path.read_bytes(),before)
    def test_native_only_plan_numeric_contract_remains(self):
        for value in ('10000',Decimal(10000),True,np.array(10000.),10000+2j):
            self.assertFalse(self.plan(equity=value).approved)
        self.assertFalse(self.path.exists())
    def test_valid_plan_and_daily_loss_history_unchanged(self):
        self.assertTrue(self.plan().approved);before=self.path.read_bytes()
        self.assertFalse(self.plan(equity=9700).approved);self.assertEqual(self.path.read_bytes(),before)
    def test_oversized_rounding_value_is_value_error(self):
        with self.assertRaises(ValueError):_round_down(10**400,.01)
    def test_oversized_rounding_step_is_value_error(self):
        with self.assertRaises(ValueError):_round_down(.1,10**400)
    def test_rounding_grid_policy_and_extreme_finite_range_preserved(self):
        self.assertEqual(_round_down(.01-5e-13,.01),0.);self.assertEqual(_round_down(1.,.03),.99)
        self.assertTrue(math.isfinite(_round_down(1e308,1e-308)))
    def test_rounding_native_only_contract_remains(self):
        for value,step in [('1',.01),(Decimal(1),.01),(True,.01),(.1,False),(.1,0),(.1,-1),(-.1,.01)]:
            with self.subTest(value=str(value),step=str(step)),self.assertRaises(ValueError):_round_down(value,step)

if __name__=='__main__':unittest.main()
