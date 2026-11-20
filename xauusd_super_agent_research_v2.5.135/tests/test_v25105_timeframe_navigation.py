import json,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
JS=(ROOT/'static/workspace_ui.js').read_text().split('/* v2.5.105 timeframe navigation */')[1]
HTML=(ROOT/'xau_terminal.html').read_text()
CSS=(ROOT/'static/workspace_ui.css').read_text()
DELTA=JS[JS.index('  function timeframeScrollDelta('):JS.index('  const rail=')]
class TimeframeNavigation(unittest.TestCase):
 def delta(self,view,item,expected):
  code=DELTA+'\nconst assert=require("assert");assert.equal(timeframeScrollDelta('+json.dumps(view)+','+json.dumps(item)+'),'+json.dumps(expected)+');'
  result=subprocess.run(['node','-e',code],capture_output=True,text=True);self.assertEqual(result.returncode,0,result.stderr)
 def test_delta_inside(self):self.delta({"left":100,"right":300},{"left":104,"right":296},0)
 def test_delta_left_edge(self):self.delta({"left":100,"right":300},{"left":100,"right":144},-4)
 def test_delta_right_edge(self):self.delta({"left":100,"right":300},{"left":256,"right":300},4)
 def test_delta_left_outside(self):self.delta({"left":100,"right":300},{"left":50,"right":94},-54)
 def test_delta_right_outside(self):self.delta({"left":100,"right":300},{"left":310,"right":354},58)
 def test_delta_far_left(self):self.delta({"left":100,"right":300},{"left":-100,"right":-56},-204)
 def test_delta_far_right(self):self.delta({"left":100,"right":300},{"left":500,"right":544},248)
 def test_delta_fraction_left(self):self.delta({"left":100,"right":300},{"left":103.5,"right":147.5},-0.5)
 def test_delta_fraction_right(self):self.delta({"left":100,"right":300},{"left":252.5,"right":296.5},0.5)
 def test_delta_small_inside(self):self.delta({"left":100,"right":300},{"left":150,"right":194},0)
 def test_scroll_controls_semantics(self):
  self.assertIn('aria-label="Show earlier timeframes" aria-controls="timeframeStrip"',HTML);self.assertIn('aria-label="Show later timeframes" aria-controls="timeframeStrip"',HTML)
 def test_preserves_eight_native_buttons(self):self.assertEqual(HTML.count('class="tool tf'),8)
 def test_clear_drawings_label(self):self.assertIn('onclick="clearDrawings()" aria-label="Clear drawings"',HTML)
 def test_existing_script_loading_contract(self):
  self.assertNotIn('timeframe_navigation.js',HTML);self.assertIn("document.addEventListener('DOMContentLoaded'",JS)
 def test_keyboard_focus_not_activation(self):
  section=JS[JS.index("strip.addEventListener('keydown'"):JS.index('new MutationObserver')];self.assertIn('target.focus({preventScroll:true})',section);self.assertNotIn('.click(',section);self.assertIn('e.altKey||e.ctrlKey||e.metaKey',section)
 def test_no_research_or_storage_writes(self):
  for forbidden in ['setTF(', 'S.', 'fetch(', 'localStorage', 'saveWorkspace(', 'checkAlerts(']:self.assertNotIn(forbidden,JS)
 def test_selected_mutation_guard(self):self.assertIn("if(key!==selected){selected=key;schedule(true)}",JS)
 def test_horizontal_instant_only(self):self.assertIn("strip.scrollBy({left:delta,behavior:'instant'})",JS);self.assertNotIn('scrollIntoView',JS)
 def test_overflow_and_edge_guards(self):
  self.assertIn('strip.scrollWidth>rail.clientWidth+1',JS);self.assertIn('strip.scrollLeft<=1',JS);self.assertIn('strip.scrollWidth-1',JS)
 def test_scoped_touch_targets(self):
  tail=CSS[CSS.index('/* v2.5.105:'):];self.assertIn('width:44px;height:44px',tail);self.assertIn('padding:4px',tail);self.assertIn('[data-overflow=true]',tail);self.assertIn('@media(max-width:650px)',tail)
