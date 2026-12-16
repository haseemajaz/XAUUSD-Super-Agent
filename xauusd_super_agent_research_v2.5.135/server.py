"""
server.py — XAUUSD Pattern Scanner Web Server
Run: python server.py  →  open http://localhost:5000
"""

import threading
import time
import json
import sys
import traceback
import logging
import os
import atexit
from pathlib import Path
from datetime import datetime, timezone
from flask import Flask, jsonify, Response, request, g
from app_paths import (
    PROJECT_ROOT, atomic_write_json, data_path, database_error_in_chain,
    print_database_recovery_guidance,
)
from http_safety import remote_write_allowed, same_origin, allowed_request_host
from build_info import VERSION, provenance
from backtest_artifact import validate_backtest_results, load_backtest_results
from operational_log import warn_rate_limited
from runtime_identity import require_same_account, require_fresh_tick
from runtime_lease import RuntimeLease
from cycle_heartbeat import start_cycle_heartbeat
from runtime_workers import RuntimeWorkers

log = logging.getLogger("xauusd.server")

runtime_workers = None
runtime_start_lock = threading.Lock()


app_stop_event = threading.Event()

try:
    from flask_cors import CORS
    CORS_AVAILABLE = True
except ImportError:
    CORS_AVAILABLE = False

try:
    from mt5_feed import MT5Feed
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False
from patterns import scan_all
from session_context import collect_session_context
from alligator_context import collect_alligator_context

try:
    BacktestCancelled = RuntimeError
    from backtest import (
        BacktestCancelled, run_backtest, detect_regime, confluence_score,  # noqa: F401, F811 (availability import; names are the API surface)
        RESULTS_FILE,
    )
    BACKTEST_AVAILABLE = True
except ImportError:
    BACKTEST_AVAILABLE = False

from signal_lifecycle import evaluate_signal
from opportunity_radar import build_opportunity_radar, state_change_events
from candle_matrix import build_candle_matrix, candle_gate, save_candle_matrix
from trade_radar import scan_trade_radar, save_radar
from fib_fvg_analysis import build_fib_fvg_analysis, save_fib_fvg
from fib_fvg_tracker import update_zone_tracker, recover_zone_tracker
from audit_log import AuditLogger
from fib_fvg_research import build_fib_fvg_research, save_fib_fvg_research
from smc_price_action import build_smc_price_action, save_smc_price_action
from ma_rsi_analysis import build_ma_rsi_analysis, save_ma_rsi
from analysis_export import (
    build_export_snapshot,
    save_export_snapshot,
    export_latest_to_desktop,
)
from gold_intelligence import (
    build_gold_intelligence,
    load_gold_context,
    save_gold_intelligence,
)

try:
    from database import (
        init_db, save_setup, save_all_signal,
        resolve_pending_via_ticks, save_tick,
        get_backtest_analytics, get_db_stats,
        export_to_json, auto_export_json, clear_research_data,
        bind_research_profile, require_research_binding, suspend_research_binding,
        begin_cycle, commit_cycle, heartbeat_cycle, recover_cycles,
        recent_cycles_with_total, recent_cycles_with_summary,
        journal_trends,
        JOURNAL_STATES, JOURNAL_WINDOWS,
        DEFAULT_CYCLE_LEASE_SECONDS,
        SCHEMA_VERSION as DB_SCHEMA_VERSION  # noqa: F401 -- read via globals().get() in the status payload
    )
    DB_IMPORTED = True
    DB_AVAILABLE = False  # Enabled only after runtime ownership is acquired.
except Exception as _db_err:
    DB_IMPORTED = False
    DB_AVAILABLE = False
    log.warning(f"[DB] Warning: {_db_err}")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

# Cross-origin access is disabled unless the operator explicitly provides an
# allow-list. Same-origin dashboard requests do not require CORS.
_cors_origins = {
    value.strip().rstrip("/")
    for value in os.environ.get("XAUUSD_CORS_ORIGINS", "").split(",")
    if value.strip()
}
if CORS_AVAILABLE and _cors_origins:
    CORS(app, origins=sorted(_cors_origins), methods=["GET", "POST", "OPTIONS"])

# ── Live scanner state ────────────────────────────────────────
state = {
    "price": 0.0, "bid": 0.0, "ask": 0.0, "spread": 0.0,
    "change": 0.0, "change_pct": 0.0, "change_baseline_known": False,
    "timestamp": "", "account": {}, "signals": [], "research_context": [], "alligator_context": [],
    "candles": {}, "scan_count": 0,
    "last_scan_epoch": 0.0, "last_quote_epoch": 0.0, "symbol": "", "scan_duration_ms": 0,
    "timeframes_ready": 0,
    "opportunities": [], "opportunity_events": [],
    "radar": {}, "candle_matrix": {}, "fib_fvg": {},
    "fib_fvg_events": [], "fib_fvg_research": {},
    "smc_price_action": {}, "ma_rsi": {},
    "gold_intelligence": {}, "ai_export_snapshot": {},
    "connected": False, "error": "", "diag": {},
}
state_lock = threading.Lock()
chart_store = {}
chart_store_lock = threading.Lock()



def _live_view(*, include_charts=False, include_ai=False):
    from live_publication import safe_live_view
    with state_lock:
        stopping=globals().get('app_stop_event')
        source={**state,'connected':False,'error':'Scanner shutdown requested'} if stopping and stopping.is_set() else state
        view=safe_live_view(source,scan_interval=SCAN_INTERVAL,include_ai=include_ai)
        if include_charts:
            import copy
            with chart_store_lock:
                charts=copy.deepcopy(chart_store) if view['ready'] else {}
            return view,charts
    return view


def _publish_live_cycle(published, charts):
    """Prepare/validate before touching either store; fixed state->chart lock order."""
    import copy
    import json
    import uuid
    import math
    from datetime import datetime, timezone
    from live_publication import safe_live_view
    stopping=globals().get('app_stop_event')
    if stopping and stopping.is_set():raise ValueError('Scanner shutdown requested')
    prepared=copy.deepcopy(published);prepared_charts=copy.deepcopy(charts)
    if not isinstance(prepared,dict) or 'opportunities' not in prepared:
        raise ValueError('Cannot publish cycle without an opportunity list')
    prepared['publication_id']=uuid.uuid4().hex
    prepared['scan_count']=1
    if not safe_live_view(prepared,scan_interval=SCAN_INTERVAL,include_ai=True)['ready']:
        raise ValueError('Cannot publish invalid or stale live cycle')
    # Dashboard and terminal charts are one publication, not independent feeds.
    # Validate both before the lock, then require the dashboard bars to be the
    # exact recent suffix of the corresponding terminal bars.
    dashboard_charts=prepared.get('candles')
    if not isinstance(prepared_charts,dict) or not prepared_charts or not isinstance(dashboard_charts,dict) or set(dashboard_charts)!=set(prepared_charts):
        raise ValueError('Dashboard and terminal chart timeframes must match and be nonempty')
    def checked_rows(tf,rows):
        if not isinstance(tf,str) or not tf.strip() or tf!=tf.strip() or not isinstance(rows,list) or not rows:
            raise ValueError('Chart timeframe and rows must be nonempty')
        result=[];prior=None
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get('t'),str):raise ValueError('Chart row and timestamp are required')
            try:stamp=datetime.fromisoformat(row['t'])
            except (ValueError,TypeError,OverflowError) as exc:raise ValueError('Chart time must be a valid aware timestamp') from exc
            if stamp.utcoffset() is None:raise ValueError('Chart time must be aware')
            try:stamp=stamp.astimezone(timezone.utc)
            except (ValueError,OverflowError) as exc:raise ValueError('Chart time exceeds supported range') from exc
            if prior is not None and stamp<=prior:raise ValueError('Chart time must be unique and increasing')
            prior=stamp
            keys=('o','h','l','c','v')
            if any(k not in row or isinstance(row[k],bool) or not isinstance(row[k],(int,float)) for k in keys):
                raise ValueError('Chart values must be numeric, not booleans or strings')
            try:o,h,l,c,v=(float(row[k]) for k in keys)
            except (ValueError,TypeError,OverflowError) as exc:raise ValueError('Chart values exceed supported numeric range') from exc
            if not all(math.isfinite(n) for n in (o,h,l,c,v)) or min(o,h,l,c)<=0 or v<0 or not l<=min(o,c)<=max(o,c)<=h:
                raise ValueError('Invalid chart geometry or volume')
            # Compare source timestamps and numeric values without rounding or
            # float coercion, which can collapse distinct instants or integers.
            result.append((stamp,row['t'],*(row[k] for k in keys)))
        return result
    for tf,rows in prepared_charts.items():
        terminal=checked_rows(tf,rows);dashboard=checked_rows(tf,dashboard_charts[tf])
        if len(dashboard)>len(terminal) or dashboard!=terminal[-len(dashboard):]:
            raise ValueError('Dashboard chart must match the terminal chart recent suffix')
    json.dumps(prepared_charts,allow_nan=False)
    with state_lock,chart_store_lock:
        if stopping and stopping.is_set():raise ValueError('Scanner shutdown requested')
        if not safe_live_view(prepared,scan_interval=SCAN_INTERVAL,include_ai=True)['ready']:
            raise ValueError('Live cycle became stale while waiting for publication locks')
        prepared['scan_count']=int(state.get('scan_count') or 0)+1
        state.update(prepared)
        chart_store.clear();chart_store.update(prepared_charts)

def _invalidate_live_state(message):
    """Do not present cached research packets as live after a failed cycle."""
    if globals().get("DB_AVAILABLE") and globals().get("suspend_research_binding"):
        suspend_research_binding()
    with state_lock,chart_store_lock:
        state['error']=str(message)[:120]
        state['connected']=False;state['ready']=False;state['timeframes_ready']=0
        for key in ('price','bid','ask','spread','change','change_pct','last_quote_epoch'):
            state[key]=0.
        state['change_baseline_known']=False
        state['h1_bias_context']={'status':'UNAVAILABLE','direction':None,'decision_time_utc':None,'reason':'Research cycle unavailable'}
        state['account']={};state['account_identity_sha256']=None;state['symbol']='';state['timestamp']=''
        for key in ('signals','research_context','alligator_context','opportunities','opportunity_events','fib_fvg_events'):
            state[key]=[]
        for key in ('candles','radar','candle_matrix','fib_fvg','fib_fvg_research',
                    'smc_price_action','ma_rsi','gold_intelligence','ai_export_snapshot'):
            state[key]={}
        chart_store.clear()

# ── Backtest state ────────────────────────────────────────────
bt_state = {
    "running":  False,
    "progress": 0,        # 0-100
    "step":     "idle",   # idle / loading / scanning / analyzing / done / error
    "message":  "Not started",
    "error":    "",
    "results":  None,
}
bt_lock = threading.Lock()
bt_cancel_event = threading.Event()

TIMEFRAMES    = ["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1"]
SCAN_INTERVAL = 8


# ── HTTP safety and response headers ─────────────────────────
@app.before_request
def protect_request_host():
    """Reject untrusted Host authorities before serving pages or API data."""
    if allowed_request_host(request.host, os.environ.get("XAUUSD_ALLOWED_HOSTS", "")):
        return None
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Request host is not allowed"}), 403
    # Static text only: never echo the untrusted Host header into HTML.
    return Response(HOST_BLOCKED_PAGE, status=403, content_type="text/html; charset=utf-8")


HOST_BLOCKED_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark"><title>Dashboard address not allowed</title>
<style>
:root{color-scheme:light dark;--bg:#f7f6f2;--panel:#fff;--text:#202822;--muted:#506158;--line:#ccd8ce;--accent:#204d36}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.55 system-ui,sans-serif}
main{width:min(100% - 40px,640px);margin:clamp(48px,12vh,120px) auto;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:clamp(24px,5vw,40px)}
.tag{font-size:14px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--accent)}h1{font-size:clamp(26px,5vw,36px);line-height:1.15;margin:12px 0 18px}p{margin:0 0 16px}.detail{border-top:1px solid var(--line);padding-top:16px;color:var(--muted)}code{font-size:.9em;overflow-wrap:anywhere}a{color:var(--accent)}a:focus-visible{outline:3px solid #2783de;outline-offset:3px}
@media(prefers-color-scheme:dark){:root{--bg:#191919;--panel:#202520;--text:#f4f7f4;--muted:#bfcac0;--line:#49564b;--accent:#a9d9b7}}
</style></head><body><main><div class="tag">XAUUSD · local access</div>
<h1>Dashboard address not allowed</h1>
<p>For a local installation, open <a href="http://127.0.0.1:5000/">127.0.0.1:5000</a> on the computer running the app.</p>
<p class="detail">Using an intentional custom address? Stop the app and review <code>HOST_ACCESS_SECURITY_REPORT.md</code> before configuring access. A permitted address is not authentication.</p>
</main></body></html>"""


@app.before_request
def reserve_runtime_request():
    if runtime_workers is not None:
        try:
            runtime_workers.enter_request()
        except RuntimeError as exc:
            return jsonify({"ready": False, "error": str(exc)}), 503
        g.runtime_reserved = True


@app.teardown_request
def release_runtime_request(_error):
    if getattr(g, "runtime_reserved", False):
        g.runtime_reserved = False
        runtime_workers.leave_request()


@app.before_request
def protect_mutating_routes():
    """Block drive-by browser writes and require a token for remote writes."""
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return None
    if not same_origin(request.host, request.headers.get("Origin"), scheme=request.scheme):
        return jsonify({"ok": False, "error": "Cross-origin write blocked"}), 403
    configured = os.environ.get("XAUUSD_API_TOKEN", "")
    supplied = request.headers.get("X-XAUUSD-Token", "")
    if not remote_write_allowed(request.remote_addr, configured, supplied, host=request.host):
        return jsonify({
            "ok": False,
            "error": "Remote writes require a valid X-XAUUSD-Token",
        }), 403
    return None


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({
        "ok": False,
        "error": "Request body exceeds the 64 KiB API limit",
    }), 413


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=(), payment=()"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "connect-src 'self'; "
        "font-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'self'"
    )
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.path.startswith("/static/"):
        # v2.5.137: static assets are versioned by release, not by URL, so
        # cache briefly and revalidate — never immutable. CSP unchanged.
        response.headers["Cache-Control"] = "public, max-age=300, must-revalidate"
    return response


# ── Pages ─────────────────────────────────────────────────────
@app.route("/")
def index():
    try:
        with (PROJECT_ROOT / "dashboard.html").open("r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return "<h2>dashboard.html not found in this folder</h2>", 404

@app.route("/backtest")
def backtest_page():
    try:
        with (PROJECT_ROOT / "backtest.html").open("r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return "<h2>backtest.html not found</h2>", 404


@app.route("/radar")
def radar_page():
    try:
        with (PROJECT_ROOT / "radar.html").open("r", encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return "<h2>radar.html not found</h2>", 404


@app.route("/terminal")
def terminal_page():
    """Integrated XAUUSD-only professional charting workspace."""
    try:
        with (PROJECT_ROOT / "xau_terminal.html").open("r", encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return "<h2>xau_terminal.html not found</h2>", 404


# ── Live scanner API ─────────────────────────────────────────
@app.route("/api/state")
def api_state():
    return jsonify(_live_view())


@app.route("/api/chart/<timeframe>")
def api_chart(timeframe):
    """Return validated closed MT5 candles without inflating /api/state."""
    timeframe = str(timeframe).upper()
    if timeframe not in TIMEFRAMES:
        return jsonify({"error": "Unsupported timeframe", "candles": []}), 400
    try:
        bars = max(25, min(500, int(request.args.get("bars", 500))))
    except (TypeError, ValueError):
        return jsonify({"error": "bars must be an integer", "candles": []}), 400
    view,charts=_live_view(include_charts=True)
    candles=charts.get(timeframe) or []
    return jsonify({
        "symbol": view.get("symbol") or "",
        "ready":view["ready"],"stale":view["stale"],"publication":view["publication"],
        "error":view.get("error", ""),
        "timeframe": timeframe,
        "closed_only": True,
        "bars": min(bars, len(candles)),
        "candles": candles[-bars:],
    })


@app.route("/api/terminal/snapshot")
def api_terminal_snapshot():
    """Compact quote and research packet for XAUUSD Studio."""
    view=_live_view()
    radar = view.get("radar") or {}
    ma_rsi = view.get("ma_rsi") or {}
    smc = view.get("smc_price_action") or {}
    fib = view.get("fib_fvg") or {}
    snapshot = {
        "price": view.get("price", 0),
        "bid": view.get("bid", 0),
        "ask": view.get("ask", 0),
        "spread": view.get("spread", 0),
        "timestamp": view.get("timestamp", ""),
        "connected": view.get("connected", False),
        "scan_count": view.get("scan_count", 0),
        "last_scan_epoch": view.get("last_scan_epoch", 0),
        "timeframes_ready": view.get("timeframes_ready", 0),
        # Keep the three-second quote packet small. Full research maps
        # remain available through their dedicated API endpoints.
        "radar": {
            "market_bias": radar.get("market_bias"),
            "candidates": list(radar.get("candidates") or [])[:6],
        },
        "ma_rsi_summary": ma_rsi.get("summary") or {},
        "ma_rsi_mtf": ma_rsi.get("mtf_momentum") or {},
        "smc_summary": smc.get("summary") or {},
        "smc_mtf": smc.get("mtf_structure") or {},
        "fib_summary": fib.get("summary") or {},
        "execution_enabled": False,
    }
    snapshot.update(ready=view["ready"],stale=view["stale"],publication=view["publication"],live_status=view["live_status"],symbol=view["symbol"],account_identity_sha256=view["account_identity_sha256"],last_quote_epoch=view["last_quote_epoch"],error=view.get("error",""))
    return jsonify(snapshot)

@app.route("/api/opportunities")
def api_opportunities():
    """Current developing scenarios and state-change events."""
    view=_live_view()
    return jsonify({'opportunities':view['opportunities'],'events':view['opportunity_events'],
        'opportunities_available':view.get('opportunities_available',False),
        'timestamp':view.get('timestamp',''),'ready':view['ready'],'stale':view['stale'],
        'publication':view['publication'],'execution_enabled':False})

@app.route("/api/opportunities/summary")
def api_opportunities_summary():
    """Compact decision-quality counts for monitoring and integrations."""
    view=_live_view()
    items=view['opportunities'];events=view['opportunity_events'];timestamp=view.get('timestamp','')
    available = view['ready'] and view.get('opportunities_available', True) is True and all(isinstance(item,dict) for item in items) and all(isinstance(event,dict) for event in events)
    if view['ready'] and not available:
        return jsonify({'total':None,'ready':True,'stale':False,'available':False,
                        'by_state':{},'by_readiness':{},'high_priority_events':None,
                        'timestamp':timestamp,'execution_enabled':False})
    states, readiness = {}, {}
    for item in items:
        state = item.get('state')
        state = state if isinstance(state,str) and state else 'UNKNOWN'
        states[state] = states.get(state,0) + 1
        context = item.get('readiness')
        label = context.get('status') if isinstance(context,dict) else None
        label = label if isinstance(label,str) and label else 'UNKNOWN'
        readiness[label] = readiness.get(label,0) + 1
    return jsonify({
        "total": len(items),"ready":view["ready"],"stale":view["stale"],"available":available,
        "by_state": states,
        "by_readiness": readiness,
        "high_priority_events": sum(1 for event in events if event.get("priority") == "HIGH"),
        "timestamp": timestamp,
        "execution_enabled": False,
    })


@app.route("/api/opportunities/export.csv")
def api_opportunities_export():
    """Export the current research snapshot; no execution fields are emitted."""
    view=_live_view()
    if not view['ready']:
        return jsonify({'ready':False,'error':view['error']}),503
    from opportunity_csv import InvalidOpportunityExport, opportunity_csv
    try:
        if view.get('opportunities_available', True) is not True:
            raise InvalidOpportunityExport('Scenario list unavailable')
        content=opportunity_csv(view.get('opportunities'))
    except InvalidOpportunityExport:
        return jsonify({'ready':False,'error':'Snapshot contains unavailable or invalid export fields. No CSV was produced.'}),422
    return Response(
        content,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=xauusd_opportunities.csv",
                 "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


def _json_packet(path, empty):
    """Live endpoints must not fall back to partially saved or prior-session files."""
    import copy
    keys={
        'latest_radar.json':'radar', 'latest_candle_matrix.json':'candle_matrix',
        'latest_fib_fvg.json':'fib_fvg', 'latest_fib_fvg_events.json':'fib_fvg_events',
        'latest_fib_fvg_research.json':'fib_fvg_research',
        'latest_smc_price_action.json':'smc_price_action',
        'latest_ma_rsi.json':'ma_rsi', 'latest_gold_intelligence.json':'gold_intelligence',
        'latest_ai_export_source.json':'ai_export_snapshot'}
    key=keys.get(Path(path).name)
    if key is None:
        return jsonify({**empty,'ready':False,'error':'Unknown live packet'}),404
    try:
        view=_live_view(include_ai=True)
        if not view['ready']:
            return jsonify({**empty,'ready':False,'message':view['error']}),503
        identity=view['account_identity_sha256'];symbol=view['symbol']
        packet=copy.deepcopy(view.get(key));publication=view['publication']
        if key=='fib_fvg_events':
            if not isinstance(packet,list):
                raise ValueError('Live event packet must be an array')
            packet={'events':packet,'event_count':len(packet)}
        if not isinstance(packet,dict) or not packet:
            return jsonify({**empty,'ready':False,'message':'No packet produced by the completed scanner cycle'}),503
        if key=='ai_export_snapshot' and (packet.get('symbol')!=symbol or (packet.get('source') or {}).get('account_identity_sha256')!=identity):
            raise ValueError('AI snapshot identity does not match the completed scanner cycle')
        result={**packet,'ready':packet.get('ready',True),'publication':publication}
        # Refuse non-finite cached values instead of Flask's permissive NaN JSON.
        json.dumps(result,allow_nan=False)
        return jsonify(result)
    except (ValueError, TypeError, OverflowError) as exc:
        return jsonify({**empty,'ready':False,'error':str(exc)}),503



@app.route("/api/radar")
def api_radar():
    return _json_packet("data/latest_radar.json", {"candidates": []})


@app.route("/api/candle-matrix")
def api_candle_matrix():
    return _json_packet("data/latest_candle_matrix.json", {"frames": {}})


@app.route("/api/fib-fvg")
def api_fib_fvg():
    return _json_packet("data/latest_fib_fvg.json", {"timeframes": {}})


@app.route("/api/fib-fvg/events")
def api_fib_fvg_events():
    return _json_packet("data/latest_fib_fvg_events.json", {"events": []})


@app.route("/api/fib-fvg/research")
def api_fib_fvg_research():
    return _json_packet("data/latest_fib_fvg_research.json", {"timeframes": {}})


@app.route("/api/smc-price-action")
def api_smc_price_action():
    return _json_packet("data/latest_smc_price_action.json", {"timeframes": {}})


@app.route("/api/ma-rsi")
def api_ma_rsi():
    return _json_packet("data/latest_ma_rsi.json", {"timeframes": {}})


@app.route("/api/gold-intelligence")
def api_gold_intelligence():
    return _json_packet("data/latest_gold_intelligence.json", {})


@app.route("/api/export-ai-analysis", methods=["POST", "OPTIONS"])
def api_export_ai_analysis():
    if request.method == "OPTIONS":
        return jsonify({"ok": True})
    completed = _json_packet("data/latest_ai_export_source.json", {})
    if isinstance(completed, tuple):
        return completed
    try:
        path = export_latest_to_desktop(snapshot=completed.get_json())
        return jsonify({"ok": True, "path": str(path), "filename": path.name})
    except (OSError, ValueError, TypeError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500

@app.route("/api/ping")
def ping():
    return jsonify({"ok": True, "time": datetime.now().isoformat(),
                    "mt5": MT5_AVAILABLE, "backtest": BACKTEST_AVAILABLE})

@app.route("/api/system/status")
def api_system_status():
    """Compact operational status for the research dashboard.

    This endpoint intentionally reports controls and data health only. It does
    not approve trades or imply that the strategy has a live edge.
    """
    snapshot=_live_view()
    with bt_lock:
        backtest_running=bool(bt_state.get('running'))
    # v2.5.151 Bundle B: the web app's own webhook configuration
    # for the dashboard status block, on this existing route (no
    # new route; the count stays 35). Env-only self-report, host
    # only — never the URL. A standalone scanner's
    # --webhook-url/--webhook-events flags are separate and are
    # not shown; the dashboard labels that scope.
    # v2.5.152 Bundle B: recorded outcome counts ride along under
    # webhook.outcomes. Their scope is BOTH processes (scanner
    # and web append to the one history file), unlike the
    # configuration fields, which are the web process's
    # environment only — both scopes are labelled in the payload
    # (webhook.scope / webhook.outcomes.scope) and in the panel
    # wording. The outcome read is cached (device+inode+mtime+size,
    # short TTL) against dashboard polling and failure-isolated: each
    # half falls back independently, so history can never 500
    # this route or hide the configuration, or vice versa.
    try:
        from webhook_alerts import (CONFIG_SCOPE as _webhook_scope,
                                    web_status as _webhook_status)
        webhook=_webhook_status()
        webhook["scope"]=_webhook_scope
    except Exception:
        webhook={"configured": False, "url_set": False, "host": None,
                 "enabled_events": [], "events_valid": False,
                 "scope": "web_process_environment"}
    try:
        from webhook_alerts import outcome_summary as _webhook_outcomes
        webhook["outcomes"]=_webhook_outcomes()
    except Exception:
        webhook["outcomes"]={"scope": "scanner_and_web",
                             "available": False, "exists": False,
                             "total": 0, "by_outcome": {},
                             "by_event": {}, "by_process": {},
                             "corrupt": 0, "truncated": False,
                             "last": None}
    age_seconds=snapshot['live_status']['age_seconds']
    connected=snapshot['connected'];stale=snapshot['stale'];error=snapshot.get('error') or ''
    health='healthy' if connected else 'degraded' if error and error!='No verified completed live scanner cycle' else 'waiting'
    return jsonify({
        "version": VERSION,
        "mode": "RESEARCH / SHADOW",
        "execution_enabled": False,
        "health": health,
        "connected": connected,
        "stale": stale,
        "age_seconds": age_seconds,
        "scan_duration_ms": int(snapshot.get("scan_duration_ms") or 0),
        "timeframes_ready": int(snapshot.get("timeframes_ready") or 0),
        "timeframes_requested": len(TIMEFRAMES),
        "signals_visible": len(snapshot.get("signals") or []),
        "opportunities_visible": len(snapshot.get("opportunities") or []),
        "operations": {
            "shutdown_requested": app_stop_event.is_set(),
            "backtest_cancellable": True,
            "backtest_running": backtest_running,
            "database_schema_version": globals().get("DB_SCHEMA_VERSION") if DB_AVAILABLE else None,
            "backup_retention": os.environ.get("XAUUSD_BACKUP_RETENTION", "10"),
        },
        "webhook": webhook,
        "http_safety": {
            "localhost_default": os.environ.get("XAUUSD_HOST", "127.0.0.1")
            in {"127.0.0.1", "localhost", "::1"},
            "cross_origin_enabled": bool(_cors_origins),
            "remote_writes_require_token": True,
        },
        # This is a scoped description of the web scanner, not a claim that
        # the standalone scanner's entire risk pipeline ran on this cycle.
        "protections": [
            "Research mode; automatic execution disabled",
            "Fresh quote and completed-cycle checks",
            "Closed-candle, eight-timeframe publication requirement",
        ],
        "scope_limitations": [
            "Web scanner does not apply the standalone scanner's economic-news gate",
            "Standalone portfolio risk and independent voting gates are not asserted for web scanner output",
            "Feed checks do not authenticate the source or approve trades",
        ],
        "disclaimer": "Research and paper-trading software; not financial advice.",
    })


@app.route("/api/webhook/outcomes")
def api_webhook_outcomes():
    """Read-only recent webhook outcomes (v2.5.153 Bundle B, audit F2).

    The dashboard's "recent outcomes" list reads here: newest-first
    records from the same history file the status summary counts,
    host-only, same whitelist/caps. GET only, like every read route;
    the host guard and the mutating-request guard keep their existing
    posture — this route adds no write surface. Optional ?limit= page
    size, default 20, clamped to 100 (audit cap); an empty, repeated
    or non-integer limit is a 400, never a silently unfiltered or
    unbounded read — the same discipline as the journal ?limit=.
    Corrupt/truncated are disclosed in the payload, so a list that
    covers only the newest tail never pretends to be complete.
    Failure-isolated: an unexpected read failure reports
    available=False, never a 500. Routes 35 -> 36.
    v2.5.155 Bundle B: optional ?window= narrows the list to one
    of OUTCOME_WINDOWS (24h/7d/30d look-backs from the server
    clock, bounding ts_utc inclusively below and at now above —
    the journal's window discipline); empty, repeated or unknown
    is a 400, same discipline as ?event=. Window and event
    combine, and limit applies after both filters. The payload
    echoes the window as "window" plus the exact bound it
    resolved to as "since_utc" (both null when unwindowed), so
    the panel can verify the list it received is the list it
    asked for; total/count describe the windowed matching
    records in the bounded tail read only, with truncated still
    disclosing the cap. The CSV form takes the same window, so
    its headers and truncation marker describe the same
    windowed matching set.
    Optional ?format=csv renders the same filtered records as a
    spreadsheet-safe CSV download following the journal CSV pattern
    exactly (formula-injection escaping, truncation stated in
    X-Outcomes-* headers and a trailing marker row, never silent);
    v2.5.156 Bundle B adds X-Outcomes-Event/Window/Since headers
    and names the active filters in the truncation marker, so a
    saved file records the selection that produced it (null
    filters are absent, never invented). ?format=json and no
    format are the JSON payload. Empty, repeated or unknown format
    is a 400 with the same discipline — never a silent fallback.
    An outcome history that cannot be read reports a 503 for the
    CSV form (a file cannot carry available=False).
    v2.5.158 Bundle A: optional ?offset= pages past the 100-row
    cap — the same strict-ASCII-digits, at-most-once discipline
    as ?limit= (empty, repeated or non-integer is a 400); the
    payload echoes it as "offset", "total" stays the
    matching-in-tail count and "count" the page size. An
    out-of-range offset returns an empty page with the honest
    total, never a 400. Pages beyond the bounded tail are
    genuinely unavailable — total is tail-scoped and truncated
    already discloses it — and the CSV truncation marker names
    the slice when offset is set ("showing rows 101–200 of
    950…"), never a bare "showing 100 of 950" on page 2.
    v2.5.160 Bundle A: optional ?since_utc= pins the window
    bound across pages — the first page's echoed since_utc
    passed back verbatim, strict ISO-8601 parse, at-most-once,
    400 on bad, and it requires ?window= (a pin without a
    window is a 400, never a silently unwindowed read). Absent
    it resolves from the server clock as before. The panels
    pass the first page's since_utc on later page fetches, so
    a boundary record can no longer age out between pages.
    """
    from webhook_alerts import (
        EVENT_VOCABULARY as _event_vocab,
        OUTCOME_LIST_DEFAULT_LIMIT as _list_default,
        OUTCOME_LIST_MAX_LIMIT as _list_max,
        OUTCOME_SCOPE as _outcome_scope,
        OUTCOME_WINDOWS as _outcome_windows,
        parse_pinned_since as _parse_pinned_since,
        recent_outcomes as _recent_outcomes)
    formats = request.args.getlist("format")
    if len(formats) > 1:
        return jsonify({"error": "format must be given at most once",
                        "allowed_formats": ["json", "csv"]}), 400
    fmt = formats[0] if formats else "json"
    if fmt not in ("json", "csv"):
        return jsonify({"error": "unknown outcomes format",
                        "allowed_formats": ["json", "csv"]}), 400
    events = request.args.getlist("event")
    if len(events) > 1:
        return jsonify({"error": "event must be given at most once",
                        "allowed_events": list(_event_vocab)}), 400
    event = events[0] if events else None
    if event is not None and event not in _event_vocab:
        return jsonify({"error": "unknown outcome event",
                        "allowed_events": list(_event_vocab)}), 400
    windows = request.args.getlist("window")
    if len(windows) > 1:
        return jsonify({"error": "window must be given at most once",
                        "allowed_windows": list(_outcome_windows)}), 400
    window = windows[0] if windows else None
    if window is not None and window not in _outcome_windows:
        return jsonify({"error": "unknown outcome window",
                        "allowed_windows": list(_outcome_windows)}), 400
    # v2.5.160 Bundle A: ?since_utc= pins the window bound
    # across pages — the first page's echoed since_utc passed
    # back verbatim. Strict ISO-8601 parse, at-most-once, 400
    # on bad (empty, repeated, unparseable, naive); it requires
    # ?window=, since a pin without a window is not a windowed
    # read at all. Absent, the bound resolves from the server
    # clock as before.
    raw_pins = request.args.getlist("since_utc")
    if len(raw_pins) > 1:
        return jsonify({"error": "since_utc must be given at most "
                        "once"}), 400
    pinned_since = None
    if raw_pins:
        if window is None:
            return jsonify({"error": "since_utc requires window"}), 400
        try:
            pinned_since = _parse_pinned_since(raw_pins[0])
        except ValueError:
            return jsonify({"error": "invalid since_utc"}), 400
    raw_limits = request.args.getlist("limit")
    if len(raw_limits) > 1:
        return jsonify({"error": "limit must be given at most once"}), 400
    if not raw_limits:
        limit = _list_default
    else:
        # Strict ASCII digits: int() leniency (5_0, unicode digits,
        # surrounding space, +5) is not part of the route contract.
        raw_limit = raw_limits[0]
        if not raw_limit or not all("0" <= ch <= "9"
                                    for ch in raw_limit):
            return jsonify({"error": "limit must be an integer"}), 400
        digits = raw_limit.lstrip("0") or "0"
        limit = 101 if len(digits) > 9 else int(digits)
        if limit < 1:
            return jsonify({"error": "limit must be at least 1"}), 400
        limit = min(limit, _list_max)
    # v2.5.158 Bundle A: ?offset= pages past the 100-row cap, the
    # same strict-ASCII-digits, at-most-once discipline as ?limit=
    # (0 is a valid offset — the first page — unlike limit, where
    # 0 is a 400). A huge offset is not an error: it is an
    # out-of-range page, which returns empty with the honest
    # total, so over-long digits collapse to a large sentinel
    # instead of overflowing int().
    raw_offsets = request.args.getlist("offset")
    if len(raw_offsets) > 1:
        return jsonify({"error": "offset must be given at most once"}), 400
    if not raw_offsets:
        offset = 0
    else:
        raw_offset = raw_offsets[0]
        if not raw_offset or not all("0" <= ch <= "9"
                                     for ch in raw_offset):
            return jsonify({"error": "offset must be an integer"}), 400
        digits = raw_offset.lstrip("0") or "0"
        offset = 1000000000 if len(digits) > 9 else int(digits)
    if fmt == "csv":
        from outcome_csv import InvalidOutcomeExport, outcome_csv
        try:
            payload = _recent_outcomes(limit=limit, event=event,
                                       window=window, offset=offset,
                                       since_utc=pinned_since)
            if not payload.get("available"):
                return jsonify(
                    {"error": "Outcome history could not be read; "
                              "no CSV was produced."}), 503
            content = outcome_csv(payload["records"],
                                  total=payload["total"],
                                  limit=limit, event=event,
                                  window=window, offset=offset)
        except InvalidOutcomeExport:
            return jsonify({"error": "Outcome history contains a "
                            "record that cannot be exported "
                            "faithfully. No CSV was produced."}), 422
        except Exception:
            return jsonify(
                {"error": "Outcome history could not be read; "
                          "no CSV was produced."}), 503
        now = datetime.now(timezone.utc)
        # v2.5.156 Bundle B (audit L2): the CSV carries its
        # filters with it — X-Outcomes-Event/Window/Since name
        # the selection that produced the file, so a saved file
        # is attributable. Null filters are echoed as absent
        # headers, never invented: since_utc is only set when
        # a window was asked for, so Since follows Window.
        headers = {
            "Content-Disposition":
                "attachment; filename="
                f"xauusd_webhook_outcomes_{now:%Y%m%d}.csv",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Outcomes-Total": str(payload["total"]),
            "X-Outcomes-Returned": str(len(payload["records"])),
            # v2.5.159 Bundle B (audit L2): truncated is
            # page-aware — offset + rows < total — so the last
            # page and an empty out-of-range page no longer
            # claim a rest that does not exist. (The JSON
            # "truncated" field is tail-scoped, not
            # page-scoped, and is unchanged.)
            "X-Outcomes-Truncated":
                "true" if offset + len(payload["records"])
                < payload["total"] else "false",
            "X-Outcomes-Offset": str(offset),
        }
        if event is not None:
            headers["X-Outcomes-Event"] = event
        if window is not None:
            headers["X-Outcomes-Window"] = window
        if payload.get("since_utc") is not None:
            headers["X-Outcomes-Since"] = payload["since_utc"]
        return Response(content, mimetype="text/csv",
                        headers=headers)
    try:
        return jsonify(_recent_outcomes(limit=limit, event=event,
                                        window=window, offset=offset,
                                        since_utc=pinned_since))
    except Exception:
        return jsonify({
            "scope": _outcome_scope,
            "available": False,
            "exists": False,
            "records": [],
            "count": 0,
            "total": 0,
            "corrupt": 0,
            "truncated": False,
            "limit": limit,
            "offset": offset,
            "event": event,
            "window": window,
            "since_utc": None,
        })


# v2.5.155 Bundle A (audit M1): the trends aggregation still
# full-scans in SQLite — julianday() on the column defeats any
# plain index, and there is no schema change this cycle — so it is
# no longer paid on every cycles poll. The route computes trends
# only when asked (?trends=1), and a computed payload is cached
# server-side for one poll interval (30s), so the panel's slower
# trends cadence and any concurrent dashboard poll share one
# scan. Only successful payloads are cached; a failed read is
# never cached, and the reset helper exists for the tests (a
# cached payload must not leak across test cases that patch
# journal_trends).
_TRENDS_CACHE_TTL_SECONDS = 30.0
_trends_cache = {"payload": None, "at": None}


def _cached_journal_trends():
    now = time.monotonic()
    if _trends_cache["at"] is not None \
            and now - _trends_cache["at"] < _TRENDS_CACHE_TTL_SECONDS:
        return _trends_cache["payload"]
    payload = journal_trends()
    _trends_cache["payload"] = payload
    _trends_cache["at"] = now
    return payload


def _reset_trends_cache():
    _trends_cache["payload"] = None
    _trends_cache["at"] = None


@app.route("/api/system/cycles")
def api_system_cycles():
    """Read-only scan-cycle journal (v2.5.142, FE2).

    Surfaces the newest journal rows the dashboard's Scan journal panel
    renders: cycle states (including committed_after_recovery and
    recovered_incomplete), heartbeat stamps and the lease they are
    judged against. GET only, like every read route; the host guard
    and the mutating-request guard keep their existing posture — this
    route adds no write surface and exposes no account identity (the
    v2.5.149 ?state=/?limit= and v2.5.150 ?window= params only narrow
    the read; the journal's owner field is a process label). The
    v2.5.155 ?trends=1 param asks for summary.trends; without it the
    trends aggregation is not computed at all (its SQLite scan is
    paid only on demand, cached for one poll interval).
    """
    if not DB_AVAILABLE: return jsonify({"error": "DB not available"}), 503
    # v2.5.149: optional ?state= exact-state filter and ?limit= page
    # size on the existing route (no new route; the count stays 35).
    # Both are validated and capped; an unknown state or a malformed
    # limit is a 400, never a silently unfiltered/unbounded read.
    # v2.5.150 L1: an empty or repeated state is a 400, never a
    # silently unfiltered read (the panel omits the param for All);
    # repeated limit likewise, instead of first-value-wins.
    # v2.5.150 Bundle C: optional ?window= time-window filter, one of
    # JOURNAL_WINDOWS (24h/7d/30d look-backs from the server clock,
    # bounding started_utc inclusively). The same strictness: empty,
    # repeated or unknown is a 400, never silently all-time. The
    # response's filter block echoes the exact since_utc bound the
    # window resolved to, so the metadata cannot disagree with the
    # rows; filtering selects rows and never upgrades a state.
    # v2.5.151 Bundle C: optional ?format=csv renders the same
    # filtered rows as a spreadsheet-safe CSV download (states
    # verbatim, formula-injection escaping, truncation stated in
    # X-Journal-* headers and a trailing marker row, never silent);
    # ?format=json and no format are the JSON payload.
    # v2.5.157 Bundle B adds X-Journal-State/Window/Since headers
    # and names the active filters in the truncation marker, so a
    # saved file records the selection that produced it (null
    # filters are absent, never invented). The mirror of v2.5.156
    # Bundle B for the outcomes CSV.
    # v2.5.158 Bundle B adds optional ?offset= paging past the
    # 500 cap (JSON + CSV): the same strict-ASCII-digits,
    # at-most-once discipline as ?limit= (0 is a valid offset —
    # the first page); the JSON filter block echoes it as
    # "offset", "total" stays the matching count and "count"
    # the page size. An out-of-range offset returns an empty
    # page with the honest total, never a 400. The CSV
    # truncation marker names the slice when offset is set
    # ("showing rows 501–1000 of 1500…"), never a bare
    # "showing 500 of 1500" on page 2.
    # v2.5.160 Bundle A: optional ?since_utc= pins the window
    # bound across pages — the first page's echoed since_utc
    # passed back verbatim, strict ISO-8601 parse, at-most-once,
    # 400 on bad, and it requires ?window=. Absent it resolves
    # from the server clock as before. The upper bound is pinned
    # the same way: until = pinned since + the fixed window, so
    # every page judges against one fixed [since, until]
    # interval and a boundary record can no longer age out
    # between pages. The panels pass the first page's since_utc
    # on later page fetches.
    # Empty, repeated or unknown format is a 400 with the same
    # discipline as state/window/limit — never a silent fallback.
    # v2.5.152 Bundle C: the JSON payload gains total (matching
    # BOTH the state and window filters, like the CSV total) and
    # a summary.by_state breakdown whose scope is the window only
    # — the state filter is ignored there, so a state chip does
    # not collapse the breakdown to one state — labelled in
    # summary.by_state_scope ("window" or "all_time"). States are
    # counted as stored, never upgraded; a stored state outside
    # the vocabulary counts under "other".
    formats = request.args.getlist("format")
    if len(formats) > 1:
        return jsonify({"error": "format must be given at most once",
                        "allowed_formats": ["json", "csv"]}), 400
    fmt = formats[0] if formats else "json"
    if fmt not in ("json", "csv"):
        return jsonify({"error": "unknown journal format",
                        "allowed_formats": ["json", "csv"]}), 400
    states = request.args.getlist("state")
    if len(states) > 1:
        return jsonify({"error": "state must be given at most once",
                        "allowed_states": list(JOURNAL_STATES)}), 400
    state = states[0] if states else None
    if state is not None and state not in JOURNAL_STATES:
        return jsonify({"error": "unknown journal state",
                        "allowed_states": list(JOURNAL_STATES)}), 400
    windows = request.args.getlist("window")
    if len(windows) > 1:
        return jsonify({"error": "window must be given at most once",
                        "allowed_windows": list(JOURNAL_WINDOWS)}), 400
    window = windows[0] if windows else None
    if window is not None and window not in JOURNAL_WINDOWS:
        return jsonify({"error": "unknown journal window",
                        "allowed_windows": list(JOURNAL_WINDOWS)}), 400
    # v2.5.160 Bundle A: ?since_utc= pins the window bound
    # across pages — the first page's echoed since_utc passed
    # back verbatim. Strict ISO-8601 parse, at-most-once, 400
    # on bad (empty, repeated, unparseable, naive); it requires
    # ?window=, since a pin without a window is not a windowed
    # read at all. Absent, the bound resolves from the server
    # clock as before. (The library re-parses the bound
    # strictly in _journal_filter; this is the route's 400.)
    raw_pins = request.args.getlist("since_utc")
    if len(raw_pins) > 1:
        return jsonify({"error": "since_utc must be given at most "
                        "once"}), 400
    pinned_since = None
    if raw_pins:
        if window is None:
            return jsonify({"error": "since_utc requires window"}), 400
        text = raw_pins[0].strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            pinned_since = datetime.fromisoformat(text)
        except ValueError:
            return jsonify({"error": "invalid since_utc"}), 400
        if pinned_since.tzinfo is None:
            return jsonify({"error": "invalid since_utc"}), 400
    raw_limits = request.args.getlist("limit")
    if len(raw_limits) > 1:
        return jsonify({"error": "limit must be given at most once"}), 400
    if not raw_limits:
        limit = 20
    else:
        # Strict ASCII digits: int() leniency (5_0, unicode digits,
        # surrounding space, +5) is not part of the route contract.
        raw_limit = raw_limits[0]
        if not raw_limit or not all("0" <= ch <= "9"
                                    for ch in raw_limit):
            return jsonify({"error": "limit must be an integer"}), 400
        digits = raw_limit.lstrip("0") or "0"
        limit = 501 if len(digits) > 9 else int(digits)
        if limit < 1:
            return jsonify({"error": "limit must be at least 1"}), 400
        limit = min(limit, 500)
    # v2.5.158 Bundle B: ?offset= pages past the 500 cap, the
    # same strict-ASCII-digits, at-most-once discipline as
    # ?limit= (0 is a valid offset — the first page — unlike
    # limit, where 0 is a 400). A huge offset is not an error:
    # it is an out-of-range page, which returns empty with the
    # honest total, so over-long digits collapse to a large
    # sentinel instead of overflowing int().
    raw_offsets = request.args.getlist("offset")
    if len(raw_offsets) > 1:
        return jsonify({"error": "offset must be given at most once"}), 400
    if not raw_offsets:
        offset = 0
    else:
        raw_offset = raw_offsets[0]
        if not raw_offset or not all("0" <= ch <= "9"
                                     for ch in raw_offset):
            return jsonify({"error": "offset must be an integer"}), 400
        digits = raw_offset.lstrip("0") or "0"
        offset = 1000000000 if len(digits) > 9 else int(digits)
    # v2.5.155 Bundle A (audit M1): optional ?trends=1 asks for
    # summary.trends. The default is no trends — the aggregation
    # full-scans the journal in SQLite, so it is computed only
    # when asked and then cached for one poll interval (see
    # _cached_journal_trends). The same strictness as the other
    # params: empty, repeated or anything but 0/1 is a 400, never
    # a silently uncomputed or silently computed read. ?trends=0
    # is an explicit decline, the same as omitting it.
    raw_trends = request.args.getlist("trends")
    if len(raw_trends) > 1:
        return jsonify({"error": "trends must be given at most once",
                        "allowed_trends": ["0", "1"]}), 400
    if raw_trends and raw_trends[0] not in ("0", "1"):
        return jsonify({"error": "unknown trends value",
                        "allowed_trends": ["0", "1"]}), 400
    want_trends = bool(raw_trends) and raw_trends[0] == "1"
    now = datetime.now(timezone.utc)
    # v2.5.160 Bundle A: with a pin the window is the fixed
    # [since, since + window] interval the first page used —
    # until is pinned the same way, never re-resolved from the
    # request clock, so no boundary record ages out between
    # pages. Without a pin both bounds resolve from now.
    if pinned_since is not None:
        pinned_utc = pinned_since.astimezone(timezone.utc)
        since_utc = pinned_utc.isoformat()
        until_utc = (pinned_utc + JOURNAL_WINDOWS[window]).isoformat()
    else:
        since_utc = (now - JOURNAL_WINDOWS[window]).isoformat() \
            if window is not None else None
        until_utc = None
    if fmt == "csv":
        # v2.5.155 Bundle A: trends is JSON-only — a CSV export
        # has no trends section, so asking for it there is a 400
        # rather than a silently ignored parameter.
        if want_trends:
            return jsonify({"error": "trends is only available "
                            "with format=json"}), 400
        from journal_csv import InvalidJournalExport, journal_csv
        try:
            # v2.5.160 Bundle A: until_utc rides along only
            # when a pin is active — older fakes of this reader
            # take (limit, state, since_utc, offset) only.
            read_kwargs = {"limit": limit, "state": state,
                           "since_utc": since_utc, "offset": offset}
            if until_utc is not None:
                read_kwargs["until_utc"] = until_utc
            cycles, total = recent_cycles_with_total(**read_kwargs)
            content = journal_csv(cycles, total=total, limit=limit,
                                  state=state, window=window,
                                  offset=offset)
        except InvalidJournalExport:
            return jsonify({"error": "Journal contains a row that "
                            "cannot be exported faithfully. "
                            "No CSV was produced."}), 422
        except Exception as e:
            return jsonify({"error": str(e)}), 500
        # v2.5.157 Bundle B (audit L2): the CSV carries its
        # filters with it — X-Journal-State/Window/Since name
        # the selection that produced the file, so a saved file
        # is attributable. Null filters are echoed as absent
        # headers, never invented: since_utc is only set when
        # a window was asked for, so Since follows Window.
        # The mirror of v2.5.156 Bundle B for the outcomes CSV.
        headers = {
            "Content-Disposition":
                "attachment; filename="
                f"xauusd_scan_journal_{now:%Y%m%d}.csv",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Journal-Total": str(total),
            "X-Journal-Returned": str(len(cycles)),
            # v2.5.159 Bundle B (audit L2): truncated is
            # page-aware — offset + rows < total — so the last
            # page and an empty out-of-range page no longer
            # claim a rest that does not exist.
            "X-Journal-Truncated":
                "true" if offset + len(cycles)
                < total else "false",
            "X-Journal-Offset": str(offset),
        }
        if state is not None:
            headers["X-Journal-State"] = state
        if window is not None:
            headers["X-Journal-Window"] = window
        if since_utc is not None:
            headers["X-Journal-Since"] = since_utc
        return Response(
            content,
            mimetype="text/csv",
            headers=headers,
        )
    # v2.5.153 Bundle C: the JSON payload gains summary.trends —
    # per-window current-vs-prior by-state counts plus the current
    # ready/withheld streaks (audit F3), computed over all served
    # windows regardless of the selected filter, like by_state.
    # Failure-isolated like the Bundle B webhook summary: a trends
    # read that fails (unverified profile, unreadable journal)
    # reports null rather than 500ing the rows the panel needs.
    # v2.5.155 Bundle A (audit M1): trends is computed only when
    # asked (?trends=1) and cached for one poll interval — the
    # default call pays no scan at all, and a failed read is
    # never cached, so a later ask retries the read.
    trends = None
    if want_trends:
        try:
            trends = _cached_journal_trends()
        except Exception:
            trends = None
    try:
        # v2.5.160 Bundle A: until_utc rides along only when a
        # pin is active — see the CSV path above.
        read_kwargs = {"limit": limit, "state": state,
                       "since_utc": since_utc, "offset": offset}
        if until_utc is not None:
            read_kwargs["until_utc"] = until_utc
        cycles, total, by_state = recent_cycles_with_summary(
            **read_kwargs)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    return jsonify({
        "cycles": cycles,
        "count": len(cycles),
        "total": total,
        "summary": {
            "by_state": by_state,
            "by_state_total": sum(by_state.values()),
            "by_state_scope": "window" if window is not None
                              else "all_time",
            "trends": trends,
        },
        "filter": {"state": state, "limit": limit,
                   "offset": offset,
                   "window": window, "since_utc": since_utc,
                   "trends": want_trends},
        "lease_seconds": int(DEFAULT_CYCLE_LEASE_SECONDS),
        "generated_at": now.isoformat(),
    })


# ── Backtest API ──────────────────────────────────────────────
@app.route("/api/backtest/status")
def api_bt_status():
    with bt_lock:
        return jsonify(dict(bt_state))

@app.route("/api/backtest/results")
def api_bt_results():
    # Validate/detach memory while locked; invalid explicit cache never falls
    # through to an older file that could hide the corruption.
    try:
        with bt_lock:
            cached = bt_state.get('results')
            if cached is not None:
                results = validate_backtest_results(cached)
                return jsonify({**results, 'ready': True, 'result_source': 'memory'})
        results = load_backtest_results(RESULTS_FILE)
        return jsonify({**results, 'ready': True, 'result_source': 'saved_file'})
    except FileNotFoundError:
        return jsonify({'error': 'No results yet — live MT5 backtesting is disabled; use saved-history offline backtesting', 'ready': False})
    except (ValueError, TypeError, RecursionError) as exc:
        return jsonify({'error': str(exc), 'ready': False}), 422
    except OSError as exc:
        return jsonify({'error': str(exc), 'ready': False}), 503

@app.route("/api/backtest/run", methods=["POST", "OPTIONS"])
def api_bt_run():
    # Separate MT5Feed instances still share the SDK's process-global terminal.
    # Do not let a history worker shut down the live scanner's connection.
    return jsonify({"error": "Live-server backtest is disabled: use the offline backtest workflow with saved history; separate MT5 connections in one process are unsafe."}), 409


def _legacy_api_bt_run():
    if not MT5_AVAILABLE:
        return jsonify({"error": "MetaTrader5 not installed. Run: pip install MetaTrader5"})
    with bt_lock:
        if bt_state["running"]:
            return jsonify({"error": "Backtest already running", "progress": bt_state["progress"]})
        bt_cancel_event.clear()
        bt_state["running"]  = True
        bt_state["progress"] = 0
        bt_state["step"]     = "starting"
        bt_state["message"]  = "Starting backtest..."
        bt_state["error"]    = ""
        bt_state["results"]  = None

    def _run():
        feed = None
        try:
            _bt_update(5, "loading", "Connecting to MT5...")
            feed = MT5Feed("XAUUSD")
            if not feed.connect():
                _bt_error("Cannot connect to MT5. Make sure MT5 is open and logged in.")
                return

            tfs   = ["M5", "M15", "H1"]
            dfs   = {}
            for idx, tf in enumerate(tfs):
                _bt_update(10 + idx*8, "loading", f"Loading {tf} history (400 bars)...")
                df = feed.get_ohlcv(tf, bars=400)
                if df is not None and len(df) >= 150:
                    dfs[tf] = df
                else:
                    _bt_update(None, None, f"WARNING: {tf} insufficient data, skipping")

            feed.disconnect()
            feed = None

            if not dfs:
                _bt_error("No data loaded. Check MT5 connection and symbol.")
                return

            from backtest import Backtester, analyze_results, monte_carlo
            all_trades = []

            for i, (tf, df) in enumerate(dfs.items()):
                if bt_cancel_event.is_set():
                    raise BacktestCancelled("Backtest cancelled by operator")
                base_pct = 35 + i * 20
                _bt_update(base_pct, "scanning", f"Scanning {tf} — {len(df)} bars...")
                bt  = Backtester(lookback_bars=150, min_bars_forward=30)
                trd = bt.run(
                    df,
                    tf,
                    min_confidence=68.0,
                    cancel_check=bt_cancel_event.is_set,
                )
                all_trades.extend(trd)
                _bt_update(base_pct + 18, "scanning", f"{tf} done — {len(trd)} trades found")

            _bt_update(82, "analyzing", f"Analyzing {len(all_trades)} trades...")
            if not all_trades:
                _bt_error("No trades found. Try lowering min_confidence threshold.")
                return

            results = analyze_results(all_trades)
            results["provenance"] = provenance({
                "symbol": "XAUUSD",
                "timeframes": list(dfs),
                "bars_per_timeframe": 400,
                "minimum_confidence": 68.0,
                "lookback_bars": 150,
                "forward_bars": 30,
                "scan_step_bars": 5,
                "initial_balance": 10000.0,
                "risk_pct": 1.0,
                "same_bar_policy": "stop_first",
            })

            # Regime
            _bt_update(88, "analyzing", "Detecting market regimes...")
            for tf, df in dfs.items():
                results.setdefault("regime", {})[tf] = detect_regime(df)
                r = results["regime"][tf]
                results.setdefault("regime_recommendations", {})[tf] = {
                    "best":  r.get("best_strategies", []),
                    "avoid": r.get("avoid_strategies", []),
                    "confidence_adj": r.get("confidence_adj", 0),
                    "regime": r.get("regime", "NEUTRAL"),
                    "description": r.get("description", ""),
                }

            # Monte Carlo
            _bt_update(93, "analyzing", "Running Monte Carlo simulation...")
            try:
                mc = monte_carlo(
                    win_rate=results["win_rate"],
                    avg_win_r=results["avg_win_r"],
                    avg_loss_r=results["avg_loss_r"],
                    n_trades=100, n_simulations=500,
                    initial_balance=10000, risk_pct=1.0,
                )
                mc["win_rate_used"] = str(results["win_rate"]) + "%"
                results["monte_carlo"] = mc
            except Exception as e:
                results["monte_carlo_error"] = str(e)

            # Save to disk
            atomic_write_json(RESULTS_FILE, results)

            with bt_lock:
                bt_state["results"]  = results
                bt_state["running"]  = False
                bt_state["progress"] = 100
                bt_state["step"]     = "done"
                bt_state["message"]  = f"Complete — {len(all_trades)} trades analyzed · Win rate: {results['win_rate']}%"

        except BacktestCancelled:
            _bt_cancelled()
        except Exception as e:
            traceback.print_exc()
            _bt_error(f"Backtest error: {e}")
        finally:
            if feed is not None:
                try:
                    feed.disconnect()
                except Exception:
                    traceback.print_exc()

    if runtime_workers is None:
        _bt_error("Runtime ownership is not initialized")
        return jsonify({"error": "Runtime ownership is not initialized"}), 503
    try:
        runtime_workers.start(_run, "backtest")
    except RuntimeError as exc:
        _bt_error(str(exc))
        return jsonify({"error": str(exc)}), 503
    return jsonify({"status": "started", "message": "Backtest running..."})


@app.route("/api/backtest/cancel", methods=["POST"])
def api_bt_cancel():
    with bt_lock:
        if not bt_state["running"]:
            return jsonify({"status": "idle", "message": "No backtest is running"})
        bt_cancel_event.set()
        bt_state["step"] = "cancelling"
        bt_state["message"] = "Cancellation requested..."
    return jsonify({"status": "cancelling"})


def _bt_update(progress, step, message):
    with bt_lock:
        if progress is not None:
            bt_state["progress"] = progress
        if step is not None:
            bt_state["step"] = step
        bt_state["message"] = message

def _bt_error(msg):
    with bt_lock:
        bt_state["running"]  = False
        bt_state["step"]     = "error"
        bt_state["error"]    = msg
        bt_state["message"]  = "Error: " + msg[:80]


def _bt_cancelled():
    with bt_lock:
        bt_state["running"] = False
        bt_state["step"] = "cancelled"
        bt_state["error"] = ""
        bt_state["message"] = "Backtest cancelled by operator"


# ── Confluence API ────────────────────────────────────────────
@app.route("/api/confluence")
def api_confluence():
    view = _live_view()
    if not view.get("ready"):
        return jsonify({"error": "Live confluence unavailable: no fresh completed research cycle."}), 503
    sigs = view["signals"]
    if not sigs:
        empty = {"score": None, "max_score": 13, "grade": None,
                 "action": "No current signals", "reasons": []}
        return jsonify({"buy": empty, "sell": dict(empty)})
    try:
        from confluence_policy import score
        result={}
        for side in ("BUY", "SELL"):
            item=score(sigs,side)
            item["grade"]=None
            item["action"]="Heuristic matches; not independent evidence or trade approval"
            item["reasons"]=[f"{key}: {name}" for key,name in item["categories"].items()]
            result[side.lower()]=item
        return jsonify(result)
    except Exception:
        return jsonify({"error": "Confluence unavailable: analysis could not be completed."}), 503


# ── Regime API ────────────────────────────────────────────────
@app.route("/api/regime")
def api_regime():
    view=_live_view()
    candles=view["candles"]
    if not candles:
        return jsonify({"error": "No candle data yet — wait for scanner to load"})
    try:
        from backtest import detect_regime
        import pandas as pd
        regimes = {}
        for tf, cdata in candles.items():
            if not cdata or len(cdata) < 60: continue
            df = pd.DataFrame(cdata)
            df = df.rename(columns={"o":"Open","h":"High","l":"Low","c":"Close","v":"Volume"})
            if "Open" not in df.columns: continue
            regimes[tf] = detect_regime(df)
        return jsonify(regimes)
    except Exception as e:
        return jsonify({"error": str(e)})



# ── Shared web confluence policy ────────────────────────────
def _score_conf(signals, direction):
    from confluence_policy import score
    result = score(signals, direction)
    return result["score"], list(result["categories"])

def _save_best_setups_to_db(all_signals, session_context=None, as_of=None):
    from session_context import validated_session_metadata
    from confluence_policy import unique_directional_signals, confidence_value, _ratio, POLICY_VERSION
    if not DB_AVAILABLE: return
    for tf in ["M1","M5","M15","H1"]:
        tfs = [s for s in all_signals if s["timeframe"] == tf]
        if not tfs: continue
        # Match the dashboard: invalid directional confidence withholds this timeframe.
        if any(s.get("direction") in ("BULLISH", "BEARISH") and confidence_value(s.get("confidence")) is None for s in tfs):
            continue
        unique = unique_directional_signals(tfs)
        bull_c = sum(float(s["confidence"]) for s in unique if s["direction"]=="BULLISH")
        bear_c = sum(float(s["confidence"]) for s in unique if s["direction"]=="BEARISH")
        total  = bull_c + bear_c
        if not total: continue
        bp = bull_c / total
        if bp > 0.57: direction, dir_key = "BUY", "BULLISH"
        elif bp < 0.43: direction, dir_key = "SELL", "BEARISH"
        else: continue
        score, cats = _score_conf(tfs, direction)
        if score < 3: continue
        # v2.5.137 deterministic lead policy (documented in CHANGELOG):
        # order by confidence desc, then validated identity — name, candle
        # decision time, entry, sl, tp — so the saved lead never depends on
        # input order. If two pool members share confidence AND identity
        # (name + decision time) but carry different levels, the lead is
        # ambiguous and is withheld for this timeframe rather than picked
        # arbitrarily.
        def _lead_key(x):
            return (
                -(confidence_value(x["confidence"]) or 0),
                str(x.get("name", "")),
                str(x.get("decision_time_utc") or x.get("time") or ""),
                float(x.get("entry") or 0), float(x.get("sl") or 0), float(x.get("tp") or 0),
            )
        candidates = sorted(
            [s for s in tfs if s["direction"]==dir_key and _ratio(s.get("rr")) is not None and _ratio(s.get("rr"))>=1.5],
            key=_lead_key
        )
        if not candidates: continue
        preferred = [s for s in candidates if any(k in s["name"] for k in
            ["Resistance-Flip","Support-Flip","Consolidation Breakout","EMA Trend Pullback","Stop-Hunt Reversal"]
        )]
        pool = preferred or candidates
        lead = pool[0]
        lead_identity = (str(lead.get("name", "")), str(lead.get("decision_time_utc") or lead.get("time") or ""))
        lead_levels = (float(lead.get("entry") or 0), float(lead.get("sl") or 0), float(lead.get("tp") or 0))
        ambiguous = any(
            (confidence_value(o["confidence"]) == confidence_value(lead["confidence"])
             and (str(o.get("name", "")), str(o.get("decision_time_utc") or o.get("time") or "")) == lead_identity
             and (float(o.get("entry") or 0), float(o.get("sl") or 0), float(o.get("tp") or 0)) != lead_levels)
            for o in pool[1:]
        )
        if ambiguous: continue
        grade = "A" if score>=6 and confidence_value(lead["confidence"])>=82 else "B" if score>=4 and confidence_value(lead["confidence"])>=75 else "C"
        sess = validated_session_metadata(session_context, tf, as_of)
        try:
            row_id = save_setup({
                "name": lead["name"], "pattern_type": lead.get("type",""),
                "direction": direction, "timeframe": tf,
                "entry": float(lead["entry"]), "sl": float(lead["sl"]),
                "tp": float(lead["tp"]), "rr": float(lead.get("rr",0)),
                "confidence": float(lead["confidence"]), "grade": grade,
                "confluence_score": score, "confluence_cats": cats,
                "session_name": sess["name"], "session_status": sess["status"],
                "session_decision_utc": sess["decision_time_utc"], "scoring_policy": POLICY_VERSION,
                "notes": lead.get("notes","")[:200],
            }, dedup_window=900)
            if row_id is None:
                continue
            log.info(f"[DB] Setup #{row_id}: {direction} {lead['name']} [{tf}] Grade {grade}")
        except Exception as e:
            log.error(f"[DB] Save error: {e}")
            raise



@app.route("/api/position-size")
def api_position_size():
    """Generic advisory pip-value estimate, never native broker approval."""
    from generic_position_sizing import DEFAULTS, estimate_position_size
    try:
        for name in DEFAULTS:
            if len(request.args.getlist(name)) > 1:
                raise ValueError("Duplicate sizing input")
        settings = {name: request.args.get(name, default) for name, default in DEFAULTS.items()}
        return jsonify(estimate_position_size(**settings))
    except (ValueError, TypeError, OverflowError) as exc:
        return jsonify({"approved": False, "lot_size": 0.0, "risk_actual": 0.0, "error": str(exc)}), 400
    except Exception:
        import traceback
        traceback.print_exc()
        return jsonify({"approved": False, "lot_size": 0.0, "risk_actual": 0.0, "error": "Position sizing unavailable"}), 500

# ── Database API endpoints ────────────────────────────────────
@app.route("/api/db/stats")
def api_db_stats():
    from database import ResearchProfileError
    if not DB_AVAILABLE: return jsonify({"error": "DB not available"}), 503
    try:
        return jsonify(get_db_stats())
    except ResearchProfileError as e:
        return jsonify({"error": str(e)}), 503
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/db/backtest")
def api_db_backtest():
    from database import ResearchProfileError
    if not DB_AVAILABLE: return jsonify({"ready": False, "error": "DB not available"}), 503
    try:
        return jsonify(get_backtest_analytics())
    except ResearchProfileError as e:
        return jsonify({"ready": False, "error": str(e)}), 503
    except Exception as e:
        return jsonify({"ready": False, "error": str(e)}), 500

@app.route("/api/db/export", methods=["POST"])
def api_db_export():
    from database import ResearchProfileError
    if not DB_AVAILABLE: return jsonify({"ok": False, "error": "DB not available"}), 503
    try:
        result = export_to_json()
        return jsonify({"ok": True, "exported": result})
    except ResearchProfileError as e:
        return jsonify({"ok": False, "error": str(e)}), 503
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

@app.route("/api/db/export/snapshot")
def api_db_export_snapshot():
    from database import ResearchProfileError, read_research_export
    from research_snapshot import ResearchExportError
    if not DB_AVAILABLE:
        return jsonify({"ok":False,"error":"DB not available"}),503
    try:
        return jsonify({"ok":True,**read_research_export()})
    except ResearchProfileError as e:
        return jsonify({"ok":False,"error":str(e)}),503
    except FileNotFoundError:
        return jsonify({"ok":False,"error":"No authoritative snapshot; export first"}),404
    except ResearchExportError as e:
        return jsonify({"ok":False,"error":str(e)}),409
    except Exception as e:
        return jsonify({"ok":False,"error":str(e)}),500

@app.route("/api/db/clear", methods=["POST"])
def api_db_clear():
    from database import ResearchProfileError
    if not DB_AVAILABLE: return jsonify({"ok": False, "error": "DB not available"}), 503
    from http_safety import strict_json_object
    try:
        if not request.is_json:
            raise ValueError("JSON content type is required")
        payload = strict_json_object(request.get_data())
    except ValueError:
        return jsonify({"ok": False, "error": "A valid unambiguous JSON confirmation is required"}), 400
    if not isinstance(payload, dict) or set(payload) != {"confirm"} or payload.get("confirm") != "CLEAR":
        return jsonify({"ok": False, "error": "Explicit confirmation is required"}), 400
    try:
        result = clear_research_data()
        return jsonify({"ok": True, **result})
    except ResearchProfileError as e:
        return jsonify({"ok": False, "error": str(e)}), 503
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

@app.route("/api/db/signals")
def api_db_signals():
    from database import ResearchProfileError, get_signals
    if not DB_AVAILABLE: return jsonify({"error": "DB not available", "signals": []}), 503
    try:
        limit = max(1, min(1000, int(request.args.get("limit", 200))))
        tf = request.args.get("tf", "").upper()
        if tf and tf not in TIMEFRAMES:
            raise ValueError("Unsupported timeframe")
        return jsonify(get_signals(limit, tf))
    except ResearchProfileError as e:
        return jsonify({"error": str(e), "signals": []}), 503
    except ValueError as e:
        return jsonify({"error": str(e), "signals": []}), 400
    except Exception as e:
        return jsonify({"error": str(e), "signals": []}), 500

# ── Scanner loop ──────────────────────────────────────────────
#
# Data-first architecture:
#   Step 1  — Fetch ALL chart data for every timeframe (500 bars each)
#   Step 2  — Validate completeness before doing any analysis
#   Step 3  — Run patterns on the complete dataset
#   Step 4  — Publish results to state
#
# This ensures every indicator (EMA200, ATR, RSI, swing detection) has
# enough bars to warm up properly before a single pattern fires.
#
BARS_TO_FETCH   = 500   # enough for EMA200 + full pattern context
BARS_FOR_CHART  = 120   # candles sent to the browser chart
MIN_BARS_REQUIRED = 250 # do not publish under-warmed EMA200 research

from scan_engine import PacketBuilders as _PacketBuilders
from live_readiness import (
    require_live_frames as _require_live_frames,
    research_for_frames as _research_for_frames,
)
# v2.5.138 (T5b): explicit packet-builder registry. The loops
# resolve builders through this object; exec-scope test
# harnesses that run a loop body without module globals fall
# back to scan_engine.builders_from_globals(scope).
ENGINE_BUILDERS = _PacketBuilders(
    build_candle_matrix=build_candle_matrix,
    save_candle_matrix=save_candle_matrix,
    build_fib_fvg_analysis=build_fib_fvg_analysis,
    save_fib_fvg=save_fib_fvg,
    build_smc_price_action=build_smc_price_action,
    save_smc_price_action=save_smc_price_action,
    build_ma_rsi_analysis=build_ma_rsi_analysis,
    save_ma_rsi=save_ma_rsi,
    load_gold_context=load_gold_context,
    build_gold_intelligence=build_gold_intelligence,
    save_gold_intelligence=save_gold_intelligence,
    update_zone_tracker=update_zone_tracker,
    research_for_frames=_research_for_frames,
    build_fib_fvg_research=build_fib_fvg_research,
    save_fib_fvg_research=save_fib_fvg_research,
    scan_trade_radar=scan_trade_radar,
    save_radar=save_radar,
    build_export_snapshot=build_export_snapshot,
    save_export_snapshot=save_export_snapshot,
    require_live_frames=_require_live_frames,
)


def scanner_loop():
    from live_readiness import require_live_frames
    from scan_engine import (
        build_research_packets,
        build_shared_export_snapshot,
        builders_from_globals,
        compute_live_readiness,
        fetch_frames,
        save_shared_export_snapshot,
    )
    engine_builders = globals().get("ENGINE_BUILDERS") or builders_from_globals(globals())
    from detector_health import strict_detector_failures, DetectorFailure
    from h1_context import collect_h1_context
    if not MT5_AVAILABLE:
        with state_lock:
            state["error"] = "MetaTrader5 not installed. Run: pip install MetaTrader5"
        return

    feed = MT5Feed("XAUUSD")
    primary = None
    try:
        owner = globals().get('runtime_workers')
        if owner is not None:
            # Retain the feed even if the worker exits after native shutdown
            # failed. RuntimeWorkers retries disposal before lease release.
            owner.register_cleanup(feed.disconnect, 'MT5 scanner feed')
        retry_count = 0
        while not app_stop_event.is_set() and not feed.connect():
            retry_count += 1
            msg = f"MT5 not connected (attempt {retry_count}). Make sure MT5 is open and logged in. Retrying in 15s..."
            log.warning(f"[Scanner] {msg}")
            _invalidate_live_state(msg)
            with state_lock:
                state["error"]     = msg
                state["connected"] = False
                state["diag"] = {
                    "mt5_connected": False,
                    "retry_count":   retry_count,
                    "last_attempt":  datetime.now().strftime("%H:%M:%S"),
                    "fix": "1. Open MT5  2. Log in  3. Add XAUUSD to Market Watch. Do not enable algorithmic trading for this research dashboard."
                }
            if app_stop_event.wait(15):
                return

        if app_stop_event.is_set():
            return

        with state_lock:
            state["error"] = ""
            state["diag"]  = {"mt5_connected": True, "retry_count": retry_count}
        log.info(f"[Scanner] MT5 connected after {retry_count} retries.")

        prev_price  = 0.0
        previous_opportunity_states = {}
        fib_research_report = {}
        tracker_audit = None
        scan_errors = 0
        session_account_identity = None
        session_symbol = None

        while not app_stop_event.is_set():
            try:
                cycle_started = time.perf_counter()
                cycle_id = None  # v2.5.137 cycle journal (set at DB-write stage)
                cycle_hb = None  # v2.5.140 periodic journal heartbeat timer
                account_before = feed.get_account()
                # ── STEP 1: Get live tick first ──────────────────────────
                tick = feed.get_tick()
                if not tick:
                    # Symbol not in Market Watch yet — keep telling the dashboard
                    sym_tried = getattr(feed, "symbol", "XAUUSD")
                    msg = (f"Symbol {sym_tried} not available yet. "
                           f"In MT5: Market Watch → right-click → Show All → find XAUUSD")
                    log.warning(f"[Scanner] {msg}")
                    _invalidate_live_state(msg)
                    with state_lock:
                        state["error"]     = msg
                        state["connected"] = False
                        state["diag"] = {
                            "mt5_connected": True,
                            "symbol_ok":     False,
                            "last_attempt":  datetime.now().strftime("%H:%M:%S"),
                            "fix": "In MT5: Market Watch panel → right-click → Show All → double-click XAUUSD to add it",
                        }
                    if app_stop_event.wait(3):
                        break
                    continue
                require_fresh_tick(tick)
                account = feed.get_account()
                observed_identity = require_same_account(account_before, account)
                observed_symbol = tick.get("symbol")
                if observed_symbol != feed.symbol:
                    raise ValueError("Research quote symbol changed during observation")
                if session_account_identity is None:
                    session_account_identity, session_symbol = observed_identity, observed_symbol
                elif session_account_identity != observed_identity or session_symbol != observed_symbol:
                    raise ValueError("Research account/symbol changed; restart with an isolated profile")

                if DB_AVAILABLE:
                    bind_research_profile(observed_identity, observed_symbol,
                        allow_legacy=globals().get("ADOPT_LEGACY_RESEARCH", False))

                cur     = tick.get("mid", 0)
                change  = cur - prev_price if prev_price else 0
                chg_pct = change / prev_price * 100 if prev_price else 0

                # ── STEP 2: Fetch full chart data for ALL timeframes ─────
                # Do this BEFORE any analysis so we have complete datasets
                def _warn_tf(tf, df):
                    log.warning(
                        f"[Scanner] WARNING: {tf} only returned "
                        f"{len(df) if df is not None else 0} bars "
                        f"(need {MIN_BARS_REQUIRED}) \u2014 skipping"
                    )

                chart_data = fetch_frames(
                    feed, TIMEFRAMES, bars=BARS_TO_FETCH,
                    min_bars=MIN_BARS_REQUIRED, as_of=tick["time"],
                    warn=_warn_tf, builders=engine_builders,
                )
                fetch_ok = len(chart_data)

                # A full signal set needs every requested timeframe. Do not call
                # partial evidence a complete research cycle. This conservative
                # policy also withholds the quote and chart until recovery.
                missing = [tf for tf in TIMEFRAMES if tf not in chart_data]
                if missing:
                    raise ValueError("Analysis incomplete: missing closed-candle data for " + ", ".join(missing))
                require_same_account(account, feed.get_account())

                # ── STEP 3: Build chart candles for the browser ──────────
                # Send the most recent BARS_FOR_CHART bars to the frontend
                candles_data = {}
                terminal_candles = {}
                for tf, df in chart_data.items():
                    terminal_candles[tf] = [
                        {"t": str(idx),
                         "o": float(r["Open"]),
                         "h": float(r["High"]),
                         "l": float(r["Low"]),
                         "c": float(r["Close"]),
                         "v": round(float(r["Volume"]), 2)}
                        for idx, r in df.tail(BARS_TO_FETCH).iterrows()
                    ]
                    # Reuse the same validated values and precision in both views.
                    candles_data[tf] = [dict(row) for row in terminal_candles[tf][-BARS_FOR_CHART:]]
                # ── STEP 4: Build advanced closed-candle research packets ──
                # Now that we have complete data, apply all pattern logic
                all_signals = []
                session_context = []  # Separate neutral context; never part of signals or scores.
                alligator_context = []  # Descriptive detector context, not a directional signal.
                def _tracker_audit():
                    nonlocal tracker_audit
                    if tracker_audit is None:
                        tracker_audit = AuditLogger(PROJECT_ROOT / (os.environ.get("XAUUSD_AUDIT_LOG") or "data/audit_events.jsonl"))
                    return tracker_audit

                packets = build_research_packets(
                    chart_data, timeframes=TIMEFRAMES,
                    as_of=tick.get("time") or datetime.now(timezone.utc),
                    fib_research_report=fib_research_report,
                    audit_logger_factory=_tracker_audit,
                    gold_context_path=data_path("gold_context.csv"),
                    builders=engine_builders,
                    save_paths={
                        "candle_matrix": data_path("latest_candle_matrix.json"),
                        "fib_fvg": data_path("latest_fib_fvg.json"),
                        "smc_price_action": data_path("latest_smc_price_action.json"),
                        "ma_rsi": data_path("latest_ma_rsi.json"),
                        "gold_intelligence": data_path("latest_gold_intelligence.json"),
                        "fib_fvg_research": data_path("latest_fib_fvg_research.json"),
                        "radar": data_path("latest_radar.json"),
                    },
                    tracker_paths=(
                        data_path("fib_fvg_zone_state.json"),
                        data_path("latest_fib_fvg_events.json"),
                    ),
                )
                candle_matrix = packets.candle_matrix
                fib_fvg = packets.fib_fvg
                smc_price_action = packets.smc_price_action
                ma_rsi = packets.ma_rsi
                gold_intelligence = packets.gold_intelligence
                tracker_snapshot = packets.tracker_snapshot
                fib_research_report = packets.fib_research_report
                radar = packets.radar

                # Independent H1 context is not filtered as a trade signal.
                h1_bias_context = collect_h1_context(chart_data.get("H1"))
                for tf, df in chart_data.items():
                    try:
                        with strict_detector_failures():
                            patterns = scan_all(df, tf)
                    except DetectorFailure as e:
                        raise RuntimeError(f"Pattern analysis failed on {tf}: {e.component} detector; research cycle withheld") from e
                    except Exception as e:
                        # An exception is not evidence of zero patterns.
                        raise RuntimeError(f"Pattern analysis failed on {tf}; research cycle withheld") from e

                    try:
                        with strict_detector_failures():
                            session_context.extend(collect_session_context(df, tf))
                    except Exception as exc:
                        # Missing context remains unavailable for this timeframe.
                        warn_rate_limited(f"session_context:{tf}", f"Session context unavailable for {tf}: {exc}")

                    try:
                        alligator_context.extend(collect_alligator_context(df, tf))
                    except Exception as exc:
                        # Do not turn detector failure into a positive checklist result.
                        warn_rate_limited(f"alligator_context:{tf}", f"Alligator context unavailable for {tf}: {exc}")

                    for p in patterns:
                        # WATCH is research context, never a directional trade alert.
                        if p.signal not in {"BUY", "SELL"}:
                            continue
                        if p.confidence >= 68:
                            candle_allowed, _ = candle_gate(
                                candle_matrix, p.signal, p.timeframe
                            )
                            if not candle_allowed:
                                continue
                            # Split context header from original trading notes
                            raw_notes = p.notes
                            ctx_hdr   = ""
                            if "|| " in raw_notes:
                                parts     = raw_notes.split("|| ", 1)
                                ctx_hdr   = parts[0]
                                raw_notes = parts[1]
                            signal = {
                                "name":       p.name,
                                "type":       p.ptype.value,
                                "signal":     p.signal,
                                "direction":  p.direction.value,
                                "confidence": round(p.confidence, 1),
                                "timeframe":  p.timeframe,
                                # Preserve broker/source precision in the API.
                                # Presentation layers may format for display.
                                "entry":      float(p.entry),
                                "sl":         float(p.stop_loss),
                                "tp":         float(p.take_profit),
                                "rr":         p.rr,
                                "notes":      raw_notes,
                                "context":    ctx_hdr,
                                "timestamp":  p.timestamp.strftime("%H:%M:%S"),
                                "signal_time": p.timestamp.isoformat(),
                                "event_id": (
                                    f"{p.timeframe}:{p.direction.value}:"
                                    f"{p.name}:{p.timestamp.isoformat()}"
                                ),
                                "key_levels": getattr(p, "key_levels", []),
                            }
                            direction = p.direction.value
                            market_price = (
                                tick.get("ask", cur) if direction == "BULLISH"
                                else tick.get("bid", cur) if direction == "BEARISH"
                                else cur
                            )
                            lifecycle = evaluate_signal(
                                direction=direction,
                                entry=p.entry,
                                stop_loss=p.stop_loss,
                                take_profit=p.take_profit,
                                market_price=market_price,
                                timeframe=p.timeframe,
                                signal_time=p.timestamp,
                                as_of=tick.get("time") or datetime.now(timezone.utc),
                            )
                            if lifecycle.get("accepted"):
                                signal["lifecycle_status"] = lifecycle["status"]
                                signal["lifecycle_reason"] = lifecycle["reason"]
                                signal["age_seconds"] = lifecycle.get("age_seconds", 0)
                                signal["live_rr"] = lifecycle.get("live_rr")
                                signal["market_price"] = float(market_price)
                                all_signals.append(signal)

                all_signals.sort(key=lambda x: x["confidence"], reverse=True)
                require_same_account(account, feed.get_account())
                require_fresh_tick(tick)
                live_readiness = compute_live_readiness(chart_data, builders=engine_builders)
                export_snapshot = build_shared_export_snapshot(
                    symbol=getattr(feed, "symbol", "XAUUSD"),
                    frames=chart_data,
                    filtered={},
                    packets=packets, builders=engine_builders,
                    source_metadata={
                        **(
                        feed.get_source_identity()
                        if hasattr(feed, "get_source_identity") else {}
                        ),
                        "account_identity_sha256": session_account_identity,
                        "broker": account.get("broker"),
                        "server": account.get("server"),
                        "symbol": session_symbol,
                    },
                )
                live_readiness["requested_timeframes"] = list(TIMEFRAMES)
                live_readiness["missing_timeframes"] = [tf for tf in TIMEFRAMES if tf not in chart_data]
                if live_readiness["missing_timeframes"]:
                    live_readiness["status"] = "PARTIAL"
                export_snapshot["live_readiness"] = live_readiness
                export_snapshot["signals"] = all_signals
                save_shared_export_snapshot(export_snapshot, export_path=data_path("latest_ai_export_source.json"), builders=engine_builders)
                opportunities = build_opportunity_radar(
                    chart_data,
                    cur,
                    spread=float(tick.get("spread", 0) or 0),
                    as_of=tick.get("time") or datetime.now(timezone.utc),
                )
                next_opportunity_states, opportunity_events = state_change_events(
                    previous_opportunity_states,
                    opportunities,
                    datetime.now().strftime("%H:%M:%S"),
                )
                fresh_account = feed.get_account()
                require_same_account(account, fresh_account)
                account = fresh_account

                require_fresh_tick(tick)
                require_live_frames(chart_data, as_of=datetime.now(timezone.utc), validate_contents=False)
                # Save all signals and ticks to DB
                if DB_AVAILABLE:
                    try:
                        # v2.5.137 cycle journal: stage this cycle before
                        # its writes; commit after publication (below).
                        try:
                            cycle_id = begin_cycle()
                        except Exception as exc:
                            warn_rate_limited("server_cycle_begin", f"Cycle journal begin degraded: {exc}")
                        # v2.5.140 (T3): beat the lease periodically for
                        # the whole cycle, not just at phase boundaries —
                        # one long phase must not make a live cycle look
                        # dead. Best-effort: start failure degrades to
                        # the phase beats, never to a failed cycle.
                        if cycle_id:
                            try:
                                cycle_hb = start_cycle_heartbeat(heartbeat_cycle, cycle_id)
                            except Exception as exc:
                                warn_rate_limited("server_cycle_heartbeat_timer", f"Cycle heartbeat timer degraded: {exc}")
                        for sig in all_signals:
                            save_all_signal(sig)
                        save_tick(cur, tick.get("bid",0), tick.get("ask",0), observed_at=tick["time"])
                        _save_best_setups_to_db(all_signals, session_context, tick["time"])
                        resolve_pending_via_ticks(feed)
                    except Exception as exc:
                        warn_rate_limited(
                            "server_scanner_db_write",
                            f"Scanner database write degraded: {exc}",
                        )
                        raise

                # v2.5.139 (T3): heartbeat the staged cycle mid-flight
                # so the journal lease is a real lease — a cycle that
                # takes longer than the lease (300 s) is reaped only
                # when it has actually stopped heartbeating.
                if DB_AVAILABLE and cycle_id:
                    try:
                        heartbeat_cycle(cycle_id)
                    except Exception as exc:
                        warn_rate_limited("server_cycle_heartbeat", f"Cycle journal heartbeat degraded: {exc}")
                require_fresh_tick(tick)
                published={}
                published["price"]      = float(cur)
                # Preserve broker-native quote precision. Presentation layers
                # may round, but the API must not erase executable spread.
                published["bid"]        = float(tick.get("bid", 0) or 0)
                published["ask"]        = float(tick.get("ask", 0) or 0)
                published["spread"]     = float(tick.get("spread", 0) or 0)
                # Availability is separate from the legacy numeric values: the first
                # completed scan has no prior published price to compare against.
                published["change_baseline_known"] = bool(prev_price)
                published["change"]     = round(change, 2)
                published["change_pct"] = round(chg_pct, 3)
                published["timestamp"]  = datetime.now().strftime("%H:%M:%S")
                published["signals"]    = all_signals  # Complete set used by aggregate calculations.
                published["research_context"] = session_context
                published["h1_bias_context"] = h1_bias_context
                published["alligator_context"] = alligator_context
                published["opportunities"] = opportunities
                published["opportunity_events"] = opportunity_events
                published["radar"] = radar.to_dict()
                published["candle_matrix"] = candle_matrix.to_dict()
                published["fib_fvg"] = fib_fvg.to_dict()
                published["fib_fvg_events"] = tracker_snapshot["latest_events"]["events"]
                published["fib_fvg_research"] = fib_research_report
                published["smc_price_action"] = smc_price_action.to_dict()
                published["ma_rsi"] = ma_rsi.to_dict()
                published["gold_intelligence"] = gold_intelligence.to_dict()
                published["ai_export_snapshot"] = export_snapshot
                published["candles"]    = candles_data
                published["account"]    = account
                published["account_identity_sha256"] = session_account_identity
                published["connected"]  = True
                published["scan_count"] = 1
                published["last_scan_epoch"] = time.time()
                published["last_quote_epoch"] = tick["time"].timestamp()
                published["symbol"] = session_symbol
                published["scan_duration_ms"] = round(
                    (time.perf_counter() - cycle_started) * 1000
                )
                published["timeframes_ready"] = fetch_ok
                published["timeframes_requested"] = len(TIMEFRAMES)
                published["error"]      = ""
                _publish_live_cycle(published,terminal_candles)
                if DB_AVAILABLE and cycle_id:
                    try:
                        commit_result = commit_cycle(cycle_id)
                        if commit_result == "committed_after_recovery":
                            # v2.5.146 (FE1 stretch): the cycle had
                            # been reaped as incomplete and finished
                            # after all — fire cycle_recovered on the
                            # FE1 sink. The web app has no --webhook-url
                            # flag; its URL and event selection resolve
                            # from the env vars only (configured_url /
                            # configured_events), so unset means off /
                            # all events, exactly as for the scanner.
                            try:
                                from webhook_alerts import (
                                    configured_events, configured_url,
                                    notify_cycle_recovered)
                                notify_cycle_recovered(
                                    cycle_id,
                                    Path(data_path("scanner.db")).name,
                                    configured_url(),
                                    symbol=session_symbol or "",
                                    events=configured_events(),
                                    process="web")
                            except Exception:
                                pass
                    except Exception as exc:
                        warn_rate_limited("server_cycle_commit", f"Cycle journal commit degraded: {exc}")
                if cycle_hb is not None:
                    cycle_hb.stop()
                    cycle_hb = None
                previous_opportunity_states = next_opportunity_states

                prev_price  = cur
                scan_errors = 0
                if app_stop_event.wait(SCAN_INTERVAL):
                    break

            except KeyboardInterrupt:
                break
            except Exception as e:
                if cycle_hb is not None:
                    cycle_hb.stop()
                    cycle_hb = None
                fib_research_report = {}
                scan_errors += 1
                log.error(f"[Scanner] Error #{scan_errors}: {e}")
                _invalidate_live_state(e)
                # MT5Feed handles terminal loss. Preserve a useful traceback instead
                # of cycling a healthy connection for a data/code/file exception.
                import traceback
                traceback.print_exc()
                if app_stop_event.wait(5):
                    break

    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            feed.disconnect()
        except BaseException as secondary:
            if primary is None:
                raise
            from app_paths import _note_cleanup_failure
            _note_cleanup_failure(primary, secondary, context='Server scanner feed cleanup')


def request_shutdown():
    """Request cooperative shutdown of scanner, exporter, and backtest work."""
    app_stop_event.set()
    bt_cancel_event.set()


def _auto_export_loop():
    while not app_stop_event.wait(3600):
        try:
            auto_export_json()
        except Exception:
            traceback.print_exc()


def start_runtime(lease):
    with runtime_start_lock:
        return _start_runtime_locked(lease)


def _start_runtime_locked(lease):
    """Explicit startup for the CLI or an embedding host; acquire before writes."""
    global runtime_workers, DB_AVAILABLE
    if runtime_workers is not None:
        raise RuntimeError("Runtime has already been initialized")
    lease.acquire()
    workers = None
    try:
        workers = RuntimeWorkers(lease, request_shutdown)
        runtime_workers = workers
        atexit.register(runtime_workers.shutdown)
        if not DB_IMPORTED:
            raise RuntimeError("Database module unavailable; startup blocked")
        if DB_IMPORTED:
            init_db()
            require_research_binding()
            DB_AVAILABLE = True
            # v2.5.137: annotate any cycle a previous crash left staged.
            try:
                recovered = recover_cycles()
                if recovered:
                    log.warning(f"[DB] Marked {recovered} incomplete scan cycle(s) from a previous run")
                    # v2.5.146 (FE1 stretch): the cycle_withheld
                    # webhook event rides the same recovery pass;
                    # env-var config only (see the commit site).
                    # notify never raises and never waits.
                    try:
                        from webhook_alerts import (
                            configured_events, configured_url,
                            notify_cycle_withheld)
                        notify_cycle_withheld(
                            recovered,
                            Path(data_path("scanner.db")).name,
                            configured_url(),
                            events=configured_events(),
                            process="web")
                    except Exception:
                        pass
            except Exception as exc:
                warn_rate_limited("server_cycle_recover", f"Cycle recovery degraded: {exc}")
        startup_audit = AuditLogger(PROJECT_ROOT / (os.environ.get("XAUUSD_AUDIT_LOG") or "data/audit_events.jsonl"))
        recover_zone_tracker(audit_logger=startup_audit)
        if DB_AVAILABLE:
            runtime_workers.start(_auto_export_loop, "research-export")
        runtime_workers.start(scanner_loop, "live-scanner")
        return runtime_workers
    except BaseException as primary:
        from app_paths import _note_cleanup_failure
        # Attempt both cancellation and ownership cleanup even if the first
        # fails. Never close directly while registered workers may still live.
        actions = (request_shutdown, workers.shutdown if workers is not None else lease.close)
        for action in actions:
            try:
                action()
            except BaseException as secondary:
                _note_cleanup_failure(primary, secondary, context="Server startup cleanup")
        raise



# ── Entry point ───────────────────────────────────────────────
ADOPT_LEGACY_RESEARCH = False

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    import argparse
    parser = argparse.ArgumentParser(description="XAUUSD research web scanner")
    parser.add_argument('--adopt-legacy-research-profile', action='store_true',
        help='After reviewing unknown legacy history, back it up and explicitly adopt it into the observed account/symbol scope. Never reassigns an existing owner.')
    ADOPT_LEGACY_RESEARCH = parser.parse_args().adopt_legacy_research_profile
    lease = RuntimeLease(data_path(".scanner_runtime.lock"))
    try:
        lease.acquire()
    except (RuntimeError, OSError) as exc:
        print(f"[STARTUP] {exc}")
        sys.exit(1)
    try:
        workers = start_runtime(lease)
    except Exception as exc:
        print(f"[STARTUP] Runtime initialization blocked: {exc}")
        if database_error_in_chain(exc):
            # v2.5.141 (audit F3): a corrupt/unreadable research DB
            # fails closed and non-destructively (init_db leaves the
            # file untouched); add the recovery guidance to the
            # one-line block message. Semantics unchanged.
            print_database_recovery_guidance(
                data_path("scanner.db"), exc, [
                    "Recovery: with the app stopped, restore a snapshot:",
                    "    python snapshot_cli.py list",
                    "    python snapshot_cli.py restore NAME",
                    "Pre-migration backups (scanner_pre_migration_v*.db) "
                    "also sit beside the database in the data folder.",
                    "See DOCS.html, 'Backups & snapshots'.",
                ])
        sys.exit(1)
    print("=" * 54)
    print(f"  XAUUSD Pattern Scanner — Server v{VERSION}")
    print("=" * 54)
    mt5_status = "OK" if MT5_AVAILABLE else "NOT FOUND — pip install MetaTrader5"
    bt_status  = "OK" if BACKTEST_AVAILABLE else "NOT FOUND"
    print(f"  MT5 module  : {mt5_status}")
    print(f"  Backtest    : {bt_status}")
    print()

    print("  [1] MT5 scanner starting...")
    print("  [2] Web server starting...")
    print()
    print("  Open browser:  http://localhost:5000")
    print("  Backtest:      http://localhost:5000/backtest")
    print()
    print("  Press Ctrl+C to stop.")
    print()

    # Localhost is the safe default because the API includes local research
    # data and database maintenance routes. Set XAUUSD_HOST explicitly only
    # when LAN exposure is intended and protected by the host firewall.
    try:
        app.run(host=os.environ.get("XAUUSD_HOST","127.0.0.1"), port=5000, debug=False,
                use_reloader=False, threaded=True)
    finally:
        primary = sys.exc_info()[1]
        try:
            if not workers.shutdown():
                print("[SHUTDOWN] Workers still active; ownership retained until process exit. Do not start another scanner in this process.")
        except BaseException as secondary:
            if primary is None:
                raise
            from app_paths import _note_cleanup_failure
            _note_cleanup_failure(primary, secondary, context="Server CLI shutdown")
