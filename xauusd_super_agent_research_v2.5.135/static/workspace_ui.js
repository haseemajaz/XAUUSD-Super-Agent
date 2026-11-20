/* Shared presentation only. Does not enable execution or modify research data. */
(function(){'use strict';
 const allowed=['system','light','dark'];let preference='system';
 try{const stored=localStorage.getItem('xau-ui-theme');if(allowed.includes(stored))preference=stored;}catch(_){}
 const media=window.matchMedia('(prefers-color-scheme: dark)');
 function apply(){document.documentElement.dataset.theme=preference==='system'?(media.matches?'dark':'light'):preference;window.dispatchEvent(new CustomEvent('xau:themechange'));}
 apply();media.addEventListener('change',apply);
 document.addEventListener('DOMContentLoaded',()=>{const control=document.getElementById('workspaceTheme');if(control){control.value=preference;control.addEventListener('change',()=>{preference=allowed.includes(control.value)?control.value:'system';try{localStorage.setItem('xau-ui-theme',preference);}catch(_){}apply();});}
 document.querySelectorAll('input:not([aria-label]),select:not([aria-label])').forEach(el=>{if(el.closest('label'))return;el.setAttribute('aria-label',el.placeholder||({tfFilter:'Timeframe filter',sideFilter:'Direction filter',gradeFilter:'Grade filter',alertCondition:'Alert condition',replayRange:'Replay position'}[el.id])||el.id||'Setting');});
 document.querySelectorAll('button[title]:not([aria-label])').forEach(el=>el.setAttribute('aria-label',el.title));
 document.querySelectorAll('table').forEach(table=>{if(table.parentElement.classList.contains('ws-table'))return;const box=document.createElement('div');box.className='ws-table';box.tabIndex=0;box.setAttribute('role','region');box.setAttribute('aria-label','Scrollable results table');table.before(box);box.append(table);});
 });
 window.XauWorkspaceUI={fetchJSON:async function(url,options={}){const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),6000);try{const response=await fetch(url,{...options,cache:'no-store',signal:controller.signal});const data=await response.json();if(!response.ok)throw Error(data.error||'Data request failed');return data;}finally{clearTimeout(timer);}}};
})();

/* v2.5.105 timeframe navigation */
/* Presentation-only timeframe navigation. Native swipe and button selection remain intact. */
document.addEventListener('DOMContentLoaded',()=>{
  function timeframeScrollDelta(view,item){
    if(item.left<view.left+4)return item.left-view.left-4;
    if(item.right>view.right-4)return item.right-view.right+4;
    return 0;
  }
  const rail=document.querySelector('.timeframe-rail'),strip=document.getElementById('timeframeStrip'),prev=document.getElementById('timeframePrev'),next=document.getElementById('timeframeNext');
  if(!rail||!strip||!prev||!next)return;
  let queued=0,revealPending=false,selected='';
  function reveal(button){
    if(!button||!strip.contains(button))return;
    const delta=timeframeScrollDelta(strip.getBoundingClientRect(),button.getBoundingClientRect());
    if(delta)strip.scrollBy({left:delta,behavior:'instant'});
  }
  function update(){
    queued=0;
    const overflow=strip.scrollWidth>rail.clientWidth+1;
    rail.dataset.overflow=String(overflow);
    if(revealPending){revealPending=false;reveal(strip.querySelector('.tf.active'));}
    prev.disabled=!overflow||strip.scrollLeft<=1;
    next.disabled=!overflow||strip.scrollLeft+strip.clientWidth>=strip.scrollWidth-1;
  }
  function schedule(revealSelected=false){
    revealPending=revealPending||revealSelected;
    if(!queued)queued=requestAnimationFrame(update);
  }
  prev.addEventListener('click',()=>{strip.scrollBy({left:-Math.max(88,strip.clientWidth*.75),behavior:'instant'});schedule()});
  next.addEventListener('click',()=>{strip.scrollBy({left:Math.max(88,strip.clientWidth*.75),behavior:'instant'});schedule()});
  strip.addEventListener('scroll',()=>schedule(),{passive:true});
  strip.addEventListener('focusin',e=>{if(e.target.matches('.tf')){reveal(e.target);schedule()}});
  strip.addEventListener('keydown',e=>{
    if(e.altKey||e.ctrlKey||e.metaKey)return;
    const buttons=[...strip.querySelectorAll('.tf')],i=buttons.indexOf(document.activeElement);
    if(i<0)return;
    let target;
    if(e.key==='ArrowRight')target=buttons[Math.min(i+1,buttons.length-1)];
    else if(e.key==='ArrowLeft')target=buttons[Math.max(i-1,0)];
    else if(e.key==='Home')target=buttons[0];
    else if(e.key==='End')target=buttons.at(-1);
    else return;
    e.preventDefault();e.stopPropagation();target.focus({preventScroll:true});reveal(target);schedule();
  });
  new MutationObserver(()=>{const key=strip.querySelector('.tf.active')?.dataset.tf||'';if(key!==selected){selected=key;schedule(true)}}).observe(strip,{subtree:true,attributes:true,attributeFilter:['class']});
  if(typeof ResizeObserver!=='undefined'){new ResizeObserver(()=>schedule(true)).observe(rail);}
  window.addEventListener('resize',()=>schedule(true));
  selected=strip.querySelector('.tf.active')?.dataset.tf||'';schedule(true);
});

/* v2.5.106 drawing palette — mirrors native controls; never changes chart data. */
document.addEventListener('DOMContentLoaded',()=>{
 const palette=document.getElementById('drawingPalette'),strip=document.getElementById('drawingTools'),toggle=document.getElementById('drawingToggle'),current=document.getElementById('drawingCurrent');
 if(!palette||!strip||!toggle||!current)return;
 const mobile=window.matchMedia('(max-width:650px)');let expanded=false,lastFocused=null;
 document.addEventListener('focusin',e=>{lastFocused=palette.contains(e.target)?e.target:null});
 function activeButton(){return strip.querySelector('[data-tool].active')||strip.querySelector('[data-tool]')}
 function sync(){
  const label=activeButton()?.querySelector('.drawing-label')?.textContent||'Cursor',text='· '+label;
  if(current.textContent!==text)current.textContent=text;
 }
 function render(){palette.dataset.expanded=String(expanded);toggle.setAttribute('aria-expanded',String(expanded));toggle.querySelector('.drawing-disclosure').textContent=expanded?'Hide':'Show';}
 function close(){expanded=false;toggle.focus({preventScroll:true});render()}
 toggle.addEventListener('click',()=>{expanded=!expanded;render()});
 strip.addEventListener('keydown',e=>{
  if(e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
  if(e.key==='Escape'&&mobile.matches&&expanded){e.preventDefault();e.stopPropagation();close();return}
  const buttons=[...strip.querySelectorAll('button')],i=buttons.indexOf(document.activeElement);if(i<0)return;
  let index;
  if(e.key==='Home')index=0;else if(e.key==='End')index=buttons.length-1;
  else if(e.key==='ArrowRight')index=i+1;else if(e.key==='ArrowLeft')index=i-1;
  else if(e.key==='ArrowDown'||e.key==='ArrowUp'){
   const rects=buttons.map(b=>b.getBoundingClientRect()),origin=rects[i],direction=e.key==='ArrowDown'?1:-1;
   const candidates=rects.map((r,j)=>({index:j,dy:(r.top-origin.top)*direction,dx:Math.abs((r.left+r.width/2)-(origin.left+origin.width/2))})).filter(r=>r.dy>1).sort((a,b)=>a.dy-b.dy||a.dx-b.dx);
   index=candidates[0]?.index??i;
  }else return;
  e.preventDefault();e.stopPropagation();buttons[Math.max(0,Math.min(index,buttons.length-1))].focus({preventScroll:true});
 });
 new MutationObserver(sync).observe(strip,{subtree:true,attributes:true,attributeFilter:['class']});
 mobile.addEventListener('change',()=>{
  const focused=document.activeElement===document.body?lastFocused:document.activeElement;
  if(mobile.matches&&!expanded&&focused&&strip.contains(focused))toggle.focus({preventScroll:true});
  else if(!mobile.matches&&focused===toggle)activeButton()?.focus({preventScroll:true});
 });
 // If enhancement is unavailable, all native controls remain exposed.
 sync();render();palette.dataset.enhanced='true';
});
