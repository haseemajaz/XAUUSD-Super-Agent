/* Run with Playwright installed, with the browser edition served on localhost:8766. */
const { chromium } = require('playwright');
const assert = require('assert/strict');
const fs = require('fs'), path = require('path');
const out = process.argv[3] || process.env.EVIDENCE_OUT || '/data';
fs.mkdirSync(out, {recursive:true});
const shot = name => path.join(out, name);
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/local/bin/chromium',args:['--no-sandbox']});let checks=0;
 const check=(actual,expected)=>{assert.equal(actual,expected);checks++};
 for(const width of [390,1280]) for(const theme of ['light','dark']){
  const ctx=await browser.newContext({viewport:{width,height:900},colorScheme:theme,acceptDownloads:true});const page=await ctx.newPage();let mode='fresh';const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('https://xaus.com/api/v1/**',async route=>{let now=Date.now(),url=route.request().url(),isSpot=url.includes('/spot');if(mode==='rate')return route.fulfill({status:429,body:''});if(mode==='fail')return route.fulfill({status:503,body:''});const points=Array.from({length:100},(_,i)=>({t:Math.floor((now-(99-i)*300000)/1000),p:2980+i}));if(mode==='conflict')points.push({t:points[0].t,p:1});const body=isSpot?{spot_usd_oz:3000,updated_at:new Date(now).toISOString(),data_state:{status:mode==='stale'?'stale':'fresh',as_of:new Date(mode==='future'?now+60000:now).toISOString()}}:{data_state:{status:'fresh'},points};return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});});
  await page.goto('http://127.0.0.1:8766/',{waitUntil:'networkidle'});await page.waitForFunction(()=>document.querySelector('#status').textContent==='Recent');check(await page.locator('#price').innerText(),'$3,000.00');check(await page.locator('#chart-empty').isHidden(),true);check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);check(await page.locator('#rows tr').count(),100);check(await page.locator('[data-hours="24"]').getAttribute('aria-pressed'),'true');
  await page.screenshot({path:shot(`v2-${theme}-${width}.png`),fullPage:true});
  await page.locator('[data-hours="1"]').click();check(await page.locator('[data-hours="1"]').getAttribute('aria-pressed'),'true');check(await page.locator('#average').innerText(),'—');check(await page.locator('#rows tr').count(),12);check(await page.locator('#download').isEnabled(),true);
  const [download]=await Promise.all([page.waitForEvent('download'),page.locator('#download').click()]);const fs=require('fs');const path=await download.path();const csv=fs.readFileSync(path,'utf8');check(csv.split('\n').length,14);check(csv.startsWith('timestamp_utc,reference_usd_per_troy_oz'),true);
  await page.locator('summary').click();check(await page.locator('.data-details').getAttribute('open'),'');await page.screenshot({path:shot(`v2-expanded-${theme}-${width}.png`),fullPage:true});
  await page.locator('#refresh').click();await page.waitForFunction(()=>!document.querySelector('#refresh').disabled);check(await page.locator('[data-hours="1"]').getAttribute('aria-pressed'),'true');check(await page.locator('.data-details').getAttribute('open'),'');
  mode='conflict';await page.locator('#refresh').click();await page.waitForFunction(()=>!document.querySelector('#refresh').disabled);check(await page.locator('#range').innerText(),'—');check((await page.locator('#coverage').innerText()).includes('Conflicting'),true);check(await page.locator('#download').isDisabled(),true);
  mode='stale';await page.locator('#refresh').click();await page.waitForFunction(()=>!document.querySelector('#refresh').disabled);check(await page.locator('#status').innerText(),'Unavailable / stale');check(await page.locator('#price').innerText(),'—');check(await page.locator('#chart-empty').isVisible(),true);await page.screenshot({path:shot(`v2-stale-${theme}-${width}.png`),fullPage:true});
  mode='future';await page.locator('#refresh').click();await page.waitForFunction(()=>!document.querySelector('#refresh').disabled);check(await page.locator('#status').innerText(),'Unavailable / stale');
  mode='rate';await page.locator('#refresh').click();await page.waitForFunction(()=>!document.querySelector('#refresh').disabled);check((await page.locator('#price-detail').innerText()).includes('rate limit'),true);
  mode='fresh';await page.locator('#refresh').click();await page.waitForFunction(()=>!document.querySelector('#refresh').disabled);check(await page.locator('#status').innerText(),'Recent');check(await page.locator('#download').isEnabled(),true);await page.evaluate(()=>dispatchEvent(new Event('offline')));check(await page.locator('#price').innerText(),'—');check(await page.locator('#download').isDisabled(),true);await page.evaluate(()=>dispatchEvent(new Event('online')));await page.waitForFunction(()=>!document.querySelector('#refresh').disabled);check(await page.locator('#status').innerText(),'Recent');check(await page.locator('[data-hours="1"]').getAttribute('aria-pressed'),'true');check(errors.length,0);
  await ctx.close();
 }
 await browser.close();console.log(`PASS ${checks} browser checks across light/dark and 390/1280px (synthetic feed)`);
})().catch(e=>{console.error(e);process.exit(1)});
