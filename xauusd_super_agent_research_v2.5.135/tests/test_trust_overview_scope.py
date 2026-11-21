"""Guard explicit scope and safe connection guidance (static checks only)."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class TrustOverviewScopeTests(unittest.TestCase):
    def test_web_scanner_does_not_reference_standalone_news_gate(self):
        # If a future revision adds the gate, review the permanent warning and tests.
        tree = ast.parse((ROOT / 'server.py').read_text(encoding='utf-8'))
        imports = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
        imports += [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        self.assertNotIn('news_gate', imports)
        self.assertFalse(any(isinstance(n, ast.Name) and n.id == 'NewsGate' for n in ast.walk(tree)))

    def test_calendar_warning_is_permanent_and_scoped(self):
        page = (ROOT / 'dashboard.html').read_text(encoding='utf-8')
        self.assertIn('Economic calendar: not checked by this dashboard', page)
        self.assertIn('does not apply the standalone scanner’s news gate', page)
        self.assertIn('Check news independently.', page)

    def test_connection_diagnostic_does_not_ask_to_enable_execution(self):
        server = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertNotIn('Expert Advisors>Allow algorithmic trading', server)
        self.assertIn('Do not enable algorithmic trading for this research dashboard.', server)

if __name__ == '__main__':
    unittest.main()
