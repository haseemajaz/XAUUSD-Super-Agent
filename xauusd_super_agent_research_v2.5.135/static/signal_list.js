/* Presentation only. No signal recomputation, API requests, chart changes, or storage. */
(function(){'use strict';
 document.addEventListener('DOMContentLoaded',()=>{
  const list=document.getElementById('siglist'),tabs=document.getElementById('tftabs'),strategies=document.getElementById('sbar'),summary=document.getElementById('signal-filter-summary'),clear=document.getElementById('clearSignalFilters'),limit=document.getElementById('signal-list-limit');
  if(!list||!tabs||!strategies||!summary||!clear||!limit)return;
  function update(){
   const state=typeof G==='object'?G:null,fresh=window.XauLiveSafety?.isFresh(state?.state)===true;
   const tf=state?.aTF||'ALL',strategy=state?.aStrat||'ALL',active=strategies.querySelector('.stab.active');
   const filters=(tf==='ALL'?'All timeframes':tf)+' · '+(strategy==='ALL'?'All strategies':active?.textContent.trim()||strategy);
   const count=document.getElementById('ssct')?.textContent||'',shown=list.querySelectorAll('.sc').length;
   const next=(fresh?(count||'Research signals'):'Waiting for verified data')+' · '+filters;
   if(summary.textContent!==next)summary.textContent=next;
   summary.hidden=false;clear.hidden=tf==='ALL'&&strategy==='ALL';
   const matches=/^(\d+) signals$/.exec(count);limit.hidden=!fresh||!matches||Number(matches[1])<=shown;
   const empty=list.querySelector('.empty');if(!empty||empty.dataset.signalEnhanced)return;
   let title,copy;
   if(!fresh){title='Waiting for verified research data';copy='The list updates after a verified scanner snapshot returns. Unavailable or stale data is not a no-signal result.';}
   else if(Array.isArray(state?.signals)&&state.signals.length>0){title='No signals match these list filters';copy='Other signals are available. Clear the timeframe and strategy filters to review the list.';}
   else{title='No signals in this scanner cycle';copy='The latest verified snapshot contains no research signals. Wait for another completed scanner cycle.';}
   const heading=document.createElement('strong'),message=document.createElement('p');heading.textContent=title;message.textContent=copy;empty.replaceChildren(heading,message);empty.dataset.signalEnhanced='true';
  }
  clear.addEventListener('click',()=>{
   const allTF=tabs.querySelector('[data-signal-tf="ALL"]'),allStrategies=document.getElementById('allSignalStrategies');
   if(allTF&&!allTF.classList.contains('active'))allTF.click();
   if(allStrategies&&!allStrategies.classList.contains('active'))allStrategies.click();
   update();allTF?.focus({preventScroll:true});
  });
  new MutationObserver(update).observe(list,{childList:true});
  new MutationObserver(update).observe(strategies,{subtree:true,childList:true,attributes:true,attributeFilter:['class']});
  new MutationObserver(update).observe(tabs,{subtree:true,childList:true,attributes:true,attributeFilter:['class']});
  update();
 });
})();
