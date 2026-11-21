/* Research dashboard presentation boundaries. No trading/order capability. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.XauDashboardView=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const finite=n=>typeof n==='number'&&Number.isFinite(n);
 function candlesValid(rows){
  return Array.isArray(rows)&&rows.length>0&&rows.every(r=>r&&['o','h','l','c','v'].every(k=>finite(r[k]))&&Math.min(r.o,r.h,r.l,r.c)>0&&r.v>=0&&r.l<=Math.min(r.o,r.c)&&Math.max(r.o,r.c)<=r.h);
 }
 function priceExtent(rows,levels=[]){
  if(!candlesValid(rows))return null;
  let low=Infinity,high=-Infinity;
  for(const r of rows){low=Math.min(low,r.l);high=Math.max(high,r.h);}
  for(const n of levels){if(finite(n)&&n>0){low=Math.min(low,n);high=Math.max(high,n);}}
  const span=high-low;
  const pad=span>0?span*.07:Math.max(high*.001,Number.MIN_VALUE);
  const min=Math.max(0,low-pad),max=Math.min(Number.MAX_VALUE,high+pad);
  return finite(min)&&finite(max)&&max>min?{min,max}:null;
 }
 // v2.5.139 (V3): call-site fallbacks are dark-theme values; when the
 // token itself cannot be read, resolve the fallback for the ACTIVE
 // theme from this mirror of tokens.css (light first, dark second) so
 // light mode is never painted with dark-theme colours on the rare
 // fallback path.
 const FALLBACKS={'--green':['#196b43','#8bd5aa'],'--red':['#b5223d','#ffa0ad'],'--gold':['#8b5900','#f2cc7f'],'--amber':['#8b5900','#f2cc7f'],'--blue':['#155fc4','#8bbdff'],'--line':['#cbd4df','#4a5667'],'--line2':['#b7c3d2','#647389'],'--purple':['#7345ad','#c5a6f3'],'--violet':['#7345ad','#c5a6f3'],'--cyan':['#006c83','#8bd6e5'],'--orange':['#975600','#f5bc83'],'--text':['#202a38','#f1f4f8'],'--muted':['#52627a','#b7c2d1']};
 function themedFallback(name,fallback){
  const pair=FALLBACKS[name];if(!pair)return fallback;
  try{return document.documentElement.dataset.theme==='dark'?pair[1]:pair[0];}catch(e){return fallback;}
 }
 function color(name,fallback){
  if(typeof document==='undefined')return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()||themedFallback(name,fallback);
 }
 function formatPrice(n){
  if(!finite(n))return '—';
  if(n!==0&&(Math.abs(n)<.005||Math.abs(n)>=1e12))return '$'+n.toExponential(2);
  return '$'+new Intl.NumberFormat('en-US',{minimumFractionDigits:2,maximumFractionDigits:2,notation:Math.abs(n)>=1e7?'compact':'standard'}).format(n);
 }
 // Choose a single consistent rounded scale only if all six ticks are distinct,
 // positive displayed values are not rounded to zero, and every label fits.
 function priceScale(min,max,extras,maxWidth,measure){
  if(!finite(min)||!finite(max)||min<0||max<=min||!Array.isArray(extras)||extras.some(x=>!finite(x))||!finite(maxWidth)||maxWidth<=0||typeof measure!=="function")return null;
  const span=max-min;if(!finite(span)||span<=0)return null;
  const ticks=Array.from({length:6},(_,i)=>max-span*(i/5));
  if(new Set(ticks).size!==6)return null;
  const all=ticks.concat(extras);
  function attempt(format){
   const labels=ticks.map(format),zero=format(0);
   if(new Set(labels).size!==ticks.length||all.some(x=>x>0&&format(x)===zero))return null;
   if(all.some(x=>{const w=measure(format(x));return !finite(w)||w>maxWidth}))return null;
   return {labels,format};
  }
  for(let digits=2;digits<=8;digits++){
   for(const grouped of [true,false]){
    const nf=new Intl.NumberFormat("en-US",{useGrouping:grouped,minimumFractionDigits:digits,maximumFractionDigits:digits});
    const plan=attempt(x=>"$"+nf.format(x));if(plan)return plan;
   }
  }
  for(let digits=2;digits<=8;digits++){
   const plan=attempt(x=>"$"+x.toExponential(digits));if(plan)return plan;
  }
  return null;
 }
 // Show only recognizable source clock text; do not infer an offset or timezone.
 function sourceTimeLabel(value){
  if(typeof value!=="string")return "";
  const m=/^\d{4}-\d{2}-\d{2}[T ]((?:[01]\d|2[0-3]):[0-5]\d)(?=[:.Z+\-\s]|$)/.exec(value);
  return m?m[1]:"";
 }
 function setStatus(fresh,message){
  const banner=document.getElementById('feed-banner');if(!banner)return;
  banner.dataset.state=fresh?'verified':'waiting';
  const analysisError=typeof message==='string'&&/^(Analysis incomplete:|Pattern analysis failed on )/.test(message);
  const status=fresh?'Feed checks passed':analysisError?'Research cycle unavailable':'Feed unavailable';
  if(document.getElementById('feed-status').textContent!==status)document.getElementById('feed-status').textContent=status;
  const detail=message||(fresh?'Quote and completed scanner cycle passed freshness and consistency checks.':'Waiting for a completed fresh scanner cycle.');
  if(document.getElementById('feed-detail').textContent!==detail)document.getElementById('feed-detail').textContent=detail;
 }
 function enhance(){
  const activate=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();e.currentTarget.click();}};
  function scan(){
   document.querySelectorAll('[onclick]').forEach(el=>{
    if(el.tagName==='BUTTON'||el.tagName==='A'||el.dataset.keyboardReady)return;
    el.dataset.keyboardReady='true';el.setAttribute('role','button');el.tabIndex=0;el.addEventListener('keydown',activate);
   });
   document.querySelectorAll('.stab,.tftab,.ctb,.radar-filter,.togbtn,.setup-filter-pill').forEach(el=>{
    el.setAttribute('aria-pressed',String(el.classList.contains('active')||el.classList.contains('on')));
   });
  }
  scan();
  const observer=new MutationObserver(changes=>{if(changes.some(c=>c.type==='childList'||c.attributeName==='class'))scan();});
  observer.observe(document.getElementById('app'),{subtree:true,childList:true,attributes:true,attributeFilter:['class']});
 }
 if(typeof document!=='undefined'){
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',enhance,{once:true});else enhance();
 }
 return {candlesValid,priceExtent,color,themedFallback,formatPrice,priceScale,sourceTimeLabel,setStatus};
});
