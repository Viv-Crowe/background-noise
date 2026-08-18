#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "matplotlib"]
# ///
"""
A straight line bending round into a circle, in five steps.

One wire, always the same length, bent by more and more. Step 1 is straight;
each step after it curves through another quarter turn; step 5 has come all
the way round and closed. The colour carries the order -- lightest grey when
it is flat, black once it is a circle.

All five lie on top of one another and pass through a single point at the
bottom of the square, running flat through it, so they nest inside one
another: the flat wire widest, the circle sitting inside the lot. Bending a
real wire is what this project ends up doing with a day, and this is that
move on its own.

    radius = length / turn        (turn 0 = straight, turn 2pi = closed)

Square, black and white, transparent ground -- same style as the sine
diagram, so the two sit together on a page.

    uv run 5b_doc_bending.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

# === THE DESIGN ============================================================
STEPS = 5  # lines drawn, from straight to closed
LENGTH = 1.0  # the wire, the same in every step
LINE_W = 1.8  # every line, so only the grey says which step it is

GREYS = ["#d6d6d6", "#a9a9a9", "#7b7b7b", "#484848", "#111111"]
PAD = 0.06  # air around the drawing, as a fraction of the square
# ===========================================================================

OUT = Path(__file__).parent / "renders" / "diagrams" / "bending"
SAMPLES = 1600


def bent(turn: float) -> tuple[np.ndarray, np.ndarray]:
    """The wire after bending through `turn` radians in total.

    Arc length runs from -LENGTH/2 to +LENGTH/2 so the middle of the wire
    sits at the origin, flat, whatever the turn -- that shared point and
    shared direction are what keep the five curves nested.
    """
    s = np.linspace(-LENGTH / 2, LENGTH / 2, SAMPLES)
    if turn == 0:
        return s, np.zeros_like(s)
    r = LENGTH / turn
    return r * np.sin(s / r), r * (1 - np.cos(s / r))


def draw() -> Path:
    fig, ax = plt.subplots(figsize=(6, 6))
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1)

    curves = [bent(turn) for turn in np.linspace(0, 2 * np.pi, STEPS)]
    for (x, y), grey in zip(curves, GREYS):  # light first, so black lands on top
        ax.plot(x, y, color=grey, lw=LINE_W, solid_capstyle="round", zorder=2)

    # a square window, as wide as the flat wire and sat on the shared point.
    # A straight wire is about three times wider than the circle it closes
    # into, so the curves fill the bottom of the square and the air above
    # them is the room the wire gives back as it comes round.
    side = float(np.ptp(np.concatenate([x for x, _ in curves]))) * (1 + PAD)
    foot = side * PAD / 2  # a little air under the point they all pass through
    ax.set_xlim(-side / 2, side / 2)
    ax.set_ylim(-foot, side - foot)
    ax.set_aspect("equal")
    ax.axis("off")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT.with_suffix(".png"), dpi=300, transparent=True)
    fig.savefig(OUT.with_suffix(".svg"), transparent=True)
    plt.close(fig)
    return OUT.with_suffix(".png")


if __name__ == "__main__":
    print(f"-> {draw()}")
