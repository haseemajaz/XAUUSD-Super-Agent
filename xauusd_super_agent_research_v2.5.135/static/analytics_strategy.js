/* Presentation only: mirror the rendered historical table, never recompute results. */
(function(){'use strict';
 const fields=[{column:1,label:'Trades'},{column:2,label:'Win Rate'},{column:4,label:'Total R'},{column:5,label:'Avg R/trade'},{column:6,label:'Observed R'}];
 document.addEventListener('DOMContentLoaded',()=>{
  const rows=document.getElementById('strat-tbody'),cards=document.getElementById('strategyCardsView'),table=document.getElementById('strategyTableView'),controls=document.getElementById('strategyViewControls'),status=document.getElementById('strategyViewStatus'),tableBtn=document.getElementById('strategyTableBtn'),cardsBtn=document.getElementById('strategyCardsBtn');
  if(!rows||!cards||!table||!controls||!status||!tableBtn||!cardsBtn)return;
  let view=window.matchMedia('(max-width:650px)').matches?'cards':'table',signature='',count=0;
  function announce(){const text=count+' '+(count===1?'strategy':'strategies')+' · '+(view==='cards'?'Cards':'Table')+' view';if(status.textContent!==text)status.textContent=text;}
  function choose(next){
   if(next!=='table'&&next!=='cards')return;
   view=next;table.hidden=view!=='table';cards.hidden=view!=='cards';
   tableBtn.setAttribute('aria-pressed',String(view==='table'));cardsBtn.setAttribute('aria-pressed',String(view==='cards'));announce();
  }
  function render(){
   const source=[...rows.rows].filter(row=>row.cells.length===7),empty=source.length?'':rows.textContent.trim()||'No strategy data';
   const model=source.map(row=>({name:row.cells[0].textContent,values:fields.map(f=>({text:row.cells[f.column].textContent,color:row.cells[f.column].style.color}))}));
   const next=JSON.stringify({model,empty});if(next===signature)return;signature=next;count=model.length;
   const fragment=document.createDocumentFragment();
   model.forEach(item=>{
    const article=document.createElement('article');article.className='strategy-data-card';
    const heading=document.createElement('h3');heading.textContent=item.name;article.append(heading);
    const list=document.createElement('dl');
    fields.forEach((field,i)=>{const group=document.createElement('div');group.className='strategy-card-field';if(field.column===6)group.classList.add('strategy-card-observed');if(item.values[i].text.length>10)group.classList.add('strategy-card-long');const label=document.createElement('dt');label.textContent=field.label;const value=document.createElement('dd');value.textContent=item.values[i].text;value.style.color=item.values[i].color;group.append(label,value);list.append(group)});
    article.append(list);fragment.append(article);
   });
   if(!model.length){const message=document.createElement('p');message.className='strategy-cards-empty';message.textContent=empty;fragment.append(message)}
   cards.replaceChildren(fragment);announce();
  }
  tableBtn.addEventListener('click',()=>choose('table'));cardsBtn.addEventListener('click',()=>choose('cards'));
  new MutationObserver(render).observe(rows,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['style']});
  render();choose(view);controls.hidden=false;status.hidden=false;
 });
})();
