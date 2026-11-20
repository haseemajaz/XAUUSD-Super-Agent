/* Presentation only: explain existing filter controls; never read or mutate research data. */
(function(){'use strict';
 document.addEventListener('DOMContentLoaded',()=>{
  const fields=[['tfFilter','Timeframe'],['sideFilter','Direction'],['gradeFilter','Grade']].map(([id,label])=>({control:document.getElementById(id),label}));
  const summary=document.getElementById('radarFilterSummary'),reset=document.getElementById('radarResetFilters'),cards=document.getElementById('cards');
  if(fields.some(field=>!field.control)||!summary||!reset||!cards)return;
  function sync(){
   const active=fields.filter(field=>field.control.value!=='');
   const text=active.length?active.length+' '+(active.length===1?'filter':'filters')+' applied · '+active.map(field=>field.label+': '+field.control.selectedOptions[0].textContent).join(' · '):'No filters applied';
   if(summary.textContent!==text)summary.textContent=text;
   if(active.length===0&&document.activeElement===reset)fields[0].control.focus({preventScroll:true});
   reset.disabled=active.length===0;summary.hidden=false;
  }
  fields.forEach(field=>field.control.addEventListener('change',sync));
  new MutationObserver(sync).observe(cards,{childList:true});
  new MutationObserver(sync).observe(fields[0].control,{childList:true});
  sync();
 });
})();
