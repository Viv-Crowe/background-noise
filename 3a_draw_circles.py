#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "matplotlib"]
# ///
"""
Step 3 of 3 — one circle per day.

A day is a loop. It starts at 04:00 at the top and runs clockwise all the way
round. The wire's distance from centre at each point is:

    radius = radius + offset + amplitude x sin(lobes x angle)

  * the sine runs at a FIXED rate -- `lobes` periods per day. It never speeds
    up or slows down; the data only morphs its height and its distance out.
  * amplitude  is how tall each wave is.  A steady base height right through
               the waking day, swelling with how stimulated I was.
  * offset     is how far the whole wave sits out from the base circle
               <- how the time felt.  Never negative, so the wire only pushes
               outward.

Waking and sleeping come from the first and last check-in of the day (see
parse_manual_data). Asleep, both channels go to zero and the wire is a plain
circle; awake, it waves the whole time, swelling and wandering with the data.

Everything you can change is a Design -- see THE DESIGNS block below. Each one
is a named set of dials. The designs in VARIANTS get drawn as a bare line, one
SVG per day; the ones in DRAWN have been exported already and are left alone:

    renders/lines/<design>_<date>.svg    just the wire, at true size
    renders/template_<date>.svg          the chosen design, to print and bend
    renders/day_circles.png/.svg         the labelled sheet, chosen design only

The sheet prints its settings on the image, so a render always says how it was
made. The line SVGs carry nothing but the line -- the name is in the filename.

    uv run 3a_draw_circles.py
"""

from __future__ import annotations

from dataclasses import dataclass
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
    wake_sleep,
)


@dataclass(frozen=True)
class Design:
    """One set of dials. Millimetres, at 1:1.

    Keep `widest_mm` under 297 and the template prints on A3 at true size --
    the run warns if a design overflows.
    """

    name: str
    radius_mm: float = 90.0  # the base circle
    amp_base_mm: float = 2.5  # the steady wave, present all day, flat asleep
    amp_mm: float = 14.0  # extra wave height on top, at |stimulation| = 3
    offset_mm: float = 32.0  # furthest push outward, at alignment = -3 (draining)
    lobes: int = 18  # sine periods per day (whole, so the ring closes)
    smooth_min: float = 20.0  # soften the envelopes over this many minutes
    fade_h: float = 1.0  # hours to ease in and out of sleep

    @property
    def reach_mm(self) -> float:
        """Furthest the wire can get from the centre."""
        return self.radius_mm + self.offset_mm + self.amp_base_mm + self.amp_mm

    @property
    def widest_mm(self) -> float:
        return 2 * self.reach_mm


# === THE DESIGNS ===========================================================
# CHOSEN is the design in hand -- the sheet and the printed template use it.
# The rest are there to hold up next to it.
#
# DRAWN is what has already been exported. The run skips it, so a new round
# doesn't churn the files I'm still looking at; move a design up into DRAWN
# once its SVGs are on disk and I have had a proper look at them.

CHOSEN = Design("chosen")

DRAWN = [
    CHOSEN,
    # few, tall waves -- each swell is a readable event rather than texture
    Design("slow", lobes=8, amp_base_mm=4.0, amp_mm=16.0),
    # many, shallow ripples -- the day reads as one continuous grain
    Design("fine", lobes=36, amp_base_mm=1.2, amp_mm=6.0),
    # nearly all alignment: the wire barely waves, it just wanders in and out
    Design("felt", amp_base_mm=1.0, amp_mm=3.0, offset_mm=45.0),
    # nearly all stimulation: never pushes out, the shape is the wave alone
    Design("stim", amp_mm=26.0, offset_mm=0.0),
    # the same dials as CHOSEN, barely smoothed -- corners at every check-in
    Design("crisp", smooth_min=4.0, fade_h=0.25),
]

# This round. The first six moved one dial at a time; these push further out,
# and several change what the wire can say at all.
VARIANTS = [
    # four swells in a day -- the shape of a day, not the grain of one
    Design("tide", radius_mm=85.0, lobes=4, amp_base_mm=5.0, amp_mm=24.0, offset_mm=28.0),
    # 60 waves at hairline height -- texture only, read at arm's length
    Design("hum", radius_mm=95.0, lobes=60, amp_base_mm=0.6, amp_mm=3.0, offset_mm=30.0),
    # small core, huge excursion -- the day overwhelms the circle it sits on
    Design("bloom", radius_mm=55.0, amp_base_mm=3.0, amp_mm=26.0, offset_mm=55.0),
    # the opposite: a big calm ring the data only just disturbs
    Design("quiet", radius_mm=128.0, amp_base_mm=1.0, amp_mm=3.5, offset_mm=10.0),
    # amp_base 0 -- flat unless something happened, so waves mark stimulation
    Design("spikes", lobes=24, amp_base_mm=0.0, amp_mm=22.0, offset_mm=30.0),
    # amp 0 -- a constant ripple all day, every bit of the data in the wander
    Design("corduroy", lobes=22, amp_base_mm=11.0, amp_mm=0.0, offset_mm=42.0),
    # heavily smoothed, slow to wake -- the day as one soft continuous body
    Design("drowsy", smooth_min=70.0, fade_h=3.0),
    # felt + fine together: a fine grain riding a big slow wander
    Design("weave", lobes=40, amp_base_mm=1.0, amp_mm=4.0, offset_mm=46.0),
]

# ===========================================================================

SAMPLES = 2400  # points around the ring (100 per hour)
RENDERS = Path(__file__).parent / "renders"
SHEET = RENDERS / "day_circles"
LINES = RENDERS / "lines"


def _smooth(y: np.ndarray, smooth_min: float) -> np.ndarray:
    """Gaussian blur that wraps around, because the day is a loop.

    Without this the wire has a hard corner at every check-in, which is both
    ugly and hard to bend by hand.
    """
    sigma = smooth_min / (24 * 60 / SAMPLES)  # minutes -> samples
    radius = int(round(3 * sigma))
    if radius < 1:
        return y
    k = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    k /= k.sum()
    return np.convolve(np.concatenate([y[-radius:], y, y[:radius]]), k, mode="valid")


def _awake(t: np.ndarray, wake_h: float, sleep_h: float, fade_h: float) -> np.ndarray:
    """1 while awake, 0 while asleep, easing over `fade_h` hours at each end.

    Both channels get multiplied by this, so the wire flattens to a plain
    circle overnight and the wave rises as I wake up.
    """
    rising = np.clip((t - wake_h + fade_h) / fade_h, 0, 1)
    falling = np.clip((sleep_h + fade_h - t) / fade_h, 0, 1)
    return np.minimum(rising, falling)


def day_curve(entries: list[Entry], design: Design) -> tuple[np.ndarray, np.ndarray]:
    """One day of check-ins -> a closed (x, y) outline in millimetres."""
    t = np.linspace(0.0, 24.0, SAMPLES, endpoint=False)  # hours since 04:00
    wake, sleep = wake_sleep(entries)
    hours = [e.ring_h for e in entries]

    # straight lines between check-ins; np.interp holds the end values flat
    stim = np.interp(t, hours, [abs(e.stim) for e in entries])
    algmt = np.interp(t, hours, [e.algmt for e in entries])
    awake = _awake(t, wake, sleep, design.fade_h)

    amplitude = _smooth(
        (design.amp_base_mm + design.amp_mm * (stim / SCALE_MAX)) * awake, design.smooth_min
    )
    offset = _smooth(
        design.offset_mm * ((SCALE_MAX - algmt) / (2 * SCALE_MAX)) * awake, design.smooth_min
    )

    angle = 2 * np.pi * t / 24
    r = design.radius_mm + offset + amplitude * np.sin(design.lobes * angle)

    x = r * np.sin(angle)  # 04:00 at 12 o'clock,
    y = r * np.cos(angle)  # running clockwise
    return np.append(x, x[0]), np.append(y, y[0])  # close the loop


def _clock(ring_h: float) -> str:
    h = (ring_h + DAY_START_H) % 24
    return f"{int(h):02d}:{int(round(h % 1 * 60)):02d}"


def _polar(ring_h: float, radius: float) -> tuple[float, float]:
    a = 2 * np.pi * ring_h / 24
    return radius * np.sin(a), radius * np.cos(a)


def recipe(design: Design) -> str:
    """The design in words, printed on the sheet."""
    return (
        f"wave height  ←  how stimulated  ({design.amp_base_mm:g} mm awake and calm, up to "
        f"{design.amp_base_mm + design.amp_mm:g} mm; flat while asleep)        "
        f"distance from the circle  ←  how the time felt  (0 to {design.offset_mm:g} mm; "
        f"enriching sits on the circle, draining pushes out)\n"
        f"{design.radius_mm * 2:g} mm circle, {design.widest_mm:g} mm at the widest   ·   "
        f"{design.lobes} waves per day, fixed rate   ·   "
        f"day runs {int(DAY_START_H):02d}:00 to {int(DAY_START_H):02d}:00, "
        f"clockwise from the top   ·   "
        f"dots mark the first and last check-in   ·   smoothed over {design.smooth_min:g} min"
    )


def draw(days: dict[date, list[Entry]], design: Design = CHOSEN) -> Path:
    """The labelled sheet -- every drawable day side by side, with the recipe."""
    drawable = [(d, es) for d, es in sorted(days.items()) if is_drawable(es)]
    if not drawable:
        raise SystemExit("No day has enough check-ins to draw.")

    reach = design.reach_mm
    fig, axes = plt.subplots(1, len(drawable), figsize=(4.6 * len(drawable), 5.4), squeeze=False)
    fig.subplots_adjust(top=0.78, bottom=0.02, wspace=0.05)

    for ax, (day, entries) in zip(axes[0], drawable):
        ring = np.linspace(0, 2 * np.pi, 721)
        ax.plot(design.radius_mm * np.sin(ring), design.radius_mm * np.cos(ring),
                color="#d0d0d0", lw=0.7)

        for h in range(0, 24, 6):  # every 6 h from the 04:00 start
            ax.plot(*zip(_polar(h, design.radius_mm * 0.95), _polar(h, design.radius_mm)),
                    color="#d0d0d0", lw=0.7)
            lx, ly = _polar(h, design.radius_mm * 0.87)
            ax.text(lx, ly, _clock(h), ha="center", va="center",
                    fontsize=7, color="#b4b4b4")

        wake, sleep = wake_sleep(entries)
        for h in (wake, sleep):  # where the day opened and closed
            ax.plot(*_polar(h, design.radius_mm), "o", color="#888888", ms=4, zorder=4)

        x, y = day_curve(entries, design)
        ax.plot(x, y, color="#111111", lw=1.6, solid_joinstyle="round", zorder=3)

        ax.set_title(f"{day:%a %d %b}\nawake {_clock(wake)} – {_clock(sleep)}",
                     fontsize=11, linespacing=1.6, pad=8)
        ax.set_aspect("equal")
        ax.set_xlim(-reach * 1.05, reach * 1.05)
        ax.set_ylim(-reach * 1.05, reach * 1.05)
        ax.axis("off")

    fig.suptitle("A day as a circle", fontsize=15, y=0.955)
    fig.text(0.5, 0.895, recipe(design), ha="center", va="top", fontsize=8.5,
             color="#6a6a6a", linespacing=1.7)

    SHEET.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(SHEET.with_suffix(".png"), dpi=300, facecolor="white", bbox_inches="tight")
    fig.savefig(SHEET.with_suffix(".svg"), facecolor="white", bbox_inches="tight")
    plt.close(fig)
    return SHEET.with_suffix(".png")


def write_line_svg(x: np.ndarray, y: np.ndarray, path: Path) -> Path:
    """The wire and nothing else, at true size. Print at 100% and bend to it.

    One polyline in millimetres, no frame, no labels, no scaling -- so it opens
    the same size in a cutter, a plotter or on paper.
    """
    pad = 8.0
    w, h = float(np.ptp(x)) + 2 * pad, float(np.ptp(y)) + 2 * pad
    pts = " ".join(f"{px - x.min() + pad:.2f},{py - y.min() + pad:.2f}" for px, py in zip(x, y))

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}mm" height="{h:.2f}mm" '
        f'viewBox="0 0 {w:.2f} {h:.2f}">'
        f'<polyline points="{pts}" fill="none" stroke="#000" stroke-width="0.5" '
        f'stroke-linejoin="round"/></svg>'
    )
    return path


def export_fab_svg(day: date, entries: list[Entry], design: Design = CHOSEN) -> Path:
    """The chosen design, in the folder I actually print from."""
    return write_line_svg(*day_curve(entries, design), RENDERS / f"template_{day:%Y-%m-%d}.svg")


def export_variant_svg(day: date, entries: list[Entry], design: Design) -> Path:
    """One design, one day, off in the comparison pile."""
    return write_line_svg(
        *day_curve(entries, design), LINES / f"{design.name}_{day:%Y-%m-%d}.svg"
    )


if __name__ == "__main__":
    days = load_days()
    drawable = [(d, es) for d, es in sorted(days.items()) if is_drawable(es)]

    print(f"-> {draw(days)}")
    for day, entries in drawable:
        print(f"-> {export_fab_svg(day, entries)}")

    print(f"\n{len(VARIANTS)} designs x {len(drawable)} days -> {LINES}")
    for design in VARIANTS:
        paths = [export_variant_svg(day, entries, design) for day, entries in drawable]
        over = "  !! wider than A3" if design.widest_mm > 297 else ""
        print(
            f"  {design.name:<8} {design.lobes:>3} waves  "
            f"amp {design.amp_base_mm:g}-{design.amp_base_mm + design.amp_mm:g} mm  "
            f"offset 0-{design.offset_mm:g} mm  "
            f"widest {design.widest_mm:g} mm  ->  {len(paths)} svgs{over}"
        )
