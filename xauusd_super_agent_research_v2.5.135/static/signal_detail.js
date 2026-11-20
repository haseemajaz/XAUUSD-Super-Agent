/* Display only: no API, storage, calculations or research-state mutation. */
(function(){'use strict';
 document.addEventListener('DOMContentLoaded',()=>{
  const card=document.getElementById('btcard'),body=document.getElementById('signal-detail-body'),notice=document.getElementById('signal-detail-state'),title=document.getElementById('signal-detail-state-title'),copy=document.getElementById('signal-detail-state-copy'),details=document.getElementById('signal-full-context'),context=document.getElementById('signal-full-context-text'),banner=document.getElementById('feed-banner');
  if(!card||!body||!notice||!title||!copy||!details||!context||!banner)return;
  let lastSelection=null;
  const selectionKey=s=>s?JSON.stringify(['name','timeframe','timestamp','signal','entry','sl','tp'].map(k=>s[k])):null;
  const setText=(node,text)=>{if(node.textContent!==text)node.textContent=text;};
  function update(){
   const state=typeof G==='object'?G:null,fresh=window.XauLiveSafety?.isFresh(state?.state)===true,selection=fresh?state?.sel:null;
   const mode=!fresh?'unavailable':selection?'selected':'empty';
   if(card.dataset.detailState!==mode)card.dataset.detailState=mode;
   body.hidden=!selection;notice.hidden=!!selection;
   if(!selection){
    setText(title,fresh?'No research signal selected':'Waiting for verified research data');
    setText(copy,fresh?'Choose a signal from Research signals when one is available. A verified cycle can have no signals.':'Signal details are hidden until the feed is verified. Missing data is not a no-signal result.');
   }
   const key=selectionKey(selection);
   if(key!==lastSelection){details.open=false;lastSelection=key;}
   const full=typeof selection?.context==='string'?selection.context:'';
   details.hidden=!full.trim();setText(context,full);
   const wide=[...card.querySelectorAll('.lval')].some(x=>x.textContent.length>18);
   if(card.classList.contains('signal-wide')!==wide)card.classList.toggle('signal-wide',wide);
  }
  new MutationObserver(update).observe(card,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['class']});
  new MutationObserver(update).observe(banner,{attributes:true,attributeFilter:['data-state']});
  update();
 });
})();
