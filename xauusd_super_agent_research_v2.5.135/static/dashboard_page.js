/* Extracted from dashboard.html in v2.5.136 (One Look, Step 3).
   Loaded with a plain script tag at the exact position and order
   the inline block occupied. Behaviour unchanged. */
// ── Global state ─────────────────────────────────────────────
const G={
  state:null,aTF:"ALL",cTF:"M1",aStrat:"ALL",
  aLog:[],prevP:0,pSK:new Set(),
  showEMA:true,showVol:true,showLvl:false,
  candles:null,signals:[],sel:null,
  setupFilters:{rr:true,conf:true,session:true},
  activeTab:"radar",radarFilter:"ALL",opportunities:[]
};
const SM={
  S1:["Resistance-Flip","Support-Flip"],
  S2:["Consolidation Breakout"],
  S3:["EMA Trend Pullback"],
  S4:["Stop-Hunt Reversal"],
  SMC:["CHoCH","BOS","Order Block","FVG","OTE","BSL @","SSL @"],
  KZ:["Killzone","London KZ","NY KZ","Pre-London","Pre-NY"],
  FIB:["Fib Golden Zone","Fib 38.2","Fib Deep","Fibonacci"],
  PROB:["Directional Score", "Win Probability"],
  BW:["Alligator","AO ","Fractal"],
  VOL:["OBV","VWAP","Volume Spike"]
};
function mS(n,s){if(s==="ALL")return true;return(SM[s]||[]).some(k=>n.includes(k));}
function isSt(n){return["Resistance-Flip","Support-Flip","Consolidation Breakout","EMA Trend Pullback","Stop-Hunt Reversal"].some(k=>n.includes(k));}
function sLbl(n){
  if(n.includes("Resistance-Flip")||n.includes("Support-Flip"))return["S/R FLIP","var(--blue)","color-mix(in srgb,var(--blue) 10%,var(--panel))"];
  if(n.includes("Consolidation Breakout"))return["BREAKOUT","var(--orange)","rgba(255,120,48,.15)"];
  if(n.includes("EMA Trend Pullback"))return["EMA CONT.","var(--purple)","color-mix(in srgb,var(--purple) 10%,var(--panel))"];
  if(n.includes("Stop-Hunt Reversal"))return["STOP-HUNT","var(--cyan)","color-mix(in srgb,var(--cyan) 10%,var(--panel))"];
  return["PATTERN","var(--muted)","var(--raised)"];
}

// ── Tab switcher ─────────────────────────────────────────────
function switchTab(id,el){
  const panel=document.getElementById("tab-"+id);
  if(!panel||!el||el.getAttribute("aria-controls")!==panel.id)return;
  G.activeTab=id;
  document.querySelectorAll(".rpanel-tab").forEach(t=>{const active=t===el;t.classList.toggle("active",active);t.setAttribute("aria-selected",String(active));t.tabIndex=active?0:-1;});
  document.querySelectorAll(".rpanel-content").forEach(c=>{const active=c===panel;c.classList.toggle("active",active);c.hidden=!active;});
}

// v2.5.138 (V5): chart/canvas colours come from the design tokens via
// XauDashboardView.color (the codebase's existing computed-token reader),
// never from hard-coded hex literals; the hex is only the fallback.
function tokenColor(name,fallback){return window.XauDashboardView&&window.XauDashboardView.color?window.XauDashboardView.color(name,fallback):fallback;}
function tokenRgba(name,alpha,fallback){
  const c=tokenColor(name,fallback);
  const hex=/^#([0-9a-f]{6})$/i.exec(c);
  if(hex){const n=parseInt(hex[1],16);return 'rgba('+((n>>16)&255)+','+((n>>8)&255)+','+(n&255)+','+alpha+')';}
  const rgb=/^rgba?\(([^)]+)\)$/.exec(c);
  if(rgb){const p=rgb[1].split(',').map(s=>s.trim());return 'rgba('+p[0]+','+p[1]+','+p[2]+','+alpha+')';}
  return c;
}
function esc(value){
  return String(value??"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
}
function jsLiteral(value){
  return JSON.stringify(value).replace(/&/g,"\\u0026").replace(/</g,"\\u003c").replace(/>/g,"\\u003e").replace(/'/g,"\\u0027").replace(/\u2028/g,"\\u2028").replace(/\u2029/g,"\\u2029");
}

function setRadarFilter(filter,el){
  G.radarFilter=filter;
  document.querySelectorAll(".radar-filter").forEach(button=>button.classList.remove("active"));
  if(el)el.classList.add("active");
  renderOpportunityRadar(G.opportunities);
}

// Presentation validation only: this does not independently verify scanner decisions.
function ovRadarObj(v){return v!==null && typeof v==="object" && !Array.isArray(v);}
function ovRadarNum(v,min=0,max=Infinity){return typeof v==="number" && Number.isFinite(v) && v>=min && v<=max;}
function ovRadarText(v){return typeof v==="string" && v.trim() ? v : "Not available";}
function ovRadarList(v){return Array.isArray(v) && v.every(x=>typeof x==="string" && x.trim());}
function ovRadarPrice(v){return ovRadarNum(v,Number.MIN_VALUE) ? (v<0.005 ? "< $0.01" : "$"+v.toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2})) : "Not available";}
function ovRadarComplete(o){
  if(!ovRadarObj(o))return false;
  const r=o.readiness, z=o.entry_zone, eta=o.eta_candles;
  const validReady=ovRadarObj(r) && ovRadarList(r.blockers) &&
    ((r.status==="RELEASE CANDIDATE" && r.passed===true && r.blockers.length===0) ||
     (["BLOCKED","WAIT"].includes(r.status) && r.passed===false && r.blockers.length>0));
  return ["LONG","SHORT"].includes(o.direction) && ["TRIGGERED","RETEST PENDING","ARMED","WATCHING"].includes(o.state) &&
    typeof o.timeframe==="string" && !!o.timeframe.trim() && typeof o.thesis==="string" && !!o.thesis.trim() &&
    ["A","B","C"].includes(o.decision_grade) && ovRadarNum(o.score,0,100) &&
    ovRadarNum(o.trigger,Number.MIN_VALUE) && ovRadarNum(o.invalidation,Number.MIN_VALUE) && ovRadarNum(o.target,Number.MIN_VALUE) &&
    Array.isArray(z) && z.length===2 && z.every(v=>ovRadarNum(v,Number.MIN_VALUE)) && z[0]<=z[1] &&
    ovRadarNum(o.estimated_rr) && ovRadarNum(o.distance_atr) && Array.isArray(eta) && eta.length===2 &&
    eta.every(v=>Number.isSafeInteger(v) && v>=0) && eta[0]<=eta[1] && validReady;
}
function renderOpportunityRadar(items){
  const list=document.getElementById("radar-list"), badge=document.getElementById("tab-badge-radar"), counts=document.getElementById("radar-counts");
  if(!list||!badge)return;
  const available=Array.isArray(items) && items.every(ovRadarObj);
  G.opportunities=available ? items : null;
  badge.textContent=available ? String(items.length) : "—";
  if(!available){if(counts)counts.textContent="Scenario data unavailable";list.innerHTML='<div class="radar-empty"></div>';return;}
  const incomplete=items.filter(o=>!ovRadarComplete(o)).length;
  const releases=items.filter(o=>ovRadarComplete(o) && o.readiness.status==="RELEASE CANDIDATE").length;
  const triggered=items.filter(o=>ovRadarComplete(o) && o.state==="TRIGGERED").length;
  if(counts)counts.textContent=`${items.length} total · ${triggered} triggered · ${releases} release-ready${incomplete ? ` · ${incomplete} incomplete` : ""}`;
  const visible=items.filter(o=>G.radarFilter==="ALL" || (ovRadarComplete(o) && ((G.radarFilter==="ACTIONABLE" && o.state==="TRIGGERED") || (G.radarFilter==="RELEASE" && o.readiness.status==="RELEASE CANDIDATE"))));
  if(!visible.length){list.innerHTML='<div class="radar-empty"></div>';return;}
  list.innerHTML=visible.map(o=>{
    const complete=ovRadarComplete(o), stateCls=complete && o.state==="TRIGGERED"?"triggered":complete && ["ARMED","RETEST PENDING"].includes(o.state)?"armed":"";
    const dirCls=complete && o.direction==="LONG"?"long":complete && o.direction==="SHORT"?"short":"";
    const ema=ovRadarObj(o.ema100)?o.ema100:{},vol=ovRadarObj(o.tick_volume)?o.tick_volume:{},zone=ovRadarObj(o.zone)?o.zone:{},ready=ovRadarObj(o.readiness)?o.readiness:{},mtf=ovRadarObj(o.multi_timeframe)?o.multi_timeframe:{},vctx=ovRadarObj(o.volatility)?o.volatility:{},session=ovRadarObj(o.session)?o.session:{};
    const readyCls=complete && ready.status==="RELEASE CANDIDATE"?"release":complete && ready.status==="BLOCKED"?"blocked":"wait";
    const eta=Array.isArray(o.eta_candles) && o.eta_candles.length===2 && o.eta_candles.every(v=>Number.isSafeInteger(v)&&v>=0) && o.eta_candles[0]<=o.eta_candles[1] ? o.eta_candles.join("–")+" candles" : "Not available";
    const z=o.entry_zone, entry=Array.isArray(z)&&z.length===2&&z.every(v=>ovRadarNum(v,Number.MIN_VALUE))&&z[0]<=z[1] ? ovRadarPrice(z[0])+" – "+ovRadarPrice(z[1]) : "Not available";
    const blockers=ovRadarList(ready.blockers) ? (ready.blockers.length?ready.blockers.join(" · "):(complete?"No decision-quality blockers reported":"No blockers reported; readiness unverified")) : "Blockers unavailable";
    const why=ovRadarList(o.why_now) && o.why_now.length ? o.why_now.join(" · ") : "Decision trace unavailable";
    const mtfCount=Number.isSafeInteger(mtf.aligned_count)&&Number.isSafeInteger(mtf.available_count)&&mtf.aligned_count>=0&&mtf.aligned_count<=mtf.available_count ? mtf.aligned_count+"/"+mtf.available_count : "counts unavailable";
    return `<article class="radar-card ${dirCls}" data-radar-id="${esc(typeof o.id==="string"?o.id:"")}">
      <div class="radar-top">
        <span class="radar-state ${stateCls}">${esc(complete?o.state:"State unverified")}</span>
        <span class="radar-ready ${readyCls}">${esc(complete?ready.status:"Readiness unavailable")}</span>
        <span class="radar-thesis">${esc(ovRadarText(o.thesis))}</span>
        <span class="radar-score">${esc(complete?o.decision_grade:"unverified")} · ${esc(complete?o.score+"/100":"unverified")}</span>
      </div>
      ${complete?"":'<p class="radar-integrity-note">Some scenario details are incomplete or invalid. Do not rely on the state, grade or readiness until resolved.</p>'}
      <div class="radar-grid">
        <div class="radar-metric"><span class="radar-k">Trigger</span><span class="radar-v">${esc(ovRadarPrice(o.trigger))}</span></div>
        <div class="radar-metric"><span class="radar-k">Entry zone</span><span class="radar-v">${esc(entry)}</span></div>
        <div class="radar-metric"><span class="radar-k">Invalidation</span><span class="radar-v">${esc(ovRadarPrice(o.invalidation))}</span></div>
        <div class="radar-metric"><span class="radar-k">Target / R:R</span><span class="radar-v">${esc(ovRadarPrice(o.target))} · ${esc(ovRadarNum(o.estimated_rr)?"1:"+o.estimated_rr:"R:R unavailable")}</span></div>
        <div class="radar-metric"><span class="radar-k">Distance</span><span class="radar-v">${esc(ovRadarNum(o.distance_atr)?o.distance_atr+" ATR":"Not available")}</span></div>
        <div class="radar-metric"><span class="radar-k">ETA estimate</span><span class="radar-v">${esc(eta)}</span></div>
      </div>
      <div class="radar-context">
        <span class="radar-chip">${esc(ovRadarText(o.timeframe))} · ${esc(["LONG","SHORT"].includes(o.direction)?o.direction:"Direction unavailable")}</span>
        <span class="radar-chip">Level ${esc(ovRadarNum(zone.strength,0,100)?zone.strength+"/100":"strength unavailable")} · ${esc(ovRadarNum(zone.touches)?zone.touches+" touches":"touches unavailable")}</span>
        <span class="radar-chip">EMA100 ${esc(ovRadarText(ema.price_side))} · ${esc(ovRadarText(ema.slope))}</span>
        <span class="radar-chip">Tick vol ${esc(ovRadarText(vol.label))} · ${esc(ovRadarNum(vol.ratio)?vol.ratio+"×":"ratio unavailable")}</span>
        <span class="radar-chip">Breakout ${esc(ovRadarText(o.breakout_likelihood))}</span>
        <span class="radar-chip">MTF ${esc(ovRadarText(mtf.label))} · ${esc(mtfCount)}</span>
        <span class="radar-chip">${esc(ovRadarText(session.name))} · ${esc(ovRadarText(session.quality))}</span>
        <span class="radar-chip">ATR ${esc(ovRadarText(vctx.regime))} · ${esc(ovRadarNum(vctx.percentile,0,100)?"P"+vctx.percentile:"percentile unavailable")}</span>
      </div>
      <div class="radar-explain"><strong>Decision trace</strong><div>${esc(why)}</div><div><b>Wait for:</b> ${esc(ovRadarText(o.wait_for))}</div><div><b>Blockers:</b> ${esc(blockers)}</div></div>
      <div class="radar-foot">${esc(complete?ovRadarText(o.classification):"Classification unverified")} · ${esc(ovRadarText(o.probability_note))}<br>${esc(ovRadarText(o.hard_gate_note))}</div>
    </article>`;
  }).join("");
}

// ── Setup filter toggles ─────────────────────────────────────
function toggleSetupFilter(key,el){
  G.setupFilters[key]=!G.setupFilters[key];
  el.classList.toggle("on",G.setupFilters[key]);
  rSetups(G.signals);
}

// ═══════════════════════════════════════════════════════════
//  BEST UPCOMING SETUPS ENGINE
//  This is the core logic that solves contradictory signals.
//  It groups ALL signals by direction per symbol+TF combo,
//  scores name/type category matches for one direction. Categories
//  use deterministic exclusive matching; matches are not independent evidence.
// ═══════════════════════════════════════════════════════════

const CONFLUENCE_CATS = {
  strategy:     s => ["Resistance-Flip","Support-Flip","Consolidation Breakout","EMA Trend Pullback","Stop-Hunt Reversal"].some(k=>s.name.includes(k)),
  trend_ema:    s => ["EMA Stack","EMA Bullish","EMA Bearish","EMA 8/21","EMA Cross","Price Above EMA","Price Below EMA"].some(k=>s.name.includes(k)),
  momentum:     s => ["RSI","MACD","Stoch","CCI","ADX","Parabolic"].some(k=>s.name.includes(k)),
  structure:    s => ["CHoCH","BOS","Market Structure","Bullish Market","Bearish Market"].some(k=>s.name.includes(k)),
  candle:       s => s.type==="CANDLE",
  sr_level:     s => s.type==="SR" || s.name.includes("Round Number"),
  volume:       s => ["OBV","VWAP","Volume Spike","MFI"].some(k=>s.name.includes(k)),
  ote_fvg_ob:   s => ["OTE Zone","Order Block","FVG","Fair Value"].some(k=>s.name.includes(k)),
  bill_williams:s => ["Alligator EATING","AO Zero Line"].some(k=>s.name.includes(k)),
  killzone:     s => s.type==="KILLZONE" || ["Killzone","KZ —","London KZ","NY KZ"].some(k=>s.name.includes(k)),
  fibonacci:    s => s.type==="FIBONACCI" || ["Fib Golden","Fib 38","Fibonacci"].some(k=>s.name.includes(k)),
  htf_bias:     s => s.type==="HTF_BIAS" || s.name.includes("HTF Bias"),
  probability:  s => s.type==="PROBABILITY" || s.name.includes("Win Probability"),
};

// Accept complete decimal/scientific numeric values only; never parse a numeric prefix.
function setupNumber(value){
  if(typeof value==='number') return Number.isFinite(value)?value:null;
  if(typeof value!=='string') return null;
  const text=value.trim();
  if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(text)) return null;
  const n=Number(text);return Number.isFinite(n)?n:null;
}
function setupEligibleRatio(value){const n=setupNumber(value);return n!==null&&n>=1.5;}
function scoreConfluence(signals, direction){
  const dirKey=direction==="BUY"?"BULLISH":"BEARISH", chosen=new Map();
  const cmp=(a,b)=>a<b?-1:a>b?1:0;
  for(const s of signals){
    if(!s||s.direction!==dirKey||!setupEligibleRatio(s.rr)||typeof s.name!=="string"||typeof s.timeframe!=="string")continue;
    const key=JSON.stringify([s.timeframe,s.direction,s.name]), typ=typeof s.type==='string'?s.type:'';
    const prev=chosen.get(key), prevType=typeof prev?.type==='string'?prev.type:'';
    if(!prev||cmp(typ,prevType)<0)chosen.set(key,s);
  }
  const matched=[...chosen.values()].sort((a,b)=>cmp(a.timeframe,b.timeframe)||cmp(a.direction,b.direction)||cmp(a.name,b.name));
  const cats=Object.keys(CONFLUENCE_CATS), owners=new Map();
  function assign(s,visited){
    for(const cat of cats){
      if(visited.has(cat)||!CONFLUENCE_CATS[cat](s))continue;
      visited.add(cat);
      if(!owners.has(cat)||assign(owners.get(cat),visited)){owners.set(cat,s);return true;}
    }
    return false;
  }
  for(const s of matched)assign(s,new Set());
  const hit={},reasons=[];
  for(const cat of cats)if(owners.has(cat)){
    const s=owners.get(cat);hit[cat]=true;reasons.push({cat,name:s.name,conf:s.confidence,signal:s});
  }
  return {score:reasons.length,max:cats.length,hit,reasons,matched,policyVersion:"exclusive-matching-v2"};
}

function uniqueDirectionalSignals(signals){
  const unique=new Map();
  for(const s of signals){
    if(!s||!["BULLISH","BEARISH"].includes(s.direction)||typeof s.name!=="string"||typeof s.timeframe!=="string")continue;
    const conf=setupConfidence(s.confidence);if(conf===null)continue;
    const key=JSON.stringify([s.timeframe,s.direction,s.name]),prior=unique.get(key);
    if(!prior||conf>setupConfidence(prior.confidence))unique.set(key,s);
  }
  return [...unique.values()];
}

// Shared by the checklist and Setups session filter. This is a label-based
// research heuristic, not independent verification of the actual market session.
const SESSION_CONTEXT_RULES=Object.freeze({
  'London Open Session':{ok:true,score:2},
  'London Session (Outside Opening Window)':{ok:true,score:0},
  'London/NY Overlap (Peak Liquidity)':{ok:true,score:3},
  'NY Session':{ok:true,score:1},
  'Asian Session (Consolidation)':{ok:false,score:-1},
  'Dead Zone (Avoid Trading)':{ok:false,score:-2}
});
// UTC only; reject Date.parse calendar normalization such as February 30.
function contextDecisionMillis(value){
  if(typeof value!=='string'||!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)$/.test(value))return null;
  const ms=Date.parse(value);
  if(!Number.isFinite(ms))return null;
  try{return new Date(ms).toISOString().slice(0,19)===value.slice(0,19)?ms:null}catch(_){return null}
}
// Mirrors the detector's fixed UTC hour ranges; this is a consistency check,
// not an independent session calendar or proof that broker data is current.
function expectedSessionLabel(ms){
  const h=new Date(ms).getUTCHours();
  if(h>=7&&h<9)return 'London Open Session';
  if(h>=9&&h<12)return 'London Session (Outside Opening Window)';
  if(h>=12&&h<17)return 'London/NY Overlap (Peak Liquidity)';
  if(h>=17&&h<21)return 'NY Session';
  if(h>=22||h<7)return 'Asian Session (Consolidation)';
  return 'Dead Zone (Avoid Trading)';
}
function getSessionQuality(signals,tf,strict=false,scanEpoch=null){
  const unavailable=reason=>({ok:false,state:'unavailable',reason,name:'Unavailable',score:0});
  if(!Array.isArray(signals)||typeof tf!=='string'||!tf.trim())return unavailable('missing');
  // SESSION also contains day profiles and unrelated contexts; only labels
  // that look like session labels are considered as session candidates.
  const candidates=signals.filter(x=>x&&x.type==='SESSION'&&x.timeframe===tf&&
    (typeof x.name!=='string'||/(?:\bsession\b|^Dead Zone\b|^London\/NY Overlap\b)/i.test(x.name)));
  if(!candidates.length)return unavailable('missing');
  const names=[...new Set(candidates.map(x=>x.name))];
  if(names.length!==1)return unavailable('conflicting');
  const name=names[0];
  if(typeof name!=='string'||!Object.prototype.hasOwnProperty.call(SESSION_CONTEXT_RULES,name))return unavailable('unrecognized');
  const parsed=candidates.map(x=>contextDecisionMillis(x.decision_time_utc));
  if(strict && candidates.some(x=>x.direction!=='NEUTRAL'))return unavailable('invalid-direction');
  if(strict && (parsed.some(x=>x===null)||!Number.isFinite(scanEpoch)))return unavailable('invalid-time');
  const times=[...new Set(parsed.filter(x=>x!==null))];
  // Keep sub-millisecond differences when checking duplicate observations.
  const keys=strict?new Set(candidates.map(x=>x.decision_time_utc.slice(0,19)+'.'+(x.decision_time_utc.match(/\.(\d+)/)?.[1]||'').replace(/0+$/, ''))):null;
  if(strict && keys.size!==1)return unavailable('conflicting-times');
  if(strict && times[0]>1000*(scanEpoch+1))return unavailable('future-time');
  if(strict && expectedSessionLabel(times[0])!==name)return unavailable('label-time-mismatch');
  const rule=SESSION_CONTEXT_RULES[name];
  const decisionTime=times.length===1?new Date(times[0]).toISOString().replace('.000Z','Z'):null;
  return {ok:rule.ok,state:rule.ok?'not-flagged':'flagged',reason:null,name,score:rule.score,decisionTime};
}

// The current server publishes neutral session evidence separately, never as
// directional signals. Legacy snapshots without this field use their signal list.
function sessionQualityForState(signals,tf){
  const strict=!!G.state&&Object.prototype.hasOwnProperty.call(G.state,'research_context');
  if(strict&&!Array.isArray(G.state.research_context))return {ok:false,state:'unavailable',reason:'invalid-context',name:'Unavailable',score:0};
  return getSessionQuality(strict?G.state.research_context:signals,tf,strict,G.state?.publication?.last_scan_epoch);
}

// ── Setup state ───────────────────────────────────────────────
const SETUP_STATE = {
  firstSeen: Object.create(null), // key -> first qualifying evaluation (page-local)
  notified: new Set(), // Grade A setups already toasted
  expiryMins: 30,
  requireMultiTF: false,
  replayCache: {},    // validated strategy aggregates
  replayInfo: {status:"loading"},
  replayGeneration: 0,
};

function updateExpiry(v){
  SETUP_STATE.expiryMins = parseInt(v);
  document.getElementById("expiry-val").textContent = v + "m";
  if(G.signals.length) rSetups(G.signals);
}

function toggleMultiTF(el){
  SETUP_STATE.requireMultiTF = !SETUP_STATE.requireMultiTF;
  el.classList.toggle("on", SETUP_STATE.requireMultiTF);
  el.title = SETUP_STATE.requireMultiTF
    ? "Hide non-H1 setups that conflict with directional H1 bias"
    : "H1 conflict filter is off";
  if(G.signals.length) rSetups(G.signals);
}

// ── Detect if near a key level ────────────────────────────────
function nearKeyLevel(signals, entry, dir){
  const reference=setupNumber(entry),tol=8; // Existing threshold: 8 price units, not broker pips.
  if(reference===null||reference<=0) return {hit:false};
  const keySignals = signals.filter(s =>
    (s.type === "SR" || s.name.includes("Round Number") ||
     s.name.includes("Order Block") || s.name.includes("OTE Zone") ||
     s.name.includes("FVG"))
  );
  for(const s of keySignals){
    const price=setupNumber(s.entry);
    if(price!==null&&price>0){const dist=Math.abs(price-reference);if(dist<tol)return {hit:true,name:s.name,dist:dist.toFixed(1)};}
    if(Array.isArray(s.key_levels)){
      for(const lvl of s.key_levels){
        const price=setupNumber(lvl);
        if(price!==null&&price>0){const dist=Math.abs(price-reference);if(dist<tol)return {hit:true,name:s.name+" lvl",dist:dist.toFixed(1)};}
      }
    }
  }
  return {hit:false};
}

// ── Get HTF (H1) direction ────────────────────────────────────
function setupConfidence(value){const n=setupNumber(value);return n!==null&&n>=0&&n<=100?n:null;}
function setupInvalidConfidenceFrames(signals){
  return ["M1","M5","M15","H1"].map(tf=>({tf,count:signals.filter(s=>s&&s.timeframe===tf&&(s.direction==="BULLISH"||s.direction==="BEARISH")&&setupConfidence(s.confidence)===null).length})).filter(x=>x.count);
}
function getHTFBias(signals){
  // Never infer H1 context from the filtered trade-signal list.
  const state=G.state,ctx=state?.h1_bias_context;
  if(window.XauLiveSafety?.isFresh(state)!==true || !ctx || ctx.status!=="AVAILABLE")return "UNAVAILABLE";
  if(!["BULLISH","BEARISH","NEUTRAL"].includes(ctx.direction))return "UNAVAILABLE";
  const ms=contextDecisionMillis(ctx.decision_time_utc),scan=state.publication?.last_scan_epoch;
  if(ms===null||typeof scan!=="number"||!Number.isFinite(scan)||ms>1000*(scan+1))return "UNAVAILABLE";
  return ctx.direction;
}

// ── Estimate news risk from session signals ───────────────────
function getNewsRisk(signals){
  // Look for high-volatility session signals or Wednesday/Friday patterns
  const now = new Date();
  const utch = now.getUTCHours();
  const wd = now.getUTCDay();
  const riskTimes = [
    {h:13,m:30,label:"US CPI/NFP window"},
    {h:14,m:0, label:"FOMC/Fed window"},
    {h:8, m:30,label:"UK GDP/CPI window"},
    {h:12,m:30,label:"ECB window"},
  ];
  for(const rt of riskTimes){
    const diffMins = (utch*60 + now.getUTCMinutes()) - (rt.h*60 + rt.m);
    if(diffMins >= -30 && diffMins <= 30){
      return {risk: true, label: `⚠ ${rt.label} ±30min — widen SL or stand aside`};
    }
  }
  if(wd === 3) return {risk: true, label: "⚠ Wednesday — FOMC risk. Reduce size."};
  if(wd === 5) return {risk: true, label: "⚠ Friday — NFP/close risk. Reduce size."};
  return {risk: false};
}

// Historical strategy aggregates are local database observations, not live trade evidence.
function clearReplay(status){
  SETUP_STATE.replayCache={};SETUP_STATE.replayInfo={status};
  if(G.state&&window.XauLiveSafety?.isFresh(G.state)===true)rSetups(G.signals);
}
async function loadReplayStats(){
  const generation=++SETUP_STATE.replayGeneration;
  clearReplay('loading');
  const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),6000);
  try{
    const r=await fetch('/api/db/backtest',{cache:'no-store',signal:controller.signal});
    const d=await r.json();if(generation!==SETUP_STATE.replayGeneration)return;
    const classification=window.XauStoredOutcomes?.classify(d,r.ok);
    if(!classification||classification.kind==='unavailable')throw Error('unavailable');
    if(classification.kind==='empty'){
      if(!Number.isSafeInteger(d.total)||d.total<0)throw Error('invalid empty response');
      clearReplay('empty');return;
    }
    const profile=d.research_profile, state=d.research_state, stats=d.by_strategy;
    const validProfile=profile&&profile.status==='VERIFIED_CURRENT_PROCESS'&&typeof profile.account_identity_sha256==='string'&&/^[a-f0-9]{64}$/.test(profile.account_identity_sha256)&&typeof profile.symbol==='string'&&profile.symbol.length>0;
    const validState=state&&typeof state.history_id==='string'&&/^[a-f0-9]{32}$/.test(state.history_id)&&Number.isSafeInteger(state.revision)&&state.revision>=0;
    const validStats=stats&&typeof stats==='object'&&!Array.isArray(stats)&&Object.values(stats).every(v=>v&&Number.isSafeInteger(v.total)&&v.total>0&&typeof v.win_rate==='number'&&Number.isFinite(v.win_rate)&&v.win_rate>=0&&v.win_rate<=100&&typeof v.total_r==='number'&&Number.isFinite(v.total_r));
    if(!validProfile||!validState||!validStats||typeof d.generated!=='string'||!Number.isFinite(Date.parse(d.generated)))throw Error('invalid history');
    const cohorts=Array.isArray(d.grade_cohorts)&&d.grade_cohorts.every(c=>c&&typeof c.scoring_policy==='string'&&typeof c.resolution_method==='string'&&Number.isSafeInteger(c.total)&&c.total>=0)?d.grade_cohorts:[];
    const cohortSummary=cohorts.length?cohorts.slice(0,3).map(c=>`${c.scoring_policy} / ${c.resolution_method}: ${c.total}`).join('; ')+(cohorts.length>3?'; additional cohorts':''):'policy/method details unavailable';
    SETUP_STATE.replayCache=stats;
    SETUP_STATE.replayInfo={status:'ready',generated:d.generated,received:Date.now(),profile,historyId:state.history_id,cohortSummary};
    if(G.state&&window.XauLiveSafety?.isFresh(G.state)===true)rSetups(G.signals);
  }catch(e){if(generation===SETUP_STATE.replayGeneration)clearReplay('unavailable');}
  finally{clearTimeout(timer);}
}
loadReplayStats();
setInterval(loadReplayStats, 120000);

// Exact shared grouping rules from database._sn; no fuzzy substring matching.
function replayStrategyKey(name){
  if(typeof name!=='string'||!name)return null;
  if(name.includes('Resistance-Flip')||name.includes('Support-Flip'))return 'S/R Flip Retest';
  for(const [needle,key] of [['Consolidation Breakout','Consolidation Breakout'],['EMA Trend Pullback','EMA Trend Continuation'],['Stop-Hunt Reversal','Stop-Hunt Reversal'],['CHoCH','CHoCH'],['Order Block','Order Block'],['FVG','FVG'],['OTE Zone','ICT OTE'],['Alligator','Alligator'],['EMA ','EMA Signal'],['RSI','RSI Signal'],['MACD','MACD Signal'],['Volume Spike','Volume Spike'],['Engulfing','Engulfing']])if(name.includes(needle))return key;
  return name.length<=32?name:null;
}
function getReplay(stratName){
  const info=SETUP_STATE.replayInfo, live=G.state;
  if(info.status!=='ready'||Date.now()-info.received>150000||Date.now()<info.received||window.XauLiveSafety?.isFresh(live)!==true||live.account_identity_sha256!==info.profile.account_identity_sha256||live.symbol!==info.profile.symbol)return null;
  const key=replayStrategyKey(stratName);
  return key&&Object.prototype.hasOwnProperty.call(SETUP_STATE.replayCache,key)?SETUP_STATE.replayCache[key]:null;
}

// ── Fire Grade A browser notification + toast ─────────────────
function fireGradeAAlert(setup){
  const key = setup.lead.name + setup.tf + setup.dir;
  if(SETUP_STATE.notified.has(key)) return;
  SETUP_STATE.notified.add(key);

  // Display only complete, finite, plausible values; never fabricate zero prices.
  const money = value => {const text=signalCardPrice(value);return text==="—"?"Not available":text;};
  const confidence=setupNumber(setup.lead.confidence),rr=setupNumber(setup.lead.rr);
  const alertView = {name:String(setup.lead.name), direction:String(setup.dir), timeframe:String(setup.tf),
    score:`${setup.confluence.score}/${setup.confluence.max}`, confidence:confidence!==null&&confidence>=0&&confidence<=100?`${confidence}%`:"Not available",
    entry:money(setup.lead.entry), sl:money(setup.lead.sl), tp:money(setup.lead.tp),
    rr:rr!==null&&rr>0?`1:${rr}`:"Not available"};
  window.ResearchAlert?.show(alertView);
  // Permission is requested only by the explicit button, never by incoming data.
  try {
    if(typeof Notification !== "undefined" && Notification.permission === "granted"){
      new Notification(`Grade A research ${setup.dir} — ${setup.lead.name}`, {
        body:`[${setup.tf}] Entry ${alertView.entry} | SL ${alertView.sl} | TP ${alertView.tp} | ${alertView.rr} R:R. Research only; execution disabled.`,
        tag:key,
      });
    }
  } catch(e) { /* OS notification failure must not prevent the in-app card. */ }

  // Beep simulation via AudioContext
  try{
    const ac = new (window.AudioContext||window.webkitAudioContext)();
    const freqs = setup.dir==="BUY"?[880,1100]:[440,330];
    freqs.forEach((f,i)=>{
      const o=ac.createOscillator(); const g=ac.createGain();
      o.connect(g); g.connect(ac.destination);
      o.frequency.value=f; g.gain.value=0.15;
      o.start(ac.currentTime + i*0.35);
      o.stop(ac.currentTime + i*0.35 + 0.25);
    });
  }catch(e){}
}

function buildSetups(signals){
  const tfMap = {};
  ["M1","M5","M15","H1"].forEach(tf=>{
    const tfs = signals.filter(s=>s&&s.timeframe===tf);
    if(tfs.some(s=>(s.direction==="BULLISH"||s.direction==="BEARISH")&&setupConfidence(s.confidence)===null)) return;
    const unique=uniqueDirectionalSignals(tfs);
    const bullConf = unique.filter(s=>s.direction==="BULLISH").reduce((a,s)=>a+setupConfidence(s.confidence),0);
    const bearConf = unique.filter(s=>s.direction==="BEARISH").reduce((a,s)=>a+setupConfidence(s.confidence),0);
    const total = bullConf+bearConf;
    if(!total) return;
    const bullPct = bullConf/total;
    if(bullPct > 0.57) tfMap[tf] = {dir:"BUY", pct:bullPct};
    else if(bullPct < 0.43) tfMap[tf] = {dir:"SELL", pct:1-bullPct};
  });

  const htfBias = getHTFBias(signals);   // BULLISH / BEARISH / NEUTRAL / UNAVAILABLE
  const newsRisk = getNewsRisk(signals);
  const nowMs = Date.now();
  const setups = [];

  for(const tf in tfMap){
    const {dir, pct} = tfMap[tf];
    const tfsigs = signals.filter(s=>s.timeframe===tf);
    const sess = sessionQualityForState(signals,tf);
    const cfl = scoreConfluence(tfsigs, dir);

    const dirKey = dir==="BUY"?"BULLISH":"BEARISH";
    const candidates = tfsigs
      .filter(s=>s.direction===dirKey && setupEligibleRatio(s.rr))
      .sort((a,b)=>b.confidence-a.confidence);

    if(!candidates.length) continue;
    const lead = candidates.find(c=>isSt(c.name)) || candidates[0];

    // ── User filters ──────────────────────────────────────
    if(G.setupFilters.rr && setupNumber(lead.rr) < 3) continue;
    if(G.setupFilters.conf && lead.confidence < 75) continue;
    if(G.setupFilters.session && !sess.ok) continue;
    if(cfl.score < 3) continue;

    // ── Multi-TF confirmation ─────────────────────────────
    let htfMatch = "na"; // not applicable (H1 itself)
    if(tf!=="H1" && htfBias==="UNAVAILABLE"){
      if(SETUP_STATE.requireMultiTF) continue;
      htfMatch="unavailable";
    } else if(SETUP_STATE.requireMultiTF && tf !== "H1" && htfBias !== "NEUTRAL"){
      htfMatch = (htfBias === dirKey) ? "pass" : "fail";
      if(htfMatch === "fail") continue; // block setup if HTF disagrees
    } else if(tf !== "H1" && htfBias !== "NEUTRAL"){
      htfMatch = (htfBias === dirKey) ? "pass" : "warn";
    }

    // ── Expiry tracking ───────────────────────────────────
    const setupKey = lead.event_id || (lead.name + tf + dir);
    if(!Object.prototype.hasOwnProperty.call(SETUP_STATE.firstSeen,setupKey)){
      SETUP_STATE.firstSeen[setupKey] = nowMs;
    }
    const ageMins = (nowMs - SETUP_STATE.firstSeen[setupKey]) / 60000;
    if(ageMins > SETUP_STATE.expiryMins) continue; // expired

    // ── Grade ─────────────────────────────────────────────
    let grade = "C";
    if(cfl.score >= 6 && lead.confidence >= 82) grade = "A";
    else if(cfl.score >= 4 && lead.confidence >= 75) grade = "B";

    // ── Key level proximity ───────────────────────────────
    const keyLvl = nearKeyLevel(tfsigs, lead.entry, dir);

    // ── Replay stats ──────────────────────────────────────
    const replay = getReplay(lead.name);

    setups.push({
      tf, dir, grade,
      lead,
      confluence: cfl,
      session: sess,
      htfMatch,
      htfBias,
      newsRisk,
      keyLvl,
      replay,
      ageMins: Math.floor(ageMins),
      dirPct: Math.round(pct*100),
      allSigs: tfsigs,
      setupKey,
    });
  }

  setups.sort((a,b)=>{
    const gv = {A:3,B:2,C:1};
    if(gv[b.grade]!==gv[a.grade]) return gv[b.grade]-gv[a.grade];
    if(b.confluence.score!==a.confluence.score) return b.confluence.score - a.confluence.score;
    // v2.5.137: deterministic display order, same policy as the server's
    // saved-lead tie-break (name, timeframe, entry) — never input order.
    return String(a.name).localeCompare(String(b.name))||String(a.timeframe).localeCompare(String(b.timeframe))||((a.entry||0)-(b.entry||0));
  });

  // Fire Grade A alerts for new setups
  setups.filter(s=>s.grade==="A").forEach(s=>fireGradeAAlert(s));

  return setups;
}

const CAT_META = {
  strategy:     {label:"Strategy",  cls:"strategy"},
  trend_ema:    {label:"EMA Trend", cls:"trend"},
  momentum:     {label:"Momentum",  cls:"momentum"},
  structure:    {label:"Structure", cls:"structure"},
  candle:       {label:"Candle",    cls:"candle"},
  sr_level:     {label:"S/R Level", cls:"sr"},
  volume:       {label:"Volume",    cls:"volume"},
  session:      {label:"Session",   cls:"session"},
  ote_fvg_ob:   {label:"ICT/FVG",   cls:"structure"},
  bill_williams:{label:"BW",        cls:"momentum"},
  killzone:     {label:"Killzone",  cls:"session"},
  fibonacci:    {label:"Fibonacci", cls:"sr"},
  htf_bias:     {label:"HTF Bias",  cls:"trend"},
  probability:  {label:"Directional score", cls:"strategy"},
};

// Summarize label-based session evidence, not the number of eligible setups.
function updateSetupSessionStatus(signals,fresh){
  const mode=document.getElementById('setup-session-mode'),list=document.getElementById('setup-session-timeframes');
  if(!mode||!list)return;
  const enabled=G.setupFilters.session===true;
  const text=!fresh?'Feed unavailable; session context cannot be assessed.':enabled
    ?'Filter on: flagged or unavailable context hides setups for that timeframe.'
    :'Filter off: setups can appear with flagged or unavailable session context.';
  if(mode.textContent!==text)mode.textContent=text;
  const frames=fresh?['M1','M5','M15','H1'].filter(tf=>signals.some(s=>s&&s.timeframe===tf&&(s.direction==='BULLISH'||s.direction==='BEARISH'))):[];
  const labels=frames.map(tf=>{const info=sessionQualityForState(signals,tf);return tf+': '+(info.state==='not-flagged'?'recognized, not flagged':info.state==='flagged'?'flagged':info.reason==='conflicting'?'unavailable (conflicting labels)':info.reason==='unrecognized'?'unavailable (unrecognized label)':info.reason==='invalid-context'?'unavailable (invalid context)':info.reason==='invalid-direction'?'unavailable (invalid direction)':info.reason==='invalid-time'?'unavailable (invalid decision time)':info.reason==='conflicting-times'?'unavailable (conflicting decision times)':info.reason==='future-time'?'unavailable (future decision time)':info.reason==='label-time-mismatch'?'unavailable (label/time mismatch)':'unavailable (no recognized label)')+(info.decisionTime?' · closed-candle decision '+info.decisionTime:'');});
  if(fresh&&!labels.length)labels.push('No directional observations in this snapshot.');
  const signature=JSON.stringify(labels);if(list.dataset.signature===signature)return;list.dataset.signature=signature;list.replaceChildren();
  labels.forEach(value=>{const li=document.createElement('li');li.textContent=value;list.appendChild(li)});
}
// Show why some timeframes or H1 comparisons cannot be assessed, not a market verdict.
function updateSetupDataQuality(signals,fresh){
  const box=document.getElementById('setup-data-quality'),message=document.getElementById('setup-data-quality-message'),frames=document.getElementById('setup-data-quality-frames'),h1=document.getElementById('setup-data-quality-h1');
  const h1Bias=fresh?getHTFBias(signals):'UNAVAILABLE';
  const current=document.getElementById('setup-h1-current');
  if(current){const ctx=G.state?.h1_bias_context;current.textContent=h1Bias==='UNAVAILABLE'?'H1 context: unavailable.':'H1 context: '+h1Bias.toLowerCase()+' · closed-candle decision '+ctx.decision_time_utc.replace('T',' ').replace(/(?:Z|\+00:00)$/,' UTC')+' · heuristic, not trade approval.';current.title=h1Bias==='UNAVAILABLE'?'':ctx.decision_time_utc;}
  const invalid=fresh?setupInvalidConfidenceFrames(signals):[],h1Unavailable=fresh&&h1Bias==='UNAVAILABLE';
  const signature=JSON.stringify([fresh,invalid,h1Unavailable,SETUP_STATE.requireMultiTF]);
  if(box.dataset.signature===signature)return {invalid,h1Unavailable};
  box.dataset.signature=signature;box.hidden=!fresh||(!invalid.length&&!h1Unavailable);
  message.textContent=invalid.length?'Setups are hidden for these timeframes because a directional confidence is missing, malformed or outside 0–100%.':'H1 directional evidence is unavailable or invalid.';
  frames.replaceChildren();for(const item of invalid){const li=document.createElement('li');li.textContent=`${item.tf}: ${item.count} invalid directional confidence value${item.count===1?'':'s'}`;frames.appendChild(li)}
  h1.textContent=h1Unavailable?(SETUP_STATE.requireMultiTF?'H1 conflict filter on: non-H1 setups are hidden because H1 context is unavailable.':'H1 conflict filter off: other timeframes may still appear without an H1 comparison.'):'Not a feed authentication or trade approval check.';
  return {invalid,h1Unavailable};
}
// Research setup rendering; session filtering is evaluated in buildSetups.
const setupViewState={signature:null,open:new Set()};
function rSetups(signals){
  const list=document.getElementById("setups-list"),badge=document.getElementById("tab-badge-setups");
  const fresh=window.XauLiveSafety?.isFresh(G.state)===true;
  updateSetupSessionStatus(signals,fresh);
  const quality=updateSetupDataQuality(signals,fresh);
  const setups=fresh?buildSetups(signals):[];
  badge.textContent=fresh?String(setups.length):"—";
  const signature=JSON.stringify([fresh,G.setupFilters.session,signals.length,setups,quality,SETUP_STATE.requireMultiTF,SETUP_STATE.replayInfo]);
  if(signature===setupViewState.signature){list.querySelectorAll('.research-setup-card').forEach((el,i)=>{el.xauLead=setups[i].lead});return;}
  setupViewState.signature=signature;
  const focused=list.contains(document.activeElement)?document.activeElement:null;
  const focusKey=focused?.dataset.setupFocus;
  const oldScroll=list.scrollTop;
  list.replaceChildren();
  const add=(parent,tag,cls,text)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;parent.appendChild(el);return el;};
  const header=add(list,'header','setup-list-head'),heading=add(header,'h3','','Research setups');heading.tabIndex=-1;
  const focusHeading=()=>{if(focused&&document.activeElement===document.body)heading.focus({preventScroll:true});};
  if(!fresh){
    setupViewState.open.clear();add(header,'p','setup-list-summary','Current setup count unavailable.');
    const empty=add(list,'div','setup-empty');add(empty,'strong','','Waiting for verified research data');
    add(empty,'p','','Setups appear after a verified scanner snapshot. Unavailable data is not a confirmed empty result.');focusHeading();return;
  }
  add(header,'p','setup-list-summary',(setups.length===1?'1 setup shown.':`${setups.length} setups shown.`)+(quality.invalid.length||quality.h1Unavailable&&SETUP_STATE.requireMultiTF?' Some timeframes could not be assessed.':' Matching the current rules.'));
  if(!setups.length){
    setupViewState.open.clear();const empty=add(list,'div','setup-empty');
    if(signals.length===0){add(empty,'strong','','No research signals in this scanner cycle');add(empty,'p','','The latest verified snapshot contains no signals to evaluate.');}
    else if(quality.invalid.length||quality.h1Unavailable&&SETUP_STATE.requireMultiTF){add(empty,'strong','','No setups shown');add(empty,'p','','Some timeframes could not be assessed. See the confidence data notice above; this is not a confirmed empty result.');}
    else {add(empty,'strong','','No setups match the current rules');add(empty,'p','','Enabled filters, confluence requirements or expiry may exclude observations. This is not proof of a market opportunity or its absence.');}
    focusHeading();return;
  }
  const liveKeys=new Set(setups.map(s=>String(s.setupKey)));for(const key of setupViewState.open)if(!liveKeys.has(key))setupViewState.open.delete(key);
  for(const su of setups){
    const {lead,confluence:cfl}=su,key=String(su.setupKey),card=add(list,'article','research-setup-card');card.xauLead=lead;
    const top=add(card,'div','setup-card-head'),heading=add(top,'div','setup-card-title');
    add(heading,'p','setup-card-kicker',`${su.tf} · Research grade ${su.grade}`);add(heading,'h4','setup-card-name',lead.name||'Unnamed observation');
    add(top,'span','setup-card-direction '+(su.dir==='BUY'?'buy':'sell'),su.dir);
    if(su.htfMatch==='unavailable')add(card,'p','setup-session-off','H1 context unavailable · H1 conflict filter off.');
    if(!G.setupFilters.session){const context=su.session.state==='unavailable'?'unavailable':su.session.state==='flagged'?'flagged':'recognized, not flagged';add(card,'p','setup-session-off',`Session filter off · ${su.tf} context ${context}.`);}
    const metrics=add(card,'dl','setup-card-metrics');
    function metric(label,value){const box=add(metrics,'div','');add(box,'dt','',label);add(box,'dd','',value);}
    const confidence=signalCardNumber(lead.confidence),validScore=confidence!==null&&confidence>=0&&confidence<=100;
    metric('Confidence score',validScore?confidence+'%':'Not available');
    metric('Matched categories',`${cfl.score} / ${cfl.max}`);
    metric('Directional share',Number.isFinite(su.dirPct)?su.dirPct+'%':'Not available');
    metric('Since first qualified',su.ageMins<1?'Less than 1 min':`${su.ageMins} min`);
    add(card,'p','setup-share-note','Directional share uses the highest confidence per unique timeframe, direction and name; it is not a win probability.');
    add(card,'h5','setup-level-heading','Research levels');
    const levels=add(card,'dl','setup-card-levels');
    for(const [label,value] of [['Entry · USD',lead.entry],['Invalidation · USD',lead.sl],['Target · USD',lead.tp]]){
      const box=add(levels,'div','');add(box,'dt','',label);const val=signalCardPrice(value);add(box,'dd','',val==='—'?'Not available':val);
    }
    const live=signalCardNumber(lead.live_rr),base=signalCardNumber(lead.rr),rr=live!==null&&live>0?live:base!==null&&base>0?base:null;
    const rbox=add(levels,'div','');add(rbox,'dt','',live!==null&&live>0?'Live R:R':'Snapshot R:R');add(rbox,'dd','',rr===null?'Not available':'1:'+rr);
    const details=add(card,'details','setup-card-context');details.open=setupViewState.open.has(key);
    const summary=add(details,'summary','','Research context');summary.dataset.setupFocus='context:'+key;
    const body=add(details,'div','setup-context-body');
    const reasonLabels=cfl.reasons.map(r=>(CAT_META[r.cat]||{label:r.cat}).label);
    add(body,'p','',`Matched categories: ${reasonLabels.length?reasonLabels.join(', '):'Not available'}.`);
    const evidence=add(body,'section','setup-evidence');
    add(evidence,'h5','setup-evidence-heading','Category evidence');
    add(evidence,'p','setup-evidence-intro','Each unique observation can fill at most one category. Deterministic matching does not establish independent confirmation.');
    const evidenceList=add(evidence,'ul','setup-evidence-list');
    for(const reason of cfl.reasons){
      const row=add(evidenceList,'li','setup-evidence-row');
      add(row,'span','setup-evidence-category',(CAT_META[reason.cat]||{label:reason.cat}).label);
      add(row,'span','setup-evidence-source',typeof reason.name==='string'&&reason.name?reason.name:'Unnamed observation');
    }
    const evidenceCounts=new Map();
    for(const reason of cfl.reasons)evidenceCounts.set(reason.signal,(evidenceCounts.get(reason.signal)||0)+1);
    const overlaps=[...evidenceCounts.values()].filter(count=>count>1);
    if(overlaps.length) add(evidence,'p','setup-evidence-overlap',`${overlaps.length} displayed observation${overlaps.length===1?'':'s'} matched ${overlaps.reduce((a,b)=>a+b,0)} categories. Category matches are not independent.`);
    add(evidence,'p','setup-evidence-note','Session context is assessed separately and does not contribute a directional category.');
    add(body,'p','',`Session (${su.tf}): ${su.session?.name||'Unavailable'}${su.session?.decisionTime?' · closed-candle decision '+su.session.decisionTime:''}${G.setupFilters.session?'':' · filter off'}.`);
    add(body,'p','',su.htfMatch==='unavailable'?'H1 context: unavailable; conflict filter is off.':su.htfMatch==='pass'?'H1 context: aligned.':su.htfMatch==='warn'?'H1 context: conflicts while filter is off.':su.tf==='H1'?'H1 context: comparison not applicable to H1.':'H1 context: no directional comparison available.');
    if(su.keyLvl?.hit)add(body,'p','',`Nearby level: ${su.keyLvl.name} · ${su.keyLvl.dist} USD price difference (rounded). The match may be the setup itself, not independent confirmation.`);
    if(lead.lifecycle_status)add(body,'p','',`Research lifecycle: ${String(lead.lifecycle_status)}.`);
    if(su.newsRisk?.risk)add(body,'p','setup-context-warning','Calendar-risk time/day heuristic active. This is not a verified news event or trading advice.');
    if(su.replay&&su.replay.total>=3) add(body,'p','',`Stored strategy group: ${su.replay.total} observations · ${su.replay.win_rate}% observed win rate · ${su.replay.total_r}R total. Source: bound research database, snapshot ${SETUP_STATE.replayInfo.generated}; History-wide policy/method cohorts: ${SETUP_STATE.replayInfo.cohortSummary}; the strategy group can mix them. Data may change after refresh; not a forecast.`);
    else if(su.replay&&su.replay.total>0)add(body,'p','',`${su.replay.total} stored strategy-group observation(s); too few for a summary. Snapshot ${SETUP_STATE.replayInfo.generated}; policies and methods may be mixed.`);
    else add(body,'p','',SETUP_STATE.replayInfo.status==='empty'?'No completed outcomes were reported at the last check; account matching was not verified.':SETUP_STATE.replayInfo.status==='loading'?'Stored history is being checked.':'Stored strategy history unavailable or no exact group match.');
    details.addEventListener('toggle',()=>{if(details.open)setupViewState.open.add(key);else setupViewState.open.delete(key)});
    const button=add(card,'button','setup-card-action','View signal detail');button.type='button';button.dataset.setupFocus='detail:'+key;button.addEventListener('click',()=>clickS(card.xauLead));
  }
  list.scrollTop=oldScroll;
  if(focusKey){const replacement=[...list.querySelectorAll('[data-setup-focus]')].find(el=>el.dataset.setupFocus===focusKey);if(replacement)replacement.focus({preventScroll:true});else focusHeading();}
  else focusHeading();
}

// ── Canvas chart ─────────────────────────────────────────────
let canvas,ctx;
const PAD={top:24,right:88,bottom:36,left:12};
const VOL_H=44,VOL_GAP=8;
function initCanvas(){canvas=document.getElementById("cc");ctx=canvas.getContext("2d");resize();const redraw=()=>{resize();draw();};window.addEventListener("resize",redraw);if(typeof ResizeObserver!=='undefined')new ResizeObserver(redraw).observe(document.getElementById('chart-area'));window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change',redraw);}
function resize(){const a=document.getElementById("chart-area");canvas.width=a.clientWidth;canvas.height=a.clientHeight;canvas.style.width=a.clientWidth+"px";canvas.style.height=a.clientHeight+"px";}
function emaC(v,s){let k=2/(s+1),e=v[0];return v.map(x=>{e=x*k+e*(1-k);return e;});}
function chartUnavailable(reason){
  const empty=document.getElementById("chart-empty");
  if(ctx&&canvas)ctx.clearRect(0,0,canvas.width,canvas.height);
  if(canvas){canvas.setAttribute('aria-hidden','true');canvas.setAttribute('aria-label',reason==='scale'?'Chart unavailable: price scale cannot be displayed clearly.':'No valid candles available for '+G.cTF);}
  if(empty){
    const title=empty.querySelector('.chart-empty-title'),copy=empty.querySelector('.chart-empty-copy'),steps=empty.querySelector('.chart-empty-steps');
    const t=reason==='scale'?'Chart scale unavailable':'Waiting for a complete market snapshot';
    const c=reason==='scale'?'Labels cannot distinguish or fit this price range. Try expanding the chart, choosing another timeframe or turning off Trade Levels.':'The chart appears after the scanner validates enough closed candles across the available timeframes.';
    if(title.textContent!==t)title.textContent=t;if(copy.textContent!==c)copy.textContent=c;
    steps.style.display=reason==='scale'?'none':'flex';empty.style.display='flex';
  }
  document.getElementById('cst').textContent=G.cTF+(reason==='scale'?' · Chart scale unavailable':' · No verified candle data');
}
function draw(){
  if(!ctx||!canvas)return;
  const empty=document.getElementById("chart-empty");
  const extent=window.XauDashboardView.priceExtent(G.candles,G.showLvl&&G.sel?[signalCardNumber(G.sel.entry),signalCardNumber(G.sel.sl),signalCardNumber(G.sel.tp)]:[]);
  if(!extent){chartUnavailable('data');return;}
  if(canvas.width<=PAD.left+PAD.right||canvas.height<=160){chartUnavailable('scale');return;}
  const data=G.candles,n=data.length,W=canvas.width,H=canvas.height;
  ctx.fillStyle=window.XauDashboardView.color("--bg1","#202328");ctx.fillRect(0,0,W,H);
  const plotH=H-PAD.top-PAD.bottom-(G.showVol?VOL_H+VOL_GAP:0);
  const volY=PAD.top+plotH+VOL_GAP;
  const opens=data.map(c=>c.o),closes=data.map(c=>c.c),highs=data.map(c=>c.h),lows=data.map(c=>c.l),vols=data.map(c=>c.v||0);
  const pMin=extent.min,pMax=extent.max;
  const averages=G.showEMA?[emaC(closes,21),emaC(closes,50),emaC(closes,100)]:[];
  const last=closes[n-1],averageEnds=averages.map(a=>a[n-1]);
  ctx.font="bold 14px Consolas";
  const scale=window.XauDashboardView.priceScale(pMin,pMax,[last,...averageEnds],PAD.right-6,text=>ctx.measureText(text).width);
  if(!scale){chartUnavailable('scale');return;}
  if(empty)empty.style.display="none";
  canvas.removeAttribute('aria-hidden');
  canvas.setAttribute('aria-label',G.cTF+' closed-candle chart; '+n+' bars. Last close '+scale.format(last)+'. Price labels are rounded. Horizontal spacing follows candle order; source clock labels omit date and offset.');
  const plotW=W-PAD.left-PAD.right;
  const xOf=i=>PAD.left+(i+0.5)*plotW/n;
  const yOf=p=>PAD.top+(1-(p-pMin)/(pMax-pMin))*plotH;
  const maxVolume=vols.reduce((max,v)=>Math.max(max,v),0)||1;
  const yVol=v=>volY+VOL_H-v/maxVolume*VOL_H*0.88;
  const cW=Math.max(0.8,plotW/n*0.72);
  const lastY=yOf(closes[n-1]);
  ctx.strokeStyle=window.XauDashboardView.color("--bdr","#48515d");ctx.lineWidth=0.5;
  for(let i=0;i<=5;i++){const y=PAD.top+i*(plotH/5);ctx.beginPath();ctx.moveTo(PAD.left,y);ctx.lineTo(W-PAD.right,y);ctx.stroke();const p=pMax-(i/5)*(pMax-pMin);ctx.fillStyle=window.XauDashboardView.color("--muted","#b6c0ce");ctx.font="14px Consolas";ctx.textAlign="left";if(Math.abs(y-lastY)>20)ctx.fillText(scale.labels[i],W-PAD.right+3,y+3);}
  if(G.showVol){ctx.fillStyle="rgba(28,42,66,.3)";ctx.fillRect(PAD.left,volY,plotW,VOL_H);for(let i=0;i<n;i++){const x=xOf(i),yv=yVol(vols[i]),bw=Math.max(0.8,cW*0.8);ctx.fillStyle=closes[i]>=opens[i]?"rgba(0,224,150,.2)":"rgba(255,51,85,.2)";ctx.fillRect(x-bw/2,yv,bw,volY+VOL_H-yv);}const vma=emaC(vols,20);ctx.strokeStyle="rgba(240,180,41,.45)";ctx.lineWidth=1;ctx.beginPath();for(let i=0;i<n;i++){const x=xOf(i),y=yVol(vma[i]);i===0?ctx.moveTo(x,y):ctx.lineTo(x,y);}ctx.stroke();ctx.strokeStyle="rgba(28,42,66,.6)";ctx.lineWidth=0.5;ctx.beginPath();ctx.moveTo(PAD.left,volY);ctx.lineTo(W-PAD.right,volY);ctx.stroke();}
  if(G.showEMA){const [e21,e50,e100]=averages;[[e21,tokenColor("--purple","#9a6aef"),"21"],[e50,tokenColor("--blue","#3dacff"),"50"],[e100,tokenColor("--gold","#f0b429"),"100"]].forEach(([e,col,lbl])=>{ctx.strokeStyle=col;ctx.lineWidth=1.4;ctx.setLineDash(lbl==="50"?[6,3]:lbl==="100"?[2,3]:[]);ctx.beginPath();for(let i=8;i<n;i++){const x=xOf(i),y=yOf(e[i]);i===8?ctx.moveTo(x,y):ctx.lineTo(x,y);}ctx.stroke();ctx.setLineDash([]);});}
  document.getElementById("cst").textContent=G.cTF+" · "+n+" bars · Close "+scale.format(last)+(G.showEMA?" · EMA 21 "+scale.format(averageEnds[0])+" · EMA 50 "+scale.format(averageEnds[1])+" · EMA 100 "+scale.format(averageEnds[2]):"");
  if(G.showLvl&&G.sel){const dL=(price,col)=>{const p=signalCardNumber(price);if(p===null||p<=0)return;const y=yOf(p);if(y<PAD.top||y>PAD.top+plotH)return;ctx.strokeStyle=col;ctx.lineWidth=1;ctx.setLineDash([4,3]);ctx.beginPath();ctx.moveTo(PAD.left,y);ctx.lineTo(W-PAD.right,y);ctx.stroke();ctx.setLineDash([]);};dL(G.sel.entry,tokenColor("--gold","#f0b429"));dL(G.sel.tp,tokenColor("--green","#00e096"));dL(G.sel.sl,tokenColor("--red","#ff3355"));}
  for(let i=0;i<n;i++){const x=xOf(i),o=yOf(opens[i]),cl=yOf(closes[i]),h=yOf(highs[i]),l=yOf(lows[i]),bull=closes[i]>=opens[i],col=window.XauDashboardView.color(bull?"--green":"--red",bull?"#8ad2a7":"#ff9b9f");ctx.strokeStyle=col;ctx.lineWidth=0.8;ctx.beginPath();ctx.moveTo(x,h);ctx.lineTo(x,l);ctx.stroke();const bTop=Math.min(o,cl),bH=Math.max(Math.abs(cl-o),1);ctx.fillStyle=bull?window.XauDashboardView.color("--bg1","#202328"):col;ctx.strokeStyle=col;ctx.lineWidth=1.2;ctx.fillRect(x-cW/2,bTop,cW,bH);ctx.strokeRect(x-cW/2,bTop,cW,bH);}
  ctx.fillStyle=window.XauDashboardView.color("--muted","#b6c0ce");ctx.font="14px Consolas";ctx.textAlign="center";const step=Math.max(1,Math.floor(n/Math.max(2,Math.floor(plotW/110))));let lastClock='',lastRight=PAD.left;for(let i=step;i<n;i+=step){const x=xOf(i),t=window.XauDashboardView.sourceTimeLabel(data[i].t),half=ctx.measureText(t).width/2;if(!t||t===lastClock||x-half<lastRight+4||x+half>W-PAD.right-4)continue;ctx.fillText(t,x,H-PAD.bottom+18);lastClock=t;lastRight=x+half;}
  ctx.strokeStyle="rgba(240,180,41,.4)";ctx.lineWidth=0.7;ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(PAD.left,lastY);ctx.lineTo(W-PAD.right,lastY);ctx.stroke();ctx.setLineDash([]);ctx.fillStyle="rgba(240,180,41,.9)";ctx.fillRect(W-PAD.right,lastY-11,PAD.right,22);ctx.fillStyle="#000";ctx.font="bold 14px Consolas";ctx.textAlign="center";ctx.fillText(scale.format(last),W-PAD.right+PAD.right/2,lastY+3);
}

// ── Render top bar ────────────────────────────────────────────
function rTop(d){
  const p=typeof d.price==='number'&&Number.isFinite(d.price)&&d.price>0?d.price:null;
  const pe=document.getElementById('pv'),ce=document.getElementById('pc'),note=document.getElementById('quote-change-note');
  const numeric=n=>typeof n==='number'&&Number.isFinite(n);
  const validChange=!!p&&d.change_baseline_known===true&&numeric(d.change)&&numeric(d.change_pct);
  const showNumber=(n,digits)=>{if(n===0)n=0;return Math.abs(n)>=1e12?n.toExponential(3):n.toFixed(digits);};
  const signed=(n,digits)=>(n>0?'+':'')+showNumber(n,digits);
  if(p){
    pe.textContent='$'+(p<1e-6||p>=1e15?p.toExponential(6):p.toLocaleString('en',{minimumFractionDigits:2,maximumFractionDigits:6}));
    if(p!==G.prevP&&G.prevP){pe.style.animation='none';pe.offsetHeight;pe.style.animation=p>=G.prevP?'fg .4s':'fr .4s';pe.style.color=p>=G.prevP?'var(--green)':'var(--red)';setTimeout(()=>pe.style.color='var(--text)',450);}
    G.prevP=p;
  }else{pe.textContent='—';G.prevP=0;}
  if(validChange){
    ce.textContent=signed(d.change,2)+' ('+signed(d.change_pct,3)+'%)';
    ce.style.color=d.change>0?'var(--green)':d.change<0?'var(--red)':'var(--muted)';
    note.textContent='Rounded; prior completed scans may be separated by gaps.';
    note.dataset.state='available';
  }else{
    ce.textContent='—';ce.style.color='var(--muted)';
    note.textContent='Previous completed scan or change unavailable.';note.dataset.state='unavailable';
  }
  document.getElementById("bv").textContent=d.bid?"$"+d.bid:"--";
  document.getElementById("av").textContent=d.ask?"$"+d.ask:"--";
  document.getElementById("spv").textContent=numeric(d.spread)&&d.spread>=0?(d.spread>0&&(d.spread<1e-6||d.spread>=1e12)?d.spread.toExponential(6):new Intl.NumberFormat("en-US",{maximumFractionDigits:6}).format(d.spread)):"--";
  const scanCount=d.publication?.scan_count;
  document.getElementById('scv').textContent=Number.isSafeInteger(scanCount)&&scanCount>0?String(scanCount):'—';
  const stamp=typeof d.timestamp==='string'?d.timestamp:'';
  const time=/^(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d$/.test(stamp)?stamp:'--:--:--';
  document.getElementById('cts').textContent=time;
  const sess=getSessionQuality(d.research_context,'M5',true,d.publication?.last_scan_epoch);
  const sessionEl=document.getElementById('sesv');
  sessionEl.textContent=sess.state==='unavailable'?'—':sess.name;
  sessionEl.title=sess.decisionTime?'M5 closed-candle decision: '+sess.decisionTime:'M5 session context unavailable';
  const now=new Date(),dy=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
  document.getElementById('sday').textContent=dy[now.getDay()]+' '+now.toLocaleTimeString('en',{hour:'2-digit',minute:'2-digit'});
}

function rBias(sigs){
  const bc=sigs.filter(s=>s.direction==="BULLISH").length,sc=sigs.filter(s=>s.direction==="BEARISH").length,hcb=sigs.filter(s=>s.direction==="BULLISH"&&s.confidence>=80).length,hcs=sigs.filter(s=>s.direction==="BEARISH"&&s.confidence>=80).length,el=document.getElementById("bdir"),tx=document.getElementById("btxt");
  if(bc>sc+5){el.textContent="▲ BULLISH";el.className="bull";tx.textContent=bc+" buy · "+hcb+" high-conf · Lean LONG";document.getElementById("sbias").textContent="Bias: BULLISH";}
  else if(sc>bc+5){el.textContent="▼ BEARISH";el.className="bear";tx.textContent=sc+" sell · "+hcs+" high-conf · Lean SHORT";document.getElementById("sbias").textContent="Bias: BEARISH";}
  else if(!bc&&!sc){el.textContent="SCANNING...";el.className="mixed";tx.textContent="Waiting...";document.getElementById("sbias").textContent='Bias: —';}
  else{el.textContent="↔ MIXED";el.className="mixed";tx.textContent=bc+" buy · "+sc+" sell · Wait for alignment";document.getElementById("sbias").textContent="Bias: MIXED";}
}

function rTFC(sigs){
  ["M1","M5","M15","H1"].forEach(tf=>{
    const ps=sigs.filter(s=>s.timeframe===tf),bc=ps.filter(p=>p.direction==="BULLISH").length,sc=ps.filter(p=>p.direction==="BEARISH").length,se=document.getElementById("tsg-"+tf),ce=document.getElementById("tcnt-"+tf);
    if(bc>sc){se.textContent="▲ BUY";se.style.color="var(--green)";}else if(sc>bc){se.textContent="▼ SELL";se.style.color="var(--red)";}else{se.textContent="–";se.style.color="var(--muted)";}
    ce.textContent=ps.length;
  });
  document.getElementById("cA").textContent=sigs.length;
  [["M1","c1"],["M5","c5"],["M15","c15"],["H1","cH"]].forEach(([tf,id])=>document.getElementById(id).textContent=sigs.filter(s=>s.timeframe===tf).length);
}

// Display-only formatting: missing or invalid levels are never represented as zero.
function signalCardNumber(value){
  if(typeof value==="number")return Number.isFinite(value)?value:null;
  if(typeof value!=="string")return null;
  const text=value.trim();
  if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(text))return null;
  const n=Number(text);return Number.isFinite(n)?n:null;
}
function signalCardPrice(value,grouped=false){
  const n=signalCardNumber(value);
  if(n===null||n<=0)return "—";
  if(n<0.005)return "< $0.01";
  if(n>=1e12)return "$"+n.toExponential(6);
  return "$"+n.toLocaleString("en-US",{useGrouping:grouped===true,minimumFractionDigits:2,maximumFractionDigits:2});
}
function rSL(sigs){
  const list=document.getElementById("siglist"),notice=document.getElementById("signal-focus-notice");
  if(!list.xauFocusNoticeReady){
    list.xauFocusNoticeReady=true;
    document.addEventListener('focusin',event=>{if(event.target.id!=='signal-list-heading'){notice.hidden=true;notice.textContent='';}});
  }
  let filt=G.aTF==="ALL"?sigs:sigs.filter(s=>s.timeframe===G.aTF);
  if(G.aStrat!=="ALL")filt=filt.filter(s=>mS(s.name,G.aStrat));
  const seen=new Set(),uniq=[];
  filt.forEach(s=>{const k=s.name+s.direction+s.timeframe;if(!seen.has(k)){seen.add(k);uniq.push(s);}});
  document.getElementById("ssct").textContent=uniq.length+" signals";
  const shown=uniq.slice(0,30),fresh=window.XauLiveSafety.isFresh(G.state),signature=JSON.stringify([fresh,G.aTF,G.aStrat,sigs.length,uniq.length,shown]);
  if(list.xauRenderSignature===signature){list.querySelectorAll('.sc').forEach((card,i)=>card.xauSignal=shown[i]);return;}
  list.xauRenderSignature=signature;
  const oldFocus=list.contains(document.activeElement)?document.activeElement.closest('.sc'):null;
  const focusSignal=oldFocus?.xauSignal;
  // If a refresh removes the focused card, preserve keyboard context without scrolling.
  // Never move focus if the user has already moved elsewhere.
  function restoreCardFocus(){
    if(!oldFocus)return;
    queueMicrotask(()=>{
      if(document.activeElement!==document.body)return;
      const replacement=focusSignal&&[...list.querySelectorAll('.sc')].find(card=>sameSignal(card.xauSignal,focusSignal)&&card.xauSignal.direction===focusSignal.direction);
      if(replacement){if(!replacement.hasAttribute('tabindex'))replacement.tabIndex=-1;replacement.focus({preventScroll:true});return;}
      const heading=document.getElementById('signal-list-heading');
      if(heading){notice.textContent='The focused card changed or was removed during an update. Focus moved to Research signals.';notice.hidden=false;heading.focus({preventScroll:true});}
    });
  }
  if(!uniq.length){list.innerHTML="<div class='empty'>No signals · "+G.aTF+" · "+G.aStrat+"</div>";restoreCardFocus();return;}
  list.innerHTML=shown.map(s=>{
    const dir=s.direction==="BULLISH"?"buy":s.direction==="BEARISH"?"sell":"watch",score=signalCardNumber(s.confidence),ratio=signalCardNumber(s.rr),validScore=score!==null&&score>=0&&score<=100,cc=validScore?(score>=80?"var(--green)":score>=70?"var(--gold)":"var(--red)"):"var(--muted)",sp=isSt(s.name);
    const scoreText=validScore?esc(String(s.confidence))+"%":"—",rrText=ratio!==null&&ratio>0?"1:"+esc(String(s.rr)):"—";
    return "<div class='sc "+dir+(sp?" strat":"")+"' onclick='clickS("+jsLiteral(s)+")'><div class='sc1'><span class='sbdg "+dir+"'>"+esc(s.signal)+"</span><span class='stf'>"+esc(s.timeframe)+"</span><span class='sname'>"+(sp?"★ ":"")+esc(s.name)+"</span><span class='scnf' style='color:"+cc+"'>"+scoreText+"</span></div><div class='sc2'><span>E:"+esc(signalCardPrice(s.entry))+"</span><span class='r'>SL:"+esc(signalCardPrice(s.sl))+"</span><span class='g'>TP:"+esc(signalCardPrice(s.tp))+"</span><span style='color:var(--gold)'>"+rrText+"</span></div></div>";
  }).join("");
  const cards=[...list.querySelectorAll('.sc')];cards.forEach((card,i)=>card.xauSignal=shown[i]);
  restoreCardFocus();
}

// The same identity is used for selection, refresh and review navigation.
function sameSignal(a,b){return !!a&&!!b&&['name','timeframe','timestamp','signal','entry','sl','tp'].every(key=>a[key]===b[key]);}
function clickS(s){
  if(!window.XauLiveSafety.isFresh(G.state))return;
  const current=G.signals.find(x=>sameSignal(x,s));
  if(!current)return;
  s=current; // Never render stale history or card payloads when a current match exists.
  G.sel=s;
  const dir=s.direction==="BULLISH"?"buy":s.direction==="BEARISH"?"sell":"watch";
  document.getElementById("btcard").className=dir;
  const bp=document.getElementById("bpill");bp.textContent=s.signal;bp.className="spill "+dir;
  document.getElementById("bname").textContent=s.name;
  document.getElementById("bname").style.color=dir==="buy"?"var(--green)":dir==="sell"?"var(--red)":"var(--gold)";
  const[sl,sc,sb]=sLbl(s.name),bs=document.getElementById("bstrat");bs.textContent=sl;bs.style.background=sb;bs.style.color=sc;
  // Presentation only: unavailable values must not look like real prices or scores.
  const detailPrice=(id,value)=>{
    const shown=signalCardPrice(value,true),el=document.getElementById(id);
    el.textContent=shown==="—"?"Not available":shown;
    el.dataset.unavailable=String(shown==="—");
  };
  detailPrice("lv-e",s.entry);detailPrice("lv-s",s.sl);detailPrice("lv-t",s.tp);
  const rr=signalCardNumber(s.rr),ratioValid=rr!==null&&rr>0,ratioEl=document.getElementById("lv-r");
  ratioEl.textContent=ratioValid?"1:"+rr:"Not available";ratioEl.dataset.unavailable=String(!ratioValid);
  document.getElementById("lv-f").textContent=s.timeframe||"—";
  const score=signalCardNumber(s.confidence),scoreValid=score!==null&&score>=0&&score<=100;
  const cc=scoreValid?(score>=80?"var(--green)":score>=70?"var(--gold)":"var(--red)"):"var(--muted)";
  document.getElementById("cnfp").textContent=scoreValid?score+"%":"Not available";document.getElementById("cnfp").style.color=cc;
  document.getElementById("confidence-track").hidden=!scoreValid;
  document.getElementById("cnfb").style.width=scoreValid?score+"%":"0%";document.getElementById("cnfb").style.background=cc;
  document.getElementById("bnotes").textContent=s.notes||"";
  // Show 20-bar context if present
  const ctxEl = document.getElementById("bcontext");
  if(ctxEl){
    if(s.context && s.context.length > 10){
      const gradeM = s.context.match(/Grade ([ABC])/);
      const grade = gradeM ? gradeM[1] : "";
      const gradeC = grade==="A" ? "var(--green)" : grade==="B" ? "var(--gold)" : "var(--muted)";
      const shortCtx = s.context.replace(/\[20-BAR CONTEXT \| /,"").replace(/\]/,"");
      ctxEl.innerHTML = "<span style='color:"+gradeC+";font-weight:bold'>Grade "+grade+"</span> &nbsp;" + esc(shortCtx.substring(0,160));
      ctxEl.style.display="block";
    } else {
      ctxEl.style.display="none";
    }
  }
  document.getElementById("ll-e").textContent="ENTRY  "+signalCardPrice(s.entry);
  document.getElementById("ll-t").textContent="TP     "+signalCardPrice(s.tp);
  document.getElementById("ll-s").textContent="SL     "+signalCardPrice(s.sl);
  rCL(s);rSP(G.signals);draw();
}

function rCL(s){
  const rawRr=signalCardNumber(s.rr),rr=rawRr!==null&&rawRr>0?rawRr:null;
  const rawScore=signalCardNumber(s.confidence),c=rawScore!==null&&rawScore>=0&&rawScore<=100?rawScore:null;
  const sp=isSt(s.name), rows=Array.isArray(G.state?.signals)?G.state.signals:[];
  // A different timeframe, absence, unrecognized label, or contradictory labels
  // cannot establish the state of either context for this observation.
  const tf=typeof s.timeframe==='string'&&s.timeframe.trim()?s.timeframe:null;
  const tfLabel=tf||'selected timeframe';
  // A present, malformed context field fails closed; only older servers without
  // the field use the directional signal list as a compatibility fallback.
  const hasAlligatorContext=!!G.state&&Object.prototype.hasOwnProperty.call(G.state,'alligator_context');
  const contextRows=hasAlligatorContext?(Array.isArray(G.state.alligator_context)?G.state.alligator_context:[]):rows;
  const sameTimeframe=(type)=>tf?contextRows.filter(x=>x&&x.type===type&&x.timeframe===tf):[];
  const singleKnown=(candidates,known)=>{
    const names=[...new Set(candidates.map(x=>x.name))];
    return names.length===1&&Object.prototype.hasOwnProperty.call(known,names[0])?names[0]:null;
  };
  const alligatorNames={
    'Alligator SLEEPING — DO NOT TRADE':false,
    'Alligator EATING UP (Strong Uptrend)':true,
    'Alligator EATING DOWN (Strong Downtrend)':true,
    'Alligator AWAKENING':true
  };
  const alligatorCandidates=sameTimeframe('BILLWILLIAMS').filter(x=>typeof x.name!=='string'||/^alligator\b/i.test(x.name));
  let aName=singleKnown(alligatorCandidates,alligatorNames);
  const times=[...new Set(alligatorCandidates.map(x=>x.decision_time_utc).filter(x=>contextDecisionMillis(x)!==null))];
  const aTime=times.length===1?new Date(times[0]).toISOString().replace('.000Z','Z'):null;
  const allowedDirections={'Alligator SLEEPING — DO NOT TRADE':['NEUTRAL'],'Alligator EATING UP (Strong Uptrend)':['BULLISH'],'Alligator EATING DOWN (Strong Downtrend)':['BEARISH'],'Alligator AWAKENING':['BULLISH','BEARISH']};
  if(hasAlligatorContext && (!aTime || !Number.isFinite(G.state?.publication?.last_scan_epoch) || Date.parse(aTime)>1000*(G.state.publication.last_scan_epoch+1) || !alligatorCandidates.every(x=>x.decision_time_utc===times[0] && (allowedDirections[x.name]||[]).includes(x.direction)))) aName=null;
  const aState=aName===null?null:alligatorNames[aName];
  const session=sessionQualityForState(rows,tf),sName=session.state==='unavailable'?null:session.name;
  const badS=sName===null?null:!session.ok;
  const items=[
    {p:c===null?null:c>=75,l:c===null?"Confidence ≥75% — not available":"Confidence ≥75% ("+c+"%)"},
    {p:rr===null?null:rr>=2,l:rr===null?"R:R ratio ≥1:2 — not available":"R:R ratio ≥1:2 (1:"+rr+")"},
    {p:sp,l:"Recognized strategy name"},
    {p:c===null?null:c>=68,l:c===null?"Confidence ≥68% — not available":"Confidence ≥68% ("+c+"%)"},
    {p:rr===null?null:rr>=3,l:rr===null?"R:R ratio ≥1:3 — not available":"R:R ratio ≥1:3"},
    {p:aState,l:aName===null?'Alligator context unavailable · '+tfLabel:'Alligator not sleeping · '+tfLabel+': '+aName+(aTime?' · closed-candle decision '+aTime:'')},
    {p:badS===null?null:!badS,w:badS===true,l:sName===null?'Session context unavailable · '+tfLabel+(session.reason==='label-time-mismatch'?' · label/time mismatch':''):badS?'Session flagged by this checklist · '+tfLabel+': '+sName+(session.decisionTime?' · closed-candle decision '+session.decisionTime:''):'Session not flagged by this checklist · '+tfLabel+': '+sName+(session.decisionTime?' · closed-candle decision '+session.decisionTime:'')}
  ];
  const container=document.getElementById("cl-items");container.replaceChildren();
  const selected=document.createElement("p");selected.className="active-selected";selected.textContent="Selected: "+s.name+" · "+(s.timeframe||"—");container.appendChild(selected);
  for(const it of items){
    const cls=it.w?"warn":it.p===null?"unknown":it.p?"pass":"fail",mk=it.w?"!":it.p===null?"?":it.p?"✓":"×";
    const row=document.createElement("div"),marker=document.createElement("div"),label=document.createElement("span");
    row.className="ci "+cls;marker.className="ck";marker.setAttribute("role","img");marker.setAttribute("aria-label",it.w?"Warning":it.p===null?"Unavailable":it.p?"Passed":"Failed");marker.textContent=mk;label.textContent=it.l;
    const status=document.createElement("span");status.className="checklist-status";status.textContent=it.w?'Caution':it.p===null?'Unavailable':it.p?'Matched':'Not met';
    row.append(marker,label,status);container.appendChild(row);
  }
}

// Active observations are presentation-only; keep notes open across matching updates.
const activePanelState={showAll:false,open:new Set(),signature:null};
function activeKey(s,i){return JSON.stringify([s.name,s.timeframe,s.timestamp,s.signal,i]);}
function rSP(sigs){
  const panel=document.getElementById("strat-panel"),fresh=window.XauLiveSafety.isFresh(G.state);
  const ss=fresh?sigs.filter(s=>isSt(s.name)):[];
  document.getElementById("tab-badge-active").textContent=fresh?String(ss.length):"—";
  const signature=JSON.stringify([fresh,ss,activePanelState.showAll,G.sel&&[G.sel.name,G.sel.timeframe,G.sel.timestamp,G.sel.signal,G.sel.entry,G.sel.sl,G.sel.tp]]);
  if(signature===activePanelState.signature)return;
  activePanelState.signature=signature;
  // Preserve focus where possible when a changed snapshot replaces the cards.
  const focused=panel.contains(document.activeElement)?document.activeElement:null;
  const focusKey=focused?.dataset.activeFocus;
  const priorScroll=panel.scrollTop;
  panel.replaceChildren();
  const add=(parent,tag,cls,text)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;parent.appendChild(el);return el;};
  add(panel,'h3','active-heading','Active research observations');
  if(!fresh){activePanelState.showAll=false;activePanelState.open.clear();add(panel,'p','active-empty','Feed unavailable or unverified. Current observations cannot be confirmed.');return;}
  if(!ss.length){activePanelState.open.clear();add(panel,'p','active-empty','No active strategy observations in the verified current snapshot.');return;}
  const keys=new Set(ss.map(activeKey));for(const key of activePanelState.open)if(!keys.has(key))activePanelState.open.delete(key);
  const shown=activePanelState.showAll?ss:ss.slice(0,6);
  add(panel,'p','active-count',`Showing ${shown.length} of ${ss.length} observations in the current snapshot.`);
  shown.forEach((s,i)=>{
    const card=add(panel,'article','active-card');const selected=sameSignal(s,G.sel);card.dataset.selected=String(selected);const header=add(card,'div','active-card-head');
    add(header,'h4','active-name',s.name||'Unnamed observation');
    const dir=s.direction==='BULLISH'?'BUY':s.direction==='BEARISH'?'SELL':'WATCH';
    add(header,'span','active-direction '+dir.toLowerCase(),dir);
    if(selected)add(card,'p','active-current','Selected for signal detail');
    const score=signalCardNumber(s.confidence),ratio=signalCardNumber(s.rr);
    const scoreText=score!==null&&score>=0&&score<=100?score+'%':'not available';
    const ratioText=ratio!==null&&ratio>0?'1:'+ratio:'not available';
    add(card,'p','active-meta',`${s.signal||'—'} · ${s.timeframe||'—'} · Confidence ${scoreText} · R:R ${ratioText}`);
    const levels=add(card,'dl','active-levels');
    for(const [label,value] of [['Entry',s.entry],['Invalidation',s.sl],['Target',s.tp]]){
      const box=add(levels,'div','');add(box,'dt','',label);const n=signalCardNumber(value),available=n!==null&&n>0;if(!available)levels.classList.add('has-unavailable');add(box,'dd','',available?String(value):'Not available');
    }
    if(s.notes){const d=add(card,'details','active-notes');const key=activeKey(s,i);d.open=activePanelState.open.has(key);const summary=add(d,'summary','','Research notes');summary.dataset.activeFocus='notes:'+key;add(d,'p','',String(s.notes));d.addEventListener('toggle',()=>{if(d.open)activePanelState.open.add(key);else activePanelState.open.delete(key)});}
    const button=add(card,'button','active-select','Select for signal detail');button.type='button';button.dataset.activeFocus='select:'+activeKey(s,i);button.addEventListener('click',()=>clickS(s));
  });
  if(ss.length>6){const button=add(panel,'button','active-more',activePanelState.showAll?'Show fewer':'Show all observations');button.type='button';button.dataset.activeFocus='more';button.addEventListener('click',()=>{activePanelState.showAll=!activePanelState.showAll;activePanelState.signature=null;rSP(sigs);panel.querySelector('[data-active-focus="more"]')?.focus({preventScroll:true});});}
  panel.scrollTop=priorScroll;
  if(focusKey){const replacement=[...panel.querySelectorAll('[data-active-focus]')].find(el=>el.dataset.activeFocus===focusKey);replacement?.focus({preventScroll:true});}
}

function rPC(sigs){
  const c={s1:0,s2:0,s3:0,s4:0,ch:0,ca:0,sr:0,sm:0,ind:0,bw:0,vol:0,sess:0,kz:0,fib:0,htf:0,prob:0};
  sigs.forEach(s=>{if(s.name.includes("Resistance-Flip")||s.name.includes("Support-Flip"))c.s1++;else if(s.name.includes("Consolidation Breakout"))c.s2++;else if(s.name.includes("EMA Trend Pullback"))c.s3++;else if(s.name.includes("Stop-Hunt Reversal"))c.s4++;else if(s.type==="CHART")c.ch++;else if(s.type==="CANDLE")c.ca++;else if(s.type==="SR")c.sr++;else if(s.type==="SMC")c.sm++;else if(s.type==="INDICATOR")c.ind++;else if(s.type==="BILLWILLIAMS")c.bw++;else if(s.type==="VOLUME")c.vol++;else if(s.type==="SESSION")c.sess++;else if(s.type==="KILLZONE"||s.name.includes("Killzone")||s.name.includes("KZ"))c.kz++;else if(s.type==="FIBONACCI"||s.name.includes("Fib"))c.fib++;else if(s.type==="HTF_BIAS"||s.name.includes("HTF Bias"))c.htf++;else if(s.type==="PROBABILITY"||s.name.includes("Win Probability"))c.prob++;});
  Object.entries(c).forEach(([k,v])=>{const el=document.getElementById("p-"+k);if(el)el.textContent=v;});
  document.getElementById("ptot").textContent="Total: "+sigs.length;
}

function rAcc(acc){
  // Account amounts are denominated in the broker account currency, not necessarily USD.
  const fields=['balance','equity','profit','free_margin'];
  const status=document.getElementById('accountCurrencyStatus');
  const plEl=document.getElementById('ac-p');
  const setStatus=(text,state)=>{if(status){if(status.textContent!==text)status.textContent=text;if(status.dataset.state!==state)status.dataset.state=state;}};
  if(!acc||!fields.every(k=>typeof acc[k]==='number'&&Number.isFinite(acc[k]))){
    for(const id of ['ac-b','ac-e','ac-p','ac-f'])document.getElementById(id).textContent='—';
    plEl.style.color='var(--muted)';
    setStatus('Account amounts unavailable. Waiting for a verified snapshot.','unavailable');
    return;
  }
  const raw=typeof acc.currency==='string'?acc.currency.trim():'';
  const currency=/^[A-Za-z0-9][A-Za-z0-9._-]{0,15}$/.test(raw)?raw:null;
  setStatus(currency?'Broker account currency: '+currency+'. No conversion; displayed values may be rounded.':'Account currency unavailable. Amounts have no verified currency label and may be rounded.',currency?'known':'unknown');
  // Keep tiny/large finite amounts from appearing as zero or an unbounded string.
  const format=n=>{if(n===0)n=0;const magnitude=Math.abs(n);return magnitude!==0&&(magnitude<1e-8||magnitude>=1e15)?n.toExponential(6):n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:8});};
  document.getElementById('ac-b').textContent=format(acc.balance);
  document.getElementById('ac-e').textContent=format(acc.equity);
  plEl.textContent=(acc.profit>0?'+':'')+format(acc.profit);
  plEl.style.color=acc.profit>0?'var(--green)':acc.profit<0?'var(--red)':'var(--muted)';
  document.getElementById('ac-f').textContent=format(acc.free_margin);
}

function addLog(s){
  if(G.aLog.find(a=>a.name===s.name&&a.timeframe===s.timeframe))return;
  G.aLog.unshift(s);if(G.aLog.length>80)G.aLog.pop();
  const log=document.getElementById("alog"),empty=log.querySelector(".empty");
  if(empty)empty.remove();
  const dir=s.direction==="BULLISH"?"buy":s.direction==="BEARISH"?"sell":"watch";
  const item=document.createElement("div");
  item.xauHistorySignal=s; // Display-only identity for current-snapshot history actions.
  item.className="ai "+dir;item.onclick=()=>clickS(s);
  // Build text nodes, never interpret signal data as markup.
  const add=(parent,tag,cls,value)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(value!==undefined)el.textContent=String(value??"");parent.appendChild(el);return el;};
  const header=add(item,"div","a1");
  add(header,"span","sbdg "+dir,s.signal||"—");add(header,"span","stf",s.timeframe||"—");
  add(header,"span","history-direction","Direction: "+(dir==="buy"?"Buy":dir==="sell"?"Sell":"Watch"));
  add(header,"span","aname",s.name||"Unnamed observation");add(header,"span","atime",s.timestamp||"—");
  const levels=add(item,"div","a2");
  add(levels,"span","","E:"+signalCardPrice(s.entry));
  add(levels,"span","","SL:"+signalCardPrice(s.sl)).style.color="var(--red)";
  add(levels,"span","","TP:"+signalCardPrice(s.tp)).style.color="var(--green)";
  const score=signalCardNumber(s.confidence),ratio=signalCardNumber(s.rr);
  const scoreText=score!==null&&score>=0&&score<=100?score+"%":"Not available";
  const ratioText=ratio!==null&&ratio>0?"1:"+ratio:"Not available";
  add(levels,"span","",scoreText+" · "+ratioText).style.color="var(--gold)";
  log.insertBefore(item,log.firstChild);
  // Keep the visible DOM bounded by the same 80-entry limit as G.aLog.
  const items=log.querySelectorAll(".ai");
  for(let i=80;i<items.length;i++){
    const heldFocus=items[i].contains(document.activeElement);items[i].remove();
    if(heldFocus)document.getElementById("session-history-heading")?.focus({preventScroll:true});
  }
}

function rOps(data){
  if(window.XauDashboardView)window.XauDashboardView.setStatus(window.XauLiveSafety.isFresh(data),data.error||undefined);
  if(window.XauTrustOverview)window.XauTrustOverview.render(data,window.XauLiveSafety.isFresh(data));
  const stale=!window.XauLiveSafety.isFresh(data),now=Date.now()/1000;
  // v2.5.137: scan age comes from the validated nested publication record
  // (the canonical record isFresh checks), never the top-level copy.
  const stamp=data.publication?data.publication.last_scan_epoch:undefined;
  // Diagnostics are presentation only; never infer a zero or a current value from missing/stale data.
  const age=!stale&&typeof stamp==="number"&&Number.isFinite(stamp)&&stamp>0&&stamp<=now?now-stamp:null;
  const health=!stale?"HEALTHY":data.error&&data.error!=="No verified completed live scanner cycle"?"DEGRADED":"WAITING";
  const color=health==="HEALTHY"?"var(--green)":health==="DEGRADED"?"var(--red)":"var(--gold)";
  const h=document.getElementById("ops-health"),note=document.getElementById("ops-note");
  if(h){h.textContent=health;h.style.color=color}
  const ae=document.getElementById("ops-age");if(ae)ae.textContent=age===null?"—":age<60?Math.round(age)+"s":Math.floor(age/60)+"m";
  const tf=document.getElementById("ops-tf"),ready=data.timeframes_ready,requested=data.timeframes_requested;
  if(tf)tf.textContent=!stale&&Number.isInteger(requested)&&requested>0&&requested<=100&&Number.isInteger(ready)&&ready>=0&&ready<=requested?ready+" / "+requested:"—";
  const cy=document.getElementById("ops-cycle"),duration=data.scan_duration_ms;
  if(cy)cy.textContent=!stale&&typeof duration==="number"&&Number.isFinite(duration)&&duration>=0?duration+"ms":"—";
  if(note){
    note.className="ops-note "+health.toLowerCase();
    note.textContent=health==="HEALTHY"
      ?"Live research feed healthy. Execution remains disabled."
      :health==="DEGRADED"?(data.error||"A system dependency needs attention.")
      :"Waiting for a complete, fresh multi-timeframe scan.";
  }
}

// ── Main fetch & render loop ──────────────────────────────────
function clearSelectedSetup(){
  if(typeof invalidatePositionSize==="function") invalidatePositionSize();
  G.sel=null;
  const checklist=document.getElementById('cl-items');if(checklist)checklist.innerHTML='<p class="active-empty">Select a current observation to view its checklist.</p>';
  for(const id of ['lv-e','lv-s','lv-t','lv-r','lv-f','cnfp','bname','bnotes','bstrat']){const el=document.getElementById(id);if(el)el.textContent='—';}
  const bar=document.getElementById('cnfb');if(bar)bar.style.width='0%';
  const track=document.getElementById('confidence-track');if(track)track.hidden=true;
  for(const [id,label] of [['ll-e','ENTRY —'],['ll-t','TP —'],['ll-s','SL —']]){const el=document.getElementById(id);if(el)el.textContent=label;}
  const context=document.getElementById('bcontext');if(context){context.textContent='';context.style.display='none';}
  const card=document.getElementById('btcard');if(card)card.className='watch';
  const pill=document.getElementById('bpill');if(pill)pill.textContent='WAIT';
}
function pauseDashboard(message){
  G.state=null;G.signals=[];G.opportunities=[];G.candles=null;G.sel=null;G.prevP=0;G.pSK=new Set();
  document.getElementById('dot').className='';document.getElementById('cl').textContent='WAITING';
  document.getElementById('smsg').textContent=message||'Live feed unavailable';document.getElementById('smsg').style.color='var(--muted)';
  rOps({connected:false,error:message||'No verified completed live scanner cycle'});
  rTop({});rBias([]);rTFC([]);rSL([]);rSP([]);rPC([]);rSetups([]);renderOpportunityRadar([]);
  clearSelectedSetup();
  rAcc(null);
  for(const id of ['ac-b','ac-e','ac-p','ac-f','sbias','sesv','emsg']){const el=document.getElementById(id);if(el)el.textContent='—';}
  const context=document.getElementById('bcontext');if(context){context.textContent='';context.style.display='none';}
  if(typeof window!=="undefined" && window.ResearchAlert) window.ResearchAlert.hide();
  else { const toast=document.getElementById('grade-a-toast');toast?.classList?.remove?.('show'); }
  document.getElementById('cl').style.color='var(--muted)';
  chartUnavailable('data');
}
setInterval(()=>{if(G.state&&!window.XauLiveSafety.isFresh(G.state))pauseDashboard('Broker quote or scanner cycle is stale');},1000);

async function fetchRender(){
  if(fetchRender.inFlight)return;
  fetchRender.inFlight=true;
  const seq=(fetchRender.latest||0)+1;fetchRender.latest=seq;
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),5000);
  try{
    const res=await fetch("/api/state",{cache:'no-store',signal:controller.signal}),data=await res.json();
    if(seq!==fetchRender.latest)return;
    if(!res.ok||!window.XauLiveSafety.isFresh(data)){pauseDashboard(data.error||'Live feed unavailable');rOps(data);return;}
    G.state=data;
    const dot=document.getElementById("dot"),lbl=document.getElementById("cl");
    if(data.connected){
      dot.className="live";lbl.textContent="LIVE";lbl.style.color="var(--green)";
      document.getElementById("smsg").textContent="● LIVE — MT5 connected";document.getElementById("smsg").style.color="var(--green)";
      window.XauConnectionHelp?.refresh();
    } else {
      dot.className="";lbl.textContent=data.error?"ERROR":"Connecting...";
      lbl.style.color=data.error?"var(--red)":"var(--gold)";
      window.XauConnectionHelp?.refresh();
    }
    document.getElementById('emsg').textContent='';
    document.getElementById('emsg').style.display='none';
    if(data.error && data.connected){
      document.getElementById("emsg").textContent="⚠ "+data.error;
      document.getElementById("emsg").style.display="block";
    }
    rTop(data);
    rOps(data);
    const sigs=data.signals||[];G.signals=sigs;
    if(G.sel){
      const current=sigs.find(s=>sameSignal(s,G.sel));
      if(!current)clearSelectedSetup();
      else if(['direction','confidence','rr','notes','context'].some(k=>current[k]!==G.sel[k]))clickS(current);
      else rCL(current); // Session context may change while the observation remains the same.
    }
    renderOpportunityRadar(data.opportunities_available===false?null:data.opportunities);
    rBias(sigs);rTFC(sigs);rSL(sigs);rSP(sigs);rPC(sigs);rSetups(sigs);rAcc(data.account);
    if(sigs.length){
      const ss=sigs.filter(s=>isSt(s.name)),best=ss.length?ss[0]:sigs[0],key=best.name+best.timeframe+best.signal;
      if(!G.pSK.has(key)){if(!G.sel)clickS(best);addLog(best);G.pSK.add(key);if(G.pSK.size>100)G.pSK=new Set([...G.pSK].slice(-50));}
    }
    G.candles=data.candles&&data.candles[G.cTF]||null;
    draw();
    G.state=data;
  }catch(e){if(seq===fetchRender.latest)pauseDashboard('OFFLINE — request failed');}
  finally{clearTimeout(timer);fetchRender.inFlight=false;}
}

function sL(tf,el){G.aTF=tf;document.querySelectorAll(".tftab").forEach(t=>t.classList.remove("active"));el.classList.add("active");rSL(G.signals);}
function selTF(tf){G.cTF=tf;document.querySelectorAll(".ctb").forEach(b=>{b.classList.toggle("active",b.textContent===tf);});G.candles=G.state&&G.state.candles&&G.state.candles[tf]||null;draw();}
function sC(tf,el){G.cTF=tf;document.querySelectorAll(".ctb").forEach(b=>b.classList.remove("active"));el.classList.add("active");G.candles=G.state&&G.state.candles&&G.state.candles[tf]||null;draw();}
function fS(s,el){G.aStrat=s;document.querySelectorAll(".stab").forEach(t=>t.classList.remove("active"));el.classList.add("active");rSL(G.signals);}
function tgEMA(el){G.showEMA=!G.showEMA;el.classList.toggle("on",G.showEMA);draw();}
function tgVol(el){G.showVol=!G.showVol;el.classList.toggle("on",G.showVol);draw();}
function tgLvl(el){G.showLvl=!G.showLvl;el.classList.toggle("on",G.showLvl);document.getElementById("lvl-lbs").style.display=G.showLvl?"flex":"none";draw();}


// ── Killzone countdown timer ──────────────────────────────────
function updateKZTimer(){
  const now = new Date();
  const utch = now.getUTCHours();
  const utcm = now.getUTCMinutes();
  const utcs = now.getUTCSeconds();
  const el = document.getElementById("kzv");
  const blk = document.getElementById("kz-block");
  if(!el) return;

  function toMin(h, m, s){ return h*3600 + m*60 + s; }
  const nowSecs = toMin(utch, utcm, utcs);
  const lkzStart = toMin(7, 0, 0), lkzEnd = toMin(9, 0, 0);
  const nkzStart = toMin(12, 0, 0), nkzEnd = toMin(14, 0, 0);
  const preLon = toMin(6, 30, 0), preNY = toMin(11, 30, 0);

  function fmt(secs){ const m=Math.floor(secs/60),s=secs%60; return m+"m "+s+"s"; }

  if(nowSecs >= lkzStart && nowSecs < lkzEnd){
    const rem = lkzEnd - nowSecs;
    el.textContent = "🟢 LON " + fmt(rem);
    el.style.color = "var(--green)";
  } else if(nowSecs >= nkzStart && nowSecs < nkzEnd){
    const rem = nkzEnd - nowSecs;
    el.textContent = "🟢 NY " + fmt(rem);
    el.style.color = "var(--green)";
  } else if(nowSecs >= preLon && nowSecs < lkzStart){
    const rem = lkzStart - nowSecs;
    el.textContent = "⏳ LON " + fmt(rem);
    el.style.color = "var(--gold)";
  } else if(nowSecs >= preNY && nowSecs < nkzStart){
    const rem = nkzStart - nowSecs;
    el.textContent = "⏳ NY " + fmt(rem);
    el.style.color = "var(--gold)";
  } else {
    // Find next killzone
    let nextKZ, nextName;
    if(nowSecs < preLon){ nextKZ = lkzStart - nowSecs; nextName = "London"; }
    else if(nowSecs < preNY){ nextKZ = nkzStart - nowSecs; nextName = "NY"; }
    else { nextKZ = (86400 - nowSecs) + lkzStart; nextName = "London"; }
    const h = Math.floor(nextKZ/3600), m = Math.floor((nextKZ%3600)/60);
    el.textContent = "🔴 " + nextName + " in " + h + "h" + m + "m";
    el.style.color = "var(--muted)";
  }
}
setInterval(updateKZTimer, 1000);
updateKZTimer();

// ── Position size calculator ──────────────────────────────────
function invalidatePositionSize(){
  G.psRequest = {};
  for(const id of ["ps-lot","ps-sl","ps-usd"]){
    const el=document.getElementById(id);
    if(el) el.textContent=id==="ps-lot"?"Unavailable":"—";
  }
}
async function calcPositionSize(){
  invalidatePositionSize();
  const ticket=G.psRequest, sel=G.sel;
  const riskInput=document.getElementById("ps-risk"), pipInput=document.getElementById("ps-pv");
  const lotOutput=document.getElementById("ps-lot"), slOutput=document.getElementById("ps-sl"), usdOutput=document.getElementById("ps-usd");
  if(!riskInput||!pipInput||!lotOutput||!slOutput||!usdOutput||!sel) return;
  const fresh=()=>window.XauLiveSafety?.isFresh(G.state)===true;
  if(!fresh()) return;
  const riskPct=Number(riskInput.value), pipVal=Number(pipInput.value), balance=G.state?.account?.balance;
  if(![sel.entry,sel.sl,balance,riskPct,pipVal].every(v=>typeof v==="number"&&Number.isFinite(v)&&v>0)||riskPct>100||sel.entry===sel.sl) return;
  const signature=()=>JSON.stringify([G.sel?.entry,G.sel?.sl,G.state?.account?.balance,riskInput.value,pipInput.value,G.state?.account_identity_sha256,G.state?.symbol,G.state?.account?.currency]);
  const inputs=signature();
  const current=()=>G.psRequest===ticket&&G.sel===sel&&signature()===inputs&&fresh();
  lotOutput.textContent="Calculating…";
  try{
    const params=new URLSearchParams({balance,risk_pct:riskPct,entry:sel.entry,sl:sel.sl,pip_value:pipVal});
    const r=await fetch(`/api/position-size?${params}`);
    const d=await r.json();
    if(!current()){if(G.psRequest===ticket) invalidatePositionSize();return;}
    if(!r.ok||d.error||typeof d.approved!=="boolean"||
       ![d.lot_size,d.sl_pips,d.risk_usd,d.risk_actual].every(v=>typeof v==="number"&&Number.isFinite(v))||
       d.sl_pips<=0||d.risk_usd<=0||d.risk_actual<0||d.risk_actual>d.risk_usd||
       (d.approved?(d.lot_size<=0||d.risk_actual<=0):(d.lot_size!==0||d.risk_actual!==0))) throw Error("Invalid sizing response");
    lotOutput.textContent=d.approved?`${d.lot_size} lots (estimate)`:"Below minimum / blocked";
    slOutput.textContent=d.sl_pips+" pips";
    const code=G.state?.account?.currency;
    const units=typeof code==="string"&&/^[A-Z]{3}$/.test(code)?code:"account units";
    usdOutput.textContent=d.risk_actual+" "+units+" estimated risk";
  }catch(e){if(G.psRequest===ticket) invalidatePositionSize();}
}

// Recalculate when signal is clicked
const _origClickS = clickS;
clickS = function(s){
  _origClickS(s);
  invalidatePositionSize();
  setTimeout(calcPositionSize, 100);
};

initCanvas();fetchRender();setInterval(fetchRender,3000);

// ═══════════════════════════════════════════════════════════
//  MINI BACKTEST ENGINE — Right Panel
// ═══════════════════════════════════════════════════════════

let btEqChart = null, btMcChart = null;
let btPollTimer = null;

// Load Chart.js lazily if not already loaded
function ensureChartJS(cb){
  if(window.Chart){ cb(); return; }
  const s = document.createElement('script');
  s.src = '/static/vendor/chart.umd.js';
  s.onload = cb;
  document.head.appendChild(s);
}

async function runMiniBacktest(){
  const btn = document.getElementById('bt-run-btn');
  btn.disabled = true;
  btn.textContent = '⏳ Running...';
  btn.style.borderColor = 'var(--gold)';
  btn.style.color = 'var(--gold)';

  // Show progress
  document.getElementById('bt-prog-wrap').style.display = 'block';
  document.getElementById('bt-idle').style.display = 'none';
  btSetProg(2, 'Sending request to server...');

  try {
    const r = await fetch('/api/db/stats', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'}
    });
    const d = await r.json();
    if(d.error && !d.status){
      throw new Error(d.error);
    }
    btStartPoll();
  } catch(e){
    btError('Could not start backtest: ' + e.message + '. Make sure server.py is running and MT5 is open.');
  }
}

function btStartPoll(){
  if(btPollTimer) clearInterval(btPollTimer);
  btPollTimer = setInterval(async () => {
    try {
      const r = await fetch('/api/backtest/status');
      const d = await r.json();
      btSetProg(d.progress || 0, d.message || '');
      if(d.step === 'done'){
        clearInterval(btPollTimer); btPollTimer = null;
        await btLoadResults();
      } else if(d.step === 'error'){
        clearInterval(btPollTimer); btPollTimer = null;
        btError(d.error || 'Unknown error');
      }
    } catch(e){}
  }, 800);
}

function btSetProg(pct, msg){
  document.getElementById('bt-prog-fill').style.width = pct + '%';
  document.getElementById('bt-prog-pct').textContent = pct + '%';
  document.getElementById('bt-prog-msg').textContent = msg;
}

function btSetResultsView(kind, message){
  const panel=document.getElementById('tab-backtest'),busy=kind==='loading',ready=kind==='ready'||kind==='partial';
  panel.dataset.resultsState=kind;
  const btn=document.getElementById('bt-run-btn');btn.disabled=busy;btn.textContent=busy?'Checking…':'Refresh';
  const data=document.getElementById('bt-data');data.hidden=!ready;data.style.display=ready?'block':'none';
  const idle=document.getElementById('bt-idle');idle.hidden=ready;idle.style.display=ready?'none':'block';
  document.getElementById('bt-results').setAttribute('aria-busy',String(busy));
  document.getElementById('bt-prog-wrap').style.display='none';
  const titles={loading:'Checking stored outcomes',empty:'No completed outcomes to display',unavailable:'Stored outcomes unavailable',partial:'Stored outcomes — partially verified'};
  document.getElementById('bt-state-title').textContent=titles[kind]||'';
  document.getElementById('bt-state-detail').textContent=message||'';
  document.getElementById('bt-view-status').textContent=kind==='partial'?('Saved snapshot loaded · Partially verified: '+(message||'curve beyond the recent window is not magnitude-verified')):ready?'Saved snapshot loaded · May change between refreshes. Observations, not trade approval.':titles[kind]||'';
}
function btError(msg){btSetResultsView('unavailable',msg);}
function btPresentResults(d, isCurrent){
  btRenderStats(d);
  document.getElementById('bt-mc-block').hidden=!d.monte_carlo;
  ensureChartJS(()=>{if(!isCurrent())return;btRenderEquity(d);if(d.monte_carlo)btRenderMC(d.monte_carlo);});
  btRenderStrategies(d.by_strategy||{});
  btRenderGrades(d.by_grade||{},d.grade_cohorts);
  const points=d.equity_curve||[];document.getElementById("bt-curve-summary").textContent=`Last ${points.length} of ${d.total_trades} completed observations in firing order; cumulative totals include earlier observations. Times are truncated to minutes. Not account equity or resolution order.`;
  const values=document.getElementById("bt-curve-values");values.replaceChildren();for(const point of points){const li=document.createElement("li");li.textContent=`${String(point.ts||"Time unavailable")} · ${point.cum_r} R cumulative`;values.appendChild(li);}
  btRenderTF(d.by_timeframe||{});
  btRenderRecentTrades(d.recent_trades||[]);
  btRenderRegime(d.regime_recommendations||d.regime||{});
  document.getElementById('bt-generated').textContent=d.generated?'Snapshot generated: '+d.generated:'Snapshot generation time not supplied.';
}
let btSavedResultsLoader=null;
function btLoadResults(){
  if(!window.XauStoredOutcomes){btError('The saved-results helper is unavailable. Reload the dashboard to try again.');return Promise.resolve();}
  if(!btSavedResultsLoader)btSavedResultsLoader=window.XauStoredOutcomes.createLoader({request:fetch,view:btSetResultsView,render:btPresentResults});
  return btSavedResultsLoader.load();
}

function _dbPill(txt,col){
  return '<span style="font-size:11px;padding:1px 6px;border-radius:8px;border:1px solid '+col+';color:'+col+'">'+txt+'</span> ';
}

async function btExportJSON(){
  try{
    const r=await fetch('/api/db/export',{method:'POST'});
    const d=await r.json();
    const msg=document.getElementById('bt-export-msg');
    const warnings=d.exported?.warnings||[];
    if(msg){msg.style.display='block';msg.textContent=d.ok?('✓ Authoritative research_export.json saved'+(warnings.length?' • '+warnings.length+' compatibility copy warning(s)':'')):'⚠ '+(d.error||'error');msg.style.color=d.ok?(warnings.length?'var(--gold)':'var(--green)'):'var(--red)';setTimeout(()=>msg.style.display='none',8000);}
  }catch(e){}
}

async function btClear(){
  if(!confirm('Clear all stored setup history?')) return;
  ++SETUP_STATE.replayGeneration;clearReplay('unavailable');
  btSavedResultsLoader?.invalidate('History may be changing. Previous statistics are hidden.');
  try {
  const r=await fetch('/api/db/clear',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({confirm:'CLEAR'})
  });
  if(!r.ok){
    const d=await r.json().catch(()=>({error:'Clear failed'}));
    alert(d.error||'Clear failed');
    btLoadResults();loadReplayStats();return;
  }
  btLoadResults();loadReplayStats();
  } catch(e){
    alert('Clear status unknown. Refreshing the stored history.');
    btLoadResults();loadReplayStats();
  }
}

function btRenderGrades(grades,cohorts){
  const el=document.getElementById('bt-grade-section');if(!el)return;el.replaceChildren();
  if(!Array.isArray(cohorts)||!cohorts.length){el.textContent='Scoring-policy cohorts unavailable; grade comparisons hidden.';return;}
  for(const c of cohorts){
    if(!c||typeof c.scoring_policy!=='string'||typeof c.resolution_method!=='string'||!Number.isSafeInteger(c.total)||c.total<0||typeof c.comparable!=='boolean'||!c.by_grade||typeof c.by_grade!=='object'||Array.isArray(c.by_grade)){el.textContent='Invalid cohort data; grade comparisons hidden.';return;}
    if(c.comparable&&(c.scoring_policy!=='exclusive-matching-v2'||c.resolution_method!=='sampled_bid_ask')){el.textContent='Invalid cohort data; grade comparisons hidden.';return;}
    const box=document.createElement('section');box.className='bt-cohort';
    const h=document.createElement('h5');h.textContent=c.scoring_policy+' · '+c.resolution_method;box.append(h);
    const note=document.createElement('p');note.textContent=c.total+' completed observations'+(c.comparable?' · same policy and method only; not performance validation.':' · unverified policy or method; grade statistics hidden.');box.append(note);
    if(c.comparable){for(const grade of Object.keys(c.by_grade).sort()){const x=c.by_grade[grade];if(!x)continue;if(!Number.isSafeInteger(x.total)||x.total<1||!Number.isFinite(x.win_rate)||x.win_rate<0||x.win_rate>100||!Number.isFinite(x.total_r)){el.textContent='Invalid cohort data; grade comparisons hidden.';return;}const row=document.createElement('p');row.textContent=`Grade ${grade}: ${x.total} observations · ${x.win_rate}% observed wins · ${x.total_r} R`;box.append(row);}}
    el.append(box);
  }
}

function btRenderTF(tfs){
  const el=document.getElementById('bt-tf-section');
  if(!el) return;
  const order=['M1','M5','M15','M30','H1','H4','D1','W1'];
  const keys=Object.keys(tfs).sort((a,b)=>{const ai=order.indexOf(a),bi=order.indexOf(b);return (ai<0?999:ai)-(bi<0?999:bi)||a.localeCompare(b)});
  if(!keys.length){el.textContent='Timeframe breakdown unavailable.';return;}
  el.innerHTML=keys.map(tf=>{
    const d=tfs[tf],wr=d.win_rate||0,wc='var(--muted)';
    return '<div class="bt-stat"><div class="bt-stat-l">'+esc(tf)+'</div><div class="bt-stat-v" style="color:'+wc+'">'+wr+'%</div><div class="u-fs11-muted">'+d.total+' · '+(d.total_r>=0?'+':'')+d.total_r+'R</div></div>';
  }).join('');
}

function btRenderRecentTrades(trades){
  const el=document.getElementById('bt-trades-list');
  if(!el)return;
  if(!trades.length){el.textContent='No completed observations in this snapshot.';return;}
  // v2.5.137: accessible expandable list in the producer's stable order
  // (fired, newest first); each item expands to full timestamps + levels.
  el.innerHTML='<ol class="bt-trades">'+trades.slice(0,15).map(t=>{
    const oc=t.outcome==='win'?'var(--green)':t.outcome==='loss'?'var(--red)':'var(--muted)';
    const gc=t.grade==='A'?'var(--green)':t.grade==='B'?'var(--gold)':'var(--muted)';
    const dc=t.direction==='BUY'?'buy':'sell';
    const outcomeLabel=t.outcome==='pending'?'Pending':(t.outcome==='win'?'Win':t.outcome==='loss'?'Loss':esc(t.outcome));
    return '<li><details><summary><span class="bt-strat-row">'+
      '<span style="min-width:18px;font-size:11px;color:'+gc+';font-weight:700">Grade '+esc(t.grade)+'</span>'+
      '<span class="sbdg '+dc+' u-tagpad">'+esc(t.direction)+'</span>'+
      '<span class="u-flex-note">'+esc(t.name)+'</span>'+
      '<span class="u-tf-note">TF '+esc(t.timeframe)+'</span>'+
      '<span style="font-size:11px;font-weight:700;color:'+oc+';min-width:36px;text-align:right">'+
        outcomeLabel+' · '+(t.pnl_r>=0?'+':'')+esc(t.pnl_r)+'R</span></span></summary>'+
      '<div class="bt-trade-detail">Fired '+esc(t.fired_at||'—')+' · Exit '+(t.exit_ts?esc(t.exit_ts):'—')+
      ' · Entry '+esc(t.entry)+' · SL '+esc(t.sl)+' · TP '+esc(t.tp)+' · RR '+esc(t.rr)+
      ' · Method '+esc(t.method||'—')+'</div></details></li>';
  }).join('')+'</ol>';
}


function btFR(v){ return (v >= 0 ? '+' : '') + parseFloat(v).toFixed(2) + 'R'; }
function btCol(v, g, y){ return v >= g ? 'var(--green)' : v >= y ? 'var(--gold)' : 'var(--red)'; }

function btRenderStats(d){
  // v2.5.137 history clarity: full denominator + sample gate near the
  // headline. Win rate is over completed wins/losses only; pending,
  // expired and error outcomes are shown, never silently dropped.
  const completed=d.total_trades||0,pending=d.pending||0,expired=d.expired||0,errors=d.errors||0;
  const stored=completed+pending+expired+errors;
  const share=n=>stored>0?' ('+(100*n/stored).toFixed(1)+'%)':'';
  const den=document.getElementById('bt-denominator');
  if(den){let text='Of '+stored+' stored setups: '+completed+' completed'+share(completed)+', '+pending+' pending'+share(pending)+', '+expired+' expired'+share(expired)+', '+errors+' errors'+share(errors)+'. Win rate is over completed wins/losses only.';
    // v2.5.137 Step 3: quote-coverage states over completed observations.
    // v2.5.139: render all five producer states — expiry and error were
    // silently dropped from this line before.
    // v2.5.150 L3: thresholds render even when coverage counts are
    // absent/empty; absent counts are said plainly, never dropped.
    if(d.coverage&&Object.keys(d.coverage).length)text+=' Coverage: '+(d.coverage['observed-crossing']||0)+' observed crossings, '+(d.coverage['insufficient-or-unknown']||0)+' insufficient/unknown, '+(d.coverage['expiry']||0)+' expiry, '+(d.coverage['error']||0)+' error, '+(d.coverage['unknown']||0)+' legacy unknown.';
    else text+=' Coverage counts unavailable.';
    text+=' Provisional coverage thresholds: at least 2 samples and no gap over 300s for a completely covered window — not yet validated against a real feed.';
    den.textContent=text;}
  const badge=document.getElementById('bt-sample-badge');
  if(badge){
    // v2.5.139: this renderer only runs on packets classify() returned
    // 'ready' for, and classify (stored_outcomes.js layer 3) recomputes
    // the gate — completed === total_trades, minimum is the producers'
    // configured threshold, ready === completed >= minimum. The badge
    // derives from those validated fields, never the raw ready flag.
    if(d.sample_gate&&d.sample_gate.completed<d.sample_gate.minimum_completed){badge.hidden=false;badge.textContent='PRELIMINARY — '+completed+' of '+d.sample_gate.minimum_completed+' completed observations needed for the sample gate';}
    else{badge.hidden=true;badge.textContent='';}
  }
  const wr = d.win_rate || 0;
  const wrEl = document.getElementById('btv-wr');
  wrEl.textContent = wr.toFixed(1) + '%';
  wrEl.style.color = 'var(--text)';
  document.getElementById('bts-wr').textContent = (d.wins||0) + 'W / ' + (d.losses||0) + 'L / ' + (d.expired||0) + ' exp';

  const rEl = document.getElementById('btv-r');
  rEl.textContent = btFR(d.total_r || 0);
  rEl.style.color = (d.total_r || 0) >= 0 ? 'var(--green)' : 'var(--red)';
  document.getElementById('bts-r').textContent = (d.total_trades||0) + ' completed observations';

  const pfEl = document.getElementById('btv-pf');
  pfEl.textContent = d.profit_factor===null?'Not defined':d.profit_factor.toFixed(2);
  pfEl.style.color = d.profit_factor===null?'var(--muted)':'var(--text)';
  document.getElementById('bts-pf').textContent=d.profit_factor===null?'No loss magnitude recorded; ratio is undefined.':'Positive R ÷ absolute negative R';

  const expEl = document.getElementById('btv-exp');
  expEl.textContent = btFR(d.expectancy || 0);
  expEl.style.color = (d.expectancy || 0) >= 0 ? 'var(--green)' : 'var(--red)';

  document.getElementById('btv-tot').textContent = d.total_trades || 0;
  const aw=document.getElementById('btv-aw');
  aw.textContent = d.avg_win_r===null?'Not available':btFR(d.avg_win_r);
  aw.style.color = d.avg_win_r===null?'var(--muted)':'var(--text)';
  document.getElementById('bts-aw').textContent=d.avg_win_r===null?'No wins observed.':'Average across observed wins.';
  document.getElementById('btv-dd').textContent = '-' + (d.max_drawdown_r || 0).toFixed(2) + 'R';
}

function btRenderEquity(d){
  const curve = d.equity_curve || [];
  if(!curve.length) return;
  const vals = curve.map(p => p.cum_r);
  const ctx = document.getElementById('bt-eq-canvas');
  if(!ctx) return;
  if(btEqChart){ btEqChart.destroy(); btEqChart = null; }
  const colors=getComputedStyle(document.documentElement);
  const textColor=colors.getPropertyValue('--muted').trim();
  const lineColor=colors.getPropertyValue('--green').trim();
  const gridColor=colors.getPropertyValue('--line').trim();
  btEqChart = new Chart(ctx.getContext('2d'), {
    type: 'line',
    data: {
      labels: vals.map((_,i) => i),
      datasets: [{
        data: vals,
        borderColor: lineColor,
        borderWidth: 1.5,
        pointRadius: 0,
        tension: 0,
        fill: true,
        backgroundColor: (c) => {
          const g = c.chart.ctx.createLinearGradient(0,0,0,90);
          g.addColorStop(0,'rgba(0,224,150,.18)');
          g.addColorStop(1,'rgba(0,224,150,0)');
          return g;
        }
      }]
    },
    options: {
      animation: false,
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { display: false },
        y: {
          grid: { color: gridColor },
          ticks: { color: textColor, maxTicksLimit: 5, callback: v => v + 'R', font: { family: 'system-ui', size: 14 } }
        }
      }
    }
  });
}

window.addEventListener('xau:themechange',()=>{
  if(!btEqChart)return;
  const colors=getComputedStyle(document.documentElement);
  btEqChart.options.scales.y.ticks.color=colors.getPropertyValue('--muted').trim();
  btEqChart.options.scales.y.grid.color=colors.getPropertyValue('--line').trim();
  btEqChart.data.datasets[0].borderColor=colors.getPropertyValue('--green').trim();
  btEqChart.update('none');
});

function btRenderMC(mc){
  const curves = mc.sample_curves || [];
  const note = document.getElementById('bt-mc-note');
  note.innerHTML =
    '<span class="u-green">Best (95th): $' + Math.round(mc.p95).toLocaleString() + '</span>' +
    '  <span class="u-gold">Median: $' + Math.round(mc.p50).toLocaleString() + '</span>' +
    '  <span class="u-red">Worst (5th): $' + Math.round(mc.p5).toLocaleString() + '</span><br>' +
    'Profit probability: <span class="u-cyan">' + mc.prob_profit + '%</span>' +
    '  Ruin risk: <span class="u-red">' + mc.prob_ruin + '%</span>';

  if(!curves.length) return;
  const labels = curves[0].map((_,i) => i);
  const datasets = curves.map((c,i) => ({
    data: c,
    borderColor: tokenRgba('--blue', 0.06 + i * 0.05, '#3dacff'),
    borderWidth: 1,
    pointRadius: 0,
    tension: 0.3,
    fill: false
  }));
  const medians = labels.map(i =>
    parseFloat((curves.reduce((s,c) => s + (c[i]||0), 0) / curves.length).toFixed(2))
  );
  datasets.push({
    data: medians,
    borderColor: tokenColor('--gold', '#f0b429'),
    borderWidth: 2,
    pointRadius: 0,
    tension: 0.3,
    fill: false
  });

  const ctx = document.getElementById('bt-mc-canvas');
  if(!ctx) return;
  if(btMcChart){ btMcChart.destroy(); btMcChart = null; }
  btMcChart = new Chart(ctx.getContext('2d'), {
    type: 'line',
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { display: false },
        y: {
          grid: { color: 'rgba(28,42,66,.8)' },
          ticks: { callback: v => '$' + v.toLocaleString(), font: { family: 'JetBrains Mono', size: 8 } }
        }
      }
    }
  });
}

function btRenderStrategies(bs){
  const el = document.getElementById('bt-strat-list');
  const entries = Object.entries(bs);
  if(!entries.length){ el.innerHTML = '<div class="u-fs11-muted-pad">No strategy data yet.</div>'; return; }

  el.innerHTML = '<div class="u-card-sm">' +
    entries.map(([name, s]) => {
      const wr = s.win_rate || 0;
      const wc = 'var(--muted)';
      const verdict = s.total + ' observed';
      const vc = 'var(--muted)';
      const rc = 'var(--text)';
      return `<div class="bt-strat-row">
        <div class="bt-strat-name">${esc(name)}</div>
        <div class="bt-strat-bar-wrap"><div class="bt-strat-bar" style="width:${wr}%;background:${wc}"></div></div>
        <div class="bt-strat-wr" style="color:${wc}">${wr}%</div>
        <div style="font-size:11px;color:${rc};min-width:32px;text-align:right;font-family:var(--fm)">${(s.total_r||0)>=0?'+':''}${(s.total_r||0)}R</div>
        <div class="bt-verdict" style="color:${vc};border-color:${vc}">${verdict}</div>
      </div>`;
    }).join('') + '</div>';
}

function btRenderRegime(data){
  const el = document.getElementById('bt-regime-list');
  const cols = {
    TRENDING_UP:'var(--green)', TRENDING_DOWN:'var(--red)',
    RANGING:'var(--gold)', VOLATILE:'var(--orange)',
    BREAKOUT:'var(--cyan)', NEUTRAL:'var(--muted)'
  };
  const entries = Object.entries(data);
  if(!entries.length){ el.innerHTML = '<div class="u-fs11-muted">No regime data.</div>'; return; }

  el.innerHTML = entries.map(([tf, r]) => {
    const rname = typeof r === 'string' ? r : (r.regime || '—');
    const rdesc = typeof r === 'object' ? (r.description || '').split('.')[0] + '.' : '';
    const col = cols[rname] || 'var(--text)';
    const best = (r.best || []).map(s => `<span class="bt-pill u-tint-green">${esc(s)}</span>`).join('');
    const avoid = (r.avoid || []).map(s => `<span class="bt-pill u-tint-red">${esc(s)}</span>`).join('');
    return `<div class="bt-regime-card">
      <div class="bt-regime-tf">${esc(tf)}</div>
      <div class="bt-regime-name" style="color:${col}">${esc(rname)}</div>
      <div class="bt-regime-desc">${esc(rdesc)}</div>
      <div class="bt-regime-pills">${best}${avoid}</div>
    </div>`;
  }).join('');
}

// Auto-load results if already available (from a previous run)
function btCheckExisting(){return btLoadResults();}
btCheckExisting();
setInterval(()=>{ if(typeof G!=='undefined'&&G.activeTab==='backtest') btLoadResults(); },30000);
