"""Strict point-in-time optional macro and checksum-bound news regressions."""
import ast
import csv
from datetime import datetime,timedelta,timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import numpy as np
import pandas as pd
import gold_intelligence as gold
from gold_intelligence import GoldContext,load_gold_context,build_gold_intelligence
from news_gate import NewsGate,NewsEvent
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,10,8,12,tzinfo=timezone.utc)


def frame():return pd.DataFrame({'Close':np.linspace(100,120,100)})
def context(**kw):return GoldContext(kw.pop('time_utc',NOW),dxy_change_pct=kw.pop('dxy_change_pct',1.),dxy_gold_corr_60d=kw.pop('dxy_gold_corr_60d',-.6),**kw)


class GoldSourceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.path=Path(self.temp.name)/'gold.csv'
    def write(self,text):self.path.write_text(text);return self.path
    def load(self,**kw):return load_gold_context(self.path,as_of=NOW,**kw)

    def test_naive_csv_timestamp_is_not_guessed_utc(self):
        self.write('time_utc,dxy_change_pct\n2026-10-08T11:00:00,-.2\n')
        with self.assertRaisesRegex(ValueError,'timezone-aware'):self.load()

    def test_duplicate_csv_headers_are_rejected(self):
        self.write('time_utc,dxy_change_pct,dxy_change_pct\n2026-10-08T11:00:00Z,-.2,1\n')
        with self.assertRaisesRegex(ValueError,'duplicate headers'):self.load()

    def test_missing_time_header_is_not_silent_empty_source(self):
        self.write('wrong,dxy_change_pct\n2026-10-08T11:00:00Z,-.2\n')
        with self.assertRaisesRegex(ValueError,'time_utc header'):self.load()

    def test_extra_and_missing_columns_are_rejected(self):
        for row in ('2026-10-08T11:00:00Z,-.2,extra','2026-10-08T11:00:00Z'):
            self.write('time_utc,dxy_change_pct\n'+row+'\n')
            with self.assertRaisesRegex(ValueError,'columns'):self.load()

    def test_unterminated_quote_is_rejected(self):
        self.write('time_utc,dxy_change_pct,source\n2026-10-08T11:00:00Z,-.2,"broken\n')
        with self.assertRaises(csv.Error):self.load()

    def test_invalid_latest_timestamp_does_not_fall_back_to_older_row(self):
        self.write('time_utc,dxy_change_pct\n2026-10-08T10:00:00Z,-.2\nnot-a-time,1\n')
        with self.assertRaises(ValueError):self.load()

    def test_duplicate_instant_with_different_offsets_is_rejected(self):
        self.write('time_utc,dxy_change_pct\n2026-10-08T11:00:00Z,-.2\n2026-10-08T16:00:00+05:00,1\n')
        with self.assertRaisesRegex(ValueError,'duplicate observation'):self.load()

    def test_unsorted_future_rows_preserve_latest_past_selection(self):
        self.write('time_utc,dxy_change_pct\n2026-10-08T11:00:00Z,-.2\n2026-10-08T13:00:00Z,1\n2026-10-08T10:00:00Z,.3\n')
        self.assertEqual(self.load().dxy_change_pct,-.2)

    def test_stale_and_future_only_files_are_unavailable(self):
        for stamp in ('2026-10-01T11:00:00Z','2026-10-08T13:00:00Z'):
            self.write('time_utc,dxy_change_pct\n'+stamp+',-.2\n');self.assertIsNone(self.load())

    def test_invalid_numeric_fields_remain_missing_not_fabricated(self):
        self.write('time_utc,dxy_change_pct,options_iv_rank_pct,futures_volume_ratio\n2026-10-08T11:00:00Z,True,101,-2\n')
        c=self.load();self.assertIsNone(c.dxy_change_pct);self.assertIsNone(c.options_iv_rank_pct);self.assertIsNone(c.futures_volume_ratio)

    def test_invalid_evaluation_time_rejected_even_for_missing_source(self):
        for value in (False,0,pd.NaT,'NaT',datetime(2026,10,8),float('nan')):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):load_gold_context(self.path,as_of=value)

    def test_boolean_and_overflow_age_limit_rejected_before_file_check(self):
        for value in (True,np.bool_(True),1e308,10**10000):
            with self.assertRaises(ValueError):load_gold_context(self.path,as_of=NOW,max_age_hours=value)

    def test_submicrosecond_time_is_not_silently_truncated(self):
        self.write('time_utc,dxy_change_pct\n2026-10-08T11:00:00.000000001Z,-.2\n')
        with self.assertRaisesRegex(ValueError,'submicrosecond'):self.load()

    def test_relative_source_anchored_to_project_not_working_directory(self):
        self.write('time_utc,dxy_change_pct\n2026-10-08T11:00:00Z,-.2\n')
        cwd=Path.cwd()
        with tempfile.TemporaryDirectory() as other:
            wrong=Path(other)/'gold.csv';wrong.write_text('time_utc,dxy_change_pct\n2026-10-08T11:00:00Z,99\n')
            try:
                os.chdir(other)
                with patch.object(gold,'PROJECT_ROOT',Path(self.temp.name)):
                    self.assertEqual(load_gold_context('gold.csv',as_of=NOW).dxy_change_pct,-.2)
            finally:os.chdir(cwd)

    def test_missing_file_and_empty_valid_snapshot_remain_optional(self):
        self.assertIsNone(self.load());self.write('time_utc,dxy_change_pct\n');self.assertIsNone(self.load())


class GoldPacketTests(unittest.TestCase):
    def build(self,c=None,**kw):return build_gold_intelligence({'H1':frame()},c,as_of=NOW,**kw)

    def test_numeric_text_is_normalized_before_arithmetic(self):
        c=context(dxy_change_pct='1',dxy_gold_corr_60d='-.6')
        packet=self.build(c);self.assertLess(packet.macro_score,0);self.assertIsInstance(packet.context['dxy_change_pct'],float)
        self.assertEqual(c.dxy_change_pct,'1') # No mutation of caller's dataclass.

    def test_direct_boolean_context_cannot_become_macro_number(self):
        for value in (True,np.bool_(True)):
            with self.assertRaises(ValueError):self.build(context(dxy_change_pct=value))
            with self.assertRaises(ValueError):self.build(context(dxy_gold_corr_60d=value))

    def test_direct_naive_missing_or_nanosecond_timestamp_rejected(self):
        for stamp in (datetime(2026,10,8),pd.NaT,None,'NaT','2026-10-08T12:00:00.000000001Z'):
            with self.assertRaises(ValueError):self.build(context(time_utc=stamp))

    def test_future_context_does_not_contribute_macro(self):
        packet=self.build(context(time_utc=NOW+timedelta(seconds=1)))
        self.assertEqual(packet.context_status,'FUTURE');self.assertIsNone(packet.macro_score);self.assertEqual(packet.context,{})
        self.assertEqual(packet.data_quality,0);self.assertIn('gold_context',packet.missing_inputs)

    def test_stale_context_does_not_contribute_macro(self):
        packet=self.build(context(time_utc=NOW-timedelta(hours=37)))
        self.assertEqual(packet.context_status,'STALE');self.assertIsNone(packet.macro_score);self.assertTrue(packet.warnings)

    def test_historical_evaluation_uses_explicit_as_of_not_wall_clock(self):
        historical=datetime(2026,1,5,tzinfo=timezone.utc);c=context(time_utc=historical)
        packet=build_gold_intelligence({'H1':frame()},c,as_of=historical)
        self.assertEqual(packet.context_status,'AVAILABLE');self.assertLess(packet.macro_score,0)
        self.assertEqual(packet.evaluated_utc,historical.isoformat())

    def test_age_boundary_and_aware_offset_are_preserved(self):
        c=context(time_utc=(NOW-timedelta(hours=36)).astimezone(timezone(timedelta(hours=5))))
        packet=self.build(c);self.assertEqual(packet.context_status,'AVAILABLE');self.assertLess(packet.macro_score,0)
        self.assertTrue(packet.context['time_utc'].endswith('+00:00'))

    def test_invalid_optional_context_still_has_technical_evidence_and_diagnostics(self):
        packet=self.build(context_error='Optional gold context unavailable (ValueError)')
        self.assertEqual(packet.context_status,'INVALID');self.assertGreater(packet.technical_score,0)
        self.assertIsNone(packet.macro_score);self.assertEqual(packet.data_quality,0);self.assertEqual(packet.risk_state,'NORMAL')
        self.assertIn('gold_context',packet.missing_inputs);self.assertTrue(packet.warnings);json.dumps(packet.to_dict(),allow_nan=False)

    def test_context_error_cannot_contradict_present_context(self):
        with self.assertRaises(ValueError):self.build(context(),context_error='invalid')
        with self.assertRaises(ValueError):self.build(context_error=True)

    def test_boolean_close_column_does_not_generate_synthetic_trend(self):
        for values in ([True]*100,[100.]*99+[np.bool_(True)]):
            with self.assertRaisesRegex(ValueError,'boolean'):build_gold_intelligence({'H1':pd.DataFrame({'Close':values})},as_of=NOW)

    def test_temporal_close_column_is_not_converted_to_epoch_prices(self):
        for values in (pd.date_range('2026-01-01',periods=100),pd.timedelta_range('1d',periods=100)):
            with self.assertRaisesRegex(ValueError,'temporal'):build_gold_intelligence({'H1':pd.DataFrame({'Close':values})},as_of=NOW)

    def test_duplicate_columns_and_non_frame_are_rejected(self):
        duplicate=pd.concat([frame(),frame()],axis=1)
        with self.assertRaisesRegex(ValueError,'duplicate'):build_gold_intelligence({'H1':duplicate},as_of=NOW)
        with self.assertRaisesRegex(ValueError,'DataFrame'):build_gold_intelligence({'H1':5},as_of=NOW)

    def test_short_valid_technical_frame_remains_partial(self):
        packet=build_gold_intelligence({'H1':frame().iloc[:10]},as_of=NOW)
        self.assertEqual(packet.technical_score,0);self.assertEqual(packet.context_status,'UNAVAILABLE')

    def test_real_cli_and_web_context_blocks_degrade_expected_file_errors(self):
        # v2.5.136 (One Engine): the shared gold-context block lives once in
        # scan_engine.py, used by both the CLI scanner and the web server.
        tree=ast.parse((ROOT/'scan_engine.py').read_text())
        error_assign=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='gold_context_error' for t in n.targets) and isinstance(n.value,ast.Constant) and n.value.value is None)
        read_try=next(n for n in ast.walk(tree) if isinstance(n,ast.Try) and len(n.body)==1 and isinstance(n.body[0],ast.Assign) and isinstance(n.body[0].value,ast.Call) and isinstance(n.body[0].value.func,ast.Attribute) and n.body[0].value.func.attr=='load_gold_context')
        build=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=='build_gold_intelligence')
        for exc in (ValueError('bad <script> source'),OSError('locked source'),csv.Error('bad CSV')):
            from types import SimpleNamespace
            scope={'b':SimpleNamespace(load_gold_context=Mock(side_effect=exc),build_gold_intelligence=build_gold_intelligence),
                'frames':{'H1':frame()},'gold_context_path':'fixture.csv','as_of':NOW,
                'csv':csv,'print':Mock()}
            exec(compile(ast.Module(body=[error_assign,read_try,build],type_ignores=[]),'scan_engine.py','exec'),scope)
            self.assertIsNone(scope['gold_context']);packet=scope['gold_intelligence']
            self.assertEqual(packet.context_status,'INVALID');self.assertGreater(packet.technical_score,0)
            self.assertFalse(any('<script>' in text for text in packet.warnings))
            self.assertEqual(packet.evaluated_utc,NOW.isoformat())

    def test_unexpected_loader_programming_errors_are_not_silently_swallowed(self):
        # v2.5.136 (One Engine): the shared block lives in scan_engine.py.
        from types import SimpleNamespace
        tree=ast.parse((ROOT/'scan_engine.py').read_text())
        read_try=next(n for n in ast.walk(tree) if isinstance(n,ast.Try) and len(n.body)==1 and isinstance(n.body[0],ast.Assign) and isinstance(n.body[0].value,ast.Call) and isinstance(n.body[0].value.func,ast.Attribute) and n.body[0].value.func.attr=='load_gold_context')
        scope={'b':SimpleNamespace(load_gold_context=Mock(side_effect=RuntimeError('program bug'))),'gold_context_path':'fixture.csv','as_of':NOW,'csv':csv,'print':Mock()}
        with self.assertRaisesRegex(RuntimeError,'program bug'):exec(compile(ast.Module(body=[read_try],type_ignores=[]),'scan_engine.py','exec'),scope)


class CalendarSourceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.path=Path(self.temp.name)/'news.csv'
    def write(self,text='time_utc,currency,impact,title\n'):self.path.write_text(text);return self.path
    def metadata(self,**updates):
        values={'created_utc':NOW.isoformat(),'coverage_start_utc':(NOW-timedelta(hours=1)).isoformat(),
            'coverage_end_utc':(NOW+timedelta(hours=1)).isoformat(),'csv_sha256':hashlib.sha256(self.path.read_bytes()).hexdigest()}
        values.update(updates);return values

    def test_malformed_quoted_calendar_is_not_available_evidence(self):
        self.write('time_utc,currency,impact,title\n2026-10-08T12:00:00Z,USD,HIGH,"broken\n')
        with self.assertRaises(csv.Error):NewsGate.from_csv(self.path)

    def test_supplied_coverage_metadata_requires_csv_checksum(self):
        self.write();metadata=self.metadata();del metadata['csv_sha256']
        with self.assertRaisesRegex(ValueError,'CSV content'):NewsGate.from_csv(self.path,coverage_metadata=metadata,require_coverage=True)

    def test_supplied_coverage_wrong_checksum_is_rejected(self):
        self.write()
        with self.assertRaises(ValueError):NewsGate.from_csv(self.path,coverage_metadata=self.metadata(csv_sha256='0'*64))

    def test_correct_supplied_coverage_metadata_can_pass(self):
        self.write();decision=NewsGate.from_csv(self.path,coverage_metadata=self.metadata(),require_coverage=True).evaluate(NOW)
        self.assertTrue(decision.source_available);self.assertFalse(decision.blocked)

    def test_conflicting_sidecar_and_supplied_metadata_are_rejected(self):
        self.write();metadata=self.metadata();self.path.with_suffix('.metadata.json').write_text(json.dumps(metadata))
        with self.assertRaisesRegex(ValueError,'conflict'):NewsGate.from_csv(self.path,coverage_metadata=self.metadata(created_utc=(NOW-timedelta(hours=1)).isoformat()))

    def test_matching_sidecar_and_supplied_metadata_remain_valid(self):
        self.write();metadata=self.metadata();self.path.with_suffix('.metadata.json').write_text(json.dumps(metadata))
        self.assertFalse(NewsGate.from_csv(self.path,coverage_metadata=metadata,require_coverage=True).evaluate(NOW).blocked)

    def test_missing_file_cannot_be_marked_available_by_keyword(self):
        decision=NewsGate.from_csv(self.path,source_available=True,fail_closed_if_unavailable=True).evaluate(NOW)
        self.assertTrue(decision.blocked);self.assertFalse(decision.source_available)

    def test_boolean_window_and_source_age_inputs_are_rejected(self):
        for value in (True,np.bool_(True)):
            for field in ('minutes_before','minutes_after','max_source_age_hours'):
                with self.assertRaises(ValueError):NewsGate([],**{field:value})

    def test_supported_numeric_text_window_is_normalized(self):
        gate=NewsGate([],minutes_before='30',minutes_after='20')
        self.assertEqual(gate.before,timedelta(minutes=30));self.assertEqual(gate.after,timedelta(minutes=20))

    def test_huge_window_reports_value_error_not_overflow(self):
        with self.assertRaisesRegex(ValueError,'duration'):NewsGate([],minutes_before=1e308)
        for field in ('minutes_before','minutes_after','max_source_age_hours'):
            with self.assertRaises(ValueError):NewsGate([],**{field:10**10000})

    def test_earliest_datetime_event_does_not_underflow(self):
        earliest=datetime.min.replace(tzinfo=timezone.utc)
        gate=NewsGate([NewsEvent(earliest,'USD','HIGH','fixture')])
        self.assertTrue(gate.evaluate(earliest).blocked)

    def test_latest_datetime_event_does_not_overflow(self):
        latest=datetime.max.replace(tzinfo=timezone.utc)
        gate=NewsGate([NewsEvent(latest,'USD','HIGH','fixture')])
        self.assertTrue(gate.evaluate(latest).blocked)

    def test_coverage_boundary_near_min_date_is_unavailable_not_arithmetic_error(self):
        earliest=datetime.min.replace(tzinfo=timezone.utc)
        metadata={'created_utc':earliest.isoformat(),'coverage_start_utc':earliest.isoformat(),'coverage_end_utc':(earliest+timedelta(hours=1)).isoformat()}
        decision=NewsGate([],coverage_metadata=metadata,require_coverage=True).evaluate(earliest)
        self.assertTrue(decision.blocked);self.assertFalse(decision.source_available)

    def test_event_window_boundaries_and_offset_match_are_inclusive(self):
        event=NewsEvent(NOW.astimezone(timezone(timedelta(hours=5))),' usd ',' high ','CPI')
        gate=NewsGate([event],minutes_before=30,minutes_after=20)
        self.assertTrue(gate.evaluate(NOW-timedelta(minutes=30)).blocked)
        self.assertTrue(gate.evaluate(NOW+timedelta(minutes=20)).blocked)
        self.assertFalse(gate.evaluate(NOW+timedelta(minutes=20,seconds=1)).blocked)

    def test_labels_invalid_collection_reports_validation_error(self):
        for value in (None,1):
            with self.assertRaises(ValueError):NewsGate([],currencies=value)

    def test_permissive_missing_and_stale_policy_is_not_changed(self):
        missing=NewsGate.from_csv(self.path).evaluate(NOW);self.assertFalse(missing.blocked);self.assertFalse(missing.source_available)
        self.write();gate=NewsGate.from_csv(self.path,coverage_metadata=self.metadata(created_utc=(NOW-timedelta(days=2)).isoformat()))
        decision=gate.evaluate(NOW);self.assertFalse(decision.blocked);self.assertFalse(decision.source_available)
