#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
ActivityWatch phone export (JSON) -> two flat CSVs in local time: the app
events, and the unlocks.

Same two traps as the laptop log: AW writes **UTC**, and the export is far
wider than the report. So events are shifted by TZ_OFFSET_H and cut to the
window the report covers -- Aug 6, 7 and 8, each running 04:00 -> 04:00
(see parse_manual_data). An app event straddling either edge is trimmed, not
dropped, and the `day` column says which 04:00 day it landed on.

Zero-duration app events are kept: on the phone they are app opens, which the
switch counts still want.

Unlocks live in their own bucket -- 745 events, every one zero-duration, with
no payload. AW records the moment the screen came **on** and nothing else.
There is no lock event in the export and this script does not invent one: the
unlock CSV is a list of moments, not spans.

    uv run 1a_parse_phone.py
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta
from pathlib import Path

from parse_manual_data import DAYS, WINDOW_END, WINDOW_START, logical_day

RAW = Path(__file__).parent / "raw_data" / "aw-jelly-star.json"
OUT_APPS = Path(__file__).parent / "raw_data" / "jelly_star_data.csv"
OUT_UNLOCKS = Path(__file__).parent / "raw_data" / "jelly_star_unlocks.csv"

APP_BUCKET = "aw-watcher-android-test"
UNLOCK_BUCKET = "aw-watcher-android-unlock"

TZ_OFFSET_H = 10.0  # AEST. AW logs UTC; the subjective log is local.


def to_local(raw: str) -> datetime:
    ts = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return (ts + timedelta(hours=TZ_OFFSET_H)).replace(tzinfo=None)


def load_buckets(path: Path = RAW) -> dict:
    with path.open() as f:
        return json.load(f)["buckets"]


def app_rows(buckets: dict) -> list[dict]:
    """App events -> rows, in local time, clipped to the window."""
    rows = []
    for event in buckets[APP_BUCKET]["events"]:
        start = to_local(event["timestamp"])
        end = start + timedelta(seconds=event["duration"])

        if end < WINDOW_START or start >= WINDOW_END:
            continue  # outside the three days
        start = max(start, WINDOW_START)  # an event running over an edge is
        end = max(min(end, WINDOW_END), start)  # kept, but clipped to the edge

        rows.append({
            "timestamp": start,
            "duration": (end - start).total_seconds(),
            "app": event.get("data", {}).get("app"),
            "day": logical_day(start),
        })
    rows.sort(key=lambda r: r["timestamp"])
    return rows


def unlock_rows(buckets: dict) -> list[dict]:
    """Unlock moments, in local time, cut to the window."""
    times = sorted(
        t for t in
        (to_local(e["timestamp"]) for e in buckets[UNLOCK_BUCKET]["events"])
        if WINDOW_START <= t < WINDOW_END
    )
    return [{"timestamp": t, "day": logical_day(t)} for t in times]


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    buckets = load_buckets()
    apps = app_rows(buckets)
    unlocks = unlock_rows(buckets)
    write_csv(OUT_APPS, apps)
    write_csv(OUT_UNLOCKS, unlocks)

    print(f"{RAW.name}   {WINDOW_START:%a %d %b %H:%M} -> {WINDOW_END:%a %d %b %H:%M}")
    print(f"{len(apps)} of {len(buckets[APP_BUCKET]['events'])} app events kept")
    print(f"{len(unlocks)} of {len(buckets[UNLOCK_BUCKET]['events'])} unlocks kept\n")

    print("day           events   logged-h   unlocks")
    for day in DAYS:
        of_day = [r for r in apps if r["day"] == day]
        logged_h = sum(r["duration"] for r in of_day) / 3600
        n_unlocks = sum(1 for u in unlocks if u["day"] == day)
        print(f"{day}  {len(of_day):8d} {logged_h:10.2f} {n_unlocks:9d}")

    print(f"\n-> {OUT_APPS}\n-> {OUT_UNLOCKS}")


if __name__ == "__main__":
    main()
