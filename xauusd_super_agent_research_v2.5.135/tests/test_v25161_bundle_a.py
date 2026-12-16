"""v2.5.161 Bundle A — CSV download carries the pin (audit L1).

Both panels' CSV download URL builders took only (state|event,
window), never the active pin, so a download re-resolved the
window from the request clock at download time — live-reproduced
in the audit: a pinned view total 6 at t1, a CSV downloaded 8s
later with 5 rows, the boundary record absent. The file was
honest about itself (its X-*-Since header echoed its own fresh
bound), but the download button promises "the selection you are
looking at" and delivered a different one. The routes already
honoured ?since_utc= on CSV (v2.5.160); only the panel links
didn't pass it.

The fix passes the active pin into both CSV URL builders (the
same guard the page-fetch builders already use: window set and
a parseable stamp — the route 400s a pin without a window), and
both panels re-point the download link once the pin is known
from the first-page response. No route change; the JSON
"truncated" field is tail-scoped, not page-scoped, and is
unchanged. The offset-0 part of the download (a download is
the first page of the selection) stays deliberate.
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
TMP = str(Path.home() / "workspace" / ".tmp-v25161" / "a" / "work")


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

    def _boundary_journal(self, t1, folder):
        self._db(folder)
        for i in range(5):
            self._insert(f"c{i}",
                         (t1 - timedelta(hours=i)).isoformat())
        self._insert("boundary",
                     (t1 - timedelta(hours=24)
                      + timedelta(seconds=3)).isoformat())


class OutcomesCsvPinProbeTests(_HistoryCase):
    """The audit's live repro, at the route: a pinned view total
    6 at t1, a CSV downloaded 8s later. Unpinned it has 5 rows
    and the boundary record is gone; pinned it keeps all six."""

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

    def test_pinned_csv_keeps_boundary_record_after_gap(self):
        t1 = datetime.now(timezone.utc)
        t2 = t1 + timedelta(seconds=8)
        boundary_ts = (t1 - timedelta(hours=24)
                       + timedelta(seconds=3)).isoformat()
        self._boundary_history(t1)
        first = self._get("?window=24h", t1)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.get_json()["total"], 6)
        pin = first.get_json()["since_utc"]
        self.assertEqual(pin, (t1 - timedelta(hours=24)).isoformat())
        # Unpinned CSV at t2: the boundary record has aged out.
        unpinned = self._get("?format=csv&window=24h", t2)
        self.assertEqual(unpinned.status_code, 200)
        self.assertEqual(unpinned.headers["X-Outcomes-Returned"], "5")
        self.assertNotIn(boundary_ts,
                         unpinned.get_data(as_text=True))
        # Pinned CSV at t2: the same six rows the view showed.
        pinned = self._get(
            f"?format=csv&window=24h&since_utc={quote(pin, safe='')}",
            t2)
        self.assertEqual(pinned.status_code, 200)
        self.assertEqual(pinned.headers["X-Outcomes-Returned"], "6")
        self.assertEqual(pinned.headers["X-Outcomes-Since"], pin)
        self.assertIn(boundary_ts, pinned.get_data(as_text=True))


class JournalCsvPinProbeTests(_DbCase):
    """Same shape on the journal side: the pinned CSV keeps
    the boundary cycle the unpinned one loses after the gap."""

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

    def test_pinned_csv_keeps_boundary_record_after_gap(self):
        t1 = datetime.now(timezone.utc)
        t2 = t1 + timedelta(seconds=8)
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            self.folder = folder
            self._boundary_journal(t1, folder)
            first = self._get("?window=24h", t1)
            self.assertEqual(first.status_code, 200, first.data)
            self.assertEqual(first.get_json()["total"], 6)
            pin = first.get_json()["filter"]["since_utc"]
            self.assertEqual(
                pin, (t1 - timedelta(hours=24)).isoformat())
            # Unpinned CSV at t2: the boundary cycle aged out.
            unpinned = self._get("?format=csv&window=24h", t2)
            self.assertEqual(unpinned.status_code, 200)
            self.assertEqual(unpinned.headers["X-Journal-Returned"],
                             "5")
            self.assertNotIn("boundary",
                             unpinned.get_data(as_text=True))
            # Pinned CSV at t2: all six cycles, boundary included.
            pinned = self._get(
                "?format=csv&window=24h&since_utc="
                f"{quote(pin, safe='')}", t2)
            self.assertEqual(pinned.status_code, 200)
            self.assertEqual(pinned.headers["X-Journal-Returned"],
                             "6")
            self.assertEqual(pinned.headers["X-Journal-Since"], pin)
            self.assertIn("boundary", pinned.get_data(as_text=True))


_JOURNAL_MOUNT = r"""
const fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync(__SRC__,'utf8');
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
  localStorage:{getItem:(k)=>k==='xau-journal-window'?__WINDOW__:null,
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
  const afterFirstPage=els['journal-download'].href;
  els['journal-load-older']._handlers.click();
  await new Promise(r=>setTimeout(r,50));
  els['journal-load-older']._handlers.click();
  await new Promise(r=>setTimeout(r,50));
  console.log(JSON.stringify({urls:fetchUrls,
    downloadHrefAfterFirstPage:afterFirstPage,
    downloadHrefAfterPaging:els['journal-download'].href}));
})();
""" .replace("__SRC__", json.dumps(str(ROOT / "static"
                                        / "journal_panel.js")))


class JournalPanelCsvMountTests(unittest.TestCase):
    def _mount(self, stored_window):
        src = _JOURNAL_MOUNT.replace(
            "__WINDOW__", json.dumps(stored_window))
        result = subprocess.run(["node", "-e", src],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_download_href_carries_pin_once_known(self):
        out = self._mount("24h")
        enc = "since_utc=2026-12-15T10%3A00%3A00%2B00%3A00"
        # The first-page response pins the bound; the download
        # link is re-pointed with it before any paging click.
        self.assertIn(enc, out["downloadHrefAfterFirstPage"])
        self.assertIn("window=24h",
                      out["downloadHrefAfterFirstPage"])
        # It stays pinned across the paging clicks.
        self.assertIn(enc, out["downloadHrefAfterPaging"])
        self.assertIn("format=csv", out["downloadHrefAfterPaging"])

    def test_unwindowed_download_carries_no_pin(self):
        out = self._mount(None)
        self.assertNotIn("since_utc=",
                         out["downloadHrefAfterFirstPage"])
        self.assertNotIn("since_utc=",
                         out["downloadHrefAfterPaging"])
        self.assertIn("format=csv", out["downloadHrefAfterPaging"])


_OUTCOMES_MOUNT = r"""
const fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync(__SRC__,'utf8');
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
for(const id of ['webhook-panel','webhook-summary','webhook-detail',
  'webhook-outcomes','webhook-outcomes-note','webhook-outcome-list',
  'webhook-scope','webhook-outcomes-show-more',
  'webhook-outcomes-download'])els[id]=makeEl(id);
const PIN='2026-12-15T10:00:00+00:00';
function recentPayload(){
  const payload={scope:'scanner_and_web',available:true,exists:true,
    records:[{ts_utc:'2026-12-15T11:00:00+00:00',
      event:'cycle_recovered',outcome:'delivered',
      host:'hooks.example.com',process:'web',error:null,reason:null}],
    count:20,total:250,corrupt:0,truncated:false,limit:20,offset:0};
  if(__WINDOWED__){payload.window='24h';payload.since_utc=PIN;}
  return payload;
}
const fetchUrls=[];
const sandbox={console,setInterval:()=>0,setTimeout,URL,URLSearchParams,
  Date,JSON,Math,Number,Array,Object,Promise,
  document:{readyState:'complete',
    getElementById:(id)=>els[id]||null,addEventListener(){},
    createElement:(tag)=>makeEl(tag)},
  window:{addEventListener(){}},
  localStorage:{getItem:(k)=>k==='xau-outcomes-window'?__WINDOW__:null,
    setItem(){}},
  fetch:async(url)=>{
    fetchUrls.push(url);
    if(url.indexOf('/api/system/status')===0)
      return {ok:true,json:async()=>({webhook:null})};
    return {ok:true,json:async()=>recentPayload()};
  }};
sandbox.window.document=sandbox.document;
vm.createContext(sandbox);
vm.runInContext(src,sandbox);
(async()=>{
  await new Promise(r=>setTimeout(r,50));
  const afterFirstPage=els['webhook-outcomes-download'].href;
  els['webhook-outcomes-show-more']._handlers.click();
  await new Promise(r=>setTimeout(r,50));
  els['webhook-outcomes-show-more']._handlers.click();
  await new Promise(r=>setTimeout(r,50));
  console.log(JSON.stringify({urls:fetchUrls,
    downloadHrefAfterFirstPage:afterFirstPage,
    downloadHrefAfterPaging:els['webhook-outcomes-download'].href}));
})();
""" .replace("__SRC__", json.dumps(str(ROOT / "static"
                                        / "webhook_status.js")))


class OutcomesPanelCsvMountTests(unittest.TestCase):
    def _mount(self, stored_window):
        src = (_OUTCOMES_MOUNT
               .replace("__WINDOW__", json.dumps(stored_window))
               .replace("__WINDOWED__",
                        "true" if stored_window else "false"))
        result = subprocess.run(["node", "-e", src],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_download_href_carries_pin_once_known(self):
        out = self._mount("24h")
        enc = "since_utc=2026-12-15T10%3A00%3A00%2B00%3A00"
        # The first-page response pins the bound; the download
        # link is re-pointed with it before any paging click.
        self.assertIn(enc, out["downloadHrefAfterFirstPage"])
        self.assertIn("window=24h",
                      out["downloadHrefAfterFirstPage"])
        # It stays pinned across the paging clicks.
        self.assertIn(enc, out["downloadHrefAfterPaging"])
        self.assertIn("format=csv", out["downloadHrefAfterPaging"])

    def test_unwindowed_download_carries_no_pin(self):
        out = self._mount(None)
        self.assertNotIn("since_utc=",
                         out["downloadHrefAfterFirstPage"])
        self.assertNotIn("since_utc=",
                         out["downloadHrefAfterPaging"])
        self.assertIn("format=csv", out["downloadHrefAfterPaging"])


class PanelWiringTests(unittest.TestCase):
    def test_journal_download_passes_the_pin(self):
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        self.assertIn(
            "buildCyclesCsvUrl(filterState,filterWindow,"
            "pinnedSinceUtc)", js)

    def test_outcomes_download_passes_the_pin(self):
        js = (ROOT / "static" / "webhook_status.js").read_text(
            encoding="utf-8")
        self.assertIn(
            "buildOutcomesCsvUrl(filterEvent,filterWindow,"
            "pinnedSinceUtc)", js)
