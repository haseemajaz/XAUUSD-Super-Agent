"""
backtest.py — Historical Backtest Engine for XAUUSD
Replays all strategies on real MT5 data.
No fake predictions — only what actually happened.
Run: python backtest.py
Results saved to: backtest_results.json
"""
from indicator_math import ema_series

from indicator_math import adx_components
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from dataclasses import dataclass, asdict
from contextlib import contextmanager
from numbers import Integral
from research_statistics import finite_number, finite_sum, finite_mean, drawdown, profit_factor, finite_equity
from backtest_artifact import simplify_strategy_name as _simplify_name, validate_trade_record, validate_backtest_results
from sqlite_resources import note_sqlite_failure
import pathlib
import sys
from app_paths import atomic_write_json
from build_info import provenance
from operational_log import warn_rate_limited
from legacy_replay import validated_history, candidate_snapshot, timeframe_delta

from patterns import scan_all, Direction

try:
    from mt5_feed import MT5Feed
    MT5_AVAILABLE = True
except ImportError:
    MT5Feed = None
    MT5_AVAILABLE = False


RESULTS_FILE = pathlib.Path(__file__).parent / "backtest_results.json"


# ─────────────────────────────────────────────────────────────
#  Trade record
# ─────────────────────────────────────────────────────────────

@dataclass
class BacktestTrade:
    id:            int
    strategy:      str         # pattern name
    ptype:         str         # CHART/CANDLE/SMC/etc
    direction:     str         # BUY/SELL
    timeframe:     str
    entry:         float
    stop_loss:     float
    take_profit:   float
    rr:            float
    confidence:    float
    bar_index:     int         # which bar in history
    timestamp:     str
    # Outcome (filled after simulation)
    outcome:       str = "pending"   # win / loss / expired / be
    exit_price:    float = 0.0
    exit_bar:      int = 0
    pnl_r:         float = 0.0       # profit in R multiples
    bars_held:     int = 0
    max_adverse:   float = 0.0       # worst drawdown during trade
    max_favorable: float = 0.0       # best unrealized profit

    decision_time_utc: str | None = None
    entry_bar_open_utc: str | None = None

    def to_dict(self):
        return asdict(self)


class BacktestCancelled(RuntimeError):
    """Raised when a caller cooperatively cancels a long backtest."""


_BACKTEST_TIMEFRAMES = frozenset(('M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1', 'W1'))


def _check_cancel(cancel_check):
    """Cooperative checkpoint; callbacks must return actual boolean decisions."""
    if cancel_check is None:
        return
    if not callable(cancel_check):
        raise ValueError('cancel_check must be callable or None')
    cancelled = cancel_check()
    if not isinstance(cancelled, (bool, np.bool_)):
        raise ValueError('cancel_check must return a boolean')
    if cancelled:
        raise BacktestCancelled('Backtest cancelled by operator')


def _backtest_integer(value, label, minimum=1):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or value < minimum:
        raise ValueError(f'{label} must be an integer >= {minimum}')
    return int(value)


def _backtest_confidence(value):
    value = finite_number(value, 'minimum confidence')
    if not 0 <= value <= 100:
        raise ValueError('minimum confidence must be between 0 and 100')
    return value


def _runner_settings(timeframes, bars, min_confidence, initial_balance, risk_pct):
    if timeframes is None:
        tfs = ['M5', 'M15', 'H1']
    else:
        if not isinstance(timeframes, (list, tuple)) or not timeframes:
            raise ValueError('timeframes must be a nonempty list or tuple')
        tfs = list(timeframes)
        if (any(type(tf) is not str or tf not in _BACKTEST_TIMEFRAMES for tf in tfs)
                or len(set(tfs)) != len(tfs)):
            raise ValueError('timeframes must be unique supported names')
    bars = _backtest_integer(bars, 'bars', 180)
    confidence = _backtest_confidence(min_confidence)
    balance = finite_number(initial_balance, 'initial balance')
    risk = finite_number(risk_pct, 'risk percentage')
    if balance <= 0 or not 0 < risk <= 100:
        raise ValueError('balance must be positive and risk percentage in (0,100]')
    return tfs, bars, confidence, balance, risk


@contextmanager
def _owned_backtest_feed(feed):
    """Own cleanup even if connect fails; never mask a primary failure."""
    try:
        yield feed
    except BaseException as primary:
        try:
            feed.disconnect()
        except BaseException as secondary:
            note_sqlite_failure(primary, 'disconnect', secondary,
                                context='Backtest feed cleanup')
        raise
    else:
        # Cleanup-only failures remain errors and prohibit publication.
        feed.disconnect()


# ─────────────────────────────────────────────────────────────
#  Market regime detector
# ─────────────────────────────────────────────────────────────

def detect_regime(df: pd.DataFrame) -> dict:
    """
    Identify current market regime:
    TRENDING_UP / TRENDING_DOWN / RANGING / VOLATILE / BREAKOUT
    This filters which strategies work best RIGHT NOW.
    """
    required = {"High", "Low", "Close"}
    if not isinstance(df, pd.DataFrame) or not required.issubset(df.columns):
        raise ValueError("regime data must contain High, Low, and Close columns")
    if len(df) < 50:
        raise ValueError("at least 50 bars are required to detect a regime")
    numeric = df[["High", "Low", "Close"]].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(numeric.to_numpy(dtype=float)).all():
        raise ValueError("regime data contains non-finite OHLC values")
    if ((numeric["High"] < numeric["Low"]) |
            (numeric["High"] < numeric["Close"]) |
            (numeric["Low"] > numeric["Close"])).any():
        raise ValueError("regime data contains invalid OHLC geometry")

    c = numeric["Close"]
    h = numeric["High"]
    l = numeric["Low"]

    # ATR-based volatility
    tr = pd.concat([h-l, (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
    atr14 = float(tr.rolling(14).mean().iloc[-1])
    atr50 = float(tr.rolling(50).mean().iloc[-1])
    vol_ratio = atr14 / atr50 if atr50 > 0 else 1.0

    # EMA trend
    ema21  = float(ema_series(c,21).iloc[-1])
    ema50  = float(ema_series(c,50).iloc[-1])
    ema200 = float(ema_series(c,200).iloc[-1])
    cur    = float(c.iloc[-1])

    # Existing rolling-mean ADX, with explicit tie/zero cases.
    adx=float(adx_components(h,l,c,14)['adx'].iloc[-1])

    # Bollinger band width
    sma20 = c.rolling(20).mean()
    std20 = c.rolling(20).std()
    bw    = float(((sma20 + 2*std20 - (sma20 - 2*std20)) / sma20).iloc[-1])

    # Recent range tightness

    # Determine regime
    if vol_ratio > 1.6:
        regime = "VOLATILE"
        desc   = f"High volatility (ATR={atr14:.0f}, {vol_ratio:.1f}x avg). Widen SL or sit out. News likely."
        best_strategies  = ["Stop-Hunt Reversal"]
        avoid_strategies = ["EMA Trend Continuation", "S/R Flip Retest"]
        confidence_adj   = -10

    elif adx > 28 and ema21 > ema50 > ema200 and cur > ema21:
        regime = "TRENDING_UP"
        desc   = f"Strong uptrend confirmed. ADX={adx:.0f}, EMAs aligned bullish. Trade longs only."
        best_strategies  = ["EMA Trend Continuation", "Consolidation Breakout", "S/R Flip Retest"]
        avoid_strategies = ["Stop-Hunt Reversal"]
        confidence_adj   = +8

    elif adx > 28 and ema21 < ema50 < ema200 and cur < ema21:
        regime = "TRENDING_DOWN"
        desc   = f"Strong downtrend confirmed. ADX={adx:.0f}, EMAs aligned bearish. Trade shorts only."
        best_strategies  = ["EMA Trend Continuation", "Consolidation Breakout", "S/R Flip Retest"]
        avoid_strategies = ["Stop-Hunt Reversal"]
        confidence_adj   = +8

    elif adx < 20 and bw < 0.025:
        regime = "RANGING"
        desc   = f"Ranging/consolidation. ADX={adx:.0f}, BB width={bw:.3f}. Breakout imminent — wait."
        best_strategies  = ["Consolidation Breakout", "Stop-Hunt Reversal"]
        avoid_strategies = ["EMA Trend Continuation"]
        confidence_adj   = -5

    elif bw > 0.04 and vol_ratio > 1.2:
        regime = "BREAKOUT"
        desc   = f"Volatility expanding. BB width={bw:.3f}. Breakout in progress — follow momentum."
        best_strategies  = ["Consolidation Breakout", "EMA Trend Continuation"]
        avoid_strategies = []
        confidence_adj   = +5

    else:
        regime = "NEUTRAL"
        desc   = f"No clear regime. ADX={adx:.0f}. Use all strategies but reduce size."
        best_strategies  = []
        avoid_strategies = []
        confidence_adj   = 0

    return {
        "regime":           regime,
        "description":      desc,
        "adx":              round(adx, 1),
        "atr":              round(atr14, 1),
        "vol_ratio":        round(vol_ratio, 2),
        "bb_width":         round(bw, 4),
        "best_strategies":  best_strategies,
        "avoid_strategies": avoid_strategies,
        "confidence_adj":   confidence_adj,
        "ema21":            round(ema21, 2),
        "ema50":            round(ema50, 2),
        "ema200":           round(ema200, 2),
    }


# ─────────────────────────────────────────────────────────────
#  Confluence scorer
# ─────────────────────────────────────────────────────────────

def confluence_score(signals: list, direction: str) -> dict:
    """
    Count heuristic category matches for a direction, from 0 to 10.
    One observation can match multiple categories; independence is not established.
    This legacy analytics score differs from the dashboard setup score.
    """
    # Categories of confirmation (each category counts ONCE max — prevents double-counting same indicator type)
    categories = {
        "trend_ema":    False,  # EMA stack / EMA cross
        "momentum":     False,  # RSI / MACD / Stoch
        "structure":    False,  # CHoCH / BOS / market structure
        "candle":       False,  # Candle pattern
        "sr_level":     False,  # Near S/R or round number
        "volume":       False,  # OBV / Volume spike / VWAP
        "session":      False,  # London/NY session
        "ote_fvg_ob":   False,  # OTE / FVG / Order Block
        "bill_williams": False, # Alligator / AO
        "strategy":     False,  # One of the 4 playbook strategies
    }

    matched_dir = [s for s in signals if
                   (direction == "BUY"  and s.direction == Direction.BULLISH) or
                   (direction == "SELL" and s.direction == Direction.BEARISH)]

    reasons = []
    for s in matched_dir:
        n = s.name.lower()
        t = s.ptype.value

        if not categories["strategy"] and any(k in n for k in ["resistance-flip","support-flip","consolidation breakout","ema trend pullback","stop-hunt reversal"]):
            categories["strategy"] = True; reasons.append(f"Playbook strategy: {s.name}")

        if not categories["trend_ema"] and any(k in n for k in ["ema stack","ema bullish","ema bearish","ema cross","ema 8/21"]):
            categories["trend_ema"] = True; reasons.append(f"EMA trend confirmed: {s.name}")

        if not categories["momentum"] and any(k in n for k in ["rsi","macd","stoch","cci","adx"]):
            categories["momentum"] = True; reasons.append(f"Momentum indicator: {s.name}")

        if not categories["structure"] and any(k in n for k in ["choch","bos","market structure","bullish structure","bearish structure"]):
            categories["structure"] = True; reasons.append(f"Market structure: {s.name}")

        if not categories["candle"] and t == "CANDLE":
            categories["candle"] = True; reasons.append(f"Candle signal: {s.name}")

        if not categories["sr_level"] and (t == "SR" or "round number" in n or "resistance" in n or "support" in n):
            categories["sr_level"] = True; reasons.append(f"S/R level: {s.name}")

        if not categories["volume"] and any(k in n for k in ["obv","vwap","volume spike","mfi"]):
            categories["volume"] = True; reasons.append(f"Volume confirmation: {s.name}")

        if not categories["session"] and t == "SESSION":
            categories["session"] = True; reasons.append(f"Session quality: {s.name}")

        if not categories["ote_fvg_ob"] and any(k in n for k in ["ote zone","order block","fvg","fair value"]):
            categories["ote_fvg_ob"] = True; reasons.append(f"ICT confluence: {s.name}")

        if not categories["bill_williams"] and any(k in n for k in ["alligator eating","ao zero"]):
            categories["bill_williams"] = True; reasons.append(f"Bill Williams: {s.name}")

    score = sum(1 for v in categories.values() if v)
    # Normalize to 0-100
    pct  = round(score / len(categories) * 100)

    if score >= 7:
        grade = "A+"
        action = "HIGH CONFLUENCE — Run risk gates and review the setup"
    elif score >= 5:
        grade = "A"
        action = "GOOD CONFLUENCE — Review with the risk manager"
    elif score >= 3:
        grade = "B"
        action = "MODERATE — Wait or consider only risk-approved reduced exposure"
    elif score >= 2:
        grade = "C"
        action = "WEAK — Wait for more confirmation"
    else:
        grade = "F"
        action = "DO NOT TRADE — Not enough confluence"

    return {
        "score":      score,
        "max_score":  len(categories),
        "pct":        pct,
        "grade":      grade,
        "action":     action,
        "reasons":    reasons,
        "categories": categories,
    }


# ─────────────────────────────────────────────────────────────
#  Backtester
# ─────────────────────────────────────────────────────────────

class Backtester:
    """
    Walk-forward backtest on real MT5 historical data.
    Uses the exact same pattern detection as the live scanner.
    """

    def __init__(self, lookback_bars: int = 200, min_bars_forward: int = 30):
        self.lookback    = _backtest_integer(lookback_bars, 'lookback_bars')
        self.fwd         = _backtest_integer(min_bars_forward, 'min_bars_forward')    # bars to simulate after signal
        self.trades:     list[BacktestTrade] = []
        self._trade_id   = 0

    def run(self, df: pd.DataFrame, tf: str,
            min_confidence: float = 68.0, cancel_check=None, *, as_of=None) -> list[BacktestTrade]:
        """
        Walk forward through df, scanning for signals, then simulating outcomes.
        """
        self.trades = []
        self._trade_id = 0
        min_confidence = _backtest_confidence(min_confidence)
        _check_cancel(cancel_check)
        df = validated_history(df, tf, as_of=as_of)
        trades = []
        n = len(df)
        if n < self.lookback + self.fwd:
            print(f"[Backtest] Not enough data: {n} bars (need {self.lookback+self.fwd})")
            return []

        print(f"[Backtest] Running on {tf}: {n} bars, scanning from bar {self.lookback}...")

        # Suppress overlapping detections, not a strategy for the entire
        # history.  A permanent set incorrectly removed valid recurring
        # setups weeks or months later.
        last_seen_bar = {}
        dedup_cooldown = max(self.fwd, 5)

        for i in range(self.lookback, n - self.fwd + 1, 5):  # step 5 bars for speed
            _check_cancel(cancel_check)
            sub_df = df.iloc[:i].copy()
            sub_df.attrs = {}  # Do not expose full-history cutoff/tail metadata.
            try:
                patterns = scan_all(sub_df, tf)
            except BacktestCancelled:
                raise
            except Exception as exc:
                warn_rate_limited(
                    "legacy_backtest_scan",
                    f"Backtest detector failed at bar {i}: {exc}",
                )
                raise ValueError(f'Legacy detector failed for {tf} at bar {i}') from exc

            if not isinstance(patterns, (list, tuple)):
                raise ValueError('Detector output must be a list or tuple')
            for raw_pattern in patterns:
                p = candidate_snapshot(raw_pattern, tf, df.index[i-1])
                if p is None or p.confidence < min_confidence: continue

                # Dedup by name + direction + nearby price
                sig_key = f"{p.name}|{p.direction.value}|{round(p.entry/5)*5}"
                if i - last_seen_bar.get(sig_key, -dedup_cooldown) < dedup_cooldown:
                    continue
                last_seen_bar[sig_key] = i

                self._trade_id += 1
                trade = BacktestTrade(
                    id=self._trade_id,
                    strategy=p.name,
                    ptype=p.ptype.value,
                    direction=p.signal,
                    timeframe=tf,
                    entry=p.entry,
                    stop_loss=p.stop_loss,
                    take_profit=p.take_profit,
                    rr=p.rr,
                    confidence=p.confidence,
                    bar_index=i,
                    timestamp=df.index[i-1].isoformat(),
                    decision_time_utc=(df.index[i-1] + timeframe_delta(tf)).isoformat(),
                    entry_bar_open_utc=df.index[i].isoformat(),
                )

                # Simulate outcome using forward bars
                self._simulate(trade, df, i)
                trades.append(trade)

        _check_cancel(cancel_check)
        self.trades = trades
        return self.trades

    def _simulate(self, trade: BacktestTrade, df: pd.DataFrame, start_bar: int):
        """Check forward bars to see if SL or TP was hit first."""
        H = df["High"].values
        L = df["Low"].values
        C = df["Close"].values
        n = len(df)
        end_bar = min(start_bar + self.fwd, n)

        entry = trade.entry
        sl    = trade.stop_loss
        tp    = trade.take_profit
        risk  = abs(entry - sl)

        max_adv = 0.0
        max_mae = 0.0

        for b in range(start_bar, end_bar):
            hi = H[b]; lo = L[b]
            mult = 1 if trade.direction == "BUY" else -1

            # Max favorable / adverse excursion
            if trade.direction == "BUY":
                favorable = hi - entry
                adverse   = entry - lo
            else:
                favorable = entry - lo
                adverse   = hi - entry

            max_adv = max(max_adv, favorable)
            max_mae = max(max_mae, adverse)

            # Check hit
            if trade.direction == "BUY":
                if lo <= sl:
                    trade.outcome     = "loss"
                    trade.exit_price  = sl
                    trade.exit_bar    = b
                    trade.pnl_r       = -1.0
                    trade.bars_held   = b - start_bar + 1
                    break
                if hi >= tp:
                    trade.outcome     = "win"
                    trade.exit_price  = tp
                    trade.exit_bar    = b
                    trade.pnl_r       = float(abs(tp - entry) / risk) if risk > 0 else 0
                    trade.bars_held   = b - start_bar + 1
                    break
            else:  # SELL
                if hi >= sl:
                    trade.outcome     = "loss"
                    trade.exit_price  = sl
                    trade.exit_bar    = b
                    trade.pnl_r       = -1.0
                    trade.bars_held   = b - start_bar + 1
                    break
                if lo <= tp:
                    trade.outcome     = "win"
                    trade.exit_price  = tp
                    trade.exit_bar    = b
                    trade.pnl_r       = float(abs(entry - tp) / risk) if risk > 0 else 0
                    trade.bars_held   = b - start_bar + 1
                    break
        else:
            # Neither hit — expired
            trade.outcome    = "expired"
            trade.exit_price = C[end_bar - 1] if end_bar > start_bar else entry
            trade.exit_bar   = end_bar - 1 if end_bar > start_bar else start_bar
            trade.bars_held  = end_bar - start_bar
            if risk > 0:
                mult = 1 if trade.direction == "BUY" else -1
                trade.pnl_r = float((trade.exit_price - entry) * mult / risk)

        trade.max_favorable = float(max_adv)
        trade.max_adverse   = float(max_mae)


# ─────────────────────────────────────────────────────────────
#  Results analyzer
# ─────────────────────────────────────────────────────────────

def analyze_results(trades: list[BacktestTrade]) -> dict:
    """Finite terminal evidence; input-order curve is not realized account equity."""
    if not trades:
        return {}
    records=[];seen=set()
    for trade in trades:
        if not isinstance(trade, BacktestTrade):
            raise ValueError('Legacy analysis requires BacktestTrade records')
        record=validate_trade_record(trade.to_dict())
        key=(record['timeframe'],record['id'])
        if key in seen:raise ValueError('Duplicate timeframe/trade identity')
        seen.add(key);records.append(record)
    resolved=[row for row in records if row['outcome'] in ('win','loss')]
    wins=[row['pnl_r'] for row in resolved if row['outcome']=='win']
    losses=[row['pnl_r'] for row in resolved if row['outcome']=='loss']
    pnl=[row['pnl_r'] for row in resolved];n=len(pnl)
    strategies={};types={}
    for row in resolved:
        strategies.setdefault(_simplify_name(row['strategy']),[]).append(row)
        types.setdefault(row['ptype'],[]).append(row)
    strat_stats={}
    for name,group in strategies.items():
        values=[row['pnl_r'] for row in group];w=sum(row['outcome']=='win' for row in group)
        strat_stats[name]={'total':len(group),'wins':w,'losses':len(group)-w,
                          'win_rate':round(100*w/len(group),1),
                          'total_r':round(finite_sum(values),2),'avg_r':round(finite_mean(values),2)}
    strat_stats=dict(sorted(strat_stats.items(),key=lambda item:item[1]['win_rate'],reverse=True))
    type_stats={name:{'total':len(group),
        'wins':sum(row['outcome']=='win' for row in group),
        'losses':sum(row['outcome']=='loss' for row in group),
        'win_rate':round(100*sum(row['outcome']=='win' for row in group)/len(group),1),
        'total_r':round(finite_sum(row['pnl_r'] for row in group),2)} for name,group in types.items()}
    curve=[{'bar':row['bar_index'],'cum_r':round(point,3),'outcome':row['outcome']}
           for row,point in zip(resolved,finite_equity(pnl))]
    factor=profit_factor(pnl)
    result={
        'generated':datetime.now(timezone.utc).isoformat(),
        'all_records':len(records),'total_trades':n,'wins':len(wins),'losses':len(losses),
        'expired':sum(row['outcome']=='expired' for row in records),
        'win_rate':round(100*len(wins)/n,1) if n else None,
        'total_r':round(finite_sum(pnl),2),
        'avg_win_r':round(finite_mean(wins),2) if wins else 0.0,
        'avg_loss_r':round(finite_mean(losses),2) if losses else 0.0,
        'profit_factor':round(factor,2) if factor is not None else None,
        'expectancy':round(finite_mean(pnl),3) if n else None,
        'max_drawdown_r':round(drawdown(pnl),2),
        # Same sample-gate semantics as the stored-outcomes payload
        # (database._analytics_from_trades): below 30 completed win/loss
        # outcomes the headline statistics are PRELIMINARY.
        'sample_gate':{
            'minimum_completed':30,
            'completed':n,
            'ready':n>=30,
            'label':'PRELIMINARY' if n<30 else 'OBSERVATIONAL',
        },
        'by_strategy':strat_stats,'by_type':type_stats,
        'equity_order':'input_record_order',
        'equity_curve':curve[-200:],'trades':records[-100:],
    }
    return validate_backtest_results(result,require_provenance=False)





# ─────────────────────────────────────────────────────────────
#  Monte Carlo equity simulation
# ─────────────────────────────────────────────────────────────

def monte_carlo(win_rate: float, avg_win_r: float, avg_loss_r: float,
                n_trades: int = 100, n_simulations: int = 1000,
                initial_balance: float = 10000, risk_pct: float = 1.0,
                seed: int | None = 42) -> dict:
    """Bounded two-point IID simulation; raw balances, explicit terminal risk."""
    from simulation_contract import simulate
    return simulate(win_rate,avg_win_r,avg_loss_r,n_trades,n_simulations,initial_balance,risk_pct,seed)


# ─────────────────────────────────────────────────────────────
#  Main runner
# ─────────────────────────────────────────────────────────────

def run_backtest(timeframes=None, bars=500, min_confidence=68.0,
                 initial_balance=10000, risk_pct=1.0, cancel_check=None):
    """Run the standalone MT5-history backtest and publish only after checkpoints.

    Cancellation is cooperative, not an interrupt of native SDK/analysis/write.
    A request arriving after the final checkpoint cannot retract publication.
    """
    tfs, bars, min_confidence, initial_balance, risk_pct = _runner_settings(
        timeframes, bars, min_confidence, initial_balance, risk_pct
    )
    _check_cancel(cancel_check)
    if not MT5_AVAILABLE:
        print("[Backtest] ERROR: MetaTrader5 not available.")
        return None

    all_trades = []
    regime_data = {}
    history_evidence = {}
    configuration = {
        "symbol": "XAUUSD",
        "timeframes": list(tfs),
        "bars_per_timeframe": int(bars),
        "minimum_confidence": float(min_confidence),
        "lookback_bars": 150,
        "forward_bars": 30,
        "scan_step_bars": 5,
        "initial_balance": float(initial_balance),
        "risk_pct": float(risk_pct),
        "same_bar_policy": "stop_first",
        "history_policy": "DETACHED_VALIDATED_NOMINAL_CLOSED_UTC",
    }
    feed = MT5Feed("XAUUSD")
    with _owned_backtest_feed(feed):
        if not feed.connect():
            print("[Backtest] ERROR: Cannot connect to MT5.")
            return None
        _check_cancel(cancel_check)
        print(f"\n{'='*56}")
        print("  XAUUSD Backtest Engine")
        print(f"  Timeframes : {tfs}")
        print(f"  History    : {bars} bars per TF")
        print(f"  Min Conf   : {min_confidence}%")
        print(f"{'='*56}\n")
        for tf in tfs:
            _check_cancel(cancel_check)
            print(f"[{tf}] Loading {bars} bars...")
            cutoff = datetime.now(timezone.utc)
            df = feed.get_ohlcv(tf, bars=bars, closed_only=True)
            _check_cancel(cancel_check)
            if df is None:
                history_evidence[tf] = {"status": "UNAVAILABLE", "cutoff_utc": cutoff.isoformat()}
                print(f"[{tf}] History unavailable, skipping.")
                continue
            df = validated_history(df, tf, as_of=cutoff)
            history_evidence[tf] = dict(df.attrs["replay_evidence"], status="REPLAYED")
            if len(df) < 180:
                history_evidence[tf]["status"] = "INSUFFICIENT_DATA"
                print(f"[{tf}] Insufficient data, skipping.")
                continue

            # Detect current market regime
            regime_data[tf] = detect_regime(df)
            _check_cancel(cancel_check)
            print(f"[{tf}] Regime: {regime_data[tf]['regime']} (ADX={regime_data[tf]['adx']})")

            # Run backtest
            bt = Backtester(lookback_bars=150, min_bars_forward=30)
            trades = bt.run(
                df, tf, min_confidence=min_confidence, cancel_check=cancel_check, as_of=cutoff
            )
            _check_cancel(cancel_check)
            all_trades.extend(trades)
            print(f"[{tf}] → {len(trades)} trades simulated")
    _check_cancel(cancel_check)

    if not all_trades:
        print("\n[Backtest] No trades found. Try lowering min_confidence.")
        return None

    # Analyze
    print(f"\n[Backtest] Analyzing {len(all_trades)} total trades...")
    results = analyze_results(all_trades)
    _check_cancel(cancel_check)
    results["provenance"] = provenance(configuration)
    results["history_evidence_by_timeframe"] = history_evidence
    results["regime"] = {tf: {k: v for k, v in r.items() if k != "best_strategies" and k != "avoid_strategies"} for tf, r in regime_data.items()}
    results["regime_recommendations"] = {tf: {"best": r["best_strategies"], "avoid": r["avoid_strategies"], "confidence_adj": r["confidence_adj"]} for tf, r in regime_data.items()}

    # Monte Carlo
    _check_cancel(cancel_check)
    if results.get("win_rate") is not None and results["win_rate"] > 0:
        mc = monte_carlo(
            win_rate=results["win_rate"],
            avg_win_r=results["avg_win_r"],
            avg_loss_r=results["avg_loss_r"],
            n_trades=100, n_simulations=500,
            initial_balance=initial_balance,
            risk_pct=risk_pct
        )
        results["monte_carlo"] = mc

    # Last cooperative checkpoint: no promise to retract an in-flight write.
    _check_cancel(cancel_check)
    results = validate_backtest_results(results)
    _check_cancel(cancel_check)
    # Save
    atomic_write_json(RESULTS_FILE, results)
    print(f"\n[Backtest] Results saved → {RESULTS_FILE}")

    # Print summary
    print(f"\n{'='*56}")
    print("  BACKTEST RESULTS SUMMARY")
    print(f"{'='*56}")
    print(f"  Total trades  : {results['total_trades']}")
    print("  Win rate      : " + (f"{results['win_rate']}%" if results['win_rate'] is not None else "Unknown (no resolved outcomes)"))
    print(f"  Total R       : {results['total_r']:+.2f}R")
    print(f"  Avg win       : {results['avg_win_r']:+.2f}R")
    print(f"  Avg loss      : {results['avg_loss_r']:+.2f}R")
    print(f"  Profit factor : {results['profit_factor']}")
    print("  Expectancy    : " + (f"{results['expectancy']:+.3f}R per trade" if results['expectancy'] is not None else "Unknown (no resolved outcomes)"))
    print(f"  Max drawdown  : {results['max_drawdown_r']:.2f}R")
    print("\n  Top strategies by win rate:")
    for sname, s in list(results["by_strategy"].items())[:5]:
        print(f"    {sname:<30} {s['win_rate']}% WR  {s['total_r']:+.1f}R  ({s['total']} trades)")

    if "monte_carlo" in results:
        mc = results["monte_carlo"]
        print(f"\n  Monte Carlo ({mc['n_simulations']} simulations, {mc['n_trades']} trades, {mc['risk_pct']}% risk):")
        print(f"    Best case (95th)  : ${mc['p95']:,.0f}")
        print(f"    Likely (50th)     : ${mc['p50']:,.0f}")
        print(f"    Worst case (5th)  : ${mc['p5']:,.0f}")
        print(f"    Probability profit: {mc['prob_profit']}%")

    return results


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="XAUUSD Backtest Engine")
    p.add_argument("--tfs",      default="M5,M15,H1")
    p.add_argument("--bars",     default=500, type=int)
    p.add_argument("--minconf",  default=68,  type=float)
    p.add_argument("--balance",  default=10000, type=float)
    p.add_argument("--risk",     default=1.0,   type=float)
    args = p.parse_args()

    try:
        run_backtest(
            timeframes=args.tfs.split(","),
            bars=args.bars,
            min_confidence=args.minconf,
            initial_balance=args.balance,
            risk_pct=args.risk
        )
    except ValueError as exc:
        # v2.5.169 (audit L3): --bars 5 / --minconf 200 / --risk -1 /
        # --balance 0 all exited 1 with a raw ValueError traceback
        # from inside run_backtest (_backtest_integer /
        # _backtest_confidence / _runner_settings). The validation
        # messages themselves are good — they just need the
        # clean-refusal delivery: a one-line refusal, exit 1,
        # matching the one-line refusal style the other CLIs use.
        # Exit 1 (not parser.error exit 2) because the refusal is a
        # runtime validation failure, not an argparse usage error.
        print(f"backtest: {exc}", file=sys.stderr)
        raise SystemExit(1)
