/* Webhook status block (v2.5.151 Bundle B; outcomes v2.5.152
   Bundle B; recent-outcomes list v2.5.153 Bundle B; window
   filter + show-more v2.5.155 Bundle B; outcomes paging
   v2.5.158 Bundle A). Display-only;
   GET only. Renders, from the existing /api/system/status route
   (no new route): the web app's own webhook configuration —
   configured or not, the host only (never the URL), and the
   enabled events — and the recorded outcome counts. The recent
   outcomes list reads the bounded GET /api/webhook/outcomes
   endpoint (newest first, limit 20, or 100 after "show more",
   then further 100-row pages past the cap with ?offset=).
   The scopes differ and are
   labelled as such: the configuration is the web process's
   environment only (a standalone scanner's --webhook-url /
   --webhook-events flags are separate and not shown, and
   setup_admitted is scanner-only), while recorded outcomes cover
   BOTH processes, which append to the same history file. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.XauWebhookStatus=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const SCOPE_NOTE='Configuration above: web app only (environment configuration). Scanner --webhook-url / --webhook-events flags are separate and not shown; setup_admitted is scanner-only and is never sent by the web app. Recorded outcomes cover both the scanner and the web app, which append to the same history file.';
 const EVENTS=Object.freeze(['setup_admitted','cycle_withheld','cycle_recovered']);
 const OUTCOME_EVENTS=Object.freeze(EVENTS.concat(['webhook_test','webhook']));
 const OUTCOMES=Object.freeze(['delivered','failed','skipped','suppressed']);
 const PROCESSES=Object.freeze(['scanner','web']);
 const REASONS=Object.freeze(['event_disabled','withheld_throttle','redirect_refused','not_deliverable']);
 /* v2.5.154 Bundle B: event filter chips for the recent-outcomes
    list. The vocabulary mirrors webhook_alerts.EVENT_VOCABULARY;
    '' means unfiltered. Filtering only narrows the read — a
    filtered record keeps its true event label, and the route
    echoes the filter so summariseRecentOutcomes can verify it. */
 const OUTCOME_FILTER_EVENTS=Object.freeze([''].concat(OUTCOME_EVENTS));
 const OUTCOME_EVENT_STORAGE_KEY='xau-outcomes-event';
 function storedOutcomeEvent(value){
  return OUTCOME_FILTER_EVENTS.includes(value)?value:'';
 }
 /* v2.5.155 Bundle B: time-window chips for the recent-outcomes
    list, the same 24h/7d/30d look-backs the journal offers;
    '' means all time. The vocabulary mirrors
    webhook_alerts.OUTCOME_WINDOWS; a stale or tampered stored
    value resets to All time, exactly as the event filter does. */
 const OUTCOME_FILTER_WINDOWS=Object.freeze(['','24h','7d','30d']);
 const OUTCOME_WINDOW_LABELS=Object.freeze({'24h':'last 24 hours','7d':'last 7 days','30d':'last 30 days'});
 const OUTCOME_WINDOW_STORAGE_KEY='xau-outcomes-window';
 function storedOutcomeWindow(value){
  return OUTCOME_FILTER_WINDOWS.includes(value)?value:'';
 }
 function windowLabel(window){
  return window?OUTCOME_WINDOW_LABELS[window]:'';
 }
 function buildOutcomesUrl(event,limit,window,offset,sinceUtc){
  const params=new URLSearchParams();
  if(OUTCOME_FILTER_EVENTS.includes(event)&&event)params.set('event',event);
  if(OUTCOME_FILTER_WINDOWS.includes(window)&&window)params.set('window',window);
  const n=Number.isSafeInteger(limit)?Math.max(1,Math.min(limit,100)):20;
  params.set('limit',String(n));
  /* v2.5.158 Bundle A: ?offset= pages past the 100-row cap.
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
  return '/api/webhook/outcomes?'+params.toString();
 }
 /* The export asks for the route's 100-row cap (not the 20 rows
    the panel displays); the server marks any truncation in the
    file, so the download never silently passes off a capped
    slice as the whole history. Bogus filter values drop out
    exactly as in buildOutcomesUrl. The window rides along, so
    the file covers the same windowed matching set as the list. */
 function buildOutcomesCsvUrl(event,window,sinceUtc){
  const params=new URLSearchParams();
  params.set('format','csv');
  if(OUTCOME_FILTER_EVENTS.includes(event)&&event)params.set('event',event);
  if(OUTCOME_FILTER_WINDOWS.includes(window)&&window)params.set('window',window);
  /* v2.5.161 Bundle A: the download carries the active pin —
     the same guard as buildOutcomesUrl, minus the offset (a
     download is the first page of the selection). Without it
     the file re-resolves the window at download time and can
     disagree with the view it was downloaded from — a
     boundary record aged out between the view and the
     download. Only a parseable stamp rides along, and only
     with a window (the route 400s a pin without one). */
  if(OUTCOME_FILTER_WINDOWS.includes(window)&&window
     &&typeof sinceUtc==='string'
     &&Number.isFinite(Date.parse(sinceUtc)))params.set('since_utc',sinceUtc);
  params.set('limit','100');
  return '/api/webhook/outcomes?'+params.toString();
 }
 function enabledEvents(webhook){
  if(!webhook||!Array.isArray(webhook.enabled_events))return null;
  const enabled=webhook.enabled_events.filter(name=>EVENTS.includes(name));
  /* A list carrying anything outside the known vocabulary is not
     a configuration this block can honestly summarise. */
  if(enabled.length!==webhook.enabled_events.length)return null;
  return EVENTS.filter(name=>enabled.includes(name));
 }
 function summariseStatus(webhook){
  const enabled=enabledEvents(webhook);
  if(!webhook||typeof webhook!=='object'||enabled===null
     ||typeof webhook.configured!=='boolean'
     ||typeof webhook.url_set!=='boolean'
     ||typeof webhook.events_valid!=='boolean'){
   return{state:'unavailable',headline:'Webhook status unavailable.',
          detail:'The web app did not report its webhook configuration; this is not a confirmed off state.'};
  }
  if(webhook.events_valid===false){
   return{state:'misconfigured',headline:'Webhook events misconfigured.',
          detail:'The event selection is invalid, so every webhook event stays off until it is fixed.'};
  }
  if(webhook.configured!==true){
   if(webhook.url_set){
    return{state:'misconfigured',headline:'Webhook URL not deliverable.',
           detail:'A webhook URL is set for the web app but cannot receive deliveries, so webhook alerts stay off until it is fixed. The URL is never shown here.'};
   }
   return{state:'off',headline:'Webhooks off for the web app.',
          detail:'No webhook URL is configured (off by default); nothing is sent. Events that would be enabled: '+(enabled.length?enabled.join(', '):'none')+'.'};
  }
  const host=typeof webhook.host==='string'&&webhook.host?webhook.host:null;
  if(host===null){
   return{state:'unavailable',headline:'Webhook status unavailable.',
          detail:'The web app reported webhooks configured without a host; this block will not guess.'};
  }
  return{state:'on',headline:'Webhooks on for the web app (host: '+host+').',
         detail:'Enabled events: '+(enabled.length?enabled.join(', '):'none')+'. The full URL is never shown.'};
 }
 function countMap(value,vocabulary){
  if(!value||typeof value!=='object'||Array.isArray(value))return null;
  const counts={};
  for(const name of vocabulary)counts[name]=0;
  for(const name of Object.keys(value)){
   if(!vocabulary.includes(name))return null;
   if(!Number.isInteger(value[name])||value[name]<0)return null;
   counts[name]=value[name];
  }
  return counts;
 }
 function validLast(last){
  if(last===null)return true;
  if(!last||typeof last!=='object'||Array.isArray(last))return false;
  /* Host only, exactly as recorded: anything URL-shaped (scheme,
     path or userinfo) is not a record this block will echo. */
  return typeof last.ts_utc==='string'&&last.ts_utc.length>0
   &&OUTCOME_EVENTS.includes(last.event)
   &&OUTCOMES.includes(last.outcome)
   &&PROCESSES.includes(last.process)
   &&typeof last.host==='string'&&last.host.length>0
   &&!/[\\/@\s]/.test(last.host)
   &&(last.error===null||(typeof last.error==='string'&&last.error.length<=64))
   &&(last.reason===null||REASONS.includes(last.reason));
 }
 function formatOutcome(record){
  /* One recorded outcome as a single line, host only — the same
     rendering the summary uses for its latest record, so the two
     cannot disagree about a record's shape. */
  return record.ts_utc.slice(0,19).replace('T',' ')+' UTC '
   +record.event+' outcome='+record.outcome+' (host: '+record.host+', '
   +record.process
   +(record.error?', '+record.error:record.reason?', '+record.reason:'')
   +')';
 }
 function summariseOutcomes(outcomes){
  const unavailable={state:'unavailable',
   text:'Recorded outcomes (scanner + web) unavailable — the outcome history could not be read; this is not a confirmed zero.'};
  if(!outcomes||typeof outcomes!=='object'||Array.isArray(outcomes)
     ||outcomes.scope!=='scanner_and_web'
     ||typeof outcomes.available!=='boolean'
     ||typeof outcomes.exists!=='boolean'
     ||typeof outcomes.truncated!=='boolean'
     ||!Number.isInteger(outcomes.total)||outcomes.total<0
     ||!Number.isInteger(outcomes.corrupt)||outcomes.corrupt<0
     ||!validLast(outcomes.last)){
   return unavailable;
  }
  if(outcomes.available!==true)return unavailable;
  const byOutcome=countMap(outcomes.by_outcome,OUTCOMES),
        byEvent=countMap(outcomes.by_event,OUTCOME_EVENTS),
        byProcess=countMap(outcomes.by_process,PROCESSES);
  if(byOutcome===null||byEvent===null||byProcess===null)return unavailable;
  let notes='';
  if(outcomes.corrupt>0){
   notes+=' '+outcomes.corrupt+' unreadable history line(s) were skipped and are not in these counts.';
  }
  if(outcomes.truncated){
   notes+=' The history file is larger than the bounded read cap, so these counts cover its newest tail only.';
  }
  if(!outcomes.exists){
   return{state:'empty',
    text:'No webhook outcomes recorded yet (scanner + web): no outcome history file exists — the normal state when webhooks are off or unused.'+notes};
  }
  if(outcomes.total===0){
   return{state:'empty',
    text:'No webhook outcomes recorded yet (scanner + web).'+notes};
  }
  const eventParts=OUTCOME_EVENTS.filter(name=>byEvent[name]>0)
   .map(name=>name+' '+byEvent[name]);
  let text='Recorded outcomes (scanner + web, all time): '+outcomes.total+' total — '
   +byOutcome.delivered+' delivered, '+byOutcome.failed+' failed, '
   +byOutcome.skipped+' skipped (event disabled), '
   +byOutcome.suppressed+' suppressed (throttle); by event: '
   +(eventParts.length?eventParts.join(', '):'none')
   +'; by process: '+byProcess.scanner+' scanner, '+byProcess.web+' web.';
  const last=outcomes.last;
  if(last)text+=' Latest: '+formatOutcome(last)+'.';
  return{state:'recorded',text:text+notes};
 }
 function summariseRecentOutcomes(payload,event,window){
  /* The /api/webhook/outcomes list, validated exactly as the
     summary is: scope, availability, counts and every record
     must match the whitelist, or the list is unavailable — never
     a partial or guessed rendering. items is null when there is
     no list to show, an array (possibly empty) otherwise.
     v2.5.154 Bundle B: the payload echoes the event filter it
     was served under (null when unfiltered); a list whose echo
     does not match the filter the panel asked for is
     unavailable, never rendered as the filtered list.
     v2.5.155 Bundle B: the same for the window echo — and, when
     windowed, every record's stamp must lie inside the echoed
     window [since_utc, now + 60s skew allowance]; a record
     outside it is a list this panel did not ask for, so the
     whole list is unavailable, never partially rendered. */
  const requested=event||null;
  const requestedWindow=window||null;
  const unavailable={state:'unavailable',
   note:'Recent outcomes (scanner + web) unavailable — the outcome history could not be read; this is not a confirmed zero.',
   items:null};
  if(!payload||typeof payload!=='object'||Array.isArray(payload)
     ||payload.scope!=='scanner_and_web'
     ||typeof payload.available!=='boolean'
     ||typeof payload.exists!=='boolean'
     ||typeof payload.truncated!=='boolean'
     ||!Number.isInteger(payload.count)||payload.count<0
     ||!Number.isInteger(payload.total)||payload.total<0
     ||payload.total<payload.count
     ||!Number.isInteger(payload.corrupt)||payload.corrupt<0
     ||!Number.isInteger(payload.limit)||payload.limit<1||payload.limit>100
     ||!Array.isArray(payload.records)
     ||payload.records.length!==payload.count
     ||!payload.records.every(record=>record!==null&&validLast(record))){
   return unavailable;
  }
  const echoed=payload.event===undefined?null:payload.event;
  if(echoed!==requested
     ||(echoed!==null&&!OUTCOME_EVENTS.includes(echoed)))return unavailable;
  /* v2.5.158 Bundle A: the payload echoes the ?offset= page
     it was served under (absent on older payloads, read as
     the first page); a page whose rows do not fit inside the
     total — offset + count past total — is a list this panel
     did not ask for, never rendered. */
  const offset=payload.offset===undefined?0:payload.offset;
  if(!Number.isSafeInteger(offset)||offset<0
     ||(payload.count>0&&payload.total<offset+payload.count))return unavailable;
  if(requested!==null
     &&!payload.records.every(record=>record.event===requested))return unavailable;
  const echoedWindow=payload.window===undefined?null:payload.window;
  if(echoedWindow!==requestedWindow
     ||(echoedWindow!==null&&!OUTCOME_FILTER_WINDOWS.includes(echoedWindow)))return unavailable;
  const echoedSince=payload.since_utc===undefined?null:payload.since_utc;
  if(requestedWindow===null){
   if(echoedSince!==null)return unavailable;
  }else{
   /* A windowed list must name the bound it was served under,
      as a parseable instant; without it the window claim cannot
      be checked against the records. */
   if(typeof echoedSince!=='string'||Number.isNaN(Date.parse(echoedSince)))return unavailable;
   const sinceMs=Date.parse(echoedSince),nowMs=Date.now()+60000;
   if(!payload.records.every(record=>{
    const tsMs=Date.parse(record.ts_utc);
    return !Number.isNaN(tsMs)&&tsMs>=sinceMs&&tsMs<=nowMs;
   }))return unavailable;
  }
  if(payload.available!==true)return unavailable;
  let notes='';
  if(payload.corrupt>0){
   notes+=' '+payload.corrupt+' unreadable history line(s) were skipped and are not in this list.';
  }
  if(payload.truncated){
   notes+=' The history file is larger than the bounded read cap, so this list covers its newest tail only.';
  }
  const windowNote=requestedWindow?' No outcomes in the '+windowLabel(requestedWindow)+'.':'';
  if(!payload.exists){
   return{state:'empty',
    note:'No webhook outcomes recorded yet (scanner + web): no outcome history file exists — the normal state when webhooks are off or unused.'+(requested?' No outcomes for event '+requested+'.':'')+windowNote+notes,
    items:[]};
  }
  if(payload.total===0){
   return{state:'empty',
    note:'No webhook outcomes recorded yet (scanner + web).'+(requested?' No outcomes for event '+requested+'.':'')+windowNote+notes,
    items:[]};
  }
  /* v2.5.158 Bundle A: a page past the first names its slice
     ("rows 101–200 of 950"), never a bare "newest 100 of 950"
     that reads as the first page; an empty out-of-range page
     says so instead of claiming the newest zero. */
  let shown;
  if(offset>0){
   shown=payload.count>0
    ?'showing rows '+(offset+1)+'–'+(offset+payload.count)+' of '+payload.total+' recorded outcomes'
    :'showing no rows at offset '+offset+' of '+payload.total+' recorded outcomes';
  }else if(payload.count<payload.total){
   shown='showing the newest '+payload.count+' of '+payload.total+' recorded outcomes';
  }else{
   shown='showing all '+payload.total+' recorded outcome'+(payload.total===1?'':'s');
  }
  return{state:'recorded',
   note:'Recent outcomes (scanner + web, newest first'+(requestedWindow?', '+windowLabel(requestedWindow):'')+(requested?', event '+requested:'')+') — '+shown+'.'+notes,
   items:payload.records.map(formatOutcome)};
 }
 /* v2.5.155 Bundle B: "show more" is offered only while the
    list is cut by the page size and more rows exist within the
    route's 100-row cap — the panel fetches limit=100 on demand,
    never past it; true pagination past 100 needs a tail-read
    redesign and is out of scope. A list already at the cap, or
    one showing everything it matched, has nothing more to show.
    v2.5.158 Bundle A: that premise was wrong — read_history()
    already holds the whole bounded tail, so ?offset= pages
    past the cap as a slice. "Load older" is offered while
    offset + count < total, at any page size; the limit<100
    condition is gone. */
 function moreOutcomesAvailable(payload){
  if(!payload||typeof payload!=='object'||Array.isArray(payload)
     ||!Number.isInteger(payload.count)||payload.count<0
     ||!Number.isInteger(payload.total)||payload.total<0
     ||payload.total<payload.count
     ||!Number.isInteger(payload.limit)||payload.limit<1||payload.limit>100)return false;
  const offset=payload.offset===undefined?0:payload.offset;
  if(!Number.isSafeInteger(offset)||offset<0
     ||(payload.count>0&&payload.total<offset+payload.count))return false;
  return offset+payload.count<payload.total;
 }
 function mount(){
  const panel=document.getElementById('webhook-panel');
  if(!panel)return;
  const summary=document.getElementById('webhook-summary'),
        detail=document.getElementById('webhook-detail'),
        outcomes=document.getElementById('webhook-outcomes'),
        outcomesNote=document.getElementById('webhook-outcomes-note'),
        outcomeList=document.getElementById('webhook-outcome-list'),
        scope=document.getElementById('webhook-scope');
  if(!summary||!detail||!scope)return;
  scope.textContent=SCOPE_NOTE;
  let stopped=false,sequence=0;
  /* v2.5.154 Bundle B: the event filter persists across reload
     (localStorage, like the journal filter), validated against
     the known vocabulary — a stale or tampered value resets to
     All. The download link mirrors the selection synchronously,
     before the refresh fetch, so it can never lag behind the
     chips. */
  let filterEvent='';
  try{filterEvent=storedOutcomeEvent(localStorage.getItem(OUTCOME_EVENT_STORAGE_KEY));}catch(error){filterEvent='';}
  /* v2.5.155 Bundle B: the time-window selection persists the
     same way as the event filter, validated against the known
     windows — a stale or tampered value resets to All time.
     Changing either filter resets the show-more expansion: a
     new selection starts at the 20-row page again. */
  let filterWindow='';
  try{filterWindow=storedOutcomeWindow(localStorage.getItem(OUTCOME_WINDOW_STORAGE_KEY));}catch(error){filterWindow='';}
  /* v2.5.158 Bundle A: paging past the 100-row cap. The first
     page is the 20-row preview; "Show more" expands to the
     100-row cap, and each later "Load older outcomes" click
     advances the offset by the rows just shown, so a partial
     page never skips or repeats a row. Changing either filter
     resets to the first page. */
  let expanded=false,outcomesOffset=0,lastOutcomesCount=0;
  /* v2.5.160 Bundle A: the window bound pinned from the
     latest first-page response — the panel passes it back as
     ?since_utc= on later page fetches, so a boundary record
     cannot age out between pages. Cleared whenever the
     filters change; null means unwindowed or not yet read. */
  let pinnedSinceUtc=null;
  const showMore=document.getElementById('webhook-outcomes-show-more');
  const download=document.getElementById('webhook-outcomes-download');
  function syncDownload(){
   if(download)download.href=buildOutcomesCsvUrl(filterEvent,filterWindow,pinnedSinceUtc);
  }
  for(const btn of panel.querySelectorAll('[data-outcome-event]')){
   btn.setAttribute('aria-pressed',String(btn.dataset.outcomeEvent===filterEvent));
   btn.addEventListener('click',()=>{
    filterEvent=storedOutcomeEvent(btn.dataset.outcomeEvent);
    for(const b of panel.querySelectorAll('[data-outcome-event]'))b.setAttribute('aria-pressed',String(b.dataset.outcomeEvent===filterEvent));
    try{localStorage.setItem(OUTCOME_EVENT_STORAGE_KEY,filterEvent);}catch(error){}
    expanded=false;outcomesOffset=0;pinnedSinceUtc=null;
    syncDownload();
    refresh();
   });
  }
  for(const btn of panel.querySelectorAll('[data-outcome-window]')){
   btn.setAttribute('aria-pressed',String(btn.dataset.outcomeWindow===filterWindow));
   btn.addEventListener('click',()=>{
    filterWindow=storedOutcomeWindow(btn.dataset.outcomeWindow);
    for(const b of panel.querySelectorAll('[data-outcome-window]'))b.setAttribute('aria-pressed',String(b.dataset.outcomeWindow===filterWindow));
    try{localStorage.setItem(OUTCOME_WINDOW_STORAGE_KEY,filterWindow);}catch(error){}
    expanded=false;outcomesOffset=0;pinnedSinceUtc=null;
    syncDownload();
    refresh();
   });
  }
  if(showMore)showMore.addEventListener('click',()=>{
   /* First click expands to the route's 100-row cap; later
      clicks page past it with ?offset=. The offset advances
      by the rows just shown (a zero-row page does not move
      it), and the note still states the page when the total
      runs past the cap. */
   if(!expanded){expanded=true;outcomesOffset=0;}
   else if(lastOutcomesCount>0)outcomesOffset+=lastOutcomesCount;
   refresh();
  });
  syncDownload();
  async function refresh(){
   if(stopped)return;
   const token=++sequence;
   const requestedEvent=filterEvent;
   const requestedWindow=filterWindow;
   let data=null;
   try{
    const response=await fetch('/api/system/status',{method:'GET',cache:'no-store'});
    if(response.ok)data=await response.json();
   }catch(error){data=null;}
   /* The recent-outcomes list is a second read of the same
      history; it fails independently of the status fetch, so a
      failed list never hides the configuration or the summary. */
   let recent=null;
   try{
    const recentResponse=await fetch(buildOutcomesUrl(requestedEvent,expanded?100:20,requestedWindow,expanded?outcomesOffset:0,expanded&&outcomesOffset>0?pinnedSinceUtc:null),{method:'GET',cache:'no-store'});
    if(recentResponse.ok)recent=await recentResponse.json();
   }catch(error){recent=null;}
   if(stopped||token!==sequence)return;
   if(recent&&Number.isInteger(recent.count))lastOutcomesCount=recent.count;
   /* v2.5.160 Bundle A: a first-page response (re)pins the
      window bound from the since_utc it echoes — later page
      fetches pass it back, so the window cannot move under
      the pager. Unwindowed first pages clear the pin. */
   if(!(expanded&&outcomesOffset>0)){
    pinnedSinceUtc=(requestedWindow&&recent
      &&typeof recent.since_utc==='string'
      &&Number.isFinite(Date.parse(recent.since_utc)))
      ?recent.since_utc:null;
    /* v2.5.161 Bundle A: the download link is re-pointed
       once the pin is known, so the file covers the same
       pinned window as the rows on screen. */
    syncDownload();
   }
   const webhook=data?data.webhook:null;
   const view=summariseStatus(webhook);
   panel.dataset.state=view.state;
   summary.textContent=view.headline;
   detail.textContent=view.detail;
   if(outcomes){
    const outcomeView=summariseOutcomes(webhook?webhook.outcomes:null);
    panel.dataset.outcomesState=outcomeView.state;
    outcomes.textContent=outcomeView.text;
   }
   if(outcomesNote&&outcomeList){
    const recentView=summariseRecentOutcomes(recent,requestedEvent,requestedWindow);
    panel.dataset.recentOutcomesState=recentView.state;
    outcomesNote.hidden=false;
    outcomesNote.textContent=recentView.note;
    while(outcomeList.firstChild)outcomeList.removeChild(outcomeList.firstChild);
    if(recentView.items&&recentView.items.length){
     for(const line of recentView.items){
      const item=document.createElement('li');
      item.textContent=line;
      outcomeList.appendChild(item);
     }
     outcomeList.hidden=false;
    }else{
     outcomeList.hidden=true;
    }
    if(showMore){
     showMore.hidden=!moreOutcomesAvailable(recent);
     /* The button's job changes once expanded: "Show more"
        grows the preview to the cap; "Load older outcomes"
        pages past it. */
     showMore.textContent=expanded?'Load older outcomes':'Show more';
    }
   }
  }
  refresh();
  const timer=setInterval(refresh,30000);
  window.addEventListener('beforeunload',()=>{stopped=true;clearInterval(timer);},{once:true});
 }
 if(typeof document!=='undefined'&&document.getElementById){
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount);
  else mount();
 }
 return Object.freeze({SCOPE_NOTE,EVENTS,OUTCOME_EVENTS,OUTCOME_FILTER_EVENTS,OUTCOME_EVENT_STORAGE_KEY,OUTCOME_FILTER_WINDOWS,OUTCOME_WINDOW_STORAGE_KEY,enabledEvents,summariseStatus,summariseOutcomes,formatOutcome,summariseRecentOutcomes,moreOutcomesAvailable,storedOutcomeEvent,storedOutcomeWindow,windowLabel,buildOutcomesUrl,buildOutcomesCsvUrl});
});
