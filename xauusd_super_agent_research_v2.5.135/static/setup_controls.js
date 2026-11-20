/* Setup controls: expose existing visual states; never change filter decisions. */
(function(){'use strict';
 document.addEventListener('DOMContentLoaded',()=>{
  const scope=document.getElementById('tab-setups');if(!scope)return;
  scope.querySelectorAll('#multitf-toggle,.setup-filter-pill').forEach(button=>{
   const badge=document.createElement('span');badge.className='setup-toggle-state';badge.setAttribute('aria-hidden','true');button.append(badge);
   function sync(){const on=button.classList.contains('on');button.setAttribute('aria-pressed',String(on));badge.textContent=on?'On':'Off';}
   new MutationObserver(sync).observe(button,{attributes:true,attributeFilter:['class']});sync();
  });
  const range=document.getElementById('expiry-input');if(!range)return;
  function syncExpiry(){range.setAttribute('aria-valuetext',range.value+' minutes');}
  range.addEventListener('input',syncExpiry);syncExpiry();
 });
})();
