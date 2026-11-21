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
 const group=x=>record(x)&&count(x.total)&&x.total>0&&count(x.wins)&&x.wins<=x.total&&rate(x.win_rate,x.wins,x.total)&&finite(x.total_r);
 const breakdown=x=>record(x)&&Object.values(x).every(group);
 const observation=x=>record(x)&&['name','direction','grade','timeframe','outcome'].every(k=>typeof x[k]==='string')&&['win','loss'].includes(x.outcome)&&finite(x.pnl_r);
 const totalOf=x=>Object.values(x).reduce((n,v)=>n+v.total,0);
 const winsOf=x=>Object.values(x).reduce((n,v)=>n+v.wins,0);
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
   &&(d.grade_cohorts.length===0||!d.grade_cohorts.every(c=>c.comparable)||d.grade_cohorts.reduce((n,c)=>n+winsOf(c.by_grade),0)===d.wins);
  return valid?{kind:'ready',message:''}:invalid;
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
     if(result.kind==='ready'){
      state='rendering';
      render(data,()=>current===generation&&(state==='rendering'||state==='ready'));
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
