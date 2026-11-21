"""Synthetic regressions: deterministic scoring and setup context."""
import ast, sqlite3, tempfile, unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
import database as db
import server
from confluence_policy import score, unique_directional_signals
from session_context import validated_session_metadata
from test_v2524_web_resolution import setup

NOW=datetime(2026,11,18,10,30,tzinfo=timezone.utc)
def row(name, direction='BULLISH', tf='M5', confidence=80, rr=2, typ='INDICATOR'):
 return {'name':name,'direction':direction,'timeframe':tf,'confidence':confidence,'rr':rr,'type':typ,'entry':100.,'sl':99.,'tp':102.,'signal':'BUY' if direction=='BULLISH' else 'SELL','notes':''}
def context(tf='M5',name='London Session (Outside Opening Window)',time='2026-11-18T10:25:00+00:00'):
 return {'timeframe':tf,'name':name,'type':'SESSION','direction':'NEUTRAL','decision_time_utc':time}

class SessionTests(unittest.TestCase):
 def test_session_validation(self):
  self.assertEqual(validated_session_metadata([context()], 'M5', NOW)['status'],'available')
  for bad in ([],[context(tf='H1')],[context(name='NY Session')], [dict(context(),direction='BULLISH')], [context(time='2026-11-18T12:00:00+00:00')],[dict(context(),decision_time_utc='not a date')], [context(time='2026-11-18 10:25:00+00:00')], [context(time='2026-11-18T10:25:00.1234567+00:00')], [context(),context(name='NY Session')]):
   self.assertEqual(validated_session_metadata(bad,'M5',NOW)['status'],'unavailable',bad)
 def test_unsupported_timeframe_is_unavailable(self):
  self.assertEqual(validated_session_metadata([context(tf='H4')], 'H4', NOW)['status'],'unavailable')
 def test_saved_metadata_uses_matching_neutral_context(self):
  signals=[row('Support-Flip'),row('EMA Stack'),row('RSI')]; captured=[]
  with patch.object(server,'DB_AVAILABLE',True),patch.object(server,'save_setup',side_effect=lambda x,**k:captured.append(x) or 1):
   server._save_best_setups_to_db(signals+[row('unrelated H1','BEARISH','H1',typ='SESSION')],[context()],NOW)
  self.assertEqual(len(captured),1);self.assertEqual(captured[0]['session_name'],context()['name'])
  self.assertEqual(captured[0]['session_decision_utc'],context()['decision_time_utc'])
  self.assertEqual(captured[0]['session_status'],'available');self.assertEqual(captured[0]['scoring_policy'],'exclusive-matching-v2')
 def test_missing_context_stays_unknown_not_inferred(self):
  captured=[];signals=[row('Support-Flip'),row('EMA Stack'),row('RSI'),row('H1','BEARISH','H1',typ='SESSION')]
  with patch.object(server,'DB_AVAILABLE',True),patch.object(server,'save_setup',side_effect=lambda x,**k:captured.append(x) or 1):server._save_best_setups_to_db(signals,[],NOW)
  self.assertEqual(captured[0]['session_status'],'unavailable');self.assertEqual(captured[0]['session_name'],'')

class ScoreTests(unittest.TestCase):
 def test_all_permutations_and_duplicates(self):
  import itertools
  rows=[row('RSI Volume Spike',typ='CANDLE'),row('RSI',typ='OTHER'),row('EMA Stack')]
  expected=score(rows,'BUY');self.assertEqual(expected['score'],3)
  for permutation in itertools.permutations(rows):self.assertEqual(score(list(permutation),'BUY'),expected)
  self.assertEqual(score(rows+[rows[0]],'BUY'),expected)
 def test_conflicting_duplicate_type_deterministic(self):
  a=row('RSI',typ='CANDLE');b=row('RSI',typ='OTHER')
  self.assertEqual(score([a,b],'BUY'),score([b,a],'BUY'))
 def test_direction_weight_deduplicates(self):
  a=row('RSI',confidence=20);b=row('RSI',confidence=30)
  unique=unique_directional_signals([a,a,b,b]);self.assertEqual(len(unique),1);self.assertEqual(unique[0]['confidence'],30)

class MigrationTests(unittest.TestCase):
 def test_v4_history_backup_unknown_and_new_metadata(self):
  with tempfile.TemporaryDirectory() as folder,patch.object(db,'DB_PATH',Path(folder)/'scanner.db'),patch.object(db,'DATA_DIR',Path(folder)):
   db.init_db();db.save_setup(setup('old'))
   with closing(sqlite3.connect(db.DB_PATH)) as con, con:
    for col in ['session_status','session_decision_utc','scoring_policy']:con.execute('ALTER TABLE setups DROP COLUMN '+col)
    con.execute('PRAGMA user_version=4');con.commit()
   db.init_db()
   with closing(sqlite3.connect(db.DB_PATH)) as con, con:
    old=con.execute('SELECT session_status,session_decision_utc,scoring_policy FROM setups').fetchone()
    self.assertEqual(old,('unknown','','unknown'));self.assertEqual(con.execute('PRAGMA user_version').fetchone()[0],7)  # v2.5.138 T3: schema v7 adds cycle owner/heartbeat; migration path unchanged
   backups=list(Path(folder).glob('scanner_pre_migration_v4_*.db'));self.assertEqual(len(backups),1)
   with closing(sqlite3.connect(backups[0])) as con, con:self.assertEqual(con.execute('SELECT name FROM setups').fetchone()[0],'old');self.assertEqual(con.execute('PRAGMA user_version').fetchone()[0],4)
   db.save_setup({**setup('new'),'session_status':'available','session_name':'NY Session','session_decision_utc':'2026-11-18T17:00:00+00:00','scoring_policy':'exclusive-matching-v2'})
   with closing(sqlite3.connect(db.DB_PATH)) as con, con:self.assertEqual(con.execute("SELECT scoring_policy FROM setups WHERE name='new'").fetchone()[0],'exclusive-matching-v2')

class PublicationOrderTests(unittest.TestCase):
 def test_opportunity_state_advanced_only_after_publish(self):
  tree=ast.parse((Path(__file__).resolve().parents[1]/'server.py').read_text())
  fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='scanner_loop')
  assignments=[n for n in ast.walk(fn) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='previous_opportunity_states' for t in n.targets)]
  commits=[n for n in assignments if isinstance(n.value,ast.Name) and n.value.id=='next_opportunity_states']
  publish=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_publish_live_cycle']
  self.assertEqual(len(commits),1);self.assertEqual(len(publish),1);self.assertGreater(commits[0].lineno,publish[0].lineno)
