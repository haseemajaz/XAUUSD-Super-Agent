"""Audit serialization snapshot regressions; isolated temporary files only."""
import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from audit_log import AuditLogger

class ChangingText:
    def __init__(self): self.calls = 0
    def __str__(self):
        self.calls += 1
        return 'value-' + str(self.calls)

class AuditSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'audit.jsonl'
        self.log = AuditLogger(self.path, rule_version='snapshot-test')

    def rows(self, expected=1):
        result = AuditLogger.read_verified(self.path)
        self.assertEqual(len(result), expected)
        # Independent canonical hash reference, using parsed JSON only.
        prior = None
        for row in result:
            body = {k:v for k,v in row.items() if k != 'event_hash'}
            canonical = json.dumps(body, sort_keys=True, allow_nan=False)
            self.assertEqual(row['event_hash'], hashlib.sha256(canonical.encode()).hexdigest())
            self.assertEqual(row['previous_event_hash'], prior)
            prior = row['event_hash']
        return result

    def test_nested_integer_keys_roundtrip(self):
        self.log.write('test', {'nested': {2:'two',10:'ten'}})
        self.assertEqual(self.rows()[0]['nested'], {'2':'two','10':'ten'})

    def test_negative_integer_keys_roundtrip(self):
        self.log.write('test', {'nested': {-2:'two',-10:'ten'}})
        self.assertEqual(self.rows()[0]['nested'], {'-2':'two','-10':'ten'})

    def test_float_keys_roundtrip(self):
        self.log.write('test', {'nested': {2.1:'two',10.1:'ten',1.2:'one'}})
        self.assertEqual(self.rows()[0]['nested']['10.1'], 'ten')

    def test_integer_keys_in_list_roundtrip(self):
        self.log.write('test', {'nested': [{2:'two',10:'ten'}]})
        self.assertEqual(self.rows()[0]['nested'][0]['2'], 'two')

    def test_integer_keys_in_tuple_roundtrip(self):
        self.log.write('test', {'nested': ({2:'two',10:'ten'},)})
        self.assertIsInstance(self.rows()[0]['nested'], list)

    def test_stateful_text_converted_once(self):
        value = ChangingText(); self.log.write('test', {'value': value})
        self.assertEqual(value.calls, 1)
        self.assertEqual(self.rows()[0]['value'], 'value-1')

    def test_stateful_text_in_sequence_converted_once(self):
        value = ChangingText(); self.log.write('test', {'value': [value]})
        self.assertEqual(value.calls, 1)
        self.assertEqual(self.rows()[0]['value'], ['value-1'])

    def test_stateful_text_write_once_valid(self):
        value = ChangingText(); self.log.write_once('id', 'test', {'value': value})
        self.assertEqual(value.calls, 1); self.assertEqual(self.rows()[0]['value'], 'value-1')

    def test_numeric_key_idempotent_retry(self):
        payload = {'nested': {2:'two',10:'ten'}}
        first = self.log.write_once('id', 'test', payload); before = self.path.read_bytes()
        self.assertEqual(self.log.write_once('id', 'test', payload), first)
        self.assertEqual(self.path.read_bytes(), before); self.rows()

    def test_text_snapshot_idempotent_retry(self):
        self.log.write_once('id', 'test', {'value': ChangingText()}); before = self.path.read_bytes()
        self.log.write_once('id', 'test', {'value': 'value-1'})
        self.assertEqual(self.path.read_bytes(), before); self.rows()

    def test_caller_mutation_after_capture_is_detached(self):
        nested = {'name':'before'}
        @contextmanager
        def mutate_on_lock():
            nested['name'] = 'after'
            yield
        self.log._lock = mutate_on_lock()
        self.log.write('test', {'nested': nested})
        self.assertEqual(self.rows()[0]['nested']['name'], 'before')

    def test_numeric_key_chain_append_and_reopen(self):
        self.log.write('test', {'nested': {2:'two',10:'ten'}})
        other = AuditLogger(self.path); other.write('next', {'ok': True})
        self.rows(2)

    def test_native_json_historical_canonical_hash_unchanged(self):
        stamp = datetime(2026,1,1,tzinfo=timezone.utc)
        with patch('audit_log.datetime') as dt:
            dt.now.return_value = stamp
            self.log.write('native', {'z':[1,True,None,{'a':2.5}], 'a':'text'})
        row = self.rows()[0]
        body = {'event_time_utc':stamp.isoformat(), 'previous_event_hash':None,
                'event_type':'native', 'rule_version':'snapshot-test',
                'z':[1,True,None,{'a':2.5}], 'a':'text'}
        self.assertEqual(row['event_hash'],hashlib.sha256(json.dumps(body,sort_keys=True,default=str,allow_nan=False).encode()).hexdigest())

    def test_datetime_conversion_preserved(self):
        stamp = datetime(2026,1,1,tzinfo=timezone.utc)
        self.log.write('test', {'stamp':stamp}); self.assertEqual(self.rows()[0]['stamp'],str(stamp))

    def test_string_key_order_invariant_retry(self):
        self.log.write_once('id','test',{'nested':{'z':1,'a':2}}); before=self.path.read_bytes()
        self.log.write_once('id','test',{'nested':{'a':2,'z':1}})
        self.assertEqual(self.path.read_bytes(),before); self.rows()

    def test_boolean_and_null_keys_existing_conversion(self):
        self.log.write('test', {'nested':{False:'false',True:'true'}, 'null':{None:'none'}})
        row=self.rows()[0];self.assertEqual(row['nested'],{'false':'false','true':'true'})
        self.assertEqual(row['null'],{'null':'none'})

    def test_conflicting_retry_preserves_bytes(self):
        self.log.write_once('id','test',{'a':1}); before=self.path.read_bytes()
        with self.assertRaises(ValueError):self.log.write_once('id','test',{'a':2})
        self.assertEqual(self.path.read_bytes(),before);self.rows()

    def test_nonfinite_refusal_preserves_bytes(self):
        self.log.write('prefix',{});before=self.path.read_bytes()
        for value in [float('nan'),float('inf'),-float('inf')]:
            with self.subTest(value=value),self.assertRaises(ValueError):self.log.write('test',{'value':value})
            self.assertEqual(self.path.read_bytes(),before)
        self.rows()

    def test_cyclic_payload_refused_without_append(self):
        self.log.write('prefix',{}); before=self.path.read_bytes(); cycle=[];cycle.append(cycle)
        with self.assertRaises(ValueError):self.log.write('test',{'value':cycle})
        self.assertEqual(self.path.read_bytes(),before); self.rows()

    def test_reserved_keys_still_refused(self):
        for key in ('event_hash','event_type','previous_event_hash','delivery_id','event_time_utc','rule_version'):
            with self.subTest(key=key),self.assertRaises(ValueError):self.log.write('test',{key:'override'})
        self.assertFalse(self.path.exists())

    def test_mixed_key_failure_preserves_bytes(self):
        self.log.write('prefix',{}); before=self.path.read_bytes()
        with self.assertRaises(TypeError):self.log.write('test',{'nested':{1:'one','1':'string'}})
        self.assertEqual(self.path.read_bytes(),before);self.rows()

    def test_existing_corrupt_chain_not_repaired(self):
        raw=b'{"event_hash":"invalid"}\n';self.path.write_bytes(raw)
        with self.assertRaises(ValueError):self.log.write('test',{'nested':{2:'two',10:'ten'}})
        self.assertEqual(self.path.read_bytes(),raw)

    def test_conversion_error_preserves_bytes(self):
        class BadText:
            def __str__(self):raise OSError('text conversion failed')
        self.log.write('prefix',{});before=self.path.read_bytes()
        with self.assertRaises(OSError):self.log.write('test',{'value':BadText()})
        self.assertEqual(self.path.read_bytes(),before);self.rows()

    def test_successful_snapshot_does_not_mutate_input(self):
        payload={'nested':{2:'two',10:'ten'},'tuple':(1,2)}
        self.log.write('test',payload)
        self.assertEqual(payload,{'nested':{2:'two',10:'ten'},'tuple':(1,2)});self.rows()


class ResearchSealSnapshotTests(unittest.TestCase):
    def body(self, profile=None):
        import research_snapshot as rs
        profile = {'mode':'paper'} if profile is None else profile
        return dict(format=rs.FORMAT, format_version=rs.FORMAT_VERSION,
            export_id='a'*32, exported_at='2020-01-01T00:00:00+00:00',build_version='test',
            research_profile=profile,history_id='b'*32,clear_epoch=0,state_revision=0,
            source_counts=dict(setups=0,signals=0,price_ticks=0),signals_truncated=False,
            setups=[],signals=[],analytics={'research_profile':profile})

    def roundtrip(self, packet):
        import research_snapshot as rs
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'snapshot.json';path.write_text(json.dumps(packet),encoding='utf-8')
            before=path.read_bytes();result=rs.read_snapshot_file(path)
            self.assertEqual(path.read_bytes(),before)
            return result

    def test_numeric_profile_keys_file_roundtrip(self):
        import research_snapshot as rs
        packet=rs.seal_snapshot(self.body({2:'two',10:'ten'}))
        self.assertEqual(self.roundtrip(packet)['research_profile'],{'2':'two','10':'ten'})

    def test_float_profile_keys_file_roundtrip(self):
        import research_snapshot as rs
        self.roundtrip(rs.seal_snapshot(self.body({2.1:'two',10.1:'ten'})))

    def test_nested_numeric_keys_file_roundtrip(self):
        import research_snapshot as rs
        self.roundtrip(rs.seal_snapshot(self.body({'nested':[{2:'two',10:'ten'}]})))

    def test_profile_mutation_does_not_change_sealed_packet(self):
        import research_snapshot as rs
        body=self.body();packet=rs.seal_snapshot(body);body['research_profile']['mode']='changed'
        self.assertEqual(packet['research_profile']['mode'],'paper');self.roundtrip(packet)

    def test_rows_mutation_does_not_change_sealed_packet(self):
        import research_snapshot as rs
        body=self.body();packet=rs.seal_snapshot(body);body['setups'].append({'id':1})
        self.assertEqual(packet['setups'],[]);self.roundtrip(packet)

    def test_analytics_mutation_does_not_change_sealed_packet(self):
        import research_snapshot as rs
        body=self.body();body['analytics']['details']={'samples':[1,2]}
        packet=rs.seal_snapshot(body);body['analytics']['details']['samples'].append(3)
        self.assertEqual(packet['analytics']['details']['samples'],[1,2]);self.roundtrip(packet)

    def test_native_checksum_unchanged(self):
        import research_snapshot as rs
        body=self.body(); expected=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()
        packet=rs.seal_snapshot(body);self.assertEqual(packet['checksum_sha256'],expected);self.roundtrip(packet)

    def test_tuple_existing_json_conversion(self):
        import research_snapshot as rs
        packet=rs.seal_snapshot(self.body({'values':(1,2)}))
        self.assertEqual(self.roundtrip(packet)['research_profile']['values'],[1,2])

    def test_nonfinite_still_refused(self):
        import research_snapshot as rs
        for value in [float('nan'),float('inf')]:
            with self.subTest(value=value),self.assertRaises(rs.ResearchExportError):rs.seal_snapshot(self.body({'x':value}))

    def test_arbitrary_objects_still_refused(self):
        import research_snapshot as rs
        with self.assertRaises(rs.ResearchExportError):rs.seal_snapshot(self.body({'x':object()}))

    def test_cycle_still_refused(self):
        import research_snapshot as rs
        body=self.body();body['cycle']=body
        with self.assertRaises(rs.ResearchExportError):rs.seal_snapshot(body)

    def test_sealing_does_not_mutate_numeric_keys_in_input(self):
        import research_snapshot as rs
        body=self.body({2:'two',10:'ten'});rs.seal_snapshot(body)
        self.assertEqual(body['research_profile'],{2:'two',10:'ten'})

if __name__ == '__main__':unittest.main()
