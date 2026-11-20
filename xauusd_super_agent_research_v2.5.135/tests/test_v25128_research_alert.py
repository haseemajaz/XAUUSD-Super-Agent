"""Presentation contracts and deterministic research alert expiry tests (Node required)."""
import unittest, subprocess, json
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class ResearchAlertContracts(unittest.TestCase):
 def test_safe_text(self):self.assertNotIn('innerHTML',(R/'static/research_alert.js').read_text())
 def test_no_data_actions(self):
  s=(R/'static/research_alert.js').read_text()
  for x in ['fetch(', 'localStorage', '/api/', 'order_send']:self.assertNotIn(x,s)
 def test_real_buttons(self):
  s=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text())
  for x in ['dismiss','pin','permission']:self.assertIn(f'<button id="research-alert-{x}" type="button"',s)
 def test_no_automatic_permission(self):
  s=((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text()).split('function fireGradeAAlert(setup){')[1].split('function buildSetups')[0]
  self.assertNotIn('requestPermission',s);self.assertIn('typeof Notification',s);self.assertNotIn('innerHTML',s)
 def test_nonmodal_labelled(self):self.assertIn('hidden aria-labelledby="research-alert-title"',((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text()))
 def test_stale_force_hide(self):self.assertIn('window.ResearchAlert) window.ResearchAlert.hide();',((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text()))
 def test_research_copy(self):self.assertIn('not win probabilities or trade approval',((R/'dashboard.html').read_text()+(R/'static/dashboard_page.css').read_text()+(R/'static/dashboard_page.js').read_text()))
 def test_timer_contracts(self):
  script=r'''
const assert=require('assert'),{createExpiry,permissionState}=require('./static/research_alert.js');
let t=0,next=0,q=new Map(),expired=0;const e=createExpiry({now:()=>t,setTimer:(f,d)=>{q.set(++next,{f,d});return next},clearTimer:id=>q.delete(id),onExpire:()=>expired++});
e.restart();assert.equal(q.get(next).d,15000);const old=q.get(next).f;
t=4000;e.pause('pointer');assert.equal(e.snapshot().remaining,11000);assert.equal(q.size,0);
e.pause('focus');e.resume('pointer');assert.equal(q.size,0);e.resume('focus');assert.equal(q.get(next).d,11000);
e.restart();old();assert.equal(expired,0);assert.equal(e.snapshot().active,true);
e.pause('pin');t=100000;assert.equal(e.snapshot().remaining,15000);e.resume('pin');assert.equal(q.get(next).d,15000);
e.restart(['hidden','window']);assert.equal(q.size,0);e.resume('hidden');assert.equal(q.size,0);e.resume('window');assert.equal(q.size,1);
const stale=q.get(next).f;e.cancel();stale();assert.equal(expired,0);assert.equal(e.snapshot().active,false);
e.restart();t+=15000;q.get(next).f();assert.equal(expired,1);assert.equal(e.snapshot().active,false);
e.restart();t-=500;e.pause('focus');assert.equal(e.snapshot().remaining,15000);
assert.equal(permissionState(undefined),'unsupported');for(const p of ['default','granted','denied'])assert.equal(permissionState({permission:p,requestPermission(){}}),p);
assert.equal(permissionState({get requestPermission(){throw Error('blocked')}}),'unsupported');
console.log('timer and permission contracts passed');
'''
  result=subprocess.run(['node','-e',script],cwd=R,text=True,capture_output=True);self.assertEqual(result.returncode,0,result.stderr)
