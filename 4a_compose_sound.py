#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""
Step 4a — the day as three files. Aug 6, 7 and 8.

This decodes the logs AND shapes the envelopes. It used to do only the first,
leaving the shaping to a chain of CHOPs in TouchDesigner; that chain kept
behaving differently from what it looked like it did -- a table read
transposed, a blur where a threshold was meant, a merge that came out longer
than a day -- and each one was invisible until it was audible. Here every
stage is a number that can be printed, and main() prints them.

What is left in TouchDesigner is what TouchDesigner is actually good at and
what never broke: playing samples, firing one-shots, mixing, and four faders
you can drag while it plays. See 4b_touchdesigner_build.py.

Track length is still not decided here, which is why the unlock times below
are in day-seconds and not track-seconds.

`<day>.csv` is the levels: 1440 rows, one per minute, starting at 04:00 like
the circles. Four 0/1 columns:

    laptop   at the laptop; what the static follows
    phone    on the phone
    doom     the feeds on the laptop (see parse_laptop_activity), plus any
             phone Firefox session of 5 minutes or more
    use      either device. Kept as the record, nothing plays it.
    both     both devices at the same time; what the drone follows. Only 3-6%
             of a day, in bursts -- being on two screens at once is the thing
             the drone is for, not screen time in general.

`<day>_unlocks.csv` is the moments: one row per unlock, kept at the precision
the phone logged it. These do NOT go on the minute grid. An unlock
is an instant, not a state, and rounding each one to the nearest minute snaps
them all to the same 41.7 ms lattice the levels sit on -- which is what makes a
run of them sound like a drum machine. Left exact, the spacing stays as uneven
as the day was.

    sec      seconds since 04:00, 0..86400 (seconds in 24hrs). Divide by 86400, multiply by the
             track length -- that is the whole mapping.
    clock    the same instant as a wall clock, for reading the file
    gap      seconds since the previous unlock; empty on the first of the day

Locks are not in here, and nothing downstream uses them any more. The export
only ever recorded unlocks (see parse_phone_sessions),
so where a session ended was an inference about when the app stream went quiet
-- too weak a thing to put a sound on. The `phone` column stays because `use`
is built from it.

`<day>_env.csv` is what the looping layers actually follow: 1440 rows to match
the levels, one column PER LAYER, each 0..1. Columns are named after the layer
rather than the data, because `drone` and `noise` both follow `use` and only
differ in how fast they read it.

    drone    any use, read slowly -- how long this has been going on
    noise    any use, read quickly -- I am at a screen right now
    laptop   both devices at once
    doom     the feeds

Two steps get it there. First close_gaps: a break under BREAK_MIN minutes is
not a break, so fill it. This is a straight run-length edit -- find the gaps,
fill the short ones -- which matters because the obvious alternatives are not
straight. Blurring and thresholding also erodes short runs; a moving maximum
also fattens long ones. Neither is what "a 2-minute break isn't a break"
means, and both were tried.

Then lag: a one-pole climb while a stretch runs and a release once it ends,
with separate times for each. That is the whole musical idea -- the drone
builds the longer I fail to stop, the slot machine spins up inside a scroll.

Gaps in `<day>.csv` are still left exactly as logged; it stays a record of
what happened. The interpreting happens in the env file next to it.

    uv run 4a_compose_sound.py
"""

from __future__ import annotations

import csv
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np

from parse_laptop_activity import load_events, minute_grids, runs
from parse_manual_data import DAY_START_H, DAYS

# === THE DESIGN ============================================================

# which days -> DAYS in parse_manual_data, so the parsers cut to what is
# rendered here. Currently Aug 6, 7 and 8.
PHONE_DOOM_MIN = 5  # phone Firefox this long or longer is doomscrolling

BREAK_MIN = 3  # a gap shorter than this is not a break, so fill it

# What each layer follows: (rise, fall) in minutes.
#
# Rise is how long a stretch has to run before that layer is loud; fall is how
# quickly it lets go once the stretch ends. One-pole, so full is approached
# rather than reached -- 120 minutes of unbroken use puts the drone at 0.63,
# and Aug 6 never gets it past 0.78 because no stretch runs that long.
#
# Change these, re-run, then pulse the env table's reload in TouchDesigner.
# layer -> (which 0/1 column it follows, rise, fall) in minutes.
#
# Two layers deliberately follow the same column at different speeds. `use` is
# a long, coarse signal -- 41-56% of a day in long runs -- so read slowly it is
# the shape of the whole day and read quickly it is just "on now". The drone
# takes the slow reading and the noise takes the fast one, and the pair of them
# is the point: the noise says I am at a screen, the drone says how long that
# has been going on.
#
# Rise is the time to get 63% of the way up, not all the way, so a layer only
# gets loud if a stretch runs long enough to earn it.
ENVELOPES = {
    "drone": ("use", 120, 15),
    # 10 rather than 120 on the same column. Hits full on any real stretch.
    "noise": ("use", 10, 5),
    # Both devices at once is only 3-6% of a day, in bursts of 12-20 minutes.
    # Doom's 30 would peak at 0.36 here -- correct number, wrong signal. At 10
    # a 12-minute overlap reaches 0.70 and a 20-minute one 0.86.
    "laptop": ("both", 10, 8),
    "doom": ("doom", 30, 5),  # slot machine: spins up inside a scroll
}

# ===========================================================================

MINUTES = 1440
START_MIN = int(DAY_START_H * 60)  # 04:00, where the day is cut
COLUMNS = ["laptop", "phone", "doom", "use", "both"]
ENV_COLUMNS = list(ENVELOPES)
UNLOCK_COLUMNS = ["sec", "clock", "gap"]

PHONE_CSV = Path(__file__).parent / "raw_data" / "jelly_star_data.csv"
UNLOCKS_CSV = Path(__file__).parent / "raw_data" / "jelly_star_unlocks.csv"
FIREFOX = "Firefox"
OUT = Path(__file__).parent / "renders" / "sound"


def load_phone() -> list[tuple[datetime, float, str]]:
    """The phone log, already in local time (see parse_phone_activity)."""
    out = []
    for r in csv.DictReader(PHONE_CSV.open()):
        try:
            dur = float(r["duration"])
        except (TypeError, ValueError):
            continue
        if dur > 0:
            out.append((datetime.fromisoformat(r["timestamp"]), dur, r.get("app") or ""))
    return out


def load_unlocks() -> dict[date, list[datetime]]:
    """The unlock log, grouped by the day it already carries.

    That `day` column is the 04:00 one, so an unlock at 00:49 is filed under the
    night before -- same cut as everything else here.
    """
    days: dict[date, list[datetime]] = {}
    for r in csv.DictReader(UNLOCKS_CSV.open()):
        try:
            when = datetime.fromisoformat(r["timestamp"])
            day = date.fromisoformat(r["day"])
        except (KeyError, TypeError, ValueError):
            continue
        days.setdefault(day, []).append(when)
    for whens in days.values():
        whens.sort()
    return days


def day_second(when: datetime, day: date) -> float:
    """An instant -> seconds since this day's 04:00. Keeps the milliseconds."""
    return (when - (datetime.combine(day, time()) + timedelta(hours=DAY_START_H))).total_seconds()


def write_unlocks(day: date, whens: list[datetime]) -> Path:
    """One row per unlock, in day-seconds. No grid, no rounding."""
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{day:%Y-%m-%d}_unlocks.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(UNLOCK_COLUMNS)
        previous = None
        for when in whens:
            gap = "" if previous is None else f"{(when - previous).total_seconds():.3f}"
            w.writerow([f"{day_second(when, day):.3f}", f"{when:%H:%M:%S}.{when.microsecond // 1000:03d}", gap])
            previous = when
    return path


def minute_mask(events) -> dict[date, np.ndarray]:
    """(start, seconds) events -> one True/False minute per calendar day."""
    masks: dict[date, np.ndarray] = {}
    for start, dur in events:
        cursor, remaining = start, dur
        while remaining > 0:
            m = masks.setdefault(cursor.date(), np.zeros(MINUTES, bool))
            m[cursor.hour * 60 + cursor.minute] = True
            step = min(remaining, 60 - cursor.second - cursor.microsecond / 1e6)
            cursor, remaining = cursor + timedelta(seconds=step), remaining - step
    return masks


def ring(masks: dict[date, np.ndarray], day: date) -> np.ndarray:
    """Two calendar days -> the one that runs 04:00 to 04:00."""
    blank = np.zeros(MINUTES, bool)
    today = masks.get(day, blank)
    tomorrow = masks.get(day + timedelta(days=1), blank)
    return np.concatenate([today[START_MIN:], tomorrow[:START_MIN]])


def only_long(mask: np.ndarray, minutes: int) -> np.ndarray:
    """Drop every run shorter than `minutes`."""
    out = np.zeros_like(mask)
    for a, b in runs(mask):
        if b - a >= minutes:
            out[a:b] = True
    return out


def close_gaps(mask: np.ndarray, minutes: int) -> np.ndarray:
    """Fill every gap shorter than `minutes`. A short break is not a break.

    Done as a run-length edit -- list the on-runs, fill the short gaps between
    them -- because that is exactly the sentence above and nothing else. The
    two obvious signal-processing ways of doing it are both slightly wrong:
    blur-then-threshold also deletes runs shorter than the window, and a
    moving maximum also fattens the runs it keeps. On a sparse channel like
    doom either one changes how much of the day is loud, which is the only
    thing the layer is trying to say.
    """
    out = mask.copy()
    on = runs(mask)
    for (_, gap_start), (gap_end, _) in zip(on, on[1:]):
        if gap_end - gap_start < minutes:
            out[gap_start:gap_end] = True
    return out


def lag(mask: np.ndarray, rise_min: float, fall_min: float) -> np.ndarray:
    """0/1 minutes -> a curve that climbs while on and releases while off.

    One pole, separate time constants each way. `rise_min` is the time to get
    63% of the way up, not the whole way -- a layer only gets loud if a stretch
    runs long enough to earn it, which is the point.
    """
    out = np.zeros(len(mask))
    up = 1 - np.exp(-1.0 / max(rise_min, 1e-9))
    down = 1 - np.exp(-1.0 / max(fall_min, 1e-9))
    level = 0.0
    for i, target in enumerate(mask):
        level += (target - level) * (up if target > level else down)
        out[i] = level
    return out


def envelopes(columns: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """The 0/1 day -> the 0..1 curve each layer follows.

    Keyed by LAYER, not by column, because two layers read the same column at
    different speeds.
    """
    return {
        layer: lag(close_gaps(columns[column], BREAK_MIN).astype(float), rise, fall)
        for layer, (column, rise, fall) in ENVELOPES.items()
    }


def write_env(day: date, curves: dict[str, np.ndarray]) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{day:%Y-%m-%d}_env.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(ENV_COLUMNS)
        for values in zip(*(curves[c] for c in ENV_COLUMNS)):
            w.writerow(f"{v:.4f}" for v in values)
    return path


def write_day(day: date, columns: dict[str, np.ndarray]) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{day:%Y-%m-%d}.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        w.writerows(zip(*(columns[c].astype(int) for c in COLUMNS)))
    return path


def main() -> None:
    grids = minute_grids(load_events())
    laptop_screen = {d: g.screen for d, g in grids.items()}
    laptop_doom = {d: g.doom for d, g in grids.items()}

    phone_log = load_phone()
    phone_use = minute_mask((s, d) for s, d, _ in phone_log)
    phone_firefox = minute_mask((s, d) for s, d, app in phone_log if app == FIREFOX)
    unlocks = load_unlocks()

    print("day             laptop    phone     doom   unlocks  tightest pair")
    for day in DAYS:
        laptop = ring(laptop_screen, day)
        phone = ring(phone_use, day)
        doom = ring(laptop_doom, day) | only_long(ring(phone_firefox, day), PHONE_DOOM_MIN)
        columns = {
            "laptop": laptop,
            "phone": phone,
            "doom": doom,
            "use": laptop | phone,  # either device -- kept as the record
            "both": laptop & phone,  # both at once. What the drone follows.
        }

        whens = unlocks.get(day, [])
        gaps = [(b - a).total_seconds() for a, b in zip(whens, whens[1:])]
        tightest = f"{min(gaps):.1f}s" if gaps else "--"

        print(
            f"{day:%a %d %b}  {laptop.sum() / 60:8.2f}h {phone.sum() / 60:7.2f}h "
            f"{doom.sum() / 60:7.2f}h {len(whens):9d}  {tightest:>13}"
        )

        # Every stage of the shaping, as a number. This is the reason the
        # shaping lives here: a layer that will play all track, or never, says
        # so in this table before anything is opened or recorded.
        curves = envelopes(columns)
        for layer, (column, rise, fall) in ENVELOPES.items():
            raw = columns[column]
            closed = close_gaps(raw, BREAK_MIN)
            env = curves[layer]
            print(
                f"    {layer:7s} <- {column:7s} rise {rise:3d} fall {fall:2d}"
                f"  raw {raw.mean() * 100:5.1f}% in {len(runs(raw)):3d} runs"
                f"  -> closed {closed.mean() * 100:5.1f}% in {len(runs(closed)):3d}"
                f"  -> peak {env.max():.2f}, audible {(env > 0.05).mean() * 100:5.1f}%"
            )

        print(f"  -> {write_day(day, columns)}")
        print(f"  -> {write_env(day, curves)}")
        print(f"  -> {write_unlocks(day, whens)}")


if __name__ == "__main__":
    main()
