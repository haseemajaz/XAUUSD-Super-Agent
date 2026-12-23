"""Inspect the built-in candle and paper-trade ledger."""

import argparse
import json
import sqlite3
import sys

from app_paths import print_database_recovery_guidance
from trade_ledger import TradeLedger


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["summary", "open", "recent-candles", "matches"])
    p.add_argument("--db", default="data/super_agent.db")
    p.add_argument("--limit", type=int, default=20)
    args = p.parse_args()
    try:
        ledger = TradeLedger(args.db)
        if args.command == "summary":
            result = ledger.summary()
        elif args.command == "open":
            result = [dict(x) for x in ledger.open_trades()]
        elif args.command == "recent-candles":
            result = [dict(x) for x in ledger.db.execute(
                "SELECT * FROM candles ORDER BY id DESC LIMIT ?", (args.limit,)
            )]
        else:
            result = [dict(x) for x in ledger.db.execute("""
              SELECT c.symbol,c.timeframe,c.open_time,l.logic_name,l.score,l.reason
              FROM candle_logic l JOIN candles c ON c.id=l.candle_id
              WHERE l.matched=1 ORDER BY c.id DESC LIMIT ?
            """, (args.limit,))]
    except (sqlite3.DatabaseError, RuntimeError) as exc:
        # v2.5.164 (audit L2): a corrupt/unreadable ledger DB fails
        # closed with the shared recovery guidance instead of a raw
        # traceback (v2.5.141 standard, as in scanner.py/server.py).
        # Construction is shared by all four commands, and the
        # commands run inside the same guard so a DB that opens
        # but cannot be queried fails the same way. Semantics
        # unchanged — exit 1, file untouched.
        # v2.5.171 (audit L2): RuntimeError joins the catch —
        # TradeLedger._check_initial_schema deliberately raises it
        # for a newer schema ("Ledger schema 7 is newer than
        # supported 3") and for a research database ("Web research
        # database is not a paper ledger"), and pointing --db at
        # scanner.db instead of super_agent.db is an easy operator
        # mistake (both live in data/). The message is carried in
        # the guidance; the file is left untouched.
        print_database_recovery_guidance(args.db, exc, [
            "Recovery: with the scanner stopped, restore a "
            "pre-migration backup — copies named "
            "<ledger>_pre_migration_v*.db sit beside the ledger "
            "file; copy one over the ledger file name to roll "
            "back.",
            "Or move the damaged file aside (do not delete it) "
            "and restart to begin a fresh ledger.",
            "See DOCS.html, 'Backups & snapshots'.",
        ])
        return 1
    print(json.dumps(result, indent=2, default=str))
    ledger.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
