/* Presentation only. Does not validate freshness or authenticate quotes. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.XauQuoteView=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 function prices(bid,mid,ask){
  const values=[bid,mid,ask];
  if(!values.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>0)||bid>mid||mid>ask)return null;
  const distinct=[...new Set(values)], limit=22;
  function fits(f){try{const labels=distinct.map(f);return new Set(labels).size===labels.length&&labels.every(s=>s.length<=limit&&Number.isFinite(Number(s))&&Number(s)>0)}catch(_){return false}}
  let format=null;
  for(let d=2;d<=12&&!format;d++){const f=v=>v.toFixed(d);if(fits(f))format=f}
  for(let d=1;d<=16&&!format;d++){const f=v=>v.toExponential(d);if(fits(f))format=f}
  if(!format)return null;
  return {bid:format(bid),mid:format(mid),ask:format(ask)};
 }
 return {prices};
});
