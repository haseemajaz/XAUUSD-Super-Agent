"""Runtime, historical evidence and publication boundary corrections."""
import copy
import json
import math
import random
import struct
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import database as db
from live_publication import safe_live_view
from risk_manager import RiskManager
from trade_ledger import TradeLedger
from test_v2516_profile_quote_integrity import scanner_harness
from fixtures.signal_builders import live_sample as sample
import test_v2527_live_publication as publication_fixtures
from test_v2529_resource_failures import feed_module
A='a'*64

def setup(**updates):
    return dict(dict(name='fixture',direction='BUY',timeframe='M5',entry=100.,sl=99.,tp=102.,rr=2.,confidence=80.),**updates)

class RuntimeAccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.path=self.root/'risk.json'
        self.ledger=TradeLedger(self.root/'ledger.db');self.addCleanup(self.ledger.close)
        self.h=scanner_harness();self.h.ledger=self.ledger;self.h.risk=RiskManager(state_path=self.path)
        self.h.feed=SimpleNamespace(symbol='XAUUSD');self.h.cfg={'allow_legacy_profile_binding':False}

    def validate(self,value,identity=A):
        return self.h._validate_runtime_account({'account_identity_sha256':identity,'equity':value})

    def reject(self,value):
        before=list(self.ledger.db.iterdump());anchor=self.path.read_bytes() if self.path.exists() else None
        with self.assertRaises(ValueError):self.validate(value)
        self.assertEqual(list(self.ledger.db.iterdump()),before)
        self.assertEqual(self.path.read_bytes() if self.path.exists() else None,anchor)

    def test_reject_complex_before_state_change(self):
        self.reject(np.complex128(10000+2j))

    def test_reject_array_before_state_change(self):
        self.reject(np.array(10000.))

    def test_reject_numpy_bool_before_state_change(self):
        self.reject(np.bool_(True))

    def test_reject_python_bool_before_state_change(self):
        self.reject(True)

    def test_reject_temporal_before_state_change(self):
        self.reject(np.timedelta64(10000,'s'))

    def test_reject_huge_integer_before_state_change(self):
        self.reject(10**400)

    def test_reject_nonfinite_before_state_change(self):
        self.reject(float('inf'))

    def test_reject_zero_before_state_change(self):
        self.reject(0)

    def test_reject_negative_before_state_change(self):
        self.reject(-1)

    def test_reject_missing_before_state_change(self):
        self.reject(None)

    def test_rejection_preserves_existing_profile_and_anchor(self):
        self.validate(10000.)
        for value in (np.complex128(10000+2j),np.array(10000.),np.bool_(True),10**400):
            with self.subTest(type=type(value).__name__):self.reject(value)

    def test_numeric_adapters_preserved(self):
        for value in (10000.,10000,'10000',Decimal(10000),Fraction(10000),np.float64(10000),np.int64(10000)):
            self.assertEqual(self.validate(value),A)
        self.assertEqual(json.loads(self.path.read_text())['day_start_equity'],10000.)

    def test_account_switch_and_missing_anchor_still_fail_closed(self):
        self.validate(10000.);before=list(self.ledger.db.iterdump());anchor=self.path.read_bytes()
        with self.assertRaises(ValueError):self.validate(10000.,'b'*64)
        self.assertEqual(list(self.ledger.db.iterdump()),before);self.assertEqual(self.path.read_bytes(),anchor)
        self.path.unlink()
        with self.assertRaises(ValueError):self.validate(10000.)
        self.assertFalse(self.path.exists())

class HistoricalEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.p=patch.object(db,'DB_PATH',self.root/'scanner.db');self.p.start();self.addCleanup(self.p.stop)
        self.d=patch.object(db,'DATA_DIR',self.root);self.d.start();self.addCleanup(self.d.stop)
        db.init_db()

    def dump(self):
        with db._read_connection() as conn:return list(conn.iterdump())

    def reject_tick(self,value):
        for field in ('price','bid','ask'):
            args=dict(price=100.,bid=99.,ask=101.);args[field]=value
            before=self.dump()
            with self.subTest(field=field),self.assertRaises(ValueError):db.save_tick(**args)
            self.assertEqual(self.dump(),before)

    def test_tick_reject_complex_without_writes(self):
        self.reject_tick(np.complex128(100+2j))

    def test_tick_reject_array_without_writes(self):
        self.reject_tick(np.array(100.))

    def test_tick_reject_huge_integer_without_writes(self):
        self.reject_tick(10**400)

    def test_tick_reject_bool_without_writes(self):
        self.reject_tick(np.bool_(True))

    def test_tick_reject_temporal_without_writes(self):
        self.reject_tick(np.timedelta64(100,'s'))

    def test_tick_reject_nonfinite_without_writes(self):
        self.reject_tick(float('nan'))

    def test_setup_fields_reject_complex_and_arrays_without_writes(self):
        defaults=setup()
        for field in ('entry','sl','tp','rr','confidence'):
            for convert in (lambda x:np.complex128(x+2j),np.array):
                before=self.dump()
                with self.subTest(field=field,type=convert),self.assertRaises(ValueError):db.save_setup(setup(**{field:convert(defaults[field])}))
                self.assertEqual(self.dump(),before)

    def test_signal_rejects_projected_financial_field(self):
        before=self.dump()
        with self.assertRaises(ValueError):db.save_all_signal(dict(setup(entry=np.complex128(100+2j)),direction='BULLISH',signal='BUY'))
        self.assertEqual(self.dump(),before)

    def test_resolution_invalid_scalars_cannot_close_pending_setup(self):
        sid=db.save_setup(setup())
        for field,valid in (('exit_price',103.),('pnl_r',3.),('max_fav',3.),('max_adv',0.)):
            for convert in (lambda x:np.complex128(x+2j),np.array):
                args=dict(exit_price=103.,pnl_r=3.,max_fav=3.,max_adv=0.);args[field]=convert(valid);before=self.dump()
                with self.subTest(field=field),self.assertRaises(ValueError):db.resolve_setup(sid,'win',**args)
                self.assertEqual(self.dump(),before)

    def test_query_and_dedup_scalar_validation(self):
        for value in (np.complex128(1+2j),np.array(1.),10**400):
            with self.subTest(api='get_ticks_since'),self.assertRaises(ValueError):db.get_ticks_since(value)
            with self.subTest(api='dedup'),self.assertRaises(ValueError):db.setup_already_fired('fixture','BUY','M5',100.,window=value)

    def test_configuration_adapters_remain_supported(self):
        for value in ('100',Decimal(100),Fraction(100),np.float64(100),np.int64(100)):
            self.assertIsNotNone(db.save_tick(value))
        sid=db.save_setup(setup(entry='100',sl=Decimal(99),tp=Fraction(102),rr='2',confidence=np.float64(80)))
        self.assertTrue(db.resolve_setup(sid,'win','103',Decimal(3)))

    def test_large_broker_midpoint_persists_and_is_idempotent(self):
        a,b=1e308,1.7e308;mid=float((Fraction(a)+Fraction(b))/2);stamp=datetime.now(timezone.utc)
        self.assertIsNotNone(db.save_tick(mid,a,b,observed_at=stamp));before=self.dump()
        self.assertIsNone(db.save_tick(mid,a,b,observed_at=stamp));self.assertEqual(self.dump(),before)
        with db._read_connection() as conn:row=conn.execute('SELECT * FROM price_ticks').fetchone()
        self.assertEqual((row['price'],row['bid'],row['ask'],row['time_basis']),(mid,a,b,'broker_observed'))

    def test_real_feed_history_and_publication_agree_on_large_quote(self):
        module,sdk=feed_module();feed=module.MT5Feed();feed.ensure_connected=lambda:True;feed.ensure_symbol=lambda:True
        stamp=int(datetime.now(timezone.utc).timestamp())
        sdk.symbol_info_tick=lambda _:SimpleNamespace(bid=1e308,ask=1.7e308,time=stamp)
        quote=feed.get_tick()
        self.assertIsNotNone(db.save_tick(quote['mid'],quote['bid'],quote['ask'],observed_at=quote['time']))
        self.assertTrue(safe_live_view(sample(price=quote['mid'],bid=quote['bid'],ask=quote['ask'],spread=quote['spread']),scan_interval=10)['ready'])

    def test_large_broker_wrong_midpoint_rejected(self):
        before=self.dump()
        with self.assertRaises(ValueError):db.save_tick(1e308,1e308,1.7e308,observed_at=datetime.now(timezone.utc))
        self.assertEqual(self.dump(),before)

    def test_receipt_only_history_policy_preserved(self):
        self.assertIsNotNone(db.save_tick(100.))
        with db._read_connection() as conn:row=conn.execute('SELECT * FROM price_ticks').fetchone()
        self.assertEqual((row['bid'],row['ask'],row['time_basis']),(0.,0.,'receipt_time_only'))

    def test_freshness_and_conflicting_observation_preserved(self):
        before=self.dump()
        with self.assertRaises(ValueError):db.save_tick(100.,99.,101.,observed_at=datetime.now(timezone.utc)-timedelta(seconds=31))
        self.assertEqual(self.dump(),before)
        stamp=datetime.now(timezone.utc);db.save_tick(100.,99.,101.,observed_at=stamp);before=self.dump()
        with self.assertRaises(ValueError):db.save_tick(101.,100.,102.,observed_at=stamp)
        self.assertEqual(self.dump(),before)

class PublicationBoundaryTests(unittest.TestCase):
    def test_large_midpoint_ready_and_input_unchanged(self):
        a,b=1e308,1.7e308;raw=sample(price=float((Fraction(a)+Fraction(b))/2),bid=a,ask=b,spread=b-a);before=copy.deepcopy(raw)
        view=safe_live_view(raw,scan_interval=10)
        self.assertTrue(view['ready']);self.assertFalse(view['execution_enabled']);self.assertEqual(raw,before)

    def test_maximum_equal_endpoints_ready(self):
        a=float.fromhex('0x1.fffffffffffffp+1023')
        self.assertTrue(safe_live_view(sample(price=a,bid=a,ask=a,spread=0.),scan_interval=10)['ready'])

    def test_invalid_quote_geometry_still_blocked_at_large_scale(self):
        for updates in ({'price':1e308},{'ask':.5e308},{'spread':1.},{'bid':0.}):
            raw=sample(price=1.35e308,bid=1e308,ask=1.7e308,spread=.7e308);raw.update(updates)
            self.assertFalse(safe_live_view(raw,scan_interval=10)['ready'])

    def test_large_quote_staleness_still_blocks(self):
        raw=sample(price=1.35e308,bid=1e308,ask=1.7e308,spread=.7e308,last_quote_epoch=0.)
        view=safe_live_view(raw,scan_interval=10)
        self.assertFalse(view['ready']);self.assertEqual(view['signals'],[])

    def test_falsy_nonmapping_account_is_not_verified(self):
        for account in ([],False,0,''):
            raw=sample(account=account);before=copy.deepcopy(raw)
            with self.subTest(account=account):
                view=safe_live_view(raw,scan_interval=10)
                self.assertFalse(view['ready']);self.assertEqual(view['account'],{});self.assertEqual(view['signals'],[]);self.assertEqual(raw,before)

    def test_optional_account_context_compatibility(self):
        for account in (None,{}, {'account_identity_sha256':A}):
            self.assertTrue(safe_live_view(sample(account=account),scan_interval=10)['ready'])
        raw=sample();raw.pop('account');self.assertTrue(safe_live_view(raw,scan_interval=10)['ready'])

    def test_identity_mismatch_still_blocked(self):
        self.assertFalse(safe_live_view(sample(account={'account_identity_sha256':'b'*64}),scan_interval=10)['ready'])

    def test_atomic_server_publication_accepts_large_valid_quote(self):
        fixture=publication_fixtures.PublicationEndpointTests();scope=fixture.scope();raw=sample(price=1.35e308,bid=1e308,ask=1.7e308,spread=.7e308)
        scope['_publish_live_cycle'](raw,raw['candles'])
        self.assertTrue(scope['_live_view']()['ready']);self.assertEqual(scope['state']['price'],1.35e308)

    def test_atomic_server_rejects_bad_account_without_mutating_stores(self):
        fixture=publication_fixtures.PublicationEndpointTests();scope=fixture.scope();before=copy.deepcopy(scope['state']);charts=copy.deepcopy(scope['chart_store'])
        with self.assertRaises(ValueError):scope['_publish_live_cycle'](sample(account=[]),{})
        self.assertEqual(scope['state'],before);self.assertEqual(scope['chart_store'],charts)

    def test_seeded_midpoint_oracle_publications(self):
        rng=random.Random(2583);values=[math.ulp(0.),2*math.ulp(0.),1.,100.,1e308,1.7e308]
        while len(values)<134:
            value=struct.unpack('!d',rng.getrandbits(64).to_bytes(8,'big'))[0]
            if math.isfinite(value) and value>0:values.append(value)
        for a,b in zip(values,values[1:]+values[:1]):
            a,b=sorted((a,b));mid=float((Fraction(a)+Fraction(b))/2)
            with self.subTest(bid=a,ask=b):self.assertTrue(safe_live_view(sample(price=mid,bid=a,ask=b,spread=b-a),scan_interval=10)['ready'])
