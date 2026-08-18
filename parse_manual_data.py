#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
Step 1 of 3 — read the raw log and clean it.

`raw_data.md` holds one line per check-in, written by a Tasker task on my phone:

    05-08-2026, 22.41, 1, -1, [1, 4]
     |          |      |  |   |
     date       time   |  |   devices in use (not used here)
                       |  alignment   -3 draining .. +3 enriching
                       stimulation    -3 under .. +3 over

Cleaning rules, in order:

  1. A line that doesn't match the format is dropped.
  2. A line where stimulation or alignment is missing is dropped — the gap gets
     interpolated later rather than guessed at now.
  3. Values are rounded (Tasker writes -0.9999999 for -1) and clamped to -3..3.
  4. Two entries with the same timestamp are averaged into one.
  5. A day runs 04:00 to 04:00, not midnight to midnight. A check-in at 01:30
     belongs to the night before.

The first and last check-in of a day stand in for waking up and going to sleep.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

RAW_LOG = Path(__file__).parent / "raw_data.md"

SCALE_MAX = 3.0  # both columns are -3..3
DAY_START_H = 4.0  # a day runs 04:00 -> 04:00, so late nights stay put
MIN_ENTRIES = 8  # a day needs this many check-ins...
MIN_SPAN_H = 6.0  # ...spread over at least this many hours, to be worth drawing

# The days the report covers. This log keeps every day it has (the drawing step
# picks); the two activity logs are far bigger and get cut to this window.
DAYS = [date(2026, 8, 6), date(2026, 8, 7), date(2026, 8, 8)]
WINDOW_START = datetime.combine(DAYS[0], time()) + timedelta(hours=DAY_START_H)
WINDOW_END = datetime.combine(DAYS[-1], time()) + timedelta(hours=DAY_START_H + 24)

# "05-08-2026, 22.41, 1.0, 1.0, [1, 4]" -- the last column contains commas of
# its own, so match the first two fields and split the rest by hand.
LINE_RE = re.compile(r"^\s*(\d{2})-(\d{2})-(\d{4})\s*,\s*(\d{1,2})\.(\d{2})\s*,(.*)$")


def logical_day(when: datetime) -> date:
    """Which day a timestamp belongs to, counting from 04:00.

    01:30 on the 7th is still the 6th. The activity parsers group by this.
    """
    return (when - timedelta(hours=DAY_START_H)).date()


@dataclass
class Entry:
    day: date  # the day it belongs to, counting from 04:00
    hour: float  # clock time, 0..24, fractional
    stim: float  # stimulation, -3..3
    algmt: float  # alignment, -3..3

    @property
    def ring_h(self) -> float:
        """Hours since this day started at 04:00 -- where it sits on the circle."""
        return (self.hour - DAY_START_H) % 24


def _value(token: str) -> float | None:
    """One column -> a number, or None if it never got filled in."""
    try:
        v = float(token.strip())
    except ValueError:
        return None  # e.g. "%stim_lvl" -- a Tasker variable that didn't resolve
    return max(-SCALE_MAX, min(SCALE_MAX, round(v)))


def parse(path: Path = RAW_LOG) -> tuple[list[Entry], int]:
    """Read the log. Returns the clean entries and how many lines were dropped."""
    entries: list[Entry] = []
    dropped = 0

    for line in path.read_text().splitlines():
        if not line.strip():
            continue

        m = LINE_RE.match(line)
        if not m:
            dropped += 1
            continue

        dd, mm, yyyy, hh, mi, rest = m.groups()
        columns = rest.split(",", 2)
        stim = _value(columns[0]) if len(columns) > 0 else None
        algmt = _value(columns[1]) if len(columns) > 1 else None

        if stim is None or algmt is None:
            dropped += 1
            continue

        hour = int(hh) + int(mi) / 60.0
        day = date(int(yyyy), int(mm), int(dd))
        if hour < DAY_START_H:
            day -= timedelta(days=1)  # still last night as far as I'm concerned

        entries.append(Entry(day=day, hour=hour, stim=stim, algmt=algmt))

    entries.sort(key=lambda e: (e.day, e.ring_h))
    return _merge_duplicates(entries), dropped


def _merge_duplicates(entries: list[Entry]) -> list[Entry]:
    """Average any two entries that share a timestamp."""
    out: list[Entry] = []
    for e in entries:
        prev = out[-1] if out else None
        if prev and prev.day == e.day and prev.hour == e.hour:
            out[-1] = replace(prev, stim=(prev.stim + e.stim) / 2, algmt=(prev.algmt + e.algmt) / 2)
        else:
            out.append(e)
    return out


def by_day(entries: list[Entry]) -> dict[date, list[Entry]]:
    days: dict[date, list[Entry]] = {}
    for e in entries:
        days.setdefault(e.day, []).append(e)
    return days


def wake_sleep(entries: list[Entry]) -> tuple[float, float]:
    """Waking and sleeping, in hours since 04:00.

    A proxy: the first and last check-in of the day. I don't log while asleep,
    so the ends of the log stand in for the ends of the day.
    """
    return entries[0].ring_h, entries[-1].ring_h


def is_drawable(entries: list[Entry]) -> bool:
    """Enough check-ins, spread over enough of the day, to be worth a circle."""
    wake, sleep = wake_sleep(entries)
    return len(entries) >= MIN_ENTRIES and sleep - wake >= MIN_SPAN_H


def load_days(path: Path = RAW_LOG) -> dict[date, list[Entry]]:
    """The one call the other scripts make."""
    entries, _ = parse(path)
    return by_day(entries)


def _clock(ring_h: float) -> str:
    h = (ring_h + DAY_START_H) % 24
    return f"{int(h):02d}:{int(round(h % 1 * 60)):02d}"


if __name__ == "__main__":
    all_entries, n_dropped = parse()
    days = by_day(all_entries)

    print(f"{len(all_entries)} entries over {len(days)} days ({n_dropped} lines dropped)")
    print(f"days run {int(DAY_START_H):02d}:00 -> {int(DAY_START_H):02d}:00\n")
    for day, es in sorted(days.items()):
        wake, sleep = wake_sleep(es)
        mark = "draw" if is_drawable(es) else "skip"
        print(
            f"  {day:%a %d %b}  {len(es):>3} entries   "
            f"awake {_clock(wake)}-{_clock(sleep)} ({sleep - wake:4.1f} h)   {mark}"
        )
