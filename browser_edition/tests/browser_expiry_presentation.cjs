/* Synthetic provider; checks time-based expiry without waiting in real time. */
const {chromium}=require('playwright'),path=require('path'),fs=require('fs'),assert=require('assert/strict');
const root=process.argv[2],out=process.argv[3];fs.mkdirSync(out,{recursive:true});
(async()=>{const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/local/bin/chromium',args:['--no-sandbox']});let checks=0;const ok=(x,m)=>{assert.ok(x,m);checks++};try{
 for(const width of [390,1280])for(const theme of ['light','dark']){
  const ctx=await browser.newContext({viewport:{width,height:900},colorScheme:theme});const page=await ctx.newPage();let errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{const now=Date.now;window.__offset=0;Date.now=()=>now()+window.__offset;const interval=window.setInterval;window.__expiry=null;window.setInterval=(fn,delay,...rest)=>{if(delay===10000)window.__expiry=fn;return interval(fn,delay,...rest)}});
  await page.route('http://127.0.0.1:8766/**',r=>{const u=new URL(r.request().url()),f=path.join(root,u.pathname==='/'?'index.html':u.pathname);return fs.existsSync(f)?r.fulfill({path:f}):r.fulfill({status:404})});
  await page.route('https://xaus.com/api/v1/**',r=>{const now=Date.now()-1000,stamp=new Date(now).toISOString(),spot=r.request().url().includes('/spot');const body=spot?{spot_usd_oz:3000,updated_at:stamp,data_state:{status:'fresh',as_of:stamp}}:{data_state:{status:'fresh'},points:[{t:Math.floor(now/1000),p:3001}]};return r.fulfill({json:body})});
  await page.goto('http://127.0.0.1:8766/');await page.waitForFunction(()=>!document.querySelector('#refresh').disabled);ok(await page.locator('#status').innerText()==='Recent','initial recent');ok(await page.locator('#asof').innerText()!=='—','recent timestamp visible');ok(await page.locator('#price').innerText()!=='—','price visible');
  await page.evaluate(()=>{window.__offset=301000;window.__expiry()});ok(await page.locator('#status').innerText()==='Unavailable / stale','expired');ok(await page.locator('#price').innerText()==='—','expired price hidden');ok(await page.locator('#asof').innerText()==='—','expired as-of hidden');ok(await page.locator('#download').isDisabled(),'history export gated');ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'no page overflow');await page.locator('#market').screenshot({path:path.join(out,`expiry-${theme}-${width}.png`)});ok(errors.length===0,'no page errors');await ctx.close();
 }
 console.log(`${checks} browser expiry checks PASS`);
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
