"""
alerts.py — Multi-channel alert system.
Handles: console, desktop notification (Windows), sound, log file.
"""

import time
import logging
import math
import threading
from datetime import datetime
from patterns import Pattern, Direction
from research_statistics import finite_number


# ── Setup log file ──────────────────────────────────────────
from app_paths import LOG_DIR
# Signal logging follows the installation directory, not a shortcut's cwd.
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / f"signals_{datetime.now().strftime('%Y%m%d')}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
    ]
)
signal_logger = logging.getLogger("signals")


# ── Log retention (v2.5.138, audit T9) ──────────────────────
# Signal logs are date-named (natural daily rotation) but previously
# grew without bound. Prune files older than the retention window by
# the date in their filename; unparseable names are never touched.
LOG_RETENTION_DAYS = 90


def prune_signal_logs(retention_days: int = LOG_RETENTION_DAYS, *, log_dir=None) -> int:
    from datetime import timedelta
    from pathlib import Path
    directory = Path(log_dir) if log_dir else LOG_DIR
    cutoff = datetime.now() - timedelta(days=int(retention_days))
    removed = 0
    for path in directory.glob("signals_*.log"):
        try:
            stamp = datetime.strptime(path.stem.removeprefix("signals_"), "%Y%m%d")
        except ValueError:
            continue
        if stamp < cutoff:
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


try:
    prune_signal_logs()
except Exception:
    pass  # retention is housekeeping; never block alert setup


# ── Deduplication ───────────────────────────────────────────
class AlertDeduplicator:
    """Prevents the same pattern from alerting more than once per N minutes."""
    def __init__(self, cooldown_minutes: int = 15):
        minutes = finite_number(cooldown_minutes, "Alert cooldown")
        seconds = minutes * 60
        if minutes <= 0 or not math.isfinite(seconds):
            raise ValueError("Alert cooldown must be finite and positive in seconds")
        self.cooldown = seconds
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(pattern):
        return f"{pattern.timeframe}|{pattern.name}|{pattern.direction.value}"

    def can_alert(self, pattern: Pattern) -> bool:
        with self._lock:
            previous = self._seen.get(self._key(pattern))
            return previous is None or time.monotonic() - previous >= self.cooldown

    def register(self, pattern: Pattern) -> None:
        with self._lock:
            self._seen[self._key(pattern)] = time.monotonic()

    def should_alert(self, pattern: Pattern) -> bool:
        """Compatibility API: atomically test and consume the cooldown."""
        with self._lock:
            key = self._key(pattern)
            now = time.monotonic()
            if key in self._seen and now - self._seen[key] < self.cooldown:
                return False
            self._seen[key] = now
            return True

    def clear_old(self):
        with self._lock:
            now = time.monotonic()
            self._seen = {key: stamp for key, stamp in self._seen.items()
                          if now - stamp < self.cooldown}


# ── Sound alert ─────────────────────────────────────────────
def beep(buy: bool = True):
    """Windows: winsound. Others: terminal bell."""
    try:
        import winsound
        if buy:
            winsound.Beep(880, 300)   # high pitch = buy
            time.sleep(0.1)
            winsound.Beep(1100, 300)
        else:
            winsound.Beep(440, 400)   # low pitch = sell
            time.sleep(0.1)
            winsound.Beep(330, 400)
    except ImportError:
        print("\a", end="", flush=True)


# ── Desktop notification (Windows toast) ────────────────────
def desktop_notify(title: str, message: str):
    try:
        from win10toast import ToastNotifier
        t = ToastNotifier()
        t.show_toast(title, message, duration=8, threaded=True)
    except Exception:
        pass  # Not fatal — console alert is enough


# ── Console alert ────────────────────────────────────────────
RESET  = "\033[0m"
BOLD   = "\033[1m"
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
DIM    = "\033[2m"

def _color(p: Pattern) -> str:
    if p.direction == Direction.BULLISH:
        return GREEN
    elif p.direction == Direction.BEARISH:
        return RED
    return YELLOW

def console_alert(pattern: Pattern):
    c   = _color(pattern)
    sig = pattern.signal
    sep = "=" * 62

    print(f"\n{c}{BOLD}{sep}{RESET}")
    print(f"{c}{BOLD}  ● {sig}  |  {pattern.name}  [{pattern.timeframe}]{RESET}")
    print(f"{c}{sep}{RESET}")
    print(f"  Confidence  : {pattern.confidence:.0f}%")
    print(f"  Entry       : ${pattern.entry:,.2f}")
    print(f"  Stop Loss   : ${pattern.stop_loss:,.2f}")
    print(f"  Take Profit : ${pattern.take_profit:,.2f}")
    print(f"  R:R         : 1:{pattern.rr}")
    print(f"  Notes       : {pattern.notes}")
    print(f"{DIM}  Time        : {pattern.timestamp.strftime('%Y-%m-%d %H:%M:%S')}{RESET}")
    print(f"{c}{sep}{RESET}\n")


def log_signal(pattern: Pattern):
    signal_logger.info(
        f"{pattern.signal:<4} | {pattern.timeframe:<4} | "
        f"{pattern.name:<30} | "
        f"Conf:{pattern.confidence:.0f}% | "
        f"E:{pattern.entry:.2f} SL:{pattern.stop_loss:.2f} "
        f"TP:{pattern.take_profit:.2f} R:R 1:{pattern.rr} | "
        f"{pattern.notes}"
    )


# ── Master fire alert ────────────────────────────────────────
def fire_alert(pattern: Pattern,
               sound: bool = True,
               desktop: bool = True,
               webhook_url: str | None = None,
               webhook_events=None,
               symbol: str | None = None,
               trade_id=None):
    console_alert(pattern)
    log_signal(pattern)
    if sound:
        beep(buy=pattern.direction == Direction.BULLISH)
    if desktop:
        desktop_notify(
            title=f"XAUUSD {pattern.signal} — {pattern.name}",
            message=(f"[{pattern.timeframe}] Entry ${pattern.entry:,.2f} | "
                     f"SL ${pattern.stop_loss:,.2f} | TP ${pattern.take_profit:,.2f} | "
                     f"Conf {pattern.confidence:.0f}%")
        )
    if webhook_url:
        # v2.5.142 (FE1): outbound webhook sink, off by default (no
        # URL configured -> this branch never runs and behaviour is
        # bit-identical). Fire-and-forget on a daemon thread inside
        # webhook_alerts, so delivery can never stall the scan cycle.
        # v2.5.150 (Bundle D): webhook_events is the per-event
        # toggle selection; the gate lives in notify_setup_admitted.
        from webhook_alerts import notify_setup_admitted
        notify_setup_admitted(pattern, symbol, trade_id, webhook_url,
                              events=webhook_events)
