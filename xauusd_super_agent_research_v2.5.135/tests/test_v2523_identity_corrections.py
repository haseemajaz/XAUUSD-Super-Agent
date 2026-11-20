"""UTC semantic identity and atomic candle revision regressions (local only)."""
import hashlib
import json
import multiprocessing
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd
from audit_log import AuditLogger
from candle_logic import CandleEvaluation, evaluate_candle_logics
from ledger_identity import canonical_signal_id, resolve_signal_id, stamp_text
from trade_ledger import TradeLedger

UTC=timezone.utc
OFF=timezone(timedelta(hours=5))


def pattern(stamp, name='alias', timeframe='M5'):
    return SimpleNamespace(timeframe=timeframe,timestamp=stamp,name=name,signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=102.)


def plan():
    return SimpleNamespace(approved=True,reason='ok',entry=100.,stop_loss=99.,take_profit=102.,lots=.01,risk_amount=4.,risk_pct=.4)


def legacy_id(symbol,p):
    return hashlib.sha256('|'.join(map(str,(symbol,p.timeframe,p.timestamp,p.name,p.signal))).encode()).hexdigest()


def identity_worker(path,stamp,offset,ready,start,results):
    ledger=None
    try:
        ledger=TradeLedger(path);ready.put(True)
        if not start.wait(10):raise RuntimeError('start timeout')
        p=pattern(stamp.astimezone(timezone(timedelta(hours=offset))));rp=plan()
        sid=ledger.record_signal('XAUUSD',p,rp,{})
        result=ledger.admit_paper_trade(sid,'XAUUSD',p,rp)
        results.put((sid,result.trade_id))
    except Exception as exc:results.put(('error',repr(exc)))
    finally:
        if ledger is not None:ledger.close()


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'ledger.db';self.ledger=TradeLedger(self.path);self.addCleanup(self.ledger.close)
        self.stamp=datetime.now(UTC)-timedelta(minutes=5);self.p=pattern(self.stamp);self.rp=plan()
    def record(self,p=None):return self.ledger.record_signal('XAUUSD',p or self.p,self.rp,{})
    def legacy(self,p=None):
        p=p or self.p;sid=self.record(p);old=legacy_id('XAUUSD',p)
        self.ledger.db.execute('UPDATE signals SET signal_id=?,data_time=? WHERE signal_id=?',(old,str(p.timestamp),sid));self.ledger.db.commit()
        return old
    def rows(self):return [dict(x) for x in self.ledger.db.execute('SELECT * FROM signals ORDER BY signal_id')]
    def clone(self,sid,other_id,stamp):
        row=dict(self.ledger.db.execute('SELECT * FROM signals WHERE signal_id=?',(sid,)).fetchone());row['signal_id']=other_id;row['data_time']=stamp
        columns=','.join(row);marks=','.join('?' for _ in row)
        self.ledger.db.execute(f'INSERT INTO signals({columns}) VALUES({marks})',tuple(row.values()));self.ledger.db.commit()

    def test_timezone_alias_makes_same_id(self):
        self.assertEqual(self.ledger.make_signal_id('XAUUSD',self.p),self.ledger.make_signal_id('XAUUSD',pattern(self.stamp.astimezone(OFF))))
    def test_alias_repeated_signal_does_not_open_second_trade(self):
        sid=self.record();first=self.ledger.admit_paper_trade(sid,'XAUUSD',self.p,self.rp)
        p=pattern(self.stamp.astimezone(OFF));second_id=self.record(p);second=self.ledger.admit_paper_trade(second_id,'XAUUSD',p,self.rp)
        self.assertEqual(sid,second_id);self.assertIsNotNone(first.trade_id);self.assertIsNone(second.trade_id)
        self.assertEqual(len(self.ledger.open_trades()),1);self.assertEqual(len(self.rows()),1)
    def test_pending_alias_redecision_uses_same_row(self):
        sid=self.record();self.rp.approved=False
        self.assertEqual(self.record(pattern(self.stamp.astimezone(OFF))),sid)
        self.assertEqual(len(self.rows()),1);self.assertEqual(self.rows()[0]['approved'],0)
    def test_python_and_pandas_timestamps_share_identity(self):
        self.assertEqual(canonical_signal_id('XAUUSD',self.p),canonical_signal_id('XAUUSD',pattern(pd.Timestamp(self.stamp))))
    def test_dst_fold_instants_remain_distinct(self):
        from zoneinfo import ZoneInfo
        zone=ZoneInfo('America/New_York')
        a=pattern(datetime(2026,11,1,1,30,tzinfo=zone,fold=0))
        b=pattern(datetime(2026,11,1,1,30,tzinfo=zone,fold=1))
        self.assertNotEqual(canonical_signal_id('XAUUSD',a),canonical_signal_id('XAUUSD',b))
    def test_microsecond_distinct_signals_remain_distinct(self):
        stamp=self.stamp.replace(microsecond=123456)
        a=self.record(pattern(stamp));b=self.record(pattern(stamp+timedelta(microseconds=1)))
        self.assertNotEqual(a,b);self.assertEqual(len(self.rows()),2)
    def test_symbol_side_name_and_timeframe_are_identity_fields(self):
        original=canonical_signal_id('XAUUSD',self.p)
        for field,value in [('name','other'),('timeframe','M15'),('signal','SELL')]:
            p=pattern(self.stamp);setattr(p,field,value)
            self.assertNotEqual(original,canonical_signal_id('XAUUSD',p))
        self.assertNotEqual(original,canonical_signal_id('OTHER',self.p))
    def test_delimiter_encoding_not_ambiguous(self):
        a=pattern(self.stamp,timeframe='M15');b=pattern(self.stamp,timeframe='M5|M15')
        self.assertEqual(legacy_id('X|M5',a),legacy_id('X',b))
        self.assertNotEqual(canonical_signal_id('X|M5',a),canonical_signal_id('X',b))
    def test_naive_signal_identity_rejected(self):
        with self.assertRaises(ValueError):self.record(pattern(self.stamp.replace(tzinfo=None)))
        self.assertEqual(self.rows(),[])
    def test_submicrosecond_signal_identity_rejected(self):
        stamp=pd.Timestamp(self.stamp).floor('s')+pd.Timedelta(nanoseconds=1)
        with self.assertRaisesRegex(ValueError,'microsecond'):self.record(pattern(stamp))
    def test_empty_identity_fields_rejected(self):
        for field in ('timeframe','name'):
            p=pattern(self.stamp);setattr(p,field,' ')
            with self.subTest(field=field),self.assertRaises(ValueError):self.record(p)
    def test_single_legacy_utc_id_is_preserved(self):
        old=self.legacy();self.assertEqual(self.record(),old)
        self.assertEqual(self.rows()[0]['signal_id'],old)
    def test_single_legacy_offset_id_is_preserved_and_admitted(self):
        old=self.legacy(pattern(self.stamp.astimezone(OFF)));self.assertEqual(self.record(),old)
        self.assertIsNotNone(self.ledger.admit_paper_trade(old,'XAUUSD',self.p,self.rp).trade_id)
    def test_legacy_admitted_outbox_and_trade_foreign_keys_survive_alias(self):
        old=self.legacy(pattern(self.stamp.astimezone(OFF)))
        first=self.ledger.admit_paper_trade(old,'XAUUSD',self.p,self.rp);before=self.rows()
        self.assertEqual(self.record(),old);self.assertEqual(self.rows(),before)
        self.ledger.close_trade(first.trade_id,'WIN',102.,2.,'fixture')
        logger=AuditLogger(self.path.parent/'audit.jsonl');self.ledger.drain_audit_outbox(logger)
        records=AuditLogger.read_verified(logger.path)
        self.assertTrue(all(r.get('signal_id')==old for r in records))
    def test_legacy_duplicate_signals_fail_without_merging(self):
        sid=self.record();self.clone(sid,'a'*64,str(self.stamp.astimezone(OFF)));before=self.rows()
        with self.assertRaisesRegex(ValueError,'Ambiguous'):self.record()
        with self.assertRaisesRegex(ValueError,'Ambiguous'):self.ledger.admit_paper_trade(sid,'XAUUSD',self.p,self.rp)
        self.assertEqual(self.rows(),before);self.assertEqual(len(self.ledger.open_trades()),0)
    def test_corrupt_legacy_time_not_guessed(self):
        sid=self.record();self.ledger.db.execute('UPDATE signals SET data_time=? WHERE signal_id=?',('invalid',sid));self.ledger.db.commit();before=self.rows()
        with self.assertRaises(ValueError):self.record()
        self.assertEqual(self.rows(),before)
    def test_naive_legacy_time_not_assumed_utc(self):
        sid=self.record();self.ledger.db.execute('UPDATE signals SET data_time=? WHERE signal_id=?',(str(self.stamp.replace(tzinfo=None)),sid));self.ledger.db.commit()
        with self.assertRaises(ValueError):self.record()
    def test_new_hash_conflict_does_not_overwrite_other_identity(self):
        other=pattern(self.stamp,name='other');sid=self.record(other);target=canonical_signal_id('XAUUSD',self.p)
        self.ledger.db.execute('UPDATE signals SET signal_id=? WHERE signal_id=?',(target,sid));self.ledger.db.commit();before=self.rows()
        with self.assertRaisesRegex(ValueError,'conflicts'):self.record()
        self.assertEqual(self.rows(),before)
    def test_resolution_requires_owned_transaction(self):
        with self.assertRaises(RuntimeError):resolve_signal_id(self.ledger.db,'XAUUSD',self.p)
    def test_independent_process_aliases_open_exactly_one_trade(self):
        ready=multiprocessing.Queue();results=multiprocessing.Queue();start=multiprocessing.Event()
        processes=[multiprocessing.Process(target=identity_worker,args=(str(self.path),self.stamp,offset,ready,start,results)) for offset in (0,5,-4,5.5)]
        try:
            for process in processes:process.start()
            for _ in processes:ready.get(timeout=10)
            start.set();values=[results.get(timeout=10) for _ in processes]
            for process in processes:process.join(10);self.assertEqual(process.exitcode,0)
            self.assertFalse(any(v[0]=='error' for v in values),values)
            self.assertEqual(len({v[0] for v in values}),1)
            self.assertEqual(sum(v[1] is not None for v in values),1)
            self.assertEqual(len(self.rows()),1);self.assertEqual(len(self.ledger.open_trades()),1)
        finally:
            start.set()
            for process in processes:
                if process.is_alive():process.kill();process.join(5)
            ready.close();results.close()


class CandleCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'ledger.db';self.ledger=TradeLedger(self.path);self.addCleanup(self.ledger.close)
        self.stamp=datetime(2026,1,1,12,tzinfo=UTC);self.close=self.stamp+timedelta(minutes=5)
        self.row={'Open':100.,'High':101.,'Low':99.,'Close':100.,'Volume':10.}
        self.logic=[CandleEvaluation('Doji',True,.55,'old'),CandleEvaluation('Removed',False,0.,'old')]
    def record(self,row=None,logic=None,opened=None,closed=None):
        return self.ledger.record_candle('XAUUSD','M5',opened or self.stamp,closed or self.close,row if row is not None else self.row,logic if logic is not None else self.logic)
    def candle(self,cid):return dict(self.ledger.db.execute('SELECT * FROM candles WHERE id=?',(cid,)).fetchone())
    def evaluations(self,cid):return [dict(x) for x in self.ledger.db.execute('SELECT * FROM candle_logic WHERE candle_id=? ORDER BY logic_name',(cid,))]
    def audit_packets(self):return [json.loads(x[0]) for x in self.ledger.db.execute("SELECT payload_json FROM audit_outbox WHERE event_type='candle_revision'")]

    def test_correction_updates_ohlcv_and_derived_features(self):
        cid=self.record();new={**self.row,'Close':100.8,'Volume':12.}
        self.assertEqual(self.record(new,[CandleEvaluation('Doji',False,.55,'new')]),cid)
        row=self.candle(cid);self.assertEqual(row['close'],100.8);self.assertEqual(row['volume'],12.)
        self.assertAlmostEqual(row['body'],.8);self.assertEqual(row['bullish'],1)
        self.assertEqual(self.evaluations(cid)[0]['matched'],0)
    def test_old_logic_not_in_new_complete_set_is_removed(self):
        cid=self.record();self.record(logic=[self.logic[0]])
        self.assertEqual([x['logic_name'] for x in self.evaluations(cid)],['Doji'])
    def test_empty_complete_logic_set_clears_previous_rows(self):
        cid=self.record();self.record(logic=[]);self.assertEqual(self.evaluations(cid),[])
    def test_equivalent_timezone_candle_reuses_same_row(self):
        cid=self.record();other=self.record(opened=self.stamp.astimezone(OFF),closed=self.close.astimezone(OFF))
        self.assertEqual(cid,other);self.assertEqual(self.ledger.summary()['candles'],1);self.assertEqual(self.audit_packets(),[])
    def test_identical_reordered_evaluations_are_noop(self):
        cid=self.record();before=self.candle(cid);self.record(logic=list(reversed(self.logic)))
        self.assertEqual(self.candle(cid),before);self.assertEqual(self.audit_packets(),[])
    def test_logic_only_correction_is_audited(self):
        cid=self.record();self.record(logic=[CandleEvaluation('Doji',False,.55,'previous-bar correction')])
        packets=self.audit_packets();self.assertEqual(len(packets),1)
        self.assertEqual(packets[0]['before']['close'],packets[0]['after']['close'])
        self.assertNotEqual(packets[0]['logic_before'],packets[0]['logic_after'])
    def test_real_candle_logic_remains_aligned_after_correction(self):
        df=pd.DataFrame([self.row,self.row,self.row],index=pd.date_range(end=self.stamp,periods=3,freq='5min'))
        cid=self.record(logic=evaluate_candle_logics(df));df.loc[df.index[-1],'Close']=100.8
        self.record(row=df.iloc[-1],logic=evaluate_candle_logics(df))
        doji=next(x for x in self.evaluations(cid) if x['logic_name']=='Doji')
        self.assertEqual(doji['matched'],0);self.assertEqual(self.candle(cid)['close'],100.8)
    def test_revision_preserves_before_after_and_durable_audit_receipt(self):
        cid=self.record();self.record({**self.row,'Close':100.8})
        packet=self.audit_packets()[0];self.assertEqual(packet['before']['close'],100.)
        self.assertEqual(packet['after']['close'],100.8);self.assertEqual(packet['candle_id'],cid)
        logger=AuditLogger(self.path.parent/'audit.jsonl');self.assertEqual(self.ledger.drain_audit_outbox(logger),1)
        self.assertEqual(self.ledger.drain_audit_outbox(logger),0)
        self.assertEqual(len(AuditLogger.read_verified(logger.path)),1)
    def test_revision_audit_failure_rolls_back_candle_and_logic(self):
        cid=self.record();before=self.candle(cid);logic=self.evaluations(cid)
        with patch.object(self.ledger,'_enqueue_audit',side_effect=RuntimeError('forced audit failure')):
            with self.assertRaises(RuntimeError):self.record({**self.row,'Close':100.8},[])
        self.assertEqual(self.candle(cid),before);self.assertEqual(self.evaluations(cid),logic)
        self.assertFalse(self.ledger.db.in_transaction)
    def test_duplicate_logic_names_rejected_before_write(self):
        cid=self.record();before=self.candle(cid)
        with self.assertRaisesRegex(ValueError,'unique'):self.record({**self.row,'Close':100.8},[self.logic[0],self.logic[0]])
        self.assertEqual(self.candle(cid),before)
    def test_nonboolean_matched_rejected(self):
        for value in (1,'False',None):
            with self.subTest(value=value),self.assertRaises(ValueError):self.record(logic=[CandleEvaluation('Doji',value,.5,'bad')])
    def test_nonfinite_or_out_of_range_score_rejected(self):
        for value in (float('nan'),float('inf'),-1,2,True,np.bool_(True)):
            with self.subTest(value=value),self.assertRaises(ValueError):self.record(logic=[CandleEvaluation('Doji',True,value,'bad')])
    def test_duplicate_legacy_candles_require_reconciliation(self):
        cid=self.record();row=self.candle(cid);row.pop('id');row['open_time']=str(self.stamp.astimezone(OFF))
        columns=','.join('"'+key+'"' for key in row);marks=','.join('?' for _ in row)
        self.ledger.db.execute(f'INSERT INTO candles({columns}) VALUES({marks})',tuple(row.values()));self.ledger.db.commit()
        with self.assertRaisesRegex(ValueError,'Ambiguous'):self.record({**self.row,'Close':100.8})
        self.assertEqual(self.ledger.summary()['candles'],2);self.assertEqual(self.audit_packets(),[])
    def test_single_legacy_offset_candle_preserves_id_and_foreign_keys(self):
        cid=self.record();self.ledger.db.execute('UPDATE candles SET open_time=?,close_time=? WHERE id=?',(str(self.stamp.astimezone(OFF)),str(self.close.astimezone(OFF)),cid));self.ledger.db.commit()
        self.assertEqual(self.record({**self.row,'Close':100.8}),cid)
        self.assertEqual(self.ledger.summary()['candles'],1);self.assertEqual(len(self.evaluations(cid)),len(self.logic))
    def test_time_metadata_rejects_naive_reversed_and_submicrosecond_values(self):
        cases=[(self.stamp.replace(tzinfo=None),self.close),(self.stamp,self.stamp),(self.close,self.stamp),
               (pd.Timestamp(self.stamp)+pd.Timedelta(nanoseconds=1),self.close)]
        for opened,closed in cases:
            with self.subTest(opened=opened),self.assertRaises(ValueError):self.record(opened=opened,closed=closed)
        self.assertEqual(self.ledger.summary()['candles'],0)
    def test_boolean_ohlc_and_missing_volume_value_rejected(self):
        for changes in ({'Open':True},{'Low':np.bool_(True)},{'Volume':None}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.record(row={**self.row,**changes})
    def test_legacy_naive_candle_not_guessed_as_utc(self):
        cid=self.record();self.ledger.db.execute('UPDATE candles SET open_time=? WHERE id=?',(str(self.stamp.replace(tzinfo=None)),cid));self.ledger.db.commit()
        with self.assertRaises(ValueError):self.record()
    def test_bound_profile_candle_symbol_must_match(self):
        self.ledger.bind_runtime_profile('a'*64,'OTHER')
        with self.assertRaisesRegex(ValueError,'profile'):self.record()
    def test_generator_failure_does_not_partially_modify_candle(self):
        cid=self.record();before=self.candle(cid)
        def broken():
            yield self.logic[0]
            raise RuntimeError('evaluation generator failed')
        with self.assertRaises(RuntimeError):self.record({**self.row,'Close':100.8},broken())
        self.assertEqual(self.candle(cid),before);self.assertEqual(self.audit_packets(),[])
    def test_concurrent_offset_aliases_create_one_candle(self):
        ids=[];errors=[]
        def worker(offset):
            zone=timezone(timedelta(hours=offset))
            try:ids.append(self.record(opened=self.stamp.astimezone(zone),closed=self.close.astimezone(zone)))
            except Exception as exc:errors.append(exc)
        threads=[threading.Thread(target=worker,args=(offset,)) for offset in (0,5,-4,5.5)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(5)
        self.assertFalse(errors);self.assertEqual(len(ids),4);self.assertEqual(len(set(ids)),1)
        self.assertEqual(self.ledger.summary()['candles'],1);self.assertEqual(self.audit_packets(),[])


if __name__=='__main__':unittest.main()
