"""v2.5.160 Bundle A — window-bound pin for paged reads (audit L1).

Both routes resolved the window from the request clock, so a
record within the inter-fetch gap of the window boundary aged
out between page fetches — probed live in the audit: one
outcome record 3s inside the 24h boundary, ?window=24h total
6 at t1, 5 after an 8s sleep; the unwindowed control stayed
at 6. The "pages partition with no repeat/skip" guarantee the
v2.5.158/159 paging work proved was snapshot-scoped only.

The fix pins the bound: the route accepts the first page's
echoed since_utc as the window bound (strict ISO-8601 parse,
at-most-once, 400 on bad, and it requires ?window=), and the
panels pass it back on later page fetches. The upper bound is
pinned the same way — until = pinned since + the fixed window
(outcomes) / the same derivation on the journal side — so
every page judges against one fixed interval. The JSON
"truncated" field is tail-scoped, not page-scoped, and is
unchanged. No doctor paging smoke check (deferred a third
time in the audit).
"""
import json
import sqlite3
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

import database as db
import webhook_alerts

ROOT = Path(__file__).resolve().parents[1]
TMP = str(Path.home() / "workspace" / ".tmp-v25160" / "a" / "work")


def setUpModule():
    Path(TMP).mkdir(parents=True, exist_ok=True)


class _FrozenDatetime(datetime):
    """A datetime whose now() is frozen — the route-level
    equivalent of recent_outcomes(now=...). The subclass keeps
    fromisoformat and the tzinfo checks, so the pinned-bound
    parsing under test still runs its real code."""
    _at = None

    @classmethod
    def now(cls, tz=None):
        return cls._at


def _record(event="cycle_recovered", outcome="delivered",
            host="hooks.example.com", process="web", error=None,
            reason=None, ts=None):
    return {"ts_utc": (ts or datetime.now(timezone.utc)).isoformat(),
            "event": event, "outcome": outcome, "host": host,
            "process": process, "error": error, "reason": reason}


class PinnedSinceParseTests(unittest.TestCase):
    def test_valid_forms_normalise_to_utc(self):
        base = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
        for value in ("2026-12-16T10:00:00+00:00",
                      "2026-12-16T10:00:00Z",
                      "2026-12-16T12:00:00+02:00", base):
            self.assertEqual(
                webhook_alerts.parse_pinned_since(value), base, value)

    def test_bad_pins_are_caller_errors(self):
        for bad in ("", "   ", "garbage", "2026-12-16",
                    "2026-12-16T10:00:00", "2026-13-01T10:00:00+00:00",
                    123, None, True, ["2026-12-16T10:00:00+00:00"]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                webhook_alerts.parse_pinned_since(bad)


class _HistoryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = Path(self._tmp.name)
        self.history = self.data_dir / webhook_alerts.HISTORY_FILENAME
        webhook_alerts._outcome_cache.clear()
        self.addCleanup(webhook_alerts._outcome_cache.clear)

    def write(self, *records, extra=""):
        self.history.write_text(
            "".join(json.dumps(r, sort_keys=True) + "\n"
                    for r in records) + extra,
            encoding="utf-8")


class OutcomesPinLibraryTests(_HistoryCase):
    def _boundary_history(self, t1):
        # Five recent records plus one 3s inside the 24h
        # boundary — the audit's live repro, exactly. Appended
        # oldest first, as the production writers do, so the
        # newest record is last in the file and first out of
        # recent_outcomes().
        self.write(_record(ts=t1 - timedelta(hours=24)
                           + timedelta(seconds=3)),
                   *[_record(ts=t1 - timedelta(hours=i))
                     for i in reversed(range(5))])
        return t1

    def test_pin_holds_total_across_the_gap(self):
        t1 = datetime.now(timezone.utc)
        t2 = t1 + timedelta(seconds=8)
        self._boundary_history(t1)
        first = webhook_alerts.recent_outcomes(
            path=self.history, window="24h", now=t1)
        self.assertEqual(first["total"], 6)
        self.assertEqual(
            first["since_utc"],
            (t1 - timedelta(hours=24)).isoformat())
        # Unpinned, the boundary record ages out by t2.
        later = webhook_alerts.recent_outcomes(
            path=self.history, window="24h", now=t2)
        self.assertEqual(later["total"], 5)
        # Pinned to the first page's bound, it stays.
        pinned = webhook_alerts.recent_outcomes(
            path=self.history, window="24h", now=t2,
            since_utc=first["since_utc"])
        self.assertEqual(pinned["total"], 6)
        self.assertEqual(pinned["since_utc"], first["since_utc"])

    def test_pin_derives_until_from_the_window(self):
        t1 = datetime.now(timezone.utc)
        t2 = t1 + timedelta(seconds=8)
        self.write(_record(ts=t1 - timedelta(hours=1)),
                   _record(ts=t1 + timedelta(seconds=4)))
        first = webhook_alerts.recent_outcomes(
            path=self.history, window="24h", now=t1)
        self.assertEqual(first["total"], 1)
        # Unpinned at t2 the later record is inside [t2-24h, t2].
        later = webhook_alerts.recent_outcomes(
            path=self.history, window="24h", now=t2)
        self.assertEqual(later["total"], 2)
        # Pinned, until is since + 24h = t1, so the later record
        # stays out even though it predates the reader's clock.
        pinned = webhook_alerts.recent_outcomes(
            path=self.history, window="24h", now=t2,
            since_utc=first["since_utc"])
        self.assertEqual(pinned["total"], 1)

    def test_pin_without_window_is_a_plain_lower_bound(self):
        t1 = datetime.now(timezone.utc)
        self.write(_record(ts=t1 - timedelta(days=10)),
                   _record(ts=t1 - timedelta(hours=1)))
        page = webhook_alerts.recent_outcomes(
            path=self.history, now=t1,
            since_utc=(t1 - timedelta(hours=2)).isoformat())
        self.assertEqual(page["total"], 1)
        self.assertEqual(page["window"], None)

    def test_bad_pin_is_caller_error_never_silent(self):
        self.write(_record())
        for bad in ("", "garbage", "2026-12-16T10:00:00", 123):
            with self.assertRaises(ValueError, msg=repr(bad)):
                webhook_alerts.recent_outcomes(
                    path=self.history, window="24h", since_utc=bad)


class _DbCase(unittest.TestCase):
    def _db(self, folder):
        patchers = [patch.object(db, "DB_PATH", Path(folder) / "scanner.db"),
                    patch.object(db, "DATA_DIR", Path(folder))]
        for p in patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in patchers])
        db.init_db()
        self.db_path = Path(folder) / "scanner.db"

    def _insert(self, cycle_id, started_utc, state="committed"):
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(
                "INSERT INTO scan_cycles (cycle_id, state, scan_count,"
                " started_utc, committed_utc, owner, heartbeat_utc)"
                " VALUES (?, ?, 1, ?, ?, 'test', ?)",
                (cycle_id, state, started_utc, started_utc,
                 started_utc))
            conn.commit()
        finally:
            conn.close()


class JournalPinLibraryTests(_DbCase):
    def test_pinned_until_is_honoured_not_now(self):
        t1 = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._insert("inside", (t1 - timedelta(hours=24)
                                    - timedelta(seconds=3))
                         .isoformat())
            self._insert("boundary", (t1 - timedelta(hours=24)
                                      + timedelta(seconds=3))
                         .isoformat())
            self._insert("recent", (t1 - timedelta(hours=1))
                         .isoformat())
            # Pinned to the past hour [t1-25h, t1-24h]: only
            # the row before the boundary is inside.
            rows, total, _ = db.recent_cycles_with_summary(
                20, since_utc=(t1 - timedelta(hours=25)).isoformat(),
                until_utc=(t1 - timedelta(hours=24)).isoformat())
            self.assertEqual(total, 1)
            self.assertEqual([r["cycle_id"] for r in rows], ["inside"])
            # The same since bound unpinned reads to now: all
            # three rows are inside.
            rows, total, _ = db.recent_cycles_with_summary(
                20, since_utc=(t1 - timedelta(hours=25)).isoformat())
            self.assertEqual(total, 3)

    def test_bad_until_is_caller_error(self):
        t1 = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._insert("c0", t1.isoformat())
            for bad in ("garbage", "2026-12-16T10:00:00"):
                with self.assertRaises(ValueError, msg=repr(bad)):
                    db.recent_cycles_with_summary(
                        20, since_utc=(t1 - timedelta(hours=1))
                        .isoformat(), until_utc=bad)

    def test_until_without_since_is_ignored(self):
        t1 = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self._db(folder)
            self._insert("c0", t1.isoformat())
            self._insert("c1", (t1 - timedelta(days=2)).isoformat())
            # No since bound: an upper bound alone is not a
            # window, so the unwindowed read shows both rows.
            rows, total, _ = db.recent_cycles_with_summary(
                20, until_utc=t1.isoformat())
            self.assertEqual(total, 2)


class OutcomesPinRouteTests(_HistoryCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def _get(self, query, at):
        _FrozenDatetime._at = at
        with patch.object(webhook_alerts, "DATA_DIR", self.data_dir), \
                patch.object(webhook_alerts, "datetime",
                             _FrozenDatetime):
            return self.client.get(f"/api/webhook/outcomes{query}")

    def test_pin_holds_total_across_requests(self):
        t1 = datetime.now(timezone.utc)
        t2 = t1 + timedelta(seconds=8)
        # Oldest first, as the production writers append.
        self.write(_record(ts=t1 - timedelta(hours=24)
                           + timedelta(seconds=3)),
                   *[_record(ts=t1 - timedelta(hours=i))
                     for i in reversed(range(5))])
        first = self._get("?window=24h", t1)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.get_json()["total"], 6)
        pin = first.get_json()["since_utc"]
        self.assertEqual(pin, (t1 - timedelta(hours=24)).isoformat())
        # Unpinned at t2 the boundary record has aged out.
        later = self._get("?window=24h", t2)
        self.assertEqual(later.get_json()["total"], 5)
        # Pinned, the same total — and page 3 still carries
        # the boundary record as its last row.
        pinned = self._get(f"?window=24h&since_utc={quote(pin, safe="")}", t2)
        self.assertEqual(pinned.status_code, 200)
        self.assertEqual(pinned.get_json()["total"], 6)
        self.assertEqual(pinned.get_json()["since_utc"], pin)
        page3 = self._get(f"?window=24h&limit=2&offset=4&since_utc={quote(pin, safe="")}",
                          t2)
        self.assertEqual(page3.get_json()["count"], 2)
        self.assertEqual(
            page3.get_json()["records"][-1]["ts_utc"],
            (t1 - timedelta(hours=24)
             + timedelta(seconds=3)).isoformat())

    def test_bad_since_utc_is_400(self):
        self.write(_record())
        for query in ("?window=24h&since_utc=",
                      "?window=24h&since_utc=garbage",
                      "?window=24h&since_utc=2026-12-16T10:00:00",
                      "?window=24h&since_utc=2026-12-16T10:00:00"
                      "Z&since_utc=2026-12-16T10:00:00Z",
                      "?since_utc=2026-12-16T10:00:00%2B00%3A00"):
            resp = self._get(query, datetime.now(timezone.utc))
            self.assertEqual(resp.status_code, 400, query)
            self.assertIn("since_utc", resp.get_json()["error"], query)

    def test_csv_with_pin_echoes_since_header(self):
        t1 = datetime.now(timezone.utc)
        self.write(_record(ts=t1 - timedelta(hours=1)))
        pin = (t1 - timedelta(hours=24)).isoformat()
        resp = self._get(
            f"?format=csv&window=24h&since_utc={quote(pin, safe="")}", t1)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["X-Outcomes-Since"], pin)
        self.assertEqual(resp.headers["X-Outcomes-Window"], "24h")


class CyclesPinRouteTests(_DbCase):
    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.client = server.app.test_client()

    def _get(self, query, at):
        _FrozenDatetime._at = at
        with patch.object(self.server, "DB_AVAILABLE", True), \
                patch.object(db, "DB_PATH", self.db_path), \
                patch.object(db, "DATA_DIR", Path(self.folder)), \
                patch.object(self.server, "datetime",
                             _FrozenDatetime), \
                patch.object(db, "datetime", _FrozenDatetime):
            return self.client.get(f"/api/system/cycles{query}")

    def test_pin_holds_total_across_requests(self):
        t1 = datetime.now(timezone.utc)
        t2 = t1 + timedelta(seconds=8)
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self.folder = folder
            self._db(folder)
            for i in range(5):
                self._insert(f"c{i}",
                             (t1 - timedelta(hours=i)).isoformat())
            self._insert("boundary",
                         (t1 - timedelta(hours=24)
                          + timedelta(seconds=3)).isoformat())
            first = self._get("?window=24h", t1)
            self.assertEqual(first.status_code, 200, first.data)
            self.assertEqual(first.get_json()["total"], 6)
            pin = first.get_json()["filter"]["since_utc"]
            self.assertEqual(
                pin, (t1 - timedelta(hours=24)).isoformat())
            # Unpinned at t2 the boundary record has aged out.
            later = self._get("?window=24h", t2)
            self.assertEqual(later.get_json()["total"], 5)
            # Pinned, the same total on the first and later pages.
            pinned = self._get(f"?window=24h&since_utc={quote(pin, safe="")}", t2)
            self.assertEqual(pinned.status_code, 200)
            self.assertEqual(pinned.get_json()["total"], 6)
            self.assertEqual(
                pinned.get_json()["filter"]["since_utc"], pin)
            # Rows are newest-inserted first: the boundary row
            # (inserted last) heads page 1, and the three pages
            # partition all six rows with no repeat or skip.
            page1 = self._get(
                f"?window=24h&limit=2&offset=0&since_utc={quote(pin, safe="")}", t2)
            self.assertEqual(
                page1.get_json()["cycles"][0]["cycle_id"], "boundary")
            pages = [self._get(
                f"?window=24h&limit=2&offset={n}&since_utc={quote(pin, safe="")}", t2)
                .get_json()["cycles"] for n in (0, 2, 4)]
            seen = [r["cycle_id"] for page in pages for r in page]
            self.assertEqual(len(seen), 6)
            self.assertEqual(
                seen, ["boundary", "c4", "c3", "c2", "c1", "c0"])

    def test_bad_since_utc_is_400(self):
        t1 = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self.folder = folder
            self._db(folder)
            self._insert("c0", t1.isoformat())
            for query in ("?window=24h&since_utc=",
                          "?window=24h&since_utc=garbage",
                          "?window=24h&since_utc=2026-12-16T10:00:00",
                          "?window=24h&since_utc=2026-12-16T10:00:00"
                          "Z&since_utc=2026-12-16T10:00:00Z",
                          "?since_utc=2026-12-16T10:00:00%2B00%3A00"):
                resp = self._get(query, t1)
                self.assertEqual(resp.status_code, 400, query)
                self.assertIn("since_utc",
                              resp.get_json()["error"], query)

    def test_csv_with_pin_echoes_since_header(self):
        t1 = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self.folder = folder
            self._db(folder)
            self._insert("c0", (t1 - timedelta(hours=1)).isoformat())
            pin = (t1 - timedelta(hours=24)).isoformat()
            resp = self._get(
                f"?format=csv&window=24h&since_utc={quote(pin, safe="")}", t1)
            self.assertEqual(resp.status_code, 200, resp.data)
            self.assertEqual(resp.headers["X-Journal-Since"], pin)
            self.assertEqual(resp.headers["X-Journal-Window"], "24h")


_MOUNT = r"""
const fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync(%s,'utf8');
function makeEl(id){
  const el={id:id,hidden:false,textContent:'',dataset:{},className:'',
    _handlers:{},firstChild:null,appended:[],
    addEventListener(ev,fn){this._handlers[ev]=fn;},
    setAttribute(){},querySelectorAll(){return[];},
    replaceChildren(){this.appended=[];},
    appendChild(c){this.appended.push(c);},
    append(c){this.appended.push(c);}};
  return el;
}
const els={};
for(const id of ['journal-panel','journal-summary','journal-rows',
  'journal-empty','journal-caption','journal-lease',
  'journal-load-older','journal-download'])els[id]=makeEl(id);
function row(id,state,ageMs){
  return {cycle_id:id,state:state,scan_count:1,
    started_utc:'2026-12-15T10:00:00+00:00',
    committed_utc:'2026-12-15T10:00:01+00:00',
    heartbeat_utc:new Date(Date.now()-ageMs).toISOString()};
}
const PIN='2026-12-15T10:00:00+00:00';
function page(rows,offset,limit){
  return {cycles:rows,total:520,count:rows.length,lease_seconds:300,
    summary:{by_state:{committed:520,committed_after_recovery:0,
      recovered_incomplete:0,staged:0,other:0},
      by_state_scope:'window'},
    filter:{state:null,limit:limit,offset:offset,window:'24h',
      since_utc:PIN,trends:false}};
}
const preview=Array.from({length:20},(_,i)=>row('c'+(19-i),'committed',5000));
const expanded=Array.from({length:500},(_,i)=>row('c'+(499-i),'committed',5000));
const later=Array.from({length:20},(_,i)=>row('c'+(519-i),'committed',5000));
const fetchUrls=[];
const sandbox={console,setInterval:()=>0,setTimeout,URL,URLSearchParams,
  Date,JSON,Math,Number,Array,Object,Promise,
  document:{readyState:'complete',
    getElementById:(id)=>els[id]||null,addEventListener(){},
    createElement:(tag)=>makeEl(tag)},
  window:{addEventListener(){}},
  localStorage:{getItem:(k)=>k==='xau-journal-window'?'24h':null,
    setItem(){}},
  fetch:async(url)=>{
    fetchUrls.push(url);
    const u=new URL(url,'http://x');
    const off=Number(u.searchParams.get('offset')||0);
    const limit=Number(u.searchParams.get('limit')||20);
    const rows=off===0?(limit===500?expanded:preview):later;
    return {ok:true,json:async()=>page(rows,off,limit)};
  }};
sandbox.window.document=sandbox.document;
vm.createContext(sandbox);
vm.runInContext(src,sandbox);
(async()=>{
  await new Promise(r=>setTimeout(r,50));
  els['journal-load-older']._handlers.click();
  await new Promise(r=>setTimeout(r,50));
  els['journal-load-older']._handlers.click();
  await new Promise(r=>setTimeout(r,50));
  console.log(JSON.stringify({urls:fetchUrls}));
})();
""" % json.dumps(str(ROOT / "static" / "journal_panel.js"))


class JournalPanelPinMountTests(unittest.TestCase):
    def _mount(self):
        result = subprocess.run(["node", "-e", _MOUNT],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_later_page_carries_the_pinned_bound(self):
        out = self._mount()
        urls = out["urls"]
        self.assertEqual(len(urls), 3)
        # First fetch and first expansion resolve the bound
        # fresh — no pin yet, the pin comes from their echo.
        self.assertNotIn("since_utc=", urls[0])
        self.assertNotIn("since_utc=", urls[1])
        # The second "Load older cycles" click pages past
        # offset 0 and carries the first page's echoed bound.
        self.assertIn("limit=500&offset=500", urls[2])
        self.assertIn(
            "since_utc=2026-12-15T10%3A00%3A00%2B00%3A00", urls[2])

    def test_panel_source_passes_pin_on_later_pages(self):
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        self.assertIn(
            "journalExpanded&&journalOffset>0?pinnedSinceUtc:null", js)
        self.assertIn("pinnedSinceUtc=null", js)


class PanelWiringTests(unittest.TestCase):
    def test_outcomes_panel_source_passes_pin_on_later_pages(self):
        js = (ROOT / "static" / "webhook_status.js").read_text(
            encoding="utf-8")
        self.assertIn(
            "buildOutcomesUrl(requestedEvent,expanded?100:20,"
            "requestedWindow,expanded?outcomesOffset:0,"
            "expanded&&outcomesOffset>0?pinnedSinceUtc:null)", js)
        self.assertIn("pinnedSinceUtc=null", js)
