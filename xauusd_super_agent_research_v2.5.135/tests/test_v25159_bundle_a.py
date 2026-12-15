"""v2.5.159 Bundle A — journal panel paging honesty (audit L1).

The v2.5.158 journal pager had a live-reproduced mislabel: the
first "Load older cycles" click fetched limit=500&offset=20 and
replaceChildren() rendered only rows 21–520, losing rows 1–20,
while summarise() still called list[0] the "Latest cycle" — the
summary flipped to a 2h-old staged cycle while the true latest
(Committed, 5s ago) was hidden. The outcomes panel already had
the correct shape (first click expands at offset 0), and the
journal panel now mirrors it:

- First expanded fetch is limit=500 at offset 0, a superset of
  the 20-row preview; later clicks advance by the rows shown.
- "Latest cycle" is claimed only when the served page starts
  at offset 0; on a later page the summary says "First row on
  this page". The recovery caption is likewise plain on the
  first page and explicitly page-scoped ("On this page — …")
  past it, so a recovery in rows 1–20 is never implied by a
  page-2 caption.
"""
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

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
function page(rows,offset,limit){
  return {cycles:rows,total:520,count:rows.length,lease_seconds:300,
    summary:{by_state:{committed:520,committed_after_recovery:0,
      recovered_incomplete:0,staged:0,other:0},
      by_state_scope:'all_time'},
    filter:{state:null,limit:limit,offset:offset,window:null,
      since_utc:null,trends:false}};
}
const preview=Array.from({length:20},(_,i)=>row('c'+(19-i),'committed',5000));
const expanded=Array.from({length:500},(_,i)=>row('c'+(499-i),'committed',5000));
const later=Array.from({length:20},(_,i)=>row('c'+(519-i),'committed',5000));
later[0]=row('c519','staged',2*3600*1000);
const fetchUrls=[];
const sandbox={console,setInterval:()=>0,setTimeout,URL,URLSearchParams,
  Date,JSON,Math,Number,Array,Object,Promise,
  document:{readyState:'complete',
    getElementById:(id)=>els[id]||null,addEventListener(){},
    createElement:(tag)=>makeEl(tag)},
  window:{addEventListener(){}},
  localStorage:{getItem:()=>null,setItem(){}},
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
  const afterFirst={url:fetchUrls[fetchUrls.length-1],
    summary:els['journal-summary'].textContent,
    rows:els['journal-rows'].appended.length};
  els['journal-load-older']._handlers.click();
  await new Promise(r=>setTimeout(r,50));
  console.log(JSON.stringify({afterFirst:afterFirst,
    afterSecond:{url:fetchUrls[fetchUrls.length-1],
      summary:els['journal-summary'].textContent}}));
})();
""" % json.dumps(str(ROOT / "static" / "journal_panel.js"))


class JournalPanelPagingHonestyTests(unittest.TestCase):
    def _mount(self):
        result = subprocess.run(["node", "-e", _MOUNT],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_first_expanded_fetch_is_offset_zero_superset(self):
        out = self._mount()
        first = out["afterFirst"]
        url = first["url"]
        self.assertIn("limit=500", url)
        self.assertNotIn("offset=", url)
        # The expanded page renders all 500 rows, so the preview's
        # newest 20 are still on screen, not dropped.
        self.assertEqual(first["rows"], 500)
        self.assertRegex(first["summary"], r"^Latest cycle: Committed")

    def test_later_page_names_its_first_row_not_the_latest(self):
        out = self._mount()
        second = out["afterSecond"]
        self.assertIn("limit=500&offset=500", second["url"])
        self.assertRegex(
            second["summary"],
            r"^First row on this page: Staged \u2014 heartbeat stale")
        self.assertNotIn("Latest cycle", second["summary"])

    def test_panel_source_no_longer_skips_the_preview(self):
        js = (ROOT / "static" / "journal_panel.js").read_text(
            encoding="utf-8")
        self.assertIn(
            "if(!journalExpanded){journalExpanded=true;"
            "journalOffset=0;}", js)
        self.assertNotIn("journalOffset=20", js)
        self.assertIn(
            "summarise(data.cycles,now,lease,"
            "journalExpanded?journalOffset:0)", js)
        self.assertIn("view.latestLabel", js)
