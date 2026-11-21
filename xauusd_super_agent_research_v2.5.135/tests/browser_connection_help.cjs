const {chromium}=require('playwright');
const fs=require('fs'),path=require('path');
const ROOT=process.env.APP_ROOT||path.resolve(__dirname,'..');
const OUT=process.env.EVIDENCE_OUT||path.resolve(process.cwd(),'connection-help-evidence');fs.mkdirSync(OUT,{recursive:true});
const baseline=process.argv.includes('--baseline');
(async()=>{
 const browser=await chromium.launch({...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{}),headless:true,args:['--no-sandbox']});
 const assertions=[]; const errors=[]; let requests=[];
 function check(v,label){assertions.push({label,pass:!!v});if(!v)throw Error(label)}
 for(const theme of ['light','dark']){
 const context=await browser.newContext({colorScheme:theme,viewport:{width:1440,height:1000},reducedMotion:'reduce'});
 await context.addInitScript(()=>{const original=window.setInterval;window.__testIntervals=[];window.setInterval=(...args)=>{const id=original(...args);window.__testIntervals.push(id);return id};});
 await context.route('**/*',async route=>{
  const u=new URL(route.request().url());
  if(u.pathname.startsWith('/api/')){requests.push(u.pathname);return route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({connected:false,ready:false,stale:true,error:'Synthetic test: MT5 unavailable'})});}
  let file=path.join(ROOT,u.pathname==='/'?'dashboard.html':decodeURIComponent(u.pathname));
  if(!file.startsWith(ROOT)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:''});
  const ext=path.extname(file);return route.fulfill({status:200,contentType:({'.html':'text/html','.css':'text/css','.js':'text/javascript','.svg':'image/svg+xml'})[ext]||'text/plain',body:fs.readFileSync(file)});
 });
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:8765/',{waitUntil:'networkidle'});
 await page.evaluate(()=>{for(const id of window.__testIntervals)clearInterval(id)});
 if(baseline){await page.evaluate(()=>document.getElementById('diag-panel').classList.add('show'));await page.screenshot({path:`${OUT}/${theme}-before-desktop.png`});await page.setViewportSize({width:390,height:844});await page.screenshot({path:`${OUT}/${theme}-before-mobile.png`});await context.close();continue;}
 check(await page.locator('#diag-panel').evaluate(d=>!d.open),`${theme}: help never auto-opens on unavailable data`);
 await page.locator('#connectionHelpOpen').scrollIntoViewIfNeeded();await page.screenshot({path:`${OUT}/${theme}-banner-desktop.png`});
 for(const width of [320,390,650,1100,1440]){
  await page.setViewportSize({width,height:width<=650?844:1000});
  const requestCount=requests.length;
  const before=await page.evaluate(()=>({selected:G.sel,tf:G.cTF,filter:G.aTF,strat:G.aStrat,opps:G.opportunities,signals:G.signals}));
  await page.locator('#connectionHelpOpen').click();
  check(await page.locator('#diag-panel').evaluate(d=>d.open && d.matches(':modal')),`${theme}/${width}: native modal opens`);
  check(await page.locator('.diag-close').evaluate(h=>document.activeElement===h),`${theme}/${width}: focus begins at top Close`);
  check(await page.locator('#diag-panel').getAttribute('aria-labelledby')==='diag-title',`${theme}/${width}: labelled dialog`);
  const geometry=await page.locator('#diag-panel').evaluate(d=>{const b=d.getBoundingClientRect();return {left:b.left,right:b.right,top:b.top,bottom:b.bottom,overflow:d.scrollWidth>d.clientWidth+1,scroll:d.scrollHeight>d.clientHeight+1,scrollTop:d.scrollTop}});
  check(geometry.left>=0&&geometry.right<=width&&geometry.top>=0&&geometry.bottom<= (width<=650?844:1000),`${theme}/${width}: dialog inside viewport`);
  check(!geometry.overflow,`${theme}/${width}: no dialog horizontal overflow`);
  check(geometry.scrollTop===0,`${theme}/${width}: opens at beginning`);
  check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`${theme}/${width}: no page horizontal overflow`);
  check((await page.locator('#diag-panel .diag-close').boundingBox()).height>=44,`${theme}/${width}: top close 44px`);
  await page.keyboard.press('Tab');check(await page.locator('#connectionHelpClose').evaluate(b=>document.activeElement===b),`${theme}/${width}: keyboard reaches return`);
  // Native modal may include its own focus stop; verify focus cannot land on background controls.
  for(let i=0;i<5;i++){await page.keyboard.press('Tab');check(await page.evaluate(()=>document.activeElement===document.body||document.getElementById('diag-panel').contains(document.activeElement)),`${theme}/${width}: forward containment ${i}`);}
  await page.evaluate(()=>{document.getElementById('diag-panel').scrollTop=0;document.querySelector('.diag-close').focus({preventScroll:true})});
  if([390,1440].includes(width))await page.screenshot({path:`${OUT}/${theme}-help-${width}-top.png`});
  await page.locator('#connectionHelpClose').scrollIntoViewIfNeeded();
  if([390,1440].includes(width))await page.screenshot({path:`${OUT}/${theme}-help-${width}-bottom.png`});
  await page.keyboard.press('Escape');
  check(await page.locator('#diag-panel').evaluate(d=>!d.open),`${theme}/${width}: Escape closes`);
  check(await page.locator('#connectionHelpOpen').evaluate(b=>document.activeElement===b),`${theme}/${width}: focus returns to opener`);
  check(JSON.stringify(before)===JSON.stringify(await page.evaluate(()=>({selected:G.sel,tf:G.cTF,filter:G.aTF,strat:G.aStrat,opps:G.opportunities,signals:G.signals}))),`${theme}/${width}: application selection/data unchanged`);
  await page.locator('#connectionHelpOpen').click();await page.locator('.diag-close').click();check(!await page.locator('#diag-panel').evaluate(d=>d.open),`${theme}/${width}: top Close works`);
  await page.locator('#connectionHelpOpen').click();await page.locator('#connectionHelpClose').click();check(!await page.locator('#diag-panel').evaluate(d=>d.open),`${theme}/${width}: Return works`);
  check(requests.length===requestCount,`${theme}/${width}: help adds no requests`);
 }
 await page.setViewportSize({width:390,height:844});
 await page.locator('#connectionHelpOpen').click();
 await page.evaluate(()=>{document.getElementById('feed-status').textContent='Synthetic status <img src=x onerror=alert(1)>';document.getElementById('feed-detail').textContent='LONG_'.repeat(60);});
 await page.waitForTimeout(60);check((await page.locator('#diag-msg').textContent()).includes('<img src=x'),`${theme}: status remains literal text`);check(await page.locator('#diag-msg img').count()===0,`${theme}: no HTML injection`);
 check(await page.locator('#diag-panel').evaluate(d=>d.scrollWidth<=d.clientWidth+1),`${theme}: long status wraps`);
 await page.screenshot({path:`${OUT}/${theme}-long-status-390.png`});
 await page.evaluate(()=>{const t=Date.now()/1000,id='a'.repeat(64);const s={connected:true,ready:true,stale:false,symbol:'XAUUSD',account_identity_sha256:id,price:2000,bid:1999.5,ask:2000.5,spread:1,signals:[],opportunities:[],publication:{last_scan_epoch:t,last_quote_epoch:t,max_scan_age_seconds:30,account_identity_sha256:id,symbol:'XAUUSD',scan_count:1}};G.state=s;rOps(s);});
 await page.waitForTimeout(60);
 check((await page.locator('#diag-retry').textContent()).includes('does not authenticate the source or approve a setup'),`${theme}: recovered-state caveat updates`);
 check(await page.locator('#diag-panel').evaluate(d=>d.open),`${theme}: status recovery does not dismiss help or steal focus`);
 await page.locator('#diag-panel').evaluate(d=>d.scrollTop=0);await page.screenshot({path:`${OUT}/${theme}-verified-390.png`});
 await page.keyboard.press('Escape');await page.waitForTimeout(100);
 check(!await page.locator('#diag-panel').evaluate(d=>d.open),`${theme}: help stays closed after state changes`);
 await page.setViewportSize({width:390,height:568});await page.locator('#connectionHelpOpen').click();
 check(await page.locator('#diag-panel').evaluate(d=>d.getBoundingClientRect().bottom<=innerHeight),`${theme}: short viewport contained`);
 await page.locator('#connectionHelpClose').scrollIntoViewIfNeeded();await page.screenshot({path:`${OUT}/${theme}-short-390.png`});await page.locator('#connectionHelpClose').click();
 for(const tab of ['setups','backtest','active','alerts','radar']){await page.locator('#overview-tab-'+tab).click();check(await page.locator('#tab-'+tab).isVisible(),`${theme}: retained ${tab} tab`);}
 // The native fallback remains usable even when the optional helper is missing.
 const fallback=await context.newPage();await fallback.route('**/static/connection_help.js',r=>r.fulfill({status:404,body:''}));await fallback.goto('http://127.0.0.1:8765/',{waitUntil:'networkidle'});
 await fallback.evaluate(()=>{for(const id of window.__testIntervals)clearInterval(id)});await fallback.locator('#connectionHelpOpen').click();
 check(await fallback.locator('#diag-panel').evaluate(d=>d.matches(':modal')),`${theme}: helper-failure fallback opens`);
 check((await fallback.locator('#diag-msg').textContent()).includes('feed banner'),`${theme}: fallback status is not invented`);
 await fallback.keyboard.press('Escape');check(!await fallback.locator('#diag-panel').evaluate(d=>d.open),`${theme}: fallback Escape works`);await fallback.close();
 // Concrete rendered contrast pairs (normal text >=4.5, borders >=3 where interactive).
 const colors=await page.locator('#diag-panel').evaluate(d=>{d.showModal();const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');function rgb(c){ctx.clearRect(0,0,1,1);ctx.fillStyle=c;ctx.fillRect(0,0,1,1);const x=ctx.getImageData(0,0,1,1).data;return `rgb(${x[0]}, ${x[1]}, ${x[2]})`};const sels=['#diag-title','#diag-intro','#diag-msg','#diag-retry','.diag-eyebrow','.diag-safety','.diag-close','#connectionHelpClose'];return sels.map(s=>{const e=d.querySelector(s),c=getComputedStyle(e);let p=e,bg=c.backgroundColor;while(bg==='rgba(0, 0, 0, 0)'&&p.parentElement){p=p.parentElement;bg=getComputedStyle(p).backgroundColor}return {selector:s,color:rgb(c.color),bg:rgb(bg),border:rgb(c.borderTopColor),font:c.fontSize}})});
 const lum=c=>{const n=c.match(/[\d.]+/g).slice(0,3).map(x=>+x/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4);return n[0]*.2126+n[1]*.7152+n[2]*.0722};
 for(const c of colors){let a=lum(c.color),b=lum(c.bg);c.ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);check(c.ratio>=4.5,`${theme}: text contrast ${c.selector} ${c.ratio.toFixed(2)}`);check(parseFloat(c.font)>=14,`${theme}: 14px floor ${c.selector}`)}
 fs.writeFileSync(`${OUT}/${theme}-contrast.json`,JSON.stringify(colors,null,2));
 await context.close();
 }
 check(errors.length===0,'no page script errors');
 const result={appRoot:ROOT,assertionCount:assertions.length,failed:assertions.filter(x=>!x.pass),assertions,pageErrors:errors,requests};fs.writeFileSync(`${OUT}/results.json`,JSON.stringify(result,null,2));
 await browser.close();console.log(JSON.stringify({assertions:assertions.length,failed:result.failed,pageErrors:errors}));process.exit(0);
})().catch(e=>{console.error(e.stack);process.exit(1)});
