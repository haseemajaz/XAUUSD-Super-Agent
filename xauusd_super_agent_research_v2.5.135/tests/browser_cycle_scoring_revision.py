from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
from datetime import datetime,timezone
import os,time,threading
ROOT=Path(__file__).resolve().parents[1];os.chdir(ROOT)
server=ThreadingHTTPServer(('127.0.0.1',0),SimpleHTTPRequestHandler);threading.Thread(target=server.serve_forever,daemon=True).start()
now=time.time(); h='a'*64;stamp=datetime.fromtimestamp(now,timezone.utc).isoformat()
def sig(name,confidence=80,dir='BULLISH',typ='INDICATOR',rr=3):return {'name':name,'timeframe':'M5','direction':dir,'signal':'BUY' if dir=='BULLISH' else 'SELL','type':typ,'confidence':confidence,'rr':rr,'entry':2660,'sl':2650,'tp':2690,'timestamp':stamp,'notes':'Synthetic'}
a=sig('Support-Flip A',95);selected=sig('EMA Stack',80);new=sig('Support-Flip new',96)
state={'connected':True,'ready':True,'stale':False,'symbol':'XAUUSD','account_identity_sha256':h,'last_scan_epoch':now,'last_quote_epoch':now,'scan_count':4,'timeframes_ready':8,'timeframes_requested':8,'scan_duration_ms':123,'price':2660,'bid':2659.9,'ask':2660.1,'spread':.2,'timestamp':'00:00:00','signals':[a,selected], 'opportunities':[], 'account':{},'candles':{}, 'publication':{'last_scan_epoch':now,'last_quote_epoch':now,'max_scan_age_seconds':300,'account_identity_sha256':h,'symbol':'XAUUSD','scan_count':4,'publication_id':'a'*32}}
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/local/bin/chromium',args=['--no-sandbox']);c=b.new_context();page=c.new_page()
 def respond(route):route.fulfill(json=state if '/api/state' in route.request.url else {})
 page.route('**/api/**',respond);page.goto('http://127.0.0.1:'+str(server.server_port)+'/dashboard.html');page.wait_for_timeout(500)
 page.evaluate('()=>clickS(G.signals[1])'); before=page.evaluate('G.sel.name');state['signals']=[new,a,selected];page.evaluate('fetchRender()');page.wait_for_timeout(150);after=page.evaluate('G.sel.name');assert before == after == 'EMA Stack', (before,after);print('Selection retained:',after)
 results=page.evaluate('''()=>{G.setupFilters={rr:false,conf:false,session:false};SETUP_STATE.requireMultiTF=false;
 const s=(name,direction,confidence,rr=2)=>({name,direction,confidence,rr,timeframe:'M5',type:'INDICATOR',entry:2660,sl:2650,tp:2690});
 const bulls=['Support-Flip test','EMA Stack','RSI'].map(n=>s(n,'BULLISH',20));const bear=s('Other','BEARISH',100,1);
 let original=[...bulls,bear],dup=[...bulls,...bulls,...bulls,...bulls,bear];
 const val=x=>({result:buildSetups(x).map(s=>({dir:s.dir,share:s.dirPct,score:s.confluence.score})),bull:scoreConfluence(x,'BUY').score});return {original:val(original),duplicated:val(dup)}; }''');assert results['original']==results['duplicated']=={'result':[],'bull':3}, results;print('Directional duplicate weighting passed')
 b.close()
server.shutdown()
