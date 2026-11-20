/* Display-only session history. Original clickS freshness/identity guard remains authoritative. */
(function(){'use strict';document.addEventListener('DOMContentLoaded',()=>{
 const log=document.getElementById('alog'),count=document.getElementById('session-history-count'),status=document.getElementById('session-history-status'),banner=document.getElementById('feed-banner');if(!log||!count||!status||!banner)return;
 const text=(node,value)=>{if(node.textContent!==value)node.textContent=value;};
 const same=(a,b)=>['name','timeframe','timestamp','signal','entry','sl','tp'].every(k=>a[k]===b[k]);
 function update(){
  const fresh=typeof G==='object'&&window.XauLiveSafety?.isFresh(G.state)===true,current=fresh&&Array.isArray(G.signals)?G.signals:[],items=[...log.querySelectorAll('.ai')];
  text(count,items.length+' '+(items.length===1?'entry':'entries')+' displayed');
  text(status,fresh?'Only entries still in the verified current snapshot can open details. Scores are research confidence, not win probabilities.':'Current feed unavailable. History is retained for reference; details actions are unavailable.');
  const empty=log.querySelector('.empty');if(empty){empty.dataset.historyEmpty='true';text(empty,fresh?'No session history yet. A verified cycle may contain no signals.':'Waiting for verified research data. Missing data is not a confirmed no-signal result.');}
  for(const item of items){
   if(!item.hasAttribute('data-history-enhanced')){
    const raw=item.querySelector('.a2'),stamp=item.querySelector('.atime'),values=raw?[...raw.children].map(x=>x.textContent):[];if(values.length!==4)continue;
    const dl=document.createElement('dl');dl.className='history-levels';const tail=values[3].split(' · '),labels=['Entry · USD','Stop loss · USD','Take profit · USD','Research score','Risk / reward'],display=[...values.slice(0,3).map(v=>{const value=v.replace(/^(E|SL|TP):/,'');return value==='—'?'Not available':value;}),tail[0]||'—',tail[1]||'—'];
    display.forEach((value,i)=>{const cell=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=labels[i];dd.textContent=value;cell.append(dt,dd);dl.append(cell)});
    if(stamp)stamp.textContent='Signal timestamp: '+stamp.textContent;
    const state=document.createElement('p');state.className='history-entry-state';const button=document.createElement('button');button.type='button';button.className='history-open';button.addEventListener('click',event=>{event.stopPropagation();item.click()});
    item.append(dl,state,button);if([...dl.querySelectorAll('dd')].some(x=>x.textContent.length>18))item.dataset.historyWide='true';item.dataset.historyEnhanced='true';
   }
   const signal=item.xauHistorySignal,available=!!signal&&current.some(s=>same(s,signal)),button=item.querySelector('.history-open');button.disabled=!available;
   text(button,available?'Open current signal details':'Details unavailable');
   text(item.querySelector('.history-entry-state'),available?'In verified current snapshot':fresh?'Not in current snapshot':'Current feed unavailable');
  }
 }
 new MutationObserver(update).observe(log,{childList:true,subtree:true});new MutationObserver(update).observe(banner,{attributes:true,attributeFilter:['data-state']});
 const detail=document.getElementById('btcard');if(detail)new MutationObserver(update).observe(detail,{attributes:true,attributeFilter:['class'],childList:true,subtree:true,characterData:true});update();
});})();
