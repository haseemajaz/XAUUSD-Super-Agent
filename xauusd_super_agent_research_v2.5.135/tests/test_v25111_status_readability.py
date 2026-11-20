from pathlib import Path
import unittest,re
ROOT=Path(__file__).resolve().parents[1]
class StatusReadabilityContracts(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.html=((ROOT/'dashboard.html').read_text()+(ROOT/'static/dashboard_page.css').read_text()+(ROOT/'static/dashboard_page.js').read_text());cls.css=(ROOT/'static/status_readability.css').read_text();cls.panel=cls.html.split('<section class="ops-console"')[1].split('</section>')[0]
 def test_local_asset(self):
  self.assertIn('/static/status_readability.css',self.html)
  for n in ['radar.html','backtest.html','xau_terminal.html']:self.assertNotIn('status_readability.css',(ROOT/n).read_text())
 def test_named_region(self):self.assertIn('aria-labelledby="ops-heading"',self.panel)
 def test_heading(self):self.assertIn('<h3 class="ops-title" id="ops-heading">Feed &amp; scanner</h3>',self.panel)
 def test_no_stale_version(self):self.assertIn('>Shadow only</span>',self.panel);self.assertNotIn('v2.0.1',self.panel)
 def test_definition_list(self):self.assertIn('<dl class="ops-grid">',self.panel);self.assertEqual(self.panel.count('<dt '),4);self.assertEqual(self.panel.count('<dd '),4)
 def test_health_label(self):self.assertIn('>Feed health</dt>',self.panel)
 def test_age_label(self):self.assertIn('>Scan age</dt>',self.panel)
 def test_timeframes_label(self):self.assertIn('>Ready timeframes</dt>',self.panel)
 def test_duration_label(self):self.assertIn('>Scan duration</dt>',self.panel)
 def test_ids_retained(self):
  for x in ['ops-health','ops-age','ops-tf','ops-cycle','ops-note']:self.assertEqual(self.html.count('id="'+x+'"'),1)
 def test_execution_limit(self):self.assertIn('Feed health is not setup approval. Execution disabled.',self.panel)
 def test_all_values_visible(self):
  self.assertNotIn('hidden',self.panel);self.assertNotIn('display:none',self.css);self.assertNotIn('height:',self.css.split('#right .ops-console')[1].split('}')[0])
 def test_readable_typography(self):self.assertIn('14px/1.5',self.css);self.assertIn('16px/1.5',self.css)
 def test_wrapping(self):self.assertIn('repeat(2,minmax(0,1fr))',self.css);self.assertIn('overflow-wrap:anywhere',self.css)
 def test_no_content_generated_by_css(self):self.assertNotRegex(self.css,r'(?:^|[;{])\s*content\s*:')
 def test_native_health_colors_retained(self):self.assertNotIn('!important',self.css.split('#right .ops-v')[1].split('}')[0]);self.assertIn('h.style.color=color',self.html)
