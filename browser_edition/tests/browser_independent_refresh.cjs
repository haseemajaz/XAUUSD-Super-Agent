/* Synthetic feed ordering, failures and recovery; no live network. */
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert/strict');
const root=process.argv[2],out=process.argv[3];fs.mkdirSync(out,{recursive:true});
(async()=>{let count=0;function ok(x,msg){assert.ok(x,msg);count++}const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/local/bin/chromium',args:['--no-sandbox']});try{
for(const theme of ['light','dark'])for(const width of [390,1280]){
 const ctx=await browser.newContext({viewport:{width,height:900},colorScheme:theme,reducedMotion:'reduce'}),p=await ctx.newPage();let mode='normal',held=[],errors=[];p.setDefaultTimeout(4000);
 p.on('pageerror',e=>errors.push(String(e)));
 const data=kind=>{let n=Date.now(),stamp=new Date(n-1000).toISOString();return kind==='spot'?{spot_usd_oz:3000,updated_at:stamp,xau:{currency:'USD',unit:'troy_oz'},data_state:{status:'fresh',as_of:stamp}}:{symbol:'xau',currency:'USD',unit:'troy_oz',updated_at:stamp,data_state:{status:'fresh'},points:Array.from({length:25},(_,i)=>({t:Math.floor((n-1000-(24-i)*300000)/1000),p:3000+i}))}};
 await p.route('**/*',async r=>{const u=new URL(r.request().url());if(u.hostname==='xaus.com'){
 const kind=u.pathname.includes('/spot')?'spot':'history';
 if((mode==='spot-fails'&&kind==='history')||(mode==='history-fails'&&kind==='spot')||(mode==='hold-both')){await new Promise(resolve=>held.push({r,kind,resolve}));return;}
 if((mode==='spot-fails'&&kind==='spot')||(mode==='history-fails'&&kind==='history'))return r.fulfill({status:503,body:'error'});
 return r.fulfill({json:data(kind)});
 }const f=path.join(root,u.pathname==='/'?'index.html':u.pathname);return fs.existsSync(f)?r.fulfill({path:f}):r.fulfill({status:404,body:''})});
 async function release(){const h=held.splice(0);for(const x of h){try{await x.r.fulfill({json:data(x.kind)})}catch(_){}x.resolve()}}
 const waitHeld=async n=>{for(let i=0;i<100&&held.length<n;i++)await new Promise(r=>setTimeout(r,20));assert.equal(held.length,n)};
 await p.goto('http://127.0.0.1:8766/');await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);ok(await p.locator('#price').innerText()!=='—','initial spot');ok(await p.locator('#download').isEnabled(),'initial history');
 await p.locator('#market').screenshot({path:path.join(out,`${theme}-${width}-fresh.png`)});
 mode='spot-fails';await p.locator('#refresh').click();await waitHeld(1);await p.waitForFunction(()=>document.querySelector('#price').textContent==='—');
 ok(await p.locator('#refresh').isDisabled(),'request still pending');ok(await p.locator('#download').isDisabled(),'failed spot blocks download before history completes');ok(await p.locator('#range').innerText()==='—','failed spot hides stats immediately');ok((await p.locator('#refresh-progress').innerText()).includes('history'),'pending history disclosed');ok((await p.locator('#price-detail').innerText()).includes('unavailable'),'failure displayed');
 await p.locator('#market').screenshot({path:path.join(out,`${theme}-${width}-failure.png`)});await release();await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);ok(await p.locator('#price').innerText()==='—','failed spot stays hidden');
 mode='normal';await p.locator('#refresh').click();await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);ok(await p.locator('#download').isEnabled(),'recovered');
 mode='history-fails';await p.locator('#refresh').click();await waitHeld(1);await p.waitForFunction(()=>document.querySelector('#coverage').textContent.includes('History request failed'));
 ok(await p.locator('#price').innerText()!=='—','previous spot retained while pending');ok(await p.locator('#download').isDisabled(),'failed history blocks download immediately');ok(await p.locator('#range').innerText()==='—','failed history hides stats');ok((await p.locator('#refresh-progress').innerText()).includes('spot'),'pending spot disclosed');await release();await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);ok(await p.locator('#download').isDisabled(),'history failure remains');
 mode='normal';await p.locator('#refresh').click();await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);mode='hold-both';await p.locator('#refresh').click();await waitHeld(2);await p.evaluate(()=>dispatchEvent(new Event('offline')));ok(await p.locator('#price').innerText()==='—','offline clears');ok(await p.locator('#refresh-progress').isHidden(),'offline clears pending');await release();await p.waitForTimeout(100);ok(await p.locator('#price').innerText()==='—','late results cannot restore');mode='normal';await p.evaluate(()=>dispatchEvent(new Event('online')));await p.waitForFunction(()=>!document.querySelector('#refresh').disabled);ok(await p.locator('#download').isEnabled(),'online recovery');ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'no page overflow');ok(errors.length===0,'no JS errors '+errors);await ctx.close();
}console.log(count+' independent refresh assertions PASS')}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
