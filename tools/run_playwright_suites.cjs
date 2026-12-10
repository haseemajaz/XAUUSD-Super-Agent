/* One-command runner for the Playwright browser suites (v2.5.136 Step 5).
 *
 *   npm install            # installs the pinned playwright package
 *   npx playwright install chromium   # downloads Chromium (needs approval)
 *   npm run test:browser
 *
 * Environment:
 *   CHROMIUM_PATH  path to a Chromium/Chrome executable (default:
 *                  /usr/local/bin/chromium, matching the suites' default)
 *
 * What it runs:
 *   - browser_edition/tests/browser*.cjs + edge-browser.cjs (10 suites)
 *     against browser_edition/serve_browser.py on 127.0.0.1:8766, which
 *     the runner starts and stops itself. Each is spawned with
 *     positional args [browser_edition dir, evidence dir] — the suites'
 *     root/out contract; screenshots land in the shared evidence dir.
 *   - the desktop tests/browser_*.cjs (37 suites) with
 *     APP_ROOT / EVIDENCE_OUT set. Some historical suites take extra
 *     positional arguments (root, out, 'before'); those are reported as
 *     SKIPPED-ARGS rather than failed, with the reason printed.
 *
 * Exit code is non-zero if any executed suite fails or prerequisites are
 * missing. This runner was set up in v2.5.136 but NOT executed in the
 * build sandbox (Chromium download requires user approval).
 */
const { spawnSync, spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const WRAPPER = path.resolve(__dirname, '..');
const MAIN = fs.readdirSync(WRAPPER).find(d => d.startsWith('xauusd_super_agent_research_'));
const CHROMIUM = process.env.CHROMIUM_PATH || '/usr/local/bin/chromium';

function fail(msg) { console.error(`\nPREREQUISITE: ${msg}`); process.exit(2); }

let playwrightOk = true;
try { require.resolve('playwright', { paths: [WRAPPER] }); } catch { playwrightOk = false; }
if (!playwrightOk) fail('playwright is not installed — run `npm install` in this directory first.');
if (!fs.existsSync(CHROMIUM)) fail(`Chromium not found at ${CHROMIUM} — run \`npx playwright install chromium\` (downloads a browser) or set CHROMIUM_PATH.`);

function runSuite(file, env, args = []) {
  const r = spawnSync(process.execPath, [file, ...args], {
    env: { ...process.env, ...env }, encoding: 'utf8', timeout: 300000,
  });
  return r.status === 0;
}

async function main() {
  const results = [];
  // Browser edition: uniform contract (server on 8766).
  const server = spawn('python3', [path.join(WRAPPER, 'browser_edition', 'serve_browser.py'),
    '--port', '8766', '--no-browser'], { stdio: 'ignore' });
  await new Promise(r => setTimeout(r, 1500));
  try {
    const beDir = path.join(WRAPPER, 'browser_edition', 'tests');
    const beEvidence = fs.mkdtempSync(path.join(require('os').tmpdir(), 'xauusd-browser-evidence-'));
    for (const f of fs.readdirSync(beDir).filter(f => (f.startsWith('browser') || f === 'edge-browser.cjs') && f.endsWith('.cjs')).sort()) {
      const ok = runSuite(path.join(beDir, f), {}, [path.join(WRAPPER, 'browser_edition'), beEvidence]);
      results.push([`browser_edition/${f}`, ok ? 'PASS' : 'FAIL']);
    }
  } finally { server.kill(); }

  // Desktop suites: APP_ROOT/EVIDENCE_OUT contract; argv suites are skipped.
  const mainTests = path.join(WRAPPER, MAIN, 'tests');
  const evidence = fs.mkdtempSync(path.join(require('os').tmpdir(), 'xauusd-evidence-'));
  for (const f of fs.readdirSync(mainTests).filter(f => f.startsWith('browser_') && f.endsWith('.cjs')).sort()) {
    const src = fs.readFileSync(path.join(mainTests, f), 'utf8');
    if (/process\.argv\[2\]/.test(src)) { results.push([`desktop/${f}`, 'SKIPPED-ARGS (needs positional root/out args; see suite header)']); continue; }
    const ok = runSuite(path.join(mainTests, f), { APP_ROOT: path.join(WRAPPER, MAIN), EVIDENCE_OUT: evidence });
    results.push([`desktop/${f}`, ok ? 'PASS' : 'FAIL']);
  }

  let failures = 0;
  for (const [name, status] of results) { console.log(`${status.padEnd(8)} ${name}`); if (status === 'FAIL') failures++; }
  console.log(`\n${results.length} suites: ${results.filter(r => r[1] === 'PASS').length} passed, ${failures} failed, ${results.filter(r => r[1].startsWith('SKIPPED')).length} skipped (args).`);
  process.exit(failures ? 1 : 0);
}
main();
