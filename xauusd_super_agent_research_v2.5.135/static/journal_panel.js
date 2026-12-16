/* Scan journal panel (v2.5.142, FE2; journal paging
   v2.5.158 Bundle B). Display-only; GET only.
   Renders the web research DB's scan-cycle journal — the states the
   v2.5.137–140 lease/recovery machinery writes — from
   /api/system/cycles. It mutates nothing and approves nothing. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.XauJournalPanel=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const RECOVERY_CAPTION='Finished after a restart — its heartbeat had expired, and the completed result was kept.';
 const EMPTY_MESSAGE='No scan cycles recorded yet — the journal fills as the scanner runs.';
 /* v2.5.149: exact-state filter chips. The vocabulary mirrors
    database.JOURNAL_STATES; '' means unfiltered. Filtering only
    narrows the read — a filtered row keeps its true state label. */
 const FILTER_STATES=Object.freeze(['','committed','committed_after_recovery','recovered_incomplete','staged']);
 /* v2.5.150 Bundle C: time-window chips. The vocabulary mirrors
    database.JOURNAL_WINDOWS; '' means all time. The window bounds
    when a cycle started; it never rewrites a cycle's state. */
 const FILTER_WINDOWS=Object.freeze(['','24h','7d','30d']);
 const WINDOW_LABELS=Object.freeze({'24h':'last 24 hours','7d':'last 7 days','30d':'last 30 days'});
 function windowLabel(window){
  return FILTER_WINDOWS.includes(window)&&window?WINDOW_LABELS[window]:'';
 }
 function buildCyclesUrl(state,limit,window,trends,offset,sinceUtc){
  const params=new URLSearchParams();
  if(FILTER_STATES.includes(state)&&state)params.set('state',state);
  if(FILTER_WINDOWS.includes(window)&&window)params.set('window',window);
  /* v2.5.155 Bundle A (audit M1): trends is asked for only when
     the caller says so — the server computes the aggregation
     only on ?trends=1, so the 30s row poll pays no scan. */
  if(trends)params.set('trends','1');
  const n=Number.isSafeInteger(limit)?Math.max(1,Math.min(limit,500)):20;
  params.set('limit',String(n));
  /* v2.5.158 Bundle B: ?offset= pages past the 500-row cap.
     Only a safe non-negative integer rides along; anything
     else is the first page, never a guessed offset. */
  const off=Number.isSafeInteger(offset)&&offset>0?offset:0;
  if(off>0)params.set('offset',String(off));
  /* v2.5.160 Bundle A: ?since_utc= pins the window bound
     across pages — the first page's echoed since_utc passed
     back on later fetches, so a boundary record cannot age
     out between pages. Only a parseable stamp rides along,
     and only past the first page; anything else is the first
     page's fresh bound, never a guessed one. */
  if(off>0&&typeof sinceUtc==='string'
     &&Number.isFinite(Date.parse(sinceUtc)))params.set('since_utc',sinceUtc);
  return '/api/system/cycles?'+params.toString();
 }
 /* v2.5.151 Bundle C: CSV download of the same filtered journal.
    The export asks for the route's 500-row cap (not the 20 rows the
    panel displays); the server marks any truncation in the file, so
    the download never silently passes off a capped slice as the
    whole journal. Bogus filter values drop out exactly as in
    buildCyclesUrl — the link can only carry validated vocabulary. */
 function buildCyclesCsvUrl(state,window,sinceUtc){
  const params=new URLSearchParams();
  params.set('format','csv');
  if(FILTER_STATES.includes(state)&&state)params.set('state',state);
  if(FILTER_WINDOWS.includes(window)&&window)params.set('window',window);
  /* v2.5.161 Bundle A: the download carries the active pin —
     the same guard as buildCyclesUrl, minus the offset (a
     download is the first page of the selection). Without it
     the file re-resolves the window at download time and can
     disagree with the view it was downloaded from — a
     boundary record aged out between the view and the
     download. Only a parseable stamp rides along, and only
     with a window (the route 400s a pin without one). */
  if(FILTER_WINDOWS.includes(window)&&window
     &&typeof sinceUtc==='string'
     &&Number.isFinite(Date.parse(sinceUtc)))params.set('since_utc',sinceUtc);
  params.set('limit','500');
  return '/api/system/cycles?'+params.toString();
 }
 /* v2.5.150 L2: refresh race guard. Each refresh takes a sequence
    token; only the latest token may render, so a slow earlier
    response cannot overwrite a later filter's rows. */
 function createRefreshGuard(){
  let sequence=0;
  return Object.freeze({
   next(){sequence+=1;return sequence;},
   isCurrent(token){return token===sequence;}
  });
 }
 /* v2.5.150 L2: the filter persists across reload (localStorage,
    like the theme/workspace preferences), validated against the
    known vocabulary — a stale or tampered value resets to All. */
 const FILTER_STORAGE_KEY='xau-journal-filter';
 function storedFilterState(value){
  return FILTER_STATES.includes(value)?value:'';
 }
 const WINDOW_STORAGE_KEY='xau-journal-window';
 function storedFilterWindow(value){
  return FILTER_WINDOWS.includes(value)?value:'';
 }
 /* Human description of the active filters, '' when unfiltered —
    the summary/empty wording keys off this so the label can never
    disagree with the request that produced the rows. */
 function filterDescription(state,window){
  const parts=[];
  if(state&&FILTER_STATES.includes(state))parts.push(stateInfo(state,null,300).label);
  const label=windowLabel(window);
  if(label)parts.push(label);
  return parts.join(' · ');
 }
 function emptyMessage(state,window){
  const description=filterDescription(state,window);
  if(!description)return EMPTY_MESSAGE;
  return 'No cycles match this filter ('+description+') in the journal.';
 }
 /* v2.5.152 Bundle A (audit B-I3): a future-dated heartbeat
    (forward-then-corrected clock) keeps its negative age instead
    of clamping to a reassuring '0s ago' — the panel says
    'future-dated' so the wedge is visible, matching the windowed
    reads that exclude such rows. */
 function heartbeatAgeSeconds(heartbeatUtc,nowMs){
  const t=Date.parse(heartbeatUtc);
  if(!Number.isFinite(t)||!Number.isFinite(nowMs))return null;
  return (nowMs-t)/1000;
 }
 function formatAge(seconds){
  if(seconds===null||!Number.isFinite(seconds))return '—';
  if(seconds<0)return 'future-dated';
  if(seconds<60)return Math.floor(seconds)+'s ago';
  if(seconds<3600)return Math.floor(seconds/60)+'m ago';
  if(seconds<86400)return Math.floor(seconds/3600)+'h ago';
  return Math.floor(seconds/86400)+'d ago';
 }
 /* Every journal state gets a chip: a text label (never colour alone)
    and a tone that maps to design tokens in journal_panel.css. A staged
    cycle whose heartbeat is older than the lease is shown stale —
    that is exactly the condition recover_cycles() reaps on. */
 function stateInfo(state,ageSeconds,leaseSeconds){
  const lease=Number.isFinite(leaseSeconds)&&leaseSeconds>0?leaseSeconds:300;
  switch(state){
   case 'committed':return{label:'Committed',tone:'ok'};
   case 'committed_after_recovery':return{label:'Committed after recovery',tone:'warn'};
   case 'recovered_incomplete':return{label:'Recovered incomplete',tone:'warn'};
   case 'staged':
    if(ageSeconds!==null&&ageSeconds<0)return{label:'Staged — heartbeat future-dated',tone:'warn'};
    if(ageSeconds!==null&&ageSeconds>lease)return{label:'Staged — heartbeat stale',tone:'warn'};
    return{label:'In progress',tone:'muted'};
   default:return{label:String(state||'Unknown'),tone:'muted'};
  }
 }
 /* v2.5.152 Bundle C: total + by-state line. total matches BOTH
    filters; by_state respects the window only (the state chip is
    ignored there), so the wording names that scope instead of
    letting the breakdown look filtered. Counts are validated as
    non-negative safe integers — a malformed payload renders no
    line rather than invented numbers. Zero counts render: an
    empty journal says 0, honestly. */
 const SUMMARY_STATES=Object.freeze([['committed','committed'],['committed_after_recovery','committed after recovery'],['recovered_incomplete','recovered incomplete'],['staged','in progress'],['other','other state']]);
 function summaryLine(data,state,window){
  if(!data||typeof data!=='object')return '';
  const summary=data.summary;
  if(!Number.isSafeInteger(data.total)||data.total<0||!summary||typeof summary!=='object'||!summary.by_state||typeof summary.by_state!=='object')return '';
  const parts=[];
  for(const [key,label] of SUMMARY_STATES){
   const value=summary.by_state[key];
   if(value===undefined&&key==='other')continue;
   if(!Number.isSafeInteger(value)||value<0)return '';
   if(key==='other'&&value===0)continue;
   parts.push(value+' '+label);
  }
  const shown=Array.isArray(data.cycles)?data.cycles.length:0;
  const scope=windowLabel(window)?'in the '+windowLabel(window):'all time';
  const ignored=state&&FILTER_STATES.includes(state)?'; state filter ignored for this breakdown':'';
  /* v2.5.158 Bundle B: the filter block echoes the ?offset=
     page the rows were served under (absent on older
     payloads, read as the first page); a page whose rows do
     not fit inside the total renders no line rather than
     invented numbers. A page past the first names its slice
     ("rows 21–40"), never a bare "showing 20" that reads as
     the first page; an empty out-of-range page says so. */
  const rawOffset=data.filter&&typeof data.filter==='object'?data.filter.offset:undefined;
  const offset=rawOffset===undefined?0:rawOffset;
  if(!Number.isSafeInteger(offset)||offset<0
     ||(shown>0&&data.total<offset+shown))return '';
  let shownText;
  if(offset>0){
   shownText=shown>0?'showing rows '+(offset+1)+'–'+(offset+shown):'showing no rows at offset '+offset;
  }else{
   shownText='showing '+shown;
  }
  return data.total+(data.total===1?' cycle matches':' cycles match')+' the current filters ('+shownText+'). By state ('+scope+ignored+'): '+parts.join(', ')+'.';
 }
 /* v2.5.158 Bundle B: "Load older cycles" is offered while
    offset + shown < total — the SQL OFFSET pages the whole
    matching set, so there is no cap to stop at. A malformed
    payload offers nothing, never a pager into invented rows. */
 function moreCyclesAvailable(data){
  if(!data||typeof data!=='object'||!Array.isArray(data.cycles)
     ||!Number.isSafeInteger(data.total)||data.total<0)return false;
  const rawOffset=data.filter&&typeof data.filter==='object'?data.filter.offset:undefined;
  const offset=rawOffset===undefined?0:rawOffset;
  if(!Number.isSafeInteger(offset)||offset<0
     ||(data.cycles.length>0&&data.total<offset+data.cycles.length))return false;
  const rawLimit=data.filter&&typeof data.filter==='object'?data.filter.limit:undefined;
  if(rawLimit!==undefined&&(!Number.isSafeInteger(rawLimit)||rawLimit<1||rawLimit>500))return false;
  return offset+data.cycles.length<data.total;
 }
 /* v2.5.153 Bundle C: trend line (audit F3). Each served window is
    shown against the prior window of the same length, plus the
    current ready/withheld run — all from summary.trends, computed
    over every served window regardless of the selected filter, so
    the wording never claims the trend follows the chips. Counts
    are validated as non-negative safe integers; a malformed
    payload renders no line rather than invented numbers.
    v2.5.157 Bundle A (audit L1): each window also shows its
    ready/withheld split from the same by-state bucket the
    digest and the doctor already render — ready is committed +
    committed_after_recovery, withheld is recovered_incomplete +
    staged, anything outside the vocabulary counts under "other"
    and is named, never echoed — so the panel is no longer the
    odd one out of the three surfaces. A malformed bucket
    renders no line, as before. */
 const TREND_WINDOWS=Object.freeze(['24h','7d','30d']);
 const TREND_WINDOW_LABELS=Object.freeze({'24h':'last 24 hours','7d':'last 7 days','30d':'last 30 days'});
 const TREND_SPLIT_STATES=Object.freeze(['committed','committed_after_recovery','recovered_incomplete','staged']);
 function trendLine(trends){
  if(!trends||typeof trends!=='object')return '';
  const windows=trends.windows,streaks=trends.streaks;
  if(!windows||typeof windows!=='object'||!streaks||typeof streaks!=='object')return '';
  const parts=[];
  for(const key of TREND_WINDOWS){
   const w=windows[key];
   if(!w||typeof w!=='object')return '';
   if(!Number.isSafeInteger(w.current_total)||w.current_total<0||!Number.isSafeInteger(w.prior_total)||w.prior_total<0)return '';
   const bucket=w.current;
   if(!bucket||typeof bucket!=='object')return '';
   const counts=[];
   for(const name of TREND_SPLIT_STATES){
    const value=bucket[name];
    if(!Number.isSafeInteger(value)||value<0)return '';
    counts.push(value);
   }
   const other=bucket.other===undefined?0:bucket.other;
   if(!Number.isSafeInteger(other)||other<0)return '';
   const ready=counts[0]+counts[1],withheld=counts[2]+counts[3];
   let part=TREND_WINDOW_LABELS[key]+': '+w.current_total+' cycles ('+ready+' ready, '+withheld+' withheld';
   if(other>0)part+=', '+other+' in an unrecognised state';
   part+='; prior '+w.prior_total+')';
   parts.push(part);
  }
  if(!Number.isSafeInteger(streaks.ready)||streaks.ready<0||!Number.isSafeInteger(streaks.withheld)||streaks.withheld<0)return '';
  /* v2.5.154 Bundle A (audit L1): the streak is bounded to the
     longest served window (30d), and streak_newest_age_seconds
     says how old its newest row is. A run whose newest row is
     over a day old is the latest run, not a current one — the
     panel says so instead of calling a stale run current. A
     missing or malformed age renders no line rather than
     invented wording. v2.5.155 Bundle A (audit I2): that now
     holds for a missing age too — a run with no age renders no
     line at all, not "Current run". The genuine server always
     sends an age when a run exists, so a missing age means a
     tampered or mismatched payload. A missing age with no run
     is fine: "No current run." claims nothing about an age. */
  const age=trends.streak_newest_age_seconds===undefined?null:trends.streak_newest_age_seconds;
  if(age!==null&&(!Number.isSafeInteger(age)||age<0))return '';
  if((streaks.ready>0||streaks.withheld>0)&&age===null)return '';
  /* v2.5.157 Bundle A (audit L3): when the newest cycle the
     streak walk sees is in an unrecognised state, the run is
     broken by it — say so instead of a bare "No current run."
     The flag is absent on older payloads, which render the old
     wording; a present non-boolean flag is malformed and
     renders no line. A run that exists is rendered as before:
     the flag can only be set when no run started. */
  const broken=trends.streak_broken_by_unknown;
  if(broken!==undefined&&typeof broken!=='boolean')return '';
  let run='No current run.';
  if(streaks.ready>0||streaks.withheld>0){
   const kind=streaks.ready>0?'ready':'withheld';
   const count=streaks.ready>0?streaks.ready:streaks.withheld;
   const label=(age!==null&&age>86400)?'Latest run':'Current run';
   run=label+': '+count+' '+kind+' in a row.';
   if(label==='Latest run')run+=' (newest cycle '+formatAge(age)+').';
  }else if(broken===true){
   run='No current run — the newest cycle is in an unrecognised state.';
  }
  let line='Trends (each window vs the prior window of the same length): '+parts.join('; ')+'. '+run;
  /* v2.5.155 Bundle A (audit L2): excluded counts only the
     future/unparseable rows the bounded read sees — rows
     outside the served windows are not counted — so the
     wording says so instead of reading as a whole-journal
     count. */
  if(Number.isSafeInteger(trends.excluded)&&trends.excluded>0)line+=' ('+trends.excluded+' future-dated or unreadable row(s) excluded from trends within the served windows.)';
  return line;
 }
 /* v2.5.159 Bundle A (audit L1): the first row of the served
    page is the latest cycle only on the first page (offset 0).
    On a later page list[0] is the newest row of that page, so
    the label says so — "First row on this page" — instead of
    calling row 21 the latest cycle. The recovery caption is
    likewise page-scoped: on the first page it is the plain
    caption; on a later page it says the recovery it names is
    on this page, so a recovery in rows 1–20 is never implied
    by a page-2 caption. A bogus offset reads as the first
    page, never a guessed page. */
 function summarise(cycles,nowMs,leaseSeconds,offset){
  const list=Array.isArray(cycles)?cycles:[];
  const lease=Number.isFinite(leaseSeconds)&&leaseSeconds>0?leaseSeconds:300;
  const off=Number.isSafeInteger(offset)&&offset>0?offset:0;
  const latestLabel=off===0?'Latest cycle':'First row on this page';
  let caption='';
  for(const c of list)if(c&&c.state==='committed_after_recovery'){caption=off===0?RECOVERY_CAPTION:'On this page — '+RECOVERY_CAPTION;break;}
  if(!list.length)return{empty:true,latest:null,heartbeatAge:null,lease:lease,caption:caption,latestLabel:latestLabel};
  const latest=list[0];
  const age=heartbeatAgeSeconds(latest.heartbeat_utc,nowMs);
  return{empty:false,latest:latest,heartbeatAge:age,lease:lease,caption:caption,latestLabel:latestLabel};
 }
 function mount(){
  const panel=document.getElementById('journal-panel');
  if(!panel)return;
  const summary=document.getElementById('journal-summary'),rows=document.getElementById('journal-rows'),
        empty=document.getElementById('journal-empty'),caption=document.getElementById('journal-caption'),
        leaseEl=document.getElementById('journal-lease');
  if(!summary||!rows||!empty||!caption)return;
  let stopped=false;
  let filterState='';
  try{filterState=storedFilterState(localStorage.getItem(FILTER_STORAGE_KEY));}catch(error){filterState='';}
  let filterWindow='';
  try{filterWindow=storedFilterWindow(localStorage.getItem(WINDOW_STORAGE_KEY));}catch(error){filterWindow='';}
  const guard=createRefreshGuard();
  /* v2.5.155 Bundle A (audit M1): trends is a slow-moving
     aggregate, so the panel asks for it only on the first
     refresh and every fourth one after that — every 2 minutes
     against the 30s row poll — and keeps the last fetched
     aggregate for up to 5 minutes so the line does not flicker
     in and out between trends fetches. Older than that it
     drops rather than going stale. */
  let refreshCount=0;
  let lastTrends=null,lastTrendsAt=0;
  /* v2.5.158 Bundle B: paging past the 500-row cap. The first
     page is the 20-row preview; "Load older cycles" expands to
     the 500-row cap, and each later click advances the offset
     by the rows just shown, so a partial page never skips or
     repeats a row. Changing either filter resets to the first
     page.
     v2.5.159 Bundle A (audit L1): the first click expands at
     offset 0 — the 500-row page is a superset of the 20-row
     preview, exactly as the outcomes panel already does — so
     the newest 20 rows stay on screen and the summary's
     "Latest cycle" still describes list[0]. The old shape
     fetched offset 20 and replaceChildren() dropped rows
     1–20, while summarise() still called row 21 the latest. */
  let journalExpanded=false,journalOffset=0,lastCyclesCount=0;
  /* v2.5.160 Bundle A: the window bound pinned from the
     latest first-page response — the panel passes it back as
     ?since_utc= on later page fetches, so a boundary record
     cannot age out between pages. Cleared whenever the
     filters change; null means unwindowed or not yet read. */
  let pinnedSinceUtc=null;
  const loadOlder=document.getElementById('journal-load-older');
  /* Both chip groups share the wiring: validated value, aria-pressed
     on exactly the active chip, persisted choice, then refresh —
     the refresh guard makes a slow earlier response harmless. */
  function wireChips(selector,datasetKey,validate,storageKey,get,set){
   const buttons=panel.querySelectorAll(selector);
   for(const btn of buttons){
    btn.setAttribute('aria-pressed',String(btn.dataset[datasetKey]===get()));
    btn.addEventListener('click',()=>{
     set(validate(btn.dataset[datasetKey]));
     for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset[datasetKey]===get()));
     try{localStorage.setItem(storageKey,get());}catch(error){}
     refresh();
    });
   }
  }
  /* The download link mirrors the current (possibly restored)
     filter selection; it is re-pointed synchronously on every chip
     change, before the refresh fetch, so it can never lag behind
     the selection the chips show — no race with the row refresh. */
  const download=document.getElementById('journal-download');
  function syncDownload(){
   if(download)download.href=buildCyclesCsvUrl(filterState,filterWindow,pinnedSinceUtc);
  }
  wireChips('[data-journal-state]','journalState',storedFilterState,FILTER_STORAGE_KEY,()=>filterState,value=>{filterState=value;journalExpanded=false;journalOffset=0;pinnedSinceUtc=null;syncDownload();});
  wireChips('[data-journal-window]','journalWindow',storedFilterWindow,WINDOW_STORAGE_KEY,()=>filterWindow,value=>{filterWindow=value;journalExpanded=false;journalOffset=0;pinnedSinceUtc=null;syncDownload();});
  syncDownload();
  if(loadOlder)loadOlder.addEventListener('click',()=>{
   /* First click expands to the route's 500-row cap at
      offset 0; later clicks page past it with ?offset=. The
      offset advances by the rows just shown (a zero-row page
      does not move it). */
   if(!journalExpanded){journalExpanded=true;journalOffset=0;}
   else if(lastCyclesCount>0)journalOffset+=lastCyclesCount;
   refresh();
  });
  async function refresh(){
   if(stopped)return;
   const token=guard.next();
   const requestedFilter=filterState;
   const requestedWindow=filterWindow;
   refreshCount+=1;
   const wantTrends=refreshCount%4===1;
   let data=null;
   try{
    const response=await fetch(buildCyclesUrl(requestedFilter,journalExpanded?500:20,requestedWindow,wantTrends,journalExpanded?journalOffset:0,journalExpanded&&journalOffset>0?pinnedSinceUtc:null),{method:'GET',cache:'no-store'});
    if(response.ok)data=await response.json();
   }catch(error){data=null;}
   if(stopped||!guard.isCurrent(token))return;
   const now=Date.now();
   if(!data||!Array.isArray(data.cycles)){
    summary.textContent='Scan journal unavailable. The journal is read from the research database; check the app connection.';
    rows.replaceChildren();empty.hidden=true;caption.hidden=true;
    if(loadOlder)loadOlder.hidden=true;
    return;
   }
   /* v2.5.160 Bundle A: a first-page response (re)pins the
      window bound from the filter block it echoes — later
      page fetches pass it back, so the window cannot move
      under the pager. Unwindowed first pages clear the pin. */
   if(!(journalExpanded&&journalOffset>0)){
    const echoed=data.filter&&typeof data.filter==='object'?data.filter.since_utc:undefined;
    pinnedSinceUtc=(requestedWindow&&typeof echoed==='string'
      &&Number.isFinite(Date.parse(echoed)))?echoed:null;
    /* v2.5.161 Bundle A: the download link is re-pointed
       once the pin is known, so the file covers the same
       pinned window as the rows on screen. */
    syncDownload();
   }
   lastCyclesCount=data.cycles.length;
   if(loadOlder)loadOlder.hidden=!moreCyclesAvailable(data);
   const lease=Number.isFinite(data.lease_seconds)?data.lease_seconds:300;
   if(leaseEl)leaseEl.textContent='Heartbeat lease '+lease+'s';
   const view=summarise(data.cycles,now,lease,journalExpanded?journalOffset:0);
   const description=filterDescription(requestedFilter,requestedWindow);
   const counts=summaryLine(data,requestedFilter,requestedWindow);
   if(data.summary&&data.summary.trends){lastTrends=data.summary.trends;lastTrendsAt=now;}
   const trends=(lastTrends&&now-lastTrendsAt<=300000)?trendLine(lastTrends):'';
   if(view.empty){
    summary.textContent=(description?'No cycles match this filter.':'No cycles yet.')+(counts?' '+counts:'')+(trends?' '+trends:'');
    rows.replaceChildren();empty.hidden=false;empty.textContent=emptyMessage(requestedFilter,requestedWindow);caption.hidden=true;
    return;
   }
   empty.hidden=true;
   const info=stateInfo(view.latest.state,view.heartbeatAge,lease);
   summary.textContent=view.latestLabel+': '+info.label+' · heartbeat '+(view.heartbeatAge===null?'unknown':formatAge(view.heartbeatAge))+(description?' (filtered: '+description+')':'')+'.'+(counts?' '+counts:'')+(trends?' '+trends:'');
   rows.replaceChildren();
   for(const c of data.cycles){
    const age=heartbeatAgeSeconds(c.heartbeat_utc,now);
    const ci=stateInfo(c.state,age,lease);
    const tr=document.createElement('tr');
    const started=document.createElement('td');started.textContent=String(c.started_utc||'—').replace('T',' ').slice(0,19);
    const state=document.createElement('td');
    const chip=document.createElement('span');chip.className='journal-chip';chip.dataset.tone=ci.tone;chip.textContent=ci.label;
    state.append(chip);
    const scans=document.createElement('td');scans.textContent=String(Number.isSafeInteger(c.scan_count)?c.scan_count:'—');
    const beat=document.createElement('td');beat.textContent=formatAge(age);
    tr.append(started,state,scans,beat);rows.append(tr);
   }
   if(view.caption){caption.textContent=view.caption;caption.hidden=false;}
   else caption.hidden=true;
  }
  refresh();
  const timer=setInterval(refresh,30000);
  window.addEventListener('beforeunload',()=>{stopped=true;clearInterval(timer);},{once:true});
 }
 if(typeof document!=='undefined'&&document.getElementById){
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount);
  else mount();
 }
 return Object.freeze({RECOVERY_CAPTION,EMPTY_MESSAGE,FILTER_STATES,FILTER_STORAGE_KEY,FILTER_WINDOWS,WINDOW_STORAGE_KEY,buildCyclesUrl,buildCyclesCsvUrl,createRefreshGuard,storedFilterState,storedFilterWindow,windowLabel,filterDescription,emptyMessage,heartbeatAgeSeconds,formatAge,stateInfo,summarise,summaryLine,moreCyclesAvailable,trendLine});
});
