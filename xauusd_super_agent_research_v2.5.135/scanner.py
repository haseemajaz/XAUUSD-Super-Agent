"""
scanner.py — XAUUSD Pattern Scanner  (v4.0 — Accuracy Upgrade)
================================================================
Changes from v3.x:
  • SignalFilter integrated — HTF bias gate, confidence recal,
    dynamic SL/TP, session filter, dedup
  • Cached HTF data (H1 + H4) validated for live readiness each cycle
  • Signal report shows Grade (A/B/C) not raw %
  • Only A/B grade signals trigger alerts
  • Console output shows MTF confluence bias
"""

import time
import threading
import signal
import sqlite3
import sys
import argparse
import math
from datetime import datetime, timezone, timedelta
from pathlib import Path
from app_paths import (
    PROJECT_ROOT, data_path, print_database_recovery_guidance,
    print_mt5_missing_guidance,
)
from build_info import VERSION
from runtime_lease import RuntimeLease
from cycle_heartbeat import start_cycle_heartbeat
from runtime_workers import scanner_runtime
import atexit
from runtime_identity import require_same_account, validate_identity_digest

try:
    from mt5_feed import MT5Feed
    MT5_AVAILABLE = True
except ImportError:
    # Mirror server.py's guard (v2.5.141, audit F2): the standalone
    # scanner can do nothing without MetaTrader5, so a missing package
    # must produce the one-line guidance in __main__ below, not a raw
    # import traceback at this line.
    MT5Feed = None
    MT5_AVAILABLE = False
from patterns import scan_all, build_market_context
from alerts import AlertDeduplicator, fire_alert
from gui_dashboard import GUIDashboard
from signal_filter import SignalFilter, compute_mtf_confluence, format_signal_report
from risk_manager import RiskConfig, RiskManager, format_trade_plan
from audit_log import AuditLogger
from regime_router import RegimeRouter
from news_gate import NewsGate
from trade_ledger import TradeLedger
from trade_checker import TradeChecker
from candle_logic import evaluate_candle_logics
from data_manager import TIMEFRAME_MINUTES
from strategy_voter import vote
from drift_monitor import DriftMonitor
from health_monitor import HealthMonitor
from playbook_strategies import detect_playbooks
from portfolio_risk import PortfolioRiskConfig, PortfolioRiskGuard
from asian_studies import detect_asian_studies
from candle_matrix import build_candle_matrix, candle_gate, save_candle_matrix
from trade_radar import scan_trade_radar, save_radar
from fib_fvg_analysis import build_fib_fvg_analysis, save_fib_fvg
from fib_fvg_tracker import update_zone_tracker, recover_zone_tracker
from fib_fvg_research import build_fib_fvg_research, save_fib_fvg_research
from smc_price_action import build_smc_price_action, save_smc_price_action
from ma_rsi_analysis import build_ma_rsi_analysis, save_ma_rsi
from analysis_export import build_export_snapshot, save_export_snapshot
from gold_intelligence import (
    build_gold_intelligence,
    load_gold_context,
    save_gold_intelligence,
)
from market_context import (
    multi_timeframe_context,
    session_context,
    volatility_context,
)
from trade_logic import evaluate_trade_logic

DEFAULT_CONFIG = {
    "symbol":           "XAUUSD",
    "timeframes":       ["M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1"],
    "htf_timeframes":   ["H1", "H4", "D1", "W1"],
    "bars":             500,
    "scan_interval":    10,
    "min_confidence":   72.0,
    "min_grade":        "B",
    "alert_sound":      True,
    "alert_desktop":    True,
    "alert_webhook_url": "",
    # None = no --webhook-events flag: all events enabled, or the
    # $XAUUSD_ALERT_WEBHOOK_EVENTS selection when that is set.
    "alert_webhook_events": None,
    "mt5_terminal_path": None,
    "mt5_login":         None,
    "alert_cooldown":   15,
    "risk_pct":         0.50,
    "max_daily_loss_pct": 2.0,
    "max_spread":       0.60,
    "news_calendar":    "data/news_calendar.csv",
    "news_minutes_before": 30,
    "news_minutes_after": 30,
    "news_fail_closed_if_unavailable": False,
    "news_require_coverage": False,
    "news_max_source_age_hours": 24,
    "ledger_path":       "data/super_agent.db",
    "audit_path":        "data/audit_events.jsonl",
    "risk_state_path":   "data/risk_state.json",
    "allow_legacy_profile_binding": False,
    "paper_trade_expiry_hours": 24,
    "min_vote_groups":   2,
    "drift_min_trades":  20,
    "max_open_risk_pct": 1.0,
    "max_weekly_loss_pct": 4.0,
    "max_consecutive_losses": 3,
    "loss_cooldown_hours": 2.0,
    "max_trades_per_session": 2,
    "max_open_trades": 2,
    "enable_asian_studies": False,
    "dashboard":          True,
    "alert_types": {
        "CHART": True, "CANDLE": True, "SR": True,
        "INDICATOR": True, "VOLUME": True,
    }
}


import logging

log = logging.getLogger("xauusd.scanner")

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


class XAUUSDScanner:
    def _validate_runtime_account(self, account):
        if not isinstance(account, dict):
            raise ValueError("A fresh account observation is required")
        identity = validate_identity_digest(account.get("account_identity_sha256"))
        # Validate before float projection and before durable profile binding.
        from research_statistics import finite_number
        equity = finite_number(account.get("equity"), "Account equity")
        if not math.isfinite(equity) or equity <= 0:
            raise ValueError("Fresh account equity must be finite and positive")
        newly_bound = self.ledger.bind_runtime_profile(
            identity, self.feed.symbol,
            allow_legacy=self.cfg["allow_legacy_profile_binding"],
        )
        profile = self.ledger.get_runtime_profile()
        self.risk.bind_account_identity(
            identity, equity, allow_legacy=self.cfg["allow_legacy_profile_binding"],
            allow_initialize=newly_bound and not bool(profile["legacy_adoption"]),
        )
        return identity

    def _flush_audit_outbox(self):
        while self.ledger.drain_audit_outbox(self.audit):
            pass

    def _load_news(self):
        return NewsGate.from_csv(
            self.cfg["news_calendar"],
            minutes_before=self.cfg["news_minutes_before"],
            minutes_after=self.cfg["news_minutes_after"],
            fail_closed_if_unavailable=self.cfg["news_fail_closed_if_unavailable"],
            require_coverage=self.cfg["news_require_coverage"],
            max_source_age_hours=self.cfg["news_max_source_age_hours"],
        )

    def __init__(self, config=None, *, runtime_owner=None):
        self.feed = None
        self.ledger = None
        self.dash = None
        self._resources_closed = False
        self._started = False
        self._start_lock = threading.Lock()
        self._signal_handlers = []
        if runtime_owner is not None:
            # Registered before any resource allocation, so a failed __init__
            # cannot lose the partially built instance or its cleanup state.
            runtime_owner.register_cleanup(self._cleanup_runtime, 'scanner resources and signals')
        try:
            self.cfg   = {**DEFAULT_CONFIG, **(config or {})}
            from strategy_voter import validate_min_groups
            self.cfg["min_vote_groups"] = validate_min_groups(self.cfg["min_vote_groups"])
            for key in ("ledger_path", "audit_path", "risk_state_path", "news_calendar"):
                path = Path(self.cfg[key])
                self.cfg[key] = str((path if path.is_absolute() else PROJECT_ROOT / path).resolve())
            self.feed  = MT5Feed(
                symbol=self.cfg["symbol"],
                terminal=self.cfg["mt5_terminal_path"],
                login=self.cfg["mt5_login"],
            )
            self.dedup = AlertDeduplicator(cooldown_minutes=self.cfg["alert_cooldown"])
            self.dash  = GUIDashboard() if self.cfg["dashboard"] else None
            self.sf    = SignalFilter(
                min_confidence=self.cfg["min_confidence"],
                min_grade=self.cfg["min_grade"],
                max_per_tf_per_side=2,
                dedup_window_min=15,
            )
            self.risk = RiskManager(RiskConfig(
                risk_pct=self.cfg["risk_pct"],
                max_daily_loss_pct=self.cfg["max_daily_loss_pct"],
                max_spread_price=self.cfg["max_spread"],
            ), state_path=self.cfg["risk_state_path"])
            self.audit = AuditLogger(self.cfg["audit_path"])
            recover_zone_tracker(audit_logger=self.audit)
            self.router = RegimeRouter()
            self.news = self._load_news()
            self.ledger = TradeLedger(self.cfg["ledger_path"])
            # v2.5.138 (T3): annotate any cycle a previous scanner crash
            # left staged in the ledger journal (lease-aware: a live
            # peer's in-flight cycle is never reaped). Fully defensive:
            # journal recovery must never fail scanner construction.
            try:
                recovered = self.ledger.recover_cycles()
                if recovered:
                    try:
                        log.warning(f"[Scanner] Marked {recovered} incomplete scan cycle(s) from a previous run")
                    except Exception:
                        pass
                    # v2.5.146 (FE1 stretch): the cycle_withheld webhook
                    # event rides the same recovery pass. Off by
                    # default (no URL configured -> notify returns
                    # False); notify never raises and never waits.
                    try:
                        from webhook_alerts import notify_cycle_withheld
                        notify_cycle_withheld(
                            recovered,
                            Path(self.cfg["ledger_path"]).name,
                            self.cfg.get("alert_webhook_url", ""),
                            symbol=self.cfg.get("symbol", ""),
                            events=self.cfg.get(
                                "alert_webhook_events"))
                    except Exception:
                        pass
            except Exception:
                pass
            self._flush_audit_outbox()
            self.checker = TradeChecker(
                self.ledger, self.cfg["paper_trade_expiry_hours"]
            )
            self.drift = DriftMonitor(
                self.ledger, min_trades=self.cfg["drift_min_trades"]
            )
            self.portfolio_risk = PortfolioRiskGuard(
                self.ledger,
                PortfolioRiskConfig(
                    max_open_risk_pct=self.cfg["max_open_risk_pct"],
                    max_weekly_loss_pct=self.cfg["max_weekly_loss_pct"],
                    max_consecutive_losses=self.cfg["max_consecutive_losses"],
                    loss_cooldown_hours=self.cfg["loss_cooldown_hours"],
                    max_trades_per_session=self.cfg["max_trades_per_session"],
                    max_open_trades=self.cfg["max_open_trades"],
                ),
            )
            self.health = HealthMonitor(
                max_cycle_seconds=max(30, self.cfg["scan_interval"] * 2)
            )
            self._health_counter = 0
            self._running     = False
            self._scan_errors = 0
            self._last_fatal_error = None
            self._stop_reason = None
            self._account     = {}
            self._stop_requested = False
            self._stop_event = threading.Event()

        except BaseException as primary:
            try:
                self._close_resources()
            except BaseException as secondary:
                from app_paths import _note_cleanup_failure
                _note_cleanup_failure(primary, secondary, context="Scanner construction cleanup")
            raise

    def _shutdown(self, *args):
        # Signal handlers request cancellation; never close SQLite or MT5
        # reentrantly while an interrupted scan still owns those resources.
        self._running = False
        self._stop_requested = True

    def _wait_for_stop(self, seconds):
        deadline = time.monotonic() + seconds
        while self._running and not self._stop_requested:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            self._stop_event.wait(min(0.25, remaining))

    def _close_resources(self):
        # Single-use immediately; only confirmed successes are removed from
        # the explicit retry obligation. Diagnostics must not skip resources.
        import traceback
        from app_paths import _note_cleanup_failure
        self._resources_closed = True
        self._running = False
        completed = getattr(self, "_cleanup_completed", None)
        if completed is None:
            completed = self._cleanup_completed = set()
        failures = []
        for name, method in (("feed", "disconnect"), ("ledger", "close"), ("dash", "invalidate")):
            if name in completed:
                continue
            try:
                resource = getattr(self, name, None)
                if resource is not None and (name != "dash" or resource):
                    if name == "dash":
                        resource.invalidate(getattr(self, "_stop_reason", None) or "Scanner stopped")
                    else:
                        getattr(resource, method)()
            except BaseException as error:
                failures.append(error)
                if isinstance(error, Exception):
                    try:
                        traceback.print_exc()
                    except BaseException as diagnostic:
                        _note_cleanup_failure(error, diagnostic, context="Scanner cleanup traceback")
                        if not isinstance(diagnostic, Exception):
                            failures.append(diagnostic)
            else:
                completed.add(name)
        # Retain the established False-on-ordinary-cleanup-failure contract,
        # but never turn a cleanup-only cancellation/exit into success.
        interrupts = [error for error in failures if not isinstance(error, Exception)]
        if interrupts:
            primary = interrupts[0]
            for error in failures:
                if error is not primary:
                    _note_cleanup_failure(primary, error, context="Scanner resource cleanup")
            raise primary
        return completed == {"feed", "ledger", "dash"}

    def _install_signal_handlers(self):
        # Embedded background starts must not mutate process-wide handlers.
        if threading.current_thread() is not threading.main_thread():
            return
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous = signal.getsignal(signum)
            self._signal_handlers.append((signum, previous))
            signal.signal(signum, self._shutdown)

    def _restore_signal_handlers(self):
        import traceback
        from app_paths import _note_cleanup_failure
        handlers, self._signal_handlers = self._signal_handlers, []
        failed = []
        interrupts = []
        for signum, previous in reversed(handlers):
            try:
                # Do not overwrite a replacement deliberately installed by a host.
                if signal.getsignal(signum) == self._shutdown:
                    signal.signal(signum, previous)
            except BaseException as error:
                failed.append((signum, previous))
                if not isinstance(error, Exception):
                    interrupts.append(error)
                else:
                    try:
                        traceback.print_exc()
                    except BaseException as diagnostic:
                        _note_cleanup_failure(error, diagnostic, context="Signal restoration traceback")
                        if not isinstance(diagnostic, Exception):
                            interrupts.append(diagnostic)
        # Failed restores remain available for explicit retry in install order.
        self._signal_handlers = list(reversed(failed))
        if interrupts:
            primary = interrupts[0]
            for error in interrupts[1:]:
                _note_cleanup_failure(primary, error, context="Signal restoration")
            raise primary

    def _cleanup_runtime(self):
        """Disposal gate used by the owner after the scanner body has ended."""
        from app_paths import _note_cleanup_failure
        failures = []
        complete = True
        for action in (self._restore_signal_handlers, self._close_resources):
            try:
                if action() is False:
                    complete = False
            except BaseException as error:
                failures.append(error)
        if failures:
            primary = failures[0]
            for error in failures[1:]:
                _note_cleanup_failure(primary, error, context='Scanner disposal')
            raise primary
        return complete and not self._signal_handlers

    def start(self):
        with self._start_lock:
            if self._started or self._resources_closed:
                raise RuntimeError("Scanner instances are single-use; construct a new instance")
            self._started = True
        from app_paths import _note_cleanup_failure
        primary = None
        try:
            self._install_signal_handlers()
            return self._start_loop()
        except BaseException as error:
            primary = error
            raise
        finally:
            cleanup_error = None
            for action in (self._restore_signal_handlers, self._close_resources):
                try:
                    if action() is False:
                        raise RuntimeError('Scanner cleanup incomplete; ownership must be retained')
                    if action == self._restore_signal_handlers and getattr(self, '_signal_handlers', ()):
                        raise RuntimeError('Signal restoration incomplete; explicit cleanup retry required')
                except BaseException as secondary:
                    if primary is not None:
                        _note_cleanup_failure(primary, secondary, context="Scanner start cleanup")
                    elif cleanup_error is None:
                        cleanup_error = secondary
                    else:
                        _note_cleanup_failure(cleanup_error, secondary, context="Scanner start cleanup")
            if cleanup_error is not None:
                raise cleanup_error

    def _start_loop(self):
        print("=" * 60)
        print(f"  XAUUSD Super Agent  —  Research v{VERSION}")
        print(f"  Symbol    : {self.cfg['symbol']}")
        print(f"  Timeframes: {', '.join(self.cfg['timeframes'])}")
        print(f"  HTF Gate  : {', '.join(self.cfg['htf_timeframes'])} (bias filter active)")
        print(f"  Min Conf  : {self.cfg['min_confidence']}%  Min Grade: {self.cfg['min_grade']}")
        print(f"  Interval  : {self.cfg['scan_interval']}s")
        print("=" * 60)
        if not self.feed.connect():
            print("[ERROR] Could not connect to MT5.")
            raise RuntimeError("Could not connect to MT5; check terminal/account before restarting")
        self._account = self.feed.get_account()
        if self.dash:
            try:
                self.dash.start()
            except RuntimeError as exc:
                print(f"[Dashboard] {exc}; continuing in console mode.")
                self.dash = None
            else:
                print("[Scanner] GUI window launched. Scanning...")
        else:
            print("[Scanner] Minimal console mode. Scanning...")
        if self._stop_requested or self._stop_event.is_set():
            return
        self._running = True
        self._loop()

    def _fetch_htf_data(self):
        htf_dfs = {}
        for tf in self.cfg["htf_timeframes"]:
            df = self.feed.get_ohlcv(tf, bars=300)
            # Collection is side-effect free until the account is rechecked.
            htf_dfs[tf] = df if (df is not None and len(df) >= 50) else None
        return htf_dfs

    def _record_latest_candle(self, tf, df):
        """Persist every newly observed closed candle and every candle rule."""
        if tf not in TIMEFRAME_MINUTES or df is None or len(df) == 0:
            return
        open_time = df.index[-1]
        close_time = open_time + timedelta(
            minutes=TIMEFRAME_MINUTES[tf]
        )
        self.ledger.record_candle(
            self.feed.symbol,
            tf,
            open_time,
            close_time,
            df.iloc[-1],
            evaluate_candle_logics(df),
        )
        self.health.candle(tf, open_time)

    def _loop(self):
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
        from runtime_identity import require_fresh_tick
        htf_refresh = 0
        htf_dfs = {}
        fib_research_report = {}
        cycle_hb = None  # v2.5.140 periodic journal heartbeat timer

        while self._running and not getattr(self, "_stop_requested", False):
            try:
                t0   = time.time()
                self._flush_audit_outbox()
                account_before = self.feed.get_account()
                tick = self.feed.get_tick()
                if not tick:
                    if getattr(self, "dash", None):
                        self.dash.invalidate("Broker quote unavailable")
                    self.health.error()
                    self._scan_errors += 1
                    (self._wait_for_stop(3) if hasattr(self, "_wait_for_stop") else time.sleep(3))
                    continue
                account_after = self.feed.get_account()
                require_same_account(account_before, account_after)
                self._validate_runtime_account(account_after)
                self._account = account_after
                if tick.get("symbol") != self.feed.symbol:
                    raise ValueError("Tick symbol changed during account/quote observation")
                if tick.get("time") is None:
                    raise ValueError("Live feed tick requires a broker timestamp")
                require_fresh_tick(tick)
                self.health.tick(tick["time"])
                # v2.5.138 (T3): journal this cycle in the ledger before
                # its writes; committed at the end of the iteration.
                # Journal failures degrade to a warning, never block scans.
                cycle_id = None
                try:
                    cycle_id = self.ledger.begin_cycle()
                except Exception as exc:
                    log.warning(f"[Scanner] Cycle journal begin degraded: {exc}")
                # v2.5.140 (T3): periodic lease heartbeat for the whole
                # cycle (best-effort; failure degrades to phase beats).
                if cycle_id:
                    try:
                        cycle_hb = start_cycle_heartbeat(self.ledger.heartbeat_cycle, cycle_id)
                    except Exception as exc:
                        log.warning(f"[Scanner] Cycle heartbeat timer degraded: {exc}")
                checker_events = self.checker.check_tick(tick)
                for trade_id, action in checker_events:
                    if action != "MONITOR":
                        log.info(f"[TradeChecker] Trade #{trade_id}: {action}")
                self._flush_audit_outbox()
                # v2.5.139 (T3): heartbeat the staged cycle per phase
                # so the journal lease is a real lease, not an age
                # limit — a long cycle stays unreaped while it works.
                if cycle_id:
                    try:
                        self.ledger.heartbeat_cycle(cycle_id)
                    except Exception as exc:
                        log.warning(f"[Scanner] Cycle journal heartbeat degraded: {exc}")

                htf_refresh += 1
                if htf_refresh >= 6 or not htf_dfs:
                    htf_dfs     = self._fetch_htf_data()
                    htf_refresh = 0

                # Scan
                raw_results = {}
                ctx_map     = {}
                scan_dfs    = fetch_frames(
                    self.feed, self.cfg["timeframes"],
                    bars=self.cfg["bars"], min_bars=50,
                    as_of=tick["time"], builders=engine_builders,
                )
                for tf in self.cfg["timeframes"]:
                    df = scan_dfs.get(tf)
                    if df is None:
                        raw_results[tf] = []
                        continue
                    raw_results[tf] = (
                        scan_all(df, tf) + detect_playbooks(df, tf)
                        + (
                            detect_asian_studies(df, tf)
                            if self.cfg["enable_asian_studies"] else []
                        )
                    )
                    ctx_map[tf]     = build_market_context(df, tf)

                require_same_account(self._account, self.feed.get_account())
                self._validate_runtime_account(self._account)
                required = list(dict.fromkeys(self.cfg["timeframes"] + self.cfg["htf_timeframes"]))
                require_live_frames({**htf_dfs, **scan_dfs}, as_of=tick["time"], required=required)
                for tf, df in {**htf_dfs, **scan_dfs}.items():
                    self._record_latest_candle(tf, df)

                # Build the shared point-in-time packets (scan_engine).
                all_candle_frames = {**htf_dfs, **scan_dfs}
                packets = build_research_packets(
                    all_candle_frames, timeframes=required,
                    as_of=tick.get("time") or datetime.now(timezone.utc),
                    fib_research_report=fib_research_report,
                    audit_logger=self.audit,
                    gold_context_path="data/gold_context.csv",
                    builders=engine_builders,
                )
                candle_matrix = packets.candle_matrix
                fib_research_report = packets.fib_research_report

                # Filter
                filtered, htf_bias, regime, kz_active, kz_name = \
                    self.sf.process(raw_results, htf_dfs, as_of=tick["time"], apply_dedup=False)
                filtered, route_reasons = self.router.filter_results(
                    filtered, regime
                )
                vote_result = vote(
                    filtered, min_groups=self.cfg["min_vote_groups"]
                )
                self.news = self._load_news()
                news_decision = self.news.evaluate(datetime.now(timezone.utc))

                confluence = compute_mtf_confluence(filtered, htf_bias)
                self._print_status(tick, htf_bias, regime, kz_active, kz_name, confluence)
                require_same_account(self._account, self.feed.get_account())
                require_fresh_tick(tick)
                live_readiness = compute_live_readiness(
                    all_candle_frames, required=required,
                    builders=engine_builders
                )
                export_snapshot = build_shared_export_snapshot(
                    symbol=self.feed.symbol,
                    frames=all_candle_frames,
                    filtered=filtered,
                    packets=packets, builders=engine_builders,
                    source_metadata={
                        **self.feed.get_source_identity(),
                        "account_identity_sha256": self._account["account_identity_sha256"],
                        "broker": self._account.get("broker"),
                        "server": self._account.get("server"),
                        "symbol": self.feed.symbol,
                    },
                )
                export_snapshot["live_readiness"] = live_readiness
                save_shared_export_snapshot(export_snapshot, builders=engine_builders)

                # Alert grade A/B only
                for tf, patterns in filtered.items():
                    for p in patterns:
                        if p.signal not in {"BUY", "SELL"}:
                            continue
                        if getattr(p, "_grade", "C") in ("A", "B"):
                            if self.dedup.can_alert(p):
                                candle_allowed, candle_reason = candle_gate(
                                    candle_matrix, p.signal, p.timeframe
                                )
                                if not candle_allowed:
                                    self.audit.write("candle_matrix_block", {
                                        "pattern": p.name,
                                        "timeframe": p.timeframe,
                                        "reason": candle_reason,
                                        "matrix": candle_matrix.to_dict(),
                                    })
                                    continue
                                if vote_result.side != p.signal:
                                    self.audit.write("vote_block", {
                                        "pattern": p.name,
                                        "timeframe": p.timeframe,
                                        "signal": p.signal,
                                        "vote": vars(vote_result),
                                    })
                                    print(
                                        f"VOTE GATE: BLOCKED {p.signal} "
                                        f"— {vote_result.reason}"
                                    )
                                    continue
                                drift = self.drift.evaluate(p.name)
                                if drift.quarantined:
                                    self.audit.write("drift_quarantine", {
                                        "pattern": p.name,
                                        "timeframe": p.timeframe,
                                        "drift": vars(drift),
                                    })
                                    print(
                                        f"DRIFT GATE: BLOCKED {p.name} "
                                        f"— {drift.reason}"
                                    )
                                    continue
                                if news_decision.blocked:
                                    self.audit.write("news_block", {
                                        "pattern": p.name,
                                        "timeframe": p.timeframe,
                                        "reason": news_decision.reason,
                                        "minutes_to_event": news_decision.minutes_to_event,
                                    })
                                    print(
                                        f"NEWS GATE: BLOCKED {p.signal} {p.timeframe} "
                                        f"— {news_decision.reason}"
                                    )
                                    continue
                                direction = (
                                    "LONG" if p.signal == "BUY" else "SHORT"
                                )
                                logic_decision = evaluate_trade_logic(
                                    p,
                                    vote_result=vote_result,
                                    news_decision=news_decision,
                                    session=session_context(
                                        tick.get("time")
                                        or datetime.now(timezone.utc)
                                    ),
                                    volatility=volatility_context(
                                        all_candle_frames.get("H1")
                                        if all_candle_frames.get("H1")
                                        is not None
                                        else all_candle_frames.get(tf)
                                    ),
                                    mtf=multi_timeframe_context(
                                        all_candle_frames, direction
                                    ),
                                    spread=float(
                                        tick.get("spread", 0) or 0
                                    ),
                                    atr=float(regime.get("atr", 0) or 0),
                                    data_age_seconds=max(
                                        0.0,
                                        (
                                            datetime.now(timezone.utc)
                                            - (
                                                tick.get("time")
                                                or datetime.now(timezone.utc)
                                            )
                                        ).total_seconds(),
                                    ),
                                    max_data_age_seconds=max(
                                        30.0,
                                        float(
                                            self.cfg["scan_interval"]
                                        ) * 3,
                                    ),
                                    bar_closed=True,
                                    require_calibration=False,
                                )
                                if logic_decision.status == "BLOCKED":
                                    self.audit.write(
                                        "trade_logic_block",
                                        {
                                            "pattern": p.name,
                                            "timeframe": p.timeframe,
                                            "decision": (
                                                logic_decision.to_dict()
                                            ),
                                        },
                                    )
                                    print(
                                        f"TRADE LOGIC: BLOCKED {p.signal} "
                                        f"{p.timeframe} — "
                                        f"{'; '.join(logic_decision.blockers)}"
                                    )
                                    continue
                                fresh_account = self.feed.get_account()
                                require_same_account(self._account, fresh_account)
                                self._validate_runtime_account(fresh_account)
                                self._account = fresh_account
                                plan = self.risk.build_plan(
                                    p,
                                    symbol=self.feed.symbol,
                                    equity=float(self._account.get("equity", 0) or 0),
                                    spread=float(tick.get("spread", 0) or 0),
                                    symbol_spec=self.feed.get_symbol_spec(),
                                )
                                portfolio_decision = self.portfolio_risk.evaluate(
                                    plan
                                )
                                print(format_signal_report(p, htf_bias, regime,
                                                           kz_active, kz_name))
                                print(format_trade_plan(plan))
                                decision_context = {
                                    "runtime_profile": {
                                        "account_identity_sha256": self._account["account_identity_sha256"],
                                        "symbol": self.feed.symbol,
                                    },
                                    "htf_bias": htf_bias,
                                    "regime": regime,
                                    "killzone_active": kz_active,
                                    "killzone_name": kz_name,
                                    "mtf_confluence": confluence,
                                    "spread": tick.get("spread"),
                                    "news_gate": {
                                        "blocked": news_decision.blocked,
                                        "reason": news_decision.reason,
                                        "source_available": news_decision.source_available,
                                        "coverage_required": self.cfg["news_require_coverage"],
                                    },
                                    "regime_route": [
                                        x for x in route_reasons
                                        if x["pattern"] == p.name
                                        and x["timeframe"] == p.timeframe
                                    ],
                                    "strategy_vote": vars(vote_result),
                                    "drift": vars(drift),
                                    "portfolio_risk": vars(portfolio_decision),
                                    "trade_logic": logic_decision.to_dict(),
                                }
                                from runtime_identity import require_fresh_tick
                                require_fresh_tick(tick)
                                signal_id = self.ledger.record_signal(
                                    self.feed.symbol, p, plan, decision_context, live_tick=tick
                                )
                                if not plan.approved or not portfolio_decision.allowed:
                                    decision_context["paper_admission"] = {
                                        "admitted": False,
                                        "reason": portfolio_decision.reason,
                                    }
                                    self._flush_audit_outbox()
                                    print(
                                        "PORTFOLIO GATE: BLOCKED — "
                                        f"{portfolio_decision.reason}"
                                    )
                                    continue
                                require_same_account(self._account, self.feed.get_account())
                                require_fresh_tick(tick)
                                admission = self.ledger.admit_paper_trade(
                                    signal_id, self.feed.symbol, p, plan,
                                    portfolio_guard=self.portfolio_risk,
                                )
                                self._flush_audit_outbox()
                                trade_id = admission.trade_id
                                if trade_id:
                                    require_fresh_tick(tick)
                                    self.dedup.register(p)
                                    fire_alert(
                                        p,
                                        sound=self.cfg["alert_sound"],
                                        desktop=self.cfg["alert_desktop"],
                                        webhook_url=self.cfg.get("alert_webhook_url", ""),
                                        webhook_events=self.cfg.get(
                                            "alert_webhook_events"),
                                        symbol=self.feed.symbol,
                                        trade_id=trade_id,
                                    )
                                    print(
                                        f"[TradeLedger] Opened paper trade "
                                        f"#{trade_id} for tracking"
                                    )
                                else:
                                    log.warning("[TradeLedger] Paper open was not admitted")

                require_fresh_tick(tick)
                if self.dash:
                    self.dash.update(tick, filtered, self._account, ctx_map)

                elapsed = time.time() - t0
                self.health.cycle(elapsed)
                if cycle_id:
                    try:
                        self.ledger.heartbeat_cycle(cycle_id)
                    except Exception as exc:
                        log.warning(f"[Scanner] Cycle journal heartbeat degraded: {exc}")
                    try:
                        commit_result = self.ledger.commit_cycle(cycle_id)
                        if commit_result == "committed_after_recovery":
                            # v2.5.146 (FE1 stretch): this cycle had
                            # been reaped as incomplete and finished
                            # after all — the cycle_recovered webhook
                            # event. The transition happens once per
                            # cycle, so no dedupe is needed; notify
                            # never raises and never waits.
                            try:
                                from webhook_alerts import (
                                    notify_cycle_recovered)
                                notify_cycle_recovered(
                                    cycle_id,
                                    Path(self.cfg["ledger_path"]).name,
                                    self.cfg.get("alert_webhook_url", ""),
                                    symbol=self.cfg.get("symbol", ""),
                                    events=self.cfg.get(
                                        "alert_webhook_events"))
                            except Exception:
                                pass
                    except Exception as exc:
                        log.warning(f"[Scanner] Cycle journal commit degraded: {exc}")
                if cycle_hb is not None:
                    cycle_hb.stop()
                    cycle_hb = None
                self._health_counter += 1
                if self._health_counter >= 60:
                    health = self.health.snapshot()
                    self.audit.write("health_snapshot", health)
                    if not health["healthy"]:
                        log.warning(f"[Health] WARNING: {', '.join(health['issues'])}")
                    self._health_counter = 0
                (self._wait_for_stop(max(0.5, self.cfg["scan_interval"] - elapsed)) if hasattr(self, "_wait_for_stop") else time.sleep(max(0.5, self.cfg["scan_interval"] - elapsed)))
                self._scan_errors = 0

            except KeyboardInterrupt:
                self._shutdown()
            except Exception as e:
                if cycle_hb is not None:
                    cycle_hb.stop()
                    cycle_hb = None
                from trade_ledger import LedgerUnavailableError
                from sqlite_resources import note_sqlite_failure
                # Bind to a regular local: the exception variable `e` is
                # cleared when the except block exits and is not a valid
                # closure capture for nested helpers (ruff F821).
                fatal_error = e
                htf_dfs = {}
                fib_research_report = {}
                fatal_reason = None
                diagnostic_failed = False
                try:
                    reason = getattr(getattr(self, "ledger", None), "unavailable_reason", None)
                    if reason is not None:
                        if not isinstance(reason, str) or not reason:
                            raise RuntimeError("Invalid ledger availability status")
                        fatal_reason = reason
                except BaseException as secondary:
                    note_sqlite_failure(e, 'ledger status', secondary, context='Scanner diagnostics')
                    fatal_reason = 'Ledger availability cannot be established; restart and inspect persisted state'
                if isinstance(e, LedgerUnavailableError):
                    fatal_reason = fatal_reason or 'Ledger unavailable; restart and inspect persisted state'

                def mark_stopped():
                    # Set flags before diagnostics: secondary failures cannot
                    # allow another cycle or disguise fatal quarantine as retry.
                    self._running = False
                    self._stop_requested = True
                    self._last_fatal_error = fatal_error
                    self._stop_reason = fatal_reason or "Failure diagnostics unavailable; restart required"
                    try:
                        event = getattr(self, '_stop_event', None)
                        if event is not None:
                            event.set()
                    except BaseException as secondary:
                        note_sqlite_failure(fatal_error, 'stop event', secondary, context='Scanner diagnostics')

                if fatal_reason:
                    mark_stopped()
                try:
                    if getattr(self, "dash", None):
                        self.dash.invalidate(e)
                except BaseException as secondary:
                    note_sqlite_failure(e, 'dashboard invalidation', secondary, context='Scanner diagnostics')
                    diagnostic_failed = True
                try:
                    self.health.error()
                except BaseException as secondary:
                    note_sqlite_failure(e, 'health reporting', secondary, context='Scanner diagnostics')
                    diagnostic_failed = True
                self._scan_errors += 1
                try:
                    log.error(f"[Scanner] Error #{self._scan_errors}: {e}")
                    if fatal_reason:
                        log.critical(f"[Scanner] FATAL: {fatal_reason}")
                    elif diagnostic_failed:
                        log.critical("[Scanner] FATAL: Failure diagnostics unavailable; restart required")
                    # Ordinary validation/filesystem errors never force SDK reconnect.
                    import traceback
                    traceback.print_exc()
                except BaseException as secondary:
                    note_sqlite_failure(e, 'console reporting', secondary, context='Scanner diagnostics')
                    diagnostic_failed = True
                if fatal_reason or diagnostic_failed:
                    if not fatal_reason:
                        mark_stopped()
                    # Propagate the ORIGINAL error so start() unwinds resources
                    # and a CLI launch cannot claim successful completion.
                    raise
                (self._wait_for_stop(5) if hasattr(self, "_wait_for_stop") else time.sleep(5))

    def _print_status(self, tick, htf_bias, regime, kz_active, kz_name, confluence):
        now_pkt = datetime.now().strftime("%H:%M:%S")
        price   = tick.get("bid", 0) if isinstance(tick, dict) else float(tick)
        kz_str  = f"✅{kz_name}" if kz_active else "—"
        print(
            f"[{now_pkt}] ${price:.2f} | "
            f"Bias={confluence.get('bias','?')} "
            f"({confluence.get('buy',0)}B/{confluence.get('sell',0)}S) | "
            f"HTF={htf_bias['bias']}({htf_bias['strength']}) | "
            f"Regime={regime.get('name','?')} | KZ={kz_str}"
        )


def parse_args():
    p = argparse.ArgumentParser(description="XAUUSD Pattern Scanner v4.0")
    # v2.5.171 (audit L1): the numeric/enum args are validated at the
    # boundary, here, with argparse type= validators (exit 2, usage
    # error) — the same shape parse_args already uses for
    # --webhook-url/--webhook-events. The downstream validators raise
    # good ValueErrors (SignalFilter min_confidence [0,100] and
    # min_grade A/B/C/D/X; RiskManager risk_pct / max_daily_loss_pct /
    # max_spread; MT5Feed nonempty symbol and bars > 0;
    # AlertDeduplicator cooldown > 0), but __main__ catches only
    # sqlite3.DatabaseError around XAUUSDScanner(...).start(), so on
    # a Windows machine with MT5 present an out-of-range flag
    # surfaced as a raw ValueError traceback. Validating here fires
    # before the MT5-missing gate, so the refusal is identical on
    # Windows and on this box. --interval 0/-5 and --tfs "" have no
    # validator anywhere downstream, so they are validated here too.
    # The bounds mirror the downstream validators exactly: risk_pct
    # and max_daily_loss_pct are (0, 100] (RiskManager rejects 0),
    # min_confidence is [0, 100], max_spread is >= 0, cooldown /
    # bars / interval are positive integers. These closures are
    # defined inside parse_args so the standalone-exec harness
    # (test_v2516) keeps working: it execs only this function.
    import math

    def _positive_int(value, label):
        try:
            parsed = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError(
                f"{label} must be a positive integer, got {value!r}")
        if parsed <= 0:
            raise argparse.ArgumentTypeError(
                f"{label} must be a positive integer, got {value!r}")
        return parsed

    def _bounded_float(value, label, low, high,
                       low_inclusive=True, high_inclusive=True):
        try:
            parsed = float(value)
        except ValueError:
            raise argparse.ArgumentTypeError(
                f"{label} must be a number, got {value!r}")
        if not math.isfinite(parsed):
            raise argparse.ArgumentTypeError(
                f"{label} must be a finite number, got {value!r}")
        if (parsed < low or (parsed == low and not low_inclusive)
                or parsed > high or (parsed == high and not high_inclusive)):
            if high == math.inf:
                raise argparse.ArgumentTypeError(
                    f"{label} must be at least {low}, got {value!r}")
            raise argparse.ArgumentTypeError(
                f"{label} must be in "
                f"{'[' if low_inclusive else '('}{low}, {high}"
                f"{']' if high_inclusive else ')'}, got {value!r}")
        return parsed

    def _nonempty_string(value, label):
        if not value.strip():
            raise argparse.ArgumentTypeError(
                f"{label} must be a nonempty string")
        return value

    def _timeframe_list(value):
        parts = [part.strip() for part in value.split(",")]
        if not value.strip() or any(not part for part in parts):
            raise argparse.ArgumentTypeError(
                "--tfs must be a nonempty comma-separated list of "
                f"timeframes, got {value!r}")
        return value

    p.add_argument("--symbol",     default="XAUUSD",
                   type=lambda v: _nonempty_string(v, "--symbol"))
    p.add_argument("--tfs",        default="M1,M5,M15,H1",
                   type=_timeframe_list)
    p.add_argument("--htftfs",     default="H1,H4")
    p.add_argument("--interval",   default=10,
                   type=lambda v: _positive_int(v, "--interval"))
    p.add_argument("--minconf",    default=72,
                   type=lambda v: _bounded_float(v, "--minconf", 0, 100))
    p.add_argument("--mingrade",   default="B",
                   choices=["A", "B", "C", "D", "X"])
    p.add_argument("--cooldown",   default=15,
                   type=lambda v: _positive_int(v, "--cooldown"))
    p.add_argument("--no-sound",   action="store_true")
    p.add_argument("--no-desktop", action="store_true")
    # Local import: parse_args is exec'd standalone by suite harnesses
    # with a fixed global surface, so the env default is resolved here
    # rather than through a module-level name.
    from webhook_alerts import configured_url as _webhook_default
    from webhook_alerts import (
        parse_event_selection as _parse_webhook_events)
    from webhook_alerts import (
        parse_webhook_url_arg as _parse_webhook_url)

    def _webhook_url_arg(value):
        # Load-time validation parity (v2.5.151 Bundle A): an
        # explicit undeliverable URL is a usage error (exit 2)
        # here, not a surprise at the first delivery attempt.
        # An explicit "" is the documented off switch overriding
        # $XAUUSD_ALERT_WEBHOOK_URL. The error never echoes the
        # URL (its path may hold a secret token).
        try:
            return _parse_webhook_url(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc))

    def _webhook_events_arg(value):
        # Fail fast at the command line: an unknown/empty/
        # duplicated event name is a usage error (exit 2), never
        # a silently widened or narrowed selection. The env-var
        # form cannot fail fast, so it logs a configuration
        # error and leaves every event off instead.
        try:
            return _parse_webhook_events(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc))

    p.add_argument("--webhook-url", default=_webhook_default(),
                   type=_webhook_url_arg, metavar="URL",
                   help="POST webhook events (setup_admitted, "
                        "cycle_withheld, cycle_recovered) to this URL "
                        "(default: $XAUUSD_ALERT_WEBHOOK_URL, or off; "
                        "an explicit empty value --webhook-url \"\" "
                        "turns webhook alerts off even when the "
                        "environment variable is set)")
    p.add_argument("--webhook-events", default=None,
                   type=_webhook_events_arg, metavar="LIST",
                   help="Comma-separated webhook events to enable: "
                        "setup_admitted, cycle_withheld, "
                        "cycle_recovered (default: "
                        "$XAUUSD_ALERT_WEBHOOK_EVENTS, or all events "
                        "when a URL is configured)")
    p.add_argument("--webhook-test", action="store_true",
                   help="Send one labelled webhook_test ping to the "
                        "configured webhook URL and exit (0 "
                        "delivered, 1 delivery failed, 2 no/"
                        "undeliverable URL); does not start the "
                        "scanner or connect to MT5, and is not "
                        "gated by --webhook-events")
    # v2.5.147 (Bundle B): per-instance terminal/account selection
    # for multi-instance runs. CLI + config only — deliberately no
    # environment-variable defaults: per-instance settings inherited
    # from a shared environment are exactly the failure mode the
    # multi-instance recipe warns about for the webhook URL, so each
    # instance states its terminal on its own command line.
    p.add_argument("--terminal", default=None,
                   help="Path to the MT5 terminal executable "
                        "(terminal64.exe) this instance attaches to "
                        "(default: the already-running terminal)")
    p.add_argument("--login", default=None, type=int,
                   help="Assert the MT5 account login this instance "
                        "must run on; startup refuses a terminal "
                        "logged in to a different account (default: "
                        "the terminal's logged-in account)")
    p.add_argument("--no-dashboard", action="store_true")
    p.add_argument("--bars",       default=500,
                   type=lambda v: _positive_int(v, "--bars"))
    p.add_argument("--risk-pct",   default=0.50,
                   type=lambda v: _bounded_float(
                       v, "--risk-pct", 0, 100, low_inclusive=False),
                   help="Advisory risk per trade as %% of equity")
    p.add_argument("--max-daily-loss-pct", default=2.0,
                   type=lambda v: _bounded_float(
                       v, "--max-daily-loss-pct", 0, 100,
                       low_inclusive=False))
    p.add_argument("--max-spread", default=0.60,
                   type=lambda v: _bounded_float(v, "--max-spread", 0, math.inf),
                   help="Maximum XAUUSD spread in price units")
    p.add_argument("--news-calendar", default="data/news_calendar.csv")
    p.add_argument("--news-before", default=30, type=int)
    p.add_argument("--news-after", default=30, type=int)
    p.add_argument("--ledger", default="data/super_agent.db")
    p.add_argument("--audit-log", default="data/audit_events.jsonl")
    p.add_argument("--risk-state", default="data/risk_state.json")
    p.add_argument("--adopt-legacy-profile", action="store_true",
                   help="One-time adoption only after verifying account, paths, and backups")
    p.add_argument("--news-fail-closed", action="store_true")
    p.add_argument("--news-require-coverage", action="store_true")
    p.add_argument("--news-max-source-age-hours", default=24, type=float)
    p.add_argument("--paper-expiry-hours", default=24, type=int)
    p.add_argument("--min-vote-groups", default=2, type=int)
    p.add_argument("--drift-min-trades", default=20, type=int)
    p.add_argument("--max-open-risk-pct", default=1.0, type=float)
    p.add_argument("--max-weekly-loss-pct", default=4.0, type=float)
    p.add_argument("--max-consecutive-losses", default=3, type=int)
    p.add_argument("--loss-cooldown-hours", default=2.0, type=float)
    p.add_argument("--max-trades-per-session", default=2, type=int)
    p.add_argument("--max-open-trades", default=2, type=int)
    p.add_argument(
        "--enable-asian-studies", action="store_true",
        help="Enable experimental Japanese/ChanLun candidate strategies",
    )
    return p.parse_args()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args   = parse_args()
    if args.webhook_test:
        # v2.5.150 (Bundle D): explicit opt-in test ping. Runs
        # before the MT5 check and the runtime lease on purpose:
        # verifying a webhook receiver must not require the
        # scanner, a terminal, or a free lease.
        from webhook_alerts import run_webhook_test
        sys.exit(run_webhook_test(args.webhook_url,
                                  events=args.webhook_events))
    if not MT5_AVAILABLE:
        # v2.5.141 (audit F2): the same guidance the web server's
        # banner prints; the standalone scanner cannot run at all
        # without the MetaTrader5 package, so it exits here.
        print_mt5_missing_guidance()
        sys.exit(1)
    config = {
        "symbol":          args.symbol,
        "timeframes":      args.tfs.split(","),
        "htf_timeframes":  args.htftfs.split(","),
        "scan_interval":   args.interval,
        "min_confidence":  args.minconf,
        "min_grade":       args.mingrade,
        "alert_cooldown":  args.cooldown,
        "alert_sound":     not args.no_sound,
        "alert_desktop":   not args.no_desktop,
        "alert_webhook_url": args.webhook_url,
        "alert_webhook_events": args.webhook_events,
        "mt5_terminal_path": args.terminal,
        "mt5_login":         args.login,
        "dashboard":       not args.no_dashboard,
        "bars":            args.bars,
        "risk_pct":        args.risk_pct,
        "max_daily_loss_pct": args.max_daily_loss_pct,
        "max_spread":      args.max_spread,
        "news_calendar":   args.news_calendar,
        "news_minutes_before": args.news_before,
        "news_minutes_after": args.news_after,
        "ledger_path":      args.ledger,
        "audit_path":       args.audit_log,
        "risk_state_path":  args.risk_state,
        "allow_legacy_profile_binding": args.adopt_legacy_profile,
        "news_fail_closed_if_unavailable": args.news_fail_closed,
        "news_require_coverage": args.news_require_coverage,
        "news_max_source_age_hours": args.news_max_source_age_hours,
        "paper_trade_expiry_hours": args.paper_expiry_hours,
        "min_vote_groups":  args.min_vote_groups,
        "drift_min_trades": args.drift_min_trades,
        "max_open_risk_pct": args.max_open_risk_pct,
        "max_weekly_loss_pct": args.max_weekly_loss_pct,
        "max_consecutive_losses": args.max_consecutive_losses,
        "loss_cooldown_hours": args.loss_cooldown_hours,
        "max_trades_per_session": args.max_trades_per_session,
        "max_open_trades": args.max_open_trades,
        "enable_asian_studies": args.enable_asian_studies,
    }
    lease = RuntimeLease(data_path(".scanner_runtime.lock"))
    try:
        lease.acquire()
    except (RuntimeError, OSError) as exc:
        print(f"[STARTUP] {exc}")
        sys.exit(1)
    with scanner_runtime(lease, register_exit=atexit.register) as owner:
        try:
            XAUUSDScanner(config=config, runtime_owner=owner).start()
        except sqlite3.DatabaseError as exc:
            # v2.5.141 (audit F3): a corrupt/unreadable ledger DB fails
            # closed and non-destructively (TradeLedger construction
            # leaves the file untouched); replace the raw traceback
            # with the recovery guidance. Semantics unchanged.
            print_database_recovery_guidance(
                config["ledger_path"], exc, [
                    "Recovery: with the scanner stopped, restore a "
                    "pre-migration backup — copies named "
                    "<ledger>_pre_migration_v*.db sit beside the ledger "
                    "file; copy one over the ledger file name to roll "
                    "back.",
                    "Or move the damaged file aside (do not delete it) "
                    "and restart to begin a fresh ledger.",
                    "See DOCS.html, 'Backups & snapshots'.",
                ])
            sys.exit(1)
