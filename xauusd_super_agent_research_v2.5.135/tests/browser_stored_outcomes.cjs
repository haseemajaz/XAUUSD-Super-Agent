const {chromium}=require('playwright'),fs=require('fs'),path=require('path');
const ROOT=process.env.APP_ROOT||path.resolve(__dirname,'..'),OUT=process.env.EVIDENCE_OUT||path.resolve(process.cwd(),'stored-outcomes-evidence');fs.mkdirSync(OUT,{recursive:true});
const fixture={ready:true,generated:'2026-10-31T06:30:00Z',total_trades:12,wins:7,losses:5,expired:2,pending:3,errors:0,win_rate:58.3,total_r:4.5,profit_factor:null,expectancy:0.375,avg_win_r:1.8,max_drawdown_r:2.5,by_strategy:{'Support-Flip research strategy with a complete long name':{total:8,win_rate:62.5,total_r:5},'EMA <img src=x onerror=alert(1)> research':{total:4,win_rate:50,total_r:-0.5}},by_grade:{A:{total:8,win_rate:62.5,total_r:5},B:{total:4,win_rate:50,total_r:-0.5}},by_timeframe:{M1:{total:3,win_rate:66.7,total_r:1.5},M5:{total:3,win_rate:66.7,total_r:1.5},M15:{total:3,win_rate:33.3,total_r:-0.5},H1:{total:3,win_rate:66.7,total_r:2}},recent_trades:[{name:'Support-Flip research observation with a complete long name',direction:'BUY',grade:'A',timeframe:'M5',outcome:'win',pnl_r:1.5},{name:'EMA <img src=x onerror=alert(1)> observation',direction:'SELL',grade:'B',timeframe:'H1',outcome:'loss',pnl_r:-1}],equity_curve:[{cum_r:1.5},{cum_r:0.5},{cum_r:4.5}]};
(async()=>{const browser=await chromium.launch({...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{}),headless:true,args:['--no-sandbox']});let checks=[],errors=[];
function check(v,label){checks.push({label,pass:!!v});if(!v)throw Error(label)}
for(const theme of ['light','dark']){
 let mode='ready',requests=[],release=[],pf= null,missingGenerated=false;
 const c=await browser.newContext({colorScheme:theme,viewport:{width:390,height:844},reducedMotion:'reduce'});
 await c.addInitScript(()=>{const NativeDate=Date,stamp=NativeDate.parse('2026-10-31T06:30:00Z');window.Date=class extends NativeDate{constructor(...a){super(...(a.length?a:[stamp]))}static now(){return stamp}};const i=window.setInterval;window.__ivs=[];window.setInterval=(...a)=>{const id=i(...a);__ivs.push(id);return id}});
 await c.route('**/*',async r=>{const u=new URL(r.request().url());if(u.pathname.startsWith('/api/')){
  requests.push({url:u.pathname,method:r.request().method()});let data,status=200;
  if(u.pathname==='/api/db/backtest'){
   if(mode==='slow'){await new Promise(resolve=>release.push(resolve));data={...fixture,profit_factor:pf};}
   else if(mode==='empty')data={ready:false,total:0,message:'No setups stored yet. This is not a zero-performance result.'};
   else if(mode==='pending')data={ready:false,total:5,pending:5,message:'5 setups stored; no completed win/loss outcomes yet.'};
   else if(mode==='error'){status=503;data={ready:false,error:'Synthetic database unavailable'};}
   else if(mode==='http'){status=500;data=fixture;}
   else if(mode==='malformed')data={...fixture,win_rate:'58.3'};
   else if(mode==='badnested')data={...fixture,by_grade:{A:{total:2,win_rate:'<img>',total_r:1}}};
   else if(mode==='badobservation')data={...fixture,recent_trades:[{...fixture.recent_trades[0],pnl_r:'<img src=x onerror=alert(1)>'}]};
   else if(mode==='long')data={ready:false,error:'Literal <img src=x onerror=alert(1)> — '+ 'LONG_'.repeat(70)};
   else if(mode==='badjson')return r.fulfill({status:200,contentType:'application/json',body:'not JSON'});
   else data={...fixture,profit_factor:pf};
   if(missingGenerated&&data)delete data.generated;
  }else data={ready:false,connected:false,error:'Synthetic live feed unavailable',running:false};
  return r.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
 }
 const f=path.join(ROOT,u.pathname==='/'?'dashboard.html':u.pathname);if(!f.startsWith(ROOT)||!fs.existsSync(f)||!fs.statSync(f).isFile())return r.fulfill({status:404,body:''});return r.fulfill({status:200,contentType:({'.html':'text/html','.js':'text/javascript','.css':'text/css'})[path.extname(f)]||'text/plain',body:fs.readFileSync(f)});
 });
 const p=await c.newPage();p.on('pageerror',e=>errors.push(e.message));await p.goto('http://127.0.0.1:8765/',{waitUntil:'networkidle'});await p.evaluate(()=>__ivs.forEach(clearInterval));await p.locator('#overview-tab-backtest').click();
 const state=async expected=>p.waitForFunction(x=>document.getElementById('tab-backtest').dataset.resultsState===x,expected);
 await state('ready');await p.waitForFunction(()=>!!window.Chart);await p.evaluate(()=>{Chart.defaults.animation=false;if(btEqChart){btEqChart.stop();btEqChart.update('none')}});check(await p.locator('#bt-data').isVisible(),`${theme}: startup snapshot visible despite unavailable live feed`);
 check(await p.locator('#btv-pf').textContent()==='Not defined',`${theme}: null profit factor is not zero`);
 const values=await p.locator('[id^="btv-"]').allTextContents();check(JSON.stringify(values)===JSON.stringify(['58.3%','+4.50R','Not defined','+0.38R','12','+1.80R','-2.50R']),`${theme}: numeric renderer outputs preserved`);
 check(await p.locator('#bt-grade-section .bt-stat').count()===2,`${theme}: existing grade data displayed`);check(await p.locator('#bt-tf-section .bt-stat').count()===4,`${theme}: existing timeframe data displayed`);check(await p.locator('#bt-trades-list .bt-strat-row').count()===2,`${theme}: recent observations displayed`);
 check((await p.locator('#bt-strat-list').textContent()).includes('complete long name'),`${theme}: complete strategy name`);check((await p.locator('#bt-trades-list').textContent()).includes('complete long name'),`${theme}: complete observation name`);check((await p.locator('#bt-trades-list').textContent()).includes('Grade A'),`${theme}: observation grade labelled`);check((await p.locator('#bt-trades-list').textContent()).includes('Win · +1.5R'),`${theme}: outcome labelled beyond color`);check(await p.locator('#bt-data img').count()===0,`${theme}: literal research text does not inject HTML`);check(!await p.locator('#bt-mc-block').isVisible(),`${theme}: absent Monte Carlo block hidden`);
 const uiBefore=await p.evaluate(()=>JSON.stringify({tf:G.cTF,filter:G.aTF,strat:G.aStrat,signals:G.signals,opps:G.opportunities}));
 for(const width of [320,390,650,1100,1440]){
  await p.setViewportSize({width,height:width<=650?844:1000});await p.waitForTimeout(200);
  await p.locator('#bt-header').evaluate(e=>e.scrollIntoView({block:'start'}));
  check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`${theme}/${width}: no page overflow`);
  if(!await p.locator('#tab-backtest').evaluate(e=>e.scrollWidth<=e.clientWidth+1)){console.log(await p.locator('#tab-backtest').evaluate(e=>[e,...e.querySelectorAll('*')].filter(x=>x.scrollWidth>x.clientWidth+1).map(x=>({id:x.id,cls:x.className,cw:x.clientWidth,sw:x.scrollWidth})).slice(0,25)));await p.screenshot({path:OUT+'/failure.png'});}
  check(await p.locator('#tab-backtest').evaluate(e=>e.scrollWidth<=e.clientWidth+1),`${theme}/${width}: no panel overflow`);
  for(const id of ['bt-summary-grid','bt-grade-section','bt-tf-section','bt-strat-list','bt-trades-list']){
   const sel=id==='bt-summary-grid'?'.'+id:'#'+id;check(await p.locator(sel).evaluate(e=>e.scrollWidth<=e.clientWidth+1),`${theme}/${width}: ${id} contained`);
  }
  check((await p.locator('#bt-run-btn').boundingBox()).height>=44,`${theme}/${width}: refresh target at least 44px`);
  check(await p.locator('#btv-wr').evaluate(e=>parseFloat(getComputedStyle(e).fontSize)>=24),`${theme}/${width}: clear metric hierarchy`);
  if(width===390){await p.screenshot({path:`${OUT}/${theme}-ready-mobile-top.png`});await p.locator('#bt-strat-list').evaluate(e=>e.scrollIntoView({block:'start'}));await p.screenshot({path:`${OUT}/${theme}-breakdowns-mobile.png`});await p.locator('#bt-trades-list').evaluate(e=>e.scrollIntoView({block:'start'}));await p.screenshot({path:`${OUT}/${theme}-recent-mobile.png`});}
  if(width===1440){await p.locator('#bt-header').evaluate(e=>e.scrollIntoView({block:'start'}));await p.locator('#right').screenshot({path:`${OUT}/${theme}-ready-desktop-sidebar.png`});await p.locator('#bt-data').evaluate(e=>e.scrollIntoView({block:'start'}));check(await p.locator('#bt-data').evaluate(d=>{const b=d.getBoundingClientRect(),r=document.getElementById('right').getBoundingClientRect(),t=document.querySelector('.rpanel-tabs').getBoundingClientRect();return b.top>=t.bottom-1&&b.top<r.bottom-100}),`${theme}: desktop metrics visible below sticky tabs`);await p.locator('#right').screenshot({path:`${OUT}/${theme}-metrics-desktop-sidebar.png`});}
 }
 await p.setViewportSize({width:390,height:844});
 for(const [m,expected] of [['error','unavailable'],['empty','empty'],['pending','empty'],['http','unavailable'],['malformed','unavailable'],['badnested','unavailable'],['badobservation','unavailable'],['badjson','unavailable']]){
  mode=m;await p.evaluate(()=>btLoadResults());await state(expected);check(!await p.locator('#bt-data').isVisible(),`${theme}/${m}: old metrics hidden`);check(await p.locator('#bt-idle').isVisible(),`${theme}/${m}: state message visible`);check(!await p.locator('#bt-run-btn').isDisabled(),`${theme}/${m}: retry available`);check(await p.locator('#bt-results').getAttribute('aria-busy')==='false',`${theme}/${m}: no stuck busy state`);
  await p.locator('#bt-header').evaluate(e=>e.scrollIntoView({block:'start'}));if(['error','empty'].includes(m))await p.screenshot({path:`${OUT}/${theme}-${m}-mobile.png`});
 }
 mode='slow';const calls=requests.filter(x=>x.url==='/api/db/backtest').length;
 check(await p.evaluate(()=>{window.__p1=btLoadResults();return __p1===btLoadResults()}),`${theme}: duplicate refresh shares one promise`);await state('loading');await p.waitForTimeout(50);
 check(requests.filter(x=>x.url==='/api/db/backtest').length===calls+1,`${theme}: duplicate refresh sends one GET`);check(await p.locator('#bt-run-btn').isDisabled(),`${theme}: loading disables repeated clicks`);check(!await p.locator('#bt-data').isVisible(),`${theme}: loading hides old snapshot`);check(await p.locator('#bt-results').getAttribute('aria-busy')==='true',`${theme}: loading announces busy`);
 await p.locator('#bt-header').evaluate(e=>e.scrollIntoView({block:'start'}));await p.screenshot({path:`${OUT}/${theme}-loading-mobile.png`});await p.locator('#overview-tab-radar').focus();release.splice(0).forEach(f=>f());await p.evaluate(()=>__p1);await state('ready');check(await p.locator('#overview-tab-radar').evaluate(e=>document.activeElement===e),`${theme}: refresh completion never steals moved focus`);
 for(const x of [0,1.25]){mode='ready';pf=x;await p.evaluate(()=>btLoadResults());check(await p.locator('#btv-pf').textContent()===x.toFixed(2),`${theme}: valid profit factor ${x} retained`);}
 missingGenerated=true;await p.evaluate(()=>btLoadResults());check((await p.locator('#bt-generated').textContent()).includes('not supplied'),`${theme}: missing generated timestamp does not retain old time`);missingGenerated=false;
 mode='long';await p.evaluate(()=>btLoadResults());check(await p.locator('#bt-idle img').count()===0,`${theme}: error text cannot inject HTML`);check(await p.locator('#tab-backtest').evaluate(e=>e.scrollWidth<=e.clientWidth+1),`${theme}: long error wraps`);await p.locator('#bt-header').evaluate(e=>e.scrollIntoView({block:'start'}));await p.screenshot({path:`${OUT}/${theme}-long-error-mobile.png`});
 // Short timeout supplied to the test controller only; production keeps six seconds.
 await p.evaluate(()=>{btSavedResultsLoader=XauStoredOutcomes.createLoader({timeoutMs:50,request:(_,o)=>new Promise((r,j)=>o.signal.addEventListener('abort',()=>j(Object.assign(Error('timeout'),{name:'AbortError'})))),view:btSetResultsView,render:btPresentResults})});
 await p.evaluate(()=>btLoadResults());check((await p.locator('#bt-state-detail').textContent()).includes('timed out'),`${theme}: timeout state and recovery action`);
 check(await p.evaluate(()=>JSON.stringify({tf:G.cTF,filter:G.aTF,strat:G.aStrat,signals:G.signals,opps:G.opportunities}))===uiBefore,`${theme}: research state unchanged by refresh`);
 check(requests.every(x=>x.method==='GET'),`${theme}: only read requests sent`);
 // Rendered text contrast, normalized through a canvas for color-mix tokens.
 mode='ready';pf=null;await p.evaluate(()=>{btSavedResultsLoader=null});await p.evaluate(()=>btLoadResults());await state('ready');
 const pairs=await p.evaluate(()=>{const ctx=document.createElement('canvas').getContext('2d');const rgb=c=>{ctx.clearRect(0,0,1,1);ctx.fillStyle=c;ctx.fillRect(0,0,1,1);return [...ctx.getImageData(0,0,1,1).data].slice(0,3)};return ['#stored-outcomes-heading','#bt-header p','.bt-scope-note','#bt-view-status','.bt-card-label','#btv-wr','#btv-pf','.bt-card-sub','#bt-run-btn'].map(sel=>{const e=document.querySelector(sel),s=getComputedStyle(e);let n=e,bg=s.backgroundColor;while(bg==='rgba(0, 0, 0, 0)'&&n.parentElement){n=n.parentElement;bg=getComputedStyle(n).backgroundColor}return {selector:sel,fg:rgb(s.color),bg:rgb(bg),font:s.fontSize}})});
 const lum=rgb=>rgb.map(x=>x/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4).reduce((s,x,i)=>s+x*[.2126,.7152,.0722][i],0);
 for(const x of pairs){const a=lum(x.fg),b=lum(x.bg);x.ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);check(x.ratio>=4.5,`${theme}: text contrast ${x.selector}`);check(parseFloat(x.font)>=14,`${theme}: text size floor ${x.selector}`)}fs.writeFileSync(`${OUT}/${theme}-contrast.json`,JSON.stringify(pairs,null,2));
 const fallback=await c.newPage();await fallback.route('**/static/stored_outcomes.js',r=>r.fulfill({status:404,body:''}));await fallback.goto('http://127.0.0.1:8765/',{waitUntil:'networkidle'});await fallback.evaluate(()=>__ivs.forEach(clearInterval));await fallback.locator('#overview-tab-backtest').click();check(!await fallback.locator('#bt-data').isVisible(),`${theme}: helper failure never exposes metrics`);check((await fallback.locator('#bt-state-detail').textContent()).includes('helper'),`${theme}: helper failure explained`);await fallback.locator('#overview-tab-radar').click();check(await fallback.locator('#tab-radar').isVisible(),`${theme}: helper failure does not break navigation`);await fallback.close();
 await c.close();
}
check(errors.length===0,'no page script errors');fs.writeFileSync(`${OUT}/results.json`,JSON.stringify({root:ROOT,assertionCount:checks.length,failed:checks.filter(x=>!x.pass),checks,pageErrors:errors},null,2));await browser.close();console.log(JSON.stringify({assertions:checks.length,failed:checks.filter(x=>!x.pass),pageErrors:errors}));process.exit(0);
})().catch(e=>{console.error(e.stack);process.exit(1)});
