#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "matplotlib"]
# ///
"""
What the processing does to the day — the square wave in, the envelope out.

One panel per looping layer. In each, the logged day sits as a square wave in
its own band along the top, and the envelope that actually drives the sound is
the curve below it. They are kept apart on purpose: drawn over each other, on
the same baseline and in the same colour, a 0/1 signal and a 0..1 curve read as
one shape and the whole comparison is lost.

Then a detail panel over a few hours, where the two parameters are visible
rather than merely stated -- the gap being closed, and the time the climb takes.

    raw        1 when the device was in use that minute, 0 when it wasn't
    closed     after close_gaps: a break under BREAK_MIN minutes is filled,
               because it wasn't really a break
    envelope   after lag: climbs while a stretch runs, releases once it ends

Everything is imported from 4a_compose_sound rather than restated, so this can
only draw what the pipeline actually does. Change a rise time there and this
redraws to match; there is no second copy of the numbers to drift.

    uv run 5b_doc_envelope_stages.py
"""

from __future__ import annotations

import csv
import importlib.util
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

# 4a starts with a digit, so it can't be imported by name.
_spec = importlib.util.spec_from_file_location(
    "compose_sound", Path(__file__).parent / "4a_compose_sound.py"
)
compose = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(compose)

# === THE DESIGN ============================================================

DAY = "2026-08-08"
ZOOM_H = 3.0  # hours in the detail panel
ZOOM_LAYER = "laptop"  # which layer the detail panel dissects

# one per layer, in ENVELOPES order
COLOURS = ["#2a78d6", "#7a5cd6", "#1baf7a", "#eb6834"]  # blue, violet, aqua, orange

# The raw square wave lives in a band above the envelope rather than behind it.
STRIP_LO, STRIP_HI = 1.16, 1.44
HEAD = 1.60  # top of a layer panel, leaving the strip clear of the frame
ENV_ALPHA = 0.22

INK = "#52514e"  # labels, and the raw signal
MUTED = "#898781"  # tick text
HAIRLINE = "#e1e0d9"  # grid
BASELINE = "#c3c2b7"  # the zero rule

FIGSIZE = (7.6, 11.2)
TICK_H = 4  # a time label every this many hours
# ===========================================================================

MINUTES = compose.MINUTES
START_H = compose.DAY_START_H
SOUND = Path(__file__).parent / "renders" / "sound"
OUT = Path(__file__).parent / "renders" / "diagrams" / "envelope_stages"


def load_day(day: str) -> dict[str, np.ndarray]:
    rows = list(csv.DictReader((SOUND / f"{day}.csv").open()))
    if not rows:
        raise SystemExit(f"{day}.csv is empty -- run 4a_compose_sound.py first")
    return {k: np.array([int(r[k]) for r in rows], bool) for k in rows[0]}


def clock(minute: float) -> str:
    total = int(START_H * 60 + minute) % MINUTES
    return f"{total // 60:02d}:{total % 60:02d}"


def pick_zoom(closed: np.ndarray, raw: np.ndarray) -> tuple[int, int]:
    """A window containing a gap that close_gaps actually filled.

    A parameter is only legible where it did something, so find where the two
    signals disagree and put that near the left of the window.
    """
    filled = np.where(closed & ~raw)[0]
    width = int(ZOOM_H * 60)
    centre = int(filled[0]) if len(filled) else int(np.argmax(raw))
    start = max(0, min(centre - width // 4, MINUTES - width))
    return start, start + width


def square(ax, values, colour, fill_alpha, lw=0.9):
    """A 0/1 channel as a square wave, lifted into the strip above the curve."""
    x = np.arange(len(values) + 1)
    y = np.concatenate([values.astype(float), [values[-1]]])
    y = STRIP_LO + y * (STRIP_HI - STRIP_LO)
    if fill_alpha:
        ax.fill_between(x, STRIP_LO, y, step="post", color=colour, alpha=fill_alpha, lw=0)
    ax.step(x, y, where="post", color=colour, lw=lw)


def frame(ax, lo, hi, every_h, top=HEAD):
    ticks = [t for t in range(int(lo), int(hi) + 1) if t % (every_h * 60) == 0]
    if len(ticks) < 2:
        ticks = list(np.linspace(lo, hi, 5).astype(int))
    ax.set_xticks(ticks)
    ax.set_xticklabels([clock(t) for t in ticks], color=MUTED, fontsize=7.5)
    ax.set_xlim(lo, hi)
    ax.set_ylim(-0.07, top)
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["0", "1"], color=MUTED, fontsize=7.5)
    ax.grid(axis="x", color=HAIRLINE, lw=0.6)
    ax.set_axisbelow(True)
    ax.axhline(0, color=BASELINE, lw=0.8)
    ax.axhline(STRIP_LO, color=BASELINE, lw=0.6)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(BASELINE)
    ax.tick_params(length=0)


def side_label(ax, y, text, colour):
    """Names the band, so `raw` and `envelope` never have to be guessed at."""
    ax.text(
        -0.012, y, text, transform=ax.get_yaxis_transform(),
        ha="right", va="center", color=colour, fontsize=7, style="italic",
    )


def main() -> None:
    day = load_day(DAY)
    layers = list(compose.ENVELOPES)
    x = np.arange(MINUTES)

    # The detail panel carries the annotations, so it gets the extra height.
    fig, axes = plt.subplots(
        len(layers) + 1, 1, figsize=FIGSIZE,
        gridspec_kw={"height_ratios": [1] * len(layers) + [1.75]},
    )

    for i, (name, (column, rise, fall)) in enumerate(compose.ENVELOPES.items()):
        ax, colour = axes[i], COLOURS[i % len(COLOURS)]
        raw = day[column]
        env = compose.lag(
            compose.close_gaps(raw, compose.BREAK_MIN).astype(float), rise, fall
        )

        square(ax, raw, INK, 0.10)
        ax.fill_between(x, 0, env, color=colour, alpha=ENV_ALPHA, lw=0)
        ax.plot(x, env, color=colour, lw=1.6)

        frame(ax, 0, MINUTES, TICK_H)
        side_label(ax, (STRIP_LO + STRIP_HI) / 2, f"{column}\nlogged", MUTED)
        side_label(ax, 0.5, "level", colour)

        ax.set_title(
            f"{name}   ←  {column}      rise {rise} min  ·  fall {fall} min",
            loc="left", color=INK, fontsize=9.5, pad=7,
        )
        ax.set_title(
            f"on {raw.mean() * 100:.1f}% of the day   →   peak {env.max():.2f}",
            loc="right", color=MUTED, fontsize=7.5, pad=8,
        )

    # --- the detail, where the parameters are visible ----------------------
    name = ZOOM_LAYER
    column, rise, fall = compose.ENVELOPES[name]
    colour = COLOURS[layers.index(name) % len(COLOURS)]
    raw = day[column]
    closed = compose.close_gaps(raw, compose.BREAK_MIN)
    env = compose.lag(closed.astype(float), rise, fall)

    lo, hi = pick_zoom(closed, raw)
    ax = axes[-1]
    top = 2.45  # headroom, so no annotation has to sit on the data

    square(ax, closed, colour, 0.22, lw=1.2)
    square(ax, raw, INK, 0.0, lw=1.2)
    ax.fill_between(x, 0, env, color=colour, alpha=ENV_ALPHA, lw=0)
    ax.plot(x, env, color=colour, lw=1.9)

    frame(ax, lo, hi, 1, top=top)
    side_label(ax, (STRIP_LO + STRIP_HI) / 2, f"{column}\nlogged", MUTED)
    side_label(ax, 0.5, "level", colour)

    # The gap close_gaps filled: the only place raw and closed disagree.
    filled = np.where(closed & ~raw)[0]
    inside = filled[(filled >= lo) & (filled < hi)]
    if len(inside):
        a, b = int(inside[0]), int(inside[-1]) + 1
        ax.axvspan(a, b, color=colour, alpha=0.10, lw=0)
        ax.annotate(
            f"{b - a} min gap filled — BREAK_MIN = {compose.BREAK_MIN}",
            xy=((a + b) / 2, STRIP_HI), xytext=(a - 26, top - 0.12),
            ha="right", va="top", color=INK, fontsize=7.5,
            arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8, shrinkB=2),
        )

    # The rise time constant: one `rise` after a stretch starts, the envelope
    # is 63% of the way up. That is what the number means.
    starts = [s for s, _ in compose.runs(closed) if lo + 12 <= s < hi - rise - 12]
    if starts:
        s = max(starts, key=lambda t: env[min(t + rise, MINUTES - 1)])
        ax.plot([s, s + rise], [0.632, 0.632], color=INK, lw=0.8, ls=(0, (2, 2)))
        ax.plot([s + rise, s + rise], [0, 0.632], color=INK, lw=0.8, ls=(0, (2, 2)))
        ax.plot([s + rise], [0.632], "o", ms=3.5, color=INK, zorder=5)
        ax.annotate(
            f"rise = {rise} min\n→ 63% of the way up",
            xy=(s + rise, 0.632), xytext=(s + rise + 16, 1.62),
            ha="left", va="center", color=INK, fontsize=7.5, linespacing=1.5,
            arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8, shrinkB=3),
        )
        ax.annotate(
            f"fall = {fall} min",
            xy=(min(s + rise + 40, hi - 4), env[min(s + rise + 40, MINUTES - 1)]),
            xytext=(min(s + rise + 46, hi - 4), 0.42),
            ha="left", va="center", color=MUTED, fontsize=7.5,
            arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8, shrinkB=3),
        )

    ax.set_title(
        f"detail — {name} following {column}",
        loc="left", color=INK, fontsize=9.5, pad=7,
    )
    ax.set_title(f"{clock(lo)} – {clock(hi)}", loc="right", color=MUTED, fontsize=7.5, pad=8)

    fig.legend(
        handles=[
            Line2D([], [], color=INK, lw=1.2, label="raw — what was logged"),
            Patch(facecolor=colour, alpha=0.30, edgecolor=colour,
                  label=f"after close_gaps ({compose.BREAK_MIN} min)"),
            Line2D([], [], color=colour, lw=1.9, label="envelope — what drives the sound"),
        ],
        loc="lower center", bbox_to_anchor=(0.5, 0.004), ncol=3, frameon=False,
        fontsize=8, labelcolor=INK, handlelength=1.8, columnspacing=2.2,
    )

    fig.suptitle(
        f"From logged minutes to level — {DAY}",
        x=0.008, ha="left", color=INK, fontsize=11.5, y=0.996,
    )
    fig.tight_layout(rect=(0.045, 0.035, 1, 0.972))
    fig.subplots_adjust(hspace=0.78)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT.with_suffix(".png"), dpi=220, transparent=True)
    fig.savefig(OUT.with_suffix(".svg"), transparent=True)
    print(f"-> {OUT.with_suffix('.png')}")
    print(f"-> {OUT.with_suffix('.svg')}")
    for name, (column, rise, fall) in compose.ENVELOPES.items():
        raw = day[column]
        env = compose.lag(
            compose.close_gaps(raw, compose.BREAK_MIN).astype(float), rise, fall
        )
        print(
            f"   {name:8s} <- {column:7s} rise {rise:3d} fall {fall:2d}  "
            f"raw {raw.mean() * 100:5.1f}%  peak {env.max():.2f}"
        )


if __name__ == "__main__":
    main()
