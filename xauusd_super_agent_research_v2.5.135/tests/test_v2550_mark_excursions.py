"""Executable mark floors for monitoring and closure; synthetic SQLite only."""
from datetime import timedelta
import unittest
import json
from unittest.mock import patch
import test_v2549_close_outcomes as fixtures
from test_v2545_transaction_quarantine import FaultConnection

class ExcursionFloorTests(unittest.TestCase):
    setUp=fixtures.CloseOutcomeTests.setUp
    raw=fixtures.CloseOutcomeTests.raw
    change=fixtures.CloseOutcomeTests.change
    snapshot=fixtures.CloseOutcomeTests.snapshot
    close=fixtures.CloseOutcomeTests.close
    sell=fixtures.CloseOutcomeTests.sell
    def peaks(self):return self.raw('SELECT mfe_r,mae_r FROM trades')[0]
    def monitor(self,price=102.,mfe=0.,mae=0.,managed=False,**kw):
        kw.setdefault('observed_at',self.base)
        method=self.ledger.record_management_check if managed else self.ledger.update_check
        return method(self.tid,price,mfe,mae,'MONITOR',**kw)
    def packet(self):return json.loads(self.raw("SELECT payload_json FROM audit_outbox WHERE event_type='paper_trade_closed'")[0][0])
    def test_buy_win_exit_sets_mfe_floor(self):
        self.assertTrue(self.close());self.assertEqual(self.peaks(),(4.,0.));self.assertEqual(self.packet()['mfe_r'],4.)
    def test_buy_gap_loss_sets_mae_floor(self):
        self.assertTrue(self.close('LOSS',97.,-3.));self.assertEqual(self.peaks(),(0.,3.))
    def test_sell_win_exit_sets_mfe_floor(self):
        self.sell();self.assertTrue(self.close('WIN',96.,4.));self.assertEqual(self.peaks(),(4.,0.))
    def test_sell_gap_loss_sets_mae_floor(self):
        self.sell();self.assertTrue(self.close('LOSS',103.,-3.));self.assertEqual(self.peaks(),(0.,3.))
    def test_positive_expired_mark_sets_floor_without_resolving(self):
        self.close('EXPIRED',102.,2.);self.assertEqual(self.peaks(),(2.,0.));self.assertEqual(self.packet()['status'],'EXPIRED')
    def test_negative_expired_mark_sets_adverse_floor(self):
        self.close('EXPIRED',98.,-2.);self.assertEqual(self.peaks(),(0.,2.))
    def test_expired_flat_mark_preserves_history(self):
        self.change(mfe_r=3.,mae_r=2.);self.close('EXPIRED',100.,0.);self.assertEqual(self.peaks(),(3.,2.))
    def test_underspecified_supplied_final_peaks_cannot_hide_exit(self):
        self.close(mfe_r=.1,mae_r=.2);self.assertEqual(self.peaks(),(4.,.2))
    def test_larger_history_and_supplied_peaks_preserved(self):
        self.change(mfe_r=8.,mae_r=3.);self.close(mfe_r=5.,mae_r=4.);self.assertEqual(self.peaks(),(8.,4.))
    def test_legacy_null_close_peaks_include_exit_not_fake_zero(self):
        self.change(mfe_r=None,mae_r=None);self.close();self.assertEqual(self.peaks(),(4.,0.))
    def test_manual_partial_loss_sets_floor(self):
        self.close('LOSS',99.5,-.5);self.assertEqual(self.peaks(),(0.,.5))
    def test_subcent_floor_uses_actual_mark_not_supplied_pnl(self):
        self.change(entry=100.000123,stop_loss=99.999983,take_profit=100.000543)
        price=100.0004;r=(price-100.000123)/(100.000123-99.999983)
        self.close(price=price,pnl=r*(1.+1e-12));self.assertEqual(self.peaks(),(r,0.))
    def test_error_sentinel_does_not_invent_hundred_r_excursion(self):
        self.close('ERROR',0.,0.);self.assertEqual(self.peaks(),(0.,0.))
    def test_error_corrupt_peak_still_retained_and_null_in_audit(self):
        self.change(mfe_r='1_0');self.close('ERROR',100.,0.);self.assertEqual(self.peaks(),('1_0',0.));self.assertIsNone(self.packet()['mfe_r'])
    def test_monitor_buy_favorable_floor_reaches_checks(self):
        self.monitor();self.assertEqual(self.peaks(),(2.,0.));self.assertEqual(self.raw('SELECT mfe_r,mae_r FROM trade_checks')[0],(2.,0.))
    def test_monitor_buy_adverse_floor(self):
        self.monitor(98.);self.assertEqual(self.peaks(),(0.,2.))
    def test_monitor_sell_favorable_floor(self):
        self.sell();self.monitor(98.);self.assertEqual(self.peaks(),(2.,0.))
    def test_monitor_sell_adverse_floor(self):
        self.sell();self.monitor(102.);self.assertEqual(self.peaks(),(0.,2.))
    def test_management_milestones_use_mark_floor(self):
        ack=self.monitor(managed=True);self.assertTrue(ack.updated);self.assertEqual(ack.event_types,('BREAKEVEN_ELIGIBLE','PARTIAL_2R_ELIGIBLE'));self.assertEqual(self.raw('SELECT COUNT(*) FROM trade_events')[0][0],2)
    def test_legacy_monitor_does_not_implicitly_emit_milestones(self):
        self.assertIs(self.monitor(),True);self.assertEqual(self.raw('SELECT COUNT(*) FROM trade_events')[0][0],0)
    def test_monitor_legacy_null_defaults_merge_with_mark(self):
        self.change(mfe_r=None,mae_r=None);self.monitor();self.assertEqual(self.peaks(),(2.,0.))
    def test_roundoff_equivalent_history_does_not_churn_peaks(self):
        self.monitor(102.2,2.2,0.);self.assertEqual(self.peaks(),(2.2,0.))
    def test_monitor_invalid_geometry_is_atomic_rejection(self):
        self.change(stop_loss=101.);before=self.snapshot()
        with self.assertRaises(ValueError):self.monitor()
        self.assertEqual(self.snapshot(),before);self.assertEqual(self.raw('SELECT COUNT(*) FROM trade_checks')[0][0],0)
    def test_monitor_before_opening_is_atomic_rejection(self):
        self.change(opened_utc=(self.base+timedelta(seconds=1)).isoformat());before=self.snapshot()
        with self.assertRaises(ValueError):self.monitor()
        self.assertEqual(self.snapshot(),before)
    def test_monitor_gross_mark_overflow_rejected(self):
        self.change(entry=1e-300,stop_loss=5e-301,take_profit=2e-300)
        with self.assertRaises(ValueError):self.monitor(1e308)
        self.assertEqual(self.peaks(),(0.,0.))
    def test_tiny_positive_mark_not_discarded_by_absolute_tolerance(self):
        price=100.00000000000001;self.monitor(price);self.assertEqual(self.peaks(),(price-100.,0.))
    def test_stale_monitor_noop_precedes_corrupt_geometry_checks(self):
        self.monitor();self.change(entry='bad');before=self.snapshot()
        self.assertFalse(self.monitor(observed_at=self.base-timedelta(seconds=1)));self.assertEqual(self.snapshot(),before)
    def test_closed_trade_does_not_receive_new_mark_floor(self):
        self.close('ERROR',0.,0.);before=self.snapshot();self.assertFalse(self.monitor());self.assertEqual(self.snapshot(),before)
    def test_close_outbox_failure_rolls_back_inferred_floor(self):
        before=self.snapshot()
        with patch.object(self.ledger,'_enqueue_audit',side_effect=OSError('outbox')):
            with self.assertRaises(OSError):self.close()
        self.assertEqual(self.snapshot(),before);self.assertTrue(self.close());self.assertEqual(self.peaks(),(4.,0.))
    def test_monitor_watermark_failure_rolls_back_floor_for_replay(self):
        before=self.snapshot()
        with patch.object(self.ledger,'_store_quote_watermark',side_effect=OSError('watermark')):
            with self.assertRaises(OSError):self.monitor(managed=True)
        self.assertEqual(self.snapshot(),before);self.assertEqual(self.raw('SELECT COUNT(*) FROM trade_checks')[0][0],0)
        self.assertTrue(self.monitor(managed=True).updated);self.assertEqual(self.peaks(),(2.,0.))
    def test_late_close_commit_persists_floor_but_quarantines(self):
        fault=FaultConnection(self.ledger.db);self.ledger.db=fault;fault.commit_mode='after'
        with self.assertRaises(OSError):self.close()
        self.assertIsNotNone(self.ledger.unavailable_reason);self.assertEqual(self.peaks(),(4.,0.));self.assertEqual(self.packet()['mfe_r'],4.)
    def test_late_monitor_commit_persists_floor_check_and_events_together(self):
        fault=FaultConnection(self.ledger.db);self.ledger.db=fault;fault.commit_mode='after'
        with self.assertRaises(OSError):self.monitor(managed=True)
        self.assertIsNotNone(self.ledger.unavailable_reason);self.assertEqual(self.peaks(),(2.,0.));self.assertEqual(self.raw('SELECT COUNT(*) FROM trade_events')[0][0],2)

if __name__=='__main__':unittest.main()
