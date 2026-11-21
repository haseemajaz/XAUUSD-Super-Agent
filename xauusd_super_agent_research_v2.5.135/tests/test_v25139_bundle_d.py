"""v2.5.139 Bundle D — finish the tail.

T6: exec harnesses compile production AST under the production
file's real path (coverage attribution), and the accidentally
committed `.coverage` binary is untracked + ignored.
T5: cross-test builders moved into tests/fixtures (origins
re-export, no assertion lost).
V5: static inline style= attributes migrated to utility classes,
capped by scan so they cannot creep back.
V3: tok()/color() fallbacks resolve per active theme.
"""
import ast
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
STATIC = ROOT / "static"
NODE = shutil.which("node")


class CoverageAttributionTests(unittest.TestCase):
    def test_compile_production_uses_real_filename(self):
        from scope_builder import compile_production
        tree = ast.parse((ROOT / "server.py").read_text())
        node = next(n for n in tree.body
                    if isinstance(n, ast.FunctionDef) and n.name == "_live_view")
        scope = {}
        exec(compile_production([node], ROOT / "server.py"), scope)
        fn_code = scope["_live_view"].__code__
        self.assertEqual(fn_code.co_filename, str(ROOT / "server.py"))
        self.assertEqual(fn_code.co_firstlineno, node.lineno)

    def test_no_pseudo_filenames_left_in_harnesses(self):
        import re
        site = re.compile(
            r"compile\(.*'(<[^']+>|fixture|fixture-api|"
            r"timed-endpoint-probe|simulation-http-probe)'.*'exec'")
        offenders = []
        for path in TESTS.glob("test_*.py"):
            if path.name == Path(__file__).name:
                continue  # this file documents the markers
            for lineno, line in enumerate(path.read_text().splitlines(), 1):
                if site.search(line):
                    offenders.append((path.name, lineno))
        self.assertEqual(offenders, [])

    def test_coverage_binary_not_tracked(self):
        repo = ROOT.parent
        out = subprocess.run(
            ["git", "-C", str(repo), "ls-files"],
            capture_output=True, text=True, check=True).stdout
        tracked = [ln for ln in out.splitlines() if ln.endswith(".coverage")]
        self.assertEqual(tracked, [])
        ignored = subprocess.run(
            ["git", "-C", str(repo), "check-ignore",
             "xauusd_super_agent_research_v2.5.135/.coverage"],
            capture_output=True, text=True)
        self.assertEqual(ignored.returncode, 0)


class ConsolidationTests(unittest.TestCase):
    def test_fixtures_expose_moved_builders(self):
        from fixtures import server_harness, signal_builders
        self.assertEqual(signal_builders.setup()["name"], "fixture")
        self.assertEqual(signal_builders.SPEC["volume_min"], 0.01)
        self.assertEqual(signal_builders.pattern().signal, "BUY")
        self.assertEqual(signal_builders.live_sample()["symbol"], "XAUUSDm")
        self.assertTrue(callable(server_harness.node_from))
        self.assertTrue(callable(server_harness.run_nodes))

    def test_origins_reexport_identical_objects(self):
        from fixtures import server_harness, signal_builders
        import test_risk_manager
        import test_v2517_startup_hotfix
        import test_v2524_web_resolution
        import test_v2527_live_publication
        self.assertIs(test_v2517_startup_hotfix.run_nodes, server_harness.run_nodes)
        self.assertIs(test_v2517_startup_hotfix.node_from, server_harness.node_from)
        self.assertIs(test_v2517_startup_hotfix.sample, signal_builders.pattern_sample)
        self.assertIs(test_v2524_web_resolution.setup, signal_builders.setup)
        self.assertIs(test_v2527_live_publication.sample, signal_builders.live_sample)
        self.assertIs(test_risk_manager.pattern, signal_builders.pattern)
        self.assertIs(test_risk_manager.SPEC, signal_builders.SPEC)


class InlineStyleCapTests(unittest.TestCase):
    CAPS = {"dashboard.html": 6, "backtest.html": 1, "radar.html": 0}

    def test_html_inline_style_caps(self):
        for name, cap in self.CAPS.items():
            count = (ROOT / name).read_text().count('style="')
            self.assertLessEqual(count, cap, f"{name}: {count} > {cap}")

    def test_dashboard_js_inline_style_cap(self):
        count = (STATIC / "dashboard_page.js").read_text().count('style="')
        self.assertLessEqual(count, 9)

    def test_remaining_inline_styles_are_dynamic_or_state(self):
        # dashboard.html's remaining inline styles are JS-toggled
        # visibility / JS-driven widths only.
        text = (ROOT / "dashboard.html").read_text()
        for needle in ('id="bt-prog-wrap" style="display:none',
                       'id="bt-data" hidden style="display:none"',
                       'id="cnfb" style="width:0%',
                       'id="bt-prog-fill" style="height:100%'):
            self.assertIn(needle, text)

    def test_utility_classes_defined(self):
        dash = (STATIC / "dashboard_page.css").read_text()
        for cls in (".u-panel-col", ".u-card", ".u-card-sm", ".u-muted",
                    ".u-tint-green", ".u-tint-red", ".u-note"):
            self.assertIn(cls, dash)
        bt = (STATIC / "backtest_page.css").read_text()
        for cls in (".u-sub", ".u-chart-240", ".u-mb20"):
            self.assertIn(cls, bt)
        radar = (STATIC / "radar_page.css").read_text()
        self.assertIn(".u-empty-pad", radar)


@unittest.skipUnless(NODE, "node not available")
class ThemeAwareFallbackTests(unittest.TestCase):
    def _run(self, script):
        proc = subprocess.run([NODE, "-e", script], capture_output=True,
                              text=True, cwd=ROOT, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout.strip().splitlines()[-1])

    def test_backtest_tok_fallback_follows_theme(self):
        out = self._run("""
const vm=require('vm'),fs=require('fs');
const src=fs.readFileSync('static/backtest_page.js','utf8');
const slice=src.slice(src.indexOf('const TOK_FALLBACKS'),src.indexOf('function tokRgba'));
const res={};
for(const theme of ['light','dark']){
  const sb={document:{documentElement:{dataset:{theme}}},getComputedStyle:()=>({getPropertyValue:()=>''})};
  vm.createContext(sb); vm.runInContext(slice+';this.__tok=tok;',sb);
  res[theme]=[sb.__tok('--green','#00e096'),sb.__tok('--line','#1c2a42')];
}
console.log(JSON.stringify(res));
""")
        self.assertEqual(out["light"], ["#196b43", "#cbd4df"])
        self.assertEqual(out["dark"], ["#8bd5aa", "#4a5667"])

    def test_dashboard_view_themed_fallback(self):
        view = (STATIC / "dashboard_view.js").read_text()
        self.assertIn("themedFallback", view)
        self.assertIn("dataset.theme==='dark'", view)
        bt = (STATIC / "backtest_page.js").read_text()
        self.assertIn("TOK_FALLBACKS", bt)
        self.assertIn("tokFallback(name,fallback)", bt)


if __name__ == "__main__":
    unittest.main()
