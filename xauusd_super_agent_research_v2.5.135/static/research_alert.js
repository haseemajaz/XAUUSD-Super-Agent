/* Research alert presentation. No data requests, storage, grading or trading. */
(function(root, factory){
  const api=factory(root);
  if(typeof module==='object' && module.exports) module.exports=api;
  else root.ResearchAlert=api;
})(typeof window==='undefined'?globalThis:window,function(root){
  'use strict';
  function createExpiry(options={}){
    const duration=options.duration??15000, now=options.now??(()=>performance.now());
    const set=options.setTimer??setTimeout, clear=options.clearTimer??clearTimeout;
    let timer=null, remaining=duration, started=0, active=false, ticket=0, holds=new Set();
    function stop(){ticket++;if(timer!==null){clear(timer);remaining=Math.max(0,remaining-Math.max(0,now()-started));timer=null;}}
    function arm(){if(!active||holds.size||timer!==null)return;started=now();const token=++ticket;timer=set(()=>{if(!active||ticket!==token)return;timer=null;active=false;remaining=0;options.onExpire?.();},remaining);}
    return {restart(reasons=[]){stop();remaining=duration;holds=new Set(reasons);active=true;arm();},
      pause(key){if(!active||holds.has(key))return;stop();holds.add(key);},
      resume(key){holds.delete(key);arm();},cancel(){stop();active=false;holds.clear();},
      snapshot(){return {active,remaining:timer===null?remaining:Math.max(0,remaining-Math.max(0,now()-started)),holds:[...holds]};}};
  }
  function permissionState(api){try{return api&&typeof api.requestPermission==='function'?api.permission:'unsupported';}catch(e){return 'unsupported';}}
  const exported={createExpiry,permissionState};
  if(!root.document)return exported;
  const doc=root.document,card=doc.getElementById('grade-a-toast');
  if(!card)return exported;
  const el=id=>doc.getElementById(id),setText=(id,value)=>{el(id).textContent=value;};
  let pinned=false,previous=null,pending=false,permissionError=false;
  const expiry=createExpiry({onExpire:()=>hide()});
  function syncPin(){el('research-alert-pin').setAttribute('aria-pressed',String(pinned));setText('research-alert-pin',pinned?'Kept open':'Keep open');setText('research-alert-lifetime',pinned?'Kept open until dismissed or the verified feed becomes unavailable.':'Closes after 15 seconds of unpaused viewing. Hover, focus or Keep open to pause.');}
  function syncPermission(){const state=permissionState(root.Notification),button=el('research-alert-permission');button.hidden=state==='unsupported'||state==='granted';button.disabled=pending||state==='denied';button.textContent=pending?'Requesting…':state==='denied'?'Desktop alerts blocked':'Enable desktop alerts';setText('research-alert-permission-status',permissionError?'Desktop permission could not be requested. In-app alerts still work.':state==='granted'?'Desktop alerts enabled for eligible keys not yet alerted during this page load.':state==='unsupported'?'In-app alerts available. Desktop notifications are not supported here.':state==='denied'?'Desktop alerts are blocked in browser settings. In-app alerts still work.':'Desktop alerts are optional. Enabling them does not replay this observation.');}
  function hide(){const restore=card.contains(doc.activeElement);expiry.cancel();card.hidden=true;card.classList.remove('show');pinned=false;syncPin();setText('research-alert-announcer','');if(restore){const target=previous?.isConnected&&!previous.hidden?previous:el('connectionHelpOpen');target?.focus({preventScroll:true});}}
  function show(v){if(card.hidden){previous=doc.activeElement;pinned=false;card.scrollTop=0;}
    setText('toast-name',v.name);setText('toast-body',`${v.direction} · ${v.timeframe} · Confluence ${v.score} · Signal score ${v.confidence}`);
    for(const k of ['entry','sl','tp','rr'])setText('alert-'+k,v[k]);
    card.hidden=false;card.classList.add('show');syncPin();syncPermission();
    const holds=[];if(pinned)holds.push('pin');if(card.matches(':hover'))holds.push('pointer');if(card.contains(doc.activeElement))holds.push('focus');if(doc.hidden)holds.push('hidden');if(!doc.hasFocus())holds.push('window');expiry.restart(holds);
    setText('research-alert-announcer',`Grade A research observation: ${v.direction}, ${v.name}, ${v.timeframe}. Execution disabled.`);
  }
  el('research-alert-dismiss').addEventListener('click',hide);
  el('research-alert-pin').addEventListener('click',()=>{pinned=!pinned;syncPin();pinned?expiry.pause('pin'):expiry.resume('pin');});
  el('research-alert-permission').addEventListener('click',async()=>{if(pending||permissionState(root.Notification)!=='default')return;pending=true;permissionError=false;syncPermission();try{await root.Notification.requestPermission();}catch(e){permissionError=true;}finally{pending=false;syncPermission();}});
  card.addEventListener('pointerenter',()=>expiry.pause('pointer'));card.addEventListener('pointerleave',()=>expiry.resume('pointer'));
  card.addEventListener('focusin',()=>expiry.pause('focus'));card.addEventListener('focusout',()=>queueMicrotask(()=>{if(!card.contains(doc.activeElement))expiry.resume('focus');}));
  card.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();hide();}});
  doc.addEventListener('focusin',e=>{if(!card.hidden&&!card.contains(e.target))previous=e.target;});
  doc.addEventListener('visibilitychange',()=>doc.hidden?expiry.pause('hidden'):expiry.resume('hidden'));
  root.addEventListener('blur',()=>expiry.pause('window'));root.addEventListener('focus',()=>expiry.resume('window'));
  return Object.assign(exported,{show,hide});
});
