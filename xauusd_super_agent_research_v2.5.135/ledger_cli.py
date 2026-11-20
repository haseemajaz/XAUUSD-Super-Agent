"""Inspect the built-in candle and paper-trade ledger."""

import argparse
import json
from trade_ledger import TradeLedger


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["summary", "open", "recent-candles", "matches"])
    p.add_argument("--db", default="data/super_agent.db")
    p.add_argument("--limit", type=int, default=20)
    args = p.parse_args()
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
    print(json.dumps(result, indent=2, default=str))
    ledger.close()


if __name__ == "__main__":
    main()