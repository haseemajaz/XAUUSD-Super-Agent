const test=require('node:test'), assert=require('node:assert/strict'),C=require('../research_core.js');
const now=1800000000000, spot=(p=3000,t=now,status='fresh')=>({spot_usd_oz:p,updated_at:new Date(now).toISOString(),data_state:{status,as_of:new Date(t).toISOString()}});
const series=(n=25,gap=300000)=>({data_state:{status:'fresh'},points:Array.from({length:n},(_,i)=>({t:(now-(n-1-i)*gap)/1000,p:3000+i}))});
test('spot freshness, malformed values and future clocks fail closed',()=>{assert.ok(C.spotFrom(spot(),now));for(const x of [spot(0),spot(0.001),spot(-1),spot('3000'),spot(Infinity),spot(1e12),spot(3000,now+1),spot(3000,now-C.MAX_SPOT_AGE-1),spot(3000,now,'stale'),{},null])assert.equal(C.spotFrom(x,now),null);assert.ok(C.spotFrom(spot(3000,now-C.MAX_SPOT_AGE),now));});
test('history validation, staleness, duplicates and gaps',()=>{assert.equal(C.historyFrom(series(),now).points.length,25);let s=series();s.points.push({...s.points[4]});assert.equal(C.historyFrom(s,now).points.length,25);s.points.push({t:s.points[4].t,p:1});assert.match(C.historyFrom(s,now).reason,/Conflicting/);s=series();s.points.push({t:(now+1000)/1000,p:1});assert.equal(C.historyFrom(s,now).discarded,1);assert.equal(C.historyFrom(series(2,1000000),now+1000000).points.length,0);assert.equal(C.historyFrom({data_state:{status:'stale'},points:[]},now).points.length,0);assert.equal(C.historyFrom({data_state:{status:'fresh'},points:Array(10001).fill({})},now).points.length,0);});
test('window, range, change and average use selected actual samples',()=>{let h=C.historyFrom(series(),now),p=C.select(h.points,1,now),s=C.summarize(p);assert.equal(p.length,13);assert.equal(s.min,3012);assert.equal(s.max,3024);assert.equal(s.average,null);assert.equal(s.change,((3024-3012)/3012)*100);s=C.summarize(h.points);assert.equal(s.count,25);assert.ok(Math.abs(s.average-3014.5)<1e-9);assert.equal(s.gaps,0);assert.throws(()=>C.select(p,12,now));assert.equal(C.summarize([]),null);});
test('20-sample average is unavailable across a gap',()=>{let s=series(25);s.points.splice(12,2);let result=C.historyFrom(s,now);assert.ok(C.summarize(result.points).gaps>=1);assert.equal(C.summarize(result.points).average,null);});
test('a single valid sample has no percentage change',()=>{const h=C.historyFrom(series(1),now);let s=C.summarize(h.points);assert.equal(s.count,1);assert.equal(s.change,null);assert.equal(s.average,null);});
test('spot requires a recent valid response generation time as well as observation time',()=>{
 const s=spot();assert.equal(C.spotFrom({...s,updated_at:undefined},now),null);assert.equal(C.spotFrom({...s,updated_at:null},now),null);assert.equal(C.spotFrom({...s,updated_at:'not a date'},now),null);assert.equal(C.spotFrom({...s,updated_at:'2025-02-30T12:00:00Z'},now),null);assert.equal(C.spotFrom({...s,updated_at:new Date(now+1).toISOString()},now),null);assert.equal(C.spotFrom({...s,updated_at:new Date(now-C.MAX_SPOT_AGE-1).toISOString()},now),null);assert.ok(C.spotFrom({...s,updated_at:new Date(now-C.MAX_SPOT_AGE).toISOString(),data_state:{status:'fresh',as_of:new Date(now-C.MAX_SPOT_AGE).toISOString()}},now));assert.equal(C.spotFrom({...s,updated_at:new Date(now-2000).toISOString()},now),null);assert.ok(C.spotFrom({...s,updated_at:new Date(now-1000).toISOString()},now));assert.equal(C.spotFrom({...s,data_state:{status:'fresh',as_of:'2025-02-30T12:00:00Z'}},now),null);
});
test('history generation time is checked if present, while absence stays explicit',()=>{
 const h=series();assert.equal(C.historyFrom(h,now).updatedAt,null);assert.equal(C.historyFrom({...h,updated_at:new Date(now).toISOString()},now).updatedAt,now);
 assert.match(C.historyFrom({...h,updated_at:new Date(now-2000).toISOString()},now).reason,/newer than/);assert.equal(C.historyFrom({...h,updated_at:new Date(now-1000).toISOString()},now).points.length,25);
 for(const updated_at of [null,'bad','2025-02-30T12:00:00Z',new Date(now+1).toISOString(),new Date(now-C.MAX_HISTORY_AGE-1).toISOString()]){const x=C.historyFrom({...h,updated_at},now);assert.equal(x.points.length,0);assert.match(x.reason,/response time/i)}
});
test('timestamps require timezone and valid calendar fields',()=>{
 assert.equal(C.isoTime('2025-02-30T12:00:00Z'),null);assert.equal(C.isoTime('2025-01-01T12:00:00'),null);assert.equal(C.isoTime('2025-01-01'),null);assert.equal(C.isoTime('2025-01-01T12:00:00+25:00'),null);assert.equal(C.isoTime('2025-01-01T12:00:00+05:00'),Date.parse('2025-01-01T07:00:00Z'));assert.equal(C.isoTime('2025-01-01T07:00:00.123456Z'),Date.parse('2025-01-01T07:00:00.123Z'));
});
test('spot identity labels reject contradictory and malformed metadata',()=>{
 const base=spot();const complete={...base,xau:{price:3000,currency:'USD',unit:'troy_oz'}};assert.equal(C.spotFrom(complete,now).identity,'complete');assert.equal(C.spotFrom({...base,xau:{currency:'usd',unit:'TROY_OZ'}},now).identity,'complete');assert.equal(C.spotFrom(base,now).identity,'partial');assert.equal(C.spotFrom({...base,xau:{}},now).identity,'partial');assert.equal(C.spotFrom({...base,xau:{currency:'USD'}},now).identity,'partial');
 for(const xau of [null,[],1,'xau',{currency:'EUR',unit:'troy_oz'},{currency:'USD',unit:'gram'},{currency:null},{currency:' USD'},{unit:0}]){assert.equal(C.spotIdentity({...base,xau}),'invalid');assert.equal(C.spotFrom({...base,xau},now),null)}
});
test('history identity checks supplied labels without inventing missing ones',()=>{
 const base=series();const complete={...base,symbol:'xau',currency:'USD',unit:'troy_oz'};assert.equal(C.historyFrom(complete,now).identity,'complete');assert.equal(C.historyFrom({...complete,symbol:'XAU',currency:'usd',unit:'TROY_OZ'},now).identity,'complete');assert.equal(C.historyFrom(base,now).identity,'partial');for(const k of ['symbol','currency','unit']){const h={...complete};delete h[k];assert.equal(C.historyFrom(h,now).identity,'partial');}
 for(const [key,value] of [['symbol','xag'],['symbol',null],['currency','EUR'],['currency',{}],['unit','gram'],['unit',false],['unit','troy_oz ']]){const result=C.historyFrom({...complete,[key]:value},now);assert.equal(result.points.length,0);assert.match(result.reason,/label.*invalid|label.*does not match/i)}
 assert.equal(C.historyIdentity(null),'invalid');assert.equal(C.historyIdentity([]),'invalid');
});
test('history timestamps require representable whole milliseconds',()=>{
 const t=now/1000-10, base={data_state:{status:'fresh'},points:[{t:t-1,p:3000},{t:t+.1,p:3001},{t:t+.9,p:3002},{t:t+.0001,p:3003},{t:t+.0002,p:3004}]};
 const h=C.historyFrom(base,now);assert.equal(h.points.length,3);assert.equal(h.discarded,2);assert.deepEqual(h.points.map(x=>new Date(x.t).toISOString()),[new Date((t-1)*1000).toISOString(),new Date(t*1000+100).toISOString(),new Date(t*1000+900).toISOString()]);
 const conflict=C.historyFrom({data_state:{status:'fresh'},points:[{t:t+.1,p:3001},{t:t+.1,p:3002}]},now);assert.match(conflict.reason,/Conflicting/);
});

test('sample price display precision distinguishes representable labels or discloses limit',()=>{
 const p=values=>values.map(p=>({p}));
 assert.equal(C.displayPrecision(p([3000,3001,3001])),2);
 assert.equal(C.displayPrecision(p([3000.001,3000.002])),3);
 assert.equal(C.displayPrecision(p([1.000000001,1.000000002])),null);
 assert.equal(C.displayPrecision(p([1.005,1.006])),3); // Intl rounding, not toFixed rounding
});

test('tiny price changes do not disappear through ratio cancellation',()=>{const first=3000.000000001,last=3000.000000002;const result=C.summarize([{t:1,p:first},{t:2,p:last}]);assert.ok(result.change>0);assert.equal(result.change,(last-first)/first*100);});
