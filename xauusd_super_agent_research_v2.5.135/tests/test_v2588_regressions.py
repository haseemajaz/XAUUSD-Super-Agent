"""Malformed saved-data refusal contracts; isolated I/O, no broker connection."""
import copy
import hashlib
import json
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from calibration import BinnedCalibrator
from data_manager import load_snapshot,write_snapshot
from news_gate import NewsGate
import fib_fvg_tracker as tracker
from analysis_export import export_latest_to_desktop

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def deep_raw(wrapped=False):
    deep='['*10000+'0'+']'*10000
    return '{"unused":'+deep+'}' if wrapped else deep

def frame():
    return pd.DataFrame(dict(Open=[100.,101.,102.,103.],High=[102.,103.,104.,105.],
        Low=[99.,100.,101.,102.],Close=[101.,102.,103.,104.]),
        index=pd.date_range('2026-01-01',periods=4,freq='15min',tz='UTC',name='time'))

class ReaderRefusalTests(unittest.TestCase):
    def exercise(self,kind,raw,exception=ValueError):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); source=root/'input.json';source.write_text(raw,encoding='utf-8')
            output=root/'output';events=root/'events.json';events.write_bytes(b'KEEP MIRROR')
            csv=root/'news.csv';csv.write_text('time_utc,currency,impact,title\n2026-01-01T00:00:00Z,USD,HIGH,CPI\n')
            candle=root/'M15.csv';candle.write_bytes(b'KEEP CSV')
            if kind=='snapshot':source=root/'M15.manifest.json';source.write_text(raw,encoding='utf-8')
            if kind=='news':source=csv.with_suffix('.metadata.json');source.write_text(raw,encoding='utf-8')
            before={p:p.read_bytes() for p in root.iterdir() if p.is_file()}
            def call():
                if kind=='calibration':return BinnedCalibrator.load(source)
                if kind=='snapshot':return load_snapshot(root,'M15')
                if kind=='news':return NewsGate.from_csv(csv,require_coverage=True,fail_closed_if_unavailable=True)
                if kind=='tracker_recover':return tracker.recover_zone_tracker(source,events)
                if kind=='tracker_update':return tracker.update_zone_tracker({'timeframes':{}},source,events,now=NOW)
                if kind=='export':return export_latest_to_desktop(source,output)
                raise AssertionError(kind)
            with self.assertRaises(exception) as caught:call()
            for p,value in before.items():self.assertEqual(p.read_bytes(),value)
            self.assertFalse(output.exists())
            self.assertFalse(list(root.glob('*.bak')))
            return caught.exception

    def test_calibration_deep_top_level(self):self.exercise('calibration',deep_raw())
    def test_calibration_deep_nested(self):self.exercise('calibration',deep_raw(True))
    def test_snapshot_deep_top_level(self):self.exercise('snapshot',deep_raw())
    def test_snapshot_deep_nested(self):self.exercise('snapshot',deep_raw(True))
    def test_calendar_deep_top_level(self):self.exercise('news',deep_raw())
    def test_calendar_deep_nested(self):self.exercise('news',deep_raw(True))
    def test_tracker_recovery_deep_top_level(self):self.exercise('tracker_recover',deep_raw())
    def test_tracker_recovery_deep_nested(self):self.exercise('tracker_recover',deep_raw(True))
    def test_tracker_update_deep_top_level(self):self.exercise('tracker_update',deep_raw())
    def test_tracker_update_deep_nested(self):self.exercise('tracker_update',deep_raw(True))
    def test_export_deep_top_level(self):self.exercise('export',deep_raw())
    def test_export_deep_nested(self):self.exercise('export',deep_raw(True))
    def test_deep_errors_retain_parser_cause(self):
        for kind in ('calibration','snapshot','news','tracker_recover','tracker_update','export'):
            with self.subTest(kind=kind):self.assertIsInstance(self.exercise(kind,deep_raw(True)).__cause__,RecursionError)
    def test_calendar_null_sidecar_rejected_in_strict_mode(self):self.exercise('news','null')
    def test_calendar_null_sidecar_rejected_in_optional_mode(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'news.csv';p.write_text('time_utc,currency,impact,title\n')
            side=p.with_suffix('.metadata.json');side.write_text('null');before=side.read_bytes()
            with self.assertRaises(ValueError):NewsGate.from_csv(p)
            self.assertEqual(side.read_bytes(),before)
    def test_calendar_absent_sidecar_optional_control(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'news.csv';p.write_text('time_utc,currency,impact,title\n')
            decision=NewsGate.from_csv(p).evaluate(NOW)
            self.assertFalse(decision.blocked);self.assertTrue(decision.source_available)
    def test_calendar_absent_sidecar_strict_control(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'news.csv';p.write_text('time_utc,currency,impact,title\n')
            decision=NewsGate.from_csv(p,require_coverage=True).evaluate(NOW)
            self.assertTrue(decision.blocked);self.assertFalse(decision.source_available)
    def test_ordinary_invalid_json_controls(self):
        for kind in ('calibration','snapshot','news','tracker_recover','tracker_update','export'):
            with self.subTest(kind=kind):self.exercise(kind,'{broken')
    def test_duplicate_key_controls(self):
        for kind in ('calibration','snapshot','news','tracker_recover','tracker_update','export'):
            with self.subTest(kind=kind):self.exercise(kind,'{"duplicate":1,"duplicate":2}')
    def test_unicode_decode_controls(self):
        # JSON text containing an invalid escaped JSON token remains refused.
        for kind in ('calibration','snapshot','news','tracker_recover','tracker_update','export'):
            with self.subTest(kind=kind):self.exercise(kind,'{"x":"\\uZZZZ"}')

class CalibrationStructureTests(unittest.TestCase):
    def reject(self,data):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'model.json';p.write_text(json.dumps(data));before=p.read_bytes()
            with self.assertRaises(ValueError):BinnedCalibrator.load(p)
            self.assertEqual(p.read_bytes(),before)
    def model_data(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'model.json';BinnedCalibrator().fit([]).save(p);return json.loads(p.read_text())
    def test_null_top_level(self):self.reject(None)
    def test_array_top_level(self):self.reject([])
    def test_scalar_top_level(self):
        for x in (True,123,'text'):
            with self.subTest(x=x):self.reject(x)
    def test_missing_required_fields(self):
        data=self.model_data()
        for field in ('edges','prior_wins','prior_total','bins'):
            with self.subTest(field=field):self.reject({k:v for k,v in data.items() if k!=field})
    def test_null_edges(self):
        data=self.model_data();data['edges']=None;self.reject(data)
    def test_scalar_edges(self):
        data=self.model_data();data['edges']=12;self.reject(data)
    def test_null_bins(self):
        data=self.model_data();data['bins']=None;self.reject(data)
    def test_nonobject_bin(self):
        for value in (None,12,[],True,'text'):
            with self.subTest(value=value):
                data=self.model_data();data['bins'][0]=value;self.reject(data)
    def test_bin_missing_field(self):
        data=self.model_data();del data['bins'][0]['wins'];self.reject(data)
    def test_bin_unknown_field(self):
        data=self.model_data();data['bins'][0]['unexpected']=1;self.reject(data)
    def test_object_bins(self):
        data=self.model_data();data['bins']={'bin':data['bins'][0]};self.reject(data)
    def test_huge_integer_probability_from_file(self):
        for value in (10**400,-10**400):
            with self.subTest(sign=value>0):
                data=self.model_data();data['bins'][0]['probability']=value;self.reject(data)

class CalibrationProbabilityTests(unittest.TestCase):
    def test_huge_probability_predict_refused(self):
        for value in (10**400,-10**400):
            model=BinnedCalibrator().fit([]);model.bins[0].probability=value
            with self.subTest(sign=value>0),self.assertRaises(ValueError):model.predict(80)
    def test_huge_probability_save_preserves_prior_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'model.json';model=BinnedCalibrator().fit([]);model.save(p);before=p.read_bytes()
            for value in (10**400,-10**400):
                model.bins[0].probability=value
                with self.subTest(sign=value>0),self.assertRaises(ValueError):model.save(p)
                self.assertEqual(p.read_bytes(),before)
                self.assertFalse(list(Path(d).glob('*.tmp')))
    def test_integer_probability_controls(self):
        for prior,p in ((0.,0),(1.,1)):
            model=BinnedCalibrator(edges=(0,101),prior_wins=prior,prior_total=1.).fit([])
            model.bins[0].probability=p;self.assertEqual(model.predict(80),p)
    def test_probability_tolerance_control(self):
        model=BinnedCalibrator().fit([]);model.bins[0].probability=.5000004
        self.assertEqual(model.predict(50),.5)

class ReaderControlTests(unittest.TestCase):
    def test_calibration_valid_roundtrip_no_rewrite(self):
        model=BinnedCalibrator().fit([dict(confidence=80,won=True)])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'model.json';model.save(p);before=p.read_bytes();loaded=BinnedCalibrator.load(p)
            self.assertEqual(model.predict_estimate(80),loaded.predict_estimate(80));self.assertEqual(p.read_bytes(),before)
    def test_calibration_unknown_metadata_control(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'model.json';BinnedCalibrator().fit([]).save(p);data=json.loads(p.read_text());data['unused']=[[[0]]]
            p.write_text(json.dumps(data));self.assertEqual(BinnedCalibrator.load(p).predict(80),.5)
    def test_snapshot_valid_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            write_snapshot(frame(),'M15',d);p=Path(d)/'M15.manifest.json';before=p.read_bytes()
            pd.testing.assert_frame_equal(load_snapshot(d,'M15'),frame(),check_freq=False);self.assertEqual(p.read_bytes(),before)
    def test_calendar_valid_bound_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'news.csv';p.write_text('time_utc,currency,impact,title\n2026-01-01T00:00:00Z,USD,HIGH,CPI\n')
            meta=dict(csv_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),created_utc=NOW.isoformat(),
                coverage_start_utc='2025-12-31T00:00:00Z',coverage_end_utc='2026-01-02T00:00:00Z')
            p.with_suffix('.metadata.json').write_text(json.dumps(meta));gate=NewsGate.from_csv(p,require_coverage=True)
            self.assertTrue(gate.evaluate(NOW).blocked);self.assertTrue(gate.evaluate(NOW).source_available)
    def test_missing_calendar_still_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            gate=NewsGate.from_csv(Path(d)/'missing.csv',fail_closed_if_unavailable=True)
            decision=gate.evaluate(NOW);self.assertTrue(decision.blocked);self.assertFalse(decision.source_available)
    def test_missing_tracker_not_reset_or_created(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'missing.json';self.assertIsNone(tracker.recover_zone_tracker(p,Path(d)/'events.json'));self.assertFalse(p.exists())
    def test_legacy_tracker_recovery_not_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state.json';p.write_text('{"zones":{},"event_history":[]}');before=p.read_bytes()
            result=tracker.recover_zone_tracker(p,Path(d)/'events.json');self.assertTrue(result['migration_required']);self.assertEqual(p.read_bytes(),before)
    def test_export_valid_file_control(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'input.json';source.write_text('{}');before=source.read_bytes()
            output=export_latest_to_desktop(source,root/'exports');self.assertTrue(output.is_file());self.assertEqual(source.read_bytes(),before)
    def test_export_deep_supplied_snapshot_refused(self):
        deep=0
        for _ in range(10000):deep=[deep]
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/'exports'
            with self.assertRaises(ValueError):export_latest_to_desktop(output_directory=output,snapshot={'candle_matrix':deep})
            self.assertFalse(output.exists())
    def test_missing_calibration_file_remains_oserror(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FileNotFoundError):BinnedCalibrator.load(Path(d)/'missing.json')
    def test_io_error_is_not_treated_as_invalid_json(self):
        with patch('pathlib.Path.read_text',side_effect=PermissionError('fixture')):
            with self.assertRaises(PermissionError):BinnedCalibrator.load('not-opened.json')
    def test_parser_depth_mock_preserves_cause(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'input.json';p.write_text('{}')
            with patch('calibration.json.loads',side_effect=RecursionError('fixture')):
                with self.assertRaises(ValueError) as caught:BinnedCalibrator.load(p)
            self.assertIsInstance(caught.exception.__cause__,RecursionError)

if __name__=='__main__':unittest.main()
