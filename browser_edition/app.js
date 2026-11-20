'use strict';
(() => {
 const $=id=>document.getElementById(id), C=window.ResearchCore;
 const money=(n,digits=2)=>'$'+n.toLocaleString('en-US',{minimumFractionDigits:digits,maximumFractionDigits:digits});
 const span=ms=>ms<60000?'less than a minute':ms<3600000?'about '+(ms/60000).toFixed(1)+' min':'about '+(ms/3600000).toFixed(1)+' hr';
 const time=n=>new Date(n).toLocaleString(undefined,{year:'numeric',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',...(n%1000?{fractionalSecondDigits:3}:{}),timeZoneName:'shortOffset'});
 let spot=null,history=null,error='',chart=null,busy=false,windowHours=24,generation=0,controllers=[],lastSignature='',pending=new Set();
 const spotOkay=()=>spot&&C.validTimestamp(spot.t,Date.now())&&Date.now()-spot.t<=C.MAX_SPOT_AGE&&C.validTimestamp(spot.updatedAt,Date.now())&&Date.now()-spot.updatedAt<=C.MAX_SPOT_AGE;
 const historyOkay=()=>history&&history.points.length&&C.validTimestamp(history.points.at(-1).t,Date.now())&&Date.now()-history.points.at(-1).t<=C.MAX_HISTORY_AGE&&(history.updatedAt===null||(C.validTimestamp(history.updatedAt,Date.now())&&Date.now()-history.updatedAt<=C.MAX_HISTORY_AGE));
 function clearChart(message){if(chart){chart.destroy();chart=null}$('chart').hidden=true;$('chart').closest('.chart-box').dataset.detailed='false';$('chart').setAttribute('aria-label','Chart unavailable');$('chart-empty').hidden=false;$('chart-empty').textContent=message;}
 function draw(points,displayDigits){
  if(typeof Chart==='undefined'){clearChart('Chart unavailable; use the sample table below.');return;}
  let low=Infinity,high=-Infinity;for(const p of points){low=Math.min(low,p.p);high=Math.max(high,p.p)}
  const spread=high-low,precision=spread>0?Math.max(2,Math.ceil(-Math.log10(spread/4))):2;
  // Avoid displaying indistinguishable axis values for ultra-fine movements.
  if(precision>8){clearChart('Price variation is too small for the chart scale. Use the CSV for unrounded values.');return;}
  if(chart)chart.destroy();$('chart').hidden=false;$('chart-empty').hidden=true;
  const first=points[0],last=points.at(-1),min=first.t-(points.length===1?60000:0),max=last.t+(points.length===1?60000:0),start=new Date(min),end=new Date(max),duration=max-min;
  // Axis ticks are approximate. Expose enough context for short spans,
  // midnight crossings and repeated local hours during offset changes.
  const dateNeeded=start.getFullYear()!==end.getFullYear()||start.getMonth()!==end.getMonth()||start.getDate()!==end.getDate(),offsetNeeded=start.getTimezoneOffset()!==end.getTimezoneOffset(),yearNeeded=start.getFullYear()!==end.getFullYear();
  const axisTime=duration<=5000?{hour:'2-digit',minute:'2-digit',second:'2-digit',fractionalSecondDigits:3}:duration<=300000?{hour:'2-digit',minute:'2-digit',second:'2-digit'}:{hour:'2-digit',minute:'2-digit'};
  const timeFormat=new Intl.DateTimeFormat(undefined,axisTime),dateFormat=dateNeeded?new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',...(yearNeeded?{year:'numeric'}:{})}):null,offsetFormat=offsetNeeded?new Intl.DateTimeFormat(undefined,{timeZoneName:'shortOffset',hour:'2-digit'}):null;
  const axisLabel=v=>{const d=new Date(Number(v)),label=[];if(dateFormat)label.push(dateFormat.format(d));label.push(timeFormat.format(d));if(offsetFormat)label.push(offsetFormat.formatToParts(d).find(x=>x.type==='timeZoneName')?.value||'');return label.length===1?label[0]:label;};
  const tickLabel=(v,i,ticks)=>{const label=axisLabel(v);return i>0&&ticks?.[i-1]&&JSON.stringify(label)===JSON.stringify(axisLabel(ticks[i-1].value))?'':label;};
  $('chart').closest('.chart-box').dataset.detailed=dateNeeded||offsetNeeded?'true':'false';
  const gaps=points.reduce((n,p,i)=>n+(i>0&&p.t-points[i-1].t>C.MAX_GAP?1:0),0);
  $('chart').setAttribute('aria-label',`Indicative gold price history: ${points.length} ${points.length===1?'sample':'samples'}. First ${money(first.p,displayDigits)} at ${time(first.t)}. Last ${money(last.p,displayDigits)} at ${time(last.t)}. ${gaps} ${gaps===1?'gap':'gaps'} over 10 minutes. Prices rounded to ${displayDigits} decimal places. See the sample table for each observation.`);
  const dark=matchMedia('(prefers-color-scheme: dark)').matches,series=[];
  for(let i=0;i<points.length;i++){if(i&&points[i].t-points[i-1].t>C.MAX_GAP)series.push({x:points[i-1].t+1,y:null});series.push({x:points[i].t,y:points[i].p});}
  const isolated=new Set(points.filter((p,i)=>{const before=i>0&&p.t-points[i-1].t<=C.MAX_GAP,after=i+1<points.length&&points[i+1].t-p.t<=C.MAX_GAP;return !before&&!after;}).map(p=>p.t));
  chart=new Chart($('chart'),{type:'line',data:{datasets:[{data:series,clip:6,borderColor:dark?'#a3d4b2':'#477f5b',borderWidth:2,pointRadius:ctx=>ctx.raw&&ctx.raw.y!==null&&(points.length<=30||isolated.has(ctx.raw.x))?3:0,pointHoverRadius:4,tension:0,spanGaps:false}]},options:{responsive:true,maintainAspectRatio:false,animation:false,parsing:false,plugins:{legend:{display:false},tooltip:{callbacks:{title:items=>time(items[0].raw.x),label:ctx=>money(ctx.parsed.y,displayDigits)+' / oz'}}},interaction:{mode:'nearest',intersect:false},scales:{x:{type:'linear',min,max,grid:{display:false},ticks:{maxTicksLimit:innerWidth<600?3:5,maxRotation:0,color:dark?'#b2c0b5':'#5f6d63',font:{size:11},callback:tickLabel}},y:{ticks:{maxTicksLimit:4,color:dark?'#b2c0b5':'#5f6d63',callback:v=>'$'+Number(v).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:precision})},grid:{color:dark?'#455148':'#e7ece7'}}}}});
  if(chart.chartArea.right-chart.chartArea.left<90)clearChart('Chart labels do not fit at this screen width. Expand the window or use the CSV.');
 }
 function fillRows(points,displayDigits=2){$('rows').replaceChildren();if(!points.length){const tr=document.createElement('tr'),td=document.createElement('td');td.colSpan=2;td.textContent='No current samples available.';tr.append(td);$('rows').append(tr);return;}const fragment=document.createDocumentFragment();for(const p of [...points].reverse()){const tr=document.createElement('tr');for(const txt of [time(p.t),money(p.p,displayDigits)]){const td=document.createElement('td');td.textContent=txt;tr.append(td)}fragment.append(tr)}$('rows').append(fragment);}
 function render(){
  const now=Date.now(),good=!!spotOkay(),available=good&&!!historyOkay(),selected=available?C.select(history.points,windowHours,now):[],stats=C.summarize(selected);
  const progress=$('refresh-progress');progress.hidden=!busy;progress.textContent=busy?(pending.size?'Checking '+[...pending].join(' and ')+' data. Previous readings remain visible only while recent.':'Finishing refresh…'):'';
  lastSignature=[good,available,selected.length,windowHours].join(':');
  $('status').textContent=good?'Recent':'Unavailable / stale';$('status').className='status'+(good?' fresh':'');$('price').textContent=good?money(spot.p):'—';$('asof').textContent=good?time(spot.t):'—';
  $('price-detail').dataset.state=good?'fresh':'warning';$('price-detail').textContent=good?'Indicative reference · rounded to cents · not a broker quote':(error||'No verified current price. Check connection or try again.');
  $('response-note').hidden=!good;$('response-note').textContent=good?'Response generated '+time(spot.updatedAt):'';
  $('spot-identity').hidden=!good;if(good){$('spot-identity').dataset.state=spot.identity;$('spot-identity').textContent=spot.identity==='complete'?'Provider labels: USD / troy ounce.':"Some currency or unit labels are missing. Price uses the provider's USD-per-ounce spot field.";}
  $('history-identity').hidden=!available;if(available){$('history-identity').dataset.state=history.identity;$('history-identity').textContent=history.identity==='complete'?'Provider labels: XAU / USD / troy ounce.':'Some history labels missing; XAU / USD / troy ounce was requested, not independently verified.';}
  $('notice').dataset.state=good?'fresh':'unavailable';$('notice').textContent=good?'Prices are indicative reference rates, not executable quotes. Data may be delayed or unavailable.':'Price unavailable or stale. Current price and research statistics are hidden.';
  document.querySelectorAll('[data-hours]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.hours)===windowHours)));
  $('download').disabled=!stats;
  for(const id of ['range','change','average'])$(id).textContent='—';
  $('range-note').textContent='Recent history unavailable';$('change-note').textContent='Recent history unavailable';$('average-note').textContent='Needs 20 samples with gaps of 1–10 minutes';
  if(!stats){$('table-precision').textContent='Sample display precision is determined when history is available. CSV exports browser-parsed values.';clearChart(available?'No samples in this window.':!good?'History hidden until a recent spot is available.':'Recent history is unavailable or not current.');$('series-info').textContent=available?'Try a longer window.':!good?'Spot verification required · not broker candles':'History unavailable or stale · not broker candles';$('coverage').textContent=available?'No samples in this window.':!good?'History and statistics require a recent spot.':history?.reason||'Coverage unavailable.';$('coverage').dataset.state=good&&!available&&history?.reason?'warning':'';fillRows([]);return;}
  const precision=C.displayPrecision(selected),digits=precision??8;
  $('table-precision').textContent=precision===null?'Prices are rounded to 8 decimals; distinct parsed prices may appear identical. CSV exports browser-parsed values.':'Prices are rounded to '+digits+' decimal places to distinguish selected sample values. CSV exports browser-parsed values.';
  $('range').textContent=money(stats.min,digits)+' – '+money(stats.max,digits);$('range-note').textContent=stats.count===1?'1 sample · no time span yet':stats.count+' samples across '+span(stats.last.t-stats.first.t);
  if(stats.change!==null){const tiny=stats.change!==0&&Number(stats.change.toFixed(2))===0;$('change').textContent=tiny?'<0.01%':(stats.change>0?'+':'')+stats.change.toFixed(2)+'%';$('change-note').textContent=tiny?(stats.change>0?'Increase':'Decrease')+' · first to last available sample':'First to last available sample';}else $('change-note').textContent='Needs at least two samples';
  if(stats.average!==null){$('average').textContent=money(stats.average,digits);$('average-note').textContent='Mean of last 20 · gaps 1–10 minutes';}else $('average-note').textContent='Needs 20 samples with gaps of 1–10 minutes';
  $('coverage').dataset.state='';$('coverage').textContent='First '+time(stats.first.t)+' · '+stats.gaps+' '+(stats.gaps===1?'gap':'gaps')+' over 10 minutes'+(history.discarded?' · '+history.discarded+' invalid samples excluded':'')+'. A full '+windowHours+' hours is not guaranteed.'+(history.updatedAt===null?' Response time not supplied; sample recency checked.':'');
  draw(selected,digits);$('series-info').textContent=stats.count+' '+(stats.count===1?'sample':'samples')+' · latest '+time(stats.last.t)+(chart?' · axis may be zoomed':'')+(precision===null?' · 8-decimal display may merge prices; use CSV':' · sample prices rounded to '+digits+' decimals')+' · not broker candles';fillRows(selected,digits);
 }
 // Cap decoded response bytes while reading, before JSON parsing. Content-Length
 // alone is not reliable (it may be missing, false or describe compressed bytes).
 const MAX_RESPONSE_BYTES=2*1024*1024;
 async function readJSON(url){
  const controller=new AbortController();controllers.push(controller);const timer=setTimeout(()=>controller.abort(),12000);
  try{
   const response=await fetch(url,{cache:'no-store',signal:controller.signal});
   if(!response.ok)throw new Error(response.status===429?'Provider rate limit reached. Try again later.':'Provider request failed (HTTP '+response.status+').');
   if(!response.body||typeof response.body.getReader!=='function')throw new Error('Provider response could not be read safely.');
   const reader=response.body.getReader(),decoder=new TextDecoder('utf-8',{fatal:true}),chunks=[];let bytes=0;
   try{
    while(true){const {done,value}=await reader.read();if(done)break;bytes+=value.byteLength;if(bytes>MAX_RESPONSE_BYTES){controller.abort();reader.cancel().catch(()=>{});throw new Error('Provider response exceeds the 2 MiB safety limit.');}try{chunks.push(decoder.decode(value,{stream:true}))}catch(_){throw new Error('Provider response is not valid UTF-8 JSON.')}}
    try{chunks.push(decoder.decode());return JSON.parse(chunks.join(''))}catch(_){throw new Error('Provider response is not valid UTF-8 JSON.')}
   }finally{reader.releaseLock()}
  }catch(e){controller.abort();throw e}finally{clearTimeout(timer);controllers=controllers.filter(c=>c!==controller)}
 }
 const safeFeedError=reason=>{
  const msg=reason?.message||'';
  return ['Provider rate limit reached. Try again later.','Provider response exceeds the 2 MiB safety limit.','Provider response could not be read safely.','Provider response is not valid UTF-8 JSON.'].includes(msg)?msg:null;
 };
 async function refresh(){
  if(busy)return;busy=true;pending=new Set(['spot','history']);$('refresh').disabled=true;const mine=++generation;render();
  // Settle each feed independently. A failed spot must not remain on screen
  // just because the unrelated history request is slow (and vice versa).
  async function updateFeed(name,url){
   let result;try{result={status:'fulfilled',value:await readJSON(url)}}catch(reason){result={status:'rejected',reason}}
   if(mine!==generation)return;
   const now=Date.now();
   if(name==='spot'){
    spot=result.status==='fulfilled'?C.spotFrom(result.value,now):null;
    error=spot?'':(result.status==='rejected'&&safeFeedError(result.reason)?safeFeedError(result.reason):result.status==='fulfilled'&&C.responseTime(result.value,now,C.MAX_SPOT_AGE)===null?'Provider response time is missing, invalid, future, or stale.':result.status==='fulfilled'&&C.spotIdentity(result.value)==='invalid'?'Spot currency or unit label is invalid or does not match USD per troy ounce.':'Price unavailable, stale, invalid, or request failed.');
   }else{
    history=result.status==='fulfilled'?C.historyFrom(result.value,now):{points:[],reason:safeFeedError(result.reason)||'History request failed.'};
   }
   pending.delete(name);render();
  }
  await Promise.all([updateFeed('spot','https://xaus.com/api/v1/spot?compact=1'),updateFeed('history','https://xaus.com/api/v1/intraday?symbol=xau&hours=24')]);
  if(mine!==generation)return;
  busy=false;pending.clear();$('refresh').disabled=false;render();
 }
 function checkExpiry(){const available=!!spotOkay()&&!!historyOkay();const selected=available?C.select(history.points,windowHours,Date.now()):[];const signature=[!!spotOkay(),available,selected.length,windowHours].join(':');if(signature!==lastSignature)render();}
 $('refresh').addEventListener('click',refresh);
 document.querySelectorAll('[data-hours]').forEach(button=>button.addEventListener('click',()=>{windowHours=Number(button.dataset.hours);render()}));
 $('download').addEventListener('click',()=>{render();if($('download').disabled)return;const selected=C.select(history.points,windowHours,Date.now());const csv='timestamp_utc,reference_usd_per_troy_oz\r\n'+selected.map(p=>new Date(p.t).toISOString()+','+p.p).join('\r\n')+'\r\n';const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='xauusd-reference-samples-'+windowHours+'h.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)});
 document.addEventListener('visibilitychange',()=>{if(!document.hidden){checkExpiry();refresh()}});
 addEventListener('offline',()=>{generation++;for(const c of controllers)c.abort();controllers=[];busy=false;pending.clear();$('refresh').disabled=false;spot=null;history=null;error='Connection is offline. Reconnect to load prices.';render()});
 addEventListener('online',refresh);
 let resizeTimer;addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(render,150)});
 const colorScheme=matchMedia('(prefers-color-scheme: dark)');if(colorScheme.addEventListener)colorScheme.addEventListener('change',render);else if(colorScheme.addListener)colorScheme.addListener(render);
 setInterval(()=>{checkExpiry()},10000);setInterval(()=>{if(!document.hidden)refresh()},60000);
 render();refresh();
})();
