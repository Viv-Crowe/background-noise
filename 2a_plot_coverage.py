#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["matplotlib"]
# ///
"""
Step 2 of 3 — how much of each day did I actually log?

Writes `renders/coverage.md` and `renders/coverage.png|svg`. This is the honesty
check on the piece: the circles interpolate across gaps, so the reader deserves
to know how big the gaps were.

    uv run 2a_plot_coverage.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from parse_manual_data import by_day, is_drawable, parse  # noqa: E402

OUT = Path(__file__).parent / "renders" / "coverage.md"
CHART = Path(__file__).parent / "renders" / "coverage"

DRAWN = "#111111"  # days that made it into the piece
SKIPPED = "#c8c8c8"  # days too thin to draw
AXIS = "#9a9a9a"


def report() -> str:
    entries, dropped = parse()
    days = by_day(entries)

    rows = []
    hours_total = 0
    drawn = 0

    for day, es in sorted(days.items()):
        hours = len({int(e.hour) for e in es})  # distinct clock-hours touched
        hours_total += hours
        ok = is_drawable(es)
        drawn += ok
        rows.append(f"| {day:%a %d %b} | {len(es)} | {hours}/24 | {'yes' if ok else 'no'} |")

    possible = len(days) * 24

    return "\n".join(
        [
            "# Data coverage",
            "",
            f"**{len(entries)} check-ins** across **{len(days)} days**, "
            f"{dropped} lines dropped as unreadable. "
            f"**{drawn} of {len(days)} days** have enough to draw.",
            "",
            "| day | check-ins | hours touched | drawn |",
            "|---|---|---|---|",
            *rows,
            "",
            f"**{hours_total} of {possible} possible hours** carry a check-in "
            f"({hours_total / possible:.0%}).",
            "",
        ]
    )


def chart() -> Path:
    """The same table as a bar per day — black if it got drawn, grey if not."""
    entries, _ = parse()
    days = sorted(by_day(entries).items())

    labels = [f"{day:%a}" for day, _ in days]
    hours = [len({int(e.hour) for e in es}) for _, es in days]
    colors = [DRAWN if is_drawable(es) else SKIPPED for _, es in days]

    fig, ax = plt.subplots(figsize=(5.0, 0.42 * len(days) + 0.9))
    ax.barh(range(len(days)), hours, height=0.55, color=colors)

    ax.set_yticks(range(len(days)), labels)
    ax.invert_yaxis()  # first day at the top, reading down
    ax.set_xlim(0, 24)
    ax.set_xticks(range(0, 25, 6))
    ax.set_xlabel("hours logged", fontsize=9, color="#444444", labelpad=8)

    ax.tick_params(length=0, labelsize=9, colors="#444444")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.spines["bottom"].set_linewidth(0.7)

    CHART.parent.mkdir(parents=True, exist_ok=True)
    for suffix in (".png", ".svg"):
        fig.savefig(CHART.with_suffix(suffix), dpi=300, transparent=True, bbox_inches="tight")
    plt.close(fig)
    return CHART.with_suffix(".png")


if __name__ == "__main__":
    text = report()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(text)
    print(f"-> {OUT}")
    print(f"-> {chart()}")
