"""Presentation contracts; native action/focus behavior covered by browser evidence."""
from pathlib import Path
import unittest
from html.parser import HTMLParser
ROOT=Path(__file__).resolve().parents[1]
class Buttons(HTMLParser):
 def __init__(self):super().__init__();self.buttons=[]
 def handle_starttag(self,tag,attrs):
  if tag=='button':self.buttons.append(dict(attrs))
class DrawingPalette(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.html=(ROOT/'xau_terminal.html').read_text();cls.css=(ROOT/'static/workspace_ui.css').read_text().split('/* v2.5.106:')[1];cls.js=(ROOT/'static/workspace_ui.js').read_text().split('/* v2.5.106 drawing palette')[1];p=Buttons();p.feed(cls.html);cls.buttons=p.buttons
 def test_single_original_drawing_set(self):self.assertEqual(len([b for b in self.buttons if 'data-tool' in b]),7)
 def test_original_tool_names(self):self.assertEqual([b['data-tool'] for b in self.buttons if 'data-tool' in b],['cursor','trend','hline','vline','rect','fib','measure'])
 def test_disclosure_relationship(self):
  b=next(b for b in self.buttons if b.get('id')=='drawingToggle');self.assertEqual(b['aria-controls'],'drawingTools');self.assertEqual(b['type'],'button');self.assertEqual(b['aria-expanded'],'true')
 def test_nine_visible_labels(self):self.assertEqual(self.html.count('class="drawing-label"'),9)
 def test_original_undo_once(self):self.assertEqual(len([b for b in self.buttons if b.get('onclick')=='deleteLastDrawing()']),1)
 def test_original_clear_once(self):self.assertEqual(len([b for b in self.buttons if b.get('onclick')=='clearDrawings()']),1)
 def test_danger_accessible_names(self):
  b={b.get('onclick'):b for b in self.buttons};self.assertEqual(b['clearDrawings()']['aria-label'],'Clear drawings');self.assertEqual(b['deleteLastDrawing()']['aria-label'],'Delete last drawing')
 def test_desktop_wrapper_has_no_grid_box(self):self.assertIn('.drawing-palette{display:contents}',self.css)
 def test_mobile_scope(self):self.assertIn('@media(max-width:650px)',self.css);self.assertIn("matchMedia('(max-width:650px)')",self.js)
 def test_fallback_not_hidden(self):self.assertIn('[data-enhanced=true][data-expanded=false] .leftbar{display:none}',self.css);self.assertIn("palette.dataset.enhanced='true'",self.js)
 def test_state_mirror_does_not_rewrite_unmodified_text(self):self.assertIn('if(current.textContent!==text)current.textContent=text',self.js)
 def test_no_research_or_storage_writes(self):
  for text in ['setTool(', 'setTF(', 'S.', 'fetch(', 'localStorage', 'saveWorkspace(', 'checkAlerts(', 'innerHTML']:
   self.assertNotIn(text,self.js)
 def test_native_actions_not_rebound(self):self.assertNotIn('deleteLastDrawing(',self.js);self.assertNotIn('clearDrawings(',self.js)
 def test_focus_only_keyboard(self):self.assertIn('.focus({preventScroll:true})',self.js);self.assertNotIn('.click(',self.js)
 def test_modified_shortcuts_not_intercepted(self):self.assertIn('e.altKey||e.ctrlKey||e.metaKey||e.shiftKey',self.js)
 def test_touch_and_visible_focus(self):self.assertIn('min-height:48px',self.css);self.assertIn(':focus-visible{outline:2px solid var(--blue)',self.css)
 def test_no_animation_required(self):self.assertNotIn('transition:',self.css);self.assertNotIn('animation:',self.css)
 def test_no_new_script_request(self):self.assertNotIn('drawing_palette.js',self.html)
if __name__=='__main__':unittest.main()
