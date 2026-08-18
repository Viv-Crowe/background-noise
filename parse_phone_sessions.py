#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pandas"]
# ///
"""
ActivityWatch phone export (JSON) -> one flat CSV in local time, plus the
lock/unlock sessions the plots draw.

Same two traps as the laptop log: AW writes **UTC**, and the export is far
wider than the report. So events are shifted by TZ_OFFSET_H and cut to the
window the report covers -- Aug 6, 7 and 8, each running 04:00 -> 04:00
(see parse_manual_data). An event straddling either edge is trimmed, not
dropped, and the `day` column says which 04:00 day it landed on.

Zero-duration events are kept: on the phone they are app opens, which the
switch counts still want.

--- sessions, and why they are inferred -----------------------------------

Phone locks/unlocks are wanted as a variable. The export only half has
them: the unlock bucket holds 745 events and every one has duration 0, so it
records the moment the phone was **unlocked** and never the moment it locked.

The app stream can't supply the missing edge on its own either. Tasker fires
hourly in the background, so app events keep arriving while the phone is face
down, and an event routinely straddles an unlock -- the gap from the previous
event's end back to the unlock is negative in most cases.

So: unlocks come from the unlock bucket, and the lock is inferred. A session
starts at an unlock and runs forward while consecutive app events are no more
than IDLE_MIN apart, ending at the end of the last event in that run. IDLE_MIN
is 3 minutes, the convention note.md already sets ("breaks of <3min dont
count"). Overlapping sessions are merged: an unlock landing inside a running
session means the inferred lock was wrong, not that the phone locked and
reopened a second later.

    uv run parse_phone_sessions.py
"""

from __future__ import annotations

import json
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from parse_manual_data import DAYS, WINDOW_END, WINDOW_START, logical_day

RAW = Path(__file__).parent / "raw_data" / "aw-jelly-star.json"
# Its own file. 1a_parse_phone.py writes jelly_star_data.csv from the same
# export; these are sessions, not app events, so they must not collide.
OUT = Path(__file__).parent / "raw_data" / "jelly_star_sessions.csv"
BUCKET = "aw-watcher-android-test"
UNLOCK_BUCKET = "aw-watcher-android-unlock"

TZ_OFFSET_H = 10.0  # AEST. AW logs UTC; the subjective log is local.
IDLE_MIN = 3.0  # a gap wider than this ends a session -- the phone locked

# What each app counts as. A session takes the colour of whichever category
# held it longest.
CATEGORIES = {
    "navigation": ["Maps"],
    "calendar": ["Proton Calendar", "Calender"],
    "messaging": ["Proton Mail", "Messaging", "WhatsApp", "Phone", "Phone calls"],
    "internet": ["Firefox", "DuckDuckGo"],
    "authentication": ["Proton Pass"],
    "music": ["Spotify", "SoundCloud", "NTS Radio", "Radio Garden"],
    "notes": ["Obsidian", "FUTO Voice Input"],
    "camera": ["Camera", "Gallery"],
}

# Background and chrome. These hold a session open -- they are real evidence the
# screen was on -- but they never get to name it. Tasker alone is 673 of the
# 1526 events; left in, it would win nearly every session.
SYSTEM_APPS = {
    "Tasker", "Total Launcher", "Trebuchet", "System UI", "Clock", "Beep Timer",
    "Settings", "Permission controller", "Package installer", "microG Services",
    "Key Mapper", "Aurora Store",
}

OTHER = "other"  # a real app I haven't classified, or a session of pure chrome

APP_CATEGORY = {app: cat for cat, apps in CATEGORIES.items() for app in apps}


def to_local(raw: str) -> datetime:
    ts = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return (ts + timedelta(hours=TZ_OFFSET_H)).replace(tzinfo=None)


def load_events(path: Path = RAW) -> list[dict]:
    with path.open() as f:
        return json.load(f)["buckets"][BUCKET]["events"]


def to_rows(events: list[dict]) -> list[dict]:
    """Events -> rows, in local time, cut to the window."""
    rows = []
    for event in events:
        start = to_local(event["timestamp"])
        end = start + timedelta(seconds=event["duration"])

        if end < WINDOW_START or start >= WINDOW_END:
            continue  # outside the three days
        start = max(start, WINDOW_START)  # a session running over an edge is
        end = max(min(end, WINDOW_END), start)  # kept, but clipped to the edge

        rows.append(
            {
                "timestamp": start,
                "duration": (end - start).total_seconds(),
                "app": event.get("data", {}).get("app"),
                "day": logical_day(start),
            }
        )
    rows.sort(key=lambda r: r["timestamp"])
    return rows


def load_unlocks(path: Path = RAW) -> list[datetime]:
    """Unlock moments, in local time, cut to the window.

    Zero-duration by design -- see the module docstring. These are the only
    hard edges in the whole record; the matching lock is guesswork.
    """
    with path.open() as f:
        events = json.load(f)["buckets"][UNLOCK_BUCKET]["events"]
    return sorted(
        t for t in (to_local(e["timestamp"]) for e in events)
        if WINDOW_START <= t < WINDOW_END
    )


@dataclass
class Session:
    """One stretch of phone-in-hand: unlock -> inferred lock."""

    start: datetime
    end: datetime
    day: date  # the 04:00 day it belongs to
    category: str

    @property
    def minutes(self) -> float:
        return (self.end - self.start).total_seconds() / 60


def _extend(unlock: datetime, starts: list[datetime], ends: list[datetime],
            idle_min: float) -> datetime:
    """Walk the app stream forward from an unlock until it goes quiet.

    Starts at the event already running when the phone was unlocked -- events
    straddle unlocks, so the last event to *start* before the unlock is usually
    still open.
    """
    i = max(bisect_right(starts, unlock) - 1, 0)
    while i < len(starts) - 1:
        idle = (starts[i + 1] - max(ends[i], unlock)).total_seconds() / 60
        if idle > idle_min:
            break
        i += 1
    return max(ends[i], unlock)


def _merge(spans: list[tuple[datetime, datetime]]) -> list[list[datetime]]:
    """Fold overlapping sessions together -- the inferred lock was wrong."""
    merged: list[list[datetime]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def _category(rows: list[dict], start: datetime, end: datetime) -> str:
    """The category that held this session longest, chrome not counted.

    Overlap, not containment: a Spotify event running across the whole session
    should count for the part that lands inside it.
    """
    held: dict[str, float] = {}
    for row in rows:
        app = row["app"]
        if app in SYSTEM_APPS:
            continue
        row_end = row["timestamp"] + timedelta(seconds=row["duration"])
        overlap = (min(row_end, end) - max(row["timestamp"], start)).total_seconds()
        if overlap < 0 or row["timestamp"] >= end or row_end < start:
            continue
        cat = APP_CATEGORY.get(app, OTHER)
        # An app open is a zero-length event. Score it as a hair of time so a
        # session made only of opens still gets named.
        held[cat] = held.get(cat, 0.0) + max(overlap, 0.001)

    return max(held, key=held.get) if held else OTHER


def sessions(idle_min: float = IDLE_MIN) -> list[Session]:
    """Every unlock -> lock stretch in the window, merged and categorised."""
    rows = to_rows(load_events())
    starts = [r["timestamp"] for r in rows]
    ends = [r["timestamp"] + timedelta(seconds=r["duration"]) for r in rows]

    spans = [(u, _extend(u, starts, ends, idle_min)) for u in load_unlocks()]
    return [
        Session(start=s, end=e, day=logical_day(s), category=_category(rows, s, e))
        for s, e in _merge(spans)
    ]


def main() -> None:
    # Imported here, not at the top: the plot scripts import the session
    # functions above and shouldn't have to carry pandas to do it.
    import pandas as pd

    events = load_events()
    df = pd.DataFrame(to_rows(events))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)

    print(f"{RAW.name}   {WINDOW_START:%a %d %b %H:%M} -> {WINDOW_END:%a %d %b %H:%M}")
    print(f"{len(df)} of {len(events)} events kept\n")
    print("day           events   logged-h")
    for day in DAYS:
        d = df[df["day"] == day]
        print(f"{day}  {len(d):8d} {d['duration'].sum() / 3600:10.2f}")

    unlocks = load_unlocks()
    ss = sessions()
    print(f"\nsessions   unlock -> lock inferred at a {IDLE_MIN:.0f} min gap")
    print("day          unlocks   sessions   screen-h")
    for day in DAYS:
        day_unlocks = [u for u in unlocks if logical_day(u) == day]
        day_ss = [s for s in ss if s.day == day]
        screen_h = sum(s.minutes for s in day_ss) / 60
        print(f"{day} {len(day_unlocks):8d} {len(day_ss):10d} {screen_h:10.2f}")

    print("\ncategory        sessions   screen-h")
    for cat in sorted({s.category for s in ss}):
        of_cat = [s for s in ss if s.category == cat]
        print(f"{cat:<15} {len(of_cat):8d} {sum(s.minutes for s in of_cat) / 60:10.2f}")

    print(f"\n-> {OUT}")


if __name__ == "__main__":
    main()
