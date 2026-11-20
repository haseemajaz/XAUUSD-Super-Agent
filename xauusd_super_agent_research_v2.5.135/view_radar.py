"""Console view of upcoming radar setups and the all-timeframe candle matrix."""
from pathlib import Path
import json


def load(path):
    path=Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


radar=load("data/latest_radar.json")
matrix=load("data/latest_candle_matrix.json")
print("="*82)
print("XAUUSD SUPER AGENT — UPCOMING TRADE RADAR")
print("="*82)
print(
    f"Candle consensus: {matrix.get('consensus_bias','WAIT')} "
    f"{float(matrix.get('consensus_score',0) or 0):+.1f} | "
    f"coverage {float(matrix.get('coverage_pct',0) or 0):.0f}% | "
    f"alignment {float(matrix.get('alignment_pct',0) or 0):.0f}%"
)
print("WATCHLIST ONLY — every setup still requires its trigger and all safety gates.\n")
rows=radar.get("candidates") or []
if not rows:
    print("No radar candidates yet. Start scanner.py and wait for a complete cycle.")
for index,row in enumerate(rows,1):
    blockers=row.get("blockers") or []
    print(
        f"{index:>2}. [{row.get('stage')}] {row.get('direction')} "
        f"{row.get('timeframe')} — {row.get('setup')} "
        f"({float(row.get('readiness',0)):.0f}% ready)"
    )
    print(
        f"    Trigger {row.get('trigger'):,.2f} | Invalidation "
        f"{row.get('invalidation'):,.2f} | T1 {row.get('target1'):,.2f} | "
        f"T2 {row.get('target2'):,.2f}"
    )
    print(f"    Window: {row.get('estimated_window')} | Candle: {row.get('candle_bias')}")
    if blockers:
        print("    BLOCKERS: "+"; ".join(blockers))
    print("    Why: "+"; ".join(row.get("reasons") or []))
    print()

print("ALL-TIMEFRAME CLOSED-CANDLE MATRIX")
for tf,row in (matrix.get("frames") or {}).items():
    patterns=", ".join(row.get("matched_patterns") or []) or "none"
    print(
        f"- {tf:<3} {row.get('bias','?'):<8} {float(row.get('score',0)):+6.1f} "
        f"| trend {row.get('trend')} | body {row.get('body_pct')}% "
        f"| upper/lower wick {row.get('upper_wick_pct')}%/{row.get('lower_wick_pct')}% "
        f"| patterns: {patterns}"
    )