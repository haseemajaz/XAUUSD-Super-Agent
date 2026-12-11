"""Outbound webhook alert sink (v2.5.142, FE1).

One event in v1: ``setup_admitted`` — fired from alerts.fire_alert at
the same moment the console/log/sound/desktop alerts fire, i.e. only
for a signal that passed the grade/confidence gates, survived the
AlertDeduplicator cooldown, and was admitted as a paper trade by the
ledger. The deduplicator therefore defines the webhook cadence too:
no per-scan or per-signal spam.

Two journal events were added in v2.5.146 (the FE1 stretch events),
riding this same sink, config and delivery discipline:

- ``cycle_withheld`` — fired once per cycle-journal recovery pass
  that marked at least one staged cycle ``recovered_incomplete``
  (the count ``recover_cycles()`` returns, at the scanner and web
  server startup call sites). This is the "research has stopped"
  signal: a previous run ended with cycles unfinished. Payload:
  the withheld count plus the store (database file) it happened
  in. A recovery pass runs once per process start, so the event
  is naturally rare; an additional per-process throttle (at most
  one dispatch per WITHHELD_THROTTLE_SECONDS) keeps a flapping
  peer that restarts in a loop from turning it into spam. The
  event is NOT behind the AlertDeduplicator — that is setup-scoped
  and pattern-keyed, the wrong shape for a journal event.
- ``cycle_recovered`` — fired when ``commit_cycle()`` reports
  ``committed_after_recovery``: a cycle that had been reaped as
  incomplete was finished by its owner after all. The transition
  happens exactly once per cycle id, so the event is
  self-limiting and needs no dedupe or throttle state.

Neither journal event fires when no webhook URL is configured —
the default-off posture covers all three events, and with the
feature off the journal paths behave exactly as before.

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

import ipaddress
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from operational_log import warn_rate_limited

ENV_VAR = "XAUUSD_ALERT_WEBHOOK_URL"
TIMEOUT_SECONDS = 5.0
# Minimum seconds between cycle_withheld dispatches in one process.
# Matches the warn_rate_limited default interval: a recovery pass is
# a once-per-startup event, so this only bites a peer flapping in a
# restart loop (v2.5.144 audit, stretch-event scoping).
WITHHELD_THROTTLE_SECONDS = 300.0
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
    # v2.5.150 L4: port/host syntax is validated here, in the one
    # check config load, delivery and doctor all share — a bad
    # port (:abc, :99999) or a space/underscore host previously
    # passed validation (doctor PASS) yet could never deliver.
    # The problem text names neither host nor port value.
    try:
        port = parts.port
    except ValueError:
        return "URL port is invalid"
    if port is not None and not 1 <= port <= 65535:
        return "URL port is invalid"
    if not _host_is_valid(parts.hostname):
        return "URL host is invalid"
    return None


_HOST_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")


def _host_is_valid(hostname):
    """DNS-name / IP-literal syntax only (hostname arrives
    lowercased from urlparse). Single labels (localhost, a LAN
    name) and one trailing dot (FQDN root) are valid; spaces,
    underscores, empty labels and %-escapes are not."""
    if ":" in hostname:  # IPv6 literal, brackets already stripped
        try:
            ipaddress.IPv6Address(hostname)
        except ValueError:
            return False
        return True
    host = hostname[:-1] if hostname.endswith(".") else hostname
    if not host or len(host) > 253:
        return False
    return all(_HOST_LABEL.match(label) and len(label) <= 63
               for label in host.split("."))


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


def build_cycle_withheld_payload(withheld_count, store, symbol=""):
    """The cycle_withheld event body: journal facts only.

    ``store`` is the database file name the recovery pass ran
    against (never a full path — payloads leave the machine).
    recover_cycles() returns a count, not identifiers, so the
    payload carries the count and nothing it would take a new
    query to learn."""
    return {
        "event": "cycle_withheld",
        "version": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "symbol": str(symbol or ""),
        "store": str(store or ""),
        "withheld_count": int(withheld_count),
        "note": ("Scan cycles were left unfinished by a previous "
                 "run and marked recovered_incomplete — research "
                 "was interrupted. Notification only; execution "
                 "remains disabled."),
    }


def build_cycle_recovered_payload(cycle_id, store, symbol=""):
    """The cycle_recovered event body: journal facts only."""
    return {
        "event": "cycle_recovered",
        "version": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "symbol": str(symbol or ""),
        "store": str(store or ""),
        "cycle_id": str(cycle_id),
        "note": ("A scan cycle previously marked "
                 "recovered_incomplete has now committed "
                 "(committed_after_recovery). Notification only; "
                 "execution remains disabled."),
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
            f"[Webhook] {payload.get('event', 'webhook')} delivery to "
            f"{_host_only(url)} failed ({type(exc).__name__}); "
            f"alerting continues locally.")


def _dispatch(url, payload):
    """Fire-and-forget: POST payload on a daemon thread.

    The caller never waits on the network and never sees a delivery
    error; _deliver logs failures rate-limited."""
    thread = threading.Thread(target=_deliver, args=(str(url), payload),
                              name="webhook-alert", daemon=True)
    thread.start()
    return True


def notify_setup_admitted(pattern, symbol, trade_id, url):
    """Dispatch setup_admitted on a daemon thread. Returns True when a
    delivery was dispatched, False when the feature is off (no URL).

    Fire-and-forget: the caller (a scan cycle) never waits on the
    network and never sees a delivery error."""
    if not url:
        return False
    payload = build_setup_admitted_payload(pattern, symbol, trade_id)
    return _dispatch(url, payload)


_withheld_lock = threading.Lock()
_withheld_last_dispatch = None  # time.monotonic() of last dispatch


def notify_cycle_withheld(withheld_count, store, url, symbol=""):
    """Dispatch cycle_withheld for one recovery pass. Returns True
    when a delivery was dispatched, False when the feature is off,
    the pass withheld nothing, or the per-process throttle is still
    cooling down (the suppressed dispatch is logged rate-limited).

    Called from the journal recovery paths at startup; like every
    notify here it never raises into its caller and never waits on
    the network."""
    global _withheld_last_dispatch
    try:
        if not url or int(withheld_count) < 1:
            return False
        now = time.monotonic()
        with _withheld_lock:
            # None = no dispatch yet this process. A 0.0 sentinel
            # would suppress the first dispatch on any machine
            # booted less than WITHHELD_THROTTLE_SECONDS ago, since
            # time.monotonic() counts from boot (first CI run).
            if (_withheld_last_dispatch is not None
                    and now - _withheld_last_dispatch
                    < WITHHELD_THROTTLE_SECONDS):
                warn_rate_limited(
                    "webhook-cycle-withheld-throttle",
                    "[Webhook] cycle_withheld suppressed by the "
                    "per-process throttle (a recovery pass already "
                    "alerted recently); the journal itself is "
                    "unaffected.")
                return False
            _withheld_last_dispatch = now
        payload = build_cycle_withheld_payload(withheld_count, store,
                                               symbol)
        return _dispatch(url, payload)
    except Exception:
        return False


def notify_cycle_recovered(cycle_id, store, url, symbol=""):
    """Dispatch cycle_recovered for one committed_after_recovery
    transition. Returns True when a delivery was dispatched, False
    when the feature is off (no URL).

    No dedupe or throttle: commit_cycle reports the transition
    exactly once per cycle id, so the event cannot repeat for the
    same cycle. Never raises into the journal commit path."""
    try:
        if not url:
            return False
        payload = build_cycle_recovered_payload(cycle_id, store, symbol)
        return _dispatch(url, payload)
    except Exception:
        return False
