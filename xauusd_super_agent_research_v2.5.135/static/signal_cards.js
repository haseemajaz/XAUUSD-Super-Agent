/* Presentation only; selection/filtering/keyboard callbacks remain unchanged. */
(function(){'use strict';document.addEventListener('DOMContentLoaded',()=>{
 const list=document.getElementById('siglist'),detail=document.getElementById('btcard');if(!list||!detail)return;
 const text=(node,value)=>{if(node.textContent!==value)node.textContent=value;};
 function update(){
  const selected=typeof G==='object'&&window.XauLiveSafety?.isFresh(G.state)===true?G.sel:null;
  for(const card of list.querySelectorAll('.sc')){
   const name=card.querySelector('.sname'),tf=card.querySelector('.stf'),score=card.querySelector('.scnf'),raw=card.querySelector('.sc2');if(!name||!tf||!score||!raw)continue;
   if(!card.hasAttribute('data-card-enhanced')){
    const values=[...raw.children].map(x=>x.textContent),labels=['Entry · USD','Stop loss · USD','Take profit · USD','Risk / reward'];if(values.length!==4)continue;
    const levels=document.createElement('dl');levels.className='signal-card-levels';
    values.forEach((value,i)=>{const cell=document.createElement('div'),label=document.createElement('dt'),amount=document.createElement('dd');label.textContent=labels[i];const formatted=i<3?value.replace(/^(E|SL|TP):/,''):value;amount.textContent=formatted==='—'?'Not available':formatted;if(formatted==='—')amount.className='signal-value-missing';cell.append(label,amount);levels.append(cell)});
    const action=document.createElement('span');action.className='signal-card-action';card.append(levels,action);score.textContent='Score '+(score.textContent==='—'?'not available':score.textContent);
    if([...levels.querySelectorAll('dd')].some(x=>x.textContent.length>18))card.dataset.cardWide='true';
    card.dataset.cardEnhanced='true';
   }
   const selectedHere=!!selected&&!!card.xauSignal&&typeof sameSignal==='function'&&sameSignal(card.xauSignal,selected)&&card.xauSignal.direction===selected.direction;
   const pressed=String(selectedHere);if(card.getAttribute('aria-pressed')!==pressed)card.setAttribute('aria-pressed',pressed);
   text(card.querySelector('.signal-card-action'),selectedHere?'Selected · Details shown above':'View signal details');
  }
 }
 new MutationObserver(update).observe(list,{childList:true,subtree:true});
 new MutationObserver(update).observe(detail,{attributes:true,attributeFilter:['class'],childList:true,subtree:true,characterData:true});update();
});})();
