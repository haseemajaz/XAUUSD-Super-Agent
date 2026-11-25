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
- Fire-and-forget on a daemon thread with a 5-second socket timeout
  (per operation, not an overall deadline), so a dead or hanging
  endpoint can never stall or fail a scan cycle.
  Delivery failures are logged rate-limited via operational_log, and
  the URL is never logged in full (host only) — a webhook URL often
  embeds a secret token in its path.
- Delivery honesty (v2.5.143): only http/https URLs with a host are
  deliverable — anything else is a configuration error, logged at
  config load with the feature left off, never a per-alert thread
  traceback. A redirect that would downgrade the POST to a GET
  (301/302/303) is refused and logged as the delivery failure it
  is, instead of masquerading as success while the payload is
  silently dropped; method-preserving 307/308 redirects are
  followed with the body intact.
- Config completeness (v2.5.144): a URL with embedded
  credentials (http://user:pass@host/…) is likewise a
  configuration error. urllib cannot use URL userinfo — it
  keeps it in Request.host, so delivery would attempt a DNS
  lookup of the literal "user:pass@host" string and could only
  ever surface as a misleading network failure. The shape is
  rejected at validation instead; token-in-path URLs (the
  common chat/ntfy pattern) are unaffected.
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
_USER_AGENT = "xauusd-research-webhook/1"
_ALLOWED_SCHEMES = ("http", "https")


def _url_problem(url):
    """Why this URL cannot receive webhook deliveries, or None.

    Only http/https URLs with a host and no embedded credentials
    are deliverable. Anything else (a missing scheme, file://,
    ftp://, a hostless URL, garbage) is a configuration error —
    reported once at config load and again refused at delivery —
    instead of a thread traceback per alert (v2.5.143 audit, W2).
    A credential-bearing URL is the same class of error one shape
    further out: urllib keeps userinfo in Request.host, so it can
    never deliver and would only fail as a misleading network
    error (v2.5.144 audit, W5). The returned text never echoes
    more of the URL than its scheme: credentials live in the
    netloc/path and are never logged."""
    try:
        parts = urllib.parse.urlparse(url)
    except ValueError:
        return "unparseable URL"
    if parts.scheme.lower() not in _ALLOWED_SCHEMES:
        return "scheme is not http/https"
    if not parts.hostname:
        return "URL has no host"
    if parts.username is not None or parts.password is not None:
        return ("URL must not embed credentials — they cannot be "
                "used; configure the receiver to accept the POST "
                "without them, or use a token-in-path URL")
    return None


def _checked(url):
    """Return url if deliverable; log a configuration error and
    return "" (feature off) otherwise."""
    if not url:
        return ""
    problem = _url_problem(url)
    if problem is not None:
        warn_rate_limited(
            "webhook-alert-config",
            f"[Webhook] alert webhook URL is not deliverable "
            f"({problem}); webhook alerts are off. Configure an "
            f"http(s) URL via --webhook-url or ${ENV_VAR}.")
        return ""
    return url


def configured_url(config=None):
    """Resolve the webhook URL: explicit config wins, then the env var.

    Empty/unset means the feature is off — the default state. A
    configured value that fails _url_problem is logged once as a
    configuration error and also resolves to off, so a typo'd URL
    surfaces at startup instead of dying per-alert (W2)."""
    if config:
        value = config.get("alert_webhook_url")
        if value:
            return _checked(str(value).strip())
    return _checked(os.environ.get(ENV_VAR, "").strip())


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


class _NoDowngradeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse redirects that would downgrade the webhook POST.

    urllib's default handler follows a 301/302/303 to a POST by
    re-issuing it as a GET with an empty body; the receiver's 200
    for that GET then masquerades as a successful delivery while
    the payload is silently lost (v2.5.143 audit, W1). Returning
    None here makes urlopen raise HTTPError for the redirect
    response instead, which _deliver logs as the delivery failure
    it is. Method-preserving 307/308 redirects are followed with
    the body intact — the one redirect class that cannot lose the
    payload."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.get_method() == "POST":
            if code in (301, 302, 303):
                return None
            if code in (307, 308):
                return urllib.request.Request(
                    newurl, data=req.data, method="POST",
                    headers={"Content-Type": "application/json",
                             "User-Agent": _USER_AGENT})
        return super().redirect_request(req, fp, code, msg, headers,
                                        newurl)

    # The stock handler covers 301/302/303/307; route 308 through
    # the same path so redirect_request above gets to decide.
    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302


_OPENER = urllib.request.build_opener(_NoDowngradeRedirectHandler())


def _deliver(url, payload):
    """POST the payload once. Never raises; failures are rate-logged.

    Everything — scheme check, body encoding, Request construction
    — lives inside the try on purpose: construction used to sit
    outside it, so a malformed URL raised ValueError before the
    try, killing the delivery thread with a stderr traceback and
    no log line (v2.5.143 audit, W2)."""
    try:
        problem = _url_problem(url)
        if problem is not None:
            raise ValueError(f"webhook URL not deliverable ({problem})")
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            url, data=body, method="POST",
            headers={"Content-Type": "application/json",
                     "User-Agent": _USER_AGENT})
        with _OPENER.open(request, timeout=TIMEOUT_SECONDS) as resp:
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
