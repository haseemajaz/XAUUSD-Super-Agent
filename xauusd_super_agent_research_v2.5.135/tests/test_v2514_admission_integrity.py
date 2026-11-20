import json
import multiprocessing
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from audit_log import AuditLogger
from demo_report import load_jsonl
from news_gate import NewsGate
from news_gate import NewsEvent
from portfolio_risk import PortfolioRiskConfig, PortfolioRiskGuard
from trade_ledger import TradeLedger

UTC=timezone.utc
NOW=datetime(2026,10,7,20,tzinfo=UTC)


def pattern(name='atomic'):
    return SimpleNamespace(timeframe='M15',timestamp=NOW,name=name,signal='BUY',
        confidence=80.,entry=100.,stop_loss=99.,take_profit=102.)


def plan(risk=.6):
    return SimpleNamespace(approved=True,reason='approved',entry=100.,stop_loss=99.,
        take_profit=102.,lots=.01,risk_amount=6.,risk_pct=risk)


def admission_worker(path,number,ready,start,results):
    ledger=TradeLedger(path)
    try:
        p=pattern(str(number));rp=plan()
        sid=ledger.record_signal('XAUUSD',p,rp,{'portfolio_risk':{'allowed':True}})
        ready.put(number)
        if not start.wait(10):raise RuntimeError('start timeout')
        results.put(ledger.open_paper_trade(sid,'XAUUSD',p,rp))
    except Exception as exc:
        results.put(('error',repr(exc)))
    finally:
        ledger.close()


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.ledger=TradeLedger(Path(self.tmp.name)/'ledger.db');self.addCleanup(self.ledger.close)
        self.p=pattern();self.rp=plan()
        self.sid=self.ledger.record_signal('XAUUSD',self.p,self.rp,{'portfolio_risk':{'allowed':True}})

    def test_stale_approval_cannot_overfill_open_risk(self):
        p2=pattern('second');rp=plan()
        sid2=self.ledger.record_signal('XAUUSD',p2,rp,{'portfolio_risk':{'allowed':True}})
        guard=PortfolioRiskGuard(self.ledger)
        self.assertTrue(guard.evaluate(self.rp).allowed)
        self.assertTrue(guard.evaluate(rp).allowed)
        self.assertIsNotNone(self.ledger.open_paper_trade(self.sid,'XAUUSD',self.p,self.rp))
        self.assertIsNone(self.ledger.open_paper_trade(sid2,'XAUUSD',p2,rp))
        self.assertAlmostEqual(sum(row['risk_pct'] for row in self.ledger.open_trades()),.6)

    def test_changed_sizing_cannot_reuse_approval(self):
        self.rp.lots=.5
        with self.assertRaises(ValueError):
            self.ledger.open_paper_trade(self.sid,'XAUUSD',self.p,self.rp)
        self.assertEqual(len(self.ledger.open_trades()),0)

    def test_changed_levels_cannot_reuse_approval(self):
        self.rp.take_profit=105.
        with self.assertRaises(ValueError):
            self.ledger.open_paper_trade(self.sid,'XAUUSD',self.p,self.rp)

    def test_zero_risk_trade_rejected(self):
        self.rp.risk_pct=0
        with self.assertRaises(ValueError):
            self.ledger.open_paper_trade(self.sid,'XAUUSD',self.p,self.rp)

    def test_reserved_plan_context_cannot_be_supplied(self):
        with self.assertRaises(ValueError):
            self.ledger.record_signal('XAUUSD',self.p,self.rp,{'ledger_plan':{'lots':.5}})

    def test_legacy_pending_signal_without_plan_snapshot_blocks(self):
        context=json.loads(self.ledger.db.execute('SELECT context_json FROM signals WHERE signal_id=?',(self.sid,)).fetchone()[0])
        context.pop('ledger_plan',None)
        self.ledger.db.execute('UPDATE signals SET context_json=? WHERE signal_id=?',(json.dumps(context),self.sid));self.ledger.db.commit()
        self.assertIsNone(self.ledger.open_paper_trade(self.sid,'XAUUSD',self.p,self.rp))

    def test_cross_process_admission_respects_risk_limit(self):
        ready=multiprocessing.Queue();start=multiprocessing.Event();results=multiprocessing.Queue()
        processes=[multiprocessing.Process(target=admission_worker,
            args=(str(self.ledger.path),i,ready,start,results)) for i in range(2)]
        try:
            for proc in processes:proc.start()
            for _ in processes:ready.get(timeout=10)
            start.set()
            values=[results.get(timeout=10) for _ in processes]
            for proc in processes:proc.join(10);self.assertEqual(proc.exitcode,0)
            self.assertEqual(sum(isinstance(v,int) for v in values),1,values)
            self.assertEqual(sum(v is None for v in values),1,values)
            self.assertLessEqual(sum(row['risk_pct'] for row in self.ledger.open_trades()),1.)
        finally:
            for proc in processes:
                if proc.is_alive():proc.kill();proc.join(5)
            ready.close();results.close()

    def test_custom_guard_is_applied_at_open(self):
        guard=PortfolioRiskGuard(self.ledger,PortfolioRiskConfig(max_open_risk_pct=.5))
        self.assertIsNone(self.ledger.open_paper_trade(self.sid,'XAUUSD',self.p,self.rp,portfolio_guard=guard))

    def test_foreign_guard_rejected(self):
        other=TradeLedger(Path(self.tmp.name)/'other.db')
        try:
            with self.assertRaises(ValueError):
                self.ledger.open_paper_trade(self.sid,'XAUUSD',self.p,self.rp,portfolio_guard=PortfolioRiskGuard(other))
        finally:other.close()


class PortfolioTimestampTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.ledger=TradeLedger(Path(self.tmp.name)/'ledger.db');self.addCleanup(self.ledger.close)

    def add_trade(self,key,opened,closed,risk=.5,pnl=1.,status='WIN'):
        self.ledger.db.execute('INSERT INTO signals(signal_id,created_utc) VALUES (?,?)',(key,NOW.isoformat()))
        self.ledger.db.execute('''INSERT INTO trades
            (signal_id,status,side,symbol,opened_utc,closed_utc,risk_pct,pnl_r,session)
            VALUES (?,?,?,?,?,?,?,?,?)''',(key,status,'BUY','XAUUSD',opened,closed,risk,pnl,'NEW_YORK'))
        self.ledger.db.commit()

    def test_weekly_boundary_uses_instant_not_offset_text(self):
        self.add_trade('prior-week','2026-10-04T12:00:00Z','2026-10-05T00:30:00+05:00',pnl=-10.,status='LOSS')
        result=PortfolioRiskGuard(self.ledger).evaluate(plan(),NOW)
        self.assertTrue(result.allowed,result.reason)
        self.assertEqual(result.weekly_pnl_pct,0)

    def test_session_count_uses_utc_day(self):
        self.add_trade('same-session','2026-10-08T00:10:00+05:00','2026-10-07T19:30:00Z')
        result=PortfolioRiskGuard(self.ledger,PortfolioRiskConfig(max_trades_per_session=1)).evaluate(plan(),NOW)
        self.assertFalse(result.allowed)
        self.assertEqual(result.session_trades,1)

    def test_future_closed_profit_cannot_offset_losses(self):
        self.add_trade('loss','2026-10-07T10:00:00Z','2026-10-07T12:00:00Z',pnl=-10.,status='LOSS')
        self.add_trade('future','2026-10-07T10:00:00Z','2026-10-08T12:00:00Z',pnl=20.)
        result=PortfolioRiskGuard(self.ledger,PortfolioRiskConfig(max_trades_per_session=100)).evaluate(plan(),NOW)
        self.assertFalse(result.allowed)

    def test_zero_legacy_open_risk_fails_closed(self):
        self.add_trade('zero',NOW.isoformat(),None,risk=0,pnl=None,status='OPEN')
        self.assertFalse(PortfolioRiskGuard(self.ledger).evaluate(plan(),NOW).allowed)

    def test_float_config_is_normalized_before_comparison(self):
        guard=PortfolioRiskGuard(self.ledger,PortfolioRiskConfig(max_open_risk_pct='1.0',max_weekly_loss_pct='4.0',loss_cooldown_hours='2.0'))
        self.assertTrue(guard.evaluate(plan(),NOW).allowed)


class EvidenceBoundaryTests(unittest.TestCase):
    def test_report_never_returns_unverified_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'audit.jsonl';logger=AuditLogger(path);logger.write('event',{'value':1})
            text=path.read_text().replace('"value": 1','"value": 2');path.write_text(text)
            rows,errors=load_jsonl(path)
            self.assertTrue(errors)
            self.assertEqual(rows,[])

    def test_duplicate_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'audit.jsonl';logger=AuditLogger(path);logger.write('event',{'value':1})
            path.write_text(path.read_text().replace('"value": 1','"value": 999, "value": 1'))
            with self.assertRaises(ValueError):AuditLogger.verify(path)

    def test_verified_snapshot_is_one_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'audit.jsonl';logger=AuditLogger(path);logger.write('event',{'value':1})
            records=AuditLogger.read_verified(path)
            self.assertEqual(records[0]['value'],1)
            self.assertIn('event_hash',records[0])


class CalendarCoverageTests(unittest.TestCase):
    def test_permissive_stale_source_still_blocks_known_event(self):
        metadata=self.metadata(created=(NOW-timedelta(days=2)).isoformat())
        gate=NewsGate([NewsEvent(NOW,'USD','HIGH','CPI')],coverage_metadata=metadata)
        decision=gate.evaluate(NOW)
        self.assertTrue(decision.blocked)
        self.assertFalse(decision.source_available)

    def calendar(self,folder,metadata):
        path=Path(folder)/'calendar.csv';path.write_text('time_utc,currency,impact,title\n')
        if metadata is not None:
            import hashlib
            metadata['csv_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
            path.with_suffix('.metadata.json').write_text(json.dumps(metadata))
        return path

    def metadata(self,created=None,start=None,end=None):
        return {'created_utc':created or NOW.isoformat(),
            'coverage_start_utc':start or (NOW-timedelta(hours=1)).isoformat(),
            'coverage_end_utc':end or (NOW+timedelta(hours=1)).isoformat()}

    def test_required_coverage_missing_blocks_empty_calendar(self):
        with tempfile.TemporaryDirectory() as folder:
            decision=NewsGate.from_csv(self.calendar(folder,None),require_coverage=True).evaluate(NOW)
            self.assertTrue(decision.blocked)
            self.assertFalse(decision.source_available)

    def test_verified_empty_calendar_can_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            decision=NewsGate.from_csv(self.calendar(folder,self.metadata()),require_coverage=True).evaluate(NOW)
            self.assertFalse(decision.blocked)
            self.assertTrue(decision.source_available)

    def test_stale_metadata_blocks(self):
        with tempfile.TemporaryDirectory() as folder:
            metadata=self.metadata(created=(NOW-timedelta(days=2)).isoformat())
            decision=NewsGate.from_csv(self.calendar(folder,metadata),require_coverage=True,max_source_age_hours=24).evaluate(NOW)
            self.assertTrue(decision.blocked)

    def test_coverage_must_cover_entire_event_window(self):
        with tempfile.TemporaryDirectory() as folder:
            metadata=self.metadata(end=(NOW+timedelta(minutes=10)).isoformat())
            decision=NewsGate.from_csv(self.calendar(folder,metadata),require_coverage=True).evaluate(NOW)
            self.assertTrue(decision.blocked)

    def test_future_metadata_blocks(self):
        with tempfile.TemporaryDirectory() as folder:
            metadata=self.metadata(created=(NOW+timedelta(hours=1)).isoformat())
            self.assertTrue(NewsGate.from_csv(self.calendar(folder,metadata),require_coverage=True).evaluate(NOW).blocked)

    def test_naive_metadata_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                NewsGate.from_csv(self.calendar(folder,self.metadata(created='2026-10-07T20:00:00')),require_coverage=True)



class FinalEvidenceTests(unittest.TestCase):
    def report_for(self,approved,context):
        from demo_report import build_report
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'audit.jsonl';logger=AuditLogger(path)
            logger.write('signal_decision',{'trade_plan':{'approved':approved},'filter_context':context})
            head=AuditLogger.verify(path)['last_hash']
            outcomes=Path(folder)/'outcomes.csv';outcomes.write_text(f'event_hash,pnl_r\n{head},1\n')
            return build_report(path,outcomes,min_outcomes=1)

    def test_text_false_is_not_approval(self):
        report=self.report_for('False',{})
        self.assertEqual(report['approved'],0)
        self.assertEqual(report['completed_outcomes'],0)
        self.assertTrue(report['data_errors'])

    def test_portfolio_block_is_not_approval(self):
        report=self.report_for(True,{'portfolio_risk':{'allowed':False}})
        self.assertEqual(report['approved'],0)
        self.assertEqual(report['blocked'],1)
        self.assertEqual(report['completed_outcomes'],0)

    def test_final_admission_denial_is_not_approval(self):
        report=self.report_for(True,{'portfolio_risk':{'allowed':True},'paper_admission':{'admitted':False}})
        self.assertEqual(report['approved'],0)
        self.assertEqual(report['completed_outcomes'],0)

    def test_trusted_head_detects_tail_deletion(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'audit.jsonl';logger=AuditLogger(path)
            logger.write('first',{});logger.write('second',{})
            head=AuditLogger.verify(path)['last_hash']
            path.write_text(path.read_text().splitlines()[0]+'\n')
            with self.assertRaises(ValueError):AuditLogger.read_verified(path,expected_head=head)

    def test_verified_reader_waits_for_partial_writer(self):
        import threading
        from audit_log import _cross_process_lock
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'audit.jsonl';logger=AuditLogger(path)
            logger.write('first',{});logger.write('second',{})
            first,second=path.read_text().splitlines(keepends=True)
            path.write_text(first)
            partial=threading.Event();finish=threading.Event();done=threading.Event();results=[]
            def writer():
                with _cross_process_lock(path),path.open('a') as handle:
                    middle=len(second)//2;handle.write(second[:middle]);handle.flush();partial.set()
                    if not finish.wait(5):raise RuntimeError('writer finish timeout')
                    handle.write(second[middle:]);handle.flush()
            def reader():
                try:results.append(AuditLogger.read_verified(path))
                except Exception as exc:results.append(exc)
                finally:done.set()
            w=threading.Thread(target=writer);r=threading.Thread(target=reader)
            w.start()
            try:
                self.assertTrue(partial.wait(5));r.start()
                self.assertFalse(done.wait(.1))
                finish.set();w.join(5);r.join(5)
                self.assertTrue(done.is_set());self.assertIsInstance(results[0],list)
                self.assertEqual(len(results[0]),2)
            finally:
                finish.set();w.join(5)
                if r.ident is not None:r.join(5)

    def test_mismatched_calendar_metadata_rejected(self):
        import hashlib
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'calendar.csv';path.write_text('time_utc,currency,impact,title\n')
            metadata={'created_utc':NOW.isoformat(),'coverage_start_utc':(NOW-timedelta(hours=1)).isoformat(),
                'coverage_end_utc':(NOW+timedelta(hours=1)).isoformat(),'csv_sha256':hashlib.sha256(b'old').hexdigest()}
            path.with_suffix('.metadata.json').write_text(json.dumps(metadata))
            with self.assertRaises(ValueError):NewsGate.from_csv(path,require_coverage=True)

    def test_admission_error_rolls_back_and_connection_remains_usable(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                guard=PortfolioRiskGuard(ledger)
                with patch.object(guard,'_evaluate',side_effect=RuntimeError('forced failure')):
                    with self.assertRaises(RuntimeError):
                        ledger.open_paper_trade(sid,'XAUUSD',p,rp,portfolio_guard=guard)
                self.assertFalse(ledger.db.in_transaction)
                self.assertEqual(len(ledger.open_trades()),0)
                self.assertIsNotNone(ledger.open_paper_trade(sid,'XAUUSD',p,rp,portfolio_guard=guard))
            finally:ledger.close()

class AdmissionRecoveryTests(unittest.TestCase):
    def test_returned_snapshot_is_final_admission(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                admission=ledger.admit_paper_trade(sid,'XAUUSD',p,rp)
                self.assertIsNotNone(admission.trade_id)
                self.assertIs(admission.context['paper_admission']['admitted'],True)
                self.assertEqual(admission.context['paper_admission']['trade_id'],admission.trade_id)
                stored=json.loads(ledger.db.execute('SELECT context_json FROM signals WHERE signal_id=?',(sid,)).fetchone()[0])
                self.assertEqual(admission.context,stored)
            finally:ledger.close()

    def test_forced_kill_during_admission_releases_lock_and_rolls_back(self):
        import subprocess
        import sys
        import time
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ledger.db';ready=Path(folder)/'ready'
            ledger=TradeLedger(path)
            try:
                p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                script='''import sys,time
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime,timezone
from trade_ledger import TradeLedger
from portfolio_risk import PortfolioRiskGuard
ledger=TradeLedger(sys.argv[1])
p=SimpleNamespace(timeframe='M15',timestamp=datetime(2026,10,7,20,tzinfo=timezone.utc),name='atomic',signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=102.)
plan=SimpleNamespace(approved=True,reason='approved',entry=100.,stop_loss=99.,take_profit=102.,lots=.01,risk_amount=6.,risk_pct=.6)
guard=PortfolioRiskGuard(ledger)
original=guard._evaluate
def interrupted(plan,now):
    decision=original(plan,now)
    ledger.db.execute("UPDATE signals SET reason='uncommitted' WHERE signal_id=?",(sys.argv[3],))
    Path(sys.argv[2]).write_text('ready')
    time.sleep(60)
    return decision
guard._evaluate=interrupted
ledger.open_paper_trade(sys.argv[3],'XAUUSD',p,plan,portfolio_guard=guard)
'''
                proc=subprocess.Popen([sys.executable,'-c',script,str(path),str(ready),sid],
                    cwd=Path(__file__).resolve().parents[1])
                try:
                    deadline=time.monotonic()+10
                    while not ready.exists() and time.monotonic()<deadline:
                        if proc.poll() is not None:self.fail('worker exited before readiness')
                        time.sleep(.01)
                    self.assertTrue(ready.exists());proc.kill();proc.wait(timeout=5)
                    self.assertEqual(ledger.db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                    self.assertEqual(ledger.db.execute('SELECT reason FROM signals WHERE signal_id=?',(sid,)).fetchone()[0],'approved')
                    self.assertEqual(len(ledger.open_trades()),0)
                    self.assertIsNotNone(ledger.open_paper_trade(sid,'XAUUSD',p,rp))
                finally:
                    if proc.poll() is None:proc.kill();proc.wait(timeout=5)
            finally:ledger.close()

if __name__=='__main__':unittest.main()
