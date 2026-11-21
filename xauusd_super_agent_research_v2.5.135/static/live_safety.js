/* Shared live-view/alert boundaries; not an order-execution capability. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.XauLiveSafety=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const finite=n=>typeof n==='number'&&Number.isFinite(n);
 function publicationFresh(p,now=Date.now()/1000){
  if(!p||!finite(now)||!finite(p.last_scan_epoch)||!finite(p.last_quote_epoch)||!finite(p.max_scan_age_seconds)||p.max_scan_age_seconds<=0)return false;
  // v2.5.137: a publication without a valid ID is not a publication —
  // publicationKey already required it; the freshness gate now does too.
  if(typeof p.publication_id!=='string'||!/^[0-9a-f]{32}$/.test(p.publication_id))return false;
  const a=now-p.last_scan_epoch,q=now-p.last_quote_epoch;
  return a>=-1&&a<=p.max_scan_age_seconds&&q>=-1&&q<=30&&typeof p.account_identity_sha256==='string'&&/^[0-9a-f]{64}$/.test(p.account_identity_sha256)&&typeof p.symbol==='string'&&p.symbol.trim()===p.symbol&&p.symbol.length>0&&Number.isSafeInteger(p.scan_count)&&p.scan_count>0;
 }
 function isFresh(s,now=Date.now()/1000){
  if(!s||s.connected!==true||s.ready!==true||s.stale!==false||!publicationFresh(s.publication,now))return false;
  if(s.symbol!==s.publication.symbol||s.account_identity_sha256!==s.publication.account_identity_sha256)return false;
  // v2.5.137: fail closed on top-level/nested contradiction. The server
  // publishes one canonical record (s.publication); top-level duplicates
  // are display copies and must agree with it when present.
  if(s.scan_count!=null&&s.scan_count!==s.publication.scan_count)return false;
  if(s.last_scan_epoch!=null&&s.last_scan_epoch!==s.publication.last_scan_epoch)return false;
  if(s.last_quote_epoch!=null&&s.last_quote_epoch!==s.publication.last_quote_epoch)return false;
  const {price,bid,ask,spread}=s;
  if(![price,bid,ask,spread].every(finite)||Math.min(price,bid,ask)<=0||ask<bid||price<bid||price>ask||spread<0)return false;
  // Avoid overflow in the midpoint and the tolerance calculation. Relative
  // comparisons have no absolute floor that would erase tiny real spreads.
  const sum=bid+ask,mid=Number.isFinite(sum)?sum/2:bid+(ask-bid)/2;
  const close=(a,b,tol)=>a===b||(finite(a)&&finite(b)&&Math.abs(a-b)/Math.max(Math.abs(a),Math.abs(b))<=tol);
  return close(price,mid,1e-12)&&close(spread,ask-bid,1e-9);
 }
 // The identity includes freshness metadata and source scope, not just an ID.
 function publicationKey(p,now=Date.now()/1000){
  if(!publicationFresh(p,now)||typeof p.publication_id!=='string'||!/^[0-9a-f]{32}$/.test(p.publication_id))return null;
  return JSON.stringify([p.publication_id,p.scan_count,p.account_identity_sha256,p.symbol,p.last_scan_epoch,p.last_quote_epoch,p.max_scan_age_seconds]);
 }
 function chartMatchesSnapshot(s,chart,tf,now=Date.now()/1000){
  if(!isFresh(s,now)||!chart||chart.ready!==true||chart.stale!==false||chart.closed_only!==true||chart.timeframe!==tf||chart.symbol!==s.symbol)return false;
  const a=publicationKey(s.publication,now),b=publicationKey(chart.publication,now);
  return a!==null&&a===b&&s.scan_count===s.publication.scan_count;
 }
 function observationKey(s){return isFresh(s)?[s.publication.account_identity_sha256,s.publication.symbol,s.publication.last_quote_epoch].join(':'):null;}
 function alertHit(condition,previous,current,target){
  if(!finite(current)||current<=0||!finite(target)||target<=0)return false;
  if(condition==='above')return current>=target;
  if(condition==='below')return current<=target;
  if(condition!=='cross'||!finite(previous)||previous<=0)return false;
  return(previous<target&&current>=target)||(previous>target&&current<=target);
 }
 return {isFresh,publicationFresh,publicationKey,chartMatchesSnapshot,observationKey,alertHit};
});
