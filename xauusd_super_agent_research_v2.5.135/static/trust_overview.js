/* Presentation only. UTC timestamps are displayed only for a fresh publication. */
(function(root){
  'use strict';
  function render(data,fresh){
    const p=fresh===true && data && data.publication;
    for(const [id,key] of [['trust-quote-time','last_quote_epoch'],['trust-scan-time','last_scan_epoch']]){
      const el=document.getElementById(id); if(!el)continue;
      let text='Unavailable';
      if(p && typeof p[key]==='number' && Number.isFinite(p[key])){
        try{const d=new Date(p[key]*1000);if(Number.isFinite(d.getTime()))text=d.toISOString().replace('T',' ').replace('Z',' UTC');}catch(_){}
      }
      if(el.textContent!==text)el.textContent=text;
    }
  }
  root.XauTrustOverview=Object.freeze({render});
})(window);
