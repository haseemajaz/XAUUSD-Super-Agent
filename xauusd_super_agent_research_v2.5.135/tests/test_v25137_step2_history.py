"""v2.5.137 Step 2 — history clarity regressions.

The dashboard history panel must show the full denominator near the
headline, surface the backend sample_gate as a PRELIMINARY badge, and
list recent observations as an accessible expandable list with full
timestamps in stable producer order.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

JS_HARNESS = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const src=fs.readFileSync(process.argv[2],'utf8');
const start=src.indexOf('function btRenderRecentTrades(');
const end=src.indexOf('function btRenderEquity(');
assert(start>=0&&end>start,'renderer slice');
const els={};
const document={getElementById(id){if(!els[id])els[id]={textContent:'',innerHTML:'',hidden:false,style:{}};return els[id];}};
const esc=s=>String(s==null?'':s);
const calls=`
const d={win_rate:50,total_r:1,profit_factor:2,expectancy:.5,wins:1,losses:1,expired:1,pending:2,errors:1,total_trades:2,avg_win_r:2,avg_loss_r:-1,max_drawdown_r:1,sample_gate:{minimum_completed:30,completed:2,ready:false,label:'PRELIMINARY'}};
btRenderStats(d);
assert(els['bt-denominator'].textContent.includes('Of 6 stored setups'),'denominator total: '+els['bt-denominator'].textContent);
assert(els['bt-denominator'].textContent.includes('2 completed (33.3%)'),'completed share');
assert(els['bt-denominator'].textContent.includes('Win rate is over completed wins/losses only'),'denominator note');
assert(els['bt-sample-badge'].hidden===false&&els['bt-sample-badge'].textContent.startsWith('PRELIMINARY'),'badge visible');
const ready={...d,sample_gate:{minimum_completed:30,completed:40,ready:true,label:'OBSERVATIONAL'}};
btRenderStats(ready);
assert(els['bt-sample-badge'].hidden===true,'badge hidden when gate ready');
btRenderRecentTrades([{name:'Support-Flip',direction:'BUY',timeframe:'M5',grade:'B',outcome:'win',pnl_r:2,fired_at:'2026-11-18T10:00',exit_ts:'2026-11-18T10:30',entry:100,sl:99,tp:102,rr:2,method:'sampled_bid_ask'}]);
const html=els['bt-trades-list'].innerHTML;
assert(html.includes('<ol class="bt-trades">'),'expandable list');
assert(html.includes('<details>')&&html.includes('<summary>'),'details/summary');
assert(html.includes('Fired 2026-11-18T10:00')&&html.includes('Exit 2026-11-18T10:30'),'full timestamps');
`;
vm.runInNewContext(src.slice(start,end)+calls,{document,esc,console,assert,els});
console.log('step2 render ok');
"""


class HistoryClarityTests(unittest.TestCase):
    def test_markup_hooks_exist(self):
        html = (ROOT / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn('id="bt-denominator"', html)
        self.assertIn('id="bt-sample-badge"', html)

    def test_headline_numerals_tabular(self):
        css = (ROOT / "static" / "dashboard_page.css").read_text(encoding="utf-8")
        self.assertIn("font-variant-numeric:tabular-nums", css)

    def test_renderers_behaviour(self):
        with tempfile.NamedTemporaryFile(
            "w", suffix=".cjs", delete=False, encoding="utf-8"
        ) as fh:
            fh.write(JS_HARNESS)
            script = Path(fh.name)
        out = subprocess.run(
            ["node", str(script), str(ROOT / "static" / "dashboard_page.js")],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("step2 render ok", out.stdout)


if __name__ == "__main__":
    unittest.main()
