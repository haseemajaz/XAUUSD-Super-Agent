const fs=require('fs'),path=require('path'),assert=require('assert'),{chromium}=require('playwright');const root=process.argv[2],out=process.argv[3],before=process.argv[4]==='before';fs.mkdirSync(out,{recursive:true});const results=[];function ok(v,l){assert(v,l);results.push(l)}const now=1761451200;const sample=[{name:'Resistance-Flip Retest · Synthetic sample',direction:'BULLISH',signal:'BUY',type:'SR',timeframe:'M5',confidence:76,entry:2660,sl:2655,tp:2670,rr:2,timestamp:new Date(now*1000).toISOString(),notes:'Synthetic layout fixture only.'},{name:'EMA Trend Pullback · Synthetic sample',direction:'BEARISH',signal:'SELL',type:'INDICATOR',timeframe:'H1',confidence:72,entry:2660,sl:2665,tp:2650,rr:2,timestamp:new Date(now*1000).toISOString(),notes:'Synthetic layout fixture only.'}];
function fresh(signals=sample){return {connected:true,ready:true,stale:false,symbol:'XAUUSD',account_identity_sha256:'a'.repeat(64),publication:{last_scan_epoch:now,last_quote_epoch:now,max_scan_age_seconds:60,account_identity_sha256:'a'.repeat(64),symbol:'XAUUSD',scan_count:4},last_scan_epoch:now-12,timeframes_ready:3,scan_duration_ms:123,price:2660,bid:2659.9,ask:2660.1,spread:.2,scan_count:4,signals,opportunities:[],account:{balance:10000,equity:10020,profit:20,free_margin:9000},candles:{}}}
const originalFresh=fresh;fresh=function(){const d=originalFresh(),bars=Array.from({length:70},(_,i)=>{const o=2650+Math.sin(i/6)*7+i*.18,c=o+Math.sin(i)*1.5;return {o,c,h:Math.max(o,c)+2,l:Math.min(o,c)-2,v:100+i,t:new Date((now-(70-i)*60)*1000).toISOString()}});d.candles={M1:bars,M5:bars,M15:bars,H1:bars};d.timestamp='12:34:56';d.change=.12;d.change_pct=.005;return d};





function packetFor(signals){const d=fresh();d.signals=signals??sample;return d}


(async()=>{const b=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/local/bin/chromium',args:['--no-sandbox']});let n=0;const check=(v,msg)=>{assert(v,msg);n++};try{
for(const theme of ['light','dark']) for(const width of [320,390,1280]){
 let packet=packetFor(),errors=[],methods=[];
 const c=await b.newContext({viewport:{width,height:1000},colorScheme:theme,reducedMotion:'reduce'});await c.addInitScript(n=>{const D=Date;window.Date=class extends D{constructor(...a){super(...(a.length?a:[n*1000]))}static now(){return n*1000}};window.setInterval=()=>0},now);
 const page=await c.newPage();page.on('pageerror',e=>errors.push(String(e)));await page.route('**/*',r=>{const u=new URL(r.request().url());if(u.pathname.startsWith('/api/')){methods.push(r.request().method());return r.fulfill({json:u.pathname==='/api/state'?packet:{}})}const f=path.join(root,u.pathname==='/'?'dashboard.html':u.pathname);return fs.existsSync(f)?r.fulfill({path:f}):r.fulfill({status:404,body:''})});
 await page.goto('http://127.0.0.1:8765/');await page.waitForFunction(()=>document.querySelector('#feed-banner').dataset.state==='verified');
 const get=sel=>page.locator(sel).innerText();
 check((await get('#feed-status'))==='Feed checks passed',theme+' fresh label');check((await get('#trust-quote-time')).endsWith('UTC'),theme+' quote UTC');check((await get('#trust-scan-time')).endsWith('UTC'),theme+' scan UTC');check((await get('.calendar-warning')).includes('not checked by this dashboard'),theme+' calendar warning');check((await get('.calendar-warning')).includes('does not apply'),theme+' news gate scope');check((await get('.trust-intro')).includes('not source authentication'),theme+' assurance boundary');
 check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),theme+' width '+width);for(const sel of ['.trust-overview','.trust-content','.calendar-warning','#feed-banner'])check(await page.locator(sel).evaluate(e=>e.scrollWidth<=e.clientWidth+1),theme+' fits '+sel+' '+width);
 await page.locator('.trust-overview').screenshot({path:path.join(out,theme+'-'+width+'-fresh.png')});
 packet={connected:false,ready:false,stale:true,error:'<img src=x onerror=alert(1)>'};await page.evaluate(()=>fetchRender());check(await get('#feed-status')==='Feed unavailable',theme+' unavailable');check(await get('#trust-quote-time')==='Unavailable',theme+' stale quote cleared');check(await get('#trust-scan-time')==='Unavailable',theme+' stale scan cleared');check(await page.locator('#feed-detail img').count()===0,theme+' error treated as text');check((await get('.calendar-warning')).includes('not checked'),theme+' calendar independent of feed');
 await page.locator('.trust-overview').screenshot({path:path.join(out,theme+'-'+width+'-unavailable.png')});
 await page.locator('#connectionHelpOpen').click();check(await page.locator('#diag-panel').evaluate(e=>e.open),theme+' help opens');await page.keyboard.press('Escape');check(!await page.locator('#diag-panel').evaluate(e=>e.open),theme+' help closes');
 packet=packetFor();await page.evaluate(()=>fetchRender());check(await get('#feed-status')==='Feed checks passed',theme+' recovery');check((await get('#trust-quote-time')).endsWith('UTC'),theme+' recovery time');
 check(errors.length===0,theme+' page errors: '+errors.join(';'));check(methods.every(x=>x==='GET'),theme+' read-only requests');await c.close();
}console.log(n+' trust overview assertions PASS');}finally{await b.close()}})().catch(e=>{console.error(e);process.exit(1)});
