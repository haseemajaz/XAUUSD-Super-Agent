"""Compare browser consistency gate to actual Python detector on synthetic data."""
import json, shutil, subprocess, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd
from session_context import collect_session_context
ROOT=Path(__file__).resolve().parents[1]

@unittest.skipUnless(shutil.which('node'),'Node is needed to exercise browser JavaScript')
class SessionLabelConsistency(unittest.TestCase):
    def test_hourly_and_boundary_parity(self):
        labels=('London Open Session','London Session (Outside Opening Window)','London/NY Overlap (Peak Liquidity)','NY Session','Asian Session (Consolidation)','Dead Zone (Avoid Trading)')
        cases=[]
        # One second before and exactly at all label boundaries, plus each hour.
        times=[datetime(2026,10,7,h,tzinfo=timezone.utc) for h in range(24)]
        times += [datetime(2026,10,7,h,tzinfo=timezone.utc)-timedelta(seconds=1) for h in (7,9,12,17,21,22)]
        for tf,seconds in [('M1',60),('M5',300),('M15',900),('H1',3600)]:
            for end in times:
                idx=pd.date_range(end=pd.Timestamp(end)-pd.Timedelta(seconds=seconds),periods=60,freq=f'{seconds}s')
                df=pd.DataFrame({'Open':100.,'High':101.,'Low':99.,'Close':100.2,'Volume':10.},index=idx)
                row=collect_session_context(df,tf)
                self.assertEqual(len(row),1,(tf,end))
                cases.append(row[0])
        html=((ROOT/'dashboard.html').read_text()+(ROOT/'static/dashboard_page.css').read_text()+(ROOT/'static/dashboard_page.js').read_text())
        begin=html.index('const SESSION_CONTEXT_RULES=Object.freeze(')
        end=html.index('// The current server publishes neutral session evidence',begin)
        js=html[begin:end]+'''\nconst rows=JSON.parse(require('fs').readFileSync(0,'utf8')); const labels=Object.keys(SESSION_CONTEXT_RULES);let errors=[];for(const row of rows){const t=Date.parse(row.decision_time_utc)/1000;const good=getSessionQuality([row],row.timeframe,true,t);if(good.state==='unavailable')errors.push(['valid',row,good]);for(const name of labels){if(name===row.name)continue;const bad=getSessionQuality([{...row,name}],row.timeframe,true,t);if(bad.reason!=='label-time-mismatch')errors.push(['mismatch',row,name,bad]);}}console.log(JSON.stringify({cases:rows.length,errors}));'''
        result=subprocess.run([shutil.which('node'),'-e',js],input=json.dumps(cases),text=True,capture_output=True,check=True)
        data=json.loads(result.stdout);self.assertEqual(data['cases'],120);self.assertEqual(data['errors'],[])
