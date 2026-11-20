"""Corrupt final-excursion handling; temporary SQLite evidence, no real orders."""
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from trade_ledger import TradeLedger
from trade_checker import TradeChecker
from audit_log import AuditLogger
from test_v2545_transaction_quarantine import FaultConnection


class CloseExcursionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.path=self.root/'ledger.db';self.ledger=TradeLedger(self.path);self.addCleanup(self.ledger.close)
        p=SimpleNamespace(timeframe='M5',timestamp=datetime.now(timezone.utc),name='fixture',signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=104.)
        plan=SimpleNamespace(approved=True,reason='ok',entry=100.,stop_loss=99.,take_profit=104.,lots=.01,risk_amount=5.,risk_pct=.5)
        sid=self.ledger.record_signal('XAUUSD',p,plan,{});self.tid=self.ledger.open_paper_trade(sid,'XAUUSD',p,plan)
        self.base=datetime.now(timezone.utc)

    def raw(self,sql,args=()):
        with closing(sqlite3.connect(self.path)) as conn,conn:return conn.execute(sql,args).fetchall()
    def corrupt(self,mfe=float('inf'),mae=.2):self.raw('UPDATE trades SET mfe_r=?,mae_r=? WHERE id=?',(mfe,mae,self.tid))
    def row(self):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory=sqlite3.Row;return dict(conn.execute('SELECT * FROM trades WHERE id=?',(self.tid,)).fetchone())
    def close(self,status='ERROR',price=100.,pnl=0.,**kwargs):
        return self.ledger.close_trade(self.tid,status,price,pnl,'fixture closure',observed_at=self.base,**kwargs)
    def packet(self):
        return json.loads(self.raw("SELECT payload_json FROM audit_outbox WHERE event_type='paper_trade_closed'")[0][0])
    def close_count(self):return self.raw("SELECT COUNT(*) FROM audit_outbox WHERE event_type='paper_trade_closed'")[0][0]
    def check(self,price=100.,seconds=0):
        tick={'bid':price,'ask':price+.2,'time':self.base+timedelta(seconds=seconds),'symbol':'XAUUSD'}
        return TradeChecker(self.ledger).check_tick(tick,checked_at=tick['time'])
    def assert_invalid_packet(self,fields):
        packet=self.packet();self.assertEqual(packet['status'],'ERROR');self.assertEqual(packet['pnl_r'],0.)
        self.assertEqual(packet['excursion_integrity'],'INVALID_STORED');self.assertEqual(packet['invalid_excursion_fields'],fields)
        for field in fields:self.assertIsNone(packet[field])
        json.dumps(packet,allow_nan=False)

    def test_infinite_peak_cannot_close_as_win(self):
        self.corrupt();before=self.row()
        with self.assertRaises(ValueError):self.close('WIN',104.,4.)
        self.assertEqual(self.row(),before);self.assertEqual(self.close_count(),0)

    def test_text_peak_cannot_close_as_loss(self):
        self.corrupt('1_0');before=self.row()
        with self.assertRaises(ValueError):self.close('LOSS',98.,-2.)
        self.assertEqual(self.row(),before);self.assertEqual(self.close_count(),0)

    def test_negative_peak_cannot_close_as_expired(self):
        self.corrupt(-1.);before=self.row()
        with self.assertRaises(ValueError):self.close('EXPIRED',100.5,.5)
        self.assertEqual(self.row(),before);self.assertEqual(self.close_count(),0)

    def test_error_close_preserves_infinity_but_serializes_unknown_peak(self):
        self.corrupt();self.assertTrue(self.close());row=self.row()
        self.assertEqual(row['status'],'ERROR');self.assertEqual(row['mfe_r'],float('inf'))
        self.assert_invalid_packet(['mfe_r']);self.assertEqual(self.packet()['mae_r'],.2)

    def test_error_close_preserves_negative_peak_not_fake_zero(self):
        self.corrupt(-1.);self.assertTrue(self.close());self.assertEqual(self.row()['mfe_r'],-1.)
        self.assert_invalid_packet(['mfe_r'])

    def test_error_close_preserves_parseable_text_as_source_evidence(self):
        self.corrupt('1_0');self.assertTrue(self.close());self.assertEqual(self.row()['mfe_r'],'1_0')
        self.assert_invalid_packet(['mfe_r']);self.assertEqual(self.packet()['source_excursion_types']['mfe_r'],'str')

    def test_error_close_preserves_nan_text_as_source_evidence(self):
        self.corrupt('nan');self.assertTrue(self.close());self.assertEqual(self.row()['mfe_r'],'nan')
        self.assert_invalid_packet(['mfe_r'])

    def test_error_close_preserves_blob_without_copying_binary_to_audit(self):
        self.corrupt(b'fixture bytes');self.assertTrue(self.close());self.assertEqual(self.row()['mfe_r'],b'fixture bytes')
        self.assert_invalid_packet(['mfe_r']);self.assertEqual(self.packet()['source_excursion_types']['mfe_r'],'bytes')

    def test_two_invalid_peaks_are_marked_unknown_separately(self):
        self.corrupt(float('inf'),'1_0');self.assertTrue(self.close());self.assert_invalid_packet(['mfe_r','mae_r'])
        self.assertEqual(self.row()['mae_r'],'1_0')

    def test_incoming_valid_peak_does_not_repair_corrupt_history(self):
        self.corrupt('1_0');self.assertTrue(self.close(mfe_r=20.,mae_r=.5))
        self.assertEqual(self.row()['mfe_r'],'1_0');self.assertEqual(self.row()['mae_r'],.5)
        self.assert_invalid_packet(['mfe_r'])

    def test_valid_peaks_still_merge_on_normal_close(self):
        self.corrupt(2.2,.4);self.assertTrue(self.close('WIN',104.,4.,mfe_r=4.,mae_r=.1))
        self.assertEqual((self.row()['mfe_r'],self.row()['mae_r']),(4.,.4))
        self.assertEqual((self.packet()['mfe_r'],self.packet()['mae_r']),(4.,.4))
        self.assertNotIn('invalid_excursion_fields',self.packet())

    def test_legacy_null_peaks_start_at_zero_but_include_valid_exit(self):
        self.corrupt(None,None);self.assertTrue(self.close('WIN',104.,4.))
        self.assertEqual((self.row()['mfe_r'],self.row()['mae_r']),(4.,0.));self.assertEqual(self.packet()['mfe_r'],4.)

    def test_nonfinite_incoming_peak_is_rejected_even_for_error_close(self):
        before=self.row()
        with self.assertRaises(ValueError):self.close(mfe_r=float('inf'))
        self.assertEqual(self.row(),before);self.assertEqual(self.close_count(),0)

    def test_outbox_failure_rolls_back_closure_and_watermark(self):
        self.corrupt();before=self.row()
        with patch.object(self.ledger,'_enqueue_audit',side_effect=OSError('outbox unavailable')):
            with self.assertRaises(OSError):self.close()
        self.assertEqual(self.row(),before);self.assertEqual(self.raw('SELECT COUNT(*) FROM trade_quote_watermarks'),[(0,)])
        self.assertEqual(self.close_count(),0);self.assertIsNone(self.ledger.unavailable_reason)

    def test_error_close_can_replay_after_verified_outbox_rollback(self):
        self.corrupt()
        with patch.object(self.ledger,'_enqueue_audit',side_effect=OSError('outbox')):
            with self.assertRaises(OSError):self.close()
        self.assertTrue(self.close());self.assert_invalid_packet(['mfe_r']);self.assertEqual(self.close_count(),1)

    def test_early_commit_failure_preserves_open_corrupt_row(self):
        self.corrupt();fault=FaultConnection(self.ledger.db);fault.commit_mode='before';self.ledger.db=fault
        with self.assertRaises(OSError):self.close()
        self.assertEqual(self.row()['status'],'OPEN');self.assertEqual(self.row()['mfe_r'],float('inf'))
        self.assertEqual(self.close_count(),0);self.assertIsNotNone(self.ledger.unavailable_reason)

    def test_late_commit_error_can_persist_sanitized_error_packet(self):
        self.corrupt();fault=FaultConnection(self.ledger.db);fault.commit_mode='after';self.ledger.db=fault
        with self.assertRaises(OSError):self.close()
        self.assertEqual(self.row()['status'],'ERROR');self.assert_invalid_packet(['mfe_r'])
        self.assertIsNotNone(self.ledger.unavailable_reason)

    def test_checker_reports_infinite_peak_as_confirmed_error(self):
        self.corrupt();self.assertEqual(self.check(),[(self.tid,'ERROR')]);self.assert_invalid_packet(['mfe_r'])
        self.assertEqual(self.row()['mfe_r'],float('inf'))

    def test_checker_rejects_python_parseable_text_peak_as_corrupt(self):
        self.corrupt('1_0');self.assertEqual(self.check(),[(self.tid,'ERROR')]);self.assert_invalid_packet(['mfe_r'])

    def test_checker_can_error_close_invalid_side_and_corrupt_peak(self):
        self.corrupt();self.raw("UPDATE trades SET side='NEUTRAL' WHERE id=?",(self.tid,))
        self.assertEqual(self.check(),[(self.tid,'ERROR')]);self.assert_invalid_packet(['mfe_r'])

    def test_stale_error_quote_does_not_bypass_watermark(self):
        self.ledger.update_check(self.tid,101.,1.,0.,'MONITOR',observed_at=self.base+timedelta(seconds=1));self.corrupt()
        self.assertEqual(self.check(),[]);self.assertEqual(self.row()['status'],'OPEN');self.assertEqual(self.close_count(),0)

    def test_conflicting_error_quote_still_refused(self):
        self.ledger.update_check(self.tid,101.,1.,0.,'MONITOR',observed_at=self.base);self.corrupt()
        with self.assertRaises(ValueError):self.close(price=100.)
        self.assertEqual(self.row()['status'],'OPEN');self.assertEqual(self.close_count(),0)

    def test_closed_error_row_is_not_closed_or_reported_twice(self):
        self.corrupt();self.assertEqual(self.check(),[(self.tid,'ERROR')]);self.assertEqual(self.check(seconds=1),[])
        self.assertFalse(self.close());self.assertEqual(self.close_count(),1)

    def test_invalid_error_packet_drains_to_strict_hash_chained_audit(self):
        self.corrupt();self.assertTrue(self.close());logger=AuditLogger(self.root/'audit.jsonl')
        self.ledger.drain_audit_outbox(logger)
        packets=AuditLogger.read_verified(logger.path);closed=[p for p in packets if p['event_type']=='paper_trade_closed']
        self.assertEqual(len(closed),1);self.assertIsNone(closed[0]['mfe_r']);self.assertEqual(closed[0]['excursion_integrity'],'INVALID_STORED')
        self.assertTrue(AuditLogger.verify(logger.path)['valid'])
