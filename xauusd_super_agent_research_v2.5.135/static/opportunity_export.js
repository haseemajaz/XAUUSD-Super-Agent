/* Optional dashboard-only download feedback. Server remains the authority. */
(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', () => {
    const panel=document.getElementById('tab-radar');
    const link=panel?.querySelector('.radar-export');
    const status=document.getElementById('overview-export-status');
    const group=panel?.querySelector('.overview-radar-export-group');
    if (!link || !status || !group || !window.fetch || !window.AbortController || !window.URL?.createObjectURL) return;
    let busy=false;
    const available=()=>typeof G==='object' && window.XauLiveSafety?.isFresh(G?.state)===true && G.state?.opportunities_available!==false && Array.isArray(G.opportunities) && G.opportunities.every(item=>item!==null && typeof item==='object' && !Array.isArray(item));
    function show(message,state){status.textContent=message;status.dataset.state=state;status.hidden=false;}
    link.addEventListener('click',async event=>{
      if(event.defaultPrevented)return;
      event.preventDefault();
      if(!available()){show('Export unavailable until a fresh snapshot and scenario list are available.','error');return;}
      if(busy)return;
      busy=true;link.setAttribute('aria-busy','true');show('Preparing the full snapshot CSV…','pending');
      const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),10000);
      try {
        const response=await fetch('/api/opportunities/export.csv',{cache:'no-store',signal:controller.signal});
        if(!response.ok){
          show(response.status===422?'Export stopped: the server found an invalid or unavailable scenario field. No CSV was produced.':response.status===503?'Export unavailable: the server snapshot is no longer fresh.':'Export failed. Please refresh and try again.','error');
          return;
        }
        if(!(response.headers.get('content-type')||'').toLowerCase().startsWith('text/csv')){show('Export failed: the server did not return a CSV.','error');return;}
        const blob=await response.blob();
        if(!available()){show('Export canceled because the feed or scenario list became unavailable.','error');return;}
        const url=URL.createObjectURL(blob),anchor=document.createElement('a');
        anchor.href=url;anchor.download='xauusd_opportunities.csv';anchor.hidden=true;document.body.appendChild(anchor);anchor.click();anchor.remove();
        setTimeout(()=>URL.revokeObjectURL(url),1000);
        show('CSV prepared. The file contains the full server snapshot, not just this filter.','success');
      } catch(error) {
        show(error?.name==='AbortError'?'Export timed out. Please refresh and try again.':'Export failed. Please refresh and try again.','error');
      } finally {clearTimeout(timeout);busy=false;link.removeAttribute('aria-busy');}
    });
  });
})();
