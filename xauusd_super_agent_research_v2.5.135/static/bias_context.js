/* Presentation only. Existing bias classification and selTF callback stay authoritative. */
(function(){'use strict';
 document.addEventListener('DOMContentLoaded',()=>{
  const panel=document.getElementById('bias-overview'),legacy=document.getElementById('bdir'),block=document.getElementById('bblk'),view=document.getElementById('bias-context-view'),label=document.getElementById('bias-context-state'),counts=document.getElementById('bias-context-counts'),detail=document.getElementById('bias-context-detail'),grid=document.getElementById('tfgrid'),chart=document.getElementById('chart-hd'),banner=document.getElementById('feed-banner');
  if(!panel||!legacy||!block||!view||!label||!counts||!detail||!grid||!chart||!banner)return;
  const text=(node,value)=>{if(node.textContent!==value)node.textContent=value;};
  function update(){
   const state=typeof G==='object'?G:null,fresh=window.XauLiveSafety?.isFresh(state?.state)===true,signals=fresh&&Array.isArray(state?.signals)?state.signals:[];
   const bullish=signals.filter(s=>s.direction==='BULLISH').length,bearish=signals.filter(s=>s.direction==='BEARISH').length;
   const mode=!fresh?'unavailable':!bullish&&!bearish?'empty':legacy.classList.contains('bull')?'bullish':legacy.classList.contains('bear')?'bearish':'mixed';
   if(panel.dataset.contextState!==mode)panel.dataset.contextState=mode;
   panel.dataset.enhanced='true';view.hidden=false;
   text(label,{unavailable:'Waiting for verified research data',empty:'No directional signals',bullish:'Bullish bias',bearish:'Bearish bias',mixed:'Mixed bias'}[mode]);
   text(counts,fresh?bullish+' bullish · '+bearish+' bearish · '+(signals.length-bullish-bearish)+' other':'Signal counts unavailable');
   text(detail,!fresh?'Missing data is not a confirmed zero. Context returns after a verified scanner snapshot.':mode==='empty'?'This verified cycle contains no bullish or bearish signals. That is a valid outcome.':'Bias requires a directional count gap greater than 5. This is not a trade signal.');
   for(const button of grid.querySelectorAll('[data-bias-tf]')){
    const tf=button.dataset.biasTf,rows=signals.filter(s=>s.timeframe===tf),up=rows.filter(s=>s.direction==='BULLISH').length,down=rows.filter(s=>s.direction==='BEARISH').length;
    const context=!fresh?'Unavailable':!rows.length?'No signals':up>down?'Bullish':down>up?'Bearish':'Balanced';
    text(document.getElementById('tsg-'+tf),context);text(document.getElementById('tcnt-'+tf),fresh?String(rows.length):'—');text(button.querySelector('.tfcount-unit'),fresh&&rows.length===1?'signal':'signals');
    const pressed=String(state?.cTF===tf);if(button.getAttribute('aria-pressed')!==pressed)button.setAttribute('aria-pressed',pressed);
    const name='Open '+tf+' chart; '+context+'; '+(fresh?rows.length+(rows.length===1?' signal':' signals'):'counts unavailable');if(button.getAttribute('aria-label')!==name)button.setAttribute('aria-label',name);
   }
  }
  new MutationObserver(update).observe(block,{childList:true,subtree:true,attributes:true,attributeFilter:['class']});
  new MutationObserver(update).observe(grid,{childList:true,subtree:true,characterData:true});
  new MutationObserver(update).observe(chart,{attributes:true,subtree:true,attributeFilter:['class']});
  new MutationObserver(update).observe(banner,{attributes:true,attributeFilter:['data-state']});
  update();
 });
})();
