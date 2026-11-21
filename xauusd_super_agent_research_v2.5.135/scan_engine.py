"""Shared scan-cycle engine (v2.5.136, Step 2 — One Engine).

Before v2.5.136 the web server (`server.py: scanner_loop`) and the
standalone scanner (`scanner.py: XAUUSDScanner._loop`) each carried a
private copy of the same research cycle:

    fetch frames -> account/quote identity checks -> build the
    point-in-time research packets (candle matrix, fib/FVG, SMC,
    MA/RSI, gold intelligence, zone tracker, fib research, radar)
    -> build + save the AI export snapshot

Every integrity fix had to be made twice (the v2.5.135 validation log
shows the same account-identity fix landing in both loops). This module
is now the single implementation of the shared stages. Entry points
keep only their adapter-specific tails:

* server: signal dict/lifecycle building, opportunity radar, SQLite
  (`database.py`) writes, live-state publication;
* standalone scanner: signal-filter/vote/news gates, risk plans, the
  paper trade ledger, alerts and the Tkinter dashboard.

Dependency seam: the engine calls the packet builders through a
`PacketBuilders` bundle. Since v2.5.138 each adapter builds an
explicit module-level ``ENGINE_BUILDERS`` registry from its own
imports and the loops resolve it via ``globals().get(...)``;
``builders_from_globals(globals())`` remains as the fallback for the
suite's exec-scope harnesses, which run a loop body in a curated
scope whose stub names the fallback picks up. In production the
registry holds the very same function objects this module imports
by default.

Call-style preservation: the server historically saved packets with
explicit ``data_path(...)`` arguments while the standalone scanner
used the save functions' defaults (``data/...``, working-directory
relative). ``save_paths=None`` reproduces the scanner's one-argument
calls exactly; the server passes an explicit path mapping.

Research only: this module analyses and publishes research packets.
It contains no execution path; execution remains disabled.
"""
from __future__ import annotations

import csv

from dataclasses import dataclass, field
from datetime import datetime, timezone

from analysis_export import build_export_snapshot, save_export_snapshot
from app_paths import data_path
from candle_matrix import build_candle_matrix, save_candle_matrix
from fib_fvg_analysis import build_fib_fvg_analysis, save_fib_fvg
from fib_fvg_research import build_fib_fvg_research, save_fib_fvg_research
from fib_fvg_tracker import update_zone_tracker
from gold_intelligence import (
    build_gold_intelligence,
    load_gold_context,
    save_gold_intelligence,
)
from live_readiness import require_live_frames, research_for_frames
from ma_rsi_analysis import build_ma_rsi_analysis, save_ma_rsi
from smc_price_action import build_smc_price_action, save_smc_price_action
from trade_radar import save_radar, scan_trade_radar

_BUILDER_NAMES = (
    "build_candle_matrix", "save_candle_matrix",
    "build_fib_fvg_analysis", "save_fib_fvg",
    "build_smc_price_action", "save_smc_price_action",
    "build_ma_rsi_analysis", "save_ma_rsi",
    "load_gold_context", "build_gold_intelligence",
    "save_gold_intelligence", "update_zone_tracker",
    "research_for_frames", "build_fib_fvg_research",
    "save_fib_fvg_research", "scan_trade_radar", "save_radar",
    "build_export_snapshot", "save_export_snapshot",
    "require_live_frames",
)


@dataclass
class PacketBuilders:
    """The builder/save functions the shared stages call.

    Defaults are this module's own imports (the real functions).
    Adapters pass an explicit registry (their module-level
    ``ENGINE_BUILDERS``); exec-scope test harnesses fall back to
    `builders_from_globals`."""

    build_candle_matrix: object = field(default=build_candle_matrix)
    save_candle_matrix: object = field(default=save_candle_matrix)
    build_fib_fvg_analysis: object = field(default=build_fib_fvg_analysis)
    save_fib_fvg: object = field(default=save_fib_fvg)
    build_smc_price_action: object = field(default=build_smc_price_action)
    save_smc_price_action: object = field(default=save_smc_price_action)
    build_ma_rsi_analysis: object = field(default=build_ma_rsi_analysis)
    save_ma_rsi: object = field(default=save_ma_rsi)
    load_gold_context: object = field(default=load_gold_context)
    build_gold_intelligence: object = field(default=build_gold_intelligence)
    save_gold_intelligence: object = field(default=save_gold_intelligence)
    update_zone_tracker: object = field(default=update_zone_tracker)
    research_for_frames: object = field(default=research_for_frames)
    build_fib_fvg_research: object = field(default=build_fib_fvg_research)
    save_fib_fvg_research: object = field(default=save_fib_fvg_research)
    scan_trade_radar: object = field(default=scan_trade_radar)
    save_radar: object = field(default=save_radar)
    build_export_snapshot: object = field(default=build_export_snapshot)
    save_export_snapshot: object = field(default=save_export_snapshot)
    require_live_frames: object = field(default=require_live_frames)


def builders_from_globals(module_globals) -> PacketBuilders:
    """Build a PacketBuilders from a caller's module globals, falling
    back to the real functions for any name the caller does not carry."""
    overrides = {
        name: module_globals[name]
        for name in _BUILDER_NAMES
        if module_globals.get(name) is not None
    }
    return PacketBuilders(**overrides)


@dataclass
class ResearchPackets:
    """The point-in-time research packets built by one scan cycle."""

    candle_matrix: object
    fib_fvg: object
    smc_price_action: object
    ma_rsi: object
    gold_context: object
    gold_intelligence: object
    gold_context_error: object
    tracker_snapshot: object
    fib_research_report: object
    radar: object


def fetch_frames(feed, timeframes, *, bars, min_bars, as_of, warn=None,
                 builders=None):
    """Fetch and live-validate one frame per timeframe.

    Returns ``{timeframe: DataFrame}`` for timeframes that returned at
    least ``min_bars`` bars. ``warn(tf, df)`` (optional) is called for
    each timeframe that did not qualify, so adapters keep their own
    user-facing wording.
    """
    b = builders or PacketBuilders()
    frames = {}
    for tf in timeframes:
        df = feed.get_ohlcv(tf, bars=bars)
        if df is not None and len(df) >= min_bars:
            b.require_live_frames({tf: df}, as_of=as_of)
            frames[tf] = df
        elif warn is not None:
            warn(tf, df)
    return frames


def build_research_packets(frames, *, timeframes, as_of,
                           fib_research_report, audit_logger=None,
                           audit_logger_factory=None,
                           gold_context_path="data/gold_context.csv",
                           builders=None, save_paths=None,
                           tracker_paths=None):
    """Build (and save) every research packet for one cycle, in the
    exact order both legacy loops used.

    ``save_paths``: None -> one-argument save calls using the save
    functions' own defaults (standalone-scanner style); otherwise a
    mapping with keys candle_matrix, fib_fvg, smc_price_action,
    ma_rsi, gold_intelligence, fib_fvg_research, radar.
    ``tracker_paths``: None -> ``update_zone_tracker(packet,
    audit_logger=...)``; otherwise a ``(state_path, events_path)``
    pair passed as keywords (server style).
    """
    b = builders or PacketBuilders()

    def save(fn, packet, key):
        if save_paths is None:
            fn(packet)
        else:
            fn(packet, save_paths[key])

    candle_matrix = b.build_candle_matrix(frames, timeframes)
    save(b.save_candle_matrix, candle_matrix, "candle_matrix")
    fib_fvg = b.build_fib_fvg_analysis(frames)
    save(b.save_fib_fvg, fib_fvg, "fib_fvg")
    smc_price_action = b.build_smc_price_action(frames)
    save(b.save_smc_price_action, smc_price_action, "smc_price_action")
    ma_rsi = b.build_ma_rsi_analysis(frames)
    save(b.save_ma_rsi, ma_rsi, "ma_rsi")

    gold_context = None
    gold_context_error = None
    try:
        gold_context = b.load_gold_context(gold_context_path, as_of=as_of)
    except (OSError, ValueError, csv.Error) as exc:
        gold_context = None
        gold_context_error = (
            f"Optional gold context unavailable ({type(exc).__name__})")
        print(f"[GoldContext] {exc}")
    gold_intelligence = b.build_gold_intelligence(
        frames, gold_context, as_of=as_of,
        context_error=gold_context_error)
    save(b.save_gold_intelligence, gold_intelligence, "gold_intelligence")

    tracker_logger = audit_logger
    if tracker_logger is None and audit_logger_factory is not None:
        tracker_logger = audit_logger_factory()
    if tracker_paths is None:
        tracker_snapshot = b.update_zone_tracker(
            fib_fvg, audit_logger=tracker_logger)
    else:
        tracker_snapshot = b.update_zone_tracker(
            fib_fvg,
            state_path=tracker_paths[0],
            events_path=tracker_paths[1],
            audit_logger=tracker_logger,
        )
    current_research = b.research_for_frames(
        frames, fib_research_report, b.build_fib_fvg_research)
    if current_research is not fib_research_report:
        save(b.save_fib_fvg_research, current_research, "fib_fvg_research")
    radar = b.scan_trade_radar(
        frames,
        candle_matrix,
        intelligence=gold_intelligence,
        fib_fvg=fib_fvg,
        smc_price_action=smc_price_action,
        ma_rsi=ma_rsi,
    )
    save(b.save_radar, radar, "radar")
    return ResearchPackets(
        candle_matrix=candle_matrix,
        fib_fvg=fib_fvg,
        smc_price_action=smc_price_action,
        ma_rsi=ma_rsi,
        gold_context=gold_context,
        gold_intelligence=gold_intelligence,
        gold_context_error=gold_context_error,
        tracker_snapshot=tracker_snapshot,
        fib_research_report=current_research,
        radar=radar,
    )


def compute_live_readiness(frames, *, required=None, builders=None):
    """Live-readiness projection shared by both loops (contents are
    not re-validated at this stage, exactly as both loops called it)."""
    b = builders or PacketBuilders()
    if required is None:
        return b.require_live_frames(
            frames, as_of=datetime.now(timezone.utc),
            validate_contents=False)
    return b.require_live_frames(
        frames, as_of=datetime.now(timezone.utc), required=required,
        validate_contents=False)


def build_shared_export_snapshot(*, symbol, frames, filtered, packets,
                                 source_metadata, builders=None):
    """Build the AI export snapshot from shared packets (no save, no
    readiness assignment: adapters keep their own post-build steps in
    their original order)."""
    b = builders or PacketBuilders()
    return b.build_export_snapshot(
        symbol=symbol,
        df_map=frames,
        filtered=filtered,
        intelligence=packets.gold_intelligence,
        radar=packets.radar,
        candle_matrix=packets.candle_matrix,
        fib_fvg=packets.fib_fvg,
        fib_fvg_tracker=packets.tracker_snapshot,
        fib_fvg_research=packets.fib_research_report,
        smc_price_action=packets.smc_price_action,
        ma_rsi=packets.ma_rsi,
        public_snapshot=(
            packets.gold_context.to_dict() if packets.gold_context else {}),
        source_metadata=source_metadata,
    )


def save_shared_export_snapshot(snapshot, *, export_path=None,
                                builders=None):
    """Save the export snapshot: one-argument (default path, scanner
    style) or with an explicit path (server style)."""
    b = builders or PacketBuilders()
    if export_path is None:
        b.save_export_snapshot(snapshot)
    else:
        b.save_export_snapshot(snapshot, export_path)


def server_save_paths():
    """The server's explicit data_path mapping for packet saves."""
    return {
        "candle_matrix": data_path("latest_candle_matrix.json"),
        "fib_fvg": data_path("latest_fib_fvg.json"),
        "smc_price_action": data_path("latest_smc_price_action.json"),
        "ma_rsi": data_path("latest_ma_rsi.json"),
        "gold_intelligence": data_path("latest_gold_intelligence.json"),
        "fib_fvg_research": data_path("latest_fib_fvg_research.json"),
        "radar": data_path("latest_radar.json"),
    }


def server_tracker_paths():
    return (
        data_path("fib_fvg_zone_state.json"),
        data_path("latest_fib_fvg_events.json"),
    )
