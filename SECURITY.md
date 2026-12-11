# Security policy

## Scope and boundary

XAUUSD Super Agent Research is research/shadow-only software. It has
**no trade-execution path**: there is no `order_send` call in the
application, `execution_enabled` is hard-coded to `False`, and it
cannot place trades. A report that this boundary can be crossed —
any way to make the software submit, modify, or close a real order —
is the most serious class of report for this project and is treated
as such.

The web dashboard binds to loopback (`127.0.0.1`) by default.
Exposing it beyond loopback is not a supported configuration; the
host guard and the mutating-request token guard are defence in
depth, not a licence to publish the port.

## Reporting a vulnerability

Please report privately rather than in a public issue:

- Use GitHub's private vulnerability reporting for this repository
  (**Security → Report a vulnerability**) if it is available to you.
- Otherwise, open a minimal public issue that says only that you
  have a security report and how to reach you — no details, no
  proof-of-concept, no logs — and wait for a private channel.

Include, in the private report: the version (see `build_info.py`),
what you observed, and the smallest reproduction you have.

**Never paste secrets into a report or an issue**: no webhook URLs
(they often embed a token in the path), no MetaTrader 5 account
logins or passwords (the software never asks for an MT5 password —
any prompt claiming otherwise is not this project), no `.env`
contents, no database files.

## Webhook URLs

Webhook alerts are **off by default**; nothing is sent until you
configure a URL via `--webhook-url` or the
`XAUUSD_ALERT_WEBHOOK_URL` environment variable. Handling rules in
the code:

- Only `http`/`https` URLs with a host are accepted. A URL with
  embedded credentials (`https://user:pass@host/…`) is rejected as
  a configuration error at load and refused again at delivery;
  token-in-path URLs (the common chat/ntfy pattern) work.
- The full URL is never logged — delivery failures log the host
  only, rate-limited, because the path may carry a secret token.
- Delivery is outbound-only POST; the webhook adds no inbound
  surface, route, or listener. Redirects that would downgrade the
  POST to a GET (301/302/303) are refused and logged as failures.
- Payloads carry the same research data the local desktop
  notification shows (symbol, pattern, levels, grade, paper-trade
  id) — research records, never orders.

Treat your webhook URL like a password: anyone who has it can post
fake alerts to your receiver.

## Supported versions

Only the latest release is supported. Fixes land on `main` and ship
in the next release; there are no backport branches.
