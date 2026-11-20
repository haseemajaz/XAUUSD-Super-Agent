/* Presentation-only scrolling. No filtering, data, storage or network operations. */
(function(){'use strict';document.addEventListener('DOMContentLoaded',()=>{
 const rail=document.getElementById('sbar'),actions=document.getElementById('strategy-scroll-actions'),prev=document.getElementById('strategy-prev'),next=document.getElementById('strategy-next'),hint=document.getElementById('strategy-scroll-hint');
 if(!rail||!actions||!prev||!next||!hint)return;
 function sync(){
  const max=Math.max(0,rail.scrollWidth-rail.clientWidth),overflow=max>1;
  actions.hidden=!overflow;
  prev.setAttribute('aria-disabled',String(rail.scrollLeft<=1));next.setAttribute('aria-disabled',String(rail.scrollLeft>=max-1));
  const text=rail.querySelectorAll('.stab').length+' filters · '+(overflow?'Scroll to explore':'All visible');if(hint.textContent!==text)hint.textContent=text;
 }
 function reveal(button){
  if(!button)return;if(button===rail.querySelector('.stab')){rail.scrollLeft=0;sync();return;}const r=rail.getBoundingClientRect(),b=button.getBoundingClientRect(),pad=8;
  if(b.left<r.left+pad)rail.scrollLeft+=b.left-r.left-pad;
  else if(b.right>r.right-pad)rail.scrollLeft+=b.right-r.right+pad;
  sync();
 }
 function move(direction,button){if(button.getAttribute('aria-disabled')==='true')return;rail.scrollBy({left:direction*Math.max(160,rail.clientWidth*.75),behavior:'auto'});sync();}
 prev.addEventListener('click',()=>move(-1,prev));next.addEventListener('click',()=>move(1,next));
 rail.addEventListener('scroll',sync,{passive:true});rail.addEventListener('focusin',e=>{const b=e.target.closest('.stab');if(b)reveal(b)});
 new MutationObserver(()=>{reveal(rail.querySelector('.stab.active'));sync()}).observe(rail,{subtree:true,attributes:true,attributeFilter:['class']});
 if(typeof ResizeObserver==='function')new ResizeObserver(sync).observe(rail);else window.addEventListener('resize',sync);
 sync();
});})();
