let eqChart=null, mcChart=null, typeChart=null, stratChart=null;
let pollTimer=null;
function esc(value){return String(value??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));}

if(typeof Chart!=='undefined'){Chart.defaults.color=getComputedStyle(document.documentElement).getPropertyValue('--muted').trim();Chart.defaults.borderColor=getComputedStyle(document.documentElement).getPropertyValue('--line').trim();Chart.defaults.font.size=14;Chart.defaults.font.family="system-ui, sans-serif";if(matchMedia("(prefers-reduced-motion: reduce)").matches)Chart.defaults.animation=false;}

// ── Backtest runner ──────────────────────────────────────────
async function startBacktest(){
  const btn=document.getElementById('run-btn');
  const st=document.getElementById('top-status');
  const ep=document.getElementById('error-panel');
  ep.style.display='none';

  btn.disabled=true;
  document.getElementById('cancel-btn').style.display='inline-block';
  st.textContent='Sending request to server...';
  st.style.color='var(--gold)';

  try{
    const r=await fetch('/api/backtest/run',{method:'POST',headers:{'Content-Type':'application/json'}});
    if(!r.ok){const t=await r.text();throw new Error('HTTP '+r.status+': '+t);}
    const d=await r.json();
    if(d.error){throw new Error(d.error);}
    showProgress(true);
    st.textContent='Running — check progress bar below...';
    startPolling();
  }catch(e){
    btn.disabled=true;
    document.getElementById('cancel-btn').style.display='none';
    st.textContent='Error: '+e.message;
    st.style.color='var(--red)';
    ep.innerHTML='<strong>Error starting backtest:</strong><br>'+esc(e.message)+'<br><br>Live history fetching is disabled. Use saved-history offline backtesting; do not reconnect MT5 to bypass this safety block.';
    ep.style.display='block';
  }
}

function startPolling(){
  if(pollTimer) clearInterval(pollTimer);
  pollTimer=setInterval(async()=>{
    try{
      const r=await fetch('/api/backtest/status');
      const d=await r.json();
      updateProgress(d);
      if(d.step==='done'){
        clearInterval(pollTimer);
        pollTimer=null;
        await loadResults();
      } else if(d.step==='error'||d.step==='cancelled'){
        clearInterval(pollTimer);
        pollTimer=null;
        showProgress(false);
        document.getElementById('run-btn').disabled=true;
        document.getElementById('cancel-btn').style.display='none';
        document.getElementById('top-status').textContent=d.step==='cancelled'?'Backtest cancelled':'Error — see details below';
        document.getElementById('top-status').style.color=d.step==='cancelled'?'var(--muted)':'var(--red)';
        const ep=document.getElementById('error-panel');
        if(d.step==='error'){
          ep.innerHTML='<strong>Backtest failed:</strong><br>'+esc(d.error);
          ep.style.display='block';
        }
      }
    }catch(e){}
  },1000);
}

async function cancelBacktest(){
  const btn=document.getElementById('cancel-btn');
  btn.disabled=true;
  try{
    await fetch('/api/backtest/cancel',{method:'POST',headers:{'Content-Type':'application/json'}});
    document.getElementById('top-status').textContent='Cancelling safely...';
  }catch(e){
    btn.disabled=true;
    document.getElementById('top-status').textContent='Cancellation request failed';
  }
}

function showProgress(show){
  const pw=document.getElementById('progress-wrap');
  if(show) pw.classList.add('active');
  else pw.classList.remove('active');
}

function updateProgress(d){
  const pct=d.progress||0;
  document.getElementById('prog-fill').style.width=pct+'%';
  document.getElementById('prog-pct').textContent=pct+'%';
  document.getElementById('prog-msg').textContent=d.message||'';
  document.getElementById('top-status').textContent=d.message||'';
}

// ── Load & render results ────────────────────────────────────
function clearResults(message){
 for(const chart of [eqChart,mcChart,typeChart,stratChart])if(chart)chart.destroy();eqChart=null;mcChart=null;typeChart=null;stratChart=null;
 document.getElementById('results').style.display='none';document.getElementById('idle-msg').style.display='block';
 document.getElementById('top-status').textContent=message;document.getElementById('top-status').style.color='var(--muted)';
 document.getElementById('mc-note').textContent='No validated simulation in this result.';
}
function chartAvailable(id){if(typeof Chart!=='undefined')return true;const canvas=document.getElementById(id);if(!canvas.parentElement.querySelector('.ws-chart-error')){const notice=document.createElement('p');notice.className='ws-chart-error';notice.textContent='Chart renderer unavailable. Validated figures and tables remain available below.';canvas.before(notice);}
canvas.style.display='none';return false;}
// v2.5.138 (V5): chart colours are read from the design tokens
// (getComputedStyle pattern already used for Chart.defaults above);
// hex literals remain only as fallbacks.
// v2.5.139 (V3): the call-site fallbacks are dark-theme values; when
// the token cannot be read, tokFallback resolves the fallback for the
// ACTIVE theme from this mirror of tokens.css (light first, dark
// second) so light mode is never painted with dark-theme colours.
const TOK_FALLBACKS={'--green':['#196b43','#8bd5aa'],'--red':['#b5223d','#ffa0ad'],'--gold':['#8b5900','#f2cc7f'],'--amber':['#8b5900','#f2cc7f'],'--blue':['#155fc4','#8bbdff'],'--line':['#cbd4df','#4a5667'],'--line2':['#b7c3d2','#647389'],'--purple':['#7345ad','#c5a6f3'],'--violet':['#7345ad','#c5a6f3'],'--cyan':['#006c83','#8bd6e5'],'--orange':['#975600','#f5bc83'],'--text':['#202a38','#f1f4f8'],'--muted':['#52627a','#b7c2d1']};
function tokFallback(name,fallback){const pair=TOK_FALLBACKS[name];if(!pair)return fallback;try{return document.documentElement.dataset.theme==='dark'?pair[1]:pair[0];}catch(e){return fallback;}}
function tok(name,fallback){try{const v=getComputedStyle(document.documentElement).getPropertyValue(name).trim();return v||tokFallback(name,fallback);}catch(e){return tokFallback(name,fallback);}}
function tokRgba(name,alpha,fallback){
  const c=tok(name,fallback);
  const hex=/^#([0-9a-f]{6})$/i.exec(c);
  if(hex){const n=parseInt(hex[1],16);return 'rgba('+((n>>16)&255)+','+((n>>8)&255)+','+(n&255)+','+alpha+')';}
  const rgb=/^rgba?\(([^)]+)\)$/.exec(c);
  if(rgb){const q=rgb[1].split(',').map(x=>x.trim());return 'rgba('+q[0]+','+q[1]+','+q[2]+','+alpha+')';}
  return c;
}

async function loadResults(){
 if(loadResults.busy)return;loadResults.busy=true;
 try{
 const d=await window.XauWorkspaceUI.fetchJSON('/api/backtest/results');
 if(d.ready!==true){
      clearResults(d.error||'Historical results unavailable');
      return;
    }
    document.getElementById('idle-msg').style.display='none';
    document.getElementById('results').style.display='block';
    showProgress(false);
    document.getElementById('run-btn').disabled=true;
    document.getElementById('top-status').textContent=
      'Historical result: '+d.generated+' · Win rate: '+(Number.isFinite(d.win_rate)?d.win_rate+'%':'unknown (no resolved outcomes)')+' · '+d.total_trades+' resolved trades';
    document.getElementById('top-status').style.color='var(--green)';
    renderStats(d);
    renderEquity(d);
    if(d.monte_carlo){const canvas=document.getElementById('mc-chart');canvas.style.display='';delete canvas.parentElement.dataset.empty;renderMC(d.monte_carlo);}
    else {if(mcChart){mcChart.destroy();mcChart=null;}const canvas=document.getElementById('mc-chart');canvas.style.display='none';canvas.parentElement.dataset.empty='No validated simulation in this result.';document.getElementById('mc-note').textContent='No simulation in this result.';}
    renderStratTable(d.by_strategy||{});
    renderTypeChart(d.by_type||{});
    renderStratChart(d.by_strategy||{});
    document.getElementById('regime-grid').closest('.section').style.display=d.regime?'':'none';if(d.regime) renderRegime(d.regime_recommendations||d.regime);
  }catch(e){clearResults(e.name==='AbortError'?'Historical results request timed out':e.message||'Historical results unavailable');}finally{loadResults.busy=false;}
}

function fR(v){return Number.isFinite(v)?(v>=0?'+':'')+v.toFixed(2)+'R':'—';}
function col(v,g,y,r){return !Number.isFinite(v)?'var(--muted)':v>=g?'var(--green)':v>=y?'var(--gold)':'var(--red)';}

function renderStats(d){
  // v2.5.138 history clarity, mirroring the dashboard history panel:
  // full denominator near the headline + the sample-gate badge. Win
  // rate is over completed wins/losses only; expired records are shown,
  // never silently dropped from the denominator.
  const resolved=d.total_trades||0,expired=d.expired||0,all=d.all_records||(resolved+expired);
  const share=n=>all>0?' ('+(100*n/all).toFixed(1)+'%)':'';
  const den=document.getElementById('an-denominator');
  if(den)den.textContent='Of '+all+' backtested records: '+resolved+' resolved'+share(resolved)+' ('+(d.wins||0)+' wins / '+(d.losses||0)+' losses), '+expired+' expired'+share(expired)+'. Win rate is over completed wins/losses only.';
  const badge=document.getElementById('an-sample-badge');
  if(badge){
    // v2.5.139: the badge is recomputed from the resolved count against
    // the producers' configured sample-gate minimum (30 completed
    // win/loss outcomes, the threshold both producers publish in the
    // packet's sample_gate block). The block itself is metadata — its
    // ready flag is never trusted for the badge state.
    const SAMPLE_GATE_MINIMUM=30;
    if(resolved<SAMPLE_GATE_MINIMUM){badge.hidden=false;badge.textContent='PRELIMINARY — '+resolved+' of '+SAMPLE_GATE_MINIMUM+' completed observations needed for the sample gate';}
    else{badge.hidden=true;badge.textContent='';}
  }
  const wr=d.win_rate;
  const we=document.getElementById('s-wr');
  we.textContent=Number.isFinite(wr)?wr.toFixed(1)+'%':'—'; we.style.color=col(wr,55,45,0);
  document.getElementById('s-wr2').textContent=d.wins+' wins / '+d.losses+' losses / '+d.expired+' expired';
  const re=document.getElementById('s-r');
  re.textContent=fR(d.total_r); re.style.color=col(d.total_r,0,0,0);
  document.getElementById('s-r2').textContent=d.total_trades+' resolved trades analyzed (gross R)';
  const pf=document.getElementById('s-pf');
  pf.textContent=Number.isFinite(d.profit_factor)?d.profit_factor.toFixed(2):'—'; pf.style.color=col(d.profit_factor,1.5,1,0);
  const ex=document.getElementById('s-exp');
  ex.textContent=fR(d.expectancy); ex.style.color=col(d.expectancy,0,0,0);
  document.getElementById('s-tot').textContent=d.total_trades;
  document.getElementById('s-tot2').textContent='Generated: '+d.generated;
  document.getElementById('s-aw').textContent=d.wins>0?fR(d.avg_win_r):'—';
  document.getElementById('s-al').textContent=d.losses>0?fR(d.avg_loss_r):'—';
  document.getElementById('s-dd').textContent=d.total_trades>0&&Number.isFinite(d.max_drawdown_r)?'-'+d.max_drawdown_r.toFixed(2)+'R':'—';
}

function renderEquity(d){
  const curve=(d.equity_curve||[]);
  if(eqChart){eqChart.destroy();eqChart=null;}
  if(!curve.length) return;
  const vals=curve.map(p=>p.cum_r);
  if(!chartAvailable('eq-chart'))return;
  eqChart=new Chart(document.getElementById('eq-chart').getContext('2d'),{
    type:'line',
    data:{labels:vals.map((_,i)=>i),datasets:[{data:vals,borderColor:tok('--green','#00e096'),borderWidth:1.5,pointRadius:0,tension:.3,fill:true,
      backgroundColor:(c)=>{const g=c.chart.ctx.createLinearGradient(0,0,0,180);g.addColorStop(0,tokRgba('--green',.18,'#00e096'));g.addColorStop(1,tokRgba('--green',0,'#00e096'));return g;}}]},
    options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},
      scales:{x:{display:false},y:{grid:{color:tok('--line','#1c2a42')},ticks:{callback:v=>v+'R',font:{family:'Consolas, monospace',size:14}}}}}
  });
}

function renderMC(mc){
  const curves=mc.sample_curves||[];
  const note=document.getElementById('mc-note');
  const fmt=v=>Number.isFinite(v)?v.toLocaleString(undefined,{maximumFractionDigits:6}):'—';
  const horizon=Number.isInteger(mc.display_horizon_trades)?mc.display_horizon_trades:Math.max(0,...curves.map(c=>c.length-1));
  note.innerHTML='<strong style="color:var(--text)">'+mc.n_simulations+' simulations · '+(Number.isFinite(mc.win_rate_used)?mc.win_rate_used+'%':'unknown')+' assumed win rate · '+mc.n_trades+' hypothetical trades</strong><br>'+
    '5th percentile: '+fmt(mc.p5)+' · 50th percentile: '+fmt(mc.p50)+' · 95th percentile: '+fmt(mc.p95)+' balance units<br>'+
    'Final balance above start: '+fmt(mc.prob_profit)+'% · Final balance below 50% of start: '+fmt(mc.prob_ruin)+'%<br>'+
    'Displayed: '+curves.length+' selected paths, first '+horizon+' trades; highlighted line is their pointwise sample median, not the full-population median.<br>'+
    '<em style="opacity:.6">Hypothetical two-point IID model; no costs, serial dependence or calibrated forecast. Terminal risk is not path-level ruin/drawdown. Nonpositive balances are absorbed; legacy missing curve points are omitted, not zero-filled.</em>';
  if(mcChart){mcChart.destroy();mcChart=null;}
  if(!curves.length)return;
  const labels=Array.from({length:Math.max(...curves.map(c=>c.length))},(_,i)=>i);
  const datasets=curves.map((c,i)=>({data:labels.map(j=>Number.isFinite(c[j])?c[j]:null),borderColor:tokRgba('--blue',0.08+i*0.06,'#3dacff'),borderWidth:1,pointRadius:0,tension:0,fill:false}));
  const medians=labels.map(i=>{
    const values=curves.map(c=>c[i]).filter(Number.isFinite).sort((a,b)=>a-b);
    if(!values.length)return null;
    const m=Math.floor(values.length/2);
    if(values.length%2)return values[m];
    const a=values[m-1],b=values[m],sum=a+b;
    // Add before halving to preserve subnormals; halve first only when the
    // same-sign finite sum overflows (both halvings are then exact).
    return Number.isFinite(sum)?sum/2:a/2+b/2;
  });
  datasets.push({data:medians,borderColor:tok('--gold','#f0b429'),borderWidth:2.5,pointRadius:0,tension:0,fill:false,label:'Displayed-sample median'});
  if(!chartAvailable('mc-chart'))return;
  mcChart=new Chart(document.getElementById('mc-chart').getContext('2d'),{
    type:'line',data:{labels,datasets},
    options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},
      scales:{x:{title:{display:true,text:'Hypothetical trade index'},ticks:{font:{family:'Consolas, monospace',size:14}}},y:{title:{display:true,text:'Balance units'},grid:{color:tok('--line','#1c2a42')},ticks:{callback:v=>v.toLocaleString(),font:{family:'Consolas, monospace',size:14}}}}}
  });
}

function renderStratTable(bs){
  const tbody=document.getElementById('strat-tbody');
  tbody.innerHTML='';
  if(!Object.keys(bs).length){tbody.innerHTML='<tr><td colspan="7" style="color:var(--muted);text-align:center;padding:20px">No strategy data</td></tr>';return;}
  Object.entries(bs).forEach(([name,s])=>{
    const wr=s.win_rate,wc=col(wr,55,45,0);
    const rc=s.total_r>=0?'var(--green)':'var(--red)';
    const observed=s.total_r>0?'POSITIVE R':s.total_r<0?'NEGATIVE R':'FLAT R';
    const verdict=`<span class="badge" style="color:${rc};border-color:${rc}">${observed}</span>`;
    tbody.innerHTML+=`<tr>
      <td>${esc(name)}</td><td>${s.total}</td>
      <td style="color:${wc}">${wr}%</td>
      <td><div class="wrbar"><div class="wrfill" style="width:${wr}%;background:${wc}"></div></div></td>
      <td style="color:${rc}">${s.total_r>=0?'+':''}${s.total_r}R</td>
      <td style="color:${rc}">${s.avg_r>=0?'+':''}${s.avg_r}R</td>
      <td>${verdict}</td></tr>`;
  });
}

function renderTypeChart(bt){
  const labels=Object.keys(bt),vals=labels.map(k=>bt[k].win_rate||0);
  const colors=vals.map(v=>v>=55?tokRgba('--green',.7,'#00e096'):v>=45?tokRgba('--gold',.7,'#f0b429'):tokRgba('--red',.7,'#ff3355'));
  if(typeChart) typeChart.destroy();
  if(!chartAvailable('type-chart'))return;
  typeChart=new Chart(document.getElementById('type-chart').getContext('2d'),{
    type:'bar',data:{labels,datasets:[{data:vals,backgroundColor:colors,borderRadius:3,borderSkipped:false}]},
    options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},
      scales:{x:{ticks:{font:{family:'Consolas, monospace',size:14}}},
              y:{min:0,max:100,grid:{color:tok('--line','#1c2a42')},ticks:{callback:v=>v+'%',font:{family:'Consolas, monospace',size:14}}}}}
  });
}

function renderStratChart(bs){
  const top10=Object.entries(bs).slice(0,10);
  const labels=top10.map(([n])=>n.length>22?n.slice(0,22)+'...':n);
  const vals=top10.map(([,s])=>s.win_rate||0);
  const colors=vals.map(v=>v>=55?tokRgba('--green',.7,'#00e096'):v>=45?tokRgba('--gold',.7,'#f0b429'):tokRgba('--red',.7,'#ff3355'));
  if(stratChart) stratChart.destroy();
  if(!chartAvailable('strat-chart'))return;
  stratChart=new Chart(document.getElementById('strat-chart').getContext('2d'),{
    type:'bar',data:{labels,datasets:[{data:vals,backgroundColor:colors,borderRadius:3,borderSkipped:false}]},
    options:{responsive:true,maintainAspectRatio:false,indexAxis:'y',plugins:{legend:{display:false}},
      scales:{x:{min:0,max:100,grid:{color:tok('--line','#1c2a42')},ticks:{callback:v=>v+'%',font:{family:'Consolas, monospace',size:14}}},
              y:{ticks:{font:{family:'system-ui, sans-serif',size:14}}}}}
  });
}

function renderRegime(data){
  const grid=document.getElementById('regime-grid');
  grid.innerHTML='';
  const cols={TRENDING_UP:'var(--green)',TRENDING_DOWN:'var(--red)',RANGING:'var(--gold)',VOLATILE:'var(--orange)',BREAKOUT:'var(--cyan)',NEUTRAL:'var(--muted)'};
  Object.entries(data).forEach(([tf,r])=>{
    const regime=r.regime||r;
    const rname=typeof regime==='string'?regime:(r.regime||'—');
    const rdesc=typeof r==='object'&&r.description?(r.description||'').split('.')[0]+'.':'';
    const rbest=(r.best||[]);
    const ravoid=(r.avoid||[]);
    const col=cols[rname]||'var(--text)';
    const adx=r.adx||r.confidence_adj||'';
    const bestHtml=rbest.map(s=>`<span class="rpill" style="color:var(--green);border-color:var(--green);background:color-mix(in srgb,var(--green) 10%,var(--panel))">${esc(s)}</span>`).join('');
    const avoidHtml=ravoid.map(s=>`<span class="rpill" style="color:var(--red);border-color:var(--red);background:color-mix(in srgb,var(--red) 10%,var(--panel))">${esc(s)}</span>`).join('');
    grid.innerHTML+=`<div class="rcard">
      <div class="rtf">${esc(tf)}</div>
      <div class="rname" style="color:${col}">${esc(rname)}</div>
      <div class="rdesc">${esc(rdesc)}</div>
      ${adx?`<div class="radx">ADX:${adx} Adj:${r.confidence_adj>=0?'+':''}${r.confidence_adj}%</div>`:''}
      ${bestHtml?`<div class="rbest">Best strategies</div>${bestHtml}`:''}
      ${avoidHtml?`<div class="rbest" style="color:var(--red)">Avoid now</div>${avoidHtml}`:''}
    </div>`;
  });
}

async function loadConfluence(){
 if(loadConfluence.busy)return;loadConfluence.busy=true;
 try{
    const d=await window.XauWorkspaceUI.fetchJSON('/api/confluence');
    if(d.error||!d.buy||!d.sell)throw Error('Live context unavailable');
    ['buy','sell'].forEach(dir=>{
      const dd=d[dir]; if(!dd) return;
      const gc=document.getElementById('cg-'+dir);
      const ca=document.getElementById('ca-'+dir);
      const cr=document.getElementById('cr-'+dir);
      const sc=dd.score;
      if(typeof sc !== 'number' || !Number.isFinite(sc)){
        gc.textContent='—';gc.style.color='var(--muted)';ca.textContent=dd.action||'Live context unavailable';cr.textContent='';return;
      }
      gc.textContent=sc+' / '+dd.max_score;
      gc.style.color='var(--text)';
      ca.textContent=dd.action||'—';
      cr.innerHTML=(dd.reasons||[]).slice(0,6).map(r=>`<div class="confreason">${esc(r)}</div>`).join('');
    });
  }catch(e){for(const dir of ['buy','sell']){document.getElementById('cg-'+dir).textContent='—';document.getElementById('ca-'+dir).textContent='Live context unavailable';document.getElementById('cr-'+dir).textContent='Waiting for a successful scanner response.';}}finally{loadConfluence.busy=false;}
}

window.addEventListener('xau:themechange',()=>{if(typeof Chart==='undefined')return;const style=getComputedStyle(document.documentElement),text=style.getPropertyValue('--muted').trim(),line=style.getPropertyValue('--line').trim();Chart.defaults.color=text;Chart.defaults.borderColor=line;for(const chart of [eqChart,mcChart,typeChart,stratChart])if(chart){chart.options.color=text;for(const scale of Object.values(chart.options.scales||{})){if(scale.ticks)scale.ticks.color=text;if(scale.title)scale.title.color=text;if(scale.grid)scale.grid.color=line;}chart.update('none');}});
// Init
loadResults();
loadConfluence();
setInterval(loadConfluence,8000);

// Also check if a backtest is already running
async function checkRunningStatus(){
  try{
    const r=await fetch('/api/backtest/status');
    const d=await r.json();
    if(d.running){
      showProgress(true);
      document.getElementById('run-btn').disabled=true;
      updateProgress(d);
      startPolling();
    }
  }catch(e){}
}
checkRunningStatus();
