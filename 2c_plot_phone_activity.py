#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["matplotlib"]
# ///
"""
Phone locks and unlocks — one bar per day, 04:00 -> 04:00.

Variable 1 of the three note.md asks for. Every black hairline is an edge of a
screen-on stretch: the left one is an unlock, the right one the lock. The colour
between them is whichever category held that stretch longest.

The unlocks are real; **the locks are inferred**. ActivityWatch's unlock bucket
records the moment the screen came on and nothing else — 745 events, every one
zero-duration — so the closing edge is reconstructed from where the app stream
goes quiet (see parse_phone_sessions, which owns that
rule). Read the right-hand line of each block as "about here", not as a logged
fact. The plain parse_phone_activity writes the unlocks out and stops there.

Locked time is drawn as nothing at all, so the bars are a barcode of the day
rather than a filled track. The canvas is transparent, for dropping onto the
report page.

    uv run 2c_plot_phone_activity.py
"""

from __future__ import annotations

from datetime import datetime, time, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from parse_manual_data import DAY_START_H, DAYS  # noqa: E402
from parse_phone_sessions import (  # noqa: E402
    OTHER,
    Session,
    sessions,
)

# === THE DESIGN ============================================================
# Four hues and a neutral. The blocks are tiny and scattered, so a reader
# matches a 2px chip against the legend — any two categories can be compared,
# which is the validator's all-pairs case, not its adjacent case. Six hues fail
# it outright (green vs orange, CVD dE 3.2) and the best five only reach 7.2,
# inside the band that needs secondary encoding. These four reach 13.0, clear of
# the >=8 target, so the tail folds into `other` instead of earning a colour.
CATEGORY_COLOUR = {
    "messaging": "#2a78d6",  # blue
    "notes": "#008300",  # green
    "music": "#e87ba4",  # magenta
    "internet": "#eda100",  # yellow — the widest blocks, and the palest hue,
    OTHER: "#a9a7a0",  # so the two weaknesses cancel out
}
# Everything not named above — navigation, calendar, authentication, camera, and
# any stretch that was pure system chrome — arrives here already labelled OTHER
# or gets folded on the way in.

EDGE = "#000000"  # the lock/unlock hairline
EDGE_LW = 0.7
BAR_H = 0.52  # bar thickness, in row units
MIN_BLOCK_MIN = 1.0  # a floor so a 4-second unlock still shows a colour
TICK_H = 4  # a time label every this many hours

MUTED = "#898781"  # tick text
INK = "#52514e"  # day labels, legend text
HAIRLINE = "#e1e0d9"  # the vertical rules at each tick

FIGSIZE = (11.0, 2.1)
# ===========================================================================

OUT = Path(__file__).parent / "renders" / "phone_activity.png"


def ring_h(when: datetime, day) -> float:
    """A timestamp as hours since its day started at 04:00."""
    start = datetime.combine(day, time()) + timedelta(hours=DAY_START_H)
    return (when - start).total_seconds() / 3600


def _clock(h: int) -> str:
    return f"{int((h + DAY_START_H) % 24):02d}:00"


def draw(all_sessions: list[Session]) -> tuple[Path, float]:
    fig, ax = plt.subplots(figsize=FIGSIZE)

    for h in range(0, 25, TICK_H):  # under everything: a rule to read time by
        ax.axvline(h, color=HAIRLINE, lw=0.6, zorder=0)

    floor_h = MIN_BLOCK_MIN / 60
    padded_h = 0.0  # how much width the floor invents, reported back

    for row, day in enumerate(DAYS):
        for s in (s for s in all_sessions if s.day == day):
            x = ring_h(s.start, day)
            width = ring_h(s.end, day) - x
            if width < floor_h:
                padded_h += floor_h - width
                width = floor_h

            colour = CATEGORY_COLOUR.get(s.category, CATEGORY_COLOUR[OTHER])
            ax.barh(row, width, left=x, height=BAR_H, color=colour, lw=0, zorder=2)
            # both edges, drawn over the fill: unlock on the left, inferred lock
            # on the right
            ax.vlines([x, x + width], row - BAR_H / 2, row + BAR_H / 2,
                      color=EDGE, lw=EDGE_LW, zorder=3)

    ax.set_xlim(0, 24)
    ax.set_ylim(len(DAYS) - 0.5, -0.5)  # first day at the top, reading down
    ax.set_xticks(range(0, 25, TICK_H), [_clock(h) for h in range(0, 25, TICK_H)])
    ax.set_yticks(range(len(DAYS)), [f"{d:%a}" for d in DAYS])
    ax.tick_params(length=0, labelsize=8, colors=MUTED, pad=6)
    for label in ax.get_yticklabels():
        label.set_color(INK)
        label.set_fontsize(9)
    for spine in ax.spines.values():
        spine.set_visible(False)

    present = [c for c in CATEGORY_COLOUR if any(s.category == c for s in all_sessions)]
    ax.legend(
        handles=[Patch(facecolor=CATEGORY_COLOUR[c], label=c) for c in present],
        loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=len(present),
        frameon=False, fontsize=8, labelcolor=INK, handlelength=1.1,
        handleheight=1.0, columnspacing=1.6, handletextpad=0.5,
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    for suffix in (".png", ".svg"):
        fig.savefig(OUT.with_suffix(suffix), dpi=300, transparent=True,
                    bbox_inches="tight")
    plt.close(fig)
    return OUT, padded_h


def main() -> None:
    all_sessions = sessions()
    # Fold the tail before drawing, so the legend and the printed table agree.
    for s in all_sessions:
        if s.category not in CATEGORY_COLOUR:
            s.category = OTHER

    print("day          sessions   screen-h   longest")
    for day in DAYS:
        of_day = [s for s in all_sessions if s.day == day]
        longest = max((s.minutes for s in of_day), default=0.0)
        print(f"{day} {len(of_day):9d} {sum(s.minutes for s in of_day) / 60:10.2f} "
              f"{longest:9.0f} min")

    out, padded_h = draw(all_sessions)
    print(f"\n{MIN_BLOCK_MIN:.0f}-min floor widens the short blocks by "
          f"{padded_h * 60:.0f} min in total — drawn, not logged")
    print(f"\n-> {out}\n-> {out.with_suffix('.svg')}")


if __name__ == "__main__":
    main()
