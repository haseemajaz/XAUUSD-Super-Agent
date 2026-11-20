/* On-screen privacy only, not access control. No storage, API, or data mutation. */
(function(){'use strict';
 document.addEventListener('DOMContentLoaded',()=>{
  const button=document.getElementById('accountPrivacy'),amounts=document.getElementById('accountAmounts'),note=document.getElementById('accountPrivacyNote');
  if(!button||!amounts||!note)return;
  button.addEventListener('click',()=>{
   const masked=button.getAttribute('aria-expanded')==='true';
   amounts.hidden=masked;amounts.style.display=masked?'none':'';note.hidden=!masked;
   button.setAttribute('aria-expanded',String(!masked));
   button.setAttribute('aria-label',masked?'Show account amounts':'Hide account amounts');
   button.textContent=masked?'Show':'Hide';
  });
  function fitAmounts(){amounts.classList.toggle('account-wide',[...amounts.querySelectorAll('.aval')].some(x=>x.textContent.length>18));}
  new MutationObserver(fitAmounts).observe(amounts,{childList:true,subtree:true,characterData:true});
  fitAmounts();button.hidden=false;
 });
})();
