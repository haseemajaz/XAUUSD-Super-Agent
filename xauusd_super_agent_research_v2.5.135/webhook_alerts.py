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

Per-event toggles, a test ping and outcome logging were added in
v2.5.150 (Bundle D, webhook operability):

- ``--webhook-events`` / ``XAUUSD_ALERT_WEBHOOK_EVENTS`` select
  which of the three events may dispatch (comma-separated). Unset
  means all three — the back-compatible default when a URL is
  configured. The gate lives inside the ``notify_*`` functions,
  so every call site (scanner setup/withheld/recovered, web-app
  withheld/recovered) is covered by construction. An invalid
  selection (unknown, empty or duplicated name) is a
  configuration error: it is logged and every event stays off,
  rather than silently enabling events the user tried to
  restrict or silently dropping the ones they named.
- ``scanner.py --webhook-test`` sends one synchronous, labelled
  ``webhook_test`` ping to the configured URL and exits without
  starting the scanner or touching MT5. The test event is not
  one of the toggleable events and the toggles deliberately do
  not gate it — its whole purpose is verifying the receiver —
  but an invalid event selection is still reported in its
  output, and the URL goes through the same validation,
  credential rejection and redirect refusal as a real delivery.
- Every delivery outcome is logged (history-lite): INFO
  ``outcome=delivered`` / ``outcome=skipped`` lines and the
  existing rate-limited WARN for ``outcome=failed``, always
  host-only, never the URL or payload.

Alert-history lite was added in v2.5.151 (Bundle B): each
dispatch outcome is also appended, at dispatch time, to
``data/webhook_outcomes.jsonl`` — timestamp, event, outcome
(delivered / failed / skipped / suppressed), host only, error
type / reason class, and the process label (scanner / web).
The web app's outcomes were previously stderr-only and vanished;
the JSONL is now their persistent record (stderr behaviour is
unchanged). Failures are recorded independently of the 300 s
rate-limited WARN, so the history counts every failure the log
suppresses, and toggle-skipped / throttle-suppressed dispatches
are recorded as such rather than vanishing. The write is
best-effort and never fails or blocks delivery. The file is
bounded: once it grows past HISTORY_MAX_BYTES it is pruned to
the newest HISTORY_KEEP_RECORDS records no older than
HISTORY_MAX_AGE_DAYS days (unreadable lines are dropped at
prune; the prune temp file is per-process, so the scanner and
web prunes cannot interleave writes into one shared temp).
Reads are bounded too: only the newest HISTORY_READ_MAX_BYTES
are read, with any older head counted corrupt and flagged
truncated rather than silently ignored (v2.5.152 Bundle A).
Outcome visibility (v2.5.152 Bundle B): the dashboard block also
renders the recorded outcome counts (by outcome, event and
process, plus the latest record) from the existing
/api/system/status route — scope-labelled as covering BOTH
processes, unlike the configuration block above it, which is the
web process's environment only. The summary read is cached
against the file's device+inode+mtime+size (short TTL) so
dashboard polling does not re-read the file, and it is
failure-isolated: a missing or unreadable history is an honest
empty/unavailable summary, never a failed status route. The
digest renders the same by-event counts, latest record and
truncation note as the doctor.
No schema bump and no new route: the doctor tails the file and the digest counts it. The URL, its path/query and any
credentials are never written — host only, exactly like the
logs.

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
  traceback. The explicit --webhook-url flag is validated at load
  too (v2.5.151 Bundle A): an undeliverable flag value is a usage
  error, exactly like an invalid --webhook-events list, and an
  explicit ``--webhook-url ""`` is the documented off switch that
  overrides a configured environment variable. A redirect that
  would downgrade the POST to a GET (301/302/303) is refused and
  logged as the delivery failure it is, instead of masquerading
  as success while the payload is silently dropped;
  method-preserving 307/308 redirects are followed with the body
  intact only when the target passes the same validation as the
  configured URL, stays on the same host, and does not downgrade
  https to http (v2.5.151 Bundle A, B-L1) — a receiver must not be
  able to forward the payload somewhere the user never configured.
  The outcome log names the actual target host (host only, as
  always) when a redirect is refused or followed.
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
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app_paths import DATA_DIR
from operational_log import warn_rate_limited

ENV_VAR = "XAUUSD_ALERT_WEBHOOK_URL"
EVENTS_ENV_VAR = "XAUUSD_ALERT_WEBHOOK_EVENTS"
# The toggleable events, in catalogue order. webhook_test is
# deliberately not among them: it is the explicit --webhook-test
# ping, not a research/journal event, and cannot be selected (or
# deselected) through the event list.
ALL_EVENTS = ("setup_admitted", "cycle_withheld", "cycle_recovered")
TEST_EVENT = "webhook_test"
# Every event name a history record can carry, in catalogue
# order: the zero-filled by_event vocabulary the dashboard
# summary, the doctor line and the digest render share, so a
# zero for an event is an explicit zero, never an absence.
EVENT_VOCABULARY = ALL_EVENTS + (TEST_EVENT, "webhook")
TIMEOUT_SECONDS = 5.0
# Same logger operational_log uses, so outcome lines land wherever
# the host process already sends its operational log.
_LOGGER = logging.getLogger("xauusd")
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

    Empty/unset means the feature is off — the default state. An
    explicit empty config value is the documented off switch: it
    overrides a configured environment variable instead of falling
    through to it (v2.5.151 Bundle A; the scanner's
    ``--webhook-url ""``). A configured value that fails
    _url_problem is logged once as a configuration error and also
    resolves to off, so a typo'd URL surfaces at startup instead
    of dying per-alert (W2)."""
    if config and config.get("alert_webhook_url") is not None:
        return _checked(str(config["alert_webhook_url"]).strip())
    return _checked(os.environ.get(ENV_VAR, "").strip())


def parse_webhook_url_arg(value):
    """Validate an explicit --webhook-url flag value at load.

    Load-time parity with the env form and with --webhook-events
    (v2.5.151 Bundle A): an undeliverable explicit URL used to be
    accepted at parse and only surfaced at the first delivery
    attempt. Now it raises ValueError (the scanner turns it into
    an argparse usage error, exit 2) — the message carries the
    _url_problem text only, never the URL itself, whose path may
    hold a secret token. An empty/blank value is the documented
    off switch: it returns "" and overrides any URL configured
    via $XAUUSD_ALERT_WEBHOOK_URL for that process."""
    text = str(value or "").strip()
    if not text:
        return ""
    problem = _url_problem(text)
    if problem is not None:
        raise ValueError(
            f"webhook URL is not deliverable ({problem}); "
            "configure an http(s) URL without embedded "
            "credentials, or pass --webhook-url \"\" to turn "
            "webhook alerts off")
    return text


def parse_event_selection(value):
    """Parse a webhook event selection into a frozenset of events.

    Accepts the comma-separated string form (the
    --webhook-events flag / $XAUUSD_ALERT_WEBHOOK_EVENTS shape)
    or an iterable of names (the internal config shape).
    Whitespace around names is ignored and names are matched
    case-insensitively. Anything else is a ValueError: an empty
    selection, an empty entry (``a,,b``), an unknown name, or a
    duplicated name — a duplicate usually means a mistyped
    second event, so it is refused rather than silently
    deduplicated. The error text never echoes an unknown token:
    a URL pasted into the events variable by mistake must not
    leak its secret path into a log or the doctor line (only
    valid event names, which are public, are ever named).

    One deliberate exception: an empty set/frozenset is the
    already-resolved "no events enabled" state
    configured_events() returns for an invalid selection, so it
    parses to itself instead of erroring again at every gate."""
    valid = ", ".join(ALL_EVENTS)
    if isinstance(value, (set, frozenset)):
        names = list(value)
        if not names:
            return frozenset()
    elif isinstance(value, str):
        if not value.strip():
            raise ValueError(
                "webhook event list is empty — name at least one "
                f"of {valid}, or omit the setting entirely to "
                "enable all events")
        names = value.split(",")
    elif isinstance(value, (list, tuple)):
        names = list(value)
        if not names:
            raise ValueError(
                "webhook event list is empty — name at least one "
                f"of {valid}, or omit the setting entirely to "
                "enable all events")
    else:
        raise ValueError(
            "webhook event selection must be a comma-separated "
            f"list of event names ({valid})")
    selected = set()
    for raw in names:
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError(
                "webhook event list contains an empty entry — "
                f"name events from {valid}, separated by commas")
        name = raw.strip().lower()
        if name not in ALL_EVENTS:
            raise ValueError(
                "unknown webhook event name — valid events are "
                f"{valid} (the test ping is not selectable; it is "
                "sent only by an explicit --webhook-test)")
        if name in selected:
            raise ValueError(
                f"webhook event '{name}' is listed more than "
                "once — list each event at most once")
        selected.add(name)
    return frozenset(selected)


def event_selection_problem(value):
    """Why this event selection is invalid, or None (doctor)."""
    try:
        parse_event_selection(value)
    except ValueError as exc:
        return str(exc)
    return None


def format_events(events):
    """Enabled events in catalogue order, for logs/doctor/help."""
    ordered = [name for name in ALL_EVENTS if name in events]
    return ", ".join(ordered) if ordered else "none"


def _events_checked(value):
    """Parse a selection; on error log a configuration error and
    return the empty set (every event off). Mirrors _checked for
    the URL: a typo surfaces once, rate-limited, and the feature
    stays off instead of guessing which events were meant."""
    try:
        return parse_event_selection(value)
    except ValueError as exc:
        warn_rate_limited(
            "webhook-event-config",
            f"[Webhook] alert webhook event selection is invalid "
            f"({exc}); webhook alerts are off. Configure a "
            f"comma-separated list via --webhook-events or "
            f"${EVENTS_ENV_VAR}, or omit it to enable all events.")
        return frozenset()


def configured_events(config=None, env=None):
    """Resolve the enabled webhook events: explicit config wins,
    then the env var, then all events (the back-compatible
    default when a URL is configured).

    ``config`` is the scanner config dict; its
    ``alert_webhook_events`` value is the parsed --webhook-events
    flag, so flag-over-env precedence falls out of the same
    shape configured_url uses. An unset or blank env var means
    "not configured" (all events), matching the URL variable's
    convention; a non-blank invalid value is a configuration
    error that turns every event off (see _events_checked)."""
    if config:
        value = config.get("alert_webhook_events")
        if value is not None:
            return _events_checked(value)
    raw = (os.environ if env is None else env).get(EVENTS_ENV_VAR)
    if raw is None or not str(raw).strip():
        return frozenset(ALL_EVENTS)
    return _events_checked(raw)


def _resolve_events(events):
    """The enabled set for one notify call: None resolves from
    the environment (the web app's shape; the scanner passes its
    parsed flag explicitly), anything else is parsed strictly,
    with an invalid selection logging once and disabling all."""
    if events is None:
        return configured_events()
    return _events_checked(events)


def _gate(event, url, events, process="scanner"):
    """May this event dispatch to this URL? The per-event toggle
    gate every notify_* shares, so all call sites are covered.

    No URL means the feature is off and stays silent, exactly as
    before toggles existed (and records nothing: no dispatch was
    decided). A configured URL with the event toggled off logs
    one INFO outcome=skipped line (host only) and records the
    skipped outcome in the history JSONL: the cadence is already
    bounded upstream (alert dedupe for setup_admitted, the
    throttle/startup shape for the journal events), so this
    cannot become per-scan spam."""
    if not url:
        return False
    if event not in _resolve_events(events):
        _LOGGER.info(
            f"[Webhook] {event} outcome=skipped (event disabled "
            f"by the webhook event selection; host: "
            f"{_host_only(url)})")
        record_outcome(event, "skipped", _host_only(url),
                       process=process, reason="event_disabled")
        return False
    return True


def _host_only(url):
    try:
        return urllib.parse.urlparse(url).hostname or "<unparseable>"
    except ValueError:
        return "<unparseable>"


# ── Alert-history lite (v2.5.151 Bundle B) ────────────────────
# Append-only outcome JSONL in the data directory, beside the
# databases it describes. One record per dispatch decision,
# written at dispatch time by whichever process dispatched
# (scanner or web), so the web app's outcomes — previously
# stderr-only — persist too. Fields are a fixed whitelist:
# ts_utc, event, outcome, host, process, error, reason. The URL,
# its path/query and any credentials are never written; host is
# validated host syntax or a fixed placeholder, error is an
# exception type name (length-capped on write and on read), and
# reason is one of a fixed vocabulary, so the writer cannot put
# a secret into the file through any field. The reader enforces
# the same shape and caps on a hand-edited file, but a short
# identifier-shaped planted error is indistinguishable from a
# type name — the caps bound what can be echoed, they cannot
# prove a hand-edited file secret-free (v2.5.152 Bundle A).
HISTORY_FILENAME = "webhook_outcomes.jsonl"
HISTORY_MAX_BYTES = 512 * 1024
HISTORY_KEEP_RECORDS = 1000
HISTORY_MAX_AGE_DAYS = 90
# Reader bounds (v2.5.152 Bundle A, audit L3): a planted huge
# file must not be read whole by the doctor/digest/prune, and a
# planted error value must not be echoed whole. The read cap is
# a tail read (newest records are at the end); the error cap is
# generous for a qualified exception type name.
HISTORY_READ_MAX_BYTES = 8 * HISTORY_MAX_BYTES
HISTORY_ERROR_MAX_CHARS = 64
_HISTORY_OUTCOMES = ("delivered", "failed", "skipped", "suppressed")
_HISTORY_REASONS = ("event_disabled", "withheld_throttle",
                    "redirect_refused", "not_deliverable")
_HISTORY_PROCESSES = ("scanner", "web")
_HISTORY_FIELDS = frozenset(
    ("ts_utc", "event", "outcome", "host", "process", "error",
     "reason"))
_history_lock = threading.Lock()
# Outcome-summary scopes (v2.5.152 Bundle B): the configuration
# block is the web process's environment only, while recorded
# outcomes cover both processes appending to the one file. The
# payload carries both scope labels so no surface has to guess.
CONFIG_SCOPE = "web_process_environment"
OUTCOME_SCOPE = "scanner_and_web"
# Dashboard polling is ~30 s and may come from several tabs; the
# summary is cached keyed by the file's (device, inode, mtime_ns,
# size), so an unchanged file is not re-read. The TTL only bounds
# staleness for the pathological same-device+inode+mtime+size
# replacement — an in-place rewrite that also forges the mtime
# back within the TTL (v2.5.153 Bundle A narrowed the v2.5.152
# mtime+size key with the device+inode, so a replace — including
# the prune's os.replace — always invalidates; only a deliberate
# same-inode, same-size, forged-mtime rewrite can still serve
# stale counts, and only until the TTL lapses).
OUTCOME_CACHE_TTL_SECONDS = 60.0
_outcome_cache_lock = threading.Lock()
_outcome_cache = {}


def history_path(data_dir=None):
    """The outcome-history file for a data directory.

    Defaults to the app data dir (anchored to the project folder,
    so each multi-instance copy keeps its own history); the
    doctor passes its --data-dir so it tails the file that
    belongs to the installation it is checking."""
    return Path(data_dir) / HISTORY_FILENAME if data_dir is not None \
        else DATA_DIR / HISTORY_FILENAME


def _history_host(host):
    """A host safe to persist: valid host syntax, else a fixed
    placeholder. _host_only already strips userinfo/path/query;
    this additionally refuses arbitrary strings, so nothing but a
    hostname (or the placeholder) can land in the file."""
    if isinstance(host, str) and host and _host_is_valid(host):
        return host
    return "<invalid-host>"


def _prune_history(path, now):
    """Bound the history file; caller holds _history_lock.

    Runs only once the file has grown past HISTORY_MAX_BYTES:
    keeps the newest HISTORY_KEEP_RECORDS valid records no older
    than HISTORY_MAX_AGE_DAYS, dropping unreadable lines, and
    rewrites via a same-directory temp file + os.replace. The
    temp name is per-process (v2.5.152 Bundle A, audit L1): the
    scanner and web processes previously pruned through one
    shared ``.tmp`` name, so a peer replace mid-write could
    install a truncated history. Records appended by the other
    process after this prune read the file can still be lost to
    the replace (last replace wins) — accepted and documented:
    this is a best-effort outcome history, not a ledger, and
    the alternative (a lock file / schema) is exactly the
    weight lite avoids."""
    try:
        if path.stat().st_size <= HISTORY_MAX_BYTES:
            return
    except OSError:
        return
    cutoff = now - timedelta(days=HISTORY_MAX_AGE_DAYS)
    kept = []
    for record in read_history(path)["records"]:
        try:
            stamp = datetime.fromisoformat(record["ts_utc"])
        except ValueError:
            continue
        if stamp >= cutoff:
            kept.append(record)
    kept = kept[-HISTORY_KEEP_RECORDS:]
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as handle:
            for record in kept:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
        os.replace(tmp, path)
    except BaseException:
        # Never leave this process's prune temp behind on failure.
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def record_outcome(event, outcome, host, process="scanner",
                   error=None, reason=None, path=None, now=None):
    """Append one dispatch outcome to the history JSONL.

    Best-effort by design: returns True when the record was
    written, False on any failure, and never raises — a history
    write must never fail or block delivery (it runs on the
    delivery thread for delivered/failed, and inline for the
    gate's skipped/suppressed decisions, where it is one bounded
    append). Recording is independent of the rate-limited WARN:
    every failure is counted here even when the log line is
    suppressed."""
    try:
        if outcome not in _HISTORY_OUTCOMES:
            return False
        record = {
            "ts_utc": (now or datetime.now(timezone.utc)).isoformat(),
            "event": event if event in ALL_EVENTS + (TEST_EVENT,)
                     else "webhook",
            "outcome": outcome,
            "host": _history_host(host),
            "process": process if process in _HISTORY_PROCESSES
                       else "scanner",
            "error": error if isinstance(error, str)
                     and len(error) <= HISTORY_ERROR_MAX_CHARS
                     and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", error)
                     else None,
            "reason": reason if reason in _HISTORY_REASONS else None,
        }
        target = Path(path) if path is not None else history_path()
        line = json.dumps(record, sort_keys=True) + "\n"
        with _history_lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            # Crash-torn last line (v2.5.152 Bundle A, audit L4):
            # if the file does not end with a newline, terminate
            # that partial line first, or this record would be
            # concatenated onto it and both would be lost as one
            # corrupt line. The torn fragment stays corrupt and
            # is dropped at the next prune.
            prefix = ""
            try:
                if target.stat().st_size > 0:
                    with target.open("rb") as handle:
                        handle.seek(-1, os.SEEK_END)
                        if handle.read(1) != b"\n":
                            prefix = "\n"
            except FileNotFoundError:
                prefix = ""
            with target.open("a", encoding="utf-8") as handle:
                handle.write(prefix + line)
            _prune_history(target,
                           now or datetime.now(timezone.utc))
        return True
    except Exception:
        return False


def _valid_history_record(value):
    """A parsed line is a history record only if it matches the
    exact field whitelist, vocabularies and length caps —
    anything else (hand-edited, foreign, over-length) counts as
    corrupt and is never surfaced by the doctor/digest readers.
    Shape alone cannot prove a hand-edited value secret-free: a
    short identifier-shaped planted error passes as a type name
    would, which is why the error length is capped here and
    truncated again in the doctor (audit L3)."""
    if not isinstance(value, dict) or set(value) != _HISTORY_FIELDS:
        return False
    if value["event"] not in ALL_EVENTS + (TEST_EVENT, "webhook"):
        return False
    if value["outcome"] not in _HISTORY_OUTCOMES:
        return False
    if value["process"] not in _HISTORY_PROCESSES:
        return False
    if value["host"] != "<invalid-host>" and not (
            isinstance(value["host"], str)
            and _host_is_valid(value["host"])):
        return False
    if value["error"] is not None and not (
            isinstance(value["error"], str)
            and len(value["error"]) <= HISTORY_ERROR_MAX_CHARS
            and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*",
                             value["error"])):
        return False
    if value["reason"] is not None \
            and value["reason"] not in _HISTORY_REASONS:
        return False
    try:
        stamp = datetime.fromisoformat(value["ts_utc"])
    except (TypeError, ValueError):
        return False
    return stamp.tzinfo is not None


def read_history(path=None):
    """Read the outcome history: {exists, records, corrupt, truncated}.

    Missing file is the honest fresh-install state (exists
    False, no records), not an error. Blank lines are ignored;
    every other line that is not a valid record counts as
    corrupt and is skipped — one bad line never hides the rest.
    Read-only; never creates the file.

    Bounded (v2.5.152 Bundle A): at most HISTORY_READ_MAX_BYTES
    are read, from the tail (newest records last), so a planted
    huge file cannot be loaded whole. When the head is skipped,
    ``truncated`` is True and the skipped head counts as one
    corrupt entry — counts then describe the tail only, said
    plainly instead of silently. When the tail cut lands exactly
    on a line boundary the first tail line is a complete record
    and is kept (v2.5.153 Bundle A); only a genuinely partial
    first line is discarded."""
    target = Path(path) if path is not None else history_path()
    result = {"exists": False, "records": [], "corrupt": 0,
              "truncated": False}
    try:
        with target.open("rb") as handle:
            size = handle.seek(0, os.SEEK_END)
            start = max(0, size - HISTORY_READ_MAX_BYTES)
            handle.seek(start)
            raw_bytes = handle.read()
    except FileNotFoundError:
        return result
    except OSError:
        result["exists"] = True
        result["corrupt"] = 1
        return result
    result["exists"] = True
    if start > 0:
        result["truncated"] = True
        result["corrupt"] += 1
        # Discard the partial first line the tail cut through —
        # but only when the cut is actually mid-line. When the
        # cut lands exactly on a line boundary the first tail
        # line is a complete, valid record: discarding it (as
        # the v2.5.152 code did unconditionally) silently lost
        # one valid record while the skipped head was already
        # accounted for by the corrupt count above (v2.5.153
        # Bundle A). The byte just before the cut tells which
        # case this is: a newline there means the cut is on a
        # boundary.
        try:
            with target.open("rb") as handle:
                handle.seek(start - 1)
                boundary = handle.read(1) == b"\n"
        except OSError:
            boundary = False
        if not boundary:
            newline = raw_bytes.find(b"\n")
            raw_bytes = raw_bytes[newline + 1:] \
                if newline >= 0 else b""
    text = raw_bytes.decode("utf-8", errors="replace")
    for raw in text.splitlines():
        if not raw.strip():
            continue
        try:
            value = json.loads(raw)
        except ValueError:
            result["corrupt"] += 1
            continue
        if _valid_history_record(value):
            result["records"].append(value)
        else:
            result["corrupt"] += 1
    return result


def history_summary(path=None, since=None):
    """Outcome counts for the doctor tail / digest line.

    With ``since`` (an aware datetime) only records at or after
    it are counted — the digest's period window. Corrupt lines
    cannot be dated, so they are reported alongside either way,
    never silently folded into a count. ``last`` is the newest
    counted record (file order), or None."""
    read = read_history(path)
    records = read["records"]
    if since is not None:
        records = [r for r in records
                   if datetime.fromisoformat(r["ts_utc"]) >= since]
    by_outcome = {name: 0 for name in _HISTORY_OUTCOMES}
    by_event = {}
    by_process = {name: 0 for name in _HISTORY_PROCESSES}
    for record in records:
        by_outcome[record["outcome"]] += 1
        by_event[record["event"]] = by_event.get(record["event"], 0) + 1
        by_process[record["process"]] += 1
    return {
        "exists": read["exists"],
        "total": len(records),
        "by_outcome": by_outcome,
        "by_event": by_event,
        "by_process": by_process,
        "corrupt": read["corrupt"],
        "truncated": read["truncated"],
        "last": records[-1] if records else None,
    }


def _empty_outcome_summary(available):
    return {
        "scope": OUTCOME_SCOPE,
        "available": available,
        "exists": False,
        "total": 0,
        "by_outcome": {name: 0 for name in _HISTORY_OUTCOMES},
        "by_event": {name: 0 for name in EVENT_VOCABULARY},
        "by_process": {name: 0 for name in _HISTORY_PROCESSES},
        "corrupt": 0,
        "truncated": False,
        "last": None,
    }


def _copy_outcome_summary(summary):
    copied = dict(summary)
    copied["by_outcome"] = dict(summary["by_outcome"])
    copied["by_event"] = dict(summary["by_event"])
    copied["by_process"] = dict(summary["by_process"])
    copied["last"] = (dict(summary["last"])
                      if summary["last"] is not None else None)
    return copied


def outcome_summary(path=None):
    """Recorded-outcome summary for the dashboard (Bundle B).

    Scope is BOTH processes: scanner and web append to the same
    history file, unlike ``web_status`` (web environment only) —
    the ``scope`` field says so in the payload itself. Carries
    the ``history_summary`` data (total, by_outcome, by_event
    zero-filled over the known event vocabulary, by_process,
    corrupt, truncated, last) with host-only fields only: the
    reader's whitelist already guarantees no URL, token or
    credential can appear, and the error value is length-capped.

    Bounded/cached against dashboard polling: a single-entry
    cache keyed by the file's (path, device, inode, mtime_ns,
    size) with a short TTL — stat is cheap, the file is re-read
    only when it changed (or the TTL lapses). A replace (a new
    inode) always invalidates, even at the same mtime+size; the
    residual hole is an in-place rewrite with a forged mtime
    and the same size, stale at most until the TTL lapses
    (v2.5.153 Bundle A). Failure-isolated: never raises.
    A missing file is the honest empty state (available, not
    exists); an unexpected read failure reports available=False
    with zeroed counts rather than claiming nothing happened,
    so the status route can never 500 because of history.
    """
    try:
        target = Path(path) if path is not None else history_path()
        try:
            stat = target.stat()
            stat_key = (str(target), stat.st_dev, stat.st_ino,
                        stat.st_mtime_ns, stat.st_size)
        except FileNotFoundError:
            stat_key = (str(target), None, None, None, None)
        now = time.monotonic()
        with _outcome_cache_lock:
            cached = _outcome_cache.get("entry")
            if cached is not None and cached[0] == stat_key \
                    and now < cached[1]:
                return _copy_outcome_summary(cached[2])
            summary = _empty_outcome_summary(available=True)
            raw = history_summary(target)
            summary.update({
                "exists": raw["exists"],
                "total": raw["total"],
                "by_outcome": dict(raw["by_outcome"]),
                "by_process": dict(raw["by_process"]),
                "corrupt": raw["corrupt"],
                "truncated": raw["truncated"],
                "last": (dict(raw["last"])
                         if raw["last"] is not None else None),
            })
            for name, count in raw["by_event"].items():
                summary["by_event"][name] = count
            _outcome_cache["entry"] = (
                stat_key, now + OUTCOME_CACHE_TTL_SECONDS,
                _copy_outcome_summary(summary))
            return summary
    except Exception:
        return _empty_outcome_summary(available=False)


# Outcome-list bounds (v2.5.153 Bundle B, audit F2): the read
# endpoint's page size. The default matches the journal's; the
# cap is the audit's limit ≤ 100.
OUTCOME_LIST_DEFAULT_LIMIT = 20
OUTCOME_LIST_MAX_LIMIT = 100

# The outcome list's time-window vocabulary (v2.5.155 Bundle B):
# the same look-backs as the journal's JOURNAL_WINDOWS
# (database.py) — 24h/7d/30d from the reader's clock — named
# here rather than imported, so this module stays free of the
# database import. A window bounds ts_utc inclusively below
# and at the reader's clock above: a record exactly at the
# bound is in, a future-dated record belongs to no past window
# (the journal's _in_window discipline), and the unwindowed
# list still shows every valid record, so history is never
# silently dropped from the plain list.
OUTCOME_WINDOWS = {"24h": timedelta(hours=24),
                   "7d": timedelta(days=7),
                   "30d": timedelta(days=30)}


def _record_instant(record):
    """The aware instant a history record stamps, or None.

    read_history's whitelist already guarantees an aware,
    parseable ts_utc, so None is unreachable from a genuine
    read; it is the defensive branch for a record that did not
    come through the whitelist, judged by instant, not string.
    """
    try:
        stamp = datetime.fromisoformat(record["ts_utc"])
    except (TypeError, ValueError, KeyError):
        return None
    return stamp if stamp.tzinfo is not None else None


def parse_pinned_since(value):
    """Validate a pinned window bound; return it as an aware UTC datetime.

    v2.5.160 Bundle A (audit L1): the route accepts the first
    page's echoed ``since_utc`` as the window bound, so a paged
    windowed read no longer recomputes the bound from the
    request clock on every page. Strict ISO-8601 with an offset
    ('Z' allowed), normalised to UTC; a datetime is accepted
    as-is. Anything else — empty, unparseable, naive, wrong
    type — is a caller error (ValueError), never a silently
    unwindowed read. The mirror of database._parse_window_bound
    for this module, which must stay independent of the
    database package.
    """
    if isinstance(value, datetime):
        stamp = value
    elif isinstance(value, str) and value.strip():
        text = value.strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            stamp = datetime.fromisoformat(text)
        except ValueError:
            raise ValueError(
                f"invalid pinned since_utc: {value!r}") from None
    else:
        raise ValueError(f"invalid pinned since_utc: {value!r}")
    if stamp.tzinfo is None:
        raise ValueError(
            f"pinned since_utc must carry a timezone: {value!r}")
    return stamp.astimezone(timezone.utc)


def recent_outcomes(path=None, limit=OUTCOME_LIST_DEFAULT_LIMIT,
                    event=None, window=None, now=None, offset=0,
                    since_utc=None):
    """Newest-first outcome records for the dashboard list.

    Reuses read_history — the same field whitelist, vocabularies
    and length caps, the same bounded tail read — so nothing the
    summary would refuse can reach the list. ``limit`` is clamped
    to [1, OUTCOME_LIST_MAX_LIMIT]; the route validates it first
    and this clamp is the second line of defence. ``total`` is the
    valid-record count in the bounded read and ``count`` is how
    many are returned; corrupt/truncated are disclosed exactly as
    the summary discloses them, so a list that covers only the
    newest tail never pretends to be complete. Failure-isolated:
    never raises — an unexpected read failure reports
    available=False with no records, never a 500 and never a
    claimed zero.

    v2.5.154 Bundle B: optional ``event`` narrows the list to one
    event from EVENT_VOCABULARY (None means unfiltered); an event
    outside the vocabulary is a caller error (ValueError), never
    a silently unfiltered read. ``total``/``count`` then describe
    the matching records only, and the payload echoes the filter
    as ``event`` so the panel can verify the list it received is
    the list it asked for. Filtering selects records; it never
    rewrites one.

    v2.5.155 Bundle B: optional ``window`` narrows the list to
    one of OUTCOME_WINDOWS (None means all time); a window
    outside the vocabulary is a caller error (ValueError), never
    a silently unwindowed read. Window and event combine (both
    predicates, limit applied after filtering). ``total``/``count``
    then describe the windowed matching records only — still
    tail-scoped, as before, with ``truncated`` disclosing the
    cap — and the payload echoes the window as ``window`` plus
    the exact bound it resolved to as ``since_utc`` (both null
    when unwindowed), so the metadata cannot disagree with the
    rows. ``now`` is the reader's clock (tests pin it to assert
    exact boundary instants); omitted it is datetime.now(UTC).

    v2.5.158 Bundle A: optional ``offset`` pages past the
    100-row cap — ``records[offset:offset+limit]`` of the list
    already held in memory. read_history() materialises the
    whole bounded tail (history pruned to ≤1,000 records / 90
    days / 512 KiB; the reader tail-reads up to 4 MiB), so an
    offset is a slice, not a tail-read redesign. ``total``
    stays the matching-in-tail count and ``count`` the page
    size; the payload echoes ``offset``. An out-of-range
    offset returns an empty page with the honest total, never
    an error. Honest bound, unchanged: pages beyond the
    bounded tail are genuinely unavailable — ``total`` is
    tail-scoped and ``truncated`` already discloses it.

    v2.5.160 Bundle A: optional ``since_utc`` pins the window
    bound across pages — the first page's echoed ``since_utc``
    passed back verbatim. Without it the bound is resolved
    from the reader's clock on every call, so a record within
    the inter-fetch gap of the boundary ages out between page
    1 and page 2 and appears on neither page. With a pin the
    window is the fixed [since, since + window] interval the
    first page used (``until`` is derived the same way, so the
    upper bound does not drift either); without a window the
    pin is a plain lower bound against the reader's clock. A
    bad pin is a caller error (ValueError), never a silently
    unwindowed read. ``truncated`` is untouched: still
    tail-scoped, not page-scoped.
    """
    if event is not None and event not in EVENT_VOCABULARY:
        raise ValueError(f"unknown outcome event: {event!r}")
    if window is not None and window not in OUTCOME_WINDOWS:
        raise ValueError(f"unknown outcome window: {window!r}")
    reader_now = now if now is not None else datetime.now(timezone.utc)
    if since_utc is not None:
        since = parse_pinned_since(since_utc)
        if window is not None:
            reader_now = since + OUTCOME_WINDOWS[window]
    else:
        since = (reader_now - OUTCOME_WINDOWS[window]) \
            if window is not None else None
    try:
        bounded = max(1, min(int(limit), OUTCOME_LIST_MAX_LIMIT))
    except (TypeError, ValueError):
        bounded = OUTCOME_LIST_DEFAULT_LIMIT
    try:
        skip = max(0, offset) \
            if isinstance(offset, int) and not isinstance(offset, bool) \
            else 0
    except (TypeError, ValueError):
        skip = 0
    try:
        read = read_history(path)
        records = list(reversed(read["records"]))
        if event is not None:
            records = [r for r in records if r["event"] == event]
        if since is not None:
            records = [r for r in records
                       if (instant := _record_instant(r)) is not None
                       and since <= instant <= reader_now]
        page = records[skip:skip + bounded]
        return {
            "scope": OUTCOME_SCOPE,
            "available": True,
            "exists": read["exists"],
            "records": page,
            "count": len(page),
            "total": len(records),
            "corrupt": read["corrupt"],
            "truncated": read["truncated"],
            "limit": bounded,
            "offset": skip,
            "event": event,
            "window": window,
            "since_utc": since.isoformat() if since is not None
                         else None,
        }
    except Exception:
        return {
            "scope": OUTCOME_SCOPE,
            "available": False,
            "exists": False,
            "records": [],
            "count": 0,
            "total": 0,
            "corrupt": 0,
            "truncated": False,
            "limit": bounded,
            "offset": skip,
            "event": event,
            "window": window,
            "since_utc": since.isoformat() if since is not None
                         else None,
        }


def web_status(env=None):
    """The web app's own webhook configuration, for the dashboard.

    The web app reads the environment only (no --webhook-url /
    --webhook-events flags), so this self-report is exact for
    the web process: whether a deliverable URL is configured,
    its host only (never the URL), and which events are enabled.
    It says nothing about a standalone scanner's flags — the
    dashboard labels that scope beside the block. An
    undeliverable URL reports configured=False with url_set=True
    and no host, mirroring the doctor; an invalid event
    selection reports events_valid=False and no enabled events,
    because that is what would actually dispatch."""
    environ = os.environ if env is None else env
    raw_url = environ.get(ENV_VAR, "").strip()
    deliverable = bool(raw_url) and _url_problem(raw_url) is None
    raw_events = environ.get(EVENTS_ENV_VAR, "")
    if not str(raw_events).strip():
        enabled, events_valid = frozenset(ALL_EVENTS), True
    elif event_selection_problem(raw_events) is None:
        enabled = parse_event_selection(raw_events)
        events_valid = True
    else:
        enabled, events_valid = frozenset(), False
    return {
        "configured": deliverable,
        "url_set": bool(raw_url),
        "host": _host_only(raw_url) if deliverable else None,
        "enabled_events": [name for name in ALL_EVENTS
                           if name in enabled],
        "events_valid": events_valid,
    }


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


def build_webhook_test_payload(enabled_events=None):
    """The webhook_test ping body: labelled as a test, carrying
    no research data. ``enabled_events`` (when the selection
    resolved cleanly) tells the receiver which real events are
    toggled on; it is omitted when the selection is invalid, so
    the payload never claims a configuration that is not in
    effect."""
    payload = {
        "event": TEST_EVENT,
        "version": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "test": True,
        "note": ("Webhook test ping sent by an explicit "
                 "--webhook-test run — not a research signal, "
                 "not an order. Execution remains disabled."),
    }
    if enabled_events is not None:
        payload["enabled_events"] = [name for name in ALL_EVENTS
                                     if name in enabled_events]
    return payload


class _NoDowngradeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse redirects that would downgrade or divert the POST.

    urllib's default handler follows a 301/302/303 to a POST by
    re-issuing it as a GET with an empty body; the receiver's 200
    for that GET then masquerades as a successful delivery while
    the payload is silently lost (v2.5.143 audit, W1). Returning
    None here makes urlopen raise HTTPError for the redirect
    response instead, which _deliver logs as the delivery failure
    it is. Method-preserving 307/308 redirects are followed with
    the body intact — the one redirect class that cannot lose the
    payload — but only after the target is revalidated
    (v2.5.151 Bundle A, B-L1): it must pass the same _url_problem
    check as the configured URL (scheme, host syntax, port, no
    embedded credentials), stay on the same host the user
    configured, and never downgrade https to http. Anything else
    is refused rather than forwarding the payload somewhere the
    user never pointed it. The handler records the actual target
    host (host only) so the outcome log can name where the
    delivery really went, or was refused from going."""

    def __init__(self):
        super().__init__()
        # Host of the last followed redirect target, and of a
        # refused one with its refusal reason — for the outcome
        # log. Hosts only; a target URL may carry secrets.
        # Thread-local: one opener serves every delivery thread,
        # and each delivery reads back only its own outcome.
        self._state = threading.local()

    @property
    def final_host(self):
        return getattr(self._state, "final_host", None)

    @final_host.setter
    def final_host(self, value):
        self._state.final_host = value

    @property
    def refused_host(self):
        return getattr(self._state, "refused_host", None)

    @refused_host.setter
    def refused_host(self, value):
        self._state.refused_host = value

    @property
    def refused_reason(self):
        return getattr(self._state, "refused_reason", None)

    @refused_reason.setter
    def refused_reason(self, value):
        self._state.refused_reason = value

    def reset(self):
        self.final_host = None
        self.refused_host = None
        self.refused_reason = None

    def _refuse(self, newurl, reason):
        self.refused_host = _host_only(newurl)
        self.refused_reason = reason
        return None

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.get_method() == "POST":
            if code in (301, 302, 303):
                return self._refuse(
                    newurl,
                    f"POST-downgrading redirect ({code})")
            if code in (307, 308):
                problem = _url_problem(newurl)
                if problem is not None:
                    return self._refuse(
                        newurl,
                        f"redirect target is not deliverable "
                        f"({problem})")
                origin = urllib.parse.urlparse(req.full_url)
                target = urllib.parse.urlparse(newurl)
                if target.hostname != origin.hostname:
                    return self._refuse(
                        newurl, "cross-host redirect")
                if (origin.scheme.lower() == "https"
                        and target.scheme.lower() == "http"):
                    return self._refuse(
                        newurl, "https-to-http downgrade redirect")
                self.final_host = target.hostname
                return urllib.request.Request(
                    newurl, data=req.data, method="POST",
                    headers={"Content-Type": "application/json",
                             "User-Agent": _USER_AGENT})
        return super().redirect_request(req, fp, code, msg, headers,
                                        newurl)

    def _http_error_redirect(self, req, fp, code, msg, headers):
        # urllib refuses a non-http(s) redirect target before
        # redirect_request ever sees it; record the refusal first
        # so the outcome log still names the actual target host.
        newurl = headers.get("Location") or headers.get("URI")
        if req.get_method() == "POST" and newurl:
            joined = urllib.parse.urljoin(req.full_url, newurl)
            if urllib.parse.urlparse(joined).scheme.lower() \
                    not in _ALLOWED_SCHEMES:
                self._refuse(
                    joined,
                    "redirect target is not deliverable "
                    "(scheme is not http/https)")
        return super().http_error_302(req, fp, code, msg, headers)

    # The stock handler covers 301/302/303/307; route every code
    # (308 included) through the recorder above, which delegates
    # to the stock implementation and thus to redirect_request.
    http_error_301 = _http_error_redirect
    http_error_302 = _http_error_redirect
    http_error_303 = _http_error_redirect
    http_error_307 = _http_error_redirect
    http_error_308 = _http_error_redirect


_REDIRECT_HANDLER = _NoDowngradeRedirectHandler()
_OPENER = urllib.request.build_opener(_REDIRECT_HANDLER)


def _deliver_result(url, payload, process="scanner"):
    """POST the payload once; return (delivered, error, host).

    ``host`` is the actual host the delivery reached — the
    followed redirect target's host, or a refused redirect's
    target host — falling back to the configured host. Host only,
    always: neither the configured URL nor a redirect target is
    ever logged in full.

    Never raises. Everything — scheme check, body encoding,
    Request construction — lives inside the try on purpose:
    construction used to sit outside it, so a malformed URL
    raised ValueError before the try, killing the delivery
    thread with a stderr traceback and no log line (v2.5.143
    audit, W2). The outcome is logged history-lite style
    (v2.5.150 Bundle D): INFO outcome=delivered on success, the
    rate-limited WARN outcome=failed on failure — host only,
    never the URL or payload. The success line is not
    rate-limited: deliveries are already cadence-bounded
    upstream (dedupe/throttle/once-per-transition), and the
    failure WARN keeps its rate limit so a dead endpoint cannot
    spam the log. The outcome is also appended to the history
    JSONL (v2.5.151 Bundle B) — every failure, independent of
    the WARN rate limiter, host-only — by a best-effort write
    that never changes the delivery result."""
    event = payload.get("event", "webhook")
    # The shared handler carries this delivery's redirect outcome
    # in thread-local state for the log line below.
    handler = _REDIRECT_HANDLER
    handler.reset()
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
        if handler.refused_host is not None:
            detail = (f"redirect to {handler.refused_host} refused "
                      f"({handler.refused_reason}); delivery to "
                      f"{_host_only(url)} failed, "
                      f"{type(exc).__name__}")
            host = handler.refused_host
        else:
            host = handler.final_host or _host_only(url)
            detail = (f"delivery to {host} failed, "
                      f"{type(exc).__name__}")
        warn_rate_limited(
            "webhook-alert-delivery",
            f"[Webhook] {event} outcome=failed ({detail}); "
            f"alerting continues locally.")
        record_outcome(
            event, "failed", host, process=process,
            error=type(exc).__name__,
            reason=("redirect_refused"
                    if handler.refused_host is not None else
                    "not_deliverable"
                    if _url_problem(url) is not None else None))
        return False, type(exc).__name__, host
    host = handler.final_host or _host_only(url)
    _LOGGER.info(
        f"[Webhook] {event} outcome=delivered (host: {host})")
    record_outcome(event, "delivered", host, process=process)
    return True, None, host


def _deliver(url, payload, process="scanner"):
    """Fire-and-forget delivery; True when the POST succeeded."""
    delivered, _error, _host = _deliver_result(url, payload,
                                               process=process)
    return delivered


def _dispatch(url, payload, process="scanner"):
    """Fire-and-forget: POST payload on a daemon thread.

    The caller never waits on the network and never sees a delivery
    error; _deliver logs failures rate-limited and records the
    outcome in the history JSONL under the dispatching process
    label (scanner / web)."""
    thread = threading.Thread(target=_deliver,
                              args=(str(url), payload, process),
                              name="webhook-alert", daemon=True)
    thread.start()
    return True


def notify_setup_admitted(pattern, symbol, trade_id, url, events=None,
                          process="scanner"):
    """Dispatch setup_admitted on a daemon thread. Returns True when a
    delivery was dispatched, False when the feature is off (no URL)
    or the event is toggled off in the selection.

    ``events`` is the enabled-event selection (the scanner's
    parsed --webhook-events flag); None resolves it from
    $XAUUSD_ALERT_WEBHOOK_EVENTS, defaulting to all events.
    Fire-and-forget: the caller (a scan cycle) never waits on the
    network and never sees a delivery error. Never raises, like
    the journal notifies (v2.5.151 Bundle A): a malformed pattern
    fails the payload build here, not inside fire_alert."""
    try:
        if not _gate("setup_admitted", url, events, process=process):
            return False
        payload = build_setup_admitted_payload(pattern, symbol,
                                               trade_id)
        return _dispatch(url, payload, process=process)
    except Exception:
        return False


_withheld_lock = threading.Lock()
_withheld_last_dispatch = None  # time.monotonic() of last dispatch


def notify_cycle_withheld(withheld_count, store, url, symbol="",
                          events=None, process="scanner"):
    """Dispatch cycle_withheld for one recovery pass. Returns True
    when a delivery was dispatched, False when the feature is off,
    the event is toggled off, the pass withheld nothing, or the
    per-process throttle is still cooling down (the suppressed
    dispatch is logged rate-limited).

    The toggle gate runs before the throttle, so a skipped pass
    does not consume the throttle window. Called from the journal
    recovery paths at startup; like every notify here it never
    raises into its caller and never waits on the network."""
    global _withheld_last_dispatch
    try:
        if not url or int(withheld_count) < 1:
            return False
        if not _gate("cycle_withheld", url, events, process=process):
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
                # Counted honestly in the history even though
                # the WARN above is rate-limited (Bundle B).
                record_outcome("cycle_withheld", "suppressed",
                               _host_only(url), process=process,
                               reason="withheld_throttle")
                return False
            _withheld_last_dispatch = now
        payload = build_cycle_withheld_payload(withheld_count, store,
                                               symbol)
        return _dispatch(url, payload, process=process)
    except Exception:
        return False


def notify_cycle_recovered(cycle_id, store, url, symbol="",
                           events=None, process="scanner"):
    """Dispatch cycle_recovered for one committed_after_recovery
    transition. Returns True when a delivery was dispatched, False
    when the feature is off (no URL) or the event is toggled off.

    No dedupe or throttle: commit_cycle reports the transition
    exactly once per cycle id, so the event cannot repeat for the
    same cycle. Never raises into the journal commit path."""
    try:
        if not _gate("cycle_recovered", url, events, process=process):
            return False
        payload = build_cycle_recovered_payload(cycle_id, store, symbol)
        return _dispatch(url, payload, process=process)
    except Exception:
        return False


def run_webhook_test(url, events=None, env=None, out=print):
    """Send one labelled webhook_test ping; return an exit code.

    The scanner's --webhook-test path (v2.5.150 Bundle D):
    synchronous, explicit opt-in, and nothing else starts — no
    scanner, no MT5, no lease, no journal. Exit codes: 0 the
    ping was delivered, 1 delivery was attempted and failed
    (including a POST-downgrading redirect, refused exactly as
    for a real event), 2 configuration error (no URL, or a URL
    that fails the same _url_problem validation — embedded
    credentials included — so nothing was sent).

    The event toggles deliberately do not gate the ping:
    webhook_test is not a selectable event, and verifying the
    receiver is the point of the run. What the toggles would do
    to real events is still reported — the enabled list rides
    in the payload and the output line, and an invalid selection
    is called out (real events would all stay off) without
    blocking the ping. Output is host-only; the URL is never
    printed."""
    url = str(url or "").strip()
    if not url:
        out("[Webhook test] No deliverable webhook URL is "
            f"configured (--webhook-url or ${ENV_VAR}); nothing "
            "sent. If you set one, check it where you set it — "
            "an undeliverable URL is rejected at load and logged, "
            "never printed.")
        return 2
    problem = _url_problem(url)
    if problem is not None:
        out(f"[Webhook test] The configured webhook URL is not "
            f"deliverable ({problem}); nothing sent. Fix it "
            f"where you set it (--webhook-url or ${ENV_VAR}); "
            "the URL is not printed here.")
        return 2
    # Resolve the toggle state for reporting only (see docstring):
    # flag selection wins over the env var, blank env means all.
    enabled = None
    if events is not None:
        problem = event_selection_problem(events)
        if problem is None:
            enabled = parse_event_selection(events)
    else:
        raw = (os.environ if env is None else env).get(EVENTS_ENV_VAR)
        if raw is None or not str(raw).strip():
            enabled = frozenset(ALL_EVENTS)
        else:
            problem = event_selection_problem(raw)
            if problem is None:
                enabled = parse_event_selection(raw)
    if enabled is None:
        out(f"[Webhook test] Warning: the webhook event "
            f"selection is invalid ({problem}); real webhook "
            "events would all stay off until it is fixed. The "
            "test ping is not gated by the toggles and will "
            "still be sent.")
    payload = build_webhook_test_payload(enabled)
    delivered, error, host = _deliver_result(url, payload)
    toggle_note = (
        "Event toggles do not gate the test ping"
        + (f"; enabled events: {format_events(enabled)}."
           if enabled is not None else "."))
    if delivered:
        out(f"[Webhook test] {TEST_EVENT} outcome=delivered "
            f"(host: {host}). {toggle_note}")
        return 0
    out(f"[Webhook test] {TEST_EVENT} outcome=failed "
        f"(host: {host}; {error}). {toggle_note}")
    return 1
