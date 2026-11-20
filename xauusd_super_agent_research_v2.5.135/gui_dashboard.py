"""
gui_dashboard.py — Professional live GUI dashboard for XAUUSD Pattern Scanner.
Uses tkinter (built into Python — no extra install needed).
Runs in its own thread alongside the scanner loop.
"""

import tkinter as tk
from tkinter import ttk, font
import threading
import time
import webbrowser
from datetime import datetime
from runtime_identity import require_fresh_tick
from account_display import account_display
from operational_log import warn_rate_limited
from collections import deque
from patterns import Pattern, Direction, PatternType


# ─────────────────────────────────────────────────────────────
#  Color palette
# ─────────────────────────────────────────────────────────────
BG        = "#0d0f14"
BG2       = "#13161e"
BG3       = "#1a1d28"
BORDER    = "#252836"
GREEN     = "#00e676"
GREEN_DIM = "#004d2e"
RED       = "#ff4444"
RED_DIM   = "#4d0000"
GOLD      = "#f5c842"
GOLD_DIM  = "#3d3000"
BLUE      = "#4db8ff"
PURPLE    = "#b388ff"
GREY      = "#5a6070"
WHITE     = "#e8ecf4"
WHITE2    = "#b0b8cc"
CYAN      = "#00bcd4"


def dir_color(d: Direction) -> str:
    if d == Direction.BULLISH: return GREEN
    if d == Direction.BEARISH: return RED
    return GOLD


def conf_color(c: float) -> str:
    if c >= 80: return GREEN
    if c >= 70: return GOLD
    return RED


def ptype_color(p: PatternType) -> str:
    return {
        PatternType.CHART:     GOLD,
        PatternType.CANDLE:    BLUE,
        PatternType.SR:        PURPLE,
        PatternType.INDICATOR: CYAN,
        PatternType.VOLUME:    GREEN,
    }.get(p, WHITE2)


# ─────────────────────────────────────────────────────────────
#  Main GUI Window
# ─────────────────────────────────────────────────────────────

class GUIDashboard:
    def __init__(self):
        self.root        = None
        self.running     = False
        self._lock       = threading.Lock()
        self._tick       = {}
        self._scan_res   = {}
        self._ctx_map    = {}
        self._history    = deque(maxlen=100)
        self._scan_count = 0
        self._account    = {}
        self._start_time = time.time()
        self._thread     = None
        self._error      = ""
        self._startup_error = None
        self._ready      = threading.Event()
        self._startup_cancelled = threading.Event()

    # ── Public API (called from scanner thread) ──────────────

    def update(self, tick: dict, scan_results: dict, account: dict = None, ctx_map: dict = None):
        with self._lock:
            self._error    = ""
            self._tick     = dict(tick) if isinstance(tick, dict) else {}
            self._scan_res = dict(scan_results) if isinstance(scan_results, dict) else {}
            self._ctx_map  = dict(ctx_map) if isinstance(ctx_map, dict) else {}
            self._account = dict(account) if isinstance(account, dict) else {}
            self._scan_count += 1
            # Add new top signals to history
            all_p = []
            for ps in self._scan_res.values():
                all_p += ps
            if all_p:
                best = sorted(all_p, key=lambda p: p.confidence, reverse=True)[0]
                if not self._history or self._history[0].name != best.name:
                    self._history.appendleft(best)

    def invalidate(self, reason):
        """Drop current state; retained history is never presented as live."""
        with self._lock:
            self._tick = {}
            self._scan_res = {}
            self._ctx_map = {}
            self._account = {}
            self._error = str(reason)

    def start(self):
        """Report construction failures instead of silently losing the GUI thread."""
        self._ready.clear()
        self._startup_cancelled.clear()
        self._startup_error = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if not self._ready.wait(10):
            self._startup_cancelled.set()
            raise RuntimeError("GUI startup did not complete within 10 seconds")
        if self._startup_error is not None:
            raise RuntimeError(f"GUI startup failed: {self._startup_error}") from self._startup_error

    def _run(self):
        try:
            self.root = tk.Tk()
            self.root.title("XAUUSD Pattern Scanner — Live")
            self.root.configure(bg=BG)
            self.root.geometry("1280x820")
            self.root.minsize(1000, 700)
            self.root.resizable(True, True)
            try:
                self.root.iconbitmap(default="")
            except tk.TclError:
                pass  # Optional window icon only.
            self._build_ui()
            if self._startup_cancelled.is_set():
                return
            self.running = True
            self._schedule_refresh()
            self._ready.set()
            self.root.mainloop()
        except Exception as exc:
            self._startup_error = exc
            warn_rate_limited("gui_runtime", f"Dashboard failed: {exc}")
        finally:
            self.running = False
            self._ready.set()
            if self.root is not None:
                try:
                    self.root.destroy()
                except tk.TclError:
                    pass

    # ── UI Construction ──────────────────────────────────────

    def _build_ui(self):
        root = self.root

        # ── Top bar ──────────────────────────────────────────
        topbar = tk.Frame(root, bg=BG2, height=64)
        topbar.pack(fill="x", padx=0, pady=0)
        topbar.pack_propagate(False)

        self.lbl_symbol = tk.Label(topbar, text="XAU / USD",
                                   font=("Consolas", 22, "bold"),
                                   fg=GOLD, bg=BG2)
        self.lbl_symbol.pack(side="left", padx=20, pady=10)

        self.lbl_price = tk.Label(topbar, text="$-.--",
                                  font=("Consolas", 26, "bold"),
                                  fg=WHITE, bg=BG2)
        self.lbl_price.pack(side="left", padx=8)

        self.lbl_chg = tk.Label(topbar, text="Change unavailable",
                                font=("Consolas", 13),
                                fg=WHITE2, bg=BG2)
        self.lbl_chg.pack(side="left", padx=4)

        self.lbl_spread = tk.Label(topbar, text="Spread: -",
                                   font=("Consolas", 11),
                                   fg=GREY, bg=BG2)
        self.lbl_spread.pack(side="left", padx=20)

        # Right side of topbar
        right_top = tk.Frame(topbar, bg=BG2)
        right_top.pack(side="right", padx=16)

        tk.Button(
            right_top, text="OPEN XAUUSD STUDIO",
            command=lambda: webbrowser.open("http://127.0.0.1:5000/terminal"),
            font=("Consolas", 9, "bold"), fg="#a9d2ff", bg=BG3,
            activeforeground=WHITE, activebackground=BG3,
            relief="flat", padx=10, pady=3, cursor="hand2",
        ).pack(anchor="e", pady=(0, 2))

        self.lbl_time = tk.Label(right_top, text="--:--:--",
                                 font=("Consolas", 12), fg=GREY, bg=BG2)
        self.lbl_time.pack(anchor="e")

        self.lbl_scans = tk.Label(right_top, text="Scans: 0",
                                  font=("Consolas", 10), fg=GREY, bg=BG2)
        self.lbl_scans.pack(anchor="e")

        self.lbl_uptime = tk.Label(right_top, text="Uptime: 0:00:00",
                                   font=("Consolas", 10), fg=GREY, bg=BG2)
        self.lbl_uptime.pack(anchor="e")

        # ── Account strip ─────────────────────────────────────
        accbar = tk.Frame(root, bg=BG3, height=54)
        accbar.pack(fill="x")
        accbar.pack_propagate(False)

        self.lbl_acc = tk.Label(accbar,
                                text="Connecting to MT5...",
                                font=("Consolas", 10), fg=WHITE2, bg=BG3,
                                justify="left", anchor="w")
        self.lbl_acc.pack(side="left", fill="x", expand=True, padx=16, pady=3)

        # ── Bias bar ──────────────────────────────────────────
        biasbar = tk.Frame(root, bg=BG2, height=40)
        biasbar.pack(fill="x")
        biasbar.pack_propagate(False)

        tk.Label(biasbar, text="SIGNAL BIAS", font=("Consolas", 10, "bold"),
                 fg=GREY, bg=BG2).pack(side="left", padx=16, pady=8)

        self.lbl_bias = tk.Label(biasbar, text="SCANNING...",
                                 font=("Consolas", 13, "bold"),
                                 fg=WHITE, bg=BG2)
        self.lbl_bias.pack(side="left", padx=8)

        self.lbl_bias_counts = tk.Label(biasbar, text="",
                                        font=("Consolas", 11), fg=GREY, bg=BG2)
        self.lbl_bias_counts.pack(side="left", padx=8)

        # TF badges
        self.tf_frames: dict[str, tk.Label] = {}
        self.tf_box = tk.Frame(biasbar, bg=BG2)
        self.tf_box.pack(side="right", padx=12)

        # ── Main body (3 columns) ─────────────────────────────
        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=8, pady=6)

        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.columnconfigure(2, weight=2)
        body.rowconfigure(0, weight=1)

        # LEFT — Signals table
        left_card, left = self._card(body, "TOP SIGNALS  (sorted by confidence)")
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 4), pady=0)
        self._build_signals_table(left)

        # MIDDLE — Trade guidance
        mid_card, mid = self._card(body, "TRADE GUIDANCE")
        mid_card.grid(row=0, column=1, sticky="nsew", padx=4, pady=0)
        self._build_guidance(mid)

        # RIGHT — Alert history
        right_card, right = self._card(body, "ALERT HISTORY")
        right_card.grid(row=0, column=2, sticky="nsew", padx=(4, 0), pady=0)
        self._build_history(right)

        # ── Status bar ────────────────────────────────────────
        statusbar = tk.Frame(root, bg=BG3, height=22)
        statusbar.pack(fill="x", side="bottom")
        statusbar.pack_propagate(False)

        self.lbl_status = tk.Label(statusbar,
                                   text="● Connecting...",
                                   font=("Consolas", 9), fg=GOLD, bg=BG3)
        self.lbl_status.pack(side="left", padx=12, pady=2)

        self.lbl_logfile = tk.Label(statusbar,
                                    text="Log: logs/signals_YYYYMMDD.log",
                                    font=("Consolas", 9), fg=GREY, bg=BG3)
        self.lbl_logfile.pack(side="right", padx=12)

    def _card(self, parent, title: str) -> tuple[tk.Frame, tk.Frame]:
        outer = tk.Frame(parent, bg=BORDER, bd=0)
        title_bar = tk.Frame(outer, bg=BG3)
        title_bar.pack(fill="x")
        tk.Label(title_bar, text=title,
                 font=("Consolas", 10, "bold"),
                 fg=CYAN, bg=BG3).pack(side="left", padx=10, pady=5)
        inner = tk.Frame(outer, bg=BG2)
        inner.pack(fill="both", expand=True, padx=1, pady=(0, 1))
        return outer, inner

    # ── Signals table ────────────────────────────────────────

    def _build_signals_table(self, parent: tk.Frame):
        cols = ("sig", "tf", "pattern", "conf", "entry", "sl", "tp", "rr")
        headers = ("Signal", "TF", "Pattern", "Conf%", "Entry", "SL", "TP", "R:R")

        style = ttk.Style()
        style.theme_use("default")
        style.configure("Dark.Treeview",
                         background=BG2, foreground=WHITE2,
                         fieldbackground=BG2, rowheight=28,
                         font=("Consolas", 10))
        style.configure("Dark.Treeview.Heading",
                         background=BG3, foreground=GREY,
                         font=("Consolas", 9, "bold"), relief="flat")
        style.map("Dark.Treeview",
                  background=[("selected", BG3)],
                  foreground=[("selected", WHITE)])

        self.tree = ttk.Treeview(parent, columns=cols, show="headings",
                                  style="Dark.Treeview", selectmode="browse")

        widths = [60, 45, 200, 55, 85, 85, 85, 50]
        for col, hdr, w in zip(cols, headers, widths):
            self.tree.heading(col, text=hdr)
            self.tree.column(col, width=w, anchor="center" if col in ("sig","tf","conf","rr") else "e")

        # Tag colors
        self.tree.tag_configure("buy",     foreground=GREEN)
        self.tree.tag_configure("sell",    foreground=RED)
        self.tree.tag_configure("neutral", foreground=GOLD)
        self.tree.tag_configure("chart",   foreground=GOLD)
        self.tree.tag_configure("candle",  foreground=BLUE)
        self.tree.tag_configure("sr",      foreground=PURPLE)
        self.tree.tag_configure("ind",     foreground=CYAN)
        self.tree.tag_configure("vol",     foreground=GREEN)

        vsb = ttk.Scrollbar(parent, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)

        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # Notes panel below
        self.notes_var = tk.StringVar(value="← Click a pattern to see trade notes")
        notes_frame = tk.Frame(parent, bg=BG3, height=50)
        notes_frame.pack(fill="x", side="bottom")
        notes_frame.pack_propagate(False)
        tk.Label(notes_frame, textvariable=self.notes_var,
                 font=("Consolas", 10), fg=WHITE2, bg=BG3,
                 wraplength=560, justify="left").pack(padx=10, pady=6, anchor="w")

        self.tree.bind("<<TreeviewSelect>>", self._on_select)

    def _on_select(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        item = self.tree.item(sel[0])
        vals = item["values"]
        if vals and len(vals) >= 8:
            self.notes_var.set(f"Entry ${vals[4]}  |  SL ${vals[5]}  |  TP ${vals[6]}  |  R:R {vals[7]}  |  {item.get('tags',[''])[0].upper()}")

    # ── Guidance panel ──────────────────────────────────────

    def _build_guidance(self, parent: tk.Frame):
        self.guide_direction = tk.Label(parent, text="SCANNING...",
                                        font=("Consolas", 20, "bold"),
                                        fg=WHITE, bg=BG2)
        self.guide_direction.pack(pady=(16, 4))

        self.guide_reason = tk.Label(parent, text="Waiting for data...",
                                     font=("Consolas", 10), fg=GREY, bg=BG2,
                                     wraplength=260, justify="center")
        self.guide_reason.pack(pady=(0, 14))

        # 20-bar deep context panel
        sep_ctx = tk.Frame(parent, bg=BORDER, height=1)
        sep_ctx.pack(fill="x", padx=12, pady=2)
        tk.Label(parent, text="20-BAR DEEP CONTEXT",
                 font=("Consolas", 8, "bold"), fg=GREY, bg=BG2).pack(pady=(4, 0))
        self.guide_context = tk.Label(parent, text="Analysing 20 candles...",
                                      font=("Consolas", 8), fg=GOLD, bg=BG2,
                                      wraplength=280, justify="left", anchor="w")
        self.guide_context.pack(fill="x", padx=12, pady=(2, 8))
        sep = tk.Frame(parent, bg=BORDER, height=1)
        sep.pack(fill="x", padx=12, pady=4)

        # Best trade box
        tk.Label(parent, text="BEST TRADE RIGHT NOW",
                 font=("Consolas", 9, "bold"), fg=GREY, bg=BG2).pack(pady=(8, 2))

        self.best_frame = tk.Frame(parent, bg=BG3, bd=0)
        self.best_frame.pack(fill="x", padx=12, pady=4)

        self.best_sig   = tk.Label(self.best_frame, text="—",
                                   font=("Consolas", 14, "bold"), fg=WHITE, bg=BG3)
        self.best_sig.pack(pady=(8, 0))

        self.best_name  = tk.Label(self.best_frame, text="",
                                   font=("Consolas", 11), fg=WHITE2, bg=BG3)
        self.best_name.pack()

        self.best_tf    = tk.Label(self.best_frame, text="",
                                   font=("Consolas", 10), fg=GREY, bg=BG3)
        self.best_tf.pack()

        sep2 = tk.Frame(self.best_frame, bg=BORDER, height=1)
        sep2.pack(fill="x", padx=8, pady=6)

        levels_frame = tk.Frame(self.best_frame, bg=BG3)
        levels_frame.pack(fill="x", padx=12, pady=(0, 6))
        levels_frame.columnconfigure(0, weight=1)
        levels_frame.columnconfigure(1, weight=1)

        def kv_row(row, label, var, fg=WHITE2):
            tk.Label(levels_frame, text=label, font=("Consolas", 9),
                     fg=GREY, bg=BG3).grid(row=row, column=0, sticky="w", pady=1)
            lbl = tk.Label(levels_frame, textvariable=var, font=("Consolas", 9, "bold"),
                           fg=fg, bg=BG3)
            lbl.grid(row=row, column=1, sticky="e", pady=1)
            return lbl

        self._b_entry = tk.StringVar(value="—")
        self._b_sl    = tk.StringVar(value="—")
        self._b_tp    = tk.StringVar(value="—")
        self._b_rr    = tk.StringVar(value="—")
        self._b_conf  = tk.StringVar(value="—")

        kv_row(0, "Entry",       self._b_entry)
        self._sl_lbl = kv_row(1, "Stop Loss",   self._b_sl, RED)
        self._tp_lbl = kv_row(2, "Take Profit", self._b_tp, GREEN)
        kv_row(3, "R : R",       self._b_rr)
        kv_row(4, "Confidence",  self._b_conf)

        # Stats summary
        sep3 = tk.Frame(parent, bg=BORDER, height=1)
        sep3.pack(fill="x", padx=12, pady=8)

        tk.Label(parent, text="PATTERN BREAKDOWN",
                 font=("Consolas", 9, "bold"), fg=GREY, bg=BG2).pack(pady=(0, 4))

        stats_grid = tk.Frame(parent, bg=BG2)
        stats_grid.pack(fill="x", padx=12)
        stats_grid.columnconfigure(0, weight=1)
        stats_grid.columnconfigure(1, weight=1)

        self._stat_vars = {}
        labels = [
            ("Chart", PatternType.CHART, GOLD),
            ("Candle", PatternType.CANDLE, BLUE),
            ("S/R", PatternType.SR, PURPLE),
            ("Indicator", PatternType.INDICATOR, CYAN),
            ("Volume", PatternType.VOLUME, GREEN),
        ]
        for i, (name, ptype, color) in enumerate(labels):
            tk.Label(stats_grid, text=name, font=("Consolas", 9),
                     fg=color, bg=BG2).grid(row=i, column=0, sticky="w", pady=1)
            v = tk.StringVar(value="0")
            self._stat_vars[ptype] = v
            tk.Label(stats_grid, textvariable=v, font=("Consolas", 9, "bold"),
                     fg=WHITE2, bg=BG2).grid(row=i, column=1, sticky="e", pady=1)

    # ── History panel ────────────────────────────────────────

    def _build_history(self, parent: tk.Frame):
        self.hist_text = tk.Text(parent, bg=BG2, fg=WHITE2,
                                 font=("Consolas", 9),
                                 state="disabled", wrap="word",
                                 relief="flat", padx=8, pady=6,
                                 insertbackground=WHITE)
        vsb = tk.Scrollbar(parent, command=self.hist_text.yview, bg=BG3)
        self.hist_text.configure(yscrollcommand=vsb.set)
        self.hist_text.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # Text tags
        self.hist_text.tag_configure("buy",    foreground=GREEN)
        self.hist_text.tag_configure("sell",   foreground=RED)
        self.hist_text.tag_configure("watch",  foreground=GOLD)
        self.hist_text.tag_configure("grey",   foreground=GREY)
        self.hist_text.tag_configure("white",  foreground=WHITE)
        self.hist_text.tag_configure("dim",    foreground=GREY)
        self.hist_text.tag_configure("gold",   foreground=GOLD)
        self.hist_text.tag_configure("cyan",   foreground=CYAN)
        self.hist_text.tag_configure("sep",    foreground=BORDER)

    # ── Refresh cycle ────────────────────────────────────────

    def _schedule_refresh(self):
        if self._startup_cancelled.is_set():
            self.running = False
            try:
                self.root.destroy()
            except tk.TclError:
                pass
            return
        try:
            self.root.after(500, self._refresh)
        except tk.TclError:
            self.running = False

    def _refresh(self):
        try:
            with self._lock:
                tick     = dict(self._tick)
                scan_res = {k: list(v) for k, v in self._scan_res.items()}
                account  = dict(self._account)
                scan_c   = self._scan_count
                history  = list(self._history)
                ctx_map  = dict(self._ctx_map)
                error = self._error

            if tick:
                try:
                    require_fresh_tick(tick)
                except ValueError as exc:
                    tick, scan_res, ctx_map, account = {}, {}, {}, {}
                    error = str(exc)
            else:
                scan_res, ctx_map, account = {}, {}, {}
            self._refresh_topbar(tick, scan_c)
            self._refresh_account(account)
            self._refresh_bias(scan_res, ctx_map)
            self._refresh_signals(scan_res)
            self._refresh_guidance(scan_res, ctx_map)
            self._refresh_history(history)
            self._refresh_status(tick)
            if error:
                self.lbl_status.config(text=f"● UNAVAILABLE — {error}", fg=GOLD)

        except Exception as e:
            warn_rate_limited("gui_refresh", f"Dashboard refresh failed: {e}")
            try:
                self.lbl_status.config(text=f"● UI UPDATE FAILED — {e}", fg=RED)
            except tk.TclError:
                self.running = False
        finally:
            self._schedule_refresh()

    def _refresh_topbar(self, tick: dict, scan_c: int):
        cur = tick.get("mid", 0)
        if cur:
            self.lbl_price.config(text=f"${cur:,.2f}")
            spread = tick.get("spread", 0)
            self.lbl_spread.config(text=f"Spread: {spread:.2f}")
        else:
            self.lbl_price.config(text="$-.--")
            self.lbl_spread.config(text="Spread: unavailable")

        self.lbl_time.config(text=datetime.now().strftime("%H:%M:%S"))
        self.lbl_scans.config(text=f"Scans: {scan_c}")

        up = int(time.time() - self._start_time)
        h, m, s = up//3600, (up%3600)//60, up%60
        self.lbl_uptime.config(text=f"Uptime: {h:02d}:{m:02d}:{s:02d}")

    def _refresh_account(self, account: dict):
        data = account_display(account)
        if data is None:
            self.lbl_acc.config(text="Account observation unavailable")
            return
        self.lbl_acc.config(text=(
            f"Account currency: {data['currency']}  |  No conversion; values may be rounded\n"
            f"Equity: {data['equity']}  |  P&L: {data['profit']}  |  Free margin: {data['free_margin']}"
            f"  |  Server: {data['server']}  |  Leverage: {data['leverage']}"
        ))

    def _refresh_bias(self, scan_res: dict, ctx_map: dict = None):
        all_p = [p for ps in scan_res.values() for p in ps]
        buy_c  = sum(1 for p in all_p if p.direction == Direction.BULLISH)
        sell_c = sum(1 for p in all_p if p.direction == Direction.BEARISH)
        total  = len(all_p)

        if buy_c > sell_c + 3:
            bias, color = "BULLISH ▲", GREEN
        elif sell_c > buy_c + 3:
            bias, color = "BEARISH ▼", RED
        elif total == 0:
            bias, color = "SCANNING...", GREY
        else:
            bias, color = "MIXED — WAIT", GOLD

        self.lbl_bias.config(text=bias, fg=color)
        self.lbl_bias_counts.config(
            text=f"  {buy_c} BUY  ·  {sell_c} SELL  ·  {total} total patterns"
        )

        # TF badges
        for w in self.tf_box.winfo_children():
            w.destroy()
        for tf, patterns in scan_res.items():
            b = sum(1 for p in patterns if p.direction==Direction.BULLISH)
            s = sum(1 for p in patterns if p.direction==Direction.BEARISH)
            clr = GREEN if b > s else RED if s > b else GREY
            ctx = ctx_map.get(tf) if ctx_map else None
            grade_txt = f"[{ctx.grade}]" if ctx else ""
            trend_txt = f" {ctx.trend_dir[:3]}" if ctx else ""
            tk.Label(self.tf_box, text=f" {tf}{grade_txt}{trend_txt} ",
                     font=("Consolas", 9, "bold"), fg=clr,
                     bg=BG3, relief="flat", padx=4).pack(side="left", padx=2)

    def _refresh_signals(self, scan_res: dict):
        all_p = sorted(
            [p for ps in scan_res.values() for p in ps],
            key=lambda p: p.confidence, reverse=True
        )

        # Clear table
        for item in self.tree.get_children():
            self.tree.delete(item)

        seen = set()
        for p in all_p:
            if p.name in seen:
                continue
            seen.add(p.name)

            tag = ("buy" if p.direction==Direction.BULLISH else
                   "sell" if p.direction==Direction.BEARISH else "neutral")

            self.tree.insert("", "end",
                values=(
                    p.signal,
                    p.timeframe,
                    p.name,
                    f"{p.confidence:.0f}%",
                    f"${p.entry:,.2f}",
                    f"${p.stop_loss:,.2f}",
                    f"${p.take_profit:,.2f}",
                    f"1:{p.rr}"
                ),
                tags=(tag,)
            )

    def _refresh_guidance(self, scan_res: dict, ctx_map: dict = None):
        all_p = sorted(
            [p for ps in scan_res.values() for p in ps],
            key=lambda p: p.confidence, reverse=True
        )

        bull = [p for p in all_p if p.direction==Direction.BULLISH]
        bear = [p for p in all_p if p.direction==Direction.BEARISH]

        if bull and bear:
            bc, rc = bull[0].confidence, bear[0].confidence
            if bc > rc + 10:
                direction, color, reason = "LEAN LONG ▲", GREEN, f"Buy signals stronger ({bc:.0f}% vs {rc:.0f}%)"
            elif rc > bc + 10:
                direction, color, reason = "LEAN SHORT ▼", RED, f"Sell signals stronger ({rc:.0f}% vs {bc:.0f}%)"
            else:
                direction, color, reason = "MIXED — WAIT", GOLD, f"Buy/Sell balanced ({bc:.0f}% vs {rc:.0f}%). No clear edge."
        elif bull:
            direction, color, reason = "LEAN LONG ▲", GREEN, "Only buy signals active."
        elif bear:
            direction, color, reason = "LEAN SHORT ▼", RED, "Only sell signals active."
        else:
            direction, color, reason = "SCANNING...", GREY, "No patterns yet."

        self.guide_direction.config(text=direction, fg=color)
        self.guide_reason.config(text=reason)

        # 20-bar context — show in guidance if available
        best_ctx = None
        if ctx_map:
            for tf in ["H1","M15","M5","M1"]:
                if tf in ctx_map and ctx_map[tf].grade in ("A","B"):
                    best_ctx = ctx_map[tf]; break
            if best_ctx is None:
                best_ctx = next(iter(ctx_map.values()), None)
        if best_ctx and hasattr(self, "guide_context"):
            gc = best_ctx.grade
            nl = "\n"
            ctx_text = (
                "20-bar Grade " + gc + ": " + best_ctx.trend_dir + " | " + best_ctx.momentum + " | "
                "RSI " + str(round(best_ctx.rsi)) + " | " + best_ctx.wick_pressure + " | ATR " + str(round(best_ctx.atr,1)) + nl
                + best_ctx.entry_advice[:90] + nl
                + best_ctx.risk_note
            )
            self.guide_context.config(text=ctx_text)
        else:
            self.guide_context.config(text="No current closed-candle context")

        # Best trade
        if all_p:
            best = all_p[0]
            bc   = dir_color(best.direction)
            self.best_sig.config(text=f"● {best.signal}", fg=bc)
            self.best_name.config(text=best.name, fg=bc)
            self.best_tf.config(text=f"[{best.timeframe}]  {best.confidence:.0f}% confidence")
            self._b_entry.set(f"${best.entry:,.2f}")
            self._b_sl.set(f"${best.stop_loss:,.2f}")
            self._b_tp.set(f"${best.take_profit:,.2f}")
            self._b_rr.set(f"1:{best.rr}")
            self._b_conf.set(f"{best.confidence:.0f}%")
        else:
            self.best_sig.config(text="—", fg=GREY)
            self.best_name.config(text="No current trade candidate", fg=GREY)
            self.best_tf.config(text="")
            for var in (self._b_entry, self._b_sl, self._b_tp, self._b_rr, self._b_conf):
                var.set("—")

        # Stats
        ptype_counts = {}
        for p in all_p:
            ptype_counts[p.ptype] = ptype_counts.get(p.ptype, 0) + 1
        for ptype, var in self._stat_vars.items():
            var.set(str(ptype_counts.get(ptype, 0)))

    def _refresh_history(self, history: list):
        self.hist_text.config(state="normal")
        self.hist_text.delete("1.0", "end")
        for p in history[:40]:
            ts  = p.timestamp.strftime("%H:%M:%S")
            tag = ("buy" if p.direction==Direction.BULLISH else
                   "sell" if p.direction==Direction.BEARISH else "watch")

            self.hist_text.insert("end", f"[{ts}] ", "dim")
            self.hist_text.insert("end", f"{p.signal:<4}", tag)
            self.hist_text.insert("end", f" {p.timeframe} ", "cyan")
            self.hist_text.insert("end", f"{p.name}\n", tag)
            self.hist_text.insert("end",
                f"         E:${p.entry:,.2f} SL:${p.stop_loss:,.2f} TP:${p.take_profit:,.2f}\n",
                "dim")
            self.hist_text.insert("end", "         " + p.notes[:52] + "\n", "grey")
            self.hist_text.insert("end", "─" * 44 + "\n", "sep")
        self.hist_text.config(state="disabled")

    def _refresh_status(self, tick: dict):
        if tick:
            try:
                require_fresh_tick(tick)
            except ValueError as exc:
                self.lbl_status.config(text=f"● UNAVAILABLE — {exc}", fg=GOLD)
                return
            t = tick["time"]
            self.lbl_status.config(
                text=f"● LIVE  —  Last tick: {t.strftime('%H:%M:%S') if hasattr(t,'strftime') else str(t)}",
                fg=GREEN
            )
            from datetime import datetime as dt
            self.lbl_logfile.config(
                text=f"Log: logs/signals_{dt.now().strftime('%Y%m%d')}.log"
            )
        else:
            self.lbl_status.config(text="● Connecting to MT5...", fg=GOLD)


# ─────────────────────────────────────────────────────────────
#  Standalone test (without MT5)
# ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import random
    from patterns import Pattern, Direction, PatternType
    from datetime import datetime

    dash = GUIDashboard()
    dash.start()

    # Simulate data feed
    def simulate():
        price = 4848.0
        tfs   = ["M1","M5","M15","H1"]
        names = ["Evening Star","Double Top","Hammer","EMA Bullish Stack",
                 "RSI Oversold","MACD Bullish Crossover","Bullish Engulfing",
                 "Support $4835.00","Resistance $4880.00","Volume Spike (2.3σ)"]
        dirs  = [Direction.BEARISH,Direction.BEARISH,Direction.BULLISH,Direction.BULLISH,
                 Direction.BULLISH,Direction.BULLISH,Direction.BULLISH,
                 Direction.BULLISH,Direction.BEARISH,Direction.BEARISH]
        ptypes = [PatternType.CANDLE,PatternType.CHART,PatternType.CANDLE,PatternType.INDICATOR,
                  PatternType.INDICATOR,PatternType.INDICATOR,PatternType.CANDLE,
                  PatternType.SR,PatternType.SR,PatternType.VOLUME]

        while True:
            price += random.uniform(-2, 2)
            tick = {"mid": price, "bid": price-0.3, "ask": price+0.3,
                    "spread": 0.6, "time": datetime.now()}
            account = {"equity":12500, "profit": random.uniform(-50,200),
                       "free_margin":11000, "server":"Demo-US", "leverage":200}

            scan_res = {}
            for tf in tfs:
                patterns = []
                for i in random.sample(range(len(names)), k=random.randint(2,5)):
                    conf = random.uniform(65, 90)
                    d    = dirs[i]
                    sl   = price + (1.5*13 if d==Direction.BEARISH else -1.5*13)
                    tp   = price - (3*13 if d==Direction.BEARISH else -3*13)
                    patterns.append(Pattern(
                        name=names[i], ptype=ptypes[i], direction=d,
                        confidence=conf, timeframe=tf, timestamp=datetime.now(),
                        entry=price, stop_loss=sl, take_profit=tp,
                        notes="Simulated signal for testing"
                    ))
                scan_res[tf] = patterns

            dash.update(tick, scan_res, account)
            time.sleep(2)

    t = threading.Thread(target=simulate, daemon=True)
    t.start()
    time.sleep(999999)
