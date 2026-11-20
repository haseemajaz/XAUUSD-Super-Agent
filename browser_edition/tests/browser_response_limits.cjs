/* Streaming and timestamp regression: synthetic data, no external requests. */
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert/strict');
const root=process.argv[2],out=process.argv[3];fs.mkdirSync(out,{recursive:true});
(async()=>{let checks=0;const ok=(v,m)=>{assert.ok(v,m);checks++};const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/local/bin/chromium',args:['--no-sandbox']});try{
for(const theme of ['light','dark'])for(const width of [390,1280]){
 const ctx=await browser.newContext({viewport:{width,height:900},colorScheme:theme,locale:'en-US',timezoneId:'Asia/Karachi',acceptDownloads:true,reducedMotion:'reduce'}),p=await ctx.newPage();p.setDefaultTimeout(10000);const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await ctx.addInitScript(()=>{
  window.__mode='normal';window.__produced={};window.__cancel=0;const original=window.fetch;
  window.fetch=async (url,opts)=>{
   if(!String(url).startsWith('https://xaus.com/'))return original(url,opts);
   const kind=String(url).includes('/spot')?'spot':'history',now=Date.now(),t=Math.floor((now-2000)/1000),stamp=new Date(now-20).toISOString(),encoder=new TextEncoder();
   let data=kind==='spot'?{spot_usd_oz:3000,updated_at:stamp,xau:{currency:'USD',unit:'troy_oz'},data_state:{status:'fresh',as_of:stamp}}:{symbol:'xau',currency:'USD',unit:'troy_oz',updated_at:stamp,data_state:{status:'fresh'},points:[{t:t-60,p:2999},{t:t+.1,p:3001.123456},{t:t+.9,p:3002},{t:t+.0001,p:3111},{t:t+.0002,p:3222}]};
   const mode=window.__mode;let bytes;if(mode==='history-empty-body'&&kind==='history')return new Response(null,{status:200});
   if((mode==='spot-big'&&kind==='spot')||(mode==='history-big'&&kind==='history')||(mode==='history-exact'&&kind==='history')||(mode==='history-plus-one'&&kind==='history')){
    data.padding='';let base=JSON.stringify(data),limit=2*1024*1024,target=mode==='history-exact'?limit:mode==='history-plus-one'?limit+1:limit*3;data.padding='x'.repeat(target-base.length);bytes=encoder.encode(JSON.stringify(data));
   }else if(mode==='history-utf8-split'&&kind==='history'){data.padding='';const prefix=JSON.stringify(data).indexOf('\"padding\":\"')+'\"padding\":\"'.length;data.padding='x'.repeat(65535-prefix)+'€';bytes=encoder.encode(JSON.stringify(data));}
   else if(mode==='history-invalid-json'&&kind==='history')bytes=encoder.encode('{bad');
   else if(mode==='history-invalid-utf8'&&kind==='history')bytes=new Uint8Array([123,34,120,34,58,34,255,34,125]);
   else bytes=encoder.encode(JSON.stringify(data));
   let offset=0;window.__produced[kind]=0;
   const stream=new ReadableStream({pull(controller){if(offset>=bytes.length){controller.close();return}const next=Math.min(offset+65536,bytes.length);controller.enqueue(bytes.slice(offset,next));offset=next;window.__produced[kind]=offset;},cancel(){window.__cancel++}});
   return new Response(stream,{status:200,headers:{'Content-Type':'application/json','Content-Length':'1'}});
  };
 });
 await p.route('http://127.0.0.1:8766/**',r=>{const u=new URL(r.request().url()),f=path.join(root,u.pathname==='/'?'index.html':u.pathname);return fs.existsSync(f)?r.fulfill({path:f}):r.fulfill({status:404,body:''})});
 await p.goto('http://127.0.0.1:8766/');await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);
 const change=async mode=>{await p.evaluate(m=>window.__mode=m,mode);await p.locator('#refresh').click();await p.waitForFunction(()=>!document.querySelector('#refresh').disabled)};
 ok(await p.locator('#download').isEnabled(),theme+width+' normal data');ok((await p.locator('#coverage').innerText()).includes('2 invalid samples excluded'), 'sub-ms discarded');await p.locator('summary').click();
 const rows=await p.locator('#rows tr').allInnerTexts();ok(rows.length===3,'valid count');ok((await p.locator('#range-note').innerText()).includes('about 1.0 min'),'short span is not rounded to zero hours');ok(rows[0].includes('.900')&&rows[1].includes('.100'),'millisecond precision displayed');ok(rows[0].includes('GMT+5'),'numeric local offset displayed');ok((await p.locator('#asof').innerText()).includes('GMT+5'),'spot offset displayed');
 const [download]=await Promise.all([p.waitForEvent('download'),p.locator('#download').click()]);const csv=fs.readFileSync(await download.path(),'utf8').trim().split(/\r?\n/);ok(csv.length===4,'CSV valid count');ok(new Set(csv.slice(1).map(r=>r.split(',')[0])).size===3,'CSV time keys unique');ok(rows[1].includes('$3,001.12')&&csv.some(r=>r.includes('3001.123456')),'rounded display and unrounded CSV');ok((await p.locator('.table-note').innerText()).includes('rounded'),'rounding disclosure visible');ok(csv.some(r=>r.includes('.100Z'))&&csv.some(r=>r.includes('.900Z')),'CSV exact milliseconds');ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'no page overflow');
 await p.locator('#research').screenshot({path:path.join(out,`${theme}-${width}-table.png`)});
 await change('history-exact');ok(await p.locator('#download').isEnabled(),'exact 2 MiB accepted');await change('history-utf8-split');ok(await p.locator('#download').isEnabled(),'split multibyte UTF-8 accepted');
 await change('history-plus-one');ok(await p.locator('#download').isDisabled()&&(await p.locator('#coverage').innerText()).includes('2 MiB safety limit'),'limit plus one byte rejected');await change('history-empty-body');ok((await p.locator('#coverage').innerText()).includes('could not be read safely'),'missing stream fails closed');
 await change('history-big');ok(await p.locator('#price').innerText()!=='—','oversize history keeps valid spot');ok(await p.locator('#download').isDisabled(),'oversize history blocks export');ok((await p.locator('#coverage').innerText()).includes('2 MiB safety limit'),'history size reason');ok((await p.evaluate(()=>window.__produced.history))<3*2*1024*1024,'stream stopped early');ok((await p.evaluate(()=>window.__cancel))>=1,'oversize stream cancelled');await p.locator('#market').screenshot({path:path.join(out,`${theme}-${width}-oversize.png`)});
 await change('spot-big');ok(await p.locator('#price').innerText()==='—','oversize spot hidden');ok((await p.locator('#price-detail').innerText()).includes('2 MiB safety limit'),'spot size reason');ok(await p.locator('#download').isDisabled(),'oversize spot gates history');await p.locator('#market').screenshot({path:path.join(out,`${theme}-${width}-spot-oversize.png`)});
 for(const mode of ['history-invalid-json','history-invalid-utf8']){await change(mode);ok(await p.locator('#download').isDisabled(),mode+' blocks export');ok((await p.locator('#coverage').innerText()).includes('not valid UTF-8 JSON'),mode+' explanation');}
 await change('normal');ok(await p.locator('#download').isEnabled(),'recovery');ok(await p.locator('.data-details').getAttribute('open')==='', 'table stays expanded');ok(errors.length===0,'no page errors '+errors);await ctx.close();
}console.log(checks+' streaming and timestamp assertions PASS');}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
