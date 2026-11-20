/* Pure sample validation and descriptive calculations; no broker or execution logic. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.ResearchCore=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const HOUR=3600000, MAX_SPOT_AGE=5*60000, MAX_HISTORY_AGE=15*60000, MAX_GAP=10*60000;
 // Broad sanity bound prevents absurd values from overflowing display arithmetic.
 const positive=n=>typeof n==='number'&&Number.isFinite(n)&&n>=0.01&&n<=1e9;
 const validTimestamp=(t,now)=>Number.isFinite(t)&&Number.isFinite(now)&&t>0&&t<=now;
 // Require explicit timezone and a real calendar date; Date.parse alone can
 // normalize an impossible date into the next month.
 function isoTime(value){
  if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value))return null;
  const local=Date.parse(value.slice(0,19)+'Z'),t=Date.parse(value);
  if(!Number.isFinite(local)||!Number.isFinite(t))return null;
  try{return new Date(local).toISOString().slice(0,19)===value.slice(0,19)?t:null}catch(_){return null}
 }
 const responseTime=(payload,now,maxAge)=>{const t=isoTime(payload?.updated_at);return t!==null&&validTimestamp(t,now)&&now-t<=maxAge?t:null;};
 // Provider labels are consistency checks, not independent identification or authentication.
 function identityLabels(value,expected){
  if(!value||typeof value!=='object'||Array.isArray(value))return 'invalid';
  let missing=false;
  for(const [key,want] of Object.entries(expected)){
   if(!Object.prototype.hasOwnProperty.call(value,key)){missing=true;continue;}
   if(typeof value[key]!=='string'||value[key].toLowerCase()!==want)return 'invalid';
  }
  return missing?'partial':'complete';
 }
 function spotIdentity(payload){
  if(!payload||typeof payload!=='object'||Array.isArray(payload))return 'invalid';
  if(!Object.prototype.hasOwnProperty.call(payload,'xau'))return 'partial';
  return identityLabels(payload.xau,{currency:'usd',unit:'troy_oz'});
 }
 function historyIdentity(payload){return identityLabels(payload,{symbol:'xau',currency:'usd',unit:'troy_oz'});}
 function spotFrom(payload,now){const p=payload?.spot_usd_oz,t=isoTime(payload?.data_state?.as_of),updatedAt=responseTime(payload,now,MAX_SPOT_AGE),identity=spotIdentity(payload);if(identity==='invalid'||!positive(p)||t===null||!validTimestamp(t,now)||updatedAt===null||t>updatedAt+1000||payload?.data_state?.status!=='fresh'||now-t>MAX_SPOT_AGE)return null;return {p,t,updatedAt,identity};}
 function historyFrom(payload,now){
  if(payload?.data_state?.status!=='fresh'||!Array.isArray(payload?.points)||payload.points.length>10000)return {points:[],reason:'History response is unavailable or invalid.'};
  const identity=historyIdentity(payload);
  if(identity==='invalid')return {points:[],reason:'History asset, currency or unit label is invalid or does not match XAU / USD / troy ounce.'};
  const hasUpdated=Object.prototype.hasOwnProperty.call(payload,'updated_at');
  const updatedAt=hasUpdated?responseTime(payload,now,MAX_HISTORY_AGE):null;
  if(hasUpdated&&updatedAt===null)return {points:[],reason:'History response time is invalid or stale.'};
  // JavaScript Date, the chart and CSV preserve milliseconds, not sub-ms.
  // Reject unrepresentable timestamps before duplicate/conflict checks.
  const map=new Map();let discarded=0;
  for(const row of payload.points){const t=typeof row?.t==='number'?row.t*1000:NaN,p=row?.p;if(!Number.isInteger(t)||!validTimestamp(t,now)||!positive(p)){discarded++;continue;}if(t<now-24*HOUR)continue;if(updatedAt!==null&&t>updatedAt+1000)return {points:[],reason:'A sample is newer than the history response.'};if(map.has(t)&&map.get(t)!==p)return {points:[],reason:'Conflicting samples share a timestamp.'};map.set(t,p);}
  const points=[...map].map(([t,p])=>({t,p})).sort((a,b)=>a.t-b.t);
  if(!points.length)return {points:[],reason:'No valid samples in the past 24 hours.'};
  if(now-points.at(-1).t>MAX_HISTORY_AGE)return {points:[],reason:'The latest history sample is too old.'};
  return {points,discarded,updatedAt,identity,reason:''};
 }
 function select(points,hours,now){if(![1,6,24].includes(hours))throw new Error('Unsupported window');return points.filter(p=>p.t>=now-hours*HOUR&&p.t<=now);}
 // Smallest displayed decimal precision (up to 8) that distinguishes all
 // distinct parsed sample prices. null means the cap cannot distinguish them.
 function displayPrecision(points){
  const values=[...new Set(points.map(point=>point.p))];
  for(let digits=2;digits<=8;digits++){
   const formatter=new Intl.NumberFormat('en-US',{minimumFractionDigits:digits,maximumFractionDigits:digits});
   const labels=new Set(values.map(value=>formatter.format(value)));
   if(labels.size===values.length)return digits;
  }
  return null;
 }
 function summarize(points){
  if(!points.length)return null;const first=points[0],last=points.at(-1);let min=Infinity,max=-Infinity,gaps=0;for(let i=0;i<points.length;i++){min=Math.min(min,points[i].p);max=Math.max(max,points[i].p);if(i&&points[i].t-points[i-1].t>MAX_GAP)gaps++;}
  let change=points.length>1?((last.p-first.p)/first.p)*100:null;if(!Number.isFinite(change))change=null;
  const tail=points.slice(-20),regular=tail.length===20&&tail.every((p,i)=>!i||(p.t-tail[i-1].t>=60000&&p.t-tail[i-1].t<=MAX_GAP));
  const avg=regular?tail.reduce((total,p)=>total+p.p/20,0):null;
  return {first,last,min,max,change,average:Number.isFinite(avg)?avg:null,gaps,spanHours:(last.t-first.t)/HOUR,count:points.length};
 }
 return {HOUR,MAX_SPOT_AGE,MAX_HISTORY_AGE,MAX_GAP,positive,validTimestamp,isoTime,responseTime,spotIdentity,historyIdentity,spotFrom,historyFrom,select,displayPrecision,summarize};
});
