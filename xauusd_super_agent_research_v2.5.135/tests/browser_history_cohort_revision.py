"""Synthetic local browser checks; set EVIDENCE_OUT to save visual previews."""
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
from datetime import datetime,timezone
import os,time,threading,sys
ROOT=Path(__file__).resolve().parents[1];os.chdir(ROOT);sys.path.insert(0,str(ROOT))
from database import _analytics_from_trades
server=ThreadingHTTPServer(('127.0.0.1',0),SimpleHTTPRequestHandler);threading.Thread(target=server.serve_forever,daemon=True).start()
now=time.time();stamp=datetime.fromtimestamp(now,timezone.utc).isoformat();h='a'*64

def signal(name):return {'name':name,'timeframe':'M5','direction':'BULLISH','signal':'BUY','type':'INDICATOR','confidence':80,'rr':3,'entry':2660,'sl':2650,'tp':2690,'timestamp':stamp,'notes':'Synthetic'}
state={'connected':True,'ready':True,'stale':False,'symbol':'XAUUSD','account_identity_sha256':h,'last_scan_epoch':now,'last_quote_epoch':now,'scan_count':4,'timeframes_ready':8,'timeframes_requested':8,'scan_duration_ms':123,'price':2660,'bid':2659.9,'ask':2660.1,'spread':.2,'timestamp':'00:00:00','signals':[signal(x) for x in ['Support-Flip research','EMA Stack','RSI']],'opportunities':[],'account':{},'candles':{},'research_context':[],'h1_bias_context':{'status':'AVAILABLE','direction':'NEUTRAL','decision_time_utc':datetime.fromtimestamp(now-3600,timezone.utc).isoformat()},'publication':{'last_scan_epoch':now,'last_quote_epoch':now,'max_scan_age_seconds':300,'account_identity_sha256':h,'symbol':'XAUUSD','scan_count':4,'publication_id':'a'*32}}
rows=[]
for i in range(12):
 first=i<8; win=i<6 or i==8; pnl=(1.5 if win else -1.5 if first else -1.)
 rows.append({'id':i+1,'name':'Support-Flip research' if first else 'RSI','direction':'BUY','timeframe':'M5','grade':'A','confidence':80,'entry':2660.,'stop_loss':2650.,'take_profit':2690.,'rr':3.,'resolution_method':'sampled_bid_ask' if first else 'manual','exit_ts':stamp,'fired_at':datetime.fromtimestamp(now-7200+i*60,timezone.utc).isoformat(),'fired_ts':now-7200+i*60,'outcome':'win' if win else 'loss','pnl_r':pnl,'scoring_policy':'exclusive-matching-v2' if first else 'unknown'})
history=_analytics_from_trades(rows,{'status':'VERIFIED_CURRENT_PROCESS','account_identity_sha256':h,'symbol':'XAUUSD'},generated_at=stamp)
history['research_state']={'history_id':'b'*32,'revision':5}
loss_rows=[{**r,'outcome':'loss','pnl_r':-1.} for r in rows]
loss_history=_analytics_from_trades(loss_rows,history['research_profile'],generated_at=stamp);loss_history['research_state']=history['research_state']
out=os.environ.get('EVIDENCE_OUT');
if out:Path(out).mkdir(parents=True,exist_ok=True)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/local/bin/chromium',args=['--no-sandbox'])
 for theme in ('light','dark'):
  for width in (320,390,1280):
   mode={'value':'ready'};errors=[];c=b.new_context(viewport={'width':width,'height':900},color_scheme=theme,reduced_motion='reduce');page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
   def response(r):
    if '/api/state' in r.request.url:r.fulfill(json=state)
    elif '/api/db/backtest' in r.request.url:
     if mode['value']=='ready':r.fulfill(json=history)
     elif mode['value']=='allloss':r.fulfill(json=loss_history)
     elif mode['value']=='inconsistent':r.fulfill(json={**history,'wins':100})
     elif mode['value']=='empty':r.fulfill(json={'analytics_contract':'stored-outcomes-v1','ready':False,'total':0})
     elif mode['value']=='error':r.fulfill(status=503,json={'error':'unavailable'})
     elif mode['value']=='malformed':r.fulfill(json={**history,'by_strategy':{'S/R Flip Retest':{'total':8,'win_rate':'75','total_r':6}}})
    else:r.fulfill(json={})
   page.route('**/api/**',response);page.goto(f'http://127.0.0.1:{server.server_port}/dashboard.html');page.wait_for_timeout(500);page.evaluate('loadReplayStats()')
   assert page.evaluate("getReplay('Support-Flip research').total")==8
   assert page.evaluate("getReplay('S/R Flip')") is None
   page.locator('#overview-tab-setups').click();page.locator('#fpill-session').click();page.locator('.setup-card-context summary').click()
   assert page.locator('.setup-level-heading').inner_text()=='Research levels';assert 'History-wide policy/method cohorts' in page.locator('.setup-context-body').inner_text()
   if out:page.locator('#tab-setups').screenshot(path=f'{out}/setup-{theme}-{width}.png')
   for m in ('empty','error','malformed'):
    mode['value']=m;page.evaluate('loadReplayStats()');assert page.evaluate("getReplay('Support-Flip research')") is None
    assert '75% observed win rate' not in page.locator('.setup-context-body').inner_text()
    if out and m in ('empty','error'):page.locator('#tab-setups').screenshot(path=f'{out}/setup-{m}-{theme}-{width}.png')
   mode['value']='ready';page.evaluate('loadReplayStats()');assert page.evaluate("getReplay('Support-Flip research').total")==8
   assert page.evaluate("()=>{let old=G.state.symbol;G.state.symbol='DIFFERENT';let v=getReplay('Support-Flip research');G.state.symbol=old;return v}") is None
   assert page.evaluate("()=>{let old=SETUP_STATE.replayInfo.received;SETUP_STATE.replayInfo.received=Date.now()-150001;let v=getReplay('Support-Flip research');SETUP_STATE.replayInfo.received=old;return v}") is None
   # Older response is not permitted to overwrite a newer response.
   race=page.evaluate('''async data=>{const real=window.fetch,waiters=[];window.fetch=()=>new Promise(r=>waiters.push(r));let a=loadReplayStats(),b=loadReplayStats();let newer=structuredClone(data);newer.by_strategy['S/R Flip Retest'].total_r=7;waiters[1]({ok:true,json:async()=>newer});await b;waiters[0]({ok:true,json:async()=>data});await a;window.fetch=real;return getReplay('Support-Flip research').total_r}''',history);assert race==7
   raw=datetime.fromtimestamp(now-3600,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')+'.123456+00:00'
   page.evaluate('(raw)=>{G.state.h1_bias_context.decision_time_utc=raw;updateSetupDataQuality(G.signals,true)}',raw)
   assert '.123456 UTC' in page.locator('#setup-h1-current').inner_text()
   page.locator('#overview-tab-backtest').click();page.evaluate('btLoadResults()');page.wait_for_timeout(300)
   assert 'firing order' in page.locator('#bt-curve-summary').inner_text();assert page.locator('#bt-grade-section .bt-cohort').count()==2
   assert 'unverified policy or method' in page.locator('#bt-grade-section').inner_text();assert 'Grade A: 8 observations' in page.locator('#bt-grade-section').inner_text();assert 'EDGE' not in page.locator('#bt-strat-list').inner_text()
   page.locator('.bt-curve-table summary').click();assert page.locator('#bt-curve-values li').count()==12
   colors=page.evaluate("()=>{let before=btEqChart.options.scales.y.ticks.color;document.getElementById('workspaceTheme').value=before==='#52627a'?'dark':'light';document.getElementById('workspaceTheme').dispatchEvent(new Event('change'));let after=btEqChart.options.scales.y.ticks.color;document.getElementById('workspaceTheme').value='system';document.getElementById('workspaceTheme').dispatchEvent(new Event('change'));return [before,after]}");assert colors[0]!=colors[1],colors
   if out:
    page.locator('#bt-data').screenshot(path=f'{out}/history-{theme}-{width}.png')
    if width==1280:
     page.locator('#bt-curve-summary').scroll_into_view_if_needed();page.locator('#right').screenshot(path=f'{out}/history-curve-{theme}-{width}.png')
     page.locator('#bt-grade-section').scroll_into_view_if_needed();page.locator('#right').screenshot(path=f'{out}/history-cohorts-{theme}-{width}.png')
   mode['value']='allloss';page.evaluate('btLoadResults()');assert page.locator('#btv-aw').inner_text()=='Not available';assert page.locator('#bts-aw').inner_text()=='No wins observed.'
   if out:page.locator('#bt-data').screenshot(path=f'{out}/history-no-wins-{theme}-{width}.png')
   mode['value']='inconsistent';page.evaluate('btLoadResults()');assert page.locator('#tab-backtest').get_attribute('data-results-state')=='unavailable';assert page.locator('#bt-data').is_hidden();assert 'inconsistent' in page.locator('#bt-state-detail').inner_text()
   if out:page.locator('#tab-backtest').screenshot(path=f'{out}/history-invalid-{theme}-{width}.png')
   mode['value']='empty';page.evaluate('btLoadResults()');assert page.locator('#tab-backtest').get_attribute('data-results-state')=='empty';assert page.locator('#bt-data').is_hidden()
   if out:page.locator('#tab-backtest').screenshot(path=f'{out}/history-empty-{theme}-{width}.png')
   mode['value']='ready';page.evaluate('btLoadResults()');assert page.locator('#tab-backtest').get_attribute('data-results-state')=='ready';assert page.locator('#bt-tf-section').inner_text().startswith('M5')
   # Exercise the dashboard's real clear helper with an old GET held open.
   race_clear=page.evaluate('''async oldData=>{let release,gets=0,oldFetch=window.fetch,oldConfirm=window.confirm;window.confirm=()=>true;
     btSavedResultsLoader=XauStoredOutcomes.createLoader({request:()=>{gets++;return gets===1?new Promise(r=>release=r):Promise.resolve({ok:true,json:async()=>({analytics_contract:'stored-outcomes-v1',ready:false,total:0})})},view:btSetResultsView,render:btPresentResults});
     window.fetch=async url=>url==='/api/db/clear'?{ok:true,json:async()=>({ok:true})}:{ok:true,json:async()=>({analytics_contract:'stored-outcomes-v1',ready:false,total:0})};
     const first=btLoadResults();await Promise.resolve();await btClear();await btLoadResults();release({ok:true,json:async()=>oldData});await first;
     const result={gets,state:document.getElementById('tab-backtest').dataset.resultsState,hidden:document.getElementById('bt-data').hidden};window.fetch=oldFetch;window.confirm=oldConfirm;return result}''',history)
   assert race_clear['gets']>=2 and race_clear['state']=='empty' and race_clear['hidden'],race_clear
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');assert page.locator('#tab-backtest').evaluate('el=>el.scrollWidth<=el.clientWidth+1');assert not errors,errors
   print(theme,width,'passed');c.close()
 b.close()
server.shutdown()
