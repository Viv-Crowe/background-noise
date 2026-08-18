#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "matplotlib"]
# ///
"""
App switching rate per minute, with doomscroll blocks shaded.

One panel per day, and a day runs 04:00 -> 04:00 like everywhere else in this
project, so a late night stays with the day it belongs to. The line is app
changes per minute (rolling mean over SMOOTH_MIN) -- see is_switch for why a
new window title is not a switch. Shaded bands are minutes spent in a feed app
-- these are exact, not thresholded, so the blocks show real start and end
times.

Switching rate is the "chaos" channel the encoding spec wanted, measured
directly instead of via screenshot compression.

    uv run 2d_plot_switch_rate.py
    uv run 2d_plot_switch_rate.py --days 2026-08-06 2026-08-07 2026-08-08
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from parse_laptop_activity import (  # noqa: E402
    MinuteGrid,
    load_events,
    minute_grids,
    runs,
)
from parse_manual_data import DAY_START_H, DAYS  # noqa: E402

# --- tune ------------------------------------------------------------------
SMOOTH_MIN = 9  # rolling window, minutes
MIN_BLOCK_MIN = 3  # don't shade doom blocks shorter than this
TICK_H = 2  # a time label every this many hours
OUT = Path(__file__).parent / "renders" / "switch_rate.png"

FG = "#111111"
DOOM_FILL = "#e8743b"
SCREEN_FILL = "#f2f2f2"
# ---------------------------------------------------------------------------

START_MIN = int(DAY_START_H * 60)  # 04:00, where the day is cut


def rolling(y: np.ndarray, win: int) -> np.ndarray:
    if win <= 1:
        return y
    k = np.ones(win) / win
    return np.convolve(np.pad(y, win // 2, mode="edge"), k, mode="same")[win // 2: win // 2 + len(y)]


def day_ring(grids: dict[date, MinuteGrid], day: date) -> MinuteGrid:
    """The two calendar grids a 04:00 day spans, stitched into one.

    minute_grids keys by calendar date so slot 0 means midnight; here slot 0
    means 04:00 and slot 1439 means 03:59 the next morning. Same cut as
    compose_sound makes.
    """
    blank = MinuteGrid(day=day)
    today = grids.get(day, blank)
    tomorrow = grids.get(day + timedelta(days=1), blank)
    return MinuteGrid(
        day=day,
        **{
            name: np.concatenate([getattr(today, name)[START_MIN:], getattr(tomorrow, name)[:START_MIN]])
            for name in ("switches", "doom", "screen")
        },
    )


def _clock(ring_h: int) -> str:
    """A tick position (hours since 04:00) as a clock hour."""
    return f"{int((ring_h + DAY_START_H) % 24):02d}"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--days", nargs="*", default=[d.isoformat() for d in DAYS])
    p.add_argument("--smooth", type=int, default=SMOOTH_MIN)
    args = p.parse_args()

    grids = minute_grids(load_events())
    wanted = [date.fromisoformat(d) for d in args.days]
    rings = [(d, day_ring(grids, d)) for d in wanted]
    days = [(d, g) for d, g in rings if g.screen.any()]
    if not days:
        raise SystemExit(f"none of {args.days} in the export ({min(grids)}..{max(grids)})")

    x = np.arange(1440) / 60.0  # hours since 04:00
    fig, axes = plt.subplots(len(days), 1, figsize=(13, 2.5 * len(days)), sharex=True, squeeze=False)
    axes = axes[:, 0]

    peak = max(rolling(g.switches, args.smooth).max() for _, g in days)

    for ax, (d, g) in zip(axes, days):
        rate = rolling(g.switches, args.smooth)

        for a, b in runs(g.screen):  # screen-on background
            ax.axvspan(a / 60, b / 60, color=SCREEN_FILL, lw=0, zorder=0)

        blocks = [(a, b) for a, b in runs(g.doom) if b - a >= MIN_BLOCK_MIN]
        for a, b in blocks:
            ax.axvspan(a / 60, b / 60, color=DOOM_FILL, alpha=0.30, lw=0, zorder=1)

        ax.plot(x, rate, color=FG, lw=1.1, zorder=3)
        ax.fill_between(x, 0, rate, color=FG, alpha=0.10, zorder=2)

        doom_h = g.doom.sum() / 60
        ax.set_ylabel(f"{d:%a}", fontsize=10, rotation=0, ha="right", va="center", labelpad=12)
        ax.text(0.996, 0.90,
                f"{g.total_switches} switches · {g.screen_h:.1f} h screen · {doom_h:.1f} h doom",
                transform=ax.transAxes, ha="right", va="top", fontsize=8, color="#777")

        ax.set_ylim(0, peak * 1.28)
        ax.set_xlim(0, 24)
        ax.grid(axis="x", color="#e8e8e8", lw=0.8, zorder=0)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.tick_params(labelsize=8)

    axes[-1].set_xticks(range(0, 25, TICK_H))
    axes[-1].set_xticklabels([_clock(h) for h in range(0, 25, TICK_H)])
    axes[-1].set_xlabel(f"hour of day", fontsize=10)

    # fig.suptitle("App switching rate — doomscroll blocks shaded", fontsize=13, y=0.985)
    fig.text(0.5, 0.945,
             f"app switches/min, {args.smooth}-min rolling mean · grey = screen on · "
             f"orange = Instagram / Facebook / Reddit",
             ha="center", fontsize=8.5, color="#666")
    fig.tight_layout(rect=(0, 0, 1, 0.93))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=200, transparent=True)
    fig.savefig(OUT.with_suffix(".svg"), transparent=True)
    print(f"{len(days)} days -> {OUT}")


if __name__ == "__main__":
    main()
