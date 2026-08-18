#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "matplotlib"]
# ///
"""
Step 4c — one page of everything the track is made of. Aug 6, 7 and 8.

A listening score, not an analysis. It reads the two files 4a wrote and draws
them on the same 04:00-to-04:00 clock, so that before opening TouchDesigner you
can point at a minute and say what should be coming out of the speakers -- and
after, check that it is.

Nothing is recomputed from the raw logs. The page reads `renders/sound/<day>.csv`
and `<day>_unlocks.csv`, which is exactly what the TD network reads, so the page
cannot quietly disagree with the piece.

Each day gets nine rows.

  THE DAY AS LOGGED -- what 4a wrote
    unlocks      one tick per unlock, above the line, at the instant logged.
                 Ticks under BURST_MIN apart carry a dot: in the track those
                 land close enough to ring over each other.
    locks        below the line, hollow, because these were never logged -- TD
                 infers them from the phone level going out (see 4b).
    laptop         \
    phone           >  solid = the minute is in the CSV
    both            |  tint  = the minute TD adds when it closes gaps (below)
    doomscroll      |
    either device  /   the union; this is the one the drone follows

  THE LEVELS THE SAMPLES RIDE -- 4b's CHOP chain, recomputed here
    drone        Lag, DRONE_RISE_MIN up / DRONE_FALL_MIN down
    static       Filter, edges softened over LAPTOP_EDGE_MIN
    slot machine Lag, DOOM_RISE_MIN up / DOOM_FALL_MIN down

The distance between the two halves is the point of the page. A run of use is
not a run of drone: the drone spends two hours getting to full, so a scattered
day can be at the laptop constantly and never reach the volume one long sitting
gets to. Read the top half for what happened and the bottom for what it sounds
like.

The constants in THE MIX below have to match 4b by hand. 4b only runs inside
TouchDesigner, so there is nothing to import; if they drift, this page is a
drawing of a track that no longer exists. The mismatch is silent -- check them
when you change one.

    uv run 4c_plot_sound_sheet.py
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from parse_laptop_activity import runs  # noqa: E402
from parse_manual_data import DAY_START_H, DAYS  # noqa: E402

# === THE MIX ===============================================================
# Must match 4b_touchdesigner_build.py. Nothing enforces it -- 4b imports `td`
# and only runs inside TouchDesigner, so these are copied, not shared.

TRACK_S = 60.0  # a whole day, this long
BREAK_MIN = 3  # a gap shorter than this is not a break
DRONE_RISE_MIN = 120  # minutes of unbroken use for the drone to reach full
DRONE_FALL_MIN = 15  # ...and how quickly it lets go once I stop
DOOM_RISE_MIN = 30
DOOM_FALL_MIN = 5
LAPTOP_EDGE_MIN = 2  # soften the static's edges over this

# === THE DESIGN ============================================================

BURST_MIN = 2.0  # unlocks closer than this get a dot -- they will overlap
TICK_H = 2  # a clock label every this many hours

# Three hues, checked for colour-blind separation as a set. `any use` and `both`
# are deliberately not a fourth and fifth: `any use` is the union of the other
# two rather than a peer, so it takes neutral ink, and `both` is the overlap, so
# it takes the two hues at once as a hatch. Adding hues for derived rows is what
# makes a legend stop meaning anything.
LAPTOP = "#2a78d6"  # blue
PHONE = "#eb6834"  # orange
DOOM = "#b5379a"  # magenta
USE = "#52514e"  # ink

INK = "#52514e"
MUTED = "#898781"
FAINT = "#b4b2ab"
HAIRLINE = "#e1e0d9"
BASELINE = "#c3c2b7"

GATE_ALPHA = 0.28  # the tint: minutes the gate adds, not minutes logged
ENV_ALPHA = 0.20  # under the envelope curves
ENV_CEILING = 0.70  # full level reaches this much of its row; the rest is label

UNIT_IN = 0.34  # inches per row unit -- the page grows from here
FIG_W = 13.0
GUTTER_IN = 2.62  # the row names, and what the sound rows are in the mix
HEADER_IN = 1.70  # title, the sentence under it, the key
FOOTER_IN = 0.62  # the last day's two clocks
BETWEEN = 0.34  # air between days, as a fraction of one day's height
TRACK_DROP = 0.10  # the track's clock, this far under the day's, in row heights
NOTE_X = -0.092  # the notes column, in axes widths left of the plot
AXIS_X = -0.032  # ...and the two axis names, clear of the 04:00 tick
# ===========================================================================

MINUTES = 1440
SOUND = Path(__file__).parent / "renders" / "sound"
OUT = SOUND / "sound_sheet"

# name, the note in the second label column, kind, height in row units
ROWS = [
    ("unlocks", "", "events", 1.15),
    ("laptop", "", "state", 0.52),
    ("phone", "", "state", 0.52),
    ("both", "", "state", 0.52),
    ("doomscroll", "", "state", 0.52),
    ("either device", "", "state", 0.52),
    ("drone", f"rumble  ·  {DRONE_RISE_MIN} min up, {DRONE_FALL_MIN} down", "env", 1.25),
    ("static", f"buzz  ·  edges softened over {LAPTOP_EDGE_MIN} min", "env", 1.25),
    ("slot machine", f"jackpot  ·  {DOOM_RISE_MIN} min up, {DOOM_FALL_MIN} down", "env", 1.25),
]
SECTION_GAP = 0.42  # extra air between the logged half and the heard half
ROW_GAP = 0.16


# === READING WHAT 4a WROTE =================================================


def load_day(day: date) -> dict[str, np.ndarray] | None:
    """`<day>.csv` -> the four 0/1 columns as boolean minute grids."""
    path = SOUND / f"{day:%Y-%m-%d}.csv"
    if not path.exists():
        return None
    with path.open() as f:
        rows = list(csv.DictReader(f))
    if len(rows) != MINUTES:
        print(f"   ! {path.name} has {len(rows)} rows, want {MINUTES}")
    return {
        c: np.array([r[c] == "1" for r in rows], bool)
        for c in ("laptop", "phone", "doom", "use")
    }


def load_unlocks(day: date) -> tuple[np.ndarray, np.ndarray]:
    """`<day>_unlocks.csv` -> minutes since 04:00, and the gap before each.

    Kept as floats. These are instants, and the whole reason 4a keeps them off
    the minute grid is that rounding them evens out the spacing.
    """
    path = SOUND / f"{day:%Y-%m-%d}_unlocks.csv"
    if not path.exists():
        return np.array([]), np.array([])
    mins, gaps = [], []
    for r in csv.DictReader(path.open()):
        try:
            mins.append(float(r["sec"]) / 60)
        except (KeyError, TypeError, ValueError):
            continue
        gaps.append(float(r["gap"]) / 60 if r.get("gap") else np.inf)
    return np.array(mins), np.array(gaps)


# === 4b's CHOP CHAIN, IN NUMPY =============================================


def close_gaps(mask: np.ndarray) -> np.ndarray:
    """Gaussian of width BREAK_MIN, then off-when-zero -- 4b's first two nodes.

    Thresholding a blur above zero is a dilation by half the width, so this
    fills every gap under BREAK_MIN and runs each stretch a minute long at
    either end. 4b says the same in its docstring; this is that, arithmetic.
    """
    r = BREAK_MIN // 2
    out = mask.copy()
    for shift in range(1, r + 1):
        out[shift:] |= mask[:-shift]
        out[:-shift] |= mask[shift:]
    return out


def slew(mask: np.ndarray, rise_min: float, fall_min: float) -> np.ndarray:
    """A Lag CHOP: the level walks toward the gate, no faster than 1/rise.

    One sample is one minute of the day, so `rise_min` minutes of unbroken use
    is exactly what it takes to get from silence to full.
    """
    out = np.empty(mask.size)
    v, up, down = 0.0, 1 / rise_min, 1 / fall_min
    for i, target in enumerate(mask):
        v = min(float(target), v + up) if target > v else max(float(target), v - down)
        out[i] = v
    return out


def soften(mask: np.ndarray, width_min: float) -> np.ndarray:
    """A Filter CHOP set to gaussian: the edges stop clicking on and off."""
    r = max(int(round(width_min)), 1)
    x = np.arange(-r, r + 1)
    k = np.exp(-0.5 * (x / (width_min / 2)) ** 2)
    return np.convolve(mask.astype(float), k / k.sum(), mode="same")


# === DRAWING ===============================================================


def bars(mask: np.ndarray) -> list[tuple[int, int]]:
    """A minute grid -> broken_barh's (start, width) pairs."""
    return [(a, b - a) for a, b in runs(mask)]


def row_positions() -> tuple[dict[str, float], dict[str, float], float]:
    """Stack the rows from the top down; return each row's floor and height."""
    total = sum(h for *_, h in ROWS) + ROW_GAP * (len(ROWS) - 1) + SECTION_GAP
    base, height, y = {}, {}, total
    for name, _, kind, h in ROWS:
        if kind == "env" and name == "drone":
            y -= SECTION_GAP
        y -= h
        base[name], height[name] = y, h
        y -= ROW_GAP
    return base, height, total


def draw_state(ax, y: float, h: float, logged: np.ndarray, colour: str, **kw) -> None:
    """One state row: the gate as a tint, the logged minutes solid inside it.

    Both are drawn because they are different claims. The tint is TD's -- a
    2-minute break isn't a break -- and the solid is the log's.
    """
    ax.broken_barh(bars(close_gaps(logged)), (y, h), facecolors=colour,
                   alpha=GATE_ALPHA, lw=0, zorder=2)
    ax.broken_barh(bars(logged), (y + h * 0.16, h * 0.68), facecolors=colour,
                   lw=0, zorder=3, **kw)


def draw_env(ax, y: float, h: float, env: np.ndarray, colour: str,
             label_at: str | None) -> None:
    """One level row: 0 at the floor, full at ENV_CEILING.

    Short of the row's top on purpose. A level that saturates would otherwise
    put its label in the row above, and these three plateau for hours.
    """
    x, top = np.arange(MINUTES), h * ENV_CEILING
    ax.fill_between(x, y, y + env * top, color=colour, alpha=ENV_ALPHA, lw=0, zorder=2)
    ax.plot(x, y + env * top, color=colour, lw=1.4, zorder=3, solid_capstyle="round")

    peak = int(np.argmax(env))
    if label_at is None or env[peak] <= 0.05:  # a level that never gets going
        return
    ax.plot([peak], [y + env[peak] * top], "o", color=colour, ms=3.5, zorder=4)
    late = peak > MINUTES * 0.86  # near the right edge, label back into the day
    # argmax is the *first* sample at the maximum, so a level that saturates gets
    # the moment it arrived rather than an arbitrary point along the plateau.
    # It sits in the clear air ENV_CEILING leaves above the curve, not on the
    # fill: these levels plateau for hours, and grey on the tint is unreadable
    # exactly where the label matters most.
    ax.annotate(
        f"full by {label_at}" if env[peak] > 0.995 else f"{env[peak]:.0%} at {label_at}",
        (peak, y + env[peak] * top), xytext=(-6 if late else 6, 3),
        textcoords="offset points", fontsize=6.8, color=INK,
        va="bottom", ha="right" if late else "left", zorder=5, annotation_clip=False,
    )


def draw_unlocks(ax, y: float, h: float, mins: np.ndarray, gaps: np.ndarray) -> None:
    """Unlocks up from the rule, inferred locks down from it, bursts dotted."""
    mid = y + h * 0.42
    ax.axhline(mid, color=BASELINE, lw=0.7, zorder=1)
    ax.vlines(mins, mid, mid + h * 0.44, color=PHONE, lw=1.1, zorder=3)

    burst = mins[gaps < BURST_MIN]
    if burst.size:
        ax.plot(burst, np.full(burst.size, mid + h * 0.56), "o", color=PHONE,
                ms=2.6, zorder=4)


def draw_locks(ax, y: float, h: float, phone: np.ndarray) -> None:
    """Where TD will fire the lock: the gated phone level going out."""
    mid = y + h * 0.42
    ends = [b for _, b in runs(close_gaps(phone))]
    ax.vlines(ends, mid - h * 0.30, mid, color=FAINT, lw=1.0, zorder=2)


def clock(minute: float) -> str:
    return f"{int((minute / 60 + DAY_START_H) % 24):02d}:00"


def two_clocks(ax) -> None:
    """Both readings of the x axis: the day's clock, and the track's.

    The same axis twice over, because the two questions the page gets asked are
    "when did this happen" and "when do I hear it", and the answers are in
    different units. Every day carries both -- one shared pair at the foot of
    the page would be three panels away from the row being read.
    """
    track = ax.secondary_xaxis(
        -TRACK_DROP,
        functions=(lambda m: m / MINUTES * TRACK_S, lambda s: s / TRACK_S * MINUTES),
    )
    track.set_xticks(np.arange(0, TRACK_S + 1, 10))
    track.tick_params(length=0, labelsize=7.2, colors=FAINT, pad=3)
    for s in track.spines.values():
        s.set_visible(False)

    # Named in the gutter rather than under the numbers, so the two rows sit
    # directly under each other and the units read down the left like the rows do.
    for y, text, colour in ((0.0, "time of day", MUTED), (-TRACK_DROP, "seconds into track", FAINT)):
        ax.annotate(text, (AXIS_X, y), xycoords="axes fraction", xytext=(0, -5),
                    textcoords="offset points", ha="right", va="top",
                    fontsize=7.0, color=colour, annotation_clip=False)


def draw_day(ax, day: date, cols: dict[str, np.ndarray], mins: np.ndarray,
             gaps: np.ndarray, base: dict, height: dict, total: float) -> None:
    both = cols["laptop"] & cols["phone"]

    for h in range(0, 25, TICK_H):  # the clock, behind everything
        ax.axvline(h * 60, color=HAIRLINE, lw=0.7, zorder=0)

    draw_unlocks(ax, base["unlocks"], height["unlocks"], mins, gaps)
    draw_locks(ax, base["unlocks"], height["unlocks"], cols["phone"])

    for name, mask, colour, kw in (
        ("laptop", cols["laptop"], LAPTOP, {}),
        ("phone", cols["phone"], PHONE, {}),
        ("both", both, LAPTOP, {"hatch": "////", "edgecolor": PHONE}),
        ("doomscroll", cols["doom"], DOOM, {}),
        ("either device", cols["use"], USE, {}),
    ):
        draw_state(ax, base[name], height[name], mask, colour, **kw)

    # Only the two Lag layers get a peak label. Static is a gate with its edges
    # softened -- it is full within two minutes of the laptop waking, every time,
    # so naming the moment it gets there says nothing the row doesn't.
    gated = {k: close_gaps(v) for k, v in cols.items()}
    for name, env, colour, label in (
        ("drone", slew(gated["use"], DRONE_RISE_MIN, DRONE_FALL_MIN), USE, True),
        ("static", soften(gated["laptop"].astype(float), LAPTOP_EDGE_MIN), LAPTOP, False),
        ("slot machine", slew(gated["doom"], DOOM_RISE_MIN, DOOM_FALL_MIN), DOOM, True),
    ):
        at = clock(int(np.argmax(env))) if label else None
        draw_env(ax, base[name], height[name], env, colour, at)

    # Left labels in two right-aligned columns: the row's name hard against the
    # plot so it stays next to its bar, and what it is in the mix further out.
    t = ax.get_yaxis_transform()
    for name, note, _, h in ROWS:
        y = base[name] + h / 2
        ax.text(-0.008, y, name, transform=t, ha="right", va="center",
                fontsize=8.6, color=INK)
        ax.text(NOTE_X, y, note, transform=t, ha="right", va="center",
                fontsize=6.9, color=MUTED)

    ax.set_title(f"{day:%A %-d %B}", loc="left", fontsize=12.5, color=INK, pad=10)

    ax.set_xlim(0, MINUTES)
    ax.set_ylim(-0.1, total + 0.1)
    ax.set_yticks([])
    ticks = range(0, MINUTES + 1, TICK_H * 60)
    ax.set_xticks(list(ticks), [clock(m) for m in ticks])
    # sharex hides all but the last day's clock; every day gets its own, because
    # the panels are too far apart to read one against an axis three days away.
    ax.tick_params(length=0, labelsize=7.6, colors=MUTED, pad=5, labelbottom=True)
    for s in ax.spines.values():
        s.set_visible(False)
    two_clocks(ax)


def key(fig, y: float) -> None:
    """One key for the page: the hues, then the conventions that carry meaning."""
    handles = [
        Patch(facecolor=LAPTOP, lw=0, label="laptop"),
        Patch(facecolor=PHONE, lw=0, label="phone"),
        Patch(facecolor=LAPTOP, edgecolor=PHONE, hatch="////", lw=0, label="both"),
        Patch(facecolor=DOOM, lw=0, label="doomscroll"),
        Patch(facecolor=USE, lw=0, label="either device"),
        Patch(facecolor=LAPTOP, alpha=GATE_ALPHA, lw=0,
              label=f"tint: the gap TD closes (under {BREAK_MIN} min)"),
        Line2D([], [], color=PHONE, lw=1.1, label="unlock, as logged"),
        Line2D([], [], color=FAINT, lw=1.0, label="lock, inferred"),
    ]
    fig.legend(
        handles=handles, loc="upper left", bbox_to_anchor=(0.008, y), ncols=8,
        frameon=False, fontsize=8.2, labelcolor=INK, handlelength=1.5,
        handleheight=0.9, handletextpad=0.6, columnspacing=2.0,
    )


def draw(days: list[tuple[date, dict, np.ndarray, np.ndarray]]) -> Path:
    """The whole page. Everything is sized in inches, then converted, so adding
    a day or a row moves the panels and leaves the header and gutter alone."""
    base, height, total = row_positions()
    n = len(days)
    panel_in = total * UNIT_IN
    stack_in = panel_in * (n + (n - 1) * BETWEEN)  # panels plus the air between
    fig_h = HEADER_IN + stack_in + FOOTER_IN

    fig = plt.figure(figsize=(FIG_W, fig_h))
    axes = fig.subplots(n, 1, sharex=True)
    axes = np.atleast_1d(axes)

    for ax, (day, cols, mins, gaps) in zip(axes, days):
        draw_day(ax, day, cols, mins, gaps, base, height, total)

    def down(inches: float) -> float:
        """Inches from the top of the page, as a figure fraction."""
        return 1 - inches / fig_h

    fig.text(0.008, down(0.44), "What the day sounds like", ha="left", va="baseline",
             fontsize=18, color=INK)
    fig.text(
        0.008, down(0.76),
        f"Every row is something the ear should be able to find. 24 hours from 04:00 "
        f"plays as {TRACK_S:g} seconds, so one minute here is "
        f"{TRACK_S / MINUTES * 1000:.0f} ms of track and one hour is "
        f"{TRACK_S / 24:.1f} s.",
        ha="left", va="baseline", fontsize=8.8, color=MUTED,
    )
    key(fig, down(1.02))

    fig.subplots_adjust(
        left=GUTTER_IN / FIG_W, right=0.985,
        top=down(HEADER_IN), bottom=FOOTER_IN / fig_h, hspace=BETWEEN,
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT.with_suffix(".png"), dpi=220, transparent=True)
    fig.savefig(OUT.with_suffix(".svg"), transparent=True)
    plt.close(fig)
    return OUT.with_suffix(".png")


def main() -> None:
    loaded = []
    for day in DAYS:
        cols = load_day(day)
        if cols is None:
            print(f"   ! no {day:%Y-%m-%d}.csv -- run 4a_compose_sound.py first")
            continue
        mins, gaps = load_unlocks(day)
        loaded.append((day, cols, mins, gaps))

    if not loaded:
        raise SystemExit(f"nothing in {SOUND} to draw. Run 4a_compose_sound.py.")

    print("day             use   drone peak   doom peak   unlocks  bursts")
    for day, cols, mins, gaps in loaded:
        gated = {k: close_gaps(v) for k, v in cols.items()}
        drone = slew(gated["use"], DRONE_RISE_MIN, DRONE_FALL_MIN)
        doom = slew(gated["doom"], DOOM_RISE_MIN, DOOM_FALL_MIN)
        print(
            f"{day:%a %d %b}  {cols['use'].sum() / 60:5.2f}h  "
            f"{drone.max():6.0%} {clock(int(np.argmax(drone)))}  "
            f"{doom.max():6.0%} {clock(int(np.argmax(doom)))}  "
            f"{mins.size:8d}  {int((gaps < BURST_MIN).sum()):6d}"
        )
    print(f"  -> {draw(loaded)}")


if __name__ == "__main__":
    main()
