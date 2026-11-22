/* Saved-outcomes view boundary. GET only; does not run backtests or change research. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.XauStoredOutcomes=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const record=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
 const finite=x=>typeof x==='number'&&Number.isFinite(x);
 const count=x=>Number.isSafeInteger(x)&&x>=0;
 // The backend publishes complete breakdowns, the last 50 observations and last 200 curve points.
 // These checks detect contradictory packets; they cannot establish data provenance or coverage.
 const close=(a,b,tolerance)=>Math.abs(a-b)<=tolerance+1e-9;
 const rate=(value,wins,total)=>finite(value)&&value>=0&&value<=100&&close(value,wins/total*100,.051);
 const group=x=>record(x)&&count(x.total)&&x.total>0&&count(x.wins)&&x.wins<=x.total&&rate(x.win_rate,x.wins,x.total)&&finite(x.total_r)
  // Groups that publish avg_r (by_strategy) must have it agree with their
  // own total_r/total; both are rounded to 2dp, hence the 0.011 tolerance.
  &&(!('avg_r' in x)||(finite(x.avg_r)&&close(x.avg_r,x.total_r/x.total,.011)));
 const breakdown=x=>record(x)&&Object.values(x).every(group);
 const observation=x=>{
  if(!record(x)||!['name','direction','grade','timeframe','outcome'].every(k=>typeof x[k]==='string'))return false;
  if(!['win','loss'].includes(x.outcome)||!finite(x.pnl_r))return false;
  // v2.5.140 (T2): the record fields the renderer shows are claims
  // when present and are checked when present (absent fields predate
  // their publication and stay legacy-accepted, the same pattern as
  // the packet-level blocks). Direction is always published.
  if(!['BUY','SELL'].includes(x.direction))return false;
  for(const k of ['entry','sl','tp','rr','confidence'])if(k in x&&!finite(x[k]))return false;
  if('confidence' in x&&(x.confidence<0||x.confidence>100))return false;
  if('id' in x&&!count(x.id))return false;
  if('method' in x&&typeof x.method!=='string')return false;
  if('entry' in x&&'sl' in x&&'tp' in x){
   // Mutually impossible levels are a contradictory record: a BUY
   // must sit strictly between its stop and its target, a SELL
   // inverted, and rr must be the reward/risk those levels imply
   // (rr is stored unrounded by the producer; the tolerance covers
   // broker-digit price rounding on the published levels).
   if(x.direction==='BUY'&&!(x.sl<x.entry&&x.entry<x.tp))return false;
   if(x.direction==='SELL'&&!(x.tp<x.entry&&x.entry<x.sl))return false;
   if('rr' in x){
    const risk=x.direction==='BUY'?x.entry-x.sl:x.sl-x.entry;
    const reward=x.direction==='BUY'?x.tp-x.entry:x.entry-x.tp;
    if(!(risk>0)||!close(x.rr,reward/risk,Math.max(.06,.03*(reward/risk))))return false;
   }
  }
  // Timestamps: type-checked, and ordered when they parse (the
  // producer writes ISO stamps; an unparseable legacy string is a
  // display-quality issue, not a contradiction the contract rejects).
  if('fired_at' in x&&typeof x.fired_at!=='string')return false;
  if('exit_ts' in x&&typeof x.exit_ts!=='string')return false;
  if('fired_at' in x&&'exit_ts' in x&&x.exit_ts!==''){
   const f=Date.parse(x.fired_at),e=Date.parse(x.exit_ts);
   if(Number.isFinite(f)&&Number.isFinite(e)&&e<f)return false;
  }
  return true;
 };
 const totalOf=x=>Object.values(x).reduce((n,v)=>n+v.total,0);
 const winsOf=x=>Object.values(x).reduce((n,v)=>n+v.wins,0);
 const sumR=x=>Object.values(x).reduce((n,v)=>n+v.total_r,0);
 // v2.5.138 reconciliation layer 2: the derived statistics must agree
 // with the counts and with each other, not merely be finite numbers.
 // Tolerances are rounding-aware and documented per check: the producer
 // rounds averages and group/total R to 2dp, curve points to 3dp and
 // the CI bounds to 1dp, so every tolerance is built from 0.005/0.0005/
 // 0.05 rounding steps on the published (rounded) inputs.
 function layer2(d){
  // Average signs: wins cannot average negative, losses cannot average
  // positive (a zero average is possible after 2dp rounding of tiny R).
  if(d.wins>0&&d.avg_win_r<0)return false;
  if(d.losses>0&&d.avg_loss_r>0)return false;
  const gw=d.wins>0?d.wins*d.avg_win_r:0;        // implied gross win R
  const gl=d.losses>0?-d.losses*d.avg_loss_r:0;  // implied gross loss R
  // wins*avg_win + losses*avg_loss ~= total_r; each average carries up
  // to 0.005 rounding error per trade, total_r up to 0.005.
  if(!close(gw-gl,d.total_r,.005*d.total_trades+.011))return false;
  // profit_factor, when numeric, must equal implied gross win / gross
  // loss. A null profit_factor stays accepted as the legacy "undefined"
  // display state; a numeric one is a claim and is checked. When the
  // implied gross loss rounds to zero the ratio is underivable from the
  // published averages and the check is skipped.
  if(typeof d.profit_factor==='number'&&gl>0
   &&!close(d.profit_factor*gl,gw,.005*gl+.005*d.wins+d.profit_factor*.005*d.losses+.011))return false;
  // win_rate_ci95, when published, must be the Wilson score interval
  // recomputed from wins/total_trades (producer rounds bounds to 1dp,
  // so 0.11 covers a rounding step on each bound plus float noise).
  // Packets predating the field remain accepted as legacy.
  if(d.win_rate_ci95!==undefined){
   const ci=d.win_rate_ci95;
   if(!Array.isArray(ci)||ci.length!==2||!finite(ci[0])||!finite(ci[1]))return false;
   const z=1.959963984540054,n=d.total_trades,p=d.wins/n,den=1+z*z/n;
   const centre=(p+z*z/(2*n))/den,margin=z*Math.sqrt((p*(1-p)+z*z/(4*n))/n)/den;
   if(!close(ci[0],Math.max(0,(centre-margin)*100),.11))return false;
   if(!close(ci[1],Math.min(100,(centre+margin)*100),.11))return false;
  }
  // Equity curve: every increment whose outcome is published must have
  // the outcome's sign (curve points are rounded to 3dp, so an increment
  // may deviate by up to 0.001), and max_drawdown_r must equal the
  // drawdown recomputed from the curve when the full curve is present
  // (total_trades <= 200); for a truncated curve it must at least cover
  // the drawdown visible in the published window.
  const curve=d.equity_curve;let peak=0,mddSeen=0; // peak starts at 0, the initial equity, exactly as the producer computes it
  for(let i=0;i<curve.length;i++){
   const point=curve[i];
   if(point.outcome==='win'||point.outcome==='loss'){
    const base=i===0?(curve.length===d.total_trades?0:null):curve[i-1].cum_r;
    if(base!==null){
     const diff=point.cum_r-base;
     if(point.outcome==='win'&&diff<-.0011)return false;
     if(point.outcome==='loss'&&diff>.0011)return false;
    }
   }
   peak=Math.max(peak,point.cum_r);mddSeen=Math.max(mddSeen,peak-point.cum_r);
  }
  if(curve.length===d.total_trades){if(!close(d.max_drawdown_r,mddSeen,.011))return false;}
  else if(d.max_drawdown_r<mddSeen-.011)return false;
  // Group R cross-sums: each breakdown's total_r values (2dp each) must
  // re-add to total_r within one rounding step per group plus one for
  // total_r itself.
  const groupsR=x=>{const n=Object.keys(x).length;return n===0||close(sumR(x),d.total_r,.005*(n+1));};
  if(!groupsR(d.by_strategy)||!groupsR(d.by_timeframe))return false;
  if(Object.keys(d.by_grade).length>0&&!groupsR(d.by_grade))return false;
  // Cohort grade R (v2.5.140, T2 — this closes the gap earlier layers
  // admitted in a comment): comparable cohorts partition their trades
  // by grade, so when EVERY cohort is comparable their grade R must
  // cross-sum to total_r exactly (rounding-aware). With a mixed packet
  // the non-comparable cohorts' R is not published anywhere, so no
  // exact anchor exists; their grade blocks stay group-validated only.
  if(d.grade_cohorts.length>0&&d.grade_cohorts.every(c=>c.comparable)){
   const n=d.grade_cohorts.reduce((m,c)=>m+Object.keys(c.by_grade).length,0);
   if(!close(d.grade_cohorts.reduce((m,c)=>m+sumR(c.by_grade),0),d.total_r,.005*(n+1)))return false;
  }
  // Recent observations: pnl_r signs must match their outcomes, and
  // when the published window covers every resolved trade its sum must
  // reconcile with total_r (each pnl_r is rounded to 2dp).
  for(const t of d.recent_trades){
   if(t.outcome==='win'&&t.pnl_r<0)return false;
   if(t.outcome==='loss'&&t.pnl_r>0)return false;
  }
  if(d.recent_trades.length===d.total_trades
   &&!close(d.recent_trades.reduce((n,t)=>n+t.pnl_r,0),d.total_r,.005*d.total_trades+.011))return false;
  return true;
 }
 // v2.5.139 reconciliation layer 3: the remaining published blocks.
 // Layer 1/2 reconciled the statistics; these blocks were still taken
 // on faith even though the dashboard renders them (coverage counts)
 // or lets them drive UI state (the PRELIMINARY badge reads the
 // sample gate). Each block is recomputed from fields already
 // reconciled above. Blocks a packet predates stay accepted as legacy
 // when absent, matching the curve_order / win_rate_ci95 pattern.
 const SAMPLE_GATE_MINIMUM=30; // both producers' configured threshold
 const COVERAGE_STATES=['observed-crossing','insufficient-or-unknown','expiry','error','unknown'];
 function layer3(d){
  // Coverage: the producer's summary counts coverage states over
  // exactly the resolved trades, so the counts must be known states,
  // non-negative, and sum to total_trades.
  if(d.coverage!==undefined){
   if(!record(d.coverage))return false;
   let sum=0;
   for(const k of Object.keys(d.coverage)){
    if(!COVERAGE_STATES.includes(k)||!count(d.coverage[k]))return false;
    sum+=d.coverage[k];
   }
   if(sum!==d.total_trades)return false;
  }
  // Sample gate: completed must be the reconciled resolved count, the
  // minimum the producers' configured threshold, and ready exactly
  // completed >= minimum. A gate that lies about any of these could
  // suppress the PRELIMINARY badge, so the packet is rejected whole.
  if(d.sample_gate!==undefined){
   const g=d.sample_gate;
   if(!record(g)||!count(g.minimum_completed)||!count(g.completed)||typeof g.ready!=='boolean')return false;
   if(g.minimum_completed!==SAMPLE_GATE_MINIMUM)return false;
   if(g.completed!==d.total_trades)return false;
   if(g.ready!==(g.completed>=g.minimum_completed))return false;
   if(g.label!==undefined&&g.label!==(g.ready?'OBSERVATIONAL':'PRELIMINARY'))return false;
  }
  // The packet's central honesty claim: only the sampled resolution
  // model exists; any other value is a mislabelled packet.
  if(d.resolution_model!==undefined&&d.resolution_model!=='SAMPLED_BID_ASK_BOUNDARIES_NOT_BROKER_FILLS')return false;
  // Legacy unrevalidated outcomes are a subset of the resolved trades.
  if(d.legacy_outcomes_unrevalidated!==undefined
   &&(!count(d.legacy_outcomes_unrevalidated)||d.legacy_outcomes_unrevalidated>d.total_trades))return false;
  if(d.excursion_unit!==undefined&&d.excursion_unit!=='PRICE_DISTANCE')return false;
  // Equity-curve magnitudes: layer 2 tied each increment's sign to its
  // outcome; this ties magnitude to an actual trade. recent_trades
  // carries the last min(50,total) resolved trades and the curve's
  // last points are those same trades, so each of the last k curve
  // increments whose base point is published must pair with a distinct
  // recent trade of the same outcome whose pnl_r matches within
  // rounding (curve points 3dp, pnl_r 2dp -> the usual 0.011).
  // Stated limit: increments older than the recent window (and the
  // first window increment of a truncated curve, whose base is not
  // published) stay verified only for sign, endpoint and
  // drawdown-vs-themselves by layer 2 — they are NOT fully reconciled.
  const curve=d.equity_curve,recent=d.recent_trades;
  const k=Math.min(recent.length,curve.length);
  if(k>0){
   const pool=recent.map(t=>({outcome:t.outcome,pnl:t.pnl_r,used:false}));
   for(let j=0;j<k;j++){
    const i=curve.length-k+j;
    const base=i>0?curve[i-1].cum_r:(curve.length===d.total_trades?0:null);
    if(base===null)continue; // base point outside the published window
    const step=curve[i].cum_r-base;
    const hit=pool.find(t=>!t.used&&Math.abs(t.pnl-step)<=.011
     &&(curve[i].outcome!=='win'&&curve[i].outcome!=='loss'||t.outcome===curve[i].outcome));
    if(!hit)return false;
    hit.used=true;
   }
  }
  return true;
 }
 // v2.5.140 reconciliation layer 4 (T1 + T2): curve witnesses and the
 // research profile.
 // research_profile is the packet's identity claim. The producer emits
 // exactly two shapes (database._guard_profile): OFFLINE_UNBOUND with
 // no identity fields, or VERIFIED_CURRENT_PROCESS carrying the
 // account digest + symbol. A non-record profile, an unknown status,
 // or a verified claim with a malformed digest is a forged identity.
 // A record without a status makes no identity claim and stays
 // legacy-accepted, as does an absent profile.
 function profileValid(d){
  if(d.research_profile===undefined)return true;
  const p=d.research_profile;
  if(!record(p))return false;
  if(!('status' in p))return true;
  if(p.status==='OFFLINE_UNBOUND'){
   return !('account_identity_sha256' in p)
    &&(!('legacy_adoption' in p)||typeof p.legacy_adoption==='boolean');
  }
  if(p.status==='VERIFIED_CURRENT_PROCESS'){
   return typeof p.account_identity_sha256==='string'&&/^[a-f0-9]{64}$/.test(p.account_identity_sha256)
    &&typeof p.symbol==='string'&&p.symbol.length>0
    &&(!('dataset_id' in p)||(typeof p.dataset_id==='string'&&/^[a-f0-9]{32}$/.test(p.dataset_id)))
    &&(!('legacy_adoption' in p)||typeof p.legacy_adoption==='boolean');
  }
  return false;
 }
 // Beyond-window curve magnitudes (T1). Layers 2-3 verify every
 // increment's sign, the endpoint, and the magnitudes of the last 50
 // increments (the recent-trades window). For total_trades > 50 the
 // producer now also publishes curve_witness + curve_segments:
 //  - every published increment is bounded by the full history's
 //    largest single win/loss, themselves anchored to the reconciled
 //    averages (a maximum is at least the mean and at most the gross);
 //  - cum_r at every 50-trade boundary inside the published window
 //    must equal the published curve point there, so a level shift
 //    cannot hide inside a segment;
 //  - max_drawdown_r must equal the witness peak-minus-trough, and
 //    witness points inside the published window must match the curve.
 // Stated residue: segment sums and witness points OLDER than the
 // published window remain producer assertions (bounded by the gross
 // win/loss totals, not independently derivable) — a packet whose
 // producer falsifies the witness consistently with the curve is a
 // provenance failure, which this contract has never claimed to
 // detect (see the header note). Returns 'ok', 'partial' (witnesses
 // absent on a >50 history: statistics reconcile but the beyond-window
 // magnitudes are unverifiable), or false (contradictory witnesses).
 function layer4(d){
  if(d.total_trades<=50)return 'ok';
  const w=d.curve_witness,segs=d.curve_segments;
  if(w===undefined&&segs===undefined)return 'partial';
  if(!record(w)||!Array.isArray(segs))return false;
  const gw=d.wins>0?d.wins*d.avg_win_r:0,gl=d.losses>0?-d.losses*d.avg_loss_r:0;
  if(d.wins>0){
   if(!finite(w.max_win_r)||w.max_win_r<0)return false;
   if(w.max_win_r<d.avg_win_r-.011||w.max_win_r>gw+.005*d.wins+.011)return false;
  }else if(w.max_win_r!==null)return false;
  if(d.losses>0){
   if(!finite(w.max_loss_r)||w.max_loss_r<0)return false;
   if(w.max_loss_r< -d.avg_loss_r-.011||w.max_loss_r>gl+.005*d.losses+.011)return false;
  }else if(w.max_loss_r!==null)return false;
  const maxUp=w.max_win_r===null?0:w.max_win_r,maxDn=w.max_loss_r===null?0:w.max_loss_r;
  for(const t of d.recent_trades){
   if(t.outcome==='win'&&t.pnl_r>maxUp+.011)return false;
   if(t.outcome==='loss'&&-t.pnl_r>maxDn+.011)return false;
  }
  const curve=d.equity_curve,offset=d.total_trades-curve.length;
  for(let i=0;i<curve.length;i++){
   const base=i>0?curve[i-1].cum_r:(offset===0?0:null);
   if(base===null)continue; // first window point of a truncated curve
   const step=curve[i].cum_r-base;
   if(step>maxUp+.011||step<-(maxDn+.011))return false;
  }
  if(segs.length!==Math.floor(d.total_trades/50))return false;
  for(let s=0;s<segs.length;s++){
   const seg=segs[s];
   if(!record(seg)||seg.trades!==50*(s+1)||!finite(seg.cum_r))return false;
   if(seg.trades>offset&&!close(seg.cum_r,curve[seg.trades-offset-1].cum_r,.011))return false;
   if(seg.trades===d.total_trades&&!close(seg.cum_r,d.total_r,.011))return false;
  }
  if(!finite(w.dd_peak_r)||!finite(w.dd_trough_r)||!count(w.dd_peak_at)||!count(w.dd_trough_at))return false;
  if(w.dd_peak_at>d.total_trades||w.dd_trough_at>d.total_trades||w.dd_trough_at<w.dd_peak_at)return false;
  if(!close(w.dd_peak_r-w.dd_trough_r,d.max_drawdown_r,.011))return false;
  if(w.dd_peak_r<-.011||w.dd_peak_r>gw+.005*d.wins+.011)return false;
  if(w.dd_trough_r<-(gl+.005*d.losses+.011))return false;
  const atVal=at=>at===0?0:(at>offset?curve[at-offset-1].cum_r:null);
  const pv=atVal(w.dd_peak_at),tv=atVal(w.dd_trough_at);
  if(pv!==null&&!close(w.dd_peak_r,pv,.011))return false;
  if(tv!==null&&!close(w.dd_trough_r,tv,.011))return false;
  return 'ok';
 }
 function classify(d,ok){
  const invalid={kind:'unavailable',message:'The saved-results response was incomplete or inconsistent. No statistics are shown.'};
  if(!ok||!record(d)||typeof d.ready!=='boolean'||d.error){
   return {kind:'unavailable',message:record(d)&&typeof d.error==='string'?d.error:'Saved outcomes could not be read. Check the app connection and use Refresh.'};
  }
  if(d.analytics_contract!=='stored-outcomes-v1')return invalid;
  if(!d.ready){
   if(!count(d.total))return invalid;
   if(d.total>0&&(!count(d.pending)||!count(d.expired)||!count(d.errors)||d.pending+d.expired+d.errors!==d.total))return invalid;
   return {kind:'empty',message:typeof d.message==='string'?d.message:'No completed win/loss outcomes are stored yet. This is not a zero-performance result.'};
  }
  const valid=['total_trades','wins','losses','expired','pending','errors'].every(k=>count(d[k]))&&d.total_trades>0
   &&d.wins+d.losses===d.total_trades&&rate(d.win_rate,d.wins,d.total_trades)
   &&typeof d.generated==='string'&&Number.isFinite(Date.parse(d.generated))
   &&['total_r','expectancy','max_drawdown_r'].every(k=>finite(d[k]))&&d.max_drawdown_r>=0
   &&(d.wins===0?d.avg_win_r===null:finite(d.avg_win_r))
   &&(d.losses===0?d.avg_loss_r===null:finite(d.avg_loss_r))
   &&(d.profit_factor===null||(finite(d.profit_factor)&&d.profit_factor>=0))
   &&breakdown(d.by_strategy)&&breakdown(d.by_grade)&&breakdown(d.by_timeframe)
   &&totalOf(d.by_strategy)===d.total_trades&&totalOf(d.by_timeframe)===d.total_trades
   &&winsOf(d.by_strategy)===d.wins&&winsOf(d.by_timeframe)===d.wins
   &&Object.values(d.by_strategy).every(v=>count(v.losses)&&v.losses===v.total-v.wins)
   &&Array.isArray(d.grade_cohorts)&&d.grade_cohorts.every(c=>record(c)&&typeof c.scoring_policy==='string'&&typeof c.resolution_method==='string'&&count(c.total)&&c.total>0&&typeof c.comparable==='boolean'&&breakdown(c.by_grade)&&(!c.comparable?Object.keys(c.by_grade).length===0:(c.scoring_policy==='exclusive-matching-v2'&&c.resolution_method==='sampled_bid_ask'&&totalOf(c.by_grade)===c.total)))
   &&d.grade_cohorts.reduce((n,c)=>n+c.total,0)===d.total_trades
   &&new Set(d.grade_cohorts.map(c=>JSON.stringify([c.scoring_policy,c.resolution_method]))).size===d.grade_cohorts.length
   &&Array.isArray(d.recent_trades)&&d.recent_trades.length===Math.min(50,d.total_trades)&&d.recent_trades.every(observation)
   &&d.recent_trades.filter(x=>x.outcome==='win').length<=d.wins&&d.recent_trades.filter(x=>x.outcome==='loss').length<=d.losses
   &&Array.isArray(d.equity_curve)&&d.equity_curve.length===Math.min(200,d.total_trades)&&d.equity_curve.every(p=>record(p)&&finite(p.cum_r))
   // v2.5.137 numerical reconciliation (bounded, rounding-aware). The
   // producer rounds total_r to 2dp, expectancy to 3dp and curve points to
   // 3dp, so 0.011 covers one rounding step on each side of a comparison.
   // A packet that fails any of these is contradictory: classify() hides
   // its statistics instead of displaying them.
   &&close(d.expectancy,d.total_r/d.total_trades,.011)
   &&(d.equity_curve.length===0||close(d.equity_curve[d.equity_curve.length-1].cum_r,d.total_r,.011))
   // curve_order: the chart is labelled "firing order"; any other ordering
   // value is a mislabelled packet. Packets that predate the field (no
   // curve_order at all) remain accepted as legacy.
   &&(d.curve_order===undefined||d.curve_order==='setup_firing_time')
   // by_grade is published only for a single comparable cohort; when it is
   // present and non-empty it must reconcile with the global totals.
   &&(Object.keys(d.by_grade).length===0||(totalOf(d.by_grade)===d.total_trades&&winsOf(d.by_grade)===d.wins))
   // Cohort wins cross-sum: only meaningful when every cohort is
   // comparable (non-comparable cohorts publish no grade breakdown, so
   // their wins cannot be cross-summed from the packet).
   &&(d.grade_cohorts.length===0||!d.grade_cohorts.every(c=>c.comparable)||d.grade_cohorts.reduce((n,c)=>n+winsOf(c.by_grade),0)===d.wins)
   // Recent observations are published newest-first (fired order,
   // minute-truncated): where adjacent timestamps both parse they
   // must be non-increasing.
   &&d.recent_trades.every((t,i,a)=>{if(i===0||!('fired_at' in t)||!('fired_at' in a[i-1]))return true;const cur=Date.parse(t.fired_at),prev=Date.parse(a[i-1].fired_at);return !(Number.isFinite(cur)&&Number.isFinite(prev))||cur<=prev;})
   &&profileValid(d)
   &&layer2(d)&&layer3(d);
  if(!valid)return invalid;
  // v2.5.140 (T1): a >50-trade packet without curve witnesses has
  // reconciled statistics but unverifiable beyond-window curve
  // magnitudes; it is shown, labelled partially verified — not
  // silently upgraded to fully verified.
  const l4=layer4(d);
  if(l4==='partial')return {kind:'partial',message:'Statistics reconciled, but this history is longer than the recent-trades window and the packet predates curve witnesses: equity-curve steps beyond that window are not magnitude-verified.'};
  return l4?{kind:'ready',message:''}:invalid;
 }
 function createLoader({request,view,render,timeoutMs=6000}){
  let pending=null,controller=null,generation=0,state='idle';
  function invalidate(message='Stored outcomes may have changed. Refresh to read a new snapshot.'){
   ++generation;state='unavailable';if(controller)controller.abort();controller=null;pending=null;
   view('unavailable',message);
  }
  function load(){
   if(pending)return pending;
   const current=++generation,localController=new AbortController();controller=localController;
   state='loading';view('loading','Reading the saved snapshot. Previous statistics are hidden until this read succeeds.');
   const timer=setTimeout(()=>localController.abort(),timeoutMs);
   const task=(async()=>{
    try{
     const response=await Promise.resolve().then(()=>request('/api/db/backtest',{method:'GET',cache:'no-store',signal:localController.signal}));
     const data=await response.json();if(current!==generation)return;
     const result=classify(data,response.ok);
     if(result.kind==='ready'||result.kind==='partial'){
      state='rendering';
      render(data,()=>current===generation&&(state==='rendering'||state==='ready'||state==='partial'));
     }
     if(current!==generation)return;
     state=result.kind;view(result.kind,result.message);
    }catch(error){
     if(current===generation){state='unavailable';view('unavailable',error?.name==='AbortError'?'The saved-results request timed out. Use Refresh to try again.':'Saved outcomes could not be read. Check the app connection and use Refresh.');}
    }finally{clearTimeout(timer);if(current===generation){pending=null;controller=null;}}
   })();
   pending=task;return task;
  }
  return Object.freeze({load,invalidate});
 }
 return Object.freeze({classify,createLoader});
});
