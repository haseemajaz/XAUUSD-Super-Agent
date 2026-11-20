import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from audit_log import AuditLogger
import fib_fvg_tracker as tracker
import test_v2518_integration_integrity as fixtures

class TrackerPublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.state=self.root/'state.json';self.events=self.root/'events.json'
        self.audit=AuditLogger(self.root/'audit.jsonl');self.packet=fixtures.zone_packet()
    def update(self,packet=None):return tracker.update_zone_tracker(self.packet if packet is None else packet,self.state,self.events,audit_logger=self.audit)
    def recover(self):return tracker.recover_zone_tracker(self.state,self.events,audit_logger=self.audit)
    def saved(self):return json.loads(self.state.read_text())
    def records(self):return AuditLogger.read_verified(self.audit.path)
    def mirror_failure(self):
        write=tracker._atomic_json
        def fail(path,payload):
            if Path(path)==self.events:raise OSError('mirror failure')
            return write(path,payload)
        with patch.object(tracker,'_atomic_json',side_effect=fail):
            with self.assertRaisesRegex(OSError,'mirror failure'):self.update()
    def test_state_commit_before_mirror_failure_is_recoverable(self):
        self.mirror_failure();self.assertEqual(len(self.saved()['publication']['pending']),1)
        result=self.recover();self.assertEqual(len(self.records()),1);self.assertEqual(result['recovered_event_count'],1)
        self.assertEqual(self.saved()['publication']['pending'],[])
    def test_retry_returns_recovered_transition_without_duplicate_history(self):
        self.mirror_failure();result=self.update()
        self.assertEqual(result['latest_events']['event_count'],1);self.assertEqual(len(result['state']['event_history']),1)
        self.assertEqual(len(self.records()),1);self.assertEqual(self.update()['latest_events']['event_count'],0)
    def test_complete_append_before_ack_replays_once(self):
        with patch.object(tracker,'_mark_published',side_effect=RuntimeError('lost acknowledgment')):
            with self.assertRaises(RuntimeError):self.update()
        self.assertEqual(len(self.records()),1);self.assertEqual(len(self.saved()['publication']['pending']),1)
        self.recover();self.assertEqual(len(self.records()),1)
    def test_failed_append_keeps_pending_event(self):
        with patch.object(self.audit,'write_once',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.update()
        self.assertEqual(len(self.saved()['publication']['pending']),1);self.assertEqual(self.records(),[])
        self.recover();self.assertEqual(len(self.records()),1)
    def test_primary_commit_failure_has_no_publication(self):
        with patch.object(tracker,'_atomic_json',side_effect=OSError('state refused')):
            with self.assertRaises(OSError):self.update()
        self.assertFalse(self.state.exists());self.assertFalse(self.events.exists());self.assertEqual(self.records(),[])
    def test_originating_version_survives_delivery(self):
        with patch.object(tracker,'VERSION','original-build'):self.mirror_failure()
        self.audit.rule_version='delivery-only-version';self.recover()
        self.assertEqual(self.records()[0]['rule_version'],'super-agent-original-build')
    def test_deleted_acknowledged_tail_blocks_reconciliation(self):
        self.audit.write('earlier',{'value':1});self.update();self.audit.path.write_text(self.audit.path.read_text().splitlines()[0]+'\n')
        before=self.state.read_bytes()
        with self.assertRaises(ValueError):self.recover()
        self.assertEqual(self.state.read_bytes(),before)
    def test_wrong_audit_target_rejected(self):
        self.update();other=AuditLogger(self.root/'other.jsonl');before=self.state.read_bytes()
        with self.assertRaises(ValueError):tracker.update_zone_tracker(self.packet,self.state,self.events,audit_logger=other)
        self.assertEqual(self.state.read_bytes(),before);self.assertEqual(AuditLogger.verify(other.path)['records'],0)
    def test_missing_bound_audit_logger_fails_closed(self):
        self.update()
        with self.assertRaises(ValueError):tracker.recover_zone_tracker(self.state,self.events)
    def test_audit_hash_chain_corruption_blocks_delivery(self):
        self.mirror_failure();self.audit.path.write_text('{broken\n');before=self.state.read_bytes()
        with self.assertRaises(ValueError):self.recover()
        self.assertEqual(self.state.read_bytes(),before)
    def test_history_retention_does_not_trim_pending_events(self):
        p=fixtures.zone_packet();p['timeframes']['H1']['fair_value_gaps'] += [fixtures.zone_packet(101,102)['timeframes']['H1']['fair_value_gaps'][0],fixtures.zone_packet(103,104)['timeframes']['H1']['fair_value_gaps'][0]]
        with patch.object(tracker,'EVENT_HISTORY_LIMIT',2),patch.object(self.audit,'write_once',side_effect=OSError('blocked')):
            with self.assertRaises(OSError):self.update(p)
        self.assertEqual(len(self.saved()['event_history']),2);self.assertEqual(len(self.saved()['publication']['pending']),3)
        self.recover();self.assertEqual(len(self.records()),3)
    def test_mirror_rebuilt_without_new_feed(self):
        self.update();expected=json.loads(self.events.read_text());self.events.unlink();self.recover()
        self.assertEqual(json.loads(self.events.read_text()),expected);self.assertEqual(len(self.records()),1)
    def test_pending_packet_tampering_after_append_detected(self):
        with patch.object(tracker,'_mark_published',side_effect=RuntimeError('crash')):
            with self.assertRaises(RuntimeError):self.update()
        saved=self.saved();saved['publication']['pending'][0]['payload']['low']=99.;self.state.write_text(json.dumps(saved))
        with self.assertRaises(ValueError):self.recover()
        self.assertEqual(len(self.records()),1)
    def test_state_and_audit_path_alias_rejected(self):
        logger=AuditLogger(self.state)
        with self.assertRaises(ValueError):tracker.update_zone_tracker(self.packet,self.state,self.events,audit_logger=logger)
        self.assertFalse(self.state.exists())
    def test_missing_state_recovery_does_not_initialize_history(self):
        self.assertIsNone(self.recover());self.assertFalse(self.state.exists())
    def test_concurrent_same_packet_has_one_transition(self):
        errors=[]
        def worker():
            try:self.update()
            except Exception as exc:errors.append(exc)
        threads=[threading.Thread(target=worker) for _ in range(8)]
        for t in threads:t.start()
        for t in threads:t.join(10);self.assertFalse(t.is_alive())
        self.assertEqual(errors,[]);self.assertEqual(len(self.records()),1);self.assertEqual(len(self.saved()['event_history']),1)


class ProcessAndMigrationTests(unittest.TestCase):
    def crash(self,boundary):
        import subprocess,sys
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder);state=path/'state.json';events=path/'events.json';audit=path/'audit.jsonl'
            code="""import json,os,sys
from pathlib import Path
from unittest.mock import patch
import fib_fvg_tracker as t
from audit_log import AuditLogger
packet=json.loads(sys.argv[1]);state=Path(sys.argv[2]);events=Path(sys.argv[3]);logger=AuditLogger(sys.argv[4]);boundary=sys.argv[5]
if boundary=='before_mirror':
 original=t._atomic_json
 def fail(path,payload):
  if Path(path)==events:os._exit(23)
  return original(path,payload)
 target='_atomic_json';function=fail
else:
 target='_mark_published';function=lambda *a,**kw:os._exit(24)
with patch.object(t,target,side_effect=function):t.update_zone_tracker(packet,state,events,audit_logger=logger)
"""
            process=subprocess.run([sys.executable,'-c',code,json.dumps(fixtures.zone_packet()),str(state),str(events),str(audit),boundary],cwd=root,capture_output=True,text=True,timeout=20)
            self.assertEqual(process.returncode,23 if boundary=='before_mirror' else 24,process.stderr)
            self.assertEqual(len(json.loads(state.read_text())['publication']['pending']),1)
            logger=AuditLogger(audit);result=tracker.recover_zone_tracker(state,events,audit_logger=logger)
            self.assertEqual(result['recovered_event_count'],1)
            self.assertEqual(AuditLogger.verify(audit)['records'],1)
            self.assertEqual(json.loads(state.read_text())['publication']['pending'],[])
    def test_forced_exit_before_mirror_recovers(self):self.crash('before_mirror')
    def test_forced_exit_after_append_before_ack_recovers_once(self):self.crash('after_append')
    def test_independent_process_writers_do_not_fork_delivery(self):
        import subprocess,sys
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);code="from fib_fvg_tracker import update_zone_tracker; from audit_log import AuditLogger; import json,sys; update_zone_tracker(json.loads(sys.argv[1]),sys.argv[2],sys.argv[3],audit_logger=AuditLogger(sys.argv[4]))"
            commands=[sys.executable,'-c',code,json.dumps(fixtures.zone_packet()),str(root/'state.json'),str(root/'events.json'),str(root/'audit.jsonl')]
            children=[subprocess.Popen(commands,cwd=Path(__file__).resolve().parents[1],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(4)]
            for child in children:
                out,err=child.communicate(timeout=30);self.assertEqual(child.returncode,0,err)
            self.assertEqual(AuditLogger.verify(root/'audit.jsonl')['records'],1)
            self.assertEqual(len(json.loads((root/'state.json').read_text())['event_history']),1)
    def test_schema_two_migration_backs_up_without_audit_backfill(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state.json';events=root/'events.json'
            result=tracker.update_zone_tracker(fixtures.zone_packet(),state,events)
            legacy=json.loads(state.read_text());legacy['schema_version']=2;legacy.pop('publication')
            state.write_text(json.dumps(legacy));before=state.read_bytes();logger=AuditLogger(root/'audit.jsonl')
            result=tracker.update_zone_tracker(fixtures.zone_packet(),state,events,audit_logger=logger)
            self.assertEqual(json.loads(state.read_text())['schema_version'],3)
            self.assertEqual(Path(str(state)+'.pre-v2520.bak').read_bytes(),before)
            self.assertEqual(result['latest_events']['event_count'],0)
            self.assertEqual(AuditLogger.verify(logger.path)['records'],0)
    def test_mirror_mode_does_not_fabricate_audit_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state.json';events=root/'events.json'
            first=tracker.update_zone_tracker(fixtures.zone_packet(),state,events)
            self.assertFalse(first['state']['publication_health']['audited'])
            logger=AuditLogger(root/'audit.jsonl');recovered=tracker.recover_zone_tracker(state,events,audit_logger=logger)
            self.assertTrue(recovered['state']['publication_health']['audited'])
            self.assertEqual(AuditLogger.verify(logger.path)['records'],0)
    def test_export_snapshot_hides_internal_journal_and_local_audit_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);logger=AuditLogger(root/'audit.jsonl')
            result=tracker.update_zone_tracker(fixtures.zone_packet(),root/'state.json',root/'events.json',audit_logger=logger)
            serialized=json.dumps(result)
            self.assertNotIn('packet_sha256',serialized);self.assertNotIn(str(logger.path),serialized)
            self.assertNotIn('publication',result['state']);self.assertTrue(result['state']['publication_health']['audited'])
            saved=json.loads((root/'state.json').read_text());saved['event_history'][0]['low']=99.
            (root/'state.json').write_text(json.dumps(saved))
            inspected=tracker.recover_zone_tracker(root/'state.json',root/'events.json',audit_logger=logger)
            self.assertEqual(inspected['state']['publication_health']['unverified_history_rows'],1)
    def test_receipt_list_truncation_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state.json';events=root/'events.json';logger=AuditLogger(root/'audit.jsonl')
            tracker.update_zone_tracker(fixtures.zone_packet(),state,events,audit_logger=logger)
            saved=json.loads(state.read_text());saved['publication']['receipts']=[];state.write_text(json.dumps(saved))
            with self.assertRaises(ValueError):tracker.recover_zone_tracker(state,events,audit_logger=logger)
    def test_standard_callers_use_idempotent_tracker_sink_and_startup_recovery(self):
        # v2.5.136 (One Engine): update_zone_tracker now lives in the shared
        # scan_engine; both entry points pass their audit logger into it.
        import ast
        root=Path(__file__).resolve().parents[1]
        engine=ast.parse((root/'scan_engine.py').read_text())
        def fname(c): return c.func.id if isinstance(c.func,ast.Name) else c.func.attr if isinstance(c.func,ast.Attribute) else ''
        calls=[n for n in ast.walk(engine) if isinstance(n,ast.Call)]
        updates=[c for c in calls if fname(c)=='update_zone_tracker']
        self.assertTrue(updates);self.assertTrue(all(any(k.arg=='audit_logger' for k in c.keywords) for c in updates))
        for file in ('scanner.py','server.py'):
            module=ast.parse((root/file).read_text())
            calls=[n for n in ast.walk(module) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)]
            self.assertTrue(any(c.func.id=='recover_zone_tracker' for c in calls))
            self.assertIn('audit_logger',(root/file).read_text())
        self.assertNotIn('self.audit.write("fib_fvg_zone_event"',(root/'scanner.py').read_text())


class FalseReceiptTests(unittest.TestCase):
    def test_success_return_without_audit_append_cannot_acknowledge(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state.json';events=root/'events.json';logger=AuditLogger(root/'audit.jsonl')
            with patch.object(logger,'write_once',return_value='0'*64):
                with self.assertRaises(ValueError):tracker.update_zone_tracker(fixtures.zone_packet(),state,events,audit_logger=logger)
            self.assertEqual(len(json.loads(state.read_text())['publication']['pending']),1)
            self.assertEqual(AuditLogger.verify(logger.path)['records'],0)
            tracker.recover_zone_tracker(state,events,audit_logger=logger)
            self.assertEqual(AuditLogger.verify(logger.path)['records'],1)


class BatchFailureTests(unittest.TestCase):
    def test_partial_batch_append_replays_without_duplicate_first_event(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state.json';events=root/'events.json';logger=AuditLogger(root/'audit.jsonl')
            packet=fixtures.zone_packet();packet['timeframes']['H1']['fair_value_gaps'].append(fixtures.zone_packet(101.,102.)['timeframes']['H1']['fair_value_gaps'][0])
            original=logger.write_once;calls=[]
            def fail(*a,**kw):
                calls.append(True)
                if len(calls)==2:raise OSError('second append failed')
                return original(*a,**kw)
            with patch.object(logger,'write_once',side_effect=fail):
                with self.assertRaises(OSError):tracker.update_zone_tracker(packet,state,events,audit_logger=logger)
            self.assertEqual(AuditLogger.verify(logger.path)['records'],1)
            self.assertEqual(len(json.loads(state.read_text())['publication']['pending']),2)
            tracker.recover_zone_tracker(state,events,audit_logger=logger)
            records=AuditLogger.read_verified(logger.path)
            self.assertEqual(len(records),2);self.assertEqual(len({r['delivery_id'] for r in records}),2)
    def test_failed_ack_state_write_preserves_pending_and_single_append(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state.json';events=root/'events.json';logger=AuditLogger(root/'audit.jsonl')
            original=tracker._atomic_json;writes=[]
            def fail(path,payload):
                if Path(path)==state:
                    writes.append(True)
                    if len(writes)==2:raise OSError('ack write refused')
                return original(path,payload)
            with patch.object(tracker,'_atomic_json',side_effect=fail):
                with self.assertRaises(OSError):tracker.update_zone_tracker(fixtures.zone_packet(),state,events,audit_logger=logger)
            self.assertEqual(len(json.loads(state.read_text())['publication']['pending']),1)
            self.assertEqual(AuditLogger.verify(logger.path)['records'],1)
            tracker.recover_zone_tracker(state,events,audit_logger=logger)
            self.assertEqual(AuditLogger.verify(logger.path)['records'],1)
    def test_duplicate_receipt_identity_rejected_even_with_matching_count(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state.json';events=root/'events.json';logger=AuditLogger(root/'audit.jsonl')
            tracker.update_zone_tracker(fixtures.zone_packet(),state,events,audit_logger=logger)
            saved=json.loads(state.read_text());pub=saved['publication'];pub['receipts']*=2;pub['acknowledged_count']=2
            state.write_text(json.dumps(saved))
            with self.assertRaisesRegex(ValueError,'Duplicate'):tracker.recover_zone_tracker(state,events,audit_logger=logger)


class WindowsPathAliasTests(unittest.TestCase):
    def test_windows_case_alias_is_same_bound_audit_target(self):
        from pathlib import PureWindowsPath
        with patch.object(tracker,'Path',PureWindowsPath),patch.object(tracker,'_path',side_effect=PureWindowsPath):
            self.assertTrue(tracker._audit_target_matches(r'C:\Profile\audit.jsonl',r'c:\profile\AUDIT.JSONL'))
            self.assertFalse(tracker._audit_target_matches(r'C:\Profile\audit.jsonl',r'C:\Other\audit.jsonl'))
    def test_thread_lock_keys_follow_platform_case_normalization(self):
        import audit_log
        with patch.object(audit_log.os.path,'normcase',side_effect=lambda path:path.lower()):
            self.assertIs(audit_log._thread_lock(Path('/tmp/XAU-Casing-Audit')),audit_log._thread_lock(Path('/tmp/xau-casing-audit')))


class DowngradeBoundaryTests(unittest.TestCase):
    def test_downgraded_header_cannot_discard_committed_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state.json';events=root/'events.json';logger=AuditLogger(root/'audit.jsonl')
            with patch.object(logger,'write_once',side_effect=OSError('offline')):
                with self.assertRaises(OSError):tracker.update_zone_tracker(fixtures.zone_packet(),state,events,audit_logger=logger)
            saved=json.loads(state.read_text());saved['schema_version']=2;state.write_text(json.dumps(saved));before=state.read_bytes()
            with self.assertRaisesRegex(ValueError,'legacy schema'):
                tracker.update_zone_tracker(fixtures.zone_packet(),state,events,audit_logger=logger)
            self.assertEqual(state.read_bytes(),before)

if __name__=='__main__':unittest.main()
