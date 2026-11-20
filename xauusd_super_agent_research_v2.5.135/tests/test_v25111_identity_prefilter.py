"""Exact UTC identity must survive SQLite's offset rounding at second boundaries."""
import unittest
from datetime import datetime,timedelta,timezone
import test_v2523_identity_corrections as legacy
class SecondBoundaryIdentityContracts(unittest.TestCase):
 def signal_case(self,micro):
  c=legacy.IdentityTests('test_legacy_duplicate_signals_fail_without_merging');c.setUp();c.stamp=datetime(2026,1,1,12,0,0,micro,tzinfo=timezone.utc);c.p=legacy.pattern(c.stamp);return c
 def candle_case(self,micro):
  c=legacy.CandleCorrectionTests('test_duplicate_legacy_candles_require_reconciliation');c.setUp();c.stamp=datetime(2026,1,1,12,0,0,micro,tzinfo=timezone.utc);c.close=c.stamp+timedelta(minutes=5);return c
 def test_signal_duplicate_equivalent_offsets_fail_closed(self):
  for micro in [999499,999500,999501,999999]:
   with self.subTest(microsecond=micro):
    c=self.signal_case(micro)
    try:c.test_legacy_duplicate_signals_fail_without_merging()
    finally:c.doCleanups()
 def test_signal_offset_identity_preserved(self):
  for micro in [999500,999999]:
   for hours in [-12,-4,5,5.5,14]:
    with self.subTest(microsecond=micro,offset=hours):
     c=self.signal_case(micro)
     try:old=c.legacy(legacy.pattern(c.stamp.astimezone(timezone(timedelta(hours=hours)))));self.assertEqual(c.record(),old);self.assertEqual(len(c.rows()),1)
     finally:c.doCleanups()
 def test_signal_adjacent_microseconds_remain_distinct(self):
  for micro in [999499,999500,999999]:
   c=self.signal_case(micro)
   try:self.assertNotEqual(c.record(),c.record(legacy.pattern(c.stamp+timedelta(microseconds=1))));self.assertEqual(len(c.rows()),2)
   finally:c.doCleanups()
 def test_candle_duplicate_equivalent_offsets_fail_closed(self):
  for micro in [999499,999500,999501,999999]:
   with self.subTest(microsecond=micro):
    c=self.candle_case(micro)
    try:c.test_duplicate_legacy_candles_require_reconciliation()
    finally:c.doCleanups()
 def test_candle_offset_identity_preserves_foreign_keys(self):
  for micro in [999500,999999]:
   c=self.candle_case(micro)
   try:c.test_single_legacy_offset_candle_preserves_id_and_foreign_keys()
   finally:c.doCleanups()
 def test_candle_adjacent_microseconds_remain_distinct(self):
  for micro in [999499,999500,999999]:
   c=self.candle_case(micro)
   try:later=c.stamp+timedelta(microseconds=1);self.assertNotEqual(c.record(),c.record(opened=later,closed=later+timedelta(minutes=5)));self.assertEqual(c.ledger.summary()['candles'],2)
   finally:c.doCleanups()
 def test_original_bucket_retained_at_supported_calendar_edges(self):
  stamps=[datetime(1,1,1,tzinfo=timezone.utc)]+[datetime(9999,12,31,23,59,59,m,tzinfo=timezone.utc) for m in [0,123456,999499,999999]]
  for stamp in stamps:
   with self.subTest(stamp=stamp):
    c=self.signal_case(0);c.stamp=stamp;c.p=legacy.pattern(stamp)
    try:old=c.legacy();self.assertEqual(c.record(),old);self.assertEqual(len(c.rows()),1)
    finally:c.doCleanups()
