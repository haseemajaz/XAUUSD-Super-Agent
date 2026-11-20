/* Research-panel keyboard presentation only. Native switchTab owns activation. */
function overviewPanelTargetIndex(index,key,count){
 if(count<1||index<0||index>=count)return -1;
 if(key==='ArrowRight')return (index+1)%count;
 if(key==='ArrowLeft')return (index+count-1)%count;
 if(key==='Home')return 0;
 if(key==='End')return count-1;
 return -1;
}
document.addEventListener('DOMContentLoaded',()=>{
 const list=document.querySelector('.rpanel-tabs[role="tablist"]');if(!list)return;
 list.addEventListener('keydown',e=>{
  if(e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
  const tabs=[...list.querySelectorAll('[role="tab"]')],index=tabs.indexOf(document.activeElement),next=overviewPanelTargetIndex(index,e.key,tabs.length);
  if(next<0)return;
  e.preventDefault();e.stopPropagation();tabs[next].focus({preventScroll:true});tabs[next].click();
 });
});
