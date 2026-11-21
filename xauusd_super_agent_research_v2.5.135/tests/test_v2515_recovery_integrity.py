import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from audit_log import AuditLogger
from news_gate import NewsGate
from risk_manager import RiskManager, RiskConfig
from trade_ledger import TradeLedger
from fixtures.signal_builders import pattern as risk_pattern, SPEC


def pattern(name='recovery'):
    return SimpleNamespace(timeframe='M15',timestamp=datetime.now(timezone.utc),name=name,
        signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=102.)


def plan():
    return SimpleNamespace(approved=True,reason='approved',entry=100.,stop_loss=99.,
        take_profit=102.,lots=.01,risk_amount=5.,risk_pct=.5)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'ledger.db'
        self.ledger=TradeLedger(self.path);self.addCleanup(lambda:self.ledger.close())
        self.p=pattern();self.rp=plan()
        self.sid=self.ledger.record_signal('XAUUSD',self.p,self.rp,{})
        self.logger=AuditLogger(Path(self.tmp.name)/'audit.jsonl')

    def admit(self):
        return self.ledger.open_paper_trade(self.sid,'XAUUSD',self.p,self.rp)

    def pending(self):
        return self.ledger.db.execute('SELECT COUNT(*) FROM audit_outbox WHERE delivered_utc IS NULL').fetchone()[0]

    def test_admission_queues_audit_in_same_commit(self):
        tid=self.admit();self.assertIsNotNone(tid)
        self.assertEqual(self.pending(),1)
        payload=json.loads(self.ledger.db.execute('SELECT payload_json FROM audit_outbox').fetchone()[0])
        self.assertEqual(payload['trade_id'],tid)
        self.assertIs(payload['filter_context']['paper_admission']['admitted'],True)

    def test_restart_recovers_audit_without_reopening_trade(self):
        tid=self.admit();self.ledger.close();self.ledger=TradeLedger(self.path)
        self.assertEqual(self.ledger.drain_audit_outbox(self.logger),1)
        self.assertEqual(self.pending(),0)
        records=AuditLogger.read_verified(self.logger.path)
        self.assertEqual(len(records),1);self.assertEqual(records[0]['trade_id'],tid)
        self.assertEqual(len(self.ledger.open_trades()),1)

    def test_replay_after_append_before_ack_does_not_duplicate(self):
        self.admit()
        with patch.object(self.ledger,'_mark_outbox_delivered',side_effect=RuntimeError('crash before ack')):
            with self.assertRaises(RuntimeError):self.ledger.drain_audit_outbox(self.logger)
        self.assertEqual(self.pending(),1)
        self.assertEqual(AuditLogger.verify(self.logger.path)['records'],1)
        self.assertEqual(self.ledger.drain_audit_outbox(self.logger),1)
        self.assertEqual(AuditLogger.verify(self.logger.path)['records'],1)

    def test_failed_append_keeps_pending_evidence(self):
        self.admit()
        with patch.object(self.logger,'write_once',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.ledger.drain_audit_outbox(self.logger)
        self.assertEqual(self.pending(),1)
        self.assertEqual(AuditLogger.verify(self.logger.path)['records'],0)

    def test_outbox_failure_rolls_back_admission(self):
        with patch.object(self.ledger,'_enqueue_audit',side_effect=RuntimeError('queue failure')):
            with self.assertRaises(RuntimeError):self.admit()
        self.assertEqual(len(self.ledger.open_trades()),0)
        self.assertEqual(self.pending(),0)

    def test_deleted_acknowledged_evidence_blocks_reconciliation(self):
        self.admit();self.ledger.drain_audit_outbox(self.logger)
        self.logger.path.unlink()
        with self.assertRaises(ValueError):self.ledger.drain_audit_outbox(self.logger)

    def test_blocked_plan_is_durable_evidence(self):
        p=pattern('blocked');rp=plan();rp.approved=False;rp.reason='blocked'
        self.ledger.record_signal('XAUUSD',p,rp,{})
        self.assertEqual(self.pending(),1)
        self.ledger.drain_audit_outbox(self.logger)
        self.assertIs(AuditLogger.read_verified(self.logger.path)[0]['trade_plan']['approved'],False)

    def test_origin_version_is_preserved_on_replay(self):
        from build_info import VERSION
        self.admit();self.logger.rule_version='different-delivery-version'
        self.ledger.drain_audit_outbox(self.logger)
        self.assertEqual(AuditLogger.read_verified(self.logger.path)[0]['rule_version'],f'super-agent-{VERSION}')

    def test_peaks_never_decrease_on_late_update(self):
        tid=self.admit()
        self.ledger.update_check(tid,101.5,1.5,.4,'MONITOR')
        self.ledger.update_check(tid,101.,1.,.1,'MONITOR')
        row=self.ledger.open_trades()[0]
        self.assertEqual(row['mfe_r'],1.5);self.assertEqual(row['mae_r'],.4)
        check=self.ledger.db.execute('SELECT mfe_r,mae_r FROM trade_checks ORDER BY id DESC LIMIT 1').fetchone()
        self.assertEqual(tuple(check),(1.5,.4))

    def test_close_preserves_already_observed_peaks(self):
        tid=self.admit();self.ledger.update_check(tid,101.5,1.5,.4,'MONITOR')
        self.ledger.close_trade(tid,'LOSS',99.,-1.,'stop',1.,.2)
        row=self.ledger.db.execute('SELECT mfe_r,mae_r FROM trades WHERE id=?',(tid,)).fetchone()
        # The -1R exit establishes MAE >= 1R, while retaining larger MFE.
        self.assertEqual(tuple(row),(1.5,1.))

    def test_contradictory_resolved_status_rejected(self):
        tid=self.admit()
        for status,pnl in [('WIN',-1.),('WIN',0.),('LOSS',1.),('LOSS',0.),('ERROR',2.)]:
            with self.subTest(status=status,pnl=pnl):
                with self.assertRaises(ValueError):self.ledger.close_trade(tid,status,100.,pnl,'invalid')
        self.assertEqual(self.ledger.open_trades()[0]['status'],'OPEN')

    def test_closed_trade_cannot_receive_late_milestone(self):
        tid=self.admit();self.ledger.close_trade(tid,'WIN',102.,2.,'target')
        self.assertFalse(self.ledger.add_event_once(tid,'BREAKEVEN_ELIGIBLE','late'))


class DeliveryTests(unittest.TestCase):
    def test_idempotent_delivery(self):
        with tempfile.TemporaryDirectory() as folder:
            logger=AuditLogger(Path(folder)/'audit.jsonl')
            first=logger.write_once('delivery-1','signal_decision',{'value':1})
            self.assertEqual(first,logger.write_once('delivery-1','signal_decision',{'value':1}))
            self.assertEqual(AuditLogger.verify(logger.path)['records'],1)

    def test_delivery_id_collision_rejects_different_packet(self):
        with tempfile.TemporaryDirectory() as folder:
            logger=AuditLogger(Path(folder)/'audit.jsonl')
            logger.write_once('delivery-1','signal_decision',{'approved':True})
            with self.assertRaises(ValueError):logger.write_once('delivery-1','signal_decision',{'approved':1})


class RiskAndCalendarTests(unittest.TestCase):
    def test_stale_manager_does_not_reset_shared_anchor(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'risk.json';first=RiskManager(state_path=path);second=RiskManager(state_path=path)
            self.assertTrue(first.build_plan(risk_pattern(),symbol='XAUUSD',equity=10000,spread=.2,symbol_spec=SPEC).approved)
            result=second.build_plan(risk_pattern(),symbol='XAUUSD',equity=9700,spread=.2,symbol_spec=SPEC)
            self.assertFalse(result.approved);self.assertIn('Daily equity loss',result.reason)
            self.assertEqual(json.loads(path.read_text())['day_start_equity'],10000)

    def test_external_corruption_is_detected_before_next_plan(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'risk.json';manager=RiskManager(state_path=path)
            manager.build_plan(risk_pattern(),symbol='XAUUSD',equity=10000,spread=.2,symbol_spec=SPEC)
            path.write_text('{broken')
            self.assertFalse(manager.build_plan(risk_pattern(),symbol='XAUUSD',equity=10000,spread=.2,symbol_spec=SPEC).approved)
            self.assertEqual(path.read_text(),'{broken')

    def test_relative_risk_read_and_write_use_same_project_path(self):
        import os
        import app_paths
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);a=root/'project';b=root/'elsewhere';a.mkdir();b.mkdir()
            old=Path.cwd()
            try:
                with patch.object(app_paths,'PROJECT_ROOT',a):
                    os.chdir(a);first=RiskManager(state_path='state.json')
                    first.build_plan(risk_pattern(),symbol='XAUUSD',equity=10000,spread=.2,symbol_spec=SPEC)
                    os.chdir(b);second=RiskManager(state_path='state.json')
                    result=second.build_plan(risk_pattern(),symbol='XAUUSD',equity=9700,spread=.2,symbol_spec=SPEC)
                    self.assertFalse(result.approved)
                    self.assertEqual(json.loads((a/'state.json').read_text())['day_start_equity'],10000)
            finally:os.chdir(old)

    def test_numeric_configuration_is_normalized(self):
        with tempfile.TemporaryDirectory() as folder:
            manager=RiskManager(RiskConfig(risk_pct='0.5',max_daily_loss_pct='2',max_spread_price='0.6',min_rr='2',max_spread_to_stop='0.2'),Path(folder)/'state.json')
            self.assertTrue(manager.build_plan(risk_pattern(),symbol='XAUUSD',equity=10000,spread=.2,symbol_spec=SPEC).approved)

    def test_boolean_risk_configuration_rejected(self):
        with self.assertRaises(ValueError):RiskManager(RiskConfig(risk_pct=True))

    def test_duplicate_calendar_headers_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'calendar.csv';path.write_text('time_utc,currency,impact,title,impact\n2026-10-07T20:00:00Z,USD,HIGH,CPI,LOW\n')
            with self.assertRaises(ValueError):NewsGate.from_csv(path)

    def test_extra_calendar_fields_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'calendar.csv';path.write_text('time_utc,currency,impact,title\n2026-10-07T20:00:00Z,USD,HIGH,CPI,unexpected\n')
            with self.assertRaises(ValueError):NewsGate.from_csv(path)

    def test_duplicate_daily_anchor_key_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'risk.json'
            path.write_text('{"day":"'+datetime.now(timezone.utc).date().isoformat()+'","day_start_equity":10000,"day_start_equity":9700}')
            self.assertFalse(RiskManager(state_path=path).build_plan(risk_pattern(),symbol='XAUUSD',equity=9700,spread=.2,symbol_spec=SPEC).approved)




def outbox_worker(db_path,audit_path,start,ready,results):
    ledger=TradeLedger(db_path)
    try:
        logger=AuditLogger(audit_path);ready.put(True)
        if not start.wait(10):raise RuntimeError('start timeout')
        results.put(ledger.drain_audit_outbox(logger))
    except Exception as exc:results.put(('error',repr(exc)))
    finally:ledger.close()


def anchor_worker(path,equity,start,ready,results):
    manager=RiskManager(state_path=path);ready.put(True)
    if not start.wait(10):raise RuntimeError('start timeout')
    result=manager.build_plan(risk_pattern(),symbol='XAUUSD',equity=equity,spread=.2,symbol_spec=SPEC)
    results.put(result.approved)


class RecoveryProcessTests(unittest.TestCase):
    def test_concurrent_drainers_publish_one_logical_event(self):
        import multiprocessing as mp
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ledger.db';audit=Path(folder)/'audit.jsonl';ledger=TradeLedger(path)
            try:
                p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                ledger.open_paper_trade(sid,'XAUUSD',p,rp)
                start=mp.Event();ready=mp.Queue();results=mp.Queue()
                processes=[mp.Process(target=outbox_worker,args=(str(path),str(audit),start,ready,results)) for _ in range(2)]
                try:
                    for proc in processes:proc.start()
                    for _ in processes:ready.get(timeout=10)
                    start.set();values=[results.get(timeout=10) for _ in processes]
                    for proc in processes:proc.join(10);self.assertEqual(proc.exitcode,0)
                    self.assertEqual(sorted(values),[0,1])
                    self.assertEqual(AuditLogger.verify(audit)['records'],1)
                finally:
                    for proc in processes:
                        if proc.is_alive():proc.kill();proc.join(5)
                    ready.close();results.close()
            finally:ledger.close()

    def test_cross_process_stale_anchor_cannot_reset_loss_limit(self):
        import multiprocessing as mp
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'risk.json';ready=mp.Queue();results=mp.Queue()
            starts=[mp.Event(),mp.Event()]
            processes=[mp.Process(target=anchor_worker,args=(str(path),equity,starts[i],ready,results)) for i,equity in enumerate((10000,9700))]
            try:
                for proc in processes:proc.start()
                for _ in processes:ready.get(timeout=10)
                starts[0].set();self.assertIs(results.get(timeout=10),True)
                starts[1].set();self.assertIs(results.get(timeout=10),False)
                for proc in processes:proc.join(10);self.assertEqual(proc.exitcode,0)
                self.assertEqual(json.loads(path.read_text())['day_start_equity'],10000)
            finally:
                for proc in processes:
                    if proc.is_alive():proc.kill();proc.join(5)
                ready.close();results.close()

    def forced_recovery(self,after_append):
        import subprocess,sys,time
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ledger.db';audit=Path(folder)/'audit.jsonl';ready=Path(folder)/'ready'
            ledger=TradeLedger(path)
            try:
                p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                script='''import sys,time
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime
from trade_ledger import TradeLedger
from audit_log import AuditLogger
ledger=TradeLedger(sys.argv[1])
p=SimpleNamespace(timeframe='M15',timestamp=datetime.fromisoformat(sys.argv[5]),name='recovery',signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=102.)
rp=SimpleNamespace(approved=True,reason='approved',entry=100.,stop_loss=99.,take_profit=102.,lots=.01,risk_amount=5.,risk_pct=.5)
ledger.open_paper_trade(sys.argv[4],'XAUUSD',p,rp)
if sys.argv[6]=='after':
    def interrupt(*args):
        Path(sys.argv[3]).write_text('ready')
        time.sleep(60)
    ledger._mark_outbox_delivered=interrupt
    ledger.drain_audit_outbox(AuditLogger(sys.argv[2]))
else:
    Path(sys.argv[3]).write_text('ready')
    time.sleep(60)
'''
                proc=subprocess.Popen([sys.executable,'-c',script,str(path),str(audit),str(ready),sid,p.timestamp.isoformat(),'after' if after_append else 'before'],cwd=Path(__file__).resolve().parents[1])
                try:
                    deadline=time.monotonic()+10
                    while not ready.exists() and time.monotonic()<deadline:
                        if proc.poll() is not None:self.fail('recovery worker exited early')
                        time.sleep(.01)
                    self.assertTrue(ready.exists());proc.kill();proc.wait(timeout=5)
                    self.assertEqual(ledger.db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                    self.assertEqual(len(ledger.open_trades()),1)
                    logger=AuditLogger(audit)
                    self.assertEqual(AuditLogger.verify(audit)['records'],1 if after_append else 0)
                    self.assertEqual(ledger.drain_audit_outbox(logger),1)
                    self.assertEqual(AuditLogger.verify(audit)['records'],1)
                    self.assertEqual(ledger.drain_audit_outbox(logger),0)
                finally:
                    if proc.poll() is None:proc.kill();proc.wait(timeout=5)
            finally:ledger.close()

    def test_forced_kill_after_admission_before_append(self):self.forced_recovery(False)
    def test_forced_kill_after_append_before_ack(self):self.forced_recovery(True)

    def test_schema_one_migration_preserves_readable_backup(self):
        import sqlite3
        from trade_ledger import SCHEMA_VERSION
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ledger.db';ledger=TradeLedger(path)
            p=pattern();sid=ledger.record_signal('XAUUSD',p,plan(),{})
            ledger.db.execute('DROP TABLE audit_outbox');ledger.db.execute('PRAGMA user_version=1');ledger.db.commit();ledger.close()
            ledger=TradeLedger(path)
            try:
                self.assertEqual(ledger.db.execute('PRAGMA user_version').fetchone()[0],SCHEMA_VERSION)
                self.assertIsNotNone(ledger.migration_backup_path)
                backup=sqlite3.connect(ledger.migration_backup_path)
                try:
                    self.assertEqual(backup.execute('PRAGMA user_version').fetchone()[0],1)
                    self.assertEqual(backup.execute('SELECT signal_id FROM signals').fetchone()[0],sid)
                    self.assertIsNone(backup.execute("SELECT name FROM sqlite_master WHERE name='audit_outbox'").fetchone())
                finally:backup.close()
            finally:ledger.close()

    def test_close_outcome_is_recoverable_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ledger.db';ledger=TradeLedger(path)
            try:
                p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                tid=ledger.open_paper_trade(sid,'XAUUSD',p,rp)
                ledger.close_trade(tid,'WIN',102.,2.,'target')
                logger=AuditLogger(Path(folder)/'audit.jsonl')
                self.assertEqual(ledger.drain_audit_outbox(logger),2)
                rows=AuditLogger.read_verified(logger.path)
                self.assertEqual(rows[1]['event_type'],'paper_trade_closed')
                self.assertEqual(rows[1]['pnl_r'],2.)
            finally:ledger.close()

    def test_existing_contradictory_status_blocks_portfolio(self):
        from portfolio_risk import PortfolioRiskGuard
        with tempfile.TemporaryDirectory() as folder:
            ledger=TradeLedger(Path(folder)/'ledger.db')
            try:
                p=pattern();rp=plan();sid=ledger.record_signal('XAUUSD',p,rp,{})
                tid=ledger.open_paper_trade(sid,'XAUUSD',p,rp)
                now=datetime.now(timezone.utc).isoformat()
                ledger.db.execute("UPDATE trades SET status='WIN',pnl_r=-1,closed_utc=? WHERE id=?",(now,tid));ledger.db.commit()
                decision=PortfolioRiskGuard(ledger).evaluate(rp)
                self.assertFalse(decision.allowed);self.assertIn('contradicts',decision.reason)
            finally:ledger.close()



if __name__=='__main__':unittest.main()
