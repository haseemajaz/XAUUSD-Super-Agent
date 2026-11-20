"""Synthetic snapshot publication/reading and MTF alignment regressions."""
import hashlib
import json
import math
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import numpy as np

from data_manager import inspect_quality, assert_usable, normalize_ohlc, write_snapshot, load_snapshot
from mtf_engine import MTFDecisionFunction, closed_history
from research_backtest import load_research_inputs


def frame(periods=4, freq='15min', tz='UTC'):
    return pd.DataFrame(dict(Open=[1.0]*periods,High=[2.0]*periods,Low=[.5]*periods,Close=[1.5]*periods),
                        index=pd.date_range('2026-01-01',periods=periods,freq=freq,tz=tz))

class QualityCadenceTests(unittest.TestCase):
    def test_shorter_bars_cannot_be_labeled_h1(self):
        quality=inspect_quality(frame(freq='5min'),'H1')
        self.assertEqual(quality.off_cadence_intervals,3)
        with self.assertRaisesRegex(ValueError,'off-cadence'):assert_usable(quality)

    def test_fractional_step_not_rounded_to_whole_gap(self):
        quality=inspect_quality(frame(freq='2250s'),'M15')
        self.assertEqual(quality.off_cadence_intervals,3)
        with self.assertRaises(ValueError):assert_usable(quality,allow_missing=10)

    def test_valid_multiple_step_gap_remains_diagnostic(self):
        quality=inspect_quality(frame().drop(frame().index[1]),'M15')
        self.assertEqual(quality.off_cadence_intervals,0)
        self.assertEqual(quality.missing_intervals,1)
        assert_usable(quality,allow_missing=1)

    def test_long_weekend_gap_not_called_one_closure(self):
        f=frame(periods=2);f.index=pd.to_datetime(['2026-01-02T00:00Z','2026-01-12T00:00Z'])
        quality=inspect_quality(f,'M15');self.assertEqual(quality.scheduled_closure_intervals,0)
        self.assertGreater(quality.missing_intervals,0)

    def test_duplicate_column_aliases_refused(self):
        f=frame();f['open']=f.Open
        with self.assertRaises(ValueError):normalize_ohlc(f)

    def test_invalid_column_names_and_nonframe_refused(self):
        for f in (None,frame().rename(columns={'Open':1}),frame().rename(columns={'Open':''})):
            with self.subTest(f=type(f)),self.assertRaises(ValueError):normalize_ohlc(f)

    def test_nat_and_submicrosecond_index_refused(self):
        f=frame();f.index=pd.DatetimeIndex([pd.Timestamp('2026-01-01T00:00Z'),pd.NaT,pd.Timestamp('2026-01-01T00:30Z'),pd.Timestamp('2026-01-01T00:45Z')])
        with self.assertRaises(ValueError):normalize_ohlc(f)
        f=frame();f.index=f.index+pd.Timedelta(nanoseconds=1)
        with self.assertRaises(ValueError):normalize_ohlc(f)

    def test_boolean_temporal_and_nonscalar_prices_are_invalid(self):
        for value in (True,pd.Timestamp('2026-01-01'),np.timedelta64(1,'ns'),[1],np.array([1])):
            f=frame();f['Open']=f.Open.astype(object);f.at[f.index[0],'Open']=value
            with self.subTest(value=type(value)):
                q=inspect_quality(f,'M15');self.assertGreater(q.invalid_price_types,0)
                with self.assertRaises(ValueError):assert_usable(q)

    def test_allow_missing_and_quality_counts_are_validated(self):
        q=inspect_quality(frame(),'M15')
        for value in (True,-1,1.0):
            with self.subTest(value=value),self.assertRaises(ValueError):assert_usable(q,allow_missing=value)
        with self.assertRaises(ValueError):assert_usable(replace(q,rows=-1))

    def test_cli_rejects_declared_wrong_cadence(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'bars.csv';frame(freq='5min').to_csv(p,index_label='time')
            with self.assertRaises(ValueError):load_research_inputs(p,'H1')

class SnapshotIntegrityTests(unittest.TestCase):
    def manifest(self,tmp):
        return Path(tmp)/'M15.manifest.json'

    def alter(self,tmp,field,value):
        p=self.manifest(tmp);data=json.loads(p.read_text());data[field]=value;p.write_text(json.dumps(data));return data

    def test_generation_roundtrip_and_checksums(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=write_snapshot(frame(),'M15',tmp);loaded=load_snapshot(tmp,'M15')
            self.assertIn(m['sha256'],m['file']);self.assertTrue(loaded.attrs['snapshot']['checksum_verified'])
            self.assertTrue(loaded.index.equals(frame().index))

    def test_boolean_schema_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_snapshot(frame(),'M15',tmp);self.alter(tmp,'schema_version',True)
            with self.assertRaises(ValueError):load_snapshot(tmp,'M15')

    def test_duplicate_manifest_keys_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_snapshot(frame(),'M15',tmp);p=self.manifest(tmp)
            p.write_text(p.read_text().replace('"schema_version": 1','"schema_version": 1, "schema_version": 1'))
            with self.assertRaises(ValueError):load_snapshot(tmp,'M15')

    def test_nonfinite_manifest_token_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_snapshot(frame(),'M15',tmp);p=self.manifest(tmp);p.write_text(p.read_text()[:-2]+',"extra":NaN}')
            with self.assertRaises(ValueError):load_snapshot(tmp,'M15')

    def test_created_time_and_digest_shape_refused(self):
        for field,value in (('created_utc','2026-01-01'),('sha256','bad'),('sha256',None)):
            with self.subTest(field=field),tempfile.TemporaryDirectory() as tmp:
                write_snapshot(frame(),'M15',tmp);self.alter(tmp,field,value)
                with self.assertRaises(ValueError):load_snapshot(tmp,'M15')

    def test_forged_counts_and_range_refused(self):
        for key,value in (('rows',999),('rows',True),('start','2026-01-02T00:00Z'),('end','2026-01-02T00:00Z')):
            with self.subTest(key=key),tempfile.TemporaryDirectory() as tmp:
                write_snapshot(frame(),'M15',tmp);p=self.manifest(tmp);m=json.loads(p.read_text());m['quality'][key]=value;p.write_text(json.dumps(m))
                with self.assertRaises(ValueError):load_snapshot(tmp,'M15')

    def test_portable_unsafe_filenames_refused(self):
        for name in ('../outside.csv','..\\outside.csv','C:\\outside.csv','C:outside.csv','/outside.csv','..','foo:stream.csv','CON.csv','COM1.csv'):
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                write_snapshot(frame(),'M15',tmp);self.alter(tmp,'file',name)
                with self.assertRaises(ValueError):load_snapshot(tmp,'M15')

    def test_symlink_csv_refused(self):
        with tempfile.TemporaryDirectory() as tmp,tempfile.TemporaryDirectory() as outside:
            m=write_snapshot(frame(),'M15',tmp);p=Path(tmp)/m['file'];target=Path(outside)/'bars.csv';target.write_bytes(p.read_bytes());p.unlink();p.symlink_to(target)
            with self.assertRaises(ValueError):load_snapshot(tmp,'M15')

    def test_unsupported_timeframe_rejected_before_files(self):
        with self.assertRaises(ValueError):load_snapshot('unused','../M15')
        with self.assertRaises(ValueError):write_snapshot(frame(),'BAD','unused')

    def test_verify_false_is_explicit_and_still_structural(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=write_snapshot(frame(),'M15',tmp);p=Path(tmp)/m['file'];p.write_text(p.read_text().replace('1.5','1.6'))
            with self.assertRaises(ValueError):load_snapshot(tmp,'M15')
            self.assertFalse(load_snapshot(tmp,'M15',verify=False).attrs['snapshot']['checksum_verified'])
            p.write_text(p.read_text().replace('1.6','nan'))
            with self.assertRaises(ValueError):load_snapshot(tmp,'M15',verify=False)
            with self.assertRaises(ValueError):load_snapshot(tmp,'M15',verify='false')

    def test_valid_hash_cannot_hide_malformed_csv(self):
        for transform in (lambda data:data.replace('Close','Close,Close'),
                          lambda data:data.replace('1.5','nan'),
                          lambda data:data.replace('+00:00','')):
            with self.subTest(transform=transform),tempfile.TemporaryDirectory() as tmp:
                m=write_snapshot(frame(),'M15',tmp);p=Path(tmp)/m['file'];p.write_text(transform(p.read_text()))
                m['sha256']=hashlib.sha256(p.read_bytes()).hexdigest();self.manifest(tmp).write_text(json.dumps(m))
                with self.assertRaises(ValueError):load_snapshot(tmp,'M15')

    def test_exact_verified_bytes_not_reopened_for_parse(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=write_snapshot(frame(),'M15',tmp);real=Path.read_bytes;reads=[]
            def swap(path):
                payload=real(path)
                if path.name==m['file']:
                    reads.append(path.name);path.write_bytes(payload.replace(b'1.5',b'1.6'))
                return payload
            with patch('pathlib.Path.read_bytes',swap):loaded=load_snapshot(tmp,'M15')
            self.assertEqual(reads,[m['file']]);self.assertEqual(loaded.Close.iloc[0],1.5)

    def test_legacy_schema_one_basename_and_quality_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=write_snapshot(frame(),'M15',tmp);p=Path(tmp)/m['file'];legacy=Path(tmp)/'M15.csv';legacy.write_bytes(p.read_bytes())
            m['file']='M15.csv';m['quality'].pop('invalid_price_types');m['quality'].pop('off_cadence_intervals');m.pop('source_timezone')
            self.manifest(tmp).write_text(json.dumps(m));self.assertEqual(len(load_snapshot(tmp,'M15')),4)

    def test_legacy_timezone_weekend_metadata_is_compared_in_source_context(self):
        from dataclasses import asdict
        from datetime import datetime,timezone
        with tempfile.TemporaryDirectory() as tmp:
            f=frame(periods=2);f.index=pd.DatetimeIndex([pd.Timestamp('2026-01-02T00:00',tz='Asia/Karachi'),pd.Timestamp('2026-01-04T00:00',tz='Asia/Karachi')])
            path=Path(tmp)/'M15.csv';f.to_csv(path,index_label='time')
            m={'schema_version':1,'created_utc':datetime.now(timezone.utc).isoformat(),'timeframe':'M15',
               'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'quality':asdict(inspect_quality(f,'M15'))}
            m['quality'].pop('invalid_price_types');m['quality'].pop('off_cadence_intervals');self.manifest(tmp).write_text(json.dumps(m))
            loaded=load_snapshot(tmp,'M15');self.assertEqual(str(loaded.index.tz),'UTC')
            self.assertEqual(loaded.attrs['snapshot']['declared_timezone_label'],'Asia/Karachi')

    def test_mixed_offset_input_normalizes_snapshot_to_utc(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=frame(tz='Asia/Karachi');write_snapshot(f,'M15',tmp);loaded=load_snapshot(tmp,'M15')
            self.assertTrue(loaded.index.equals(f.index.tz_convert('UTC')))

    def test_invalid_frame_does_not_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=frame();f['Close']=math.nan
            with self.assertRaises(ValueError):write_snapshot(f,'M15',tmp)
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_failed_manifest_commit_preserves_previous_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            old=write_snapshot(frame(),'M15',tmp);before=self.manifest(tmp).read_bytes();f=frame();f['Close']=1.6
            import app_paths
            real=app_paths._replace_with_retry
            def failure(src,dst):
                if dst.name.endswith('.manifest.json'):raise OSError('synthetic manifest failure')
                return real(src,dst)
            with patch('app_paths._replace_with_retry',failure):
                with self.assertRaises(OSError):write_snapshot(f,'M15',tmp)
            self.assertEqual(self.manifest(tmp).read_bytes(),before)
            self.assertEqual(load_snapshot(tmp,'M15').Close.iloc[0],1.5)
            self.assertTrue((Path(tmp)/old['file']).exists());self.assertEqual(list(Path(tmp).glob('*.tmp')),[])

    def test_failed_csv_commit_leaves_manifest_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_snapshot(frame(),'M15',tmp);before=self.manifest(tmp).read_bytes();f=frame();f['Close']=1.6
            with patch('app_paths._replace_with_retry',side_effect=OSError('synthetic CSV failure')):
                with self.assertRaises(OSError):write_snapshot(f,'M15',tmp)
            self.assertEqual(self.manifest(tmp).read_bytes(),before)
            self.assertEqual(load_snapshot(tmp,'M15').Close.iloc[0],1.5)
            self.assertEqual(list(Path(tmp).glob('*.tmp')),[])

    def test_repeated_same_content_reuses_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=write_snapshot(frame(),'M15',tmp);b=write_snapshot(frame(),'M15',tmp)
            self.assertEqual(a['file'],b['file']);self.assertEqual(len(list(Path(tmp).glob('*.csv'))),1)

    def test_corrupted_existing_generation_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=write_snapshot(frame(),'M15',tmp);p=Path(tmp)/m['file'];p.write_bytes(b'bad')
            with self.assertRaises(ValueError):write_snapshot(frame(),'M15',tmp)

    def test_concurrent_publications_keep_coherent_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            def publish(value):
                f=frame();f['Close']=value;return write_snapshot(f,'M15',tmp)
            with ThreadPoolExecutor(max_workers=4) as pool:manifests=list(pool.map(publish,[1.1,1.2,1.3,1.4]))
            loaded=load_snapshot(tmp,'M15');self.assertIn(loaded.Close.iloc[0],[1.1,1.2,1.3,1.4])
            for m in manifests:self.assertEqual(hashlib.sha256((Path(tmp)/m['file']).read_bytes()).hexdigest(),m['sha256'])

class MTFValidatedSourceTests(unittest.TestCase):
    def engine(self,f=None):
        f=frame() if f is None else f
        return MTFDecisionFunction({'M15':f},base_timeframe='M15',scan_timeframes=('M15',),htf_timeframes=())

    def test_standalone_closed_history_rejects_naive_cutoff(self):
        with self.assertRaises(ValueError):closed_history(frame(),'M15',pd.Timestamp('2026-01-01'))

    def test_standalone_closed_history_rejects_cadence_mismatch(self):
        with self.assertRaises(ValueError):closed_history(frame(freq='5min'),'H1',pd.Timestamp('2026-01-01T01:00Z'))

    def test_constructor_rejects_invalid_auxiliary_frame(self):
        with self.assertRaises(ValueError):MTFDecisionFunction({'M15':frame(),'H1':frame(freq='5min')},scan_timeframes=('M15','H1'),htf_timeframes=())

    def test_frame_copies_are_isolated_from_caller_mutation(self):
        f=frame();engine=self.engine(f);f['Close']=1.6
        self.assertEqual(engine.frames['M15'].Close.iloc[0],1.5)
        with self.assertRaises(ValueError):engine(f)

    def test_contiguous_training_window_is_accepted(self):
        f=frame();engine=self.engine(f)
        self.assertEqual(engine(f.iloc[1:3]),[])

    def test_semantic_datetime_units_do_not_false_mismatch(self):
        f=frame();engine=self.engine(f);other=f.copy();other.index=other.index.as_unit('us')
        self.assertEqual(engine(other),[])

    def test_missing_or_substituted_history_rows_refused(self):
        f=frame();engine=self.engine(f)
        with self.assertRaises(ValueError):engine(f.drop(f.index[1]))
        changed=f.copy();changed['Close']=1.6
        with self.assertRaises(ValueError):engine(changed)

    def test_boolean_or_complex_history_cannot_coerce_into_source_price(self):
        f=frame();engine=self.engine(f)
        for value in (True,1+2j,np.timedelta64(1,'ns'),np.array([1])):
            changed=f.copy();changed['Open']=changed.Open.astype(object);changed.at[changed.index[0],'Open']=value
            with self.subTest(value=type(value)),self.assertRaises(ValueError):engine(changed)

    def test_actual_backtester_uses_contiguous_mtf_training_window(self):
        from event_backtester import BacktestConfig, EventBacktester
        f=frame(periods=6);engine=self.engine(f)
        result=EventBacktester(BacktestConfig(warmup_bars=2,max_hold_bars=1,spread=0,slippage=0)).run(f.iloc[1:5],engine)
        self.assertEqual(result,[])

    def test_bad_scan_configuration_refused(self):
        for kwargs in ({'scan_timeframes':'M15'},{'scan_timeframes':('M15','M15')},{'scan_timeframes':('BAD',)},{'scan_timeframes':('H1',)}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):MTFDecisionFunction({'M15':frame()},**kwargs)

    def test_valid_point_in_time_slices_exclude_unclosed_h1(self):
        base=frame(periods=250);h1=frame(periods=100,freq='h')
        engine=MTFDecisionFunction({'M15':base,'H1':h1},scan_timeframes=('M15',),htf_timeframes=('H1',))
        seen=[]
        def filtered(raw,htf,**kwargs):seen.append(htf['H1']);return {'M15':[]},None,None,None,None
        with patch('mtf_engine.run_detectors',return_value=[]),patch('mtf_engine.SignalFilter') as filt:
            filt.return_value.process.side_effect=filtered;engine(base)
        self.assertTrue((seen[0].index+pd.Timedelta(hours=1)<=base.index[-1]+pd.Timedelta(minutes=15)).all())
