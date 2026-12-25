"""Periodic research digest (v2.5.142, FE3): python digest_cli.py.

Renders the reconciled analytics packet (database.get_backtest_
analytics — the same packet the dashboard's stored-outcomes view
classifies) plus a period window of resolved setups and the scan
journal's state counts into ONE self-contained HTML file:

    python digest_cli.py [--period 7d] [--output PATH]
    python digest_cli.py --stdout-json

Default output: data/digests/digest-YYYY-MM-DD.html. The file is
standalone — design-token values are inlined from static/tokens.css
at generation time and nothing external is referenced — because a
digest is meant to be kept, mailed and archived outside the app.

Honesty rules, inherited from the packet rather than re-derived:
the digest's headline state mirrors the packet's own published
fields — ready flag and message (empty / unavailable), the sample
gate's PRELIMINARY label, and the layer-4 witness presence rule (a
>50-trade packet without curve witnesses is headed "Partially
verified", exactly as the UI classifier reports it). A digest never
upgrades a partial or preliminary packet into clean numbers.

Scheduling is deliberately NOT built into the app (no daemon, no
timer): DOCS ("Research digest") ships a Windows Task Scheduler
recipe and a cron line that invoke this CLI.

Reads only; writes only the one output file.
"""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import database
import quote_coverage
import webhook_alerts
from app_paths import DATA_DIR, PROJECT_ROOT

_PERIOD_RE = re.compile(r"^(\d+)([dh])$")
_TOKEN_RE = re.compile(r"(--[a-z0-9-]+)\s*:\s*([^;]+);")
# Fallback token values (tokens.css light theme) if the stylesheet
# cannot be parsed; generation must not fail over cosmetics.
_FALLBACK_TOKENS = {
    "--bg": "#f3f5f7", "--panel": "#fff", "--panel2": "#f7f9fb",
    "--line": "#cbd4df", "--text": "#202a38", "--muted": "#52627a",
    "--green": "#196b43", "--orange": "#975600", "--gold": "#8b5900",
    "--red": "#b5223d",
}


def parse_period(text):
    """'7d' / '24h' -> timedelta. Anything else is a usage error."""
    match = _PERIOD_RE.match(str(text).strip().lower())
    if not match:
        raise ValueError(f"period must look like 7d or 24h, got {text!r}")
    amount = int(match.group(1))
    if amount <= 0:
        raise ValueError("period must be positive")
    # v2.5.173 (audit L1): timedelta raises OverflowError, not
    # ValueError, past its range — and the range is narrower than
    # it looks: the maximum timedelta is legal by itself but
    # overflows when collect() resolves the window against the
    # current date (999999999d is a legal timedelta, now minus it
    # is past datetime.min). Convert both shapes into the
    # ValueError the caller already turns into the exit-2 usage
    # refusal, naming the period — the gold_intelligence._
    # age_window precedent ("max_age_hours exceeds supported
    # duration").
    try:
        delta = timedelta(days=amount) if match.group(2) == "d" \
            else timedelta(hours=amount)
        datetime.now(timezone.utc) - delta
    except OverflowError:
        raise ValueError(
            f"period {text!r} exceeds the supported duration") \
            from None
    return delta


def period_label(text):
    """The canonical label for a requested period: '24h' stays
    '24h'. The digest used to re-derive the label from the
    timedelta, which silently re-labelled 24h as '1d' — the window
    was right but the heading disagreed with what was asked for
    (v2.5.143 audit, D2). Raises ValueError like parse_period."""
    match = _PERIOD_RE.match(str(text).strip().lower())
    if not match or int(match.group(1)) <= 0:
        raise ValueError(f"period must look like 7d or 24h, got {text!r}")
    return f"{int(match.group(1))}{match.group(2)}"


def headline_state(packet):
    """(kind, label) from the packet's own published honesty fields.

    kind is one of: ready, partial, preliminary, empty, unavailable.
    This mirrors the conditions the stored-outcomes classifier keys
    on (ready flag, sample-gate label, witness presence on a >50
    history); it recomputes no statistic."""
    if not isinstance(packet, dict) or packet.get("error"):
        return "unavailable", "Analytics unavailable"
    if packet.get("ready") is not True:
        return "empty", "No completed outcomes yet"
    total = packet.get("total_trades") or 0
    if total > 50 and ("curve_witness" not in packet
                       or "curve_segments" not in packet):
        return "partial", "Partially verified"
    gate = packet.get("sample_gate") or {}
    if gate.get("label") == "PRELIMINARY":
        return "preliminary", "PRELIMINARY — small sample"
    return "ready", "Verified"


def _safe(call, default):
    try:
        return call()
    except Exception:
        return default


def collect(period, requested_label=None):
    """Assemble the digest summary dict from the live stores.

    `requested_label` is the requested period in its own unit
    ('24h'), as computed by period_label(); without it
    (programmatic callers holding a bare timedelta) the label is
    derived from the timedelta as before."""
    if requested_label is None:
        requested_label = f"{period.days}d" if period.seconds == 0 \
            else f"{int(period.total_seconds() // 3600)}h"
    now = datetime.now(timezone.utc)
    since = now - period
    since_iso = since.isoformat()
    packet = _safe(database.get_backtest_analytics, None)
    if packet is None:
        packet = {"ready": False, "total": 0,
                  "error": "Analytics unavailable: the research "
                           "database could not be read.",
                  "message": "Analytics unavailable: the research "
                             "database could not be read."}
    stats = _safe(database.get_db_stats, {}) or {}
    resolved = _safe(lambda: database.setups_resolved_since(since_iso),
                     []) or []
    cycles = _safe(lambda: database.cycle_summary_since(since_iso),
                   {"total": 0}) or {"total": 0}
    kind, label = headline_state(packet)
    wins = sum(1 for r in resolved if r.get("outcome") == "win")
    losses = sum(1 for r in resolved if r.get("outcome") == "loss")
    by_grade = {}
    for row in resolved:
        grade = str(row.get("grade") or "C")
        bucket = by_grade.setdefault(grade, {"total": 0, "wins": 0,
                                             "total_r": 0.0})
        bucket["total"] += 1
        if row.get("outcome") == "win":
            bucket["wins"] += 1
        bucket["total_r"] = round(bucket["total_r"]
                                  + float(row.get("pnl_r") or 0.0), 2)
    all_time = None
    if isinstance(packet, dict) and packet.get("ready") is True:
        all_time = {
            "total_trades": packet.get("total_trades"),
            "wins": packet.get("wins"),
            "losses": packet.get("losses"),
            "win_rate": packet.get("win_rate"),
            "total_r": packet.get("total_r"),
            "expectancy": packet.get("expectancy"),
            "profit_factor": packet.get("profit_factor"),
            "max_drawdown_r": packet.get("max_drawdown_r"),
            "sample_gate": (packet.get("sample_gate") or {}).get("label"),
        }
    return {
        "generated_utc": now.isoformat(),
        "period_label": requested_label,
        "since_utc": since_iso,
        "headline": {"state": kind, "label": label},
        "message": packet.get("message") if isinstance(packet, dict)
                   else None,
        "all_time": all_time,
        "coverage": packet.get("coverage") if isinstance(packet, dict)
                    else None,
        # v2.5.149: the provisional thresholds and the observed
        # extremes they will be judged against, printed where the
        # coverage counts already appear. Read-only; no threshold
        # changes, nothing reclassified.
        "coverage_thresholds": quote_coverage.thresholds(),
        "coverage_observed": _safe(database.coverage_observed_stats,
                                   None),
        "period_resolved": {
            "total": len(resolved), "wins": wins, "losses": losses,
            "total_r": round(sum(float(r.get("pnl_r") or 0.0)
                                 for r in resolved), 2),
            "by_grade": by_grade,
        },
        # v2.5.151 Bundle B: webhook dispatch outcomes recorded
        # in data/webhook_outcomes.jsonl during this period —
        # every failure counted, independent of the rate-limited
        # log WARN. Read-only; a missing history is the honest
        # empty state, unreadable lines are reported alongside.
        "webhook_history": _safe(
            lambda: webhook_alerts.history_summary(
                webhook_alerts.history_path(DATA_DIR), since=since),
            None),
        # v2.5.154 Bundle C: the journal trends and streaks from the
        # same journal_trends() aggregation the panel renders —
        # per-window current-vs-prior counts plus the ready/withheld
        # run — so the digest and the panel cannot disagree about
        # them. Read-only; a trends read that fails reports None
        # and the section says so, instead of dropping the digest.
        "journal_trends": _safe(database.journal_trends, None),
        "pending": stats.get("pending", packet.get("pending")
                             if isinstance(packet, dict) else None),
        "cycles": cycles,
    }


def _token_values():
    """Design-token values inlined from static/tokens.css (light)."""
    values = dict(_FALLBACK_TOKENS)
    try:
        text = (PROJECT_ROOT / "static" / "tokens.css").read_text(
            encoding="utf-8")
        block = re.search(r':root\[data-theme="light"\]\{([^}]*)\}', text)
        if block:
            for name, value in _TOKEN_RE.findall(block.group(1)):
                values[name] = value.strip()
    except OSError:
        pass
    return values


def _fmt(value, suffix=""):
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:g}{suffix}"
    return f"{value}{suffix}"


def _window_split(bucket):
    """(ready, withheld, other) for one window's by-state bucket.

    Ready is committed + committed_after_recovery, withheld is
    recovered_incomplete + staged — the same split the streak
    walk uses — and anything outside the vocabulary counts under
    "other", never upgraded. Returns None when the bucket is
    malformed (a named count missing or negative), so the caller
    renders the section unavailable instead of invented numbers.
    """
    if not isinstance(bucket, dict):
        return None
    values = []
    for key in ("committed", "committed_after_recovery",
                "recovered_incomplete", "staged"):
        value = bucket.get(key)
        if not isinstance(value, int) or value < 0:
            return None
        values.append(value)
    other = bucket.get("other", 0)
    if not isinstance(other, int) or other < 0:
        return None
    return (values[0] + values[1], values[2] + values[3], other)


def render_html(summary):
    """One standalone HTML document; no external references."""
    tokens = _token_values()
    css_vars = ";".join(f"{k}:{v}" for k, v in sorted(tokens.items()))
    esc = html.escape
    kind = summary["headline"]["state"]
    badge_class = {"ready": "ok", "partial": "warn",
                   "preliminary": "warn", "empty": "muted",
                   "unavailable": "bad"}.get(kind, "muted")
    parts = [
        "<!doctype html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        f"<title>XAUUSD research digest — {esc(summary['period_label'])}</title>",
        f"<style>:root{{{css_vars}}}"
        "body{margin:0;background:var(--bg);color:var(--text);"
        "font:16px/1.55 system-ui,sans-serif}"
        "main{width:min(100% - 40px,720px);margin:32px auto;"
        "background:var(--panel);border:1px solid var(--line);"
        "border-radius:10px;padding:28px}"
        "h1{font-size:26px;margin:0 0 6px}h2{font-size:19px;margin:26px 0 8px}"
        "p{margin:0 0 12px}.muted{color:var(--muted)}"
        ".badge{display:inline-block;border-radius:4px;padding:2px 10px;"
        "font-weight:650;border:1px solid var(--line);color:var(--muted)}"
        ".badge.ok{color:var(--green);border-color:var(--green)}"
        ".badge.warn{color:var(--orange);border-color:var(--orange)}"
        ".badge.bad{color:var(--red);border-color:var(--red)}"
        "table{border-collapse:collapse;width:100%;margin:8px 0 16px}"
        "th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}"
        ".cell{background:var(--panel2);border-radius:8px;padding:10px}"
        ".cell b{display:block;font-size:22px}"
        "@media print{body{background:#fff}main{width:auto;margin:0;"
        "border:none;border-radius:0;padding:0}"
        "tr,.cell{break-inside:avoid}}"
        "</style></head><body><main>",
        "<h1>XAUUSD research digest</h1>",
        f"<p class=\"muted\">Period: last {esc(summary['period_label'])} "
        f"(since {esc(summary['since_utc'][:10])}) · Generated "
        f"{esc(summary['generated_utc'][:19].replace('T', ' '))} UTC</p>",
        f"<p><span class=\"badge {badge_class}\">"
        f"{esc(summary['headline']['label'])}</span></p>",
    ]
    if summary.get("message"):
        parts.append(f"<p>{esc(str(summary['message']))}</p>")
    all_time = summary.get("all_time")
    if all_time:
        parts += [
            "<h2>Headline analytics (all stored history)</h2>",
            "<div class=\"grid\">",
            f"<div class=\"cell\"><b>{_fmt(all_time['total_trades'])}</b>resolved setups</div>",
            f"<div class=\"cell\"><b>{_fmt(all_time['win_rate'], '%')}</b>win rate</div>",
            f"<div class=\"cell\"><b>{_fmt(all_time['total_r'], 'R')}</b>total R</div>",
            f"<div class=\"cell\"><b>{_fmt(all_time['expectancy'], 'R')}</b>expectancy</div>",
            f"<div class=\"cell\"><b>{_fmt(all_time['profit_factor'])}</b>profit factor</div>",
            f"<div class=\"cell\"><b>{_fmt(all_time['max_drawdown_r'], 'R')}</b>max drawdown</div>",
            "</div>",
        ]
        if all_time.get("sample_gate"):
            parts.append(f"<p class=\"muted\">Sample gate: "
                         f"{esc(str(all_time['sample_gate']))}.</p>")
    period = summary["period_resolved"]
    parts.append("<h2>Resolved in this period</h2>")
    if period["total"]:
        parts.append(
            f"<p>{period['total']} setups resolved: {period['wins']} wins, "
            f"{period['losses']} losses, total "
            f"{_fmt(period['total_r'], 'R')}. "
            f"{_fmt(summary.get('pending'))} setups still pending.</p>")
        if period["by_grade"]:
            parts.append("<table><thead><tr><th>Grade</th><th>Resolved</th>"
                         "<th>Wins</th><th>Total R</th></tr></thead><tbody>")
            for grade in sorted(period["by_grade"]):
                row = period["by_grade"][grade]
                parts.append(
                    f"<tr><td>{esc(grade)}</td><td>{row['total']}</td>"
                    f"<td>{row['wins']}</td><td>{_fmt(row['total_r'], 'R')}</td></tr>")
            parts.append("</tbody></table>")
    else:
        parts.append("<p>No setups resolved in this period. That is a "
                     "valid digest, not an error — an empty period is "
                     "reported as empty, never as zero performance.</p>")
    # v2.5.150 L3: thresholds and observed extremes render
    # independently of the packet's coverage counts — a packet-
    # unavailable digest must not drop independently collected
    # observed stats, and absent counts are said plainly.
    coverage = summary.get("coverage")
    parts.append("<h2>Quote coverage (all stored history)</h2><p>")
    if coverage:
        parts.append(", ".join(
            f"{esc(str(state))}: {count}"
            for state, count in sorted(coverage.items())))
    else:
        parts.append("Coverage counts unavailable in this digest "
                     "(no analytics packet counts to report).")
    thresholds = summary.get("coverage_thresholds") \
        or quote_coverage.thresholds()
    observed = summary.get("coverage_observed")
    observed_text = (
        f" Observed so far over {observed['records']} coverage "
        f"records: largest in-window gap "
        f"{_fmt(observed['largest_gap_seconds'], 's')}, fewest "
        f"samples in a window {observed['fewest_samples']}."
        if observed else
        " No coverage records stored yet, so there are no "
        "observed gap/sample extremes to judge them against.")
    parts.append("</p><p class=\"muted\">Coverage states describe "
                 "quote sampling around each setup's resolution "
                 "window. Provisional thresholds: a window counts "
                 "as completely covered only with at least "
                 f"{thresholds['min_samples']} samples and no gap "
                 f"over {_fmt(thresholds['max_gap_seconds'], 's')}. "
                 "They remain provisional until assessed against "
                 "a real feed." + observed_text + "</p>")
    cycles = summary.get("cycles") or {"total": 0}
    parts.append("<h2>Scan journal (this period)</h2>")
    if cycles.get("total"):
        # v2.5.152 Bundle C parity: a stored state outside the
        # journal vocabulary counts in the total (cycle_summary_
        # since counts it as stored) but has no named bucket
        # above — state the remainder instead of letting the
        # breakdown silently sum to less than the total. The
        # stored string itself is never echoed.
        named = sum(cycles.get(name, 0) for name in
                    ("committed", "committed_after_recovery",
                     "recovered_incomplete", "staged"))
        other = cycles["total"] - named
        parts.append(
            f"<p>{cycles['total']} cycles started: "
            f"{cycles.get('committed', 0)} committed, "
            f"{cycles.get('committed_after_recovery', 0)} committed after "
            f"recovery, {cycles.get('recovered_incomplete', 0)} recovered "
            f"incomplete (withheld), {cycles.get('staged', 0)} still "
            "in progress"
            + (f", {other} in an unrecognised state" if other > 0
               else "")
            + ".</p>")
    else:
        parts.append("<p>No scan cycles started in this period.</p>")
    # v2.5.154 Bundle C (audit I1/C): the trends/streak section
    # from the same journal_trends() aggregation the panel
    # renders, with the same excluded-row disclosure — and the
    # by-event breakdown below is zero-filled over the shared
    # EVENT_VOCABULARY, as the doctor does, instead of listing
    # nonzero events only.
    trends = summary.get("journal_trends")
    parts.append("<h2>Journal trends and streaks</h2>")
    if not isinstance(trends, dict):
        parts.append("<p>Journal trends unavailable in this digest "
                     "(the journal could not be read).</p>")
    else:
        windows = trends.get("windows") or {}
        labels = {"24h": "last 24 hours", "7d": "last 7 days",
                  "30d": "last 30 days"}
        window_parts = []
        for name, label in labels.items():
            window = windows.get(name) or {}
            current = window.get("current_total")
            prior = window.get("prior_total")
            # v2.5.155 Bundle C: each window shows its
            # ready/withheld split, not just its total — the split
            # already exists in the aggregation's by-state bucket.
            # The prior window stays a total, as before.
            split = _window_split(window.get("current"))
            if not isinstance(current, int) or current < 0 \
                    or not isinstance(prior, int) or prior < 0 \
                    or split is None:
                window_parts = None
                break
            ready_n, withheld_n, other_n = split
            part = (f"{label}: {current} cycles ({ready_n} "
                    f"ready, {withheld_n} withheld; "
                    f"prior {prior})")
            if other_n:
                part = (f"{label}: {current} cycles ({ready_n} "
                        f"ready, {withheld_n} withheld, {other_n} "
                        f"in an unrecognised state; "
                        f"prior {prior})")
            window_parts.append(part)
        streaks = trends.get("streaks") or {}
        ready = streaks.get("ready")
        withheld = streaks.get("withheld")
        age = trends.get("streak_newest_age_seconds")
        # v2.5.155 Bundle A (audit I2): a run with no age is
        # malformed — the genuine server always sends an age
        # when a run exists, so a missing age means a tampered
        # or mismatched payload, and the digest must not call
        # it "Current run" the way the old else-branch did.
        # (No run with no age is fine: "No current run."
        # claims nothing about an age.)
        if isinstance(ready, int) and ready > 0:
            kind, count = "ready", ready
        elif isinstance(withheld, int) and withheld > 0:
            kind, count = "withheld", withheld
        else:
            kind, count = None, 0
        # v2.5.157 Bundle A (audit L3): the aggregation reports
        # whether the newest row the streak walk sees is in an
        # unrecognised state; the digest discloses that instead
        # of a bare "No current run.". Absent on older payloads
        # (treated as False); a present non-boolean is
        # malformed, like a run with no age.
        broken = trends.get("streak_broken_by_unknown", False)
        if window_parts is None \
                or not isinstance(ready, int) or ready < 0 \
                or not isinstance(withheld, int) or withheld < 0 \
                or (age is not None
                    and (not isinstance(age, int) or age < 0)) \
                or (kind is not None and age is None) \
                or not isinstance(broken, bool):
            parts.append("<p>Journal trends unavailable in this "
                         "digest (the trends payload was malformed)."
                         "</p>")
        else:
            if kind is None:
                run = ("No current run — the newest cycle is in "
                       "an unrecognised state." if broken
                       else "No current run.")
            elif age > 86400:
                run = (f"Latest run: {count} {kind} in a row "
                       f"(newest cycle {age // 86400}d ago).")
            else:
                run = f"Current run: {count} {kind} in a row."
            detail = ("<p>Trends (each window vs the prior window "
                      "of the same length): "
                      + "; ".join(window_parts) + ". " + run)
            excluded = trends.get("excluded")
            if isinstance(excluded, int) and excluded > 0:
                # v2.5.155 Bundle A (audit L2): excluded counts
                # only the rows the bounded read sees, so the
                # wording says within the served windows instead
                # of reading as a whole-journal count.
                detail += (f" ({excluded} future-dated or "
                           "unreadable row(s) excluded from trends "
                           "within the served windows.)")
            parts.append(detail + "</p>")
    history = summary.get("webhook_history")
    parts.append("<h2>Webhook alerts (this period)</h2>")
    if history is None:
        parts.append("<p>Webhook outcome history unavailable in "
                     "this digest (the history file could not be "
                     "read).</p>")
    elif not history.get("exists"):
        parts.append("<p>No webhook outcome history recorded yet "
                     "(data/webhook_outcomes.jsonl does not exist) "
                     "— the normal state when webhooks are off or "
                     "unused.</p>")
    elif history.get("total"):
        counts = history["by_outcome"]
        by_process = history["by_process"]
        # v2.5.152 Bundle B: digest/doctor parity — by-event
        # counts and the latest record in the period, host only
        # exactly as recorded (the reader's whitelist guarantees
        # no URL/token/credential; the error value is truncated
        # again here, as in the doctor).
        by_event = history.get("by_event") or {}
        # v2.5.154 Bundle C: zero-filled over the shared
        # vocabulary, as the doctor does — a zero for an event is
        # an explicit zero, never an absence.
        event_parts = ", ".join(
            f"{esc(name)} {by_event.get(name, 0)}"
            for name in webhook_alerts.EVENT_VOCABULARY)
        detail = (
            f"<p>{history['total']} webhook dispatch outcomes "
            f"recorded: {counts['delivered']} delivered, "
            f"{counts['failed']} failed, {counts['skipped']} "
            f"skipped (event disabled), {counts['suppressed']} "
            f"suppressed (throttle); by event: "
            f"{event_parts or 'none'}; by process: "
            f"{by_process['scanner']} scanner, "
            f"{by_process['web']} web. Failures are counted at "
            "dispatch, independent of the rate-limited log "
            "warning.")
        last = history.get("last")
        if last is not None:
            error = last.get("error") or ""
            cap = webhook_alerts.HISTORY_ERROR_MAX_CHARS
            if len(error) > cap:
                error = error[:cap] + "…"
            detail += (
                f" Latest in this period: "
                f"{esc(str(last['ts_utc'])[:19].replace('T', ' '))} "
                f"UTC {esc(str(last['event']))} "
                f"outcome={esc(str(last['outcome']))} "
                f"(host: {esc(str(last['host']))}, "
                f"{esc(str(last['process']))}"
                + (f", {esc(error)}" if error else "")
                + ").")
        parts.append(detail + "</p>")
    else:
        parts.append("<p>No webhook dispatch outcomes recorded "
                     "in this period.</p>")
    if history and history.get("truncated"):
        parts.append(
            "<p class=\"muted\">The history file is larger than "
            "the bounded read cap, so the counts above cover its "
            "newest tail only.</p>")
    if history and history.get("corrupt"):
        parts.append(
            f"<p class=\"muted\">{history['corrupt']} unreadable "
            "history line(s) were skipped; they cannot be dated "
            "and are not included in the counts above.</p>")
    parts.append(
        "<h2>Standing notes</h2>"
        "<p>Research, not advice. These figures summarise stored paper "
        "research outcomes; checks reconcile the numbers against the "
        "stored rows but do not authenticate the source, verify market "
        "conditions or approve a trade. Execution remains disabled.</p>")
    parts.append("</main></body></html>")
    return "\n".join(parts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--period", default="7d",
                        help="window to summarise, e.g. 7d or 24h "
                             "(default: 7d)")
    parser.add_argument("--output", default=None,
                        help="output HTML path (default: "
                             "data/digests/digest-YYYY-MM-DD.html)")
    parser.add_argument("--stdout-json", action="store_true",
                        help="print the summary as JSON instead of "
                             "writing HTML")
    args = parser.parse_args(argv)
    try:
        period = parse_period(args.period)
        label = period_label(args.period)
    except ValueError as exc:
        print(f"digest: {exc}", file=sys.stderr)
        return 2
    summary = collect(period, label)
    if args.stdout_json:
        print(json.dumps(summary, indent=2, default=str))
        return 0
    if args.output:
        dest = Path(args.output)
    else:
        dest = DATA_DIR / "digests" / (
            "digest-" + datetime.now(timezone.utc).strftime("%Y-%m-%d")
            + ".html")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(render_html(summary), encoding="utf-8")
    except OSError as exc:
        # v2.5.166 (audit L3): an unwritable --output path (a
        # read-only parent, or a file where a directory is needed)
        # fails closed with a clean one-line refusal naming the
        # path instead of a raw traceback. Same class as v2.5.164
        # L2 and v2.5.165 L1; exit 1, digest itself unaffected.
        print(f"digest: cannot write {dest}: {exc}", file=sys.stderr)
        return 1
    print(f"digest: wrote {dest} "
          f"(period {summary['period_label']}, headline "
          f"{summary['headline']['state']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
