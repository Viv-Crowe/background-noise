#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""
ActivityWatch window events -> per-hour screen and doomscroll minutes.

Five things to note:

1. AW exports timestamps in **UTC** ("...Z"); the Tasker log is local time.
   Without TZ_OFFSET_H the two streams sit 10 hours out of phase.
2. `loginwindow` is the locked/logged-out screen, not use. It is 125 h of the
   export and must be excluded or every day reads as 24 h of screen time.
3. The export runs 31 Jul - 12 Aug; the report is Aug 6, 7 and 8, and a day
   runs 04:00 -> 04:00 (see parse_manual_data). So events are cut to
   04:00 Thu 6 -> 04:00 Sun 9, and an event straddling either edge is trimmed
   rather than dropped.
4. The window watcher reports which window is frontmost, not whether anyone is
   at the keyboard, so a laptop left awake logs as use. See trim_unattended.
5. AW opens a new event whenever the window *title* changes, not just on a
   focus change, so one event is not one switch. See is_switch.

    uv run parse_laptop_activity.py   # print the per-day summary
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from parse_manual_data import DAYS, WINDOW_END, WINDOW_START, logical_day

# ===========================================================================
# CONFIG
# ===========================================================================

RAW_DIR = Path(__file__).parent / "raw_data"
WINDOW_GLOB = "aw-laptop-data1.csv"

TZ_OFFSET_H = 10.0  # AEST. AW logs UTC; the subjective log is local.

IDLE_APPS = {"loginwindow"}  # screen locked -- not use

# A laptop left awake with a window in front keeps logging that window. See
# trim_unattended: an event that ends a logging session has no observed end,
# so only its first IDLE_AFTER_MIN minutes are counted.
SESSION_GAP_MIN = 10.0  # nothing logged for this long = the logger stopped
IDLE_AFTER_MIN = 10.0  # of a session's last event, how much to believe

# Doomscroll = the feeds with my bad habits YouTube is deliberately absent:
# in this export it is yoga classes, TouchDesigner tutorials and wrist-rehab
# videos. 
DOOM_PATTERNS = [
    r"\binstagram\b",
    r"\bfacebook\b",
    r"\breddit\b",
]
DOOM_RE = re.compile("|".join(DOOM_PATTERNS), re.I)


# ===========================================================================
# LOAD
# ===========================================================================


@dataclass
class Event:
    start: datetime  # local time
    duration: float  # seconds
    title: str
    app: str

    @property
    def end(self) -> datetime:
        return self.start + timedelta(seconds=self.duration)

    @property
    def is_doom(self) -> bool:
        return bool(DOOM_RE.search(self.title) or DOOM_RE.search(self.app))


def newest_export(pattern: str = WINDOW_GLOB) -> Path:
    """AW exports are dated in the filename; always take the freshest."""
    files = sorted(RAW_DIR.glob(pattern))
    if not files:
        raise FileNotFoundError(f"no {pattern} in {RAW_DIR}")
    return files[-1]


def load_events(path: Path | None = None, trim: bool = True) -> list[Event]:
    """Every usable event inside the window, in local time.

    trim=False gives the raw stream, so main() can show what trim_unattended
    took out.
    """
    path = path or newest_export()
    out: list[Event] = []
    for r in csv.DictReader(path.open()):
        if r.get("app") in IDLE_APPS:
            continue
        try:
            dur = float(r["duration"])
        except (TypeError, ValueError):
            continue
        if dur <= 0:
            continue
        ts = datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00"))
        start = (ts + timedelta(hours=TZ_OFFSET_H)).replace(tzinfo=None)
        end = start + timedelta(seconds=dur)

        if end <= WINDOW_START or start >= WINDOW_END:
            continue  # outside the three days
        start = max(start, WINDOW_START)  # a session running over an edge is
        end = min(end, WINDOW_END)  # kept, but only the part inside counts

        out.append(
            Event(
                start=start,
                duration=(end - start).total_seconds(),
                title=r.get("title") or "",
                app=r.get("app") or "",
            )
        )
    out.sort(key=lambda e: e.start)
    return trim_unattended(out) if trim else out


def ends_session(event: Event, nxt: Event | None) -> bool:
    """Nothing was logged after this event -- the logger stopped, or the day did.

    An event clipped by WINDOW_END doesn't count: its end is the report's edge,
    not an observation.
    """
    if nxt is not None:
        return (nxt.start - event.end).total_seconds() > SESSION_GAP_MIN * 60
    return event.end < WINDOW_END


def trim_unattended(events: list[Event]) -> list[Event]:
    """Cut the tail off events that ran until the logger stopped.

    The window watcher reports which window is frontmost, not whether anyone is
    at the keyboard, so a laptop left awake logs the front window as use. On
    Sat 8 Aug that is Instagram, 01:52 -> 03:57, sitting in front of an empty
    room and reading as two hours of doomscrolling.

    aw-watcher-afk is what separates the two, and this export is window-only.
    So use the shape of the log instead: an event that ends when focus moves
    has an observed end and is kept whole; an event that ends because nothing
    was logged after it does not, so only its first IDLE_AFTER_MIN minutes are
    believed. Across Aug 6-8 this touches exactly one event -- the other 15
    sessions all end on something under 9 minutes.
    """
    keep = IDLE_AFTER_MIN * 60
    return [
        replace(e, duration=keep)
        if e.duration > keep and ends_session(e, events[i + 1] if i + 1 < len(events) else None)
        else e
        for i, e in enumerate(events)
    ]


# ===========================================================================
# BUCKET TO HOURS
# ===========================================================================


@dataclass
class DayActivity:
    day: date
    screen_min: np.ndarray = field(default_factory=lambda: np.zeros(24))
    doom_min: np.ndarray = field(default_factory=lambda: np.zeros(24))

    @property
    def screen_h(self) -> float:
        return float(self.screen_min.sum() / 60)

    @property
    def doom_h(self) -> float:
        return float(self.doom_min.sum() / 60)

    @property
    def doom_share(self) -> float:
        return self.doom_h / self.screen_h if self.screen_h else 0.0


def bucket_by_hour(events: list[Event]) -> dict[date, DayActivity]:
    """Split each event across the hours it spans i.e. from the last 

    Keyed by the 04:00 start
    """
    days: dict[date, DayActivity] = {}
    for e in events:
        cursor, remaining = e.start, e.duration
        while remaining > 0:
            hour_end = (cursor + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
            slice_s = min(remaining, (hour_end - cursor).total_seconds())
            day = logical_day(cursor)
            d = days.setdefault(day, DayActivity(day=day))
            d.screen_min[cursor.hour] += slice_s / 60
            if e.is_doom:
                d.doom_min[cursor.hour] += slice_s / 60
            cursor, remaining = cursor + timedelta(seconds=slice_s), remaining - slice_s
    return days


@dataclass
class MinuteGrid:
    """One day at 1-minute resolution. 1440 slots, local time from midnight.

    Unlike DayActivity these stay keyed by calendar date, because slot 0 has to
    mean midnight: compose_sound cuts the 04:00 day by stitching the tail of
    one grid onto the head of the next. Only the window is loaded, so the first
    grid starts at 04:00 and the last one stops there.
    """

    day: date
    switches: np.ndarray = field(default_factory=lambda: np.zeros(1440))  # app changes
    doom: np.ndarray = field(default_factory=lambda: np.zeros(1440, bool))
    screen: np.ndarray = field(default_factory=lambda: np.zeros(1440, bool))

    @property
    def total_switches(self) -> int:
        return int(self.switches.sum())

    @property
    def screen_h(self) -> float:
        return float(self.screen.sum() / 60)

    @property
    def switches_per_h(self) -> float:
        """Averaged over screen-on time only -- idle minutes would dilute it."""
        return self.total_switches / self.screen_h if self.screen.any() else 0.0


def is_switch(event: Event, prev: Event | None) -> bool:
    """Did attention actually move, or did a window just rename itself?

    AW opens a new event on any change to the window title, so an app that
    repaints its own title logs events without anyone touching the keyboard.
    Claude Code's spinner is the worst of it: Sat 8 Aug 03:00-04:15 is 916
    events at up to 56 a minute, 909 of them the same app as the event before,
    which on its own outweighs every real switch in the three days.

    So an event counts only when the app changes -- or when it opens a session
    after SESSION_GAP_MIN of nothing logged, since coming back to the laptop is
    a real focus event even if the same app is still in front.
    """
    if prev is None:
        return True
    if event.app != prev.app:
        return True
    return (event.start - prev.end).total_seconds() > SESSION_GAP_MIN * 60


def minute_grids(events: list[Event]) -> dict[date, MinuteGrid]:
    grids: dict[date, MinuteGrid] = {}
    for i, e in enumerate(events):
        if is_switch(e, events[i - 1] if i else None):
            g = grids.setdefault(e.start.date(), MinuteGrid(day=e.start.date()))
            g.switches[e.start.hour * 60 + e.start.minute] += 1

        cursor, remaining = e.start, e.duration
        while remaining > 0:
            gg = grids.setdefault(cursor.date(), MinuteGrid(day=cursor.date()))
            slot = cursor.hour * 60 + cursor.minute
            gg.screen[slot] = True
            if e.is_doom:
                gg.doom[slot] = True
            step = min(remaining, 60 - cursor.second - cursor.microsecond / 1e6)
            cursor, remaining = cursor + timedelta(seconds=step), remaining - step
    return grids


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Contiguous True runs as [start, end) index pairs."""
    if not mask.any():
        return []
    padded = np.concatenate(([False], mask, [False]))
    edges = np.diff(padded.astype(int))
    return list(zip(np.where(edges == 1)[0], np.where(edges == -1)[0]))


# ===========================================================================


def main() -> None:
    path = newest_export()
    raw = load_events(path, trim=False)
    events = trim_unattended(raw)
    days = bucket_by_hour(events)
    print(f"{path.name}   {WINDOW_START:%a %d %b %H:%M} -> {WINDOW_END:%a %d %b %H:%M}\n")

    cut = [(a, b) for a, b in zip(raw, events) if b.duration < a.duration]
    if cut:
        print("unattended screen removed (window left in front, nothing logged after):")
        for a, b in cut:
            print(
                f"  {a.start:%a %d %H:%M}-{a.end:%H:%M}  {a.duration / 60:6.1f} min -> "
                f"{b.duration / 60:.0f}   {a.app} {a.title[:44]!r}"
            )
        print(f"  {sum(a.duration - b.duration for a, b in cut) / 3600:.2f} h dropped\n")

    print("day          screen-h   doom-h   doom%   busiest doom hour")
    for d in DAYS:
        a = days.get(d)
        if a is None:
            print(f"{d}  no events")
            continue
        peak = int(np.argmax(a.doom_min))
        peak_s = f"{peak:02d}:00 ({a.doom_min[peak]:.0f} min)" if a.doom_h else "—"
        print(f"{d}  {a.screen_h:8.2f} {a.doom_h:8.2f}  {a.doom_share:5.0%}   {peak_s}")


if __name__ == "__main__":
    main()
