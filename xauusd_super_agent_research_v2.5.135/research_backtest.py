"""CLI for leakage-resistant single-run and walk-forward research."""

from __future__ import annotations

import argparse
import json
import sys
import csv
from dataclasses import asdict
from pathlib import Path

from detectors import run_detectors
from event_backtester import BacktestConfig, EventBacktester, summarize
from walk_forward import run_walk_forward
from mtf_engine import MTFDecisionFunction, timeframe_delta
from regime_router import RegimeRouter
from news_gate import NewsGate
from data_manager import inspect_quality, TIMEFRAME_MINUTES
from build_info import provenance
from app_paths import atomic_write_json
from research_ohlc import load_ohlc


def load_research_inputs(csv_path, timeframe, extra_frames=(), *, spread_column=None, news_calendar=""):
    if not isinstance(timeframe, str) or not timeframe.strip():
        raise ValueError("Base timeframe must be a nonempty name")
    base = timeframe.strip().upper()
    if base not in TIMEFRAME_MINUTES:
        raise ValueError(f"Unsupported base timeframe: {timeframe}")
    declarations = [(base, csv_path)]
    seen = {base}
    for declaration in extra_frames:
        if not isinstance(declaration, str) or "=" not in declaration:
            raise ValueError("Additional frame must be TF=path.csv")
        tf, path = declaration.split("=", 1)
        tf, path = tf.strip().upper(), path.strip()
        if tf not in TIMEFRAME_MINUTES or not path:
            raise ValueError("Additional frame requires a supported timeframe and a path")
        if tf in seen:
            raise ValueError(f"Duplicate timeframe declaration: {tf}")
        seen.add(tf)
        declarations.append((tf, path))
    frames = {tf: load_ohlc(path, spread_column=spread_column if tf == base else None)
              for tf, path in declarations}
    for tf, frame in frames.items():
        quality = inspect_quality(frame, tf)
        if quality.off_cadence_intervals:
            raise ValueError(f"{tf} source has intervals incompatible with its declared UTC cadence")
    news = NewsGate.from_csv(news_calendar) if news_calendar else None
    if news is not None and not news.source_available:
        raise ValueError("Requested news calendar is unavailable")
    return base, frames, news


def research_signal_function(frames, base_timeframe, *, news_gate=None, include_experimental=False):
    if len(frames) > 1:
        return MTFDecisionFunction(
            frames, base_timeframe=base_timeframe, scan_timeframes=tuple(frames),
            htf_timeframes=tuple(tf for tf in ("H1", "H4") if tf in frames),
            router=RegimeRouter(), news_gate=news_gate,
            include_experimental=include_experimental,
        )
    def single(history):
        if news_gate is not None:
            decision_time = history.index[-1] + timeframe_delta(base_timeframe)
            if news_gate.evaluate(decision_time.to_pydatetime()).blocked:
                return []
        return run_detectors(history, base_timeframe, include_experimental=include_experimental)
    return single


def main():
    p = argparse.ArgumentParser()
    p.add_argument("csv")
    p.add_argument("--timeframe", default="M15")
    p.add_argument("--walk-forward", action="store_true")
    p.add_argument("--spread", type=float, default=0.30)
    p.add_argument("--slippage", type=float, default=0.05)
    p.add_argument("--commission", type=float, default=0.0,
                   help="Commission per lot per side")
    p.add_argument(
        "--spread-column", default="",
        help="Per-bar full spread column; if specified it must exist and be valid",
    )
    p.add_argument(
        "--entry-level-mode", choices=("structural", "rebased"),
        default="structural",
        help="Preserve signal SL/TP (recommended) or rebase distances at fill",
    )
    p.add_argument(
        "--same-bar-policy",
        choices=("conservative", "optimistic", "skip"),
        default="conservative",
        help="OHLC ambiguity rule when both SL and TP occur in one bar",
    )
    p.add_argument(
        "--calibration-probability",
        choices=("lower_bound", "point"),
        default="lower_bound",
        help="Use conservative 90%% lower bound or point estimate in walk-forward",
    )
    p.add_argument(
        "--selection-metric",
        choices=("calibrated_ev", "confidence"),
        default="calibrated_ev",
        help="Rank simultaneous calibrated signals by net EV or raw score",
    )
    p.add_argument("--train-bars", type=int, default=5000)
    p.add_argument("--test-bars", type=int, default=1000)
    p.add_argument(
        "--selection-validation-fraction", type=float, default=0.30
    )
    p.add_argument("--min-selection-trades", type=int, default=20)
    p.add_argument(
        "--declared-trials", type=int, default=0,
        help="Total attempted variants; 0 uses the threshold candidate count",
    )
    p.add_argument("--output", default="data/research_results.json")
    p.add_argument(
        "--frame", action="append", default=[],
        help="Additional closed-bar frame as TF=path.csv, e.g. H1=h1.csv",
    )
    p.add_argument("--news-calendar", default="")
    p.add_argument(
        "--include-experimental", action="store_true",
        help="Include Japanese/ChanLun candidate studies",
    )
    args = p.parse_args()

    try:
        if args.declared_trials < 0:
            raise ValueError("declared_trials must be nonnegative; 0 selects automatic count")
        args.timeframe, frames, news = load_research_inputs(
            args.csv, args.timeframe, args.frame,
            spread_column=args.spread_column or None, news_calendar=args.news_calendar,
        )
    except (ValueError, OSError, UnicodeError, csv.Error) as exc:
        p.error(str(exc))
    df = frames[args.timeframe]
    signal_fn = research_signal_function(
        frames, args.timeframe, news_gate=news,
        include_experimental=args.include_experimental,
    )
    try:
        cfg = BacktestConfig(
            spread=args.spread,
            slippage=args.slippage,
            commission_per_lot_per_side=args.commission,
            spread_column=df.attrs.get("spread_column"),
            entry_level_mode=args.entry_level_mode,
            same_bar_policy=args.same_bar_policy,
            calibration_probability_mode=args.calibration_probability,
            selection_metric=args.selection_metric,
        )
        walk_controls = {
            "confidence_candidates": [70.0, 75.0, 80.0],
            "train_bars": args.train_bars,
            "test_bars": args.test_bars,
            "min_calibrated_probability": 0.50,
            "selection_validation_fraction": args.selection_validation_fraction,
            "min_selection_trades": args.min_selection_trades,
            "familywise_alpha": 0.10,
            "declared_trials": None if args.declared_trials == 0 else args.declared_trials,
        }
        configuration = {
            **asdict(cfg),
            "research_controls": {
                "base_timeframe": args.timeframe,
                "scan_timeframes": list(frames),
                "walk_forward": bool(args.walk_forward),
                "include_experimental": bool(args.include_experimental),
                "news_calendar_requested": bool(args.news_calendar),
                "walk_forward_parameters": walk_controls if args.walk_forward else None,
            },
        }
        if args.walk_forward:
            result = {
                "mode": "walk_forward",
                "data_quality": {
                    tf: vars(inspect_quality(frame, tf))
                    for tf, frame in frames.items()
                },
                "folds": run_walk_forward(
                    df, signal_fn, cfg,
                    **walk_controls,
                ),
            }
        else:
            trades = EventBacktester(cfg).run(df, signal_fn)
            result = {
                "mode": "single_chronological_run",
                "data_quality": {
                    tf: vars(inspect_quality(frame, tf))
                    for tf, frame in frames.items()
                },
                "summary": summarize(trades),
                "trades": [t.to_dict() for t in trades],
            }
    except ValueError as exc:
        # v2.5.172 (audit L2): --spread nan / -1, --slippage inf,
        # --commission -1, --walk-forward --train-bars -1 and
        # --walk-forward --selection-validation-fraction 2 all
        # exited 1 with a raw ValueError traceback from
        # _validated_config / real_number / integer — the messages
        # are good, only the delivery is wrong. Same class as
        # v2.5.169 B (backtest.py prints `backtest: <message>`,
        # exit 1): a one-line refusal naming the value, exit 1,
        # nothing written.
        print(f"research_backtest: {exc}", file=sys.stderr)
        raise SystemExit(1)
    result["provenance"] = provenance(
        configuration,
        command="research_backtest",
        timeframe=args.timeframe,
        walk_forward=bool(args.walk_forward),
        source_csv=str(Path(args.csv).name),
        source_frames={tf: frame.attrs["research_source"] for tf, frame in frames.items()},
        news_calendar_requested=bool(args.news_calendar),
        news_calendar_source_available=news.source_available if news is not None else None,
        news_calendar_coverage_required=news.require_coverage if news is not None else False,

    )
    # Preserve the historical CWD-relative CLI output contract.
    try:
        atomic_write_json(Path(args.output).resolve(), result)
    except OSError as exc:
        # v2.5.169 (audit L1): --output to an unwritable path — under
        # an existing file (FileExistsError from mkdir) or pointing
        # at an existing directory (IsADirectoryError from the atomic
        # write) — was a raw traceback. Same class as v2.5.166 L3
        # (digest_cli --output) and v2.5.168 L1 (tick_replay_cli
        # --output): a clean one-line refusal naming the output path
        # instead, exit 1, nothing written.
        print(f"research_backtest: cannot write {args.output}: {exc}",
              file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps(
        result.get("summary", {"folds": len(result.get("folds", []))}),
        indent=2, allow_nan=False,
    ))


if __name__ == "__main__":
    main()