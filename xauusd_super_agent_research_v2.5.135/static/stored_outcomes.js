/* Saved-outcomes view boundary. GET only; does not run backtests or change research. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.XauStoredOutcomes=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const record=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
 const finite=x=>typeof x==='number'&&Number.isFinite(x);
 const count=x=>Number.isSafeInteger(x)&&x>=0;
 const breakdown=x=>record(x)&&Object.values(x).every(v=>record(v)&&count(v.total)&&finite(v.win_rate)&&v.win_rate>=0&&v.win_rate<=100&&finite(v.total_r));
 const observation=x=>record(x)&&['name','direction','grade','timeframe','outcome'].every(k=>typeof x[k]==='string')&&finite(x.pnl_r);
 function classify(d,ok){
  if(!ok||!record(d)||typeof d.ready!=='boolean'||d.error){
   return {kind:'unavailable',message:record(d)&&typeof d.error==='string'?d.error:'Saved outcomes could not be read. Check the app connection and use Refresh.'};
  }
  if(!d.ready){
   if(!count(d.total))return {kind:'unavailable',message:'The saved-results response was incomplete. No statistics are shown.'};
   return {kind:'empty',message:typeof d.message==='string'?d.message:'No completed win/loss outcomes are stored yet. This is not a zero-performance result.'};
  }
  const valid=['total_trades','wins','losses','expired'].every(k=>count(d[k]))&&d.total_trades>0
   &&['win_rate','total_r','expectancy','avg_win_r','max_drawdown_r'].every(k=>finite(d[k]))
   &&d.win_rate>=0&&d.win_rate<=100&&d.max_drawdown_r>=0
   &&(d.profit_factor===null||(finite(d.profit_factor)&&d.profit_factor>=0))
   &&breakdown(d.by_strategy)&&breakdown(d.by_grade)&&breakdown(d.by_timeframe)
   &&Array.isArray(d.recent_trades)&&d.recent_trades.every(observation)&&Array.isArray(d.equity_curve)&&d.equity_curve.length>0&&d.equity_curve.every(p=>record(p)&&finite(p.cum_r));
  return valid?{kind:'ready',message:''}:{kind:'unavailable',message:'The saved-results response was incomplete. No statistics are shown.'};
 }
 function createLoader({request,view,render,timeoutMs=6000}){
  let pending=null,generation=0,state='idle';
  function load(){
   if(pending)return pending;
   const current=++generation,controller=new AbortController();
   state='loading';view('loading','Reading the saved snapshot. Previous statistics are hidden until this read succeeds.');
   const timer=setTimeout(()=>controller.abort(),timeoutMs);
   pending=(async()=>{
    try{
     const response=await Promise.resolve().then(()=>request('/api/db/backtest',{method:'GET',cache:'no-store',signal:controller.signal}));
     const data=await response.json(),result=classify(data,response.ok);
     if(result.kind==='ready'){
      state='rendering';
      render(data,()=>current===generation&&(state==='rendering'||state==='ready'));
     }
     state=result.kind;view(result.kind,result.message);
    }catch(error){
     state='unavailable';view('unavailable',error?.name==='AbortError'?'The saved-results request timed out. Use Refresh to try again.':'Saved outcomes could not be read. Check the app connection and use Refresh.');
    }finally{clearTimeout(timer);pending=null;}
   })();
   return pending;
  }
  return Object.freeze({load});
 }
 return Object.freeze({classify,createLoader});
});
