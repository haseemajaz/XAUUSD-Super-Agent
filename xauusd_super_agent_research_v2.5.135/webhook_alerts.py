"""Outbound webhook alert sink (v2.5.142, FE1).

One event in v1: ``setup_admitted`` — fired from alerts.fire_alert at
the same moment the console/log/sound/desktop alerts fire, i.e. only
for a signal that passed the grade/confidence gates, survived the
AlertDeduplicator cooldown, and was admitted as a paper trade by the
ledger. The deduplicator therefore defines the webhook cadence too:
no per-scan or per-signal spam.

Design constraints, all deliberate:

- OFF by default. No URL is configured anywhere in the shipped code;
  the feature activates only when the user sets the scanner's
  --webhook-url flag or the XAUUSD_ALERT_WEBHOOK_URL environment
  variable.
- Outbound-only. This module POSTs to the configured URL and adds no
  inbound surface of any kind — no route, no listener.
- Stdlib only (urllib.request); no new dependency.
- Fire-and-forget on a daemon thread with a 5-second timeout, so a
  dead or hanging endpoint can never stall or fail a scan cycle.
  Delivery failures are logged rate-limited via operational_log, and
  the URL is never logged in full (host only) — a webhook URL often
  embeds a secret token in its path.
- The payload is the same research data the local desktop toast
  already displays (symbol, pattern, levels, grade, paper trade id).
  It is a notification of a research signal, not an order; the
  research-only boundary is untouched and execution stays disabled.
"""
from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from operational_log import warn_rate_limited

ENV_VAR = "XAUUSD_ALERT_WEBHOOK_URL"
TIMEOUT_SECONDS = 5.0


def configured_url(config=None):
    """Resolve the webhook URL: explicit config wins, then the env var.

    Empty/unset means the feature is off — the default state."""
    if config:
        value = config.get("alert_webhook_url")
        if value:
            return str(value).strip()
    return os.environ.get(ENV_VAR, "").strip()


def _host_only(url):
    try:
        return urllib.parse.urlparse(url).hostname or "<unparseable>"
    except ValueError:
        return "<unparseable>"


def build_setup_admitted_payload(pattern, symbol, trade_id):
    """The setup_admitted event body: research data only."""
    return {
        "event": "setup_admitted",
        "version": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "symbol": str(symbol or ""),
        "timeframe": str(pattern.timeframe),
        "pattern": str(pattern.name),
        "signal": str(pattern.signal),
        "grade": str(getattr(pattern, "_grade", "C")),
        "confidence": round(float(pattern.confidence), 1),
        "entry": float(pattern.entry),
        "stop_loss": float(pattern.stop_loss),
        "take_profit": float(pattern.take_profit),
        "rr": float(pattern.rr),
        "paper_trade_id": trade_id,
        "note": ("Research signal notification — not an order. "
                 "Execution remains disabled."),
    }


def _deliver(url, payload):
    """POST the payload once. Never raises; failures are rate-logged."""
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "User-Agent": "xauusd-research-webhook/1"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as resp:
            resp.read()
    except Exception as exc:  # delivery is best-effort by design
        warn_rate_limited(
            "webhook-alert-delivery",
            f"[Webhook] setup_admitted delivery to {_host_only(url)} "
            f"failed ({type(exc).__name__}); alerting continues locally.")


def notify_setup_admitted(pattern, symbol, trade_id, url):
    """Dispatch setup_admitted on a daemon thread. Returns True when a
    delivery was dispatched, False when the feature is off (no URL).

    Fire-and-forget: the caller (a scan cycle) never waits on the
    network and never sees a delivery error."""
    if not url:
        return False
    payload = build_setup_admitted_payload(pattern, symbol, trade_id)
    thread = threading.Thread(target=_deliver, args=(str(url), payload),
                              name="webhook-alert", daemon=True)
    thread.start()
    return True
