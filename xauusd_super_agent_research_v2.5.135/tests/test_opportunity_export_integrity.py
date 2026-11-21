"""Synthetic CSV endpoint tests. No broker, spreadsheet or order execution."""
import ast,csv,io,unittest,time
from live_publication import safe_live_view
from opportunity_radar import build_opportunity_radar
from test_opportunity_radar import sample_frame
from pathlib import Path
from unittest.mock import patch
from flask import Flask, jsonify, Response

ROOT=Path(__file__).resolve().parents[1]
from scope_builder import compile_production

def client_for(view):
    app=Flask('opportunity-export-integrity')
    scope={'app':app,'_live_view':lambda:view,'jsonify':jsonify,'Response':Response,'csv':csv,'io':io}
    tree=ast.parse((ROOT/'server.py').read_text())
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('api_opportunities_export','api_opportunities_summary')]
    exec(compile_production(nodes,ROOT/'server.py'),scope)
    return app.test_client()

def view(items,ready=True):
    return {'ready':ready,'stale':not ready,'error':'Synthetic unavailable','opportunities':items,'opportunity_events':[],'timestamp':'synthetic'}

def row():
    return {'timestamp':'2026-01-01T00:00:00+00:00','id':'normal','timeframe':'M5','direction':'LONG','scenario':'RETEST','state':'TRIGGERED','decision_grade':'A','score':90,'trigger':3000.001234567,'entry_zone':[2999.9,3000.2],'invalidation':2997.5,'target':3005.75,'estimated_rr':0,'distance_atr':0,'readiness':{'status':'WAIT','blockers':['Not confirmed']},'session':{'name':'London'},'volatility':{'regime':'NORMAL'},'multi_timeframe':{'label':'MIXED'}}

class OpportunityExportIntegrity(unittest.TestCase):
    def parse(self, response):return list(csv.DictReader(io.StringIO(response.get_data(as_text=True))))
    def test_normal_rows_and_numeric_precision_and_zero(self):
        response=client_for(view([row()])).get('/api/opportunities/export.csv');self.assertEqual(response.status_code,200);r=self.parse(response)[0]
        self.assertEqual(r['trigger'],'3000.001234567');self.assertEqual(r['estimated_rr'],'0');self.assertEqual(r['distance_atr'],'0');self.assertEqual(r['entry_low'],'2999.9');self.assertEqual(r['blockers'],'Not confirmed')
        self.assertIn('attachment',response.headers['Content-Disposition']);self.assertEqual(response.mimetype,'text/csv');self.assertEqual(response.headers['Cache-Control'],'no-store');self.assertEqual(response.headers['X-Content-Type-Options'],'nosniff')
    def test_formula_like_text_is_prefixed_and_csv_round_trips(self):
        r=row();r['id']=' =HYPERLINK("http://example.invalid","click")';r['scenario']='+SUM(1,2)';r['session']['name']='\ttext';r['readiness']['blockers']=['@cmd','safe, "quoted"']
        response=client_for(view([r])).get('/api/opportunities/export.csv');self.assertEqual(response.status_code,200);out=self.parse(response)[0]
        self.assertEqual(out['id'],"' =HYPERLINK(\"http://example.invalid\",\"click\")");self.assertEqual(out['scenario'],"'+SUM(1,2)");self.assertEqual(out['session'],"'\ttext");self.assertEqual(out['blockers'],"'@cmd | safe, \"quoted\"")
    def test_negative_numeric_values_not_formula_escaped(self):
        r=row();r['estimated_rr']=-1;response=client_for(view([r])).get('/api/opportunities/export.csv');self.assertEqual(response.status_code,200);self.assertEqual(self.parse(response)[0]['estimated_rr'],'-1')
    def test_missing_optional_fields_are_blank(self):
        response=client_for(view([{'id':'partial'}])).get('/api/opportunities/export.csv');self.assertEqual(response.status_code,200);r=self.parse(response)[0];self.assertEqual(r['trigger'],'');self.assertEqual(r['blockers'],'');self.assertEqual(r['entry_low'],'')
    def test_malformed_nested_rows_rejected_without_partial_csv(self):
        cases=[None,[],{'entry_zone':'bad'},{'entry_zone':[1]},{'entry_zone':[1,2,3]},{'entry_zone':[1,'2']},{'readiness':'bad'},{'readiness':{'blockers':'bad'}},{'readiness':{'blockers':['ok',3]}},{'session':[]},{'id':{}},{'trigger':True},{'score':'90'},{'target':float('inf')},{'scenario':'bad\x00text'}]
        for bad in cases:
            with self.subTest(bad=bad):
                response=client_for(view([row(),bad])).get('/api/opportunities/export.csv');self.assertEqual(response.status_code,422);self.assertEqual(response.mimetype,'application/json');self.assertFalse(response.json['ready']);self.assertNotIn('text/csv',response.content_type)
    def test_empty_valid_list_and_stale_refusal(self):
        response=client_for(view([])).get('/api/opportunities/export.csv');self.assertEqual(response.status_code,200);self.assertEqual(self.parse(response),[])
        response=client_for(view([row()],False)).get('/api/opportunities/export.csv');self.assertEqual(response.status_code,503)
    def test_missing_list_not_an_empty_export(self):
        data=view([]);data.pop('opportunities');response=client_for(data).get('/api/opportunities/export.csv');self.assertEqual(response.status_code,422)
    def test_real_flask_app_route_and_headers(self):
        import server
        with patch.object(server, '_live_view', return_value=view([row()])):
            response=server.app.test_client().get('/api/opportunities/export.csv')
            self.assertEqual(response.status_code,200);self.assertEqual(self.parse(response)[0]['id'],'normal');self.assertEqual(response.headers['Cache-Control'],'no-store')
        with patch.object(server, '_live_view', return_value=view([{'entry_zone':'bad'}])):
            response=server.app.test_client().get('/api/opportunities/export.csv');self.assertEqual(response.status_code,422)
        with patch.object(server, '_live_view', return_value=view([],False)):
            self.assertEqual(server.app.test_client().get('/api/opportunities/export.csv').status_code,503)
    def test_actual_synthetic_scanner_output_is_exportable(self):
        df=sample_frame();items=build_opportunity_radar({'M15':df},float(df['High'].max()-.8),timeframes=('M15',));self.assertTrue(items)
        response=client_for(view(items)).get('/api/opportunities/export.csv');self.assertEqual(response.status_code,200);self.assertEqual(len(self.parse(response)),len(items))
    def test_formula_prefixes_and_whitespace(self):
        for text in ('=1+1','+1','-1','@cmd','  =1','\tvalue',' \nvalue','\rvalue','\u00a0@cmd'):
            with self.subTest(text=text):
                r=row();r['id']=text;response=client_for(view([r])).get('/api/opportunities/export.csv');self.assertEqual(self.parse(response)[0]['id'],"'"+text)
        r=row();r['id']='normal, \"quoted\"\nsecond line';self.assertEqual(self.parse(client_for(view([r])).get('/api/opportunities/export.csv'))[0]['id'],r['id'])
    def test_absent_publication_is_not_confirmed_empty(self):
        now=time.time();raw={'connected':True,'error':'','price':100,'bid':99.9,'ask':100.1,'spread':.2,'last_scan_epoch':now,'last_quote_epoch':now,'scan_count':1,'account_identity_sha256':'a'*64,'symbol':'XAUUSD','opportunity_events':[]}
        packet=safe_live_view(raw,scan_interval=10,as_of=now);self.assertTrue(packet['ready']);self.assertFalse(packet['opportunities_available']);self.assertEqual(packet['opportunities'],[])
        client=client_for(packet);self.assertEqual(client.get('/api/opportunities/export.csv').status_code,422);summary=client.get('/api/opportunities/summary').json;self.assertFalse(summary['available']);self.assertIsNone(summary['total'])
        raw['opportunities']=[];packet=safe_live_view(raw,scan_interval=10,as_of=now);self.assertTrue(packet['opportunities_available']);self.assertTrue(client_for(packet).get('/api/opportunities/summary').json['available'])
    def test_summary_malformed_rows_not_a_confirmed_zero(self):
        for items,events in [([None],[]),([],[None])]:
            data=view(items);data['opportunity_events']=events;result=client_for(data).get('/api/opportunities/summary').json
            self.assertFalse(result['available']);self.assertIsNone(result['total'])
        result=client_for(view([{'state':[],'readiness':{'status':{}}}])).get('/api/opportunities/summary').json
        self.assertEqual(result['by_state'],{'UNKNOWN':1});self.assertEqual(result['by_readiness'],{'UNKNOWN':1})
if __name__=='__main__':unittest.main()
