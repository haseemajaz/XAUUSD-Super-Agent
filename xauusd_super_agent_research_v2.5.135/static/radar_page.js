const $=q=>document.querySelector(q),money=n=>typeof n==='number'&&Number.isFinite(n)?n.toLocaleString(undefined,{maximumFractionDigits:2}):'—';const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));let DATA={radar:{candidates:[],opportunity_clusters:[],timeframe_heatmap:{}},matrix:{},fib:{},smc:{},ma:{}};
async function exportAI(button){const label=button.textContent;button.disabled=true;button.textContent="Building export…";try{const r=await fetch("/api/export-ai-analysis",{method:"POST"}),d=await r.json();if(!d.ok)throw Error(d.error||"Export failed");button.textContent="✓ Saved";alert("Saved:\\n"+d.path)}catch(e){button.textContent="Export failed";alert(e.message)}finally{setTimeout(()=>{button.disabled=false;button.textContent=label},3000)}}
function resetFilters(){for(const id of ['tfFilter','sideFilter','gradeFilter'])$('#'+id).value='';renderCards();}
// UI boundary only: the scanner remains the source of calculations.
const radarNumber=(v,min=0,max=Number.MAX_VALUE)=>typeof v==='number'&&Number.isFinite(v)&&v>=min&&v<=max;
const radarPrice=v=>!radarNumber(v,Number.MIN_VALUE)?'Not available':v<0.01?'&lt; $0.01':'$'+money(v);
const radarText=v=>typeof v==='string'&&v.trim()?v:null;
const radarObject=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const radarRows=v=>Array.isArray(v)&&v.every(radarObject)?v:null;
const radarCount=v=>Number.isSafeInteger(v)&&v>=0;
const radarRatio=(distance,atr)=>radarNumber(distance)&&radarNumber(atr,Number.MIN_VALUE)&&Number.isFinite(distance/atr)?distance/atr:null;
const radarPercent=v=>radarNumber(v,0,100)?v.toFixed(0)+'%':'Alignment unavailable';
function renderCards(){
 const tf=$("#tfFilter").value,side=$("#sideFilter").value,grade=$("#gradeFilter").value;
 const candidates=radarRows(DATA.radar.candidates);
 const rows=(candidates||[]).filter(x=>(!tf||x.timeframe===tf)&&(!side||x.direction===side)&&(!grade||x.grade===grade));
 $('#visibleCount').textContent=radarPublication&&candidates?`${rows.length} visible · ${candidates.length} candidates`:'Candidate data unavailable';
 $("#cards").innerHTML=rows.length?rows.map(x=>{
  const dir=x.direction==='BUY'?'buy':x.direction==='SELL'?'sell':'unknown';
  const scoreOk=radarNumber(x.confluence_score,0,100),distanceOk=radarNumber(x.distance_to_trigger_atr),rrOk=radarNumber(x.risk_reward_target1);
  const levels=[x.market_price,x.trigger,x.invalidation,x.target1],levelsOk=levels.every(v=>radarNumber(v,Number.MIN_VALUE));
  const blockersOk=Array.isArray(x.blockers),blockers=blockersOk?x.blockers:[];
  const gradeOk=['A','B','C','D'].includes(x.grade),tfText=radarText(x.timeframe),setup=radarText(x.setup),stage=radarText(x.workflow_stage)||radarText(x.stage),windowText=radarText(x.estimated_window),action=radarText(x.next_action);
  const incomplete=dir==='unknown'||!scoreOk||!distanceOk||!rrOk||!levelsOk||!blockersOk||!gradeOk||!tfText||!setup||!stage||!windowText||!action;
  const pct=distanceOk?Math.max(4,100-Math.min(100,x.distance_to_trigger_atr*60)):null;
  return `<article class="card ${dir}"><div class="cardTop"><div class="chips"><span class="chip ${dir}">${dir==='unknown'?'Direction unavailable':esc(x.direction)}</span><span class="chip">${esc(tfText||'Timeframe unavailable')}</span><span class="chip grade">GRADE ${gradeOk?x.grade:'—'}</span><span class="chip">${esc(stage||'Stage unavailable')}</span></div><div class="score">${scoreOk?x.confluence_score.toFixed(0):'—'}<small>CONFLUENCE</small></div></div><div class="setup">${esc(setup||'Setup unavailable')}</div><div class="meta">${esc(windowText||'Window unavailable')} · ${distanceOk?x.distance_to_trigger_atr.toFixed(2)+' ATR to trigger':'Trigger distance unavailable'} · ${rrOk?'R:R '+x.risk_reward_target1.toFixed(2):'R:R unavailable'}</div><div class="levels"><div class="level"><span>Market</span><b>${radarPrice(x.market_price)}</b></div><div class="level"><span>Trigger</span><b>${radarPrice(x.trigger)}</b></div><div class="level"><span>Invalidation</span><b>${radarPrice(x.invalidation)}</b></div><div class="level"><span>Target 1</span><b>${radarPrice(x.target1)}</b></div></div>${distanceOk?`<div class="distance" aria-hidden="true"><i style="width:${pct}%"></i></div>`:''}${incomplete?'<p class="radar-integrity">Some candidate details are unavailable or invalid. Do not rely on the grade or stage until they are resolved.</p>':''}${blockers.length?`<div class="blocked">⚠ ${esc(blockers.join(" · "))}</div>`:''}<div class="next">${esc(action||'Next action unavailable')}</div></article>`;
 }).join(""):(!radarPublication?`<div class="empty"><b>Waiting for verified research data</b>Unavailable data is not a confirmed no-setup result.</div>`:!candidates?`<div class="empty"><b>Candidate data unavailable</b>The candidate list is missing or invalid; this is not a confirmed no-setup result.</div>`:!candidates.length?`<div class="empty"><b>No candidates in this scanner cycle</b>A verified no-setup result is valid. Wait for the next completed closed-candle cycle.</div>`:`<div class="empty radar-filter-empty"><b>No candidates match these filters</b>Other candidates are available. Clear the filters to review the full watchlist.<button type="button" class="button" onclick="resetFilters();document.getElementById('tfFilter').focus()">Clear filters</button></div>`)
}
function renderHeat(){
 if(DATA.radar.ready!==true){$('#heat').innerHTML='<div class="context-empty">Timeframe context is unavailable. Waiting for one verified scanner cycle; this is not a confirmed no-setup result.</div>';return;}
 const h=radarObject(DATA.radar.timeframe_heatmap)?DATA.radar.timeframe_heatmap:{},order=Array.isArray(DATA.matrix.required_timeframes)&&DATA.matrix.required_timeframes.length>0&&DATA.matrix.required_timeframes.every(x=>radarText(x))?DATA.matrix.required_timeframes:['M1','M5','M15','M30','H1','H4','D1','W1'];
 $('#heat').innerHTML=order.map(tf=>{
  const x=h[tf];if(!radarObject(x))return `<div class="heatCell unavailable"><strong>${esc(tf)}</strong><span>Context unavailable</span><span>Setup status unavailable</span></div>`;
  const cls=x.best_direction==='BUY'?'buy':x.best_direction==='SELL'?'sell':'unavailable';
  const noSetup=x.state==='NO_SETUP'&&x.candidate_count===0&&x.best_grade==null&&x.best_direction==null&&x.best_score==null;
  const grade=['A','B','C','D'].includes(x.best_grade)?x.best_grade:null;
  const direction=x.best_direction==='BUY'||x.best_direction==='SELL'?x.best_direction:'Direction unavailable';
  const detail=noSetup?'No setup':grade?`${direction} · Grade ${grade} · ${radarNumber(x.best_score,0,100)?x.best_score.toFixed(0):'Score unavailable'}`:'Setup status unavailable';
  return `<div class="heatCell ${noSetup?'none':cls}"><strong>${esc(tf)}</strong><span>${esc(radarText(x.bias)||'Bias unavailable')}</span><span>${esc(detail)}</span></div>`;
 }).join('');
}
function renderClusters(){
 const rows=radarRows(DATA.radar.opportunity_clusters);
 $('#clusters').innerHTML=!rows?'<div class="context-empty">Cluster data unavailable; this is not a confirmed empty result.</div>':rows.length?rows.map(x=>`<div class="cluster"><div class="clusterTop"><b>${esc(radarText(x.direction)||'Direction unavailable')} · ${esc(radarText(x.family)||'Family unavailable')}</b><span>${radarNumber(x.score,0,100)?x.score.toFixed(0):'Score unavailable'}</span></div><p>${esc(radarText(x.summary)||'Summary unavailable')} · ${esc(radarText(x.state)||'State unavailable')}</p></div>`).join(''):'<div class="empty" style="padding:28px 12px">No aligned multi-timeframe clusters in this scanner cycle.</div>';
}
function renderSMC(){
 const frames=radarObject(DATA.smc.timeframes)?DATA.smc.timeframes:{},order=['M1','M5','M15','M30','H1','H4','D1','W1'],mtf=radarObject(DATA.smc.mtf_structure)?DATA.smc.mtf_structure:{};
 $('#smcBias').textContent=`${radarText(mtf.bias)||'Bias unavailable'} · ${radarPercent(mtf.alignment_pct)}`;
 if(!order.some(tf=>radarObject(frames[tf]))){$('#smcMap').innerHTML='<div class="context-empty">Structure context is unavailable. No verified structure packet is present in this scanner cycle.</div>';return;}
 $('#smcMap').innerHTML=order.map(tf=>{
  const x=frames[tf];if(!radarObject(x))return `<div class="smcCell"><b>${tf} · Unavailable</b><span>Structure context unavailable</span></div>`;
  const trend=radarText(x.structure?.trend)||'Trend unavailable',event=x.latest_structure_event,raids=Array.isArray(x.liquidity_raids)?x.liquidity_raids:null,raid=raids&&radarObject(raids[0])?raids[0]:null,cls=trend==='BULLISH'?'bull':trend==='BEARISH'?'bear':trend==='TRANSITION'?'trans':'';
  const eventText=event===null?'No fresh break':radarObject(event)?`${radarText(event.type)||'Event unavailable'} ${radarText(event.direction)||'Direction unavailable'} · ${Number.isSafeInteger(event.age_bars)&&event.age_bars>=0?event.age_bars+' bars':'Age unavailable'}`:'Break data unavailable';
  const location=radarText(x.dealing_range?.location)||'Range unavailable',regime=raid?`${radarText(raid.side)||'Side unavailable'} RAID`:raids&&raids.length===0?(radarText(x.price_action?.regime)||'Regime unavailable'):'Raid data unavailable';
  return `<div class="smcCell ${cls}"><b>${tf} · ${esc(trend)}</b><span>${esc(eventText)}</span><span>${esc(location)} · ${esc(regime)}</span></div>`;
 }).join('');
}
function renderMomentum(){
 const frames=DATA.ma.timeframes||{},order=["M1","M5","M15","M30","H1","H4","D1","W1"],mtf=DATA.ma.mtf_momentum||{};
 $("#momBias").textContent=`${radarText(mtf.bias)||'Bias unavailable'} · ${radarPercent(mtf.alignment_pct)}`;
 if(!order.some(tf=>frames[tf])){$('#momentum').innerHTML='<div class="context-empty">Momentum context is unavailable. No verified moving-average / RSI packet is present in this scanner cycle.</div>';return;}
 $("#momentum").innerHTML=order.map(tf=>{
  const x=frames[tf];if(!x)return `<div class="momCell mixed"><div class="momTop"><b>${tf}</b><b>WAIT</b></div><span>Unavailable</span></div>`;
  const bias=x.bias||"Bias unavailable",cls=bias==="BULLISH"?"bull":bias==="BEARISH"?"bear":"mixed",r=x.rsi?.rsi_14,p=x.rsi?.percentile_100,adaptive=x.moving_averages?.adaptive||{};
  const rOk=radarNumber(r,0,100),pOk=radarNumber(p,0,100);
  return `<div class="momCell ${cls}"><div class="momTop"><b>${tf} · ${esc(bias)}</b><b>${rOk?'RSI '+r.toFixed(0):'RSI unavailable'}</b></div><span>${esc(x.moving_averages?.state||"MA state unavailable")} · HMA/VWMA ${esc(adaptive.state||"unavailable")}</span><span>${esc(x.rsi?.momentum_phase||x.rsi?.regime||"Phase unavailable")} · ${pOk?'P'+p.toFixed(0):'Percentile unavailable'}</span>${rOk?`<div class="rsiTrack" aria-hidden="true"><i style="width:${r}%"></i></div>`:''}</div>`;
 }).join("")
}
function renderZones(){
 const frames=radarObject(DATA.fib.timeframes)?DATA.fib.timeframes:{},rows=[];
 for(const [tf,x] of Object.entries(frames)){
  if(!radarObject(x))continue;
  const f=radarObject(x.fibonacci)?x.fibonacci:{},g=radarObject(x.nearest_actionable_fvg)?x.nearest_actionable_fvg:null,av=radarObject(x.anchored_vwap)?x.anchored_vwap:{},vp=radarObject(x.volume_profile)?x.volume_profile:{};
  if(g){const dist=radarNumber(g.proximity_atr)?g.proximity_atr:radarRatio(g.distance_from_price,x.atr);rows.push({tf,name:`${g.inverted===true?'IFVG':(radarText(g.type)||'Type unavailable')+' FVG'} · ${radarText(g.revisit_state)||radarText(g.status)||'State unavailable'}`,range:`${radarPrice(g.low)}–${radarPrice(g.high)}`,dist,score:g.quality_score});}
  if(radarNumber(f.ote_low,Number.MIN_VALUE))rows.push({tf,name:`${radarText(f.impulse_direction)||'Direction unavailable'} OTE · ${radarText(x.fib_reaction?.state)||radarText(f.price_location)||'State unavailable'}`,range:`${radarPrice(f.ote_low)}–${radarPrice(f.ote_high)}`,dist:radarRatio(f.distance_to_ote,x.atr),score:x.setup_quality_score});
  if(radarNumber(av.value,Number.MIN_VALUE))rows.push({tf,name:`ANCHORED VWAP · ${radarText(av.price_side)||'Side unavailable'}`,range:`VWAP ${radarPrice(av.value)} · POC ${radarPrice(vp.point_of_control)}`,dist:radarNumber(av.distance_atr,-Number.MAX_VALUE)?Math.abs(av.distance_atr):null,score:x.setup_quality_score});
 }
 rows.sort((a,b)=>(a.dist??Infinity)-(b.dist??Infinity));
 $('#zones').innerHTML=rows.length?rows.slice(0,10).map(x=>`<div class="zone"><div><b>${esc(x.tf)} · ${esc(x.name)}</b><span>${x.range}</span></div><em><span>${x.dist!==null?x.dist.toFixed(2)+' ATR':'Distance unavailable'}</span><span>${radarNumber(x.score,0,100)?'Q'+x.score.toFixed(0):'Quality unavailable'}</span></em></div>`).join(''):`<div class="context-empty">No displayable zones. Source data or individual fields may be unavailable.</div>`;
}
let radarPublication=null;
function clearRadar(message){
 radarPublication=null;DATA={radar:{},matrix:{},fib:{},smc:{},ma:{}};
 $('#stamp').textContent=message||'Scanner unavailable';$('#liveDot').style.background='var(--red)';
 $('#consensus').textContent='Live context unavailable';$('#coverage').textContent='Waiting for one verified scanner cycle';
 for(const id of ['kCandidates','kQuality','kClusters','kFvgs'])$('#'+id).textContent='—';
 $('#meter').style.width='0%';$('#ring').style.setProperty('--p',0);$('#ringText').textContent='—';$('#ring').setAttribute('aria-label','Candle coverage unavailable');
 renderCards();$('#cards').innerHTML='<div class="empty"><b>Waiting for verified research data</b>Unavailable or mixed-cycle packets are not displayed. Start the scanner or refresh after its next completed cycle.</div>';
 renderHeat();renderMomentum();renderSMC();renderClusters();renderZones();
}
async function refresh(){
 if(refresh.busy)return;refresh.busy=true;
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),6000);
 try{
 const packets=await Promise.all(['/api/radar','/api/candle-matrix','/api/fib-fvg','/api/smc-price-action','/api/ma-rsi'].map(async url=>{
 const response=await fetch(url,{cache:'no-store',signal:controller.signal}),packet=await response.json();
 if(!response.ok||packet.ready!==true||packet.stale===true||!window.XauLiveSafety.publicationFresh(packet.publication))throw Error('Scanner data unavailable or stale');return packet;}));
 const [radar,matrix,fib,smc,ma]=packets,publication=radar.publication;
 if(!publication.publication_id||!packets.every(packet=>['publication_id','account_identity_sha256','symbol','scan_count'].every(key=>packet.publication[key]===publication[key])))throw Error('Scanner cycle changed — waiting for a coherent refresh');
 DATA={radar,matrix,fib,smc,ma};radarPublication=radar.publication;
 const candidates=radarRows(radar.candidates),clusters=radarRows(radar.opportunity_clusters),score=radarNumber(matrix.consensus_score,-100,100)?matrix.consensus_score:null;
 const validTimes=v=>Array.isArray(v)&&v.every(x=>!!radarText(x))&&new Set(v).size===v.length;
 const required=validTimes(matrix.required_timeframes)?matrix.required_timeframes:null,available=validTimes(matrix.available_timeframes)?matrix.available_timeframes:null;
 const countsOk=required&&required.length>0&&available&&available.every(x=>required.includes(x));
 const cov=countsOk&&radarNumber(matrix.coverage_pct,0,100)&&Math.abs(matrix.coverage_pct-available.length/required.length*100)<0.001?matrix.coverage_pct:null;
 $('#consensus').textContent=`${radarText(matrix.consensus_bias)||'Bias unavailable'} · ${score===null?'Score unavailable':(score>=0?'+':'')+score.toFixed(1)}`;
 $('#coverage').textContent=`${countsOk?available.length+' of '+required.length+' timeframes':'Timeframe count unavailable'} · ${radarNumber(matrix.alignment_pct,0,100)?matrix.alignment_pct.toFixed(0)+'% aligned':'Alignment unavailable'} · ${cov===null?'Coverage unavailable':'Coverage '+cov.toFixed(0)+'%'}`;
 $('#meter').style.width=`${cov??0}%`;$('#ring').style.setProperty('--p',cov??0);$('#ringText').textContent=cov===null?'—':cov.toFixed(0)+'%';$('#ring').setAttribute('aria-label',cov===null?'Candle coverage unavailable':`Candle coverage ${cov.toFixed(0)}%`);
 $('#kCandidates').textContent=candidates?candidates.length:'—';$('#kQuality').textContent=candidates&&candidates.every(x=>['A','B','C','D'].includes(x.grade))?candidates.filter(x=>['A','B'].includes(x.grade)).length:'—';$('#kClusters').textContent=clusters?clusters.length:'—';$('#kFvgs').textContent=radarCount(fib.summary?.open_fvgs)?fib.summary.open_fvgs:'—';
 const opts=required||[],current=$('#tfFilter').value;$('#tfFilter').innerHTML='<option value="">All</option>'+opts.map(x=>`<option>${esc(x)}</option>`).join('');$('#tfFilter').value=current;
 const stamp=typeof radar.generated_utc==='string'?Date.parse(radar.generated_utc):NaN;$('#stamp').textContent=Number.isFinite(stamp)?`Updated ${new Date(stamp).toLocaleTimeString()}`:'Scanner cycle received · time unavailable';
 $('#liveDot').style.background='var(--green)';renderCards();renderHeat();renderMomentum();renderSMC();renderClusters();renderZones();
 }catch(e){clearRadar(e.name==='AbortError'?'Scanner request timed out':e.message);}
 finally{clearTimeout(timer);controller.abort();refresh.busy=false;}
}
setInterval(()=>{if(radarPublication&&!window.XauLiveSafety.publicationFresh(radarPublication))clearRadar('Scanner publication expired');},1000);
refresh();setInterval(refresh,10000);
