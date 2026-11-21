from playwright.sync_api import sync_playwright
import time, os, threading, sys, itertools
from datetime import datetime, timezone
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0,str(ROOT))
from confluence_policy import score
server=ThreadingHTTPServer(('127.0.0.1',0),SimpleHTTPRequestHandler)
threading.Thread(target=server.serve_forever,daemon=True).start()
base='http://127.0.0.1:'+str(server.server_port)
now=time.time();h='a'*64
state={'connected':True,'ready':True,'stale':False,'symbol':'XAUUSD','account_identity_sha256':h,'last_scan_epoch':now,'last_quote_epoch':now,'scan_count':4,'timeframes_ready':8,'timeframes_requested':8,'scan_duration_ms':123,'price':2660,'bid':2659.9,'ask':2660.1,'spread':.2,'timestamp':'00:00:00','signals':[], 'opportunities':[], 'account':{},'candles':{}, 'publication':{'last_scan_epoch':now,'last_quote_epoch':now,'max_scan_age_seconds':300,'account_identity_sha256':h,'symbol':'XAUUSD','scan_count':4,'publication_id':'a'*32}}
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/local/bin/chromium',args=['--no-sandbox'])
 for theme in ['light','dark']:
  for width in [390,1280]:
   c=b.new_context(viewport={'width':width,'height':1000},color_scheme=theme,reduced_motion='reduce');page=c.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   def respond(route):
    url=route.request.url
    if '/api/state' in url: route.fulfill(json=state)
    elif '/api/confluence' in url: route.fulfill(status=503,json={'error':'Live confluence unavailable'})
    else:route.fulfill(json={})
   page.route('**/api/**',respond)
   page.goto(base+'/dashboard.html',wait_until='domcontentloaded');page.wait_for_timeout(1000)
   page.evaluate('(data)=>rOps(data)',state)
   assert page.locator('#ops-tf').inner_text()=='8 / 8'
   assert page.evaluate("mS('Directional Score: LONG 70%','PROB') && mS('Win Probability legacy','PROB')")
   assert page.get_by_role('button',name='Directional score').count()==1
   assert page.evaluate("getHTFBias([])")=='UNAVAILABLE'
   page.evaluate("XauDashboardView.setStatus(false,'Pattern analysis failed on H1; research cycle withheld')")
   assert page.locator('#feed-status').inner_text()=='Research cycle unavailable'
   valid_time=datetime.fromtimestamp(now-3600,timezone.utc).isoformat()
   for direction in ['BULLISH','BEARISH','NEUTRAL','INVALID']:
    context={'status':'AVAILABLE','direction':direction,'decision_time_utc':valid_time}
    result=page.evaluate("ctx=>{G.state.h1_bias_context=ctx;return getHTFBias([])}",context)
    assert result==(direction if direction!='INVALID' else 'UNAVAILABLE'), (direction,result)
   assert page.evaluate("()=>{G.state.h1_bias_context.decision_time_utc='bad';return getHTFBias([])}")=='UNAVAILABLE'
   assert page.evaluate("()=>{G.state.h1_bias_context=null;return getHTFBias([{timeframe:'H1',direction:'BULLISH'}])}")=='UNAVAILABLE'
   cases=[
    [{'timeframe':'M5','direction':'BULLISH','name':'RSI Volume Spike','type':'CANDLE','rr':2}],
    [{'timeframe':'M5','direction':'BULLISH','name':'RSI','type':'OTHER','rr':2},{'timeframe':'M5','direction':'BULLISH','name':'RSI','type':'OTHER','rr':2},{'timeframe':'H1','direction':'BULLISH','name':'EMA Stack','type':'OTHER','rr':'1.5'}],
    [{'timeframe':'M5','direction':'BEARISH','name':'Fibonacci','type':'FIBONACCI','rr':'2x'},{'timeframe':'M5','direction':'BEARISH','name':'Volume Spike','type':'OTHER','rr':3}]
   ]
   ambiguous=[{'timeframe':'M5','direction':'BULLISH','name':'RSI Volume Spike','type':'CANDLE','rr':2},
              {'timeframe':'M5','direction':'BULLISH','name':'RSI','type':'OTHER','rr':2},
              {'timeframe':'M5','direction':'BULLISH','name':'EMA Stack','type':'INDICATOR','rr':2}]
   cases.extend(map(list,itertools.permutations(ambiguous)))
   duplicate_a={'timeframe':'M5','direction':'BULLISH','name':'RSI','type':'CANDLE','rr':2}
   duplicate_b={**duplicate_a,'type':'OTHER'}
   cases.extend([[duplicate_a,duplicate_b],[duplicate_b,duplicate_a]])
   for rows in cases:
    for side in ['BUY','SELL']:
     py=score(rows,side); js=page.evaluate("([rows,side])=>scoreConfluence(rows,side)",[rows,side])
     assert py['score']==js['score'] and py['max_score']==js['max'] and list(py['categories'])==list(js['hit']) and py['categories']=={r['cat']:r['name'] for r in js['reasons']}, (py,js)
   setup_result=page.evaluate("""([now,dt])=>{
      const mk=name=>({timeframe:'M5',direction:'BULLISH',name,type:'INDICATOR',rr:3,confidence:80,entry:2660,sl:2650,tp:2690});
      const signals=['Support-Flip research','EMA Stack','RSI'].map(mk);
      G.setupFilters={rr:false,conf:false,session:false};SETUP_STATE.requireMultiTF=true;
      const results={};for(const dir of ['NEUTRAL','BULLISH','BEARISH','INVALID']){
        G.state.h1_bias_context={status:'AVAILABLE',direction:dir,decision_time_utc:dt};
        results[dir]=buildSetups(signals).length;
      }
      G.state.h1_bias_context=null;results.missing=buildSetups(signals).length;
      SETUP_STATE.requireMultiTF=false;results.filterOff=buildSetups(signals).length;return results;
   }""",[now,valid_time])
   assert setup_result=={'NEUTRAL':1,'BULLISH':1,'BEARISH':0,'INVALID':0,'missing':0,'filterOff':1},setup_result
   assert page.locator('.workspace-links').is_hidden() and page.locator('.ws-links').is_visible()
   assert page.locator('.calendar-warning').is_visible()
   assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
   page.evaluate('(data)=>rOps({...data,timeframes_requested:null})',state);assert page.locator('#ops-tf').inner_text()=='—'
   page.evaluate('(data)=>rOps({...data,timeframes_ready:9})',state);assert page.locator('#ops-tf').inner_text()=='—'
   print(theme,width,'checks passed; page errors:',errors)
   c.close()
 # Analytics: distinguish failed fetch from successfully empty signals.
 c=b.new_context();page=c.new_page();mode={'fresh':False}
 def confl(route):
  if '/api/confluence' in route.request.url:
   if not mode['fresh']:route.fulfill(status=503,json={'error':'Unavailable'})
   else:route.fulfill(json={'buy':{'score':None,'grade':None,'action':'No current signals','reasons':[]},'sell':{'score':None,'grade':None,'action':'No current signals','reasons':[]}})
  else:route.fulfill(json={})
 page.route('**/api/**',confl);page.goto(base+'/backtest.html');page.wait_for_timeout(300);page.evaluate('loadConfluence()');page.wait_for_timeout(300)
 assert page.locator('#cg-buy').inner_text()=='—' and page.locator('#ca-buy').inner_text()=='Live context unavailable'
 mode['fresh']=True;page.evaluate('loadConfluence()');page.wait_for_timeout(300)
 assert page.locator('#cg-buy').inner_text()=='—' and page.locator('#ca-buy').inner_text()=='No current signals'
 print('analytics unavailable and empty states passed');c.close();b.close()

server.shutdown()
