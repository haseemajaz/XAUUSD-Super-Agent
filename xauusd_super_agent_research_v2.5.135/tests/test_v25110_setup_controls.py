from pathlib import Path
import unittest,subprocess,shutil
ROOT=Path(__file__).resolve().parents[1]
class SetupControlContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=(ROOT/'dashboard.html').read_text();cls.css=(ROOT/'static/setup_controls.css').read_text();cls.js=(ROOT/'static/setup_controls.js').read_text()
 def test_page_local_assets(self):
  for n in ['setup_controls.css','setup_controls.js']:
   self.assertIn('/static/'+n,self.html)
   for p in ['radar.html','backtest.html','xau_terminal.html']:self.assertNotIn(n,(ROOT/p).read_text())
 def test_range_label(self):self.assertIn('<label for="expiry-input">Hide setups after</label>',self.html)
 def test_range_limits_handler(self):self.assertIn('min="5" max="60" value="30" step="5" aria-label="Hide setups after" aria-describedby="setup-expiry-help" oninput="updateExpiry(this.value)"',self.html)
 def test_range_help(self):self.assertIn('This does not place or close orders.',self.html)
 def test_h1_help(self):self.assertIn('An explicit neutral H1 does not block them.',self.html);self.assertIn('aria-describedby="setup-h1-help"',self.html)
 def test_h1_tooltip(self):self.assertNotIn('H1 bias REQUIRED',self.html);self.assertIn('H1 conflict filter is off',self.html)
 def test_group_name(self):self.assertIn('role="group" aria-label="Setup quality filters"',self.html)
 def test_handlers_preserved(self):
  for k in ['rr','conf','session']:self.assertIn("toggleSetupFilter('"+k+"',this)",self.html)
  self.assertIn('onclick="toggleMultiTF(this)"',self.html)
 def test_descriptive_labels(self):self.assertIn('>Confidence ≥ 75%</button>',self.html);self.assertIn('>Session quality</button>',self.html)
 def test_helper_only_presentation(self):
  for x in ['fetch(','SETUP_STATE','G.','localStorage','toggleMultiTF(','rSetups(','innerHTML','keydown']:self.assertNotIn(x,self.js)
 def test_pressed_from_existing_class(self):self.assertIn("classList.contains('on')",self.js);self.assertIn("setAttribute('aria-pressed',String(on))",self.js)
 def test_visible_badge(self):self.assertIn("badge.textContent=on?'On':'Off'",self.js);self.assertIn("setAttribute('aria-hidden','true')",self.js)
 def test_mutation_class_only(self):self.assertIn("attributeFilter:['class']",self.js)
 def test_value_text(self):self.assertIn("range.value+' minutes'",self.js);self.assertIn("addEventListener('input',syncExpiry)",self.js)
 def test_large_range_target(self):self.assertIn('height:44px!important',self.css);self.assertIn('min-height:44px!important',self.css)
 def test_focus_and_range_tracks(self):
  for x in ['::-webkit-slider-runnable-track','::-moz-range-track',':focus-visible','outline:3px solid var(--blue)','overflow-y:auto!important','flex:0 0 auto!important']:self.assertIn(x,self.css)
 def test_no_helper_fallback(self):self.assertNotIn('disabled',self.js);self.assertNotIn('preventDefault',self.js);self.assertIn('class="setup-filter-pill on"',self.html)
 def test_syntax(self):
  if not shutil.which('node'):self.skipTest('Node unavailable')
  self.assertEqual(subprocess.run(['node','--check',str(ROOT/'static/setup_controls.js')],capture_output=True).returncode,0)
