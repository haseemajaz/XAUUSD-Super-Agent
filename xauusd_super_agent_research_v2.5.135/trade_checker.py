"""Continuous paper-trade checker with MFE/MAE and management milestones."""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from numbers import Integral
import math
import numpy as np
from research_geometry import real_number
from trade_ledger import _stored_peak, _stored_geometry, _stored_opening


class TradeChecker:
    def __init__(self, ledger, expiry_hours=24, max_tick_age_seconds=30):
        self.ledger = ledger
        self.expiry_hours = real_number(expiry_hours, "expiry_hours")
        if not math.isfinite(self.expiry_hours) or self.expiry_hours <= 0:
            raise ValueError("expiry_hours must be finite and positive")
        self.max_tick_age_seconds = real_number(max_tick_age_seconds, "max_tick_age_seconds")
        if not math.isfinite(self.max_tick_age_seconds) or self.max_tick_age_seconds <= 0:
            raise ValueError("max_tick_age_seconds must be finite and positive")

    def check_tick(self, tick, checked_at=None):
        checked_at = datetime.now(timezone.utc) if checked_at is None else checked_at
        if not isinstance(checked_at, datetime) or checked_at.utcoffset() is None:
            raise ValueError("checked_at must be timezone-aware")
        checked_at = checked_at.astimezone(timezone.utc)
        # Validate the entire quote before mutating any trade, including the
        # side not used by currently open positions.
        if isinstance(tick, dict) and any(isinstance(tick.get(key), (bool, np.bool_)) for key in ("bid", "ask")):
            raise ValueError("Tick prices cannot be boolean")
        try:
            bid = real_number(tick["bid"], "bid")
            ask = real_number(tick["ask"], "ask")
        except (TypeError, KeyError, ValueError) as exc:
            raise ValueError("Tick requires numeric bid and ask") from exc
        if not all(math.isfinite(x) and x > 0 for x in (bid, ask)) or ask < bid:
            raise ValueError("Tick contains invalid or crossed bid/ask")
        observed_at = checked_at
        if "time" in tick:
            stamp = tick["time"]
            if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
                raise ValueError("Tick time must be timezone-aware")
            observed_at = stamp.astimezone(timezone.utc)
            age = (checked_at - observed_at).total_seconds()
            if age < -1 or age > self.max_tick_age_seconds:
                raise ValueError("Tick time is stale or in the future")
        if "time_msc" in tick:
            msc = tick["time_msc"]
            if isinstance(msc, bool) or not isinstance(msc, Integral) or msc <= 0 or "time" not in tick:
                raise ValueError("Tick milliseconds require a valid timestamp")
            precise = datetime.fromtimestamp(int(msc // 1000), timezone.utc) + timedelta(
                milliseconds=int(msc % 1000)
            )
            if precise != observed_at:
                raise ValueError("Tick timestamps are inconsistent")
        trades = self.ledger.open_trades()
        quote_symbol = tick.get("symbol")
        if "symbol" in tick and (not isinstance(quote_symbol, str) or not quote_symbol.strip()):
            raise ValueError("Tick symbol must be a non-empty string")
        if quote_symbol is None and len({trade["symbol"] for trade in trades}) > 1:
            raise ValueError("Multi-symbol ledger requires an explicit tick symbol")
        events = []
        for trade in trades:
            if quote_symbol is not None and trade["symbol"] != quote_symbol:
                continue
            side = trade["side"]
            if side not in {"BUY", "SELL"}:
                closed = self.ledger.close_trade(
                    trade["id"], "ERROR", 0, 0, "Invalid stored side", observed_at=observed_at
                )
                if closed:
                    events.append((trade["id"], "ERROR"))
                continue
            price = bid if side == "BUY" else ask
            if not math.isfinite(price) or price <= 0:
                raise ValueError("Tick contains invalid executable price")
            # Temporal validity precedes STOP/TARGET evaluation; otherwise
            # invalid timestamps could be masked by a profitable exit.
            try:
                opened = _stored_opening(trade['opened_utc'])
            except (TypeError, ValueError):
                closed = self.ledger.close_trade(
                    trade["id"], "ERROR", price, 0, "Invalid trade opened timestamp",
                    observed_at=observed_at,
                )
                if closed:
                    events.append((trade["id"], "ERROR"))
                continue
            age_hours = (checked_at - opened).total_seconds() / 3600
            if age_hours < 0:
                closed = self.ledger.close_trade(
                    trade["id"], "ERROR", price, 0,
                    "Trade opened timestamp is in the future", observed_at=observed_at
                )
                if closed:
                    events.append((trade["id"], "ERROR"))
                continue
            if observed_at < opened:
                continue
            try:
                _, entry, stop, target = _stored_geometry(trade)
                stored_mfe = _stored_peak(trade["mfe_r"], "stored checker mfe_r")
                stored_mae = _stored_peak(trade["mae_r"], "stored checker mae_r")
            except (TypeError, ValueError):
                entry = stop = target = stored_mfe = stored_mae = math.nan
            valid_geometry = (
                all(math.isfinite(value) for value in (
                    entry, stop, target, stored_mfe, stored_mae
                ))
                and stored_mfe >= 0 and stored_mae >= 0
                and (
                    stop < entry < target
                    if side == "BUY"
                    else target < entry < stop
                )
            )
            if not valid_geometry:
                closed = self.ledger.close_trade(
                    trade["id"], "ERROR", price, 0, "Invalid stored geometry", observed_at=observed_at
                )
                if closed:
                    events.append((trade["id"], "ERROR"))
                continue
            risk = abs(entry - stop)
            if risk <= 0:
                closed = self.ledger.close_trade(
                    trade["id"], "ERROR", price, 0, "Invalid stored risk", observed_at=observed_at
                )
                if closed:
                    events.append((trade["id"], "ERROR"))
                continue
            favorable = (price - entry) / risk if side == "BUY" else (entry - price) / risk
            adverse = (entry - price) / risk if side == "BUY" else (price - entry) / risk
            mfe = max(stored_mfe, favorable)
            mae = max(stored_mae, adverse)
            action = "MONITOR"
            quote_age_hours = (observed_at - opened).total_seconds() / 3600
            if quote_age_hours >= self.expiry_hours:
                # A post-horizon quote cannot prove a WIN/LOSS within the
                # preregistered horizon. Persist its mark as censored evidence.
                action = "EXPIRED"
                closed = self.ledger.close_trade(
                    trade["id"], "EXPIRED", price, favorable,
                    "Quote observed after forward horizon; mark is not a horizon fill",
                    mfe, mae, observed_at=observed_at,
                )
                if not closed:
                    continue
            elif (side == "BUY" and price <= stop) or (side == "SELL" and price >= stop):
                pnl_r, action = -max(1.0, adverse), "STOP"
                closed = self.ledger.close_trade(
                    trade["id"], "LOSS", price, pnl_r, action, mfe, mae, observed_at=observed_at
                )
                if not closed:
                    continue
            elif (side == "BUY" and price >= target) or (side == "SELL" and price <= target):
                pnl_r, action = favorable, "TARGET"
                closed = self.ledger.close_trade(
                    trade["id"], "WIN", price, pnl_r, action, mfe, mae, observed_at=observed_at
                )
                if not closed:
                    continue
            else:
                if quote_age_hours < self.expiry_hours:
                    result = self.ledger.record_management_check(
                        trade["id"], price, mfe, mae, action, observed_at=observed_at
                    )
                    if not result.updated:
                        continue
                    events.extend((trade["id"], event_type) for event_type in result.event_types)

            events.append((trade["id"], action))
        return events