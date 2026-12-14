"""v2.5.153 Bundle A — hardening sweep + doctor by_event parity (audit §6 A).

- Tail-cut honesty: a bounded tail read whose cut lands exactly on
  a line boundary used to discard the first (complete, valid)
  tail line while the skipped head was already accounted for by
  the corrupt count — one valid record silently lost. The cut now
  keeps a boundary-aligned first line and discards only a
  genuinely partial one.
- Cache staleness narrowed: the outcome-summary cache key gains
  the file's device+inode, so a replace (including the prune's
  os.replace) at the same mtime+size always invalidates. The
  residual hole — an in-place rewrite with a forged mtime and
  the same size — is TTL-bounded and documented, not closed.
- Doctor by_event parity (audit F1): the doctor webhook-history
  line gains the by-event breakdown, zero-filled over the same
  event vocabulary as the dashboard summary and the digest, so a
  zero for an event is an explicit zero, never an absence.
  Host-only; corrupt/truncated still disclosed.

The recover_cycles lease path was re-read under the final gate
and no defect was found: a live peer's fresh heartbeat is never
reaped (pinned in test_v25138_bundle_c / test_v25140_bundle_b),
the future-heartbeat cap is mirrored in both stores (pinned in
test_v25152_bundle_a), and the reap count is the UPDATE's
rowcount, so a peer commit between the read and the write cannot
inflate it. No change there, and no new test for it.
"""
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import doctor_cli
import webhook_alerts

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25153" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


def _record(event="cycle_recovered", outcome="delivered",
            host="hooks.example.com", process="web"):
    return {"ts_utc": datetime.now(timezone.utc).isoformat(),
            "event": event, "outcome": outcome, "host": host,
            "process": process, "error": None, "reason": None}


class HistoryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = Path(self._tmp.name)
        self.history = self.data_dir / webhook_alerts.HISTORY_FILENAME
        webhook_alerts._outcome_cache.clear()
        self.addCleanup(webhook_alerts._outcome_cache.clear)

    def write_lines(self, lines):
        self.history.write_text("".join(lines), encoding="utf-8")

    def write_records(self, *records):
        self.write_lines([json.dumps(r, sort_keys=True) + "\n"
                          for r in records])


class TailCutTests(HistoryCase):
    def test_boundary_aligned_cut_keeps_first_tail_line(self):
        lines = [json.dumps(_record(), sort_keys=True) + "\n"
                 for _ in range(6)]
        self.write_lines(lines)
        size = self.history.stat().st_size
        # Cut exactly on the boundary after the second line: the
        # tail holds lines 3-6, all complete.
        cap = size - (len(lines[0]) + len(lines[1]))
        with patch.object(webhook_alerts, "HISTORY_READ_MAX_BYTES",
                          cap):
            read = webhook_alerts.read_history(self.history)
        self.assertTrue(read["truncated"])
        self.assertEqual(len(read["records"]), 4)
        self.assertEqual(read["corrupt"], 1)  # the skipped head
        self.assertEqual(read["records"][0]["ts_utc"],
                         json.loads(lines[2])["ts_utc"])

    def test_midline_cut_still_drops_only_the_partial_line(self):
        lines = [json.dumps(_record(), sort_keys=True) + "\n"
                 for _ in range(6)]
        self.write_lines(lines)
        size = self.history.stat().st_size
        # Cut 5 bytes into the third line: the tail holds a
        # partial third line plus complete lines 4-6.
        cap = size - (len(lines[0]) + len(lines[1])) - 5
        with patch.object(webhook_alerts, "HISTORY_READ_MAX_BYTES",
                          cap):
            read = webhook_alerts.read_history(self.history)
        self.assertTrue(read["truncated"])
        self.assertEqual(len(read["records"]), 3)
        self.assertGreaterEqual(read["corrupt"], 1)

    def test_single_giant_line_is_one_corrupt_entry(self):
        self.write_lines([json.dumps(_record(), sort_keys=True)
                          + "\n"])
        with patch.object(webhook_alerts, "HISTORY_READ_MAX_BYTES",
                          40):
            read = webhook_alerts.read_history(self.history)
        self.assertTrue(read["truncated"])
        self.assertEqual(read["records"], [])
        self.assertEqual(read["corrupt"], 1)


class OutcomeCacheTests(HistoryCase):
    def _same_length_pair(self):
        # "setup_admitted" and "cycle_withheld" are both 15
        # chars, so the two serialised records are byte-identical
        # in length — the exact shape the old mtime+size key
        # could not tell apart.
        first = json.dumps(_record(event="setup_admitted"),
                           sort_keys=True) + "\n"
        second = json.dumps(_record(event="cycle_withheld"),
                            sort_keys=True) + "\n"
        self.assertEqual(len(first), len(second))
        return first, second

    def test_replace_same_mtime_same_size_invalidates(self):
        first, second = self._same_length_pair()
        self.write_lines([first])
        summary = webhook_alerts.outcome_summary(self.history)
        self.assertEqual(summary["by_event"]["setup_admitted"], 1)
        stamp = self.history.stat()
        replacement = self.data_dir / "replacement.jsonl"
        replacement.write_text(second, encoding="utf-8")
        os.utime(replacement,
                 ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        os.replace(replacement, self.history)
        summary = webhook_alerts.outcome_summary(self.history)
        self.assertEqual(summary["by_event"]["setup_admitted"], 0)
        self.assertEqual(summary["by_event"]["cycle_withheld"], 1)

    def test_inplace_forged_mtime_rewrite_seen_after_ttl(self):
        # Residual hole, TTL-bounded by design: an in-place
        # rewrite with a forged mtime and the same size can
        # still serve stale counts until the TTL lapses.
        first, second = self._same_length_pair()
        self.write_lines([first])
        with patch.object(webhook_alerts,
                          "OUTCOME_CACHE_TTL_SECONDS", 0.0):
            webhook_alerts.outcome_summary(self.history)
            stamp = self.history.stat()
            self.history.write_text(second, encoding="utf-8")
            os.utime(self.history,
                     ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            summary = webhook_alerts.outcome_summary(self.history)
        self.assertEqual(summary["by_event"]["setup_admitted"], 0)
        self.assertEqual(summary["by_event"]["cycle_withheld"], 1)


class DoctorByEventTests(HistoryCase):
    def test_by_event_zero_filled_in_pass_line(self):
        self.write_records(
            _record(event="setup_admitted", process="scanner"),
            _record(event="cycle_recovered"),
            _record(event="cycle_recovered", outcome="failed"))
        line = doctor_cli.check_webhook_history(self.data_dir)
        self.assertEqual(line["status"], doctor_cli.PASS)
        self.assertIn(
            "by event: setup_admitted 1, cycle_withheld 0, "
            "cycle_recovered 2, webhook_test 0, webhook 0",
            line["detail"])
        # The failed cycle_recovered is visible in the line.
        self.assertIn("3 recorded outcomes", line["detail"])
        self.assertIn("Latest:", line["detail"])
        self.assertIn("cycle_recovered outcome=failed", line["detail"])

    def test_by_event_all_zero_on_empty_file(self):
        self.history.write_text("", encoding="utf-8")
        line = doctor_cli.check_webhook_history(self.data_dir)
        self.assertEqual(line["status"], doctor_cli.PASS)
        self.assertIn(
            "by event: setup_admitted 0, cycle_withheld 0, "
            "cycle_recovered 0, webhook_test 0, webhook 0",
            line["detail"])
        self.assertIn("No valid outcome records yet.", line["detail"])

    def test_by_event_present_and_corrupt_still_warned(self):
        self.write_records(_record(event="cycle_withheld"))
        with self.history.open("a", encoding="utf-8") as handle:
            handle.write("garbage SECRETTOKEN\n")
        line = doctor_cli.check_webhook_history(self.data_dir)
        self.assertEqual(line["status"], doctor_cli.WARN)
        self.assertIn("by event: setup_admitted 0, "
                      "cycle_withheld 1, cycle_recovered 0, "
                      "webhook_test 0, webhook 0", line["detail"])
        self.assertIn("1 unreadable line(s)", line["detail"])
        self.assertNotIn("SECRETTOKEN", line["detail"])

    def test_missing_file_line_unchanged(self):
        line = doctor_cli.check_webhook_history(self.data_dir)
        self.assertEqual(line["status"], doctor_cli.PASS)
        self.assertIn("no webhook_outcomes.jsonl yet", line["detail"])
        self.assertFalse(self.history.exists())

    def test_vocabulary_matches_dashboard_summary(self):
        self.assertEqual(
            tuple(webhook_alerts.EVENT_VOCABULARY),
            ("setup_admitted", "cycle_withheld", "cycle_recovered",
             "webhook_test", "webhook"))
        self.write_records(_record())
        summary = webhook_alerts.outcome_summary(self.history)
        self.assertEqual(set(summary["by_event"]),
                         set(webhook_alerts.EVENT_VOCABULARY))


if __name__ == "__main__":
    unittest.main()
