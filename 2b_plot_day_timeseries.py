#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "matplotlib"]
# ///
"""
All three days on one clock — stimulation above, alignment below.

Every day is laid over the same 04:00-to-04:00 axis, so the days can be read
against each other: where they agree, where one ran late, where one never got
going. Colour is the day (see the legend); the panel is the variable.

Each line carries a shaded area in its own hue, held at low opacity so it reads
as a tinted background rather than a solid block. Where days overlap the tint
compounds — that is time that felt the same way more than once.

Dots are actual check-ins; the line between them is a PCHIP curve — smooth, but
shape-preserving, so it never overshoots the -3..3 scale or invents a peak
between two logged points.

    solid   entries close enough together to trust
    dashed  a gap wider than GAP_H, i.e. interpolation, not observation

Days are drawn in order at decreasing line weight, so a stretch where every day
reads zero shows all three as rims rather than hiding two under the last drawn.

Saved with a transparent canvas, so the plot drops onto any page colour in the
report layout.

    uv run 2b_plot_day_timeseries.py
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from parse_manual_data import (  # noqa: E402
    DAY_START_H,
    SCALE_MAX,
    Entry,
    is_drawable,
    load_days,
)

# === THE DESIGN ============================================================
GAP_H = 2.0  # gaps wider than this are drawn dashed
FILL_ALPHA = 0.11  # the shaded area — a tint, not a fill
GAP_ALPHA = 0.05  # the same area across a gap, faded: nothing was logged here
TICK_H = 4  # a time label every this many hours

# one per day, in date order — categorical slots 1..3
DAY_COLOURS = ["#2a78d6", "#eb6834", "#1baf7a"]  # blue, orange, aqua
DAY_WEIGHTS = [(2.2, 4.0), (1.8, 3.1), (1.4, 2.4)]  # line width, dot size

INK = "#52514e"  # labels
MUTED = "#898781"  # tick text
HAIRLINE = "#e1e0d9"  # grid
BASELINE = "#c3c2b7"  # the zero rule

FIGSIZE = (7.5, 4.6)  # inches, both panels
# ===========================================================================

PER_INTERVAL = 48  # curve resolution between two logged points
OUT = Path(__file__).parent / "renders" / "manual_data" / "days_overlaid"


# --- PCHIP (Fritsch-Carlson) ------------------------------------------------
# Written out rather than pulling in scipy. Monotone-preserving matters here:
# an ordinary cubic spline would overshoot past +-3, inventing feelings that
# are off the scale the data was collected on.


def _slopes(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    h = np.diff(x)
    delta = np.diff(y) / h
    n = len(x)
    d = np.zeros(n)

    for k in range(1, n - 1):
        if delta[k - 1] * delta[k] > 0:
            w1, w2 = 2 * h[k] + h[k - 1], h[k] + 2 * h[k - 1]
            d[k] = (w1 + w2) / (w1 / delta[k - 1] + w2 / delta[k])

    def end(hs, ds) -> float:
        v = ((2 * hs[0] + hs[1]) * ds[0] - hs[0] * ds[1]) / (hs[0] + hs[1])
        if np.sign(v) != np.sign(ds[0]):
            return 0.0
        if np.sign(ds[0]) != np.sign(ds[1]) and abs(v) > abs(3 * ds[0]):
            return 3 * ds[0]
        return float(v)

    if n > 2:
        d[0] = end(h, delta)
        d[-1] = end(h[::-1], delta[::-1])
    else:
        d[0] = d[-1] = delta[0]
    return d


def _interval(x: np.ndarray, y: np.ndarray, d: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """The curve across interval k only, so the logged points stay exact."""
    xi = np.linspace(x[k], x[k + 1], PER_INTERVAL)
    h = x[k + 1] - x[k]
    t = (xi - x[k]) / h
    t2, t3 = t * t, t * t * t
    yi = (
        y[k] * (2 * t3 - 3 * t2 + 1)
        + h * d[k] * (t3 - 2 * t2 + t)
        + y[k + 1] * (-2 * t3 + 3 * t2)
        + h * d[k + 1] * (t3 - t2)
    )
    return xi, yi


def _runs(pieces: list, gaps: np.ndarray) -> list[tuple[list, bool]]:
    """Group neighbouring intervals that are the same kind (observed / gap)."""
    out: list[tuple[list, bool]] = []
    for piece, gap in zip(pieces, gaps):
        if out and out[-1][1] == gap:
            out[-1][0].append(piece)
        else:
            out.append(([piece], bool(gap)))
    return out


def draw_series(ax, hours: list[float], values: list[float], colour: str,
                lw: float, ms: float, label: str | None = None) -> None:
    """One day of one variable: the tinted area, the line, then the check-ins."""
    x, y = np.asarray(hours, float), np.asarray(values, float)
    d = _slopes(x, y) if len(x) > 2 else np.full(2, (y[1] - y[0]) / (x[1] - x[0]))

    pieces = [_interval(x, y, d, k) for k in range(len(x) - 1)]
    gaps = np.diff(x) > GAP_H

    # Fill each run of same-kind intervals in one go, so the tint stays even —
    # per-interval fills would darken at every seam. A run across a gap is
    # faded, matching its dashed line: shape I inferred, not time I logged.
    for run, gap in _runs(pieces, gaps):
        ax.fill_between(
            np.concatenate([xi for xi, _ in run]),
            np.concatenate([yi for _, yi in run]),
            0,
            color=colour, alpha=GAP_ALPHA if gap else FILL_ALPHA, lw=0, zorder=1,
        )

    for (xi, yi), gap in zip(pieces, gaps):
        if gap:  # interpolated, not observed — say so
            ax.plot(xi, yi, color=colour, lw=lw * 0.55, ls=(0, (3, 3)), alpha=0.5, zorder=3)
        else:
            ax.plot(xi, yi, color=colour, lw=lw, solid_capstyle="round", zorder=3,
                    label=label)  # the legend entry rides the first solid piece
            label = None

    ax.plot(x, y, "o", color=colour, ms=ms, zorder=4)


def _clock(ring_h: float) -> str:
    return f"{int((ring_h + DAY_START_H) % 24):02d}:00"


def draw(days: dict[date, list[Entry]]) -> Path:
    drawable = [(d, es) for d, es in sorted(days.items()) if is_drawable(es)]
    if not drawable:
        raise SystemExit("No day has enough check-ins to draw.")

    fig, axes = plt.subplots(2, 1, figsize=FIGSIZE, sharex=True)

    for ax in axes:
        for h in range(0, 25, TICK_H):
            ax.axvline(h, color=HAIRLINE, lw=0.6, zorder=0)
        ax.axhline(0, color=BASELINE, lw=0.8, zorder=2)

    for i, (day, entries) in enumerate(drawable):
        colour = DAY_COLOURS[i % len(DAY_COLOURS)]
        lw, ms = DAY_WEIGHTS[min(i, len(DAY_WEIGHTS) - 1)]
        hours = [e.ring_h for e in entries]  # hours since 04:00

        # only the top panel labels — one legend covers both
        draw_series(axes[0], hours, [e.stim for e in entries], colour, lw, ms, f"{day:%a}")
        draw_series(axes[1], hours, [e.algmt for e in entries], colour, lw, ms)

    for ax, name in zip(axes, ("stimulation", "alignment")):
        ax.set_title(name, loc="left", fontsize=8.5, color=INK, pad=6)
        ax.set_xlim(-0.5, 24.5)
        ax.set_ylim(-SCALE_MAX - 0.5, SCALE_MAX + 0.5)
        ax.set_yticks([-SCALE_MAX, 0, SCALE_MAX], ["−3", "0", "+3"])
        ax.tick_params(length=0, labelsize=7.5, colors=MUTED, pad=4)
        for s in ax.spines.values():
            s.set_visible(False)

    axes[1].set_xticks(range(0, 25, TICK_H), [_clock(h) for h in range(0, 25, TICK_H)])

    axes[0].legend(loc="lower right", bbox_to_anchor=(1.0, 1.0), ncols=len(drawable),
                   frameon=False, fontsize=8.5, labelcolor=INK,
                   handlelength=1.5, handletextpad=0.5, columnspacing=1.4)

    fig.align_ylabels()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT.with_suffix(".png"), dpi=300, transparent=True, bbox_inches="tight")
    fig.savefig(OUT.with_suffix(".svg"), transparent=True, bbox_inches="tight")
    plt.close(fig)
    return OUT.with_suffix(".png")


if __name__ == "__main__":
    all_days = load_days()
    print(f"-> {draw(all_days)}")
    for day, entries in sorted(all_days.items()):
        mark = f"{day:%a}" if is_drawable(entries) else "skipped"
        print(f"   {day:%a %d %b}  {len(entries):>3} check-ins  {mark}")
