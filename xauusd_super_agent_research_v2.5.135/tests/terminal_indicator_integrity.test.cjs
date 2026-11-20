/* Synthetic chart-studio indicator math. No real broker feed. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('fs'),path=require('path'),vm=require('vm');
const html=fs.readFileSync(path.join(__dirname,'../static/terminal_page.js'),'utf8'); // v2.5.136: terminal script extracted from xau_terminal.html
const math=html.slice(html.indexOf('function rsi('),html.indexOf('function atr('));
const fmt=html.slice(html.indexOf('function fmt('),html.indexOf('function timeLabel('));
const weighted=html.slice(html.indexOf('function tickWeightedDayAverage('),html.indexOf('class Chart{'));
const context={};vm.createContext(context);vm.runInContext(math+'\n'+fmt+'\n'+weighted+'\nthis.rsi=rsi;this.fmt=fmt;this.avg=tickWeightedDayAverage;',context);
const row=(t,h,l,c,v)=>({t,h,l,c,v});const T='2026-01-01T';
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-10,`${a} != ${b}`);
test('RSI is unavailable before 14 changes and begins at candle 15',()=>{const r=context.rsi(Array.from({length:16},(_,i)=>i+1));assert.equal(r.length,16);for(let i=0;i<14;i++)assert.equal(r[i],null);assert.equal(r[14],100);assert.equal(r[15],100)});
test('RSI correctly keeps legitimate flat and down values',()=>{assert.equal(context.rsi(Array(15).fill(3))[14],50);assert.equal(context.rsi(Array.from({length:15},(_,i)=>15-i))[14],0)});
test('missing and malformed values do not become zero',()=>{for(const x of [null,undefined,'', '1',true,{},NaN,Infinity])assert.equal(context.fmt(x),'—');assert.equal(context.fmt(0),'0.00');assert.equal(context.fmt(1.234),'1.23')});
test('zero volume remains unavailable until positive weight appears',()=>{const r=context.avg([row(T+'00:00:00Z',3,1,2,0),row(T+'00:01:00Z',6,3,3,2),row(T+'00:02:00Z',9,3,6,0)]);assert.equal(r[0],null);near(r[1],4);near(r[2],4)});
test('weighted typical price and source-date reset',()=>{const r=context.avg([row(T+'00:00:00Z',3,1,2,1),row(T+'00:01:00Z',6,3,3,3),row('2026-01-02T00:00:00Z',10,8,9,0),row('2026-01-02T00:01:00Z',10,8,9,1)]);near(r[0],2);near(r[1],3.5);assert.equal(r[2],null);near(r[3],9)});
test('extreme finite positive weights do not overflow cumulative sums',()=>{const r=context.avg([row(T+'00:00:00Z',3,1,2,1e308),row(T+'00:01:00Z',6,3,3,1e308),row(T+'00:02:00Z',6,3,3,1e308)]);near(r[1],3);near(r[2],10/3)});
test('extreme finite prices remain representable',()=>{const x=Number.MAX_VALUE,r=context.avg([row(T+'00:00:00Z',x,x,x,1),row(T+'00:01:00Z',x,x,x,1)]);assert.ok(r.every(Number.isFinite));assert.equal(r[1],x)});
test('invalid weights poison only that source date',()=>{const r=context.avg([row(T+'00:00:00Z',3,1,2,1),row(T+'00:01:00Z',3,1,2,-1),row(T+'00:02:00Z',3,1,2,1),row('2026-01-02T00:00:00Z',3,1,2,1)]);assert.equal(r[1],null);assert.equal(r[2],null);near(r[3],2)});
test('unknown date does not silently bridge groups',()=>{const r=context.avg([row(T+'00:00:00Z',3,1,2,1),row('bad',3,1,2,1),row('2026-01-02T00:00:00Z',3,1,2,1)]);assert.equal(r[1],null);assert.equal(r[2],null)});
