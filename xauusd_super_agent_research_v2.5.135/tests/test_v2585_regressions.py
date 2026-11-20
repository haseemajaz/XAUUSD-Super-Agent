"""Diagnostic delivery/retry and recursive risk-state quarantine; no live I/O."""
import json
import math
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import operational_log as log
from risk_manager import RiskManager
A='a'*64

def deep_state():return '{"day_start_equity":'+'['*10000+'0'+']'*10000+'}'

def pattern():return SimpleNamespace(signal='BUY',entry=100.,stop_loss=98.,take_profit=104.,_grade='A')

def plan(manager):return manager.build_plan(pattern(),symbol='XAUUSD',equity=10000.,spread=0.,symbol_spec=dict(trade_tick_size=1.,trade_tick_value=1.,volume_min=.01,volume_max=100.,volume_step=.01))

class WarningBoundaryTests(unittest.TestCase):
    def setUp(self):
        log._LAST_EMITTED.clear()
        if hasattr(log,'_PENDING'):log._PENDING.clear()
        self.clock=patch.object(log.time,'monotonic',return_value=100.);self.clock.start();self.addCleanup(self.clock.stop)
        self.warning=patch.object(log._LOGGER,'warning');self.emit=self.warning.start();self.addCleanup(self.warning.stop)
        self.addCleanup(log._LAST_EMITTED.clear)
        if hasattr(log,'_PENDING'):self.addCleanup(log._PENDING.clear)

    def reject_interval(self,value):
        before=dict(log._LAST_EMITTED)
        with self.assertRaises(ValueError):log.warn_rate_limited('fixture','message',interval_seconds=value)
        self.assertEqual(log._LAST_EMITTED,before);self.assertEqual(getattr(log,'_PENDING',{}),{});self.emit.assert_not_called()

    def test_reject_infinity_without_state_or_delivery(self):
        self.reject_interval(float('inf'))

    def test_reject_nan_without_state_or_delivery(self):
        self.reject_interval(float('nan'))

    def test_reject_negative_without_state_or_delivery(self):
        self.reject_interval(-1)

    def test_reject_python_bool_without_state_or_delivery(self):
        self.reject_interval(True)

    def test_reject_numpy_bool_without_state_or_delivery(self):
        self.reject_interval(np.bool_(True))

    def test_reject_complex_without_state_or_delivery(self):
        self.reject_interval(np.complex128(1+2j))

    def test_reject_array_without_state_or_delivery(self):
        self.reject_interval(np.array(1.))

    def test_reject_huge_integer_without_state_or_delivery(self):
        self.reject_interval(10**400)

    def test_reject_temporal_without_state_or_delivery(self):
        self.reject_interval(np.timedelta64(1,'s'))

    def test_invalid_keys_rejected_before_clock_or_delivery(self):
        for key in ('','  ',None,False,1,[]):
            with self.subTest(key=key),self.assertRaises(ValueError):log.warn_rate_limited(key,'message')
        self.emit.assert_not_called();self.assertEqual(log._LAST_EMITTED,{})

    def test_invalid_interval_does_not_replace_successful_timestamp(self):
        log._LAST_EMITTED['fixture']=50.
        self.reject_interval(float('inf'))

    def test_zero_interval_preserves_emit_every_call(self):
        self.assertTrue(log.warn_rate_limited('fixture','one',interval_seconds=0))
        self.assertTrue(log.warn_rate_limited('fixture','two',interval_seconds=0))
        self.assertEqual(self.emit.call_count,2)

    def test_default_interval_and_exact_expiry(self):
        self.assertTrue(log.warn_rate_limited('fixture','one'))
        with patch.object(log.time,'monotonic',return_value=399.999):self.assertFalse(log.warn_rate_limited('fixture','two'))
        with patch.object(log.time,'monotonic',return_value=400.):self.assertTrue(log.warn_rate_limited('fixture','three'))
        self.assertEqual(self.emit.call_count,2)

    def test_distinct_keys_remain_independent(self):
        self.assertTrue(log.warn_rate_limited('a','one'));self.assertTrue(log.warn_rate_limited('b','two'))
        self.assertFalse(log.warn_rate_limited('a','three'));self.assertEqual(self.emit.call_count,2)

    def test_valid_numeric_adapters(self):
        for i,value in enumerate((1,1.,'1',Decimal(1),Fraction(1),np.float64(1),np.int64(1))):
            key=str(i);self.assertTrue(log.warn_rate_limited(key,'message',interval_seconds=value))
            with patch.object(log.time,'monotonic',return_value=101.):self.assertTrue(log.warn_rate_limited(key,'message',interval_seconds=value))

    def test_failed_delivery_does_not_consume_cooldown(self):
        self.emit.side_effect=OSError('fixture failed')
        with self.assertRaises(OSError):log.warn_rate_limited('fixture','message')
        self.assertEqual(log._LAST_EMITTED,{});self.assertEqual(getattr(log,'_PENDING',{}),{})
        self.emit.side_effect=None
        self.assertTrue(log.warn_rate_limited('fixture','retry'))

    def test_failed_retry_preserves_previous_successful_timestamp(self):
        log._LAST_EMITTED['fixture']=50.;self.emit.side_effect=OSError('fixture failed')
        with patch.object(log.time,'monotonic',return_value=400.),self.assertRaises(OSError):log.warn_rate_limited('fixture','message')
        self.assertEqual(log._LAST_EMITTED['fixture'],50.)
        self.emit.side_effect=None
        with patch.object(log.time,'monotonic',return_value=401.):self.assertTrue(log.warn_rate_limited('fixture','retry'))

    def test_interrupt_releases_reservation(self):
        self.emit.side_effect=KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):log.warn_rate_limited('fixture','message')
        self.assertEqual(log._LAST_EMITTED,{});self.assertEqual(getattr(log,'_PENDING',{}),{})

    def test_same_key_inflight_call_is_suppressed(self):
        entered=threading.Event();release=threading.Event()
        def handler(_):entered.set();self.assertTrue(release.wait(5))
        self.emit.side_effect=handler
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(log.warn_rate_limited,'fixture','one')
            try:
                self.assertTrue(entered.wait(5));self.assertFalse(log.warn_rate_limited('fixture','two'));self.assertEqual(self.emit.call_count,1)
            finally:release.set()
            self.assertTrue(f.result(timeout=5))
        self.assertEqual(getattr(log,'_PENDING',{}),{})

    def test_many_concurrent_calls_emit_once(self):
        with ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(lambda _:log.warn_rate_limited('fixture','message'),range(64)))
        self.assertEqual(sum(results),1);self.assertEqual(self.emit.call_count,1)

    def test_reentrant_same_key_does_not_deadlock_or_duplicate(self):
        nested=[]
        self.emit.side_effect=lambda _:nested.append(log.warn_rate_limited('fixture','nested'))
        self.assertTrue(log.warn_rate_limited('fixture','outer'));self.assertEqual(nested,[False]);self.assertEqual(self.emit.call_count,1)

    def test_reentrant_other_key_remains_independent(self):
        nested=[]
        def handler(message):
            if message=='outer':nested.append(log.warn_rate_limited('other','inner'))
        self.emit.side_effect=handler
        self.assertTrue(log.warn_rate_limited('fixture','outer'));self.assertEqual(nested,[True]);self.assertEqual(self.emit.call_count,2)

    def test_older_failure_cannot_erase_newer_success(self):
        entered=threading.Event();release=threading.Event()
        def handler(message):
            if message=='old':entered.set();self.assertTrue(release.wait(5));raise OSError('old failed')
        self.emit.side_effect=handler
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(log.warn_rate_limited,'fixture','old')
            try:
                self.assertTrue(entered.wait(5))
                with patch.object(log.time,'monotonic',return_value=401.):self.assertTrue(log.warn_rate_limited('fixture','new'))
            finally:release.set()
            with self.assertRaises(OSError):f.result(timeout=5)
        self.assertEqual(log._LAST_EMITTED['fixture'],401.);self.assertEqual(getattr(log,'_PENDING',{}),{})

    def test_older_success_cannot_rewind_newer_success(self):
        entered=threading.Event();release=threading.Event()
        def handler(message):
            if message=='old':entered.set();self.assertTrue(release.wait(5))
        self.emit.side_effect=handler
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(log.warn_rate_limited,'fixture','old')
            try:
                self.assertTrue(entered.wait(5))
                with patch.object(log.time,'monotonic',return_value=401.):self.assertTrue(log.warn_rate_limited('fixture','new'))
            finally:release.set()
            self.assertTrue(f.result(timeout=5))
        self.assertEqual(log._LAST_EMITTED['fixture'],401.)

    def test_two_failed_overlapping_calls_leave_retry_available(self):
        entered=threading.Event();release=threading.Event()
        def handler(message):
            if message=='old':entered.set();self.assertTrue(release.wait(5))
            raise OSError('fixture failed')
        self.emit.side_effect=handler
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(log.warn_rate_limited,'fixture','old')
            try:
                self.assertTrue(entered.wait(5))
                with patch.object(log.time,'monotonic',return_value=401.),self.assertRaises(OSError):log.warn_rate_limited('fixture','new')
            finally:release.set()
            with self.assertRaises(OSError):f.result(timeout=5)
        self.assertEqual(log._LAST_EMITTED,{});self.assertEqual(getattr(log,'_PENDING',{}),{})
        self.emit.side_effect=None
        with patch.object(log.time,'monotonic',return_value=402.):self.assertTrue(log.warn_rate_limited('fixture','retry'))

class RecursiveRiskStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'risk.json'

    def write_deep(self):self.path.write_text(deep_state());return self.path.read_bytes()

    def test_recursive_state_constructs_quarantined_manager(self):
        before=self.write_deep();m=RiskManager(state_path=self.path)
        self.assertIsNotNone(m._state_error);self.assertIsNone(m._day_start_equity);self.assertEqual(self.path.read_bytes(),before)

    def test_recursive_state_blocks_plan_without_rewrite(self):
        before=self.write_deep();p=plan(RiskManager(state_path=self.path))
        self.assertFalse(p.approved);self.assertIn('Persisted daily-risk state',p.reason);self.assertEqual(self.path.read_bytes(),before)

    def test_recursive_state_blocks_identity_adoption(self):
        before=self.write_deep();m=RiskManager(state_path=self.path)
        with self.assertRaises(ValueError):m.bind_account_identity(A,10000.,allow_legacy=True)
        self.assertEqual(self.path.read_bytes(),before);self.assertIsNone(m._expected_account_identity)

    def test_recursive_external_replacement_blocks_existing_manager(self):
        m=RiskManager(state_path=self.path);self.assertTrue(plan(m).approved);before=self.write_deep()
        self.assertFalse(plan(m).approved);self.assertEqual(self.path.read_bytes(),before)

    def test_recursive_owned_replacement_cannot_reset_anchor(self):
        m=RiskManager(state_path=self.path);m.bind_account_identity(A,10000.);before=self.write_deep()
        self.assertFalse(plan(m).approved);self.assertEqual(self.path.read_bytes(),before);self.assertEqual(m._expected_account_identity,A)

    def test_normal_daily_loss_survives_restart(self):
        m=RiskManager(state_path=self.path);self.assertTrue(plan(m).approved);before=self.path.read_bytes()
        other=RiskManager(state_path=self.path)
        p=other.build_plan(pattern(),symbol='XAUUSD',equity=9700.,spread=0.,symbol_spec=dict(trade_tick_size=1.,trade_tick_value=1.,volume_min=.01,volume_max=100.,volume_step=.01))
        self.assertFalse(p.approved);self.assertIn('Daily equity loss',p.reason);self.assertEqual(self.path.read_bytes(),before)

    def test_duplicate_keys_still_quarantined(self):
        text='{"day":"2026-01-01","day_start_equity":10000,"day_start_equity":1}';self.path.write_text(text)
        m=RiskManager(state_path=self.path);self.assertFalse(plan(m).approved);self.assertEqual(self.path.read_text(),text)

    def test_missing_unowned_anchor_policy_unchanged(self):
        m=RiskManager(state_path=self.path);self.assertTrue(plan(m).approved);self.assertTrue(self.path.exists())

    def test_missing_owned_anchor_still_requires_recovery(self):
        m=RiskManager(state_path=self.path);m.bind_account_identity(A,10000.);self.path.unlink()
        self.assertFalse(plan(m).approved);self.assertFalse(self.path.exists())
