/* Real local launcher, synthetic provider: precision, security policy and UX. */
const {chromium}=require('playwright'), {spawn}=require('child_process'), readline=require('readline'), assert=require('assert/strict'), path=require('path'), fs=require('fs');
const out=process.argv[3]||process.env.EVIDENCE_OUT||'/data/test_outputs';fs.mkdirSync(out,{recursive:true});
const shot=name=>path.join(out,name);
(async()=>{
 const launcher=spawn('python3',['-u',path.join(__dirname,'../serve_browser.py'),'--no-browser']);
 const line=await new Promise((resolve,reject)=>{const r=readline.createInterface({input:launcher.stdout});r.once('line',resolve);launcher.once('error',reject)});
 const match=line.match(/^Research dashboard: (http:\/\/127\.0\.0\.1:\d+\/)$/);assert(match,line);
 const b=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
 try {for (const theme of ['light','dark']) for(const width of [390,1280]) {
  const context=await b.newContext({viewport:{width,height:900},colorScheme:theme,reducedMotion:'reduce'}),p=await context.newPage();let mode='fine', errors=[];
  p.on('pageerror',e=>errors.push(e.message));p.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
  await p.route('https://xaus.com/api/v1/**',async r=>{const now=Date.now(),iso=new Date(now-1000).toISOString();let prices=mode==='fine'?[3000.001,3000.002]:mode==='tiny'?[3000.000000001,3000.000000002]:mode==='down'?[3000.002,3000.001]:mode==='flat'?[3000,3000]:[3000,3001];
   const spot={spot_usd_oz:3000,updated_at:iso,data_state:{status:mode==='stale'?'stale':'fresh',as_of:iso},xau:{currency:'USD',unit:'troy_oz'}};
   const history={symbol:'xau',currency:'USD',unit:'troy_oz',updated_at:iso,data_state:{status:'fresh'},points:prices.map((v,i)=>({t:Math.floor((now-301000+i*300000)/1000),p:v}))};
   await r.fulfill({json:r.request().url().includes('/spot')?spot:history}); });
  await p.goto(match[1]);await p.waitForFunction(()=>document.querySelector('#status').textContent==='Recent'&&!document.querySelector('#refresh').disabled);
  assert.equal(await p.locator('#range').innerText(),'$3,000.001 – $3,000.002');assert.equal(await p.locator('#change').innerText(),'<0.01%');assert.match(await p.locator('#change-note').innerText(),/Increase/);assert.match(await p.locator('#table-precision').textContent(),/3 decimal/);
  const [download]=await Promise.all([p.waitForEvent('download'),p.locator('#download').click()]);assert.match(download.suggestedFilename(),/^xauusd-reference-samples-24h\.csv$/);
  await p.locator('summary').click();assert.match(await p.locator('#rows').innerText(),/3,000\.001/);assert.match(await p.locator('#chart').getAttribute('aria-label'),/3 decimal/);
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await p.screenshot({path:shot(`ux-${theme}-${width}.png`),fullPage:true});
  mode='tiny';await p.locator('#refresh').click();await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);assert.match(await p.locator('#table-precision').textContent(),/may appear identical/);assert.match(await p.locator('#series-info').textContent(),/may merge/);assert(await p.locator('#download').isEnabled());
  mode='down';await p.locator('#refresh').click();await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);assert.equal(await p.locator('#change').innerText(),'<0.01%');assert.match(await p.locator('#change-note').innerText(),/Decrease/);
  mode='flat';await p.locator('#refresh').click();await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);assert.equal(await p.locator('#change').innerText(),'0.00%');
  mode='stale';await p.locator('#refresh').click();await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);assert.equal(await p.locator('#price').innerText(),'—');assert(await p.locator('#download').isDisabled());
  await p.screenshot({path:shot(`ux-stale-${theme}-${width}.png`),fullPage:true});
  assert.deepEqual(errors,[],errors.join('\n'));await context.close();
 } console.log('PASS real launcher CSP, precision, narrow/wide, light/dark and stale/recovery states');}
 finally {await b.close();launcher.kill();}
})().catch(e=>{console.error(e);process.exit(1)});
