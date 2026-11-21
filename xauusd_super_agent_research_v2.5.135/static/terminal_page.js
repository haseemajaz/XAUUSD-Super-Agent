/* Extracted from xau_terminal.html in v2.5.136 (One Look, Step 3).
   Loaded with a plain script tag at the exact position and order
   the inline block occupied. Behaviour unchanged. The terminal's
   hand-drawn canvas rendering is deliberate (see README). */
const TF=['M1','M5','M15','M30','H1','H4','D1','W1'];
const COLORS={grid:'#1c222a',text:'#8c98a7',up:'#72bc8f',down:'#e97366',blue:'#5e9fe8',gold:'#eac26b',purple:'#bf8eda',orange:'#de9255',cyan:'#4fb9c9'};
const INDICATORS=[
 {id:'ema20',label:'EMA 20',kind:'overlay',color:COLORS.blue,period:20},{id:'ema50',label:'EMA 50',kind:'overlay',color:COLORS.gold,period:50},{id:'sma200',label:'SMA 200',kind:'overlay',color:COLORS.purple,period:200},{id:'bb',label:'Bollinger Bands 20, 2',kind:'overlay',color:COLORS.cyan},{id:'vwap',label:'Tick-weighted day avg',kind:'overlay',color:COLORS.orange},{id:'volume',label:'Tick volume',kind:'study',color:COLORS.blue},{id:'rsi',label:'RSI 14',kind:'study',color:COLORS.purple},{id:'macd',label:'MACD 12, 26, 9',kind:'study',color:COLORS.blue},{id:'atr',label:'ATR 14',kind:'study',color:COLORS.orange}
];
const S={layout:1,active:0,tf:['M1','M5','M15','H1'],tool:'cursor',indicators:new Set(['ema20','ema50','volume','rsi']),charts:[],drawings:{},alerts:[],last:0,prior:0,state:null,replay:false,replayIndex:null,playTimer:null};
function validDrawingScope(s){return !!s&&typeof s.account==='string'&&/^[0-9a-f]{64}$/.test(s.account)&&typeof s.symbol==='string'&&s.symbol.trim()===s.symbol&&s.symbol.length>0&&s.symbol.length<=128}
function sameDrawingScope(a,b){return validDrawingScope(a)&&validDrawingScope(b)&&a.account===b.account&&a.symbol===b.symbol}
function loadLocal(){try{
 const x=JSON.parse(localStorage.getItem('xauStudio')||'{}');if(!x||typeof x!=='object')return;
 if([1,2,4].includes(x.layout))S.layout=x.layout;
 if(Array.isArray(x.tf))S.tf=S.tf.map((fallback,i)=>TF.includes(x.tf[i])?x.tf[i]:fallback);
 if(Array.isArray(x.indicators))S.indicators=new Set(x.indicators.filter(id=>INDICATORS.some(ind=>ind.id===id)));
 const point=p=>p&&Number.isFinite(p.p)&&p.p>0&&((typeof p.t==='string'&&p.t.trim().length>0&&p.t.length<=256)||(Number.isInteger(p.i)&&p.i>=0));
 const pricePoint=p=>p&&Number.isFinite(p.p)&&p.p>0;
 if(x.drawings&&typeof x.drawings==='object'&&!Array.isArray(x.drawings))for(const tf of TF)if(Array.isArray(x.drawings[tf]))S.drawings[tf]=x.drawings[tf].filter(d=>d&&['hline','vline','trend','rect','fib','measure'].includes(d.type)&&(d.type==='hline'?pricePoint(d.a):point(d.a))&&(['hline','vline'].includes(d.type)||point(d.b))).map(d=>({type:d.type,a:d.a,...(d.b?{b:d.b}:{}),...(validDrawingScope(d.scope)?{scope:d.scope}:{}),color:COLORS.blue}));
 if(Array.isArray(x.alerts))S.alerts=x.alerts.filter(a=>a&&['cross','above','below'].includes(a.condition)&&Number.isFinite(a.price)&&a.price>0&&TF.includes(a.tf)).map(a=>({id:a.id,condition:a.condition,price:a.price,tf:a.tf,note:String(a.note||''),...(validDrawingScope(a.scope)?{scope:a.scope}:{}),active:a.active===true&&validDrawingScope(a.scope),last:null}));
 }catch(e){}}
function saveWorkspace(silent=false){try{localStorage.setItem('xauStudio',JSON.stringify({layout:S.layout,tf:S.tf,indicators:[...S.indicators],drawings:S.drawings,alerts:S.alerts}));if(!silent)toast('Workspace saved','Layouts, studies, drawings, and alerts are stored in this browser.');return true;}catch(e){if(!saveWorkspace.warned){saveWorkspace.warned=true;toast('Browser storage unavailable','Changes work for this session but cannot be saved.');}return false;}}
function ema(a,p){const k=2/(p+1),o=[];let v=a[0]||0;for(let i=0;i<a.length;i++){v=i?a[i]*k+v*(1-k):a[i];o.push(v)}return o}function sma(a,p){let s=0;return a.map((v,i)=>{s+=v;if(i>=p)s-=a[i-p];return i>=p-1?s/p:null})}function stdev(a,p){return a.map((_,i)=>{if(i<p-1)return null;const x=a.slice(i-p+1,i+1),m=x.reduce((q,v)=>q+v,0)/p;return Math.sqrt(x.reduce((q,v)=>q+(v-m)**2,0)/p)})}
function rsi(a,p=14){const out=Array(a.length).fill(null);let ag=0,al=0;for(let i=1;i<a.length;i++){const d=a[i]-a[i-1],g=Math.max(0,d),l=Math.max(0,-d);if(i<=p){ag+=g;al+=l;if(i===p){ag/=p;al/=p}}else{ag=(ag*(p-1)+g)/p;al=(al*(p-1)+l)/p}if(i>=p)out[i]=ag===0&&al===0?50:al===0?100:100-100/(1+ag/al)}return out}
function atr(d,p=14){const tr=d.map((x,i)=>Math.max(x.h-x.l,i?Math.abs(x.h-d[i-1].c):0,i?Math.abs(x.l-d[i-1].c):0));return sma(tr,p)}
function esc(v){return String(v??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]))}function fmt(v,n=2){return typeof v==='number'&&Number.isFinite(v)?v.toFixed(n):'—'}function timeLabel(t){const value=String(t).replace(' ','T');if(!/(Z|[+-]\d{2}:\d{2})$/i.test(value))return String(t);const d=new Date(value);return isNaN(d)?String(t).slice(5,16):d.toLocaleString([],{month:'short',day:'2-digit',hour:'2-digit',minute:'2-digit'})}
// A tick-weighted typical-price proxy over the loaded candles of each source date.
// It is not exchange VWAP and the first loaded date may be partial.
function tickWeightedDayAverage(rows){
 let day=null,mean=null,logWeight=null,invalid=false,unknownDate=false;
 return rows.map(row=>{
  const stamp=typeof row?.t==='string'?row.t:'';
  if(!/^\d{4}-\d{2}-\d{2}[T ]/.test(stamp))unknownDate=true;
  if(unknownDate)return null;
  const date=stamp.slice(0,10);
  if(date!==day){day=date;mean=null;logWeight=null;invalid=false}
  const {h,l,c,v}=row;
  if(![h,l,c,v].every(x=>typeof x==='number'&&Number.isFinite(x))||l<=0||h<l||c<l||c>h||v<0)invalid=true;
  if(invalid)return null;
  if(v===0)return mean;
  // This form avoids both typical-price and weighted-sum overflow.
  const typical=h-(h-l)/3-(h-c)/3, logV=Math.log(v);
  if(logWeight===null){mean=typical;logWeight=logV}
  else{
   const ratio=1/(1+Math.exp(logWeight-logV));
   mean=mean*(1-ratio)+typical*ratio;
   const high=Math.max(logWeight,logV),low=Math.min(logWeight,logV);
   logWeight=high+Math.log1p(Math.exp(low-high));
  }
  if(!Number.isFinite(mean)||mean<=0||!Number.isFinite(logWeight)){invalid=true;return null}
  return mean;
 });
}
class Chart{
 constructor(el,index){this.el=el;this.index=index;this.canvas=el.querySelector('canvas');this.ctx=this.canvas.getContext('2d');this.data=[];this.view=110;this.offset=0;this.cross=null;this.drag=null;this.pending=null;this.tf=S.tf[index];this.bind();this.observer=new ResizeObserver(()=>this.resize());this.observer.observe(el)}
 resize(){const r=this.el.getBoundingClientRect(),d=devicePixelRatio||1;if(r.width<500&&this.view>70)this.view=70;this.canvas.width=Math.max(1,Math.floor(r.width*d));this.canvas.height=Math.max(1,Math.floor(r.height*d));this.canvas.style.width=r.width+'px';this.canvas.style.height=r.height+'px';this.ctx.setTransform(d,0,0,d,0,0);this.w=r.width;this.h=r.height;this.draw()}
 bind(){this.el.addEventListener('pointerdown',e=>this.down(e));this.el.addEventListener('pointermove',e=>this.move(e));this.el.addEventListener('pointerup',e=>this.up(e));this.el.addEventListener('pointerleave',()=>{this.cross=null;renderCursorStatus();this.draw()});this.el.addEventListener('wheel',e=>{e.preventDefault();const before=this.view;this.view=Math.max(25,Math.min(this.data.length||500,this.view+(e.deltaY>0?10:-10)));this.offset=Math.max(0,Math.min(this.data.length-this.view,this.offset+Math.round((this.view-before)/2)));this.draw()},{passive:false});this.el.addEventListener('click',()=>activateChart(this.index))}
 async load(tf){
 if(S.replay)return;
 const requestId=(this.loadRequest||0)+1;this.loadRequest=requestId;
 if(this.controller)this.controller.abort();const controller=this.controller=new AbortController(),timer=setTimeout(()=>controller.abort(),6000);
 this.tf=tf;this.el.querySelector('.chart-name').textContent='XAUUSD · '+tf;
 // Do not leave an older publication visible while a replacement loads.
 this.data=[];this._full=null;this.feedScope=null;this.calc={};this.ctx.clearRect(0,0,this.w||0,this.h||0);this.el.querySelector('.legend').textContent='';this.el.querySelector('.chart-meta').textContent='';this.el.querySelector('.empty').classList.add('show');this.el.querySelector('.empty strong').textContent='Loading '+tf+' candles';this.el.querySelector('.empty span').textContent='Waiting for candles matching the current quote publication.';if(S.active===this.index)updateSide();
 try{const r=await fetch('/api/chart/'+tf+'?bars=500',{cache:'no-store',signal:controller.signal});
 if(requestId!==this.loadRequest||this.tf!==tf||S.replay)return;
 if(!r.ok)throw new Error('Chart request failed. Try Refresh charts.');
 const j=await r.json();
 if(requestId!==this.loadRequest||this.tf!==tf||S.replay)return;
 if(!S.state||!window.XauLiveSafety.isFresh(S.state))throw new Error('Waiting for a recent verified quote. Try Refresh charts.');
 if(j.ready!==true||j.stale!==false)throw new Error('Chart feed unavailable or stale. Try Refresh charts after the next scan.');
 if(!window.XauLiveSafety.chartMatchesSnapshot(S.state,j,tf))throw new Error('Chart and quote are not from the same current publication. Refresh after the next scan.');
 if(!Array.isArray(j.candles)||!j.candles.every(x=>x&&['o','h','l','c','v'].every(k=>typeof x[k]==='number'&&Number.isFinite(x[k]))&&x.l>0&&x.v>=0&&x.h>=Math.max(x.o,x.c)&&x.l<=Math.min(x.o,x.c)&&typeof x.t==='string'))throw Error('Invalid candle geometry');
 this.data=j.candles.map(x=>({...x}));this.feedScope={account:j.publication.account_identity_sha256,symbol:j.symbol};this._full=null;this.offset=0;this.view=Math.min(Math.max(60,this.view),this.data.length||110);
 this.el.querySelector('.empty').classList.toggle('show',!this.data.length);if(!this.data.length){this.calc={};this.ctx.clearRect(0,0,this.w||0,this.h||0);this.el.querySelector('.legend').textContent='';this.el.querySelector('.chart-meta').textContent='';this.el.querySelector('.empty strong').textContent='No closed candles';this.el.querySelector('.empty span').textContent='The verified publication contains no candles for '+tf+'. Try Refresh charts after the next scanner cycle.';}else{this.compute();this.draw();}updateSide();
 }catch(e){if(requestId!==this.loadRequest||S.replay)return;this.data=[];this._full=null;this.calc={};this.ctx.clearRect(0,0,this.w||0,this.h||0);this.el.querySelector('.legend').textContent='';this.el.querySelector('.chart-meta').textContent='';this.el.querySelector('.empty').classList.add('show');this.el.querySelector('.empty strong').textContent='Chart unavailable';this.el.querySelector('.empty span').textContent=e.name==='AbortError'?'The request timed out. The next scanner refresh will retry.':(e.name==='TypeError'||e.name==='SyntaxError')?'Could not read the chart response. Try Refresh charts.':e.message||'Feed unavailable';if(S.active===this.index)updateSide();}
 finally{clearTimeout(timer);}
 }
 compute(){const c=this.data.map(x=>x.c);this.calc={ema20:ema(c,20),ema50:ema(c,50),sma200:sma(c,200),rsi:rsi(c),atr:atr(this.data)};const m=sma(c,20),sd=stdev(c,20);this.calc.bbU=m.map((v,i)=>v==null?null:v+2*sd[i]);this.calc.bbL=m.map((v,i)=>v==null?null:v-2*sd[i]);this.calc.vwap=tickWeightedDayAverage(this.data);const e12=ema(c,12),e26=ema(c,26);this.calc.macd=e12.map((x,i)=>x-e26[i]);this.calc.signal=ema(this.calc.macd,9)}
 range(){const end=Math.max(0,this.data.length-this.offset),start=Math.max(0,end-this.view);return{start,end,rows:this.data.slice(start,end)}}
 geom(){const {start,end,rows}=this.range(),study=S.indicators.has('rsi')||S.indicators.has('macd')||S.indicators.has('atr')||S.indicators.has('volume');const left=8,right=84,top=Math.max(this.w<650?86:110,this.el.querySelector('.legend').offsetTop+this.el.querySelector('.legend').offsetHeight+16),bottom=study?Math.max(128,this.h*.28):24,priceH=Math.max(80,this.h-top-bottom);let lo=Math.min(...rows.map(x=>x.l)),hi=Math.max(...rows.map(x=>x.h));for(const id of ['ema20','ema50','sma200','vwap'])if(S.indicators.has(id)){const arr=this.calc[id];for(let i=start;i<end;i++)if(arr[i]!=null){lo=Math.min(lo,arr[i]);hi=Math.max(hi,arr[i])}}if(S.indicators.has('bb'))for(const arr of [this.calc.bbL,this.calc.bbU])for(let i=start;i<end;i++)if(arr[i]!=null){lo=Math.min(lo,arr[i]);hi=Math.max(hi,arr[i])}const pad=(hi-lo||1)*.08;lo-=pad;hi+=pad;const cw=(this.w-left-right)/Math.max(1,rows.length);return{start,end,rows,left,right,top,bottom,priceH,lo,hi,cw,x:i=>left+(i-start+.5)*cw,y:p=>top+(hi-p)/(hi-lo)*priceH,p:y=>hi-(y-top)/priceH*(hi-lo)}}
 draw(){if(!this.w||!this.data.length)return;this.legend(this.range());const c=this.ctx,g=this.geom();c.clearRect(0,0,this.w,this.h);c.fillStyle=getComputedStyle(document.documentElement).getPropertyValue('--panel').trim()||'#20252d';c.fillRect(0,0,this.w,this.h);this.grid(c,g);if(S.indicators.has('bb')){this.line(c,g,this.calc.bbU,COLORS.cyan,.8);this.line(c,g,this.calc.bbL,COLORS.cyan,.8)}for(const id of ['ema20','ema50','sma200','vwap'])if(S.indicators.has(id))this.line(c,g,this.calc[id],INDICATORS.find(x=>x.id===id).color,1.25);this.candles(c,g);this.drawings(c,g);this.studies(c,g);this.axes(c,g);if(this.cross)this.crosshair(c,g);this.legend(g)}
 grid(c,g){c.strokeStyle=COLORS.grid;c.lineWidth=1;c.beginPath();for(let i=0;i<6;i++){const y=g.top+i*g.priceH/5;c.moveTo(g.left,y+.5);c.lineTo(this.w-g.right,y+.5)}for(let i=0;i<8;i++){const x=g.left+i*(this.w-g.left-g.right)/7;c.moveTo(x+.5,g.top);c.lineTo(x+.5,g.top+g.priceH)}c.stroke()}
 candles(c,g){g.rows.forEach((d,j)=>{const i=g.start+j,x=g.x(i),o=g.y(d.o),cl=g.y(d.c),h=g.y(d.h),l=g.y(d.l),col=d.c>=d.o?COLORS.up:COLORS.down,w=Math.max(1,Math.min(12,g.cw*.64));c.strokeStyle=col;c.fillStyle=col;c.beginPath();c.moveTo(x,h);c.lineTo(x,l);c.stroke();c.fillRect(x-w/2,Math.min(o,cl),w,Math.max(1,Math.abs(cl-o)))})}
 line(c,g,a,color,width=1){c.strokeStyle=color;c.lineWidth=width;c.beginPath();let on=false;for(let i=g.start;i<g.end;i++){if(a[i]==null||!isFinite(a[i])){on=false;continue}const x=g.x(i),y=g.y(a[i]);if(!on){c.moveTo(x,y);on=true}else c.lineTo(x,y)}c.stroke()}
 axes(c,g){c.fillStyle=COLORS.text;c.font='14px Consolas';c.textAlign='left';for(let i=0;i<6;i++){const p=g.hi-(g.hi-g.lo)*i/5,y=g.top+g.priceH*i/5;c.fillText(fmt(p),this.w-g.right+7,y+3)}c.textAlign='center';const ticks=Math.max(2,Math.min(6,Math.floor((this.w-g.left-g.right)/125)+1));for(let i=0;i<ticks;i++){const idx=Math.min(g.end-1,g.start+Math.floor((g.rows.length-1)*i/Math.max(1,ticks-1)));if(idx>=0)c.fillText(new Date(this.data[idx].t).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}),Math.max(42,Math.min(this.w-g.right-28,g.x(idx))),g.top+g.priceH+15)}}
 studyScale(g,id){const top=g.top+g.priceH+24,plotTop=top+36,plotBottom=this.h-12;let values;if(id==='volume')values=g.rows.map(x=>x.v);else values=(this.calc[id]||[]).slice(g.start,g.end);if(id==='macd')values=values.concat((this.calc.signal||[]).slice(g.start,g.end));values=values.filter(Number.isFinite);let lo,hi;if(id==='rsi'){lo=0;hi=100}else if(id==='volume'){lo=0;hi=Math.max(1,...values)}else if(values.length){lo=Math.min(...values);hi=Math.max(...values);if(id==='macd'){lo=Math.min(0,lo);hi=Math.max(0,hi)}const pad=(hi-lo||Math.max(Math.abs(hi)*.05,1))*.08;lo-=pad;hi+=pad}const validRange=Number.isFinite(lo)&&Number.isFinite(hi)&&hi>lo&&Number.isFinite(hi-lo);return{top,plotTop,plotBottom,lo,hi,ready:values.length>0&&plotBottom>plotTop&&validRange,y:v=>plotTop+(hi-v)/(hi-lo)*(plotBottom-plotTop)}}
 studies(c,g){const id=['volume','rsi','macd','atr'].find(x=>S.indicators.has(x));if(!id)return;const q=this.studyScale(g,id),end=g.end,last=end-1,style=getComputedStyle(document.documentElement);c.fillStyle=style.getPropertyValue('--panel2').trim()||'#262d37';c.fillRect(0,q.top-3,this.w,this.h-q.top+3);c.fillStyle=COLORS.text;c.font='14px Consolas';c.textAlign='left';const val=v=>window.XauStudySafety.value(v),value=id==='volume'?String(this.data[last]?.v??'—'):val(this.calc[id]?.[last]);const detail=id==='rsi'?'14 · '+value:id==='atr'?'14 · '+value:id==='macd'?value+' | Signal9 '+val(this.calc.signal?.[last]):value+' · tick volume';c.save();c.beginPath();c.rect(78,q.top-3,Math.max(1,this.w-94),30);c.clip();c.fillText(detail,80,q.top+16);c.restore();c.fillText(id==='volume'?'TICKS':id.toUpperCase(),8,q.top+16);if(!q.ready){c.fillText('Study unavailable or more candles needed.',8,q.top+40);return}const right=this.w-g.right;const axisValues=id==='macd'?[q.hi,q.lo,0]:[q.hi,q.lo];const axisFormat=id==='rsi'?null:window.XauStudySafety.axis(axisValues,g.right-14,s=>c.measureText(s).width);if(id!=='rsi'&&!axisFormat){c.fillText('Study scale unavailable; expand chart.',8,q.top+40);return}
 const guide=(v,label,dashed=true)=>{const y=q.y(v);c.strokeStyle=COLORS.grid;c.lineWidth=1;c.setLineDash(dashed?[3,3]:[]);c.beginPath();c.moveTo(g.left,y);c.lineTo(right,y);c.stroke();c.setLineDash([]);c.fillStyle=COLORS.text;c.fillText(label,right+7,Math.max(q.plotTop+5,Math.min(q.plotBottom,y+4)))};
 if(id==='rsi'){const levels=q.plotBottom-q.plotTop<90?[70,30]:[100,70,30,0];for(const v of levels)guide(v,String(v),v===30||v===70)}else{guide(q.hi,axisFormat(q.hi),false);guide(q.lo,axisFormat(q.lo),false);if(id==='macd'&&q.y(0)>q.plotTop+16&&q.y(0)<q.plotBottom-16)guide(0,'0')}
 c.save();c.beginPath();c.rect(g.left,q.plotTop,Math.max(1,right-g.left),q.plotBottom-q.plotTop);c.clip();if(id==='volume'){g.rows.forEach((d,j)=>{const y=q.y(d.v);c.fillStyle=d.c>=d.o?style.getPropertyValue('--green').trim():style.getPropertyValue('--red').trim();c.globalAlpha=.5;c.fillRect(g.x(g.start+j)-g.cw*.28,y,g.cw*.56,q.plotBottom-y)});c.globalAlpha=1}else{const series=(a,color,dashed=false)=>{c.strokeStyle=color;c.lineWidth=1.4;c.setLineDash(dashed?[5,3]:[]);c.beginPath();let on=false;for(let i=g.start;i<end;i++){if(!Number.isFinite(a?.[i])){on=false;continue}const x=g.x(i),y=q.y(a[i]);if(on)c.lineTo(x,y);else{c.moveTo(x,y);on=true}}c.stroke();c.setLineDash([])};series(this.calc[id],id==='rsi'?COLORS.purple:id==='atr'?COLORS.orange:COLORS.blue);if(id==='macd')series(this.calc.signal,COLORS.gold,true)}c.restore();
 // Direct title and line keys remain legible independently of color.
 if(id==='macd'){c.strokeStyle=COLORS.blue;c.lineWidth=2;c.beginPath();c.moveTo(8,q.top+25);c.lineTo(38,q.top+25);c.stroke();c.setLineDash([5,3]);c.strokeStyle=COLORS.gold;c.beginPath();c.moveTo(44,q.top+25);c.lineTo(74,q.top+25);c.stroke();c.setLineDash([])}
 }

 drawingList(){return S.drawings[this.tf]||(S.drawings[this.tf]=[])}
 // Exact source timestamp identity only. Duplicate/missing anchors must never be guessed.
 anchorIndex(point){if(!point||typeof point.t!=='string'||!point.t.trim())return -1;let found=-1;for(let i=0;i<this.data.length;i++)if(this.data[i].t===point.t){if(found!==-1)return -1;found=i}return found}
 drawingState(d){if(d.type==='hline')return 'Price-only line';if(typeof d.a?.t!=='string'||(d.b&&typeof d.b.t!=='string'))return 'Legacy position unverified · hidden';if(!validDrawingScope(d.scope))return 'Feed identity unverified · hidden';if(!sameDrawingScope(d.scope,this.feedScope))return 'Feed identity unavailable or changed · hidden';if(this.anchorIndex(d.a)<0||(d.b&&this.anchorIndex(d.b)<0))return 'Anchor missing or ambiguous · hidden';return 'Anchored to loaded candles'}
 drawings(c,g){
  c.save();c.beginPath();c.rect(g.left,g.top,Math.max(0,this.w-g.right-g.left),g.priceH);c.clip();
  for(const d of this.drawingList()){
   if(d.type!=='hline'&&this.drawingState(d)!=='Anchored to loaded candles')continue;
   const map=p=>({x:g.x(this.anchorIndex(p)),y:g.y(p.p)}),a=d.type==='hline'?{x:g.left,y:g.y(d.a.p)}:map(d.a),b=d.b?map(d.b):a;
   c.strokeStyle=d.color||COLORS.blue;c.fillStyle=c.strokeStyle;c.lineWidth=1.2;c.setLineDash(d.type==='measure'?[4,3]:[]);
   if(d.type==='hline'){c.beginPath();c.moveTo(g.left,a.y);c.lineTo(this.w-g.right,a.y);c.stroke()}
   else if(d.type==='vline'){c.beginPath();c.moveTo(a.x,g.top);c.lineTo(a.x,g.top+g.priceH);c.stroke()}
   else if(d.type==='rect'){c.fillStyle='rgba(94,159,232,.08)';c.fillRect(Math.min(a.x,b.x),Math.min(a.y,b.y),Math.abs(b.x-a.x),Math.abs(b.y-a.y));c.strokeRect(Math.min(a.x,b.x),Math.min(a.y,b.y),Math.abs(b.x-a.x),Math.abs(b.y-a.y))}
   else if(d.type==='fib'){for(const r of [0,.236,.382,.5,.618,.786,1]){const y=a.y+(b.y-a.y)*r;c.beginPath();c.moveTo(Math.min(a.x,b.x),y);c.lineTo(Math.max(a.x,b.x),y);c.stroke();c.font='14px Consolas';c.fillText(r.toString(),Math.max(a.x,b.x)+3,y)}}
   else{c.beginPath();c.moveTo(a.x,a.y);c.lineTo(b.x,b.y);c.stroke();if(d.type==='measure'){const diff=d.b.p-d.a.p,pct=diff/d.a.p*100;c.font='14px Consolas';c.fillText(`${diff>=0?'+':''}${fmt(diff)} (${fmt(pct)}%)`,b.x+5,b.y)}}c.setLineDash([]);
  }c.restore();
 }
 pos(e){const r=this.canvas.getBoundingClientRect(),g=this.geom(),x=e.clientX-r.left,y=e.clientY-r.top,i=Math.max(g.start,Math.min(g.end-1,Math.round(g.start+(x-g.left)/g.cw-.5))),p=g.p(y);return{x,y,i,p,g}}
 down(e){
  if((S.replay&&this.index!==S.active)||!this.data.length)return;activateChart(this.index);const q=this.pos(e);
  if(S.tool==='cursor'){this.drag={x:e.clientX,offset:this.offset};this.canvas.setPointerCapture(e.pointerId);return}
  if(q.x<q.g.left||q.x>this.w-q.g.right||q.y<q.g.top||q.y>q.g.top+q.g.priceH||!Number.isFinite(q.p)||q.p<=0){toast('Drawing not placed','Choose a point inside the price chart.');return}
  const t=this.data[q.i]?.t,anchor={t,p:q.p};
  if(S.tool!=='hline'&&(!validDrawingScope(this.feedScope)||typeof t!=='string'||!t.trim()||t.length>256||this.anchorIndex(anchor)!==q.i)){toast('Drawing not placed','This candle needs a unique source timestamp.');return}
  const one=['hline','vline'].includes(S.tool);
  if(one){this.drawingList().push({type:S.tool,a:S.tool==='hline'?{p:q.p}:anchor,...(S.tool==='hline'?{}:{scope:{...this.feedScope}}),color:COLORS.blue});saveWorkspace(true);renderObjects();this.draw();setTool('cursor')}
  else if(!this.pending){this.pending={type:S.tool,a:anchor,scope:{...this.feedScope},color:COLORS.blue}}
  else{if(this.pending.type!==S.tool||!sameDrawingScope(this.pending.scope,this.feedScope)||this.anchorIndex(this.pending.a)<0){this.pending=null;toast('Drawing not placed','The first anchor is no longer available. Start the drawing again.');return}this.pending.b=anchor;this.drawingList().push(this.pending);this.pending=null;saveWorkspace(true);renderObjects();this.draw();setTool('cursor')}
 }
 move(e){if((S.replay&&this.index!==S.active)||!this.data.length)return;const q=this.pos(e);this.cross=q;const d=this.data[q.i];renderCursorStatus(this,q.i);if(this.drag){const dx=e.clientX-this.drag.x;this.offset=Math.max(0,Math.min(Math.max(0,this.data.length-this.view),this.drag.offset+Math.round(dx/q.g.cw)));this.draw()}else this.draw()}
 up(e){if(this.drag){this.drag=null;try{this.canvas.releasePointerCapture(e.pointerId)}catch(_){}}}
 crosshair(c,g){const {x,y}=this.cross;if(x<g.left||x>this.w-g.right||y<g.top||y>g.top+g.priceH)return;const style=getComputedStyle(document.documentElement);c.strokeStyle=style.getPropertyValue('--line2').trim()||'#5d6875';c.setLineDash([3,3]);c.beginPath();c.moveTo(x,g.top);c.lineTo(x,g.top+g.priceH);c.moveTo(g.left,y);c.lineTo(this.w-g.right,y);c.stroke();c.setLineDash([]);c.fillStyle=style.getPropertyValue('--raised').trim()||'#303844';c.fillRect(this.w-g.right,y-9,g.right,18);c.fillStyle=style.getPropertyValue('--text').trim()||'#fff';c.font='14px Consolas';c.fillText(fmt(g.p(y)),this.w-g.right+5,y+3)}
 legend(g){const last=this.data[g.end-1];if(!last)return;const parts=[];for(const id of ['ema20','ema50','sma200','vwap'])if(S.indicators.has(id)){const ind=INDICATORS.find(x=>x.id===id),v=this.calc[id][g.end-1];parts.push(`<span class="legend-item"><i style="border-color:${ind.color}" aria-hidden="true"></i>${esc(ind.label)} <b>${v==null?'—':fmt(v)}</b></span>`)}if(S.indicators.has('bb'))parts.push(`<span class="legend-item"><i style="border-color:${COLORS.cyan}" aria-hidden="true"></i>BB 20, 2 <b>${this.calc.bbL[g.end-1]==null?'—':fmt(this.calc.bbL[g.end-1])} / ${this.calc.bbU[g.end-1]==null?'—':fmt(this.calc.bbU[g.end-1])}</b></span>`);this.el.querySelector('.legend').innerHTML=parts.join('');this.el.querySelector('.chart-meta').textContent=`O ${fmt(last.o)} H ${fmt(last.h)} L ${fmt(last.l)} C ${fmt(last.c)}`}
}
function chartHTML(i){return `<section class="chart ${i===S.active?'active':''}" data-index="${i}" tabindex="-1" role="region" aria-label="Chart ${i+1} · XAUUSD · ${S.tf[i]}" aria-current="${i===S.active?'true':'false'}"><div class="chart-head"><span class="chart-name">XAUUSD · ${S.tf[i]}</span><span class="active-chart-marker">Active</span><span class="chart-meta mono">—</span></div><div class="legend mono"></div><canvas></canvas><div class="replay-other"><div><strong>Chart hidden during replay</strong><span>Only the active chart is replayed. Close replay to restore other charts.</span></div></div><div class="empty show"><div><strong>Waiting for ${S.tf[i]} candles</strong><br><span>Start MT5 and the Super Agent server.</span></div></div></section>`}
function setLayout(n){if(S.replay){toast('Historical replay','Close replay before changing the chart layout.');return}if(![1,2,4].includes(n))return;for(const chart of S.charts){chart.loadRequest=(chart.loadRequest||0)+1;chart.controller?.abort();chart.observer?.disconnect();}S.active=Math.min(S.active,n-1);S.layout=n;const grid=document.getElementById('chartGrid');grid.className='grid '+(n===1?'one':n===2?'two':'four');grid.innerHTML=[0,1,2,3].map(chartHTML).join('');S.charts=[...grid.querySelectorAll('.chart')].map((el,i)=>new Chart(el,i));S.charts.forEach((c,i)=>c.load(S.tf[i]));syncTFButtons();updateSide();saveWorkspace(true)}
function setTF(tf){if(S.replay){toast('Historical replay','Close replay before changing the timeframe.');return}if(!TF.includes(tf))return;S.tf[S.active]=tf;S.charts[S.active].load(tf);saveWorkspace(true);syncTFButtons()}
function activateChart(index){if(S.replay&&index!==S.active){syncChartSelection();toast('Historical replay','Close replay before changing the active chart.');return false}if(!Number.isInteger(index)||index<0||index>=S.layout)return false;S.active=index;syncTFButtons();updateSide();return true}
function syncChartSelection(){
 const select=document.getElementById('activeChartSelect');
 const key=JSON.stringify(S.tf.slice(0,S.layout));
 if(select.dataset.options!==key){select.innerHTML=S.tf.slice(0,S.layout).map((tf,i)=>`<option value="${i}">Chart ${i+1} · ${esc(tf)}</option>`).join('');select.dataset.options=key}
 select.value=String(S.active);
 document.querySelectorAll('.chart').forEach((el,i)=>{const active=i===S.active;el.classList.toggle('active',active);el.setAttribute('aria-current',String(active));el.setAttribute('aria-label',`Chart ${i+1} · XAUUSD · ${S.tf[i]}`)})
}
function syncTFButtons(){syncChartSelection();document.querySelectorAll('.tf').forEach(b=>{const active=b.dataset.tf===S.tf[S.active];b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active))});document.querySelectorAll('[data-layout]').forEach(b=>{const active=+b.dataset.layout===S.layout;b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active))})}document.querySelectorAll('.tf').forEach(b=>b.onclick=()=>setTF(b.dataset.tf));
function setTool(t){if(S.tool!==t)for(const chart of S.charts)chart.pending=null;S.tool=t;document.querySelectorAll('.draw-btn[data-tool]').forEach(b=>{const active=b.dataset.tool===t;b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active))})}document.querySelectorAll('.draw-btn[data-tool]').forEach(b=>b.onclick=()=>setTool(b.dataset.tool));
function fitActive(){const c=S.charts[S.active];c.offset=0;c.view=Math.min(110,c.data.length);c.draw()}function deleteLastDrawing(){const c=S.charts[S.active],a=c.drawingList();a.pop();c.draw();renderObjects();saveWorkspace(true)}function clearDrawings(){const c=S.charts[S.active];if(confirm(`Clear all ${c.tf} drawings?`)){S.drawings[c.tf]=[];c.draw();renderObjects();saveWorkspace(true)}}
const LOWER_STUDIES=['volume','rsi','macd','atr'];
function currentLowerStudy(){return LOWER_STUDIES.find(id=>S.indicators.has(id))||'none'}
function normalizeStudySelection(){const keep=currentLowerStudy();for(const id of LOWER_STUDIES)if(id!==keep)S.indicators.delete(id);return keep}
function setLowerStudy(id){if(!['none',...LOWER_STUDIES].includes(id))return;for(const lower of LOWER_STUDIES)S.indicators.delete(lower);if(id!=='none')S.indicators.add(id);renderIndicatorLists();S.charts.forEach(c=>c.draw());saveWorkspace(true)}
const INDICATOR_NOTES={ema20:'EMA 20 seeded with the first loaded close; affected by loaded history.',ema50:'EMA 50 seeded with the first loaded close; affected by loaded history.',sma200:'Simple mean of 200 closes; unavailable until 200 candles.',bb:'20-close simple mean plus or minus 2 population standard deviations.',vwap:'Typical price weighted by broker tick volume, resetting on each source date. Starts with loaded candles, which may not cover a full day; not exchange VWAP.',volume:'Broker tick activity per candle, not exchange-traded volume.',rsi:'Wilder-smoothed RSI after 14 close-to-close changes; flat series returns 50.',macd:'First-close-seeded EMA 12 minus EMA 26; signal EMA 9 starts at the first MACD.',atr:'Simple mean of 14 true ranges, not Wilder-smoothed ATR. The first range is high minus low.'};
function indicatorSelectionText(lower){const count=INDICATORS.filter(x=>x.kind==='overlay'&&S.indicators.has(x.id)).length,study=INDICATORS.find(x=>x.id===lower);return `${count} price ${count===1?'overlay':'overlays'} · Lower study: ${study?study.label:'None'}`}
function indicatorCard(x){const selected=S.indicators.has(x.id);return `<label class="indicator-option"><input type="checkbox" data-ind="${x.id}" aria-label="${x.label}" aria-describedby="indicator-note-${x.id}" ${selected?'checked':''}><span class="indicator-copy"><strong>${x.label}</strong><small id="indicator-note-${x.id}">${INDICATOR_NOTES[x.id]}</small></span><span class="indicator-state" aria-hidden="true">${selected?'On':'Off'}</span></label>`}
function indicatorGroup(kind,title,help){return `<fieldset class="indicator-group"><legend>${title}</legend><p class="indicator-group-help">${help}</p><div class="indicator-options">${INDICATORS.filter(x=>x.kind===kind).map(indicatorCard).join('')}</div></fieldset>`}
function renderIndicatorLists(){const focus=document.activeElement,focusId=focus?.dataset?.ind,focusList=focus?.closest('#overlayList,#studyList,#modalIndicators')?.id;const lower=normalizeStudySelection();document.getElementById('lowerStudySelect').value=lower;const row=x=>`<label class="row check"><span><input type="checkbox" data-ind="${x.id}" ${S.indicators.has(x.id)?'checked':''}> ${x.label}</span><span class="badge">${x.kind}</span></label>`;document.getElementById('overlayList').innerHTML=INDICATORS.filter(x=>x.kind==='overlay').map(row).join('');document.getElementById('studyList').innerHTML=INDICATORS.filter(x=>x.kind==='study').map(row).join('');document.getElementById('indicatorSelection').textContent=indicatorSelectionText(lower);document.getElementById('modalIndicators').innerHTML=indicatorGroup('overlay','Price overlays','Combine overlays on the price chart.')+indicatorGroup('study','Lower study','Choose one. Selecting another replaces it; clear the selected study to hide the lower panel.');document.querySelectorAll('[data-ind]').forEach(x=>x.onchange=e=>{const id=e.target.dataset.ind;if(LOWER_STUDIES.includes(id)){setLowerStudy(e.target.checked?id:'none');return}e.target.checked?S.indicators.add(id):S.indicators.delete(id);renderIndicatorLists();S.charts.forEach(c=>c.draw());saveWorkspace(true)});if(focusId&&focusList)[...document.getElementById(focusList).querySelectorAll('[data-ind]')].find(x=>x.dataset.ind===focusId)?.focus({preventScroll:true})}
function openIndicators(){openIndicators.previous=document.activeElement;renderIndicatorLists();document.getElementById('indicatorModal').classList.add('show');document.querySelector('#indicatorModal input').focus()}function closeIndicators(){document.getElementById('indicatorModal').classList.remove('show');openIndicators.previous?.focus()}function saveTemplate(){try{localStorage.setItem('xauIndicatorTemplate',JSON.stringify([...S.indicators]));toast('Indicator template saved','Current studies can be restored on any layout.')}catch(e){toast('Template not saved','Browser storage is unavailable.')}}function loadTemplate(){try{const ids=JSON.parse(localStorage.getItem('xauIndicatorTemplate')||'[]');if(!Array.isArray(ids))return;S.indicators=new Set(ids.filter(id=>INDICATORS.some(ind=>ind.id===id)));renderIndicatorLists();S.charts.forEach(c=>c.draw())}catch(e){}}
function renderObjects(){
 const c=S.charts[S.active],a=c?c.drawingList():[],rows=document.getElementById('objectRows');document.getElementById('objectCount').textContent=a.length;
 const html=a.length?a.map((d,i)=>{const state=c.drawingState(d),warning=state.includes('hidden');return `<article class="item drawing-object" data-state="${warning?'unavailable':'available'}"><div class="item-head"><span>${esc(d.type.toUpperCase())}</span><span class="badge">${esc(c.tf)}</span></div><p class="drawing-object-status">${esc(state)}</p><div class="item-sub">Price: ${fmt(d.a.p)}${d.b?' → '+fmt(d.b.p):''}</div>${d.type!=='hline'&&d.a.t?`<div class="item-sub drawing-timestamp">Source: ${esc(d.a.t)}${d.b?.t?' → '+esc(d.b.t):''}</div>`:''}<div class="item-actions"><button aria-label="Delete ${esc(d.type)} drawing ${i+1}" onclick="removeDrawing(${i})">Delete</button></div></article>`}).join(''):'<div class="item-sub">No drawing objects on this timeframe.</div>';
 if(rows.dataset.rendered!==html){const hadFocus=rows.contains(document.activeElement);rows.innerHTML=html;rows.dataset.rendered=html;if(hadFocus)document.getElementById('tab-objects').focus({preventScroll:true})}
}
function removeDrawing(i){const c=S.charts[S.active];if(!Number.isInteger(i)||i<0||i>=c.drawingList().length)return;c.drawingList().splice(i,1);c.draw();renderObjects();saveWorkspace(true)}
function alertListView(filter){const all=S.alerts.map((alert,index)=>({alert,index})),active=all.filter(x=>x.alert.active).length;return {total:all.length,active,inactive:all.length-active,items:all.filter(x=>filter==='active'?x.alert.active:filter==='inactive'?!x.alert.active:true)}}
function alertLevel(price){return price<0.005?'< 0.01':fmt(price)}
function alertConditionLabel(condition){return {cross:'Crosses',above:'Above',below:'Below'}[condition]||'Price'}
function alertSummaryText(view){return `${view.total} saved · ${view.active} active · ${view.inactive} inactive`}
function currentAlertScope(){if(S.replay||!window.XauLiveSafety.isFresh(S.state)||!window.XauLiveSafety.publicationKey(S.state.publication))return null;const scope={account:S.state.publication.account_identity_sha256,symbol:S.state.symbol};return validDrawingScope(scope)?scope:null}
function alertMonitorStatus(a){if(!validDrawingScope(a.scope))return 'Feed unassigned · arm to assign current feed';if(!a.active)return 'Not monitoring';if(S.replay)return 'Waiting · replay active';const current=currentAlertScope();if(!current)return 'Waiting · verified quote unavailable';if(!sameDrawingScope(a.scope,current))return 'Waiting · original feed not connected';return 'Monitoring · verified mid price'}
function renderAlerts(){
 const rows=document.getElementById('alertRows'),filter=document.getElementById('alertFilter'),focused=document.activeElement,restore=!!focused?.closest?.('#alertRows'),focusIndex=focused?.dataset?.alertIndex,focusAction=focused?.dataset?.alertAction,view=alertListView(filter.value);
 document.getElementById('alertCount').textContent=view.active;
 const summary=document.getElementById('alertSummary'),text=alertSummaryText(view);if(summary.textContent!==text)summary.textContent=text;
 rows.innerHTML=view.items.length?view.items.map(({alert:a,index:i})=>{const condition=alertConditionLabel(a.condition),action=a.active?'Pause':'Arm';return `<article class="item alert-card" data-alert-index="${i}" data-state="${a.active?'active':'inactive'}" aria-label="${condition} alert at ${esc(alertLevel(a.price))} on ${esc(a.tf)}"><div class="item-head"><span class="alert-condition">${condition} · ${esc(a.tf)}</span><span class="badge alert-state">${a.active?'ACTIVE':'INACTIVE'}</span></div><h3 class="alert-level mono">${esc(alertLevel(a.price))}</h3><p class="alert-precision">Comparison: ${esc(String(a.price))} USD · browser-parsed</p><p class="alert-note">${esc(a.note||'XAUUSD price alert')}</p><p class="alert-monitor-state">${esc(alertMonitorStatus(a))}</p><div class="item-actions"><button data-alert-index="${i}" data-alert-action="toggle" aria-label="${action} alert at ${esc(alertLevel(a.price))} on ${esc(a.tf)}" onclick="toggleAlert(${i})">${action}</button><button class="alert-delete" data-alert-index="${i}" data-alert-action="delete" aria-label="Delete alert at ${esc(alertLevel(a.price))} on ${esc(a.tf)}" onclick="removeAlert(${i})">Delete</button></div></article>`}).join(''):`<div class="alert-empty"><strong>${view.total?(filter.value==='active'?'No active alerts':'No inactive alerts'):'No saved alerts'}</strong><p>${view.total?'Choose All alerts to review the saved list.':'Create an alert above or use More tools → Alert.'}</p></div>`;
 if(restore){const target=focusAction==='toggle'?[...rows.querySelectorAll('button')].find(x=>x.dataset.alertIndex===focusIndex&&x.dataset.alertAction===focusAction):null;(target||filter).focus({preventScroll:true})}
}
function createAlert(){
 const p=Number(document.getElementById('alertPrice').value),condition=document.getElementById('alertCondition').value,scope=currentAlertScope();
 if(!Number.isFinite(p)||p<=0||!['cross','above','below'].includes(condition))return toast('Invalid alert','Enter a positive price and choose a valid condition.');
 if(!scope)return toast('Alert not armed','Close replay and wait for a recent verified feed.');
 S.alerts.unshift({id:Date.now(),tf:S.tf[S.active],condition,price:p,note:document.getElementById('alertNote').value,scope,active:true,last:S.state.price});renderAlerts();saveWorkspace(true);toast('Alert armed','Monitoring new observations from this verified feed.');
}
function addAlertAtLast(){setPanelOpen(true);document.getElementById('alertPrice').value=currentAlertScope()?S.state.price:'';selectPane('alerts');document.getElementById('alertPrice').focus()}
function toggleAlert(i){
 const a=S.alerts[i];if(!a)return;if(a.active){a.active=false;a.last=null}
 else{const scope=currentAlertScope();if(!scope)return toast('Alert not armed','Close replay and wait for a recent verified feed.');if(validDrawingScope(a.scope)&&!sameDrawingScope(a.scope,scope))return toast('Alert not armed','Reconnect the original feed, or delete and create a new alert.');a.scope=scope;a.active=true;a.last=S.state.price}
 renderAlerts();saveWorkspace(true);
}
function removeAlert(i){if(!Number.isInteger(i)||i<0||i>=S.alerts.length)return;S.alerts.splice(i,1);renderAlerts();saveWorkspace(true)}
function checkAlerts(price){
 const scope=currentAlertScope();if(!scope||!Number.isFinite(price)||price<=0)return;
 const hits=[];for(const a of S.alerts){if(!a.active||!sameDrawingScope(a.scope,scope))continue;const hit=window.XauLiveSafety.alertHit(a.condition,a.last,price,a.price);a.last=price;if(hit){a.active=false;a.last=null;hits.push(a)}}
 // Persist state before any optional OS notification, which can throw or be blocked.
 renderAlerts();if(!hits.length)return;saveWorkspace(true);
 const detail=a=>`${a.condition} ${alertLevel(a.price)} · ${(a.note||'Price alert').slice(0,140)}`;
 const message=hits.length===1?detail(hits[0]):`${hits.length} alerts: ${hits.slice(0,3).map(detail).join(' | ')}${hits.length>3?' | More in saved alerts.':''}`;
 toast(hits.length===1?'XAUUSD alert triggered':'XAUUSD alerts triggered',message);
 try{if('Notification'in window&&window.Notification.permission==='granted')new window.Notification('XAUUSD Studio',{body:message})}catch(_){toast('Desktop notification unavailable','The in-app alert was shown. Browser or OS notifications may be blocked.')};
}
function renderTerminalContext(message){
 if(message!==undefined)renderTerminalContext.feedMessage=message;
 const fresh=!!S.state&&window.XauLiveSafety.isFresh(S.state),mode=S.replay?'replay':fresh?'live':'waiting';
 const text=S.replay?'REPLAY · ALERTS PAUSED':fresh?'MT5 LIVE':renderTerminalContext.feedMessage||'CONNECTING';
 document.getElementById('feedStatus').dataset.mode=mode;
 document.getElementById('statusDot').classList.toggle('live',mode==='live');
 const status=document.getElementById('statusText');if(status.textContent!==text)status.textContent=text;
 document.getElementById('quoteContext').textContent=fresh?(S.replay?'Latest broker quote · not replayed':'Latest broker quote'):(S.replay?'Broker quote unavailable · replay retained':'Broker quote unavailable');
 const chart=S.charts[S.active],hasCandles=!!chart?.data.length;
 document.getElementById('chartContext').textContent=hasCandles?(S.replay?'Active chart · historical replay':'Active chart · closed candles'):'Waiting for verified candles';
 document.getElementById('candleSource').textContent=S.replay?'Historical chart candles':'MT5 closed candles';
}
function syncReplayPresentation(){document.body.classList.toggle('replay-active',S.replay);if(S.replay){syncReplayPresentation.returnFocus=document.activeElement;requestAnimationFrame(()=>{if(!S.replay)return;const bar=document.getElementById('replayBar');const prev=bar.querySelector('[aria-label="Previous candle"]'),slider=bar.querySelector('#replayRange');(prev.disabled?(slider.disabled?bar.querySelector('#closeReplay'):slider):prev).focus({preventScroll:true});bar.scrollIntoView({block:'nearest',behavior:'instant'})})}else{const prior=syncReplayPresentation.returnFocus,summary=document.querySelector('#chartMore summary');(prior?.isConnected&&prior!==document.body&&!prior.closest?.('details:not([open])')&&prior.getClientRects().length?prior:summary)?.focus({preventScroll:true});syncReplayPresentation.returnFocus=null}}
function toggleReplay(){
 if(!S.replay&&(!S.charts[S.active]?.data.length||!window.XauLiveSafety.isFresh(S.state))){toggleReplay.notice?.remove();toggleReplay.notice=toast('Historical replay','Wait for a recent matched chart before starting replay.');return}
 if(!S.replay){toggleReplay.notice?.remove();toggleReplay.notice=null;for(const chart of S.charts){chart.loadRequest=(chart.loadRequest||0)+1;chart.controller?.abort()}const c=S.charts[S.active];c.cross=null;c.drag=null;c.pending=null}
 S.quoteKey=null;for(const a of S.alerts)a.last=null;S.replay=!S.replay;renderTerminalContext();syncReplayPresentation();if(document.getElementById('pane-alerts').classList.contains('active'))renderAlerts();document.getElementById('replayBar').classList.toggle('show',S.replay);
 const c=S.charts[S.active];if(S.replay){c._full=[...c.data];S.replayIndex=Math.max(1,c._full.length-100);const r=document.getElementById('replayRange');r.min=1;r.max=c._full.length;applyReplay()}else{stopReplay();S.charts.forEach(c=>c.load(c.tf))}
}
function applyReplay(){
 if(!S.replay)return;const c=S.charts[S.active],full=c?._full;if(!Array.isArray(full)||!full.length)return;const total=full.length;
 S.replayIndex=Math.max(1,Math.min(total,Number.isFinite(S.replayIndex)?Math.trunc(S.replayIndex):1));const n=S.replayIndex;
 c.data=full.slice(0,n);c.cross=null;c.compute();c.offset=0;c.draw();const time=timeLabel(c.data.at(-1)?.t||''),r=document.getElementById('replayRange');
 r.min=1;r.max=total;r.value=n;r.disabled=total===1;r.setAttribute('aria-valuetext',`Candle ${n} of ${total} · ${time}`);
 document.getElementById('replayCount').textContent=`Candle ${n} of ${total}`;document.getElementById('replayTime').textContent=time;
 const previous=document.getElementById('replayPrevious'),next=document.getElementById('replayNext'),play=document.getElementById('playBtn');previous.disabled=n<=1;next.disabled=n>=total;play.disabled=n>=total;
 if(n>=total)stopReplay();if([previous,next,play].includes(document.activeElement)&&document.activeElement.disabled)(r.disabled?document.getElementById('closeReplay'):r).focus({preventScroll:true});updateSide();
}
document.getElementById('replayRange').oninput=e=>{S.replayIndex=Number(e.target.value);applyReplay()};
function stepReplay(n){if(!S.replay||!Number.isInteger(n))return;S.replayIndex+=n;applyReplay()}
function playReplay(){if(!S.replay)return;if(S.playTimer){stopReplay();return}const c=S.charts[S.active];if(!c?._full||S.replayIndex>=c._full.length)return;document.getElementById('playBtn').textContent='Pause';S.playTimer=setInterval(()=>stepReplay(1),500)}
function stopReplay(){clearInterval(S.playTimer);S.playTimer=null;document.getElementById('playBtn').textContent='Play'}
function exportCSV(origin){const c=S.charts[S.active],status=document.getElementById('candleExportStatus');let message;try{if(!c||!TF.includes(c.tf)||!c.data?.length)throw Error('No loaded candles for the active chart.');const csv=window.XauTerminalCandleCSV.serialize(c.data);download(new Blob([csv],{type:'text/csv;charset=utf-8'}),`XAUUSD_${c.tf}${S.replay?'_replay':''}.csv`);message=`Download requested: ${c.data.length} ${c.tf} candles · ${S.replay?'historical replay':'active chart'}.`;status.textContent=message;status.dataset.state='success';if(origin!=='panel')toast('Candle CSV',message)}catch(e){message=e.message||'Export failed. No CSV was produced.';status.textContent=message;status.dataset.state='error';if(origin!=='panel')toast('Candle CSV unavailable',message)}}function exportPNG(){const c=S.charts[S.active],a=document.createElement('a');a.download=`XAUUSD_${c.tf}_${Date.now()}.png`;a.href=c.canvas.toDataURL('image/png');a.click()}function download(blob,name){const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),500)}
function markUnavailable(message){
 S.state=null;S.last=0;S.prior=0;S.quoteKey=null;poll.key=null;
 for(const a of S.alerts)a.last=null;
 for(const id of ['last','delta','mBid','mAsk','mSpread','mAtr','summaryRows','radarRows','barsStatus'])document.getElementById(id).textContent='—';
 document.getElementById('quoteDisplayNote').textContent='Waiting for a recent quote.';document.getElementById('quoteDisplayNote').dataset.state='waiting';
 document.getElementById('biasBadge').textContent=S.replay?'HISTORICAL REPLAY':'WAITING';document.getElementById('biasBadge').className='badge';document.getElementById('trendHelp').textContent='Chart summary unavailable while the feed is unavailable.';document.getElementById('trendHelp').dataset.state='waiting';
 for(const c of S.charts){c.loadRequest=(c.loadRequest||0)+1;c.controller?.abort();if(!S.replay){c.data=[];c._full=null;c.calc={};c.ctx.clearRect(0,0,c.w||0,c.h||0);c.el.querySelector('.legend').textContent='';c.el.querySelector('.chart-meta').textContent='';c.el.querySelector('.empty').classList.add('show');c.el.querySelector('.empty strong').textContent='Chart unavailable';c.el.querySelector('.empty span').textContent='Waiting for a verified closed-candle publication.';}}
if(document.getElementById('pane-alerts').classList.contains('active'))renderAlerts();renderCursorStatus();renderCandleData();renderTerminalContext(message||'WAITING');}
async function poll(){
 if(poll.busy)return;poll.busy=true;
 const sequence=(poll.latest||0)+1;poll.latest=sequence;
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),5000);
 try{
  const r=await fetch('/api/terminal/snapshot',{cache:'no-store',signal:controller.signal}),j=await r.json();
  if(sequence!==poll.latest)return;
  if(!r.ok||!window.XauLiveSafety.isFresh(j)||j.scan_count!==j.publication.scan_count){markUnavailable('WAITING / STALE');return;}
  const pubKey=window.XauLiveSafety.publicationKey(j.publication);if(pubKey===null){markUnavailable('WAITING / UNVERIFIED');return;}
  const key=window.XauLiveSafety.observationKey(j),scope=j.publication.account_identity_sha256+':'+j.publication.symbol;
  if(S.quoteScope!==scope){for(const a of S.alerts)a.last=null;S.quoteKey=null;S.last=0;S.prior=0;S.quoteScope=scope;}
  S.state=j;S.prior=S.last;S.last=j.price;
  const quote=window.XauQuoteView.prices(j.bid,j.price,j.ask),note=document.getElementById('quoteDisplayNote');
  document.getElementById('last').textContent=quote?.mid||'—';const d=S.prior?S.last-S.prior:0,el=document.getElementById('delta');
  el.textContent=d?`${d>0?'+':''}${window.XauStudySafety.value(d)}`:'—';el.className=d>=0?'up':'down';
  renderTerminalContext();
  document.getElementById('mBid').textContent=quote?.bid||'—';document.getElementById('mAsk').textContent=quote?.ask||'—';document.getElementById('mSpread').textContent=window.XauStudySafety.value(j.spread);
  note.dataset.state=quote?'ready':'warning';note.textContent=quote?'Quote values are rounded; precision is adjusted to distinguish different prices.':'Bid, mid and ask are hidden: the prices cannot be shown distinctly at this display precision.';
  if(key!==S.quoteKey){checkAlerts(S.last);S.quoteKey=key;}
  updateSide();if(!S.replay&&pubKey!==poll.key){poll.key=pubKey;S.charts.forEach(c=>c.load(c.tf));}
 }catch(e){if(sequence===poll.latest)markUnavailable('OFFLINE');}finally{clearTimeout(timer);poll.busy=false;}
}
setInterval(()=>{if(S.state&&!window.XauLiveSafety.isFresh(S.state))markUnavailable('STALE — alerts paused');},1000);

function goToActiveChart(){
 const c=S.charts[S.active];if(!c||S.active<0||S.active>=S.layout)return false;
 document.getElementById('chartMore').open=false;c.el.focus({preventScroll:true});c.el.scrollIntoView({block:'start',behavior:'instant'});return true
}
function renderCursorStatus(chart,index){
 const hover=!!(chart&&Number.isInteger(chart.index)&&chart.index>=0&&chart.index<S.layout&&Number.isInteger(index)&&index>=0&&index<chart.data?.length);
 const c=hover?chart:S.charts[S.active],d=hover?c.data[index]:c?.data?.at(-1),owner=hover?chart.index:S.active;
 const label=`${hover?'Hovered':'Latest loaded'} · Chart ${owner+1} · ${c?.tf||S.tf[S.active]||'—'}${S.replay&&c===S.charts[S.active]?' · Replay':''}`;
 const el=document.getElementById('cursorStatus');el.dataset.mode=hover?'hover':'latest';el.textContent=d?`${label} | O ${fmt(d.o)}  H ${fmt(d.h)}  L ${fmt(d.l)}  C ${fmt(d.c)}  V ${Math.round(d.v)}`:`${label} · No loaded candle`
}
function updateSide(){if(document.getElementById('pane-objects').classList.contains('active'))renderObjects();renderCursorStatus();renderTerminalContext();renderCandleData();const c=S.charts[S.active];if(!c||!c.data.length){for(const id of ['mAtr','summaryRows','barsStatus'])document.getElementById(id).textContent='—';const badge=document.getElementById('biasBadge');badge.textContent='WAITING';badge.className='badge';const help=document.getElementById('trendHelp');help.textContent='Waiting for chart candles.';help.dataset.state='waiting';return;}const i=c.data.length-1,a=c.calc.atr[i],rv=c.calc.rsi[i],e20=c.calc.ema20[i],e50=c.calc.ema50[i],last=c.data[i].c;document.getElementById('mAtr').textContent=window.XauStudySafety.value(a);const bias=window.XauStudySafety.trend(c.data.length,last,e20,e50);const help=document.getElementById('trendHelp');help.dataset.state=bias==='NEEDS HISTORY'||bias==='UNAVAILABLE'?'waiting':'ready';help.textContent=bias==='NEEDS HISTORY'?`Trend needs at least 50 loaded candles · ${c.data.length} available.`:bias==='UNAVAILABLE'?'Trend unavailable: chart values could not be assessed.':'Trend compares unrounded close and EMA values; displayed values are rounded. Seed and loaded history affect results; 50 candles do not guarantee stable values.';const badge=document.getElementById('biasBadge');badge.textContent=bias;badge.className='badge '+(bias==='BULLISH'?'up':bias==='BEARISH'?'down':'');document.getElementById('summaryRows').innerHTML=[['Trend',bias],['RSI 14',fmt(rv,1)],['EMA 20',fmt(e20)],['EMA 50',fmt(e50)],['Bars',c.data.length]].map(x=>`<div class="row"><span>${x[0]}</span><strong class="mono">${x[1]}</strong></div>`).join('');document.getElementById('barsStatus').textContent=`${c.data.length} ${c.tf} bars`;const rr=S.state?.radar?.candidates||[];document.getElementById('radarRows').innerHTML=rr.slice(0,4).map(x=>`<div class="item"><div class="item-head"><span class="${x.direction==='BUY'?'up':'down'}">${esc(x.direction)} · ${esc(x.setup)}</span><span class="badge">${esc(x.timeframe)}</span></div><div class="item-sub">Trigger ${fmt(x.trigger)} · ${fmt(x.readiness,0)}% ready</div></div>`).join('')||'<div class="item-sub">No current radar candidates.</div>';renderObjects()}
function toast(title,msg){if(title==='Alert armed')document.querySelectorAll('#toasts .toast[data-title="Alert armed"]').forEach(el=>el.remove());const el=document.createElement('div');el.dataset.title=title;el.className='toast';const strong=document.createElement('strong'),span=document.createElement('span');strong.textContent=title;span.textContent=msg;el.append(strong,span);document.getElementById('toasts').appendChild(el);setTimeout(()=>el.remove(),5000);return el}
function renderCandleData(){
 function candleCardMarkup(c){
  if(!c?.data.length)return '<div class="candle-data-empty"><strong>No loaded candles</strong><p>Waiting for a verified closed-candle publication.</p></div>';
  return c.data.slice(-10).reverse().map((x,i)=>`<article class="candle-data-card" aria-label="${i===0?'Newest candle':`Candle ${i+1}`} on ${esc(c.tf)}"><header><h3>${esc(x.t)}</h3><span class="badge">${i===0?'Newest':`#${i+1}`}</span></header><dl>${[['o','Open'],['h','High'],['l','Low'],['c','Close'],['v','Tick volume']].map(([k,label])=>`<div><dt>${label}</dt><dd>${esc(String(x[k]))}</dd></div>`).join('')}</dl></article>`).join('');
 }
 const c=S.charts[S.active],rows=document.getElementById('candleDataRows');
 if(renderCandleData.exportData!==c?.data||renderCandleData.exportChart!==c||renderCandleData.exportReplay!==S.replay){document.getElementById('candleExportStatus').textContent='';renderCandleData.exportData=c?.data;renderCandleData.exportChart=c;renderCandleData.exportReplay=S.replay}
 document.getElementById('candleExportBtn').disabled=!c?.data.length;
 const status=document.getElementById('candleDataStatus'),statusText=c?.data.length?`${c.tf} · ${c.data.length} closed candles${S.replay?' · Historical replay':''}`:'No verified candles for the active chart.';if(status.textContent!==statusText)status.textContent=statusText;
 document.getElementById('candleDataCaption').textContent=`Latest 10 candles · ${c?.tf||'—'} · source timestamps`;
 document.getElementById('candleCardRows').innerHTML=candleCardMarkup(c);
 rows.innerHTML=c?.data.length?c.data.slice(-10).reverse().map(x=>`<tr><th scope="row">${esc(x.t)}</th>${['o','h','l','c','v'].map(k=>`<td>${esc(String(x[k]))}</td>`).join('')}</tr>`).join(''):'<tr><td colspan="6">Waiting for a verified closed-candle publication.</td></tr>';
}
function showCandleData(){selectPane('data');setPanelOpen(true);renderCandleData();document.getElementById('pane-data').scrollIntoView({block:'nearest'});}
function setCandleDataView(view){
 if(!['table','cards'].includes(view))return;
 document.getElementById('candleTableView').hidden=view!=='table';document.getElementById('candleCardsView').hidden=view!=='cards';
 document.getElementById('candleTableBtn').setAttribute('aria-pressed',String(view==='table'));document.getElementById('candleCardsBtn').setAttribute('aria-pressed',String(view==='cards'));
}
function toggleFocus(force){const active=typeof force==='boolean'?force:!document.body.classList.contains('chart-focus');document.body.classList.toggle('chart-focus',active);const b=document.getElementById('focusBtn');b.textContent=active?'Exit focus':'Focus view';b.setAttribute('aria-pressed',String(active));requestAnimationFrame(()=>S.charts.forEach(c=>c.resize()));}
async function refreshCharts(){
 if(refreshCharts.busy)return;const b=document.getElementById('refreshChartsBtn');refreshCharts.busy=true;b.disabled=true;b.textContent='Refreshing…';
 try{if(S.replay){toast('Historical replay','Close replay before refreshing live charts.');return;}await poll();if(!S.state||!window.XauLiveSafety.isFresh(S.state)){markUnavailable('Waiting for a verified publication.');return;}await Promise.all(S.charts.slice(0,S.layout).map(c=>c.load(c.tf)));}
 finally{refreshCharts.busy=false;b.disabled=false;b.textContent='Refresh charts';}
}
document.addEventListener('click',e=>{const menu=document.getElementById('chartMore');if(!menu.contains(e.target)||e.target.closest('button'))menu.open=false;});
function selectPane(id){if(!['market','indicators','objects','alerts','data'].includes(id))return;document.querySelectorAll('.tab').forEach(x=>{const active=x.dataset.pane===id;x.classList.toggle('active',active);x.setAttribute('aria-selected',String(active));x.tabIndex=active?0:-1});document.querySelectorAll('.pane').forEach(x=>x.classList.toggle('active',x.id==='pane-'+id));if(id==='data')renderCandleData();if(id==='objects')renderObjects();if(id==='alerts')renderAlerts()}
document.querySelectorAll('.tab').forEach(x=>x.onclick=()=>selectPane(x.dataset.pane));
document.querySelector('.tabs').addEventListener('keydown',e=>{const tabs=[...document.querySelectorAll('.tab')],i=tabs.indexOf(document.activeElement);if(i<0)return;let n;if(e.key==='ArrowRight')n=(i+1)%tabs.length;else if(e.key==='ArrowLeft')n=(i+tabs.length-1)%tabs.length;else if(e.key==='Home')n=0;else if(e.key==='End')n=tabs.length-1;else return;e.preventDefault();e.stopPropagation();selectPane(tabs[n].dataset.pane);tabs[n].focus()});
const desktopPanelQuery=matchMedia('(min-width:1101px)');let desktopPanelOpen=true,mobilePanelOpen=false;
function syncPanelView(){const desktop=desktopPanelQuery.matches,open=desktop?desktopPanelOpen:mobilePanelOpen;document.body.classList.toggle('panels-hidden',desktop&&!open);document.getElementById('rightPanel').classList.toggle('open',!desktop&&open);document.getElementById('panelBtn').setAttribute('aria-expanded',String(open))}
function setPanelOpen(open){if(desktopPanelQuery.matches)desktopPanelOpen=!!open;else mobilePanelOpen=!!open;syncPanelView()}
function togglePanel(){setPanelOpen(!(desktopPanelQuery.matches?desktopPanelOpen:mobilePanelOpen))}
desktopPanelQuery.addEventListener('change',syncPanelView);syncPanelView();
document.addEventListener('keydown',e=>{
 const modal=document.getElementById('indicatorModal');if(modal.classList.contains('show')){
 if(e.key==='Escape'){e.preventDefault();closeIndicators();return;}
 if(e.key==='Tab'){const controls=[...modal.querySelectorAll('input,button')],first=controls[0],last=controls.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}}return;}
 if(e.target.closest('input,textarea,select,[contenteditable="true"]'))return;
 if(e.key==='Escape'){document.getElementById('chartMore').open=false;if(document.body.classList.contains('chart-focus'))toggleFocus(false);setTool('cursor');}if(e.key==='Delete')deleteLastDrawing();if(e.key==='r'&&!e.ctrlKey&&!e.metaKey)toggleReplay();if((e.ctrlKey||e.metaKey)&&e.key==='s'){e.preventDefault();saveWorkspace()}if(e.key==='1')setTF('M1');if(e.key==='5')setTF('M5');
});
window.addEventListener('xau:themechange',()=>{const style=getComputedStyle(document.documentElement);for(const key of ['text','blue','up','down','gold','purple','orange','cyan'])COLORS[key]=style.getPropertyValue('--'+({up:'green',down:'red',text:'muted'}[key]||key)).trim();COLORS.grid=style.getPropertyValue('--line').trim();for(const ind of INDICATORS){const key={ema20:'blue',ema50:'gold',sma200:'purple',bb:'cyan',vwap:'orange',volume:'blue',rsi:'purple',macd:'blue',atr:'orange'}[ind.id];ind.color=COLORS[key];}S.charts.forEach(chart=>chart.draw());});

loadLocal();renderIndicatorLists();renderAlerts();setTool(S.tool);setLayout(S.layout);window.dispatchEvent(new CustomEvent("xau:themechange"));poll();setInterval(poll,3000);
