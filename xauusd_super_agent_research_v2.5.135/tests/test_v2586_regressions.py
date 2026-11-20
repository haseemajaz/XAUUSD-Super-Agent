"""Overlapping warning reservations and deep audit-reader recovery; no live I/O."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import operational_log as log
from audit_log import AuditLogger
from demo_report import load_jsonl

class OverlapReservationTests(unittest.TestCase):
    def setUp(self):
        log._LAST_EMITTED.clear();log._PENDING.clear()
        self.addCleanup(log._LAST_EMITTED.clear);self.addCleanup(log._PENDING.clear)
        self.clock=patch.object(log.time,'monotonic',return_value=100.);self.clock.start();self.addCleanup(self.clock.stop)
        self.mock=patch.object(log._LOGGER,'warning');self.emit=self.mock.start();self.addCleanup(self.mock.stop)

    def overlap(self,failures=1,interrupt=False,prior=None,zero=True):
        if prior is not None:log._LAST_EMITTED['key']=prior
        entered=threading.Event();release=threading.Event()
        def handler(msg):
            if msg=='old':entered.set();self.assertTrue(release.wait(5))
            elif msg.startswith('failed'):
                if interrupt:raise KeyboardInterrupt('fixture')
                raise OSError('fixture')
        self.emit.side_effect=handler
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(log.warn_rate_limited,'key','old')
            try:
                self.assertTrue(entered.wait(5))
                for i in range(failures):
                    with patch.object(log.time,'monotonic',return_value=101.+i),self.assertRaises(KeyboardInterrupt if interrupt else OSError):
                        log.warn_rate_limited('key','failed'+str(i),interval_seconds=0 if zero else .5)
                with patch.object(log.time,'monotonic',return_value=110.):
                    self.assertFalse(log.warn_rate_limited('key','third'))
                self.assertNotIn('third',[c.args[0] for c in self.emit.call_args_list])
            finally:release.set()
            self.assertTrue(f.result(timeout=5))
        self.assertEqual(log._PENDING,{});self.assertEqual(log._LAST_EMITTED['key'],100.)

    def test_zero_failed_overlap_preserves_older_reservation(self):self.overlap()
    def test_short_interval_failed_overlap_preserves_older_reservation(self):self.overlap(zero=False)
    def test_interrupt_overlap_preserves_older_reservation(self):self.overlap(interrupt=True)
    def test_repeated_zero_failures_preserve_older_reservation(self):self.overlap(failures=4)
    def test_repeated_positive_failures_preserve_older_reservation(self):self.overlap(failures=4,zero=False)
    def test_older_reservation_still_applies_after_previous_success_expired(self):self.overlap(prior=-201.)

    def test_reentrant_failed_zero_call_does_not_lose_outer_reservation(self):
        nested=[]
        def handler(msg):
            if msg=='outer':
                with self.assertRaises(OSError):log.warn_rate_limited('key','inner',interval_seconds=0)
                nested.append(log.warn_rate_limited('key','third'))
            elif msg=='inner':raise OSError('fixture')
        self.emit.side_effect=handler
        self.assertTrue(log.warn_rate_limited('key','outer'));self.assertEqual(nested,[False]);self.assertEqual(self.emit.call_count,2);self.assertEqual(log._PENDING,{})

    def test_all_failures_release_all_reservations_for_retry(self):
        entered=threading.Event();release=threading.Event()
        def handler(msg):
            if msg=='old':entered.set();self.assertTrue(release.wait(5))
            raise OSError('fixture')
        self.emit.side_effect=handler
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(log.warn_rate_limited,'key','old')
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaises(OSError):log.warn_rate_limited('key','inner',interval_seconds=0)
            finally:release.set()
            with self.assertRaises(OSError):f.result(timeout=5)
        self.assertEqual(log._PENDING,{});self.assertEqual(log._LAST_EMITTED,{})
        self.emit.side_effect=None;self.assertTrue(log.warn_rate_limited('key','retry'))

    def test_successful_zero_overlap_remains_successful(self):
        entered=threading.Event();release=threading.Event()
        def handler(msg):
            if msg=='old':entered.set();self.assertTrue(release.wait(5))
        self.emit.side_effect=handler
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(log.warn_rate_limited,'key','old')
            try:
                self.assertTrue(entered.wait(5))
                with patch.object(log.time,'monotonic',return_value=101.):self.assertTrue(log.warn_rate_limited('key','new',interval_seconds=0))
                with patch.object(log.time,'monotonic',return_value=102.):self.assertFalse(log.warn_rate_limited('key','third'))
            finally:release.set()
            self.assertTrue(f.result(timeout=5))
        self.assertEqual(log._LAST_EMITTED['key'],101.);self.assertEqual(log._PENDING,{})

    def test_other_key_is_not_blocked_by_pending_key(self):
        def handler(msg):
            if msg=='outer':self.assertTrue(log.warn_rate_limited('other','inner'))
        self.emit.side_effect=handler
        self.assertTrue(log.warn_rate_limited('key','outer'));self.assertEqual(self.emit.call_count,2);self.assertEqual(log._PENDING,{})

    def test_single_failure_retry_is_unchanged(self):
        self.emit.side_effect=OSError('fixture')
        with self.assertRaises(OSError):log.warn_rate_limited('key','first')
        self.emit.side_effect=None;self.assertTrue(log.warn_rate_limited('key','retry'));self.assertFalse(log.warn_rate_limited('key','third'))

    def test_exact_expiry_still_emits(self):
        self.assertTrue(log.warn_rate_limited('key','first'))
        with patch.object(log.time,'monotonic',return_value=400.):self.assertTrue(log.warn_rate_limited('key','second'))

class DeepAuditRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'audit.jsonl'

    def deep(self,depth=10000):
        self.path.write_text('{"event_hash":"dummy","extra":'+'['*depth+'0'+']'*depth+'}\n');return self.path.read_bytes()

    def test_deep_verify_raises_value_error(self):
        before=self.deep()
        with self.assertRaisesRegex(ValueError,'Invalid audit JSON at line 1'):AuditLogger.verify(self.path)
        self.assertEqual(self.path.read_bytes(),before)

    def test_deeper_verify_raises_value_error(self):
        before=self.deep(20000)
        with self.assertRaises(ValueError):AuditLogger.verify(self.path)
        self.assertEqual(self.path.read_bytes(),before)

    def test_deep_verified_reader_refuses(self):
        before=self.deep()
        with self.assertRaises(ValueError):AuditLogger.read_verified(self.path)
        self.assertEqual(self.path.read_bytes(),before)

    def test_deep_constructor_refuses_without_rewrite(self):
        before=self.deep()
        with self.assertRaises(ValueError):AuditLogger(self.path)
        self.assertEqual(self.path.read_bytes(),before)

    def test_deep_report_returns_warning_not_partial_records(self):
        before=self.deep();rows,warnings=load_jsonl(self.path)
        self.assertEqual(rows,[]);self.assertEqual(len(warnings),1);self.assertIn('Invalid audit JSON at line 1',warnings[0]);self.assertEqual(self.path.read_bytes(),before)

    def test_deep_after_valid_record_reports_correct_line_and_no_partial_rows(self):
        logger=AuditLogger(self.path,rule_version='fixture');logger.write('fixture',{'x':1});first=self.path.read_bytes();deep=self.deep()
        self.path.write_bytes(first+deep);before=self.path.read_bytes();rows,warnings=load_jsonl(self.path)
        self.assertEqual(rows,[]);self.assertEqual(len(warnings),1);self.assertIn('line 2',warnings[0]);self.assertEqual(self.path.read_bytes(),before)

    def test_deep_append_refuses_without_rewrite(self):
        logger=AuditLogger(self.path,rule_version='fixture');logger.write('first',{'x':1});before=self.deep()
        with self.assertRaises(ValueError):logger.write('second',{'x':2})
        self.assertEqual(self.path.read_bytes(),before)

    def test_deep_idempotent_append_refuses_without_rewrite(self):
        logger=AuditLogger(self.path,rule_version='fixture');before=self.deep()
        with self.assertRaises(ValueError):logger.write_once('fixture','second',{'x':2})
        self.assertEqual(self.path.read_bytes(),before)

    def test_truncated_json_still_reports_warning(self):
        self.path.write_text('{');before=self.path.read_bytes();rows,warnings=load_jsonl(self.path)
        self.assertEqual(rows,[]);self.assertEqual(len(warnings),1);self.assertEqual(self.path.read_bytes(),before)

    def test_valid_chain_and_idempotency_remain_valid(self):
        logger=AuditLogger(self.path,rule_version='fixture');logger.write('first',{'x':1});head=logger.write_once('id','second',{'x':2});before=self.path.read_bytes()
        self.assertEqual(logger.write_once('id','second',{'x':2}),head);self.assertEqual(self.path.read_bytes(),before)
        result=AuditLogger.verify(self.path);self.assertTrue(result['valid']);self.assertEqual(result['records'],2);self.assertEqual(result['last_hash'],head)
        rows,warnings=load_jsonl(self.path);self.assertEqual(len(rows),2);self.assertEqual(warnings,[])

    def test_wrong_hash_still_fails(self):
        self.deep(100)
        with self.assertRaisesRegex(ValueError,'Audit hash mismatch'):AuditLogger.verify(self.path)

    def test_duplicate_json_keys_still_fail(self):
        self.path.write_text('{"event_hash":"a","event_hash":"b"}\n')
        with self.assertRaisesRegex(ValueError,'Duplicate JSON key'):AuditLogger.verify(self.path)
