"""Native quote/alert boundary regressions; fake SDK, temporary paper state only."""
import math
import random
import struct
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from test_v2529_resource_failures import feed_module
from alerts import AlertDeduplicator
from trade_ledger import TradeLedger
from trade_checker import TradeChecker

class NativeQuoteTests(unittest.TestCase):
    def setUp(self):
        self.module, self.sdk = feed_module()
        self.feed = self.module.MT5Feed()
        self.feed.ensure_connected = lambda: True
        self.feed.ensure_symbol = lambda: True

    def tick(self, bid=100., ask=100.2, **extra):
        return SimpleNamespace(**dict(dict(bid=bid, ask=ask, time=1700000000), **extra))

    def export(self, tick):
        self.sdk.symbol_info_tick = lambda _: tick
        return self.feed.get_tick()

    def reject_price(self, value):
        for key in ('bid', 'ask'):
            with self.subTest(key=key):
                tick=self.tick(**{key:value})
                self.assertFalse(self.module.valid_broker_tick(tick))
                self.feed._symbol_ok=True
                self.assertEqual(self.export(tick), {})
                self.assertFalse(self.feed._symbol_ok)

    def test_reject_numpy_complex(self):
        self.reject_price(np.complex128(100+2j))

    def test_reject_python_complex(self):
        self.reject_price(complex(100, 0))

    def test_reject_numpy_bool(self):
        self.reject_price(np.bool_(True))

    def test_reject_python_bool(self):
        self.reject_price(True)

    def test_reject_array_scalar(self):
        self.reject_price(np.array(100.))

    def test_reject_array_vector(self):
        self.reject_price(np.array([100.]))

    def test_reject_numeric_text(self):
        self.reject_price('100')

    def test_reject_decimal_native(self):
        self.reject_price(Decimal(100))

    def test_reject_nan(self):
        self.reject_price(float('nan'))

    def test_reject_infinity(self):
        self.reject_price(float('inf'))

    def test_reject_huge_integer(self):
        self.reject_price(10**400)

    def test_reject_zero(self):
        self.reject_price(0)

    def test_reject_negative(self):
        self.reject_price(-1)

    def test_reject_datetime(self):
        self.reject_price(np.datetime64('2026-01-01'))

    def test_reject_timedelta(self):
        self.reject_price(np.timedelta64(100, 's'))

    def test_supported_real_adapters(self):
        for v in (100, 100., np.float64(100), np.float32(100), np.int64(100), Fraction(100)):
            with self.subTest(type=type(v).__name__):
                packet=self.export(self.tick(bid=v, ask=v))
                self.assertEqual((packet['bid'],packet['ask'],packet['mid']), (100.,100.,100.))

    def test_crossed_quote(self):
        self.assertEqual(self.export(self.tick(101,100)), {})

    def test_missing_tick(self):
        self.assertEqual(self.export(None), {})

    def test_timestamp_contract(self):
        for extra in ({'time':True}, {'time':0}, {'time':1700000000.5}, {'time_msc':1700000001000}, {'time_msc':True}):
            with self.subTest(extra=extra):
                self.assertEqual(self.export(self.tick(**extra)), {})

    def test_native_fields_and_milliseconds_preserved(self):
        packet=self.export(self.tick(100,100.25,time_msc=1700000000123))
        self.assertEqual(packet['time'], datetime.fromtimestamp(1700000000,timezone.utc)+timedelta(milliseconds=123))
        self.assertEqual(packet['time_msc'],1700000000123)
        self.assertEqual(packet['symbol'],'XAUUSD')
        self.assertEqual(packet['spread'],.25)
        self.assertEqual(packet['mid'],100.125)

    def test_disconnected_does_not_read_sdk(self):
        self.feed.ensure_connected=lambda:False
        with patch.object(self.sdk,'symbol_info_tick') as tick:
            self.assertEqual(self.feed.get_tick(),{})
            tick.assert_not_called()

    def test_resolver_skips_bad_gold_alias(self):
        self.sdk.symbol_info_tick=lambda symbol:self.tick(np.complex128(100+2j)) if symbol=='XAUUSD' else self.tick()
        with patch.object(self.module.time,'sleep'):
            self.assertEqual(self.feed._resolve_symbol(),'XAUUSDm')

    def test_non_gold_never_falls_back_to_gold(self):
        self.feed.symbol='EURUSD'
        with patch.object(self.sdk,'symbol_info_tick',return_value=self.tick(np.array(100.))) as tick, patch.object(self.module.time,'sleep'):
            self.assertIsNone(self.feed._resolve_symbol())
            self.assertEqual({c.args[0] for c in tick.call_args_list},{'EURUSD'})

    def test_subnormal_midpoint_ties_even(self):
        tiny=math.ulp(0.)
        self.assertEqual(self.export(self.tick(tiny,2*tiny))['mid'],2*tiny)

    def test_maximum_finite_midpoint(self):
        a=float.fromhex('0x1.fffffffffffffp+1023')
        self.assertEqual(self.export(self.tick(a,a))['mid'],a)
        self.assertEqual(self.export(self.tick(1e308,1.7e308))['mid'],float((Fraction(1e308)+Fraction(1.7e308))/2))

    def test_seeded_full_range_midpoint_oracle(self):
        rng=random.Random(2582)
        values=[math.ulp(0.)*i for i in range(1,30)] + [1.,100.,1e308,float.fromhex('0x1.fffffffffffffp+1023')]
        while len(values)<233:
            x=struct.unpack('!d',rng.getrandbits(64).to_bytes(8,'big'))[0]
            if math.isfinite(x) and x>0:values.append(x)
        for a,b in zip(values,values[1:]+values[:1]):
            a,b=sorted((a,b))
            with self.subTest(bid=a,ask=b):
                packet=self.export(self.tick(a,b))
                self.assertEqual(packet['mid'],float((Fraction(a)+Fraction(b))/2))
                self.assertEqual(packet['spread'],b-a)

    def pipeline(self,bid,ask,side='BUY',expected='OPEN'):
        with tempfile.TemporaryDirectory() as d:
            ledger=TradeLedger(Path(d)/'ledger.db')
            try:
                stamp=datetime.now(timezone.utc).replace(microsecond=0)
                p=SimpleNamespace(timeframe='M15',timestamp=stamp,name='fixture',signal=side,confidence=80.,entry=100.,stop_loss=99. if side=='BUY' else 101.,take_profit=102. if side=='BUY' else 98.)
                plan=SimpleNamespace(approved=True,reason='fixture',entry=p.entry,stop_loss=p.stop_loss,take_profit=p.take_profit,lots=.01,risk_amount=5.,risk_pct=.5)
                sid=ledger.record_signal('XAUUSD',p,plan,{})
                tid=ledger.open_paper_trade(sid,'XAUUSD',p,plan)
                with ledger.db:
                    ledger.db.execute('UPDATE trades SET opened_utc=? WHERE id=?',((stamp-timedelta(seconds=10)).isoformat(),tid))
                before=list(ledger.db.iterdump())
                quote=self.export(self.tick(bid,ask,time=int(stamp.timestamp())))
                events=TradeChecker(ledger).check_tick(quote,checked_at=stamp+timedelta(seconds=1)) if quote else []
                row=ledger.db.execute('SELECT status,pnl_r FROM trades WHERE id=?',(tid,)).fetchone()
                self.assertEqual(row['status'],expected)
                if expected=='OPEN':
                    self.assertIsNone(row['pnl_r'])
                    self.assertEqual(events,[])
                    self.assertEqual(list(ledger.db.iterdump()),before)
                else:self.assertTrue(events)
            finally:ledger.close()

    def test_complex_native_cannot_close_paper_trade(self):
        self.pipeline(np.complex128(103+2j),103.2)

    def test_array_native_cannot_close_paper_trade(self):
        self.pipeline(np.array(103.),103.2)

    def test_malformed_unused_ask_invalidates_buy_quote(self):
        self.pipeline(103.,np.complex128(103.2+2j))

    def test_valid_buy_target(self):
        self.pipeline(103.,103.2,expected='WIN')

    def test_valid_buy_stop(self):
        self.pipeline(98.,98.2,expected='LOSS')

    def test_valid_sell_target(self):
        self.pipeline(96.8,97.,side='SELL',expected='WIN')

class AlertBoundaryTests(unittest.TestCase):
    def pattern(self,name='fixture'):
        return SimpleNamespace(timeframe='M5',name=name,direction=SimpleNamespace(value='BULLISH'))

    def test_reject_numpy_bool(self):
        with self.assertRaises(ValueError):AlertDeduplicator(np.bool_(True))

    def test_reject_complex(self):
        with self.assertRaises(ValueError):AlertDeduplicator(np.complex128(1+2j))

    def test_reject_array(self):
        with self.assertRaises(ValueError):AlertDeduplicator(np.array(1.))

    def test_reject_temporal(self):
        with self.assertRaises(ValueError):AlertDeduplicator(np.timedelta64(1, 'm'))

    def test_reject_huge_integer(self):
        with self.assertRaises(ValueError):AlertDeduplicator(10**400)

    def test_reject_seconds_overflow(self):
        with self.assertRaises(ValueError):AlertDeduplicator(1e308)

    def test_reject_invalid_signs(self):
        for value in (True,False,0,-1,float('nan'),float('inf')):
            with self.subTest(value=value),self.assertRaises(ValueError):AlertDeduplicator(value)

    def test_configuration_adapters_preserved(self):
        self.assertEqual(AlertDeduplicator().cooldown,900.)
        for value in (1,1.,'1',Decimal(1),Fraction(1),np.float64(1),np.int64(1)):
            with self.subTest(type=type(value).__name__):self.assertEqual(AlertDeduplicator(value).cooldown,60.)

    def test_finite_extremes(self):
        for value in (math.ulp(0.),1e306):
            cooldown=AlertDeduplicator(value).cooldown
            self.assertTrue(math.isfinite(cooldown))
            self.assertGreater(cooldown,0)

    def test_nonconsuming_check_then_registration(self):
        d=AlertDeduplicator(1);p=self.pattern()
        with patch('alerts.time.monotonic',return_value=100.):
            self.assertTrue(d.can_alert(p));self.assertTrue(d.can_alert(p))
            d.register(p);self.assertFalse(d.can_alert(p))

    def test_exact_expiry_and_cleanup(self):
        d=AlertDeduplicator(1);p=self.pattern()
        with patch('alerts.time.monotonic',return_value=100.):d.register(p)
        with patch('alerts.time.monotonic',return_value=159.999):
            self.assertFalse(d.can_alert(p));d.clear_old();self.assertEqual(len(d._seen),1)
        with patch('alerts.time.monotonic',return_value=160.):
            self.assertTrue(d.can_alert(p));d.clear_old();self.assertEqual(d._seen,{})

    def test_atomic_concurrent_consumption(self):
        d=AlertDeduplicator(1);p=self.pattern()
        with patch('alerts.time.monotonic',return_value=100.),ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:d.should_alert(p),range(64)))
        self.assertEqual(sum(results),1)

    def test_separate_keys_and_wall_clock(self):
        d=AlertDeduplicator(1);p=self.pattern()
        with patch('alerts.time.monotonic',return_value=100.),patch('alerts.time.time',side_effect=AssertionError('wall clock used')):
            self.assertTrue(d.should_alert(p));self.assertFalse(d.should_alert(p))
            self.assertTrue(d.should_alert(self.pattern('other')))

class NativeAccountTests(unittest.TestCase):
    def setUp(self):
        self.module,self.sdk=feed_module()
        self.feed=self.module.MT5Feed();self.feed.ensure_connected=lambda:True

    def account(self,**updates):
        return SimpleNamespace(**dict(dict(login=1,server='fixture',company='fixture',currency='USD',balance=100.,equity=100.,margin=0.,margin_free=100.,profit=0.,leverage=100),**updates))

    def reject(self,value):
        for field in ('balance','equity','margin','margin_free','profit'):
            with self.subTest(field=field):
                self.sdk.account_info.return_value=self.account(**{field:value})
                self.assertEqual(self.feed.get_account(),{})

    def test_reject_complex_all_financial_fields(self):
        self.reject(np.complex128(100+2j))

    def test_reject_array_all_financial_fields(self):
        self.reject(np.array(100.))

    def test_reject_bool_all_financial_fields(self):
        self.reject(np.bool_(True))

    def test_reject_text_all_financial_fields(self):
        self.reject('100')

    def test_reject_decimal_all_financial_fields(self):
        self.reject(Decimal(100))

    def test_reject_huge_all_financial_fields(self):
        self.reject(10**400)

    def test_reject_nonfinite_all_financial_fields(self):
        self.reject(float('nan'))

    def test_reject_temporal_all_financial_fields(self):
        self.reject(np.timedelta64(100,'s'))

    def test_native_real_adapters(self):
        for value in (100,100.,np.int64(100),np.float64(100),Fraction(100)):
            self.sdk.account_info.return_value=self.account(balance=value)
            packet=self.feed.get_account()
            self.assertEqual(packet['balance'],100.)
            self.assertEqual(len(packet['account_identity_sha256']),64)

    def test_signed_and_zero_values_preserved(self):
        self.sdk.account_info.return_value=self.account(balance=-100.,equity=0.,profit=-10.,margin_free=-1.)
        packet=self.feed.get_account()
        self.assertEqual((packet['balance'],packet['equity'],packet['profit'],packet['free_margin']),(-100.,0.,-10.,-1.))

    def test_missing_account(self):
        self.sdk.account_info.return_value=None
        self.assertEqual(self.feed.get_account(),{})

    def test_missing_financial_field(self):
        account=self.account();del account.equity
        self.sdk.account_info.return_value=account
        self.assertEqual(self.feed.get_account(),{})
