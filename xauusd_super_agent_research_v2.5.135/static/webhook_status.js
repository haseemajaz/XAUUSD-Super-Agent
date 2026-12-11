/* Webhook status block (v2.5.151 Bundle B). Display-only; GET only.
   Renders the web app's own webhook configuration from the existing
   /api/system/status route (no new route): configured or not, the
   host only (never the URL), and the enabled events. The web app
   reads the environment only, so this is an exact self-report for
   the web process — a standalone scanner's --webhook-url /
   --webhook-events flags are separate and are labelled as not
   shown, and setup_admitted is scanner-only. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.XauWebhookStatus=factory();})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const SCOPE_NOTE='Web app only (environment configuration). Scanner --webhook-url / --webhook-events flags are separate and not shown; setup_admitted is scanner-only and is never sent by the web app.';
 const EVENTS=Object.freeze(['setup_admitted','cycle_withheld','cycle_recovered']);
 function enabledEvents(webhook){
  if(!webhook||!Array.isArray(webhook.enabled_events))return null;
  const enabled=webhook.enabled_events.filter(name=>EVENTS.includes(name));
  /* A list carrying anything outside the known vocabulary is not
     a configuration this block can honestly summarise. */
  if(enabled.length!==webhook.enabled_events.length)return null;
  return EVENTS.filter(name=>enabled.includes(name));
 }
 function summariseStatus(webhook){
  const enabled=enabledEvents(webhook);
  if(!webhook||typeof webhook!=='object'||enabled===null
     ||typeof webhook.configured!=='boolean'
     ||typeof webhook.url_set!=='boolean'
     ||typeof webhook.events_valid!=='boolean'){
   return{state:'unavailable',headline:'Webhook status unavailable.',
          detail:'The web app did not report its webhook configuration; this is not a confirmed off state.'};
  }
  if(webhook.events_valid===false){
   return{state:'misconfigured',headline:'Webhook events misconfigured.',
          detail:'The event selection is invalid, so every webhook event stays off until it is fixed.'};
  }
  if(webhook.configured!==true){
   if(webhook.url_set){
    return{state:'misconfigured',headline:'Webhook URL not deliverable.',
           detail:'A webhook URL is set for the web app but cannot receive deliveries, so webhook alerts stay off until it is fixed. The URL is never shown here.'};
   }
   return{state:'off',headline:'Webhooks off for the web app.',
          detail:'No webhook URL is configured (off by default); nothing is sent. Events that would be enabled: '+(enabled.length?enabled.join(', '):'none')+'.'};
  }
  const host=typeof webhook.host==='string'&&webhook.host?webhook.host:null;
  if(host===null){
   return{state:'unavailable',headline:'Webhook status unavailable.',
          detail:'The web app reported webhooks configured without a host; this block will not guess.'};
  }
  return{state:'on',headline:'Webhooks on for the web app (host: '+host+').',
         detail:'Enabled events: '+(enabled.length?enabled.join(', '):'none')+'. The full URL is never shown.'};
 }
 function mount(){
  const panel=document.getElementById('webhook-panel');
  if(!panel)return;
  const summary=document.getElementById('webhook-summary'),
        detail=document.getElementById('webhook-detail'),
        scope=document.getElementById('webhook-scope');
  if(!summary||!detail||!scope)return;
  scope.textContent=SCOPE_NOTE;
  let stopped=false,sequence=0;
  async function refresh(){
   if(stopped)return;
   const token=++sequence;
   let data=null;
   try{
    const response=await fetch('/api/system/status',{method:'GET',cache:'no-store'});
    if(response.ok)data=await response.json();
   }catch(error){data=null;}
   if(stopped||token!==sequence)return;
   const view=summariseStatus(data?data.webhook:null);
   panel.dataset.state=view.state;
   summary.textContent=view.headline;
   detail.textContent=view.detail;
  }
  refresh();
  const timer=setInterval(refresh,30000);
  window.addEventListener('beforeunload',()=>{stopped=true;clearInterval(timer);},{once:true});
 }
 if(typeof document!=='undefined'&&document.getElementById){
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount);
  else mount();
 }
 return Object.freeze({SCOPE_NOTE,EVENTS,enabledEvents,summariseStatus});
});
