/* Display-only filtering of retained page-session history. */
(function(){'use strict';document.addEventListener('DOMContentLoaded',()=>{
 const panel=document.getElementById('history-filter-panel'),log=document.getElementById('alog'),search=document.getElementById('history-search'),direction=document.getElementById('history-direction-filter'),clear=document.getElementById('history-filter-clear'),results=document.getElementById('history-filter-results'),empty=document.getElementById('history-filter-empty'),count=document.getElementById('session-history-count');
 if(!panel||!log||!search||!direction||!clear||!results||!empty||!count)return;
 function update(){
  const query=search.value.trim().toLocaleLowerCase(),dir=direction.value,active=!!query||dir!=='all';
  const items=[...log.children].filter(x=>x.classList.contains('ai'));let visible=0;
  for(const item of items){const s=item.xauHistorySignal||{};const text=[s.name,s.timeframe,s.signal,s.direction,s.timestamp].map(v=>String(v??'')).join(' ').toLocaleLowerCase();const match=(!query||text.includes(query))&&(dir==='all'||item.classList.contains(dir));item.hidden=!match;if(match)visible++;}
  count.hidden=active;results.hidden=!active;clear.hidden=!active;empty.hidden=!(active&&items.length>0&&visible===0);
  if(active){const value='Showing '+visible+' of '+items.length+' retained entries.';if(results.textContent!==value)results.textContent=value;}
 }
 search.addEventListener('input',update);direction.addEventListener('change',update);clear.addEventListener('click',()=>{search.value='';direction.value='all';update();search.focus({preventScroll:true});});
 new MutationObserver(update).observe(log,{childList:true});panel.hidden=false;update();
});})();
