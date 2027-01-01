"""v2.5.150 Bundle B — GitHub Pages demo + Chart.js 4.6.3,
then v2.5.172 Bundle D — Chart.js 4.6.3 -> 4.6.4 vendored bump,
then v2.5.175 Bundle B — Chart.js 4.6.4 -> 4.6.5 vendored bump.

Audit §4: the Pages gate (xaus.com CORS) passed live, and the
Chart.js 4.4.1 -> 4.6.3 swap is low-but-real risk because there is
zero headless chart-render coverage (no canvas; Playwright suites
have never been executed). These guards pin what can be pinned
without a browser:

- the vendored file is byte-identical to the registry-verified
  npm chart.js@4.6.5 dist/chart.umd.js (size + SHA-256), with the
  provenance recorded in THIRD_PARTY_NOTICES.md / VENDOR.md;
- the UMD loads in Node and exposes the API surface the app uses
  (new Chart, destroy, update('none'), Chart.defaults, line/bar
  controllers auto-registered — no Chart.register call exists in
  the app, so UMD auto-registration is load-bearing);
- pages.yml stages exactly the serve_browser ASSETS set plus the
  Chart.js licence (allowlist, main-only, least-privilege
  permissions) — a naive deploy would 404 chart.umd.js, which
  deliberately does not live in browser_edition/;
- index.html carries a meta-CSP equal to serve_browser's header CSP
  minus frame-ancestors (ignored in meta; Pages cannot set headers),
  so the public demo keeps the local posture except framing;
- the root README links the live demo with the honest
  indicative/no-scanner-logic note.

Rendering deltas of the new Chart.js remain unverified until a
browser eyeball (Playwright or the public demo itself); the app's
chart-unavailable fallbacks are the mitigation. Repo-only files
(pages.yml, root README) do not ship in the slim zip, so those
classes skip cleanly from an extracted package.
"""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
CHART = ROOT / "static" / "vendor" / "chart.umd.js"
CHART_SHA256 = ("51c7d79f7ab6cd5d8e1303729f05fef01beaeabef1806b55b3fc545308"
                "cdf2b8")
CHART_SIZE = 232751
CHART_VERSION = "4.6.5"
NODE = shutil.which("node")

# Public surface of the 4.6.5 UMD, measured in Node at vendoring
# time; identical to 4.4.1 (prototype gained only private methods).
EXPECTED_OWN_KEYS = {
    "defaults", "instances", "overrides", "registry", "version",
    "getChart", "helpers", "_adapters", "Animation", "Animations",
    "animator", "controllers", "DatasetController", "Element",
    "elements", "Interaction", "layouts", "platforms", "Scale",
    "Ticks", "BarController", "BubbleController", "DoughnutController",
    "LineController", "PieController", "PolarAreaController",
    "RadarController", "ScatterController", "CategoryScale",
    "LinearScale", "LogarithmicScale", "RadialLinearScale",
    "TimeScale", "TimeSeriesScale", "ArcElement", "BarElement",
    "LineElement", "PointElement", "Colors", "Decimation", "Filler",
    "Legend", "SubTitle", "Title", "Tooltip", "BasePlatform",
    "BasicPlatform", "DomPlatform", "_detectPlatform", "Chart",
}
EXPECTED_DEFAULTS_KEYS = {
    "animation", "backgroundColor", "borderColor", "color", "datasets",
    "devicePixelRatio", "elements", "events", "font", "hover",
    "hoverBackgroundColor", "hoverBorderColor", "hoverColor",
    "indexAxis", "interaction", "maintainAspectRatio", "onHover",
    "onClick", "parsing", "plugins", "responsive", "scale", "scales",
    "showLine", "drawActiveElementsOnTop", "animations",
    "transitions", "layout",
}
EXPECTED_CONTROLLERS = {
    "bar", "bubble", "doughnut", "line", "pie", "polarArea", "radar",
    "scatter",
}


class TestChartJsProvenance(unittest.TestCase):
    def test_vendored_file_is_registry_verified_465(self):
        data = CHART.read_bytes()
        self.assertEqual(len(data), CHART_SIZE)
        self.assertEqual(hashlib.sha256(data).hexdigest(), CHART_SHA256)
        self.assertIn(f"Chart.js v{CHART_VERSION}".encode(), data[:200])

    def test_provenance_recorded_in_notices(self):
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(
            encoding="utf-8")
        self.assertIn(f"## Chart.js {CHART_VERSION}", notices)
        self.assertIn("chart.js@4.6.5", notices)
        self.assertIn("registry.npmjs.org/chart.js/-/chart.js-4.6.5.tgz",
                      notices)
        self.assertIn(CHART_SHA256, notices)
        self.assertIn("232,751", notices)
        self.assertNotIn("4.4.1", notices)

    @unittest.skipUnless((REPO / "browser_edition" / "VENDOR.md").is_file(),
                         "browser edition not beside desktop tree")
    def test_vendor_note_and_licence_match(self):
        vendor = (REPO / "browser_edition" / "VENDOR.md").read_text(
            encoding="utf-8")
        self.assertIn(f"Chart.js {CHART_VERSION}", vendor)
        self.assertIn(CHART_SHA256, vendor)
        licence = (REPO / "browser_edition" /
                   "CHARTJS_LICENSE.txt").read_text(encoding="utf-8")
        self.assertIn(f"Chart.js {CHART_VERSION}", licence)
        self.assertIn("2014-2024 Chart.js Contributors", licence)
        self.assertIn("Permission is hereby granted", licence)


@unittest.skipUnless(NODE, "Node required for Chart.js surface guard")
class TestChartJsNodeSurface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        js = """
const Chart = require(process.argv[1]);
const out = {
  version: Chart.version,
  ownKeys: Object.keys(Chart),
  defaultsKeys: Object.keys(Chart.defaults),
  controllers: Object.keys(Chart.controllers),
  registered: Object.keys(Chart.registry.controllers.items),
  proto: Object.getOwnPropertyNames(Chart.prototype),
  types: {
    register: typeof Chart.register,
    getChart: typeof Chart.getChart,
    LineController: typeof Chart.LineController,
    BarController: typeof Chart.BarController,
    defaultsColor: typeof Chart.defaults.color,
    defaultsFontSize: typeof Chart.defaults.font.size,
    defaultsFontFamily: typeof Chart.defaults.font.family,
  },
};
console.log(JSON.stringify(out));
"""
        result = subprocess.run([NODE, "-e", js, str(CHART)],
                                capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            raise AssertionError(
                f"Chart.js UMD failed to load in Node: {result.stderr}")
        cls.surface = json.loads(result.stdout)

    def test_version_and_public_surface(self):
        self.assertEqual(self.surface["version"], CHART_VERSION)
        self.assertEqual(set(self.surface["ownKeys"]), EXPECTED_OWN_KEYS)
        self.assertEqual(set(self.surface["defaultsKeys"]),
                         EXPECTED_DEFAULTS_KEYS)
        self.assertEqual(set(self.surface["controllers"]),
                         EXPECTED_CONTROLLERS)

    def test_app_surface_auto_registered(self):
        # app.js / backtest_page.js use new Chart (line + bar),
        # chart.destroy(), chart.update('none'), chart.chartArea and
        # Chart.defaults.* — with no Chart.register call anywhere, so
        # the UMD must auto-register the controllers it ships.
        self.assertTrue({"line", "bar"} <= set(self.surface["registered"]))
        self.assertTrue({"destroy", "update", "resize"} <=
                        set(self.surface["proto"]))
        self.assertEqual(self.surface["types"], {
            "register": "function",
            "getChart": "function",
            "LineController": "function",
            "BarController": "function",
            "defaultsColor": "string",
            "defaultsFontSize": "number",
            "defaultsFontFamily": "string",
        })


def _load_serve_browser():
    path = REPO / "browser_edition" / "serve_browser.py"
    spec = importlib.util.spec_from_file_location("serve_browser", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless((REPO / "README.md").is_file(),
                     "repo layout only (root README not in slim zip)")
class TestPagesStaging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = (REPO / ".github" / "workflows" /
                     "pages.yml").read_text(encoding="utf-8")
        cls.readme = (REPO / "README.md").read_text(encoding="utf-8")
        cls.index = (REPO / "browser_edition" /
                     "index.html").read_text(encoding="utf-8")
        cls.serve = _load_serve_browser()

    def test_staging_allowlist_is_exactly_assets_plus_licence(self):
        staged = re.findall(r"^\s+cp (\S+) _site/(\S+)$", self.pages,
                            flags=re.MULTILINE)
        sources = {src for src, _ in staged}
        dests = {dest for _, dest in staged}
        asset_files = {name for name, _ in self.serve.ASSETS.values()}
        self.assertEqual(dests, asset_files | {"CHARTJS_LICENSE.txt"})
        self.assertEqual(sources, {
            "browser_edition/index.html",
            "browser_edition/style.css",
            "browser_edition/app.js",
            "browser_edition/research_core.js",
            "browser_edition/CHARTJS_LICENSE.txt",
            "xauusd_super_agent_research_v2.5.135/static/vendor/"
            "chart.umd.js",
        })
        # Every staged source exists; chart staged at the path the
        # page references (relative chart.umd.js at the site root).
        for src in sources:
            self.assertTrue((REPO / src).is_file(), src)
        self.assertIn('src="chart.umd.js"', self.index)
        # No recursive/wildcard copy can widen the allowlist.
        self.assertNotIn("cp -r", self.pages)
        self.assertNotIn("cp -R", self.pages)
        self.assertNotIn("*", " ".join(sources))

    def test_main_only_least_privilege_deploy(self):
        self.assertIn("branches: [main]", self.pages)
        self.assertIn("if: github.ref == 'refs/heads/main'", self.pages)
        # Top-level read-only; write scopes only on the deploy job.
        head = self.pages.split("jobs:")[0]
        self.assertIn("permissions:\n  contents: read", head)
        self.assertNotIn("write", head)
        self.assertIn("pages: write", self.pages)
        self.assertIn("id-token: write", self.pages)
        self.assertIn("actions/upload-pages-artifact@", self.pages)
        self.assertIn("actions/deploy-pages@", self.pages)
        self.assertIn("path: _site", self.pages)
        # v2.5.156 Bundle A (audit M1): build and deploy are split
        # jobs — the upload step lives in the build job and the
        # deploy job contains no upload step, so re-running a
        # failed deploy cannot duplicate the github-pages
        # artifact (the poisoned-runs root cause). The deploy job
        # runs only after the build job, and only it deploys.
        jobs = self.pages.split("jobs:")[1]
        build = jobs.split("\n  deploy:")[0]
        deploy = jobs.split("\n  deploy:")[1]
        self.assertIn("\n  build:", jobs)
        self.assertIn("needs: build", deploy)
        self.assertIn("actions/upload-pages-artifact@", build)
        self.assertNotIn("upload-pages-artifact", deploy)
        self.assertIn("actions/deploy-pages@", deploy)
        self.assertNotIn("deploy-pages", build)
        # The staging allowlist lives in the build job (the job
        # that owns the artifact), not in the deploy job.
        self.assertIn("cp browser_edition/index.html _site/index.html",
                      build)
        self.assertNotIn("cp browser_edition/", deploy)

    def test_pages_workflow_is_valid_yaml(self):
        # PyYAML is not a runtime/dev dependency of this tree
        # (the venv has none), so the parse runs under the system
        # python3, which ships PyYAML on this VM and on the
        # ubuntu-latest CI image; skipped where no such
        # interpreter exists rather than silently passing a
        # hand-rolled parser. A malformed workflow would fail
        # the push before any job runs, so this pins parseability.
        script = ("import sys, yaml; yaml.safe_load(open(sys.argv[1]));"
                  " print('ok')")
        candidates = ["/usr/bin/python3", shutil.which("python3")]
        for candidate in candidates:
            if not candidate:
                continue
            result = subprocess.run(
                [candidate, "-c", script,
                 str(REPO / ".github" / "workflows" / "pages.yml")],
                capture_output=True, text=True, timeout=60)
            if result.returncode == 0:
                self.assertEqual(result.stdout.strip(), "ok")
                return
        self.skipTest("no PyYAML interpreter available to parse "
                      "pages.yml")

    def test_meta_csp_is_header_csp_minus_frame_ancestors(self):
        match = re.search(
            r'<meta http-equiv="Content-Security-Policy" '
            r'content="([^"]+)">', self.index)
        self.assertIsNotNone(match, "meta CSP missing from index.html")
        expected = self.serve.CSP.replace(
            "; frame-ancestors 'none'", "")
        self.assertEqual(match.group(1), expected)
        self.assertNotIn("frame-ancestors", match.group(1))
        # Meta CSP must precede the stylesheet/scripts it governs.
        self.assertLess(self.index.index("Content-Security-Policy"),
                        self.index.index('rel="stylesheet"'))

    def test_readme_live_demo_link_is_honest(self):
        self.assertIn("https://haseemajaz.github.io/XAUUSD-Super-Agent/",
                      self.readme)
        at = self.readme.index("haseemajaz.github.io")
        note = self.readme[at:at + 700].lower()
        self.assertIn("indicative", note)
        self.assertIn("no\nscanner logic", note.replace("\r", ""))


if __name__ == "__main__":
    unittest.main()
