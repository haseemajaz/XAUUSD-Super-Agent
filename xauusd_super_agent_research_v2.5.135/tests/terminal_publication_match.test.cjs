/* Synthetic identity checks; no real feed or broker calls. */
const test=require('node:test'),assert=require('node:assert/strict'),safe=require('../static/live_safety.js');
const now=1800000000,id='a'.repeat(64),pub={publication_id:'b'.repeat(32),scan_count:3,account_identity_sha256:id,symbol:'XAUUSD',last_scan_epoch:now-2,last_quote_epoch:now-1,max_scan_age_seconds:60};
const snapshot={ready:true,connected:true,stale:false,symbol:'XAUUSD',account_identity_sha256:id,scan_count:3,price:100,bid:99,ask:101,spread:2,publication:pub};
const chart={ready:true,stale:false,closed_only:true,timeframe:'M1',symbol:'XAUUSD',publication:{...pub},candles:[]};
const match=(s=snapshot,c=chart,tf='M1',n=now)=>safe.chartMatchesSnapshot(s,c,tf,n);
test('matching current quote and chart accepted',()=>assert.equal(match(),true));
test('every publication identity field must agree',()=>{for(const [key,v] of Object.entries({publication_id:'c'.repeat(32),scan_count:4,account_identity_sha256:'c'.repeat(64),symbol:'OTHER',last_scan_epoch:now-3,last_quote_epoch:now-2,max_scan_age_seconds:61})){assert.equal(match(snapshot,{...chart,publication:{...pub,[key]:v}}),false,key)}});
test('invalid and missing publication IDs cannot match',()=>{for(const v of [null,'',true,'b'.repeat(31),'g'.repeat(32),'B'.repeat(32)])assert.equal(match({...snapshot,publication:{...pub,publication_id:v}},{...chart,publication:{...pub,publication_id:v}}),false)});
test('timeframe, source symbol, ready and closed-only contracts required',()=>{for(const [key,v] of Object.entries({ready:false,stale:true,closed_only:false,timeframe:'M5',symbol:'OTHER'}))assert.equal(match(snapshot,{...chart,[key]:v}),false,key)});
test('snapshot and chart independently must be fresh',()=>{assert.equal(match(snapshot,chart,'M1',now+31),false);assert.equal(match({...snapshot,connected:false}),false);assert.equal(match({...snapshot,stale:true}),false);assert.equal(match({...snapshot,price:null}),false)});
test('scan count of quote cannot disagree with publication',()=>{assert.equal(match({...snapshot,scan_count:4}),false);assert.equal(match({...snapshot,scan_count:null}),false)});
test('a changed scope yields a changed key even with same ID',()=>{const x=safe.publicationKey(pub,now),y=safe.publicationKey({...pub,account_identity_sha256:'c'.repeat(64)},now);assert.ok(x);assert.notEqual(x,y)});
test('missing or invalid objects fail closed',()=>{for(const v of [null,undefined,{},[]]){assert.equal(safe.chartMatchesSnapshot(v,chart,'M1',now),false);assert.equal(safe.chartMatchesSnapshot(snapshot,v,'M1',now),false);assert.equal(safe.publicationKey(v,now),null)}});
