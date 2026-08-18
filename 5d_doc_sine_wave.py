#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "matplotlib"]
# ///
"""
An explainer for the two channels the day-circles use.

The wire in 3a_draw_circles is a sine running at a fixed rate; the data only
morphs two things about it:

    radius = base + offset + amplitude x sin(...)

  * amplitude  how tall each wave is
  * offset     how far the whole wave sits out from the base line

Here the loop is cut open and laid flat, so both are visible at once. Two
panels, each holding one channel still and changing the other. The pale wave
is the same in both -- it is what the black wire would be if nothing had
happened to it.

Top: the wire swells for one half period and drops back to where it was.
Bottom: the wire keeps its height and the whole thing lifts off the base
line.

Black and white only, on a transparent ground so it can drop straight into
the report; every word is grey so the wave stays the loudest thing on it.

    uv run 5d_doc_sine_wave.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

# === THE DESIGN ============================================================
CYCLES = 4  # periods drawn across each panel
REF_AMP = 0.75  # the resting height, in both panels
SWELL_AMP = 2.0  # what the wire swells to, for one half period, panel 1
SWELL_AT = 1  # which crest swells (index into CREST)
SWELL_EASE = np.pi / 6  # how far either side of the crossings the swell eases
OFFSET = 1.75  # how far the black wave is pushed up, panel 2
LABEL_PT = 11.5  # every caption

INK = "#111111"  # the wave
PALE = "#bcbcbc"  # the wave it is being compared to
RULE = "#d4d4d4"  # base line, centre line, tick marks
TEXT = "#8a8a8a"  # every word on the page
# ===========================================================================

OUT = Path(__file__).parent / "renders" / "diagrams" / "sine_diagram"
SAMPLES = 1200
SPAN = 2 * np.pi * CYCLES
MARGIN = 6.4  # empty space at the left, where the captions live

CREST = [2 * np.pi * k for k in range(CYCLES)]  # tops of the wave
CROSS = [np.pi / 2 + 2 * np.pi * k for k in range(CYCLES)]  # where it cuts its centre

X = np.linspace(0, SPAN, SAMPLES)


def wave(amp: float | np.ndarray, offset: float = 0.0) -> np.ndarray:
    """A cosine, so both panels open on a crest and the first crest is at x=0.

    amp may vary along the wave -- that is the whole point of the top panel.
    """
    return offset + amp * np.cos(X)


def swelling() -> np.ndarray:
    """Resting height everywhere, held at SWELL_AMP for one half period.

    The swell covers the half period around one crest. It is flat across the
    hump and eases in and out over SWELL_EASE either side of the two zero
    crossings, which is the only place it can change without showing: the
    wire is passing through the centre line there, so its height is nothing
    either way. Taper it across the hump instead and that hump comes out
    pinched -- a needle rather than a taller wave.

    The neighbouring troughs are outside the eased span entirely, so they
    keep the resting height exactly.
    """
    a = CREST[SWELL_AT] - np.pi / 2 - SWELL_EASE  # start of the ease in
    b = CREST[SWELL_AT] + np.pi / 2 + SWELL_EASE  # end of the ease out
    rise = np.clip((X - a) / (2 * SWELL_EASE), 0, 1)
    fall = np.clip((b - X) / (2 * SWELL_EASE), 0, 1)
    t = np.minimum(rise, fall)
    return REF_AMP + (SWELL_AMP - REF_AMP) * t * t * (3 - 2 * t)  # smoothstep


def measure(ax, x: float, lo: float, hi: float, label: str,
            side: str = "left", label_y: float | None = None) -> None:
    """A double-headed arrow spanning lo..hi, captioned beside or above it.

    A wave this dense sweeps the whole height twice a period, so a caption
    laid over it would hit the line somewhere. Two places are always clear:
    the left margin, and the air above the tallest crest. Captions only go
    in those, so nothing has to be blanked out from behind the text.
    """
    ax.annotate("", xy=(x, hi), xytext=(x, lo),
                arrowprops=dict(arrowstyle="<->", color=TEXT, lw=0.9,
                                shrinkA=0, shrinkB=0), zorder=5)
    if side == "above":
        ax.text(x, hi + 0.35, label, color=TEXT, fontsize=LABEL_PT,
                ha="center", va="bottom", zorder=6)
        return
    dx, ha = (-0.45, "right") if side == "left" else (0.45, "left")
    ax.text(x + dx, (lo + hi) / 2 if label_y is None else label_y, label,
            color=TEXT, fontsize=LABEL_PT, ha=ha, va="center", zorder=6)


def rule(ax, y: float, dashed: bool = False) -> None:
    ax.plot([0, SPAN], [y, y], color=RULE, lw=0.9,
            ls=(0, (4, 3)) if dashed else "-", zorder=1)


def panel(ax, ylo: float, yhi: float) -> None:
    ax.set_xlim(-MARGIN, SPAN + 0.6)
    ax.set_ylim(ylo, yhi)
    ax.axis("off")


TOP_Y = (-REF_AMP - 0.45, SWELL_AMP + 1.1)  # room above the swell for its caption
BOT_Y = (-REF_AMP - 0.45, OFFSET + REF_AMP + 0.35)


def draw() -> Path:
    # the panels are as tall as they are deep, so a height on one means the
    # same as a height on the other even though their limits differ
    spans = [hi - lo for lo, hi in (TOP_Y, BOT_Y)]
    fig, axes = plt.subplots(2, 1, figsize=(8.4, 0.40 * sum(spans)),
                             gridspec_kw=dict(height_ratios=spans))
    fig.subplots_adjust(top=0.98, bottom=0.02, left=0.03, right=0.99, hspace=0.16)

    resting = wave(REF_AMP)

    # --- amplitude: one hump swells, the centre stays put -------------------
    ax = axes[0]
    panel(ax, *TOP_Y)
    rule(ax, 0.0, dashed=True)  # dashed means the centre, in both panels
    ax.plot(X, resting, color=PALE, lw=1.2, zorder=2)  # the height it came from
    ax.plot(X, wave(swelling()), color=INK, lw=1.7, zorder=3)

    measure(ax, CREST[0], 0, REF_AMP, "small amplitude")
    measure(ax, CREST[SWELL_AT], 0, SWELL_AMP, "taller amplitude", side="above")

    # --- offset: the whole wave lifts, its height stays put -----------------
    ax = axes[1]
    panel(ax, *BOT_Y)
    rule(ax, 0.0)
    ax.plot(X, resting, color=PALE, lw=1.2, zorder=2)
    ax.plot(X, wave(REF_AMP, OFFSET), color=INK, lw=1.7, zorder=3)
    rule(ax, OFFSET, dashed=True)  # the centre it now swings about

    measure(ax, CREST[0], 0, REF_AMP, "same amplitude")
    # low, so the caption clears the trough of the wave it sits under
    measure(ax, CROSS[0], 0, OFFSET, "offset", side="right", label_y=0.5)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT.with_suffix(".png"), dpi=300, transparent=True, bbox_inches="tight")
    fig.savefig(OUT.with_suffix(".svg"), transparent=True, bbox_inches="tight")
    plt.close(fig)
    return OUT.with_suffix(".png")


if __name__ == "__main__":
    print(f"-> {draw()}")
