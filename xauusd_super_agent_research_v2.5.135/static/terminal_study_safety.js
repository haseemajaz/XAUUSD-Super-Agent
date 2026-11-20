/* Pure presentation helpers for locally calculated terminal studies. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.XauStudySafety=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 function trend(count,last,fast,slow){
  if(!Number.isInteger(count)||count<0||![last,fast,slow].every(v=>typeof v==='number'&&Number.isFinite(v)&&v>0))return 'UNAVAILABLE';
  if(count<50)return 'NEEDS HISTORY';
  return last>fast&&fast>slow?'BULLISH':last<fast&&fast<slow?'BEARISH':'MIXED';
 }
 // Two decimal places for ordinary values; never round a nonzero to zero.
 function value(v){if(typeof v!=='number'||!Number.isFinite(v))return '—';if(v===0)return '0.00';const a=Math.abs(v);if(a<0.0001||a>=1e8)return v.toExponential(3);if(a<0.005)return v.toPrecision(4);return v.toFixed(2)}
 // Choose one coherent, bounded format for distinct axis ticks. Never emit a
 // nonzero tick as zero; if nothing fits, withhold the scale and the plot.
 function axis(values,width,measure){
  if(!Array.isArray(values)||!values.length||!values.every(v=>typeof v==='number'&&Number.isFinite(v))||!Number.isFinite(width)||width<=0||typeof measure!=='function')return null;
  const unique=[...new Set(values)];
  const fits=f=>{try{const labels=unique.map(f);if(new Set(labels).size!==labels.length||labels.some((s,i)=>!Number.isFinite(Number(s))||(unique[i]!==0&&Number(s)===0)||!Number.isFinite(measure(s))||measure(s)>width))return false;return true}catch(_){return false}};
  for(let d=2;d<=12;d++){const f=v=>v===0?(0).toFixed(d):v.toFixed(d);if(fits(f))return f}
  for(let d=1;d<=12;d++){const f=v=>v===0?'0':v.toExponential(d);if(fits(f))return f}
  return null;
 }
 return {trend,value,axis};
});
