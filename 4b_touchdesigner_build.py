"""
Step 4b — builds the TouchDesigner network that plays one day.

Runs INSIDE TouchDesigner. Drop a Text DAT into the project, paste this in, set
VAULT and DAY, then right-click -> Run Script. It destroys and rebuilds its own
nodes, so re-run it as often as you like. Nothing here throws: a name this
build doesn't have becomes a line in the report at the end and everything else
still gets built.

    Run Script also rewinds -- it sends the playbar back to frame 1, which is
    04:00. So does the transport's own rewind button, which is the difference
    between this version and the one before it. See TIMING.

WHAT THIS DOES AND DOESN'T DECIDE

It doesn't shape anything. The day arrives already shaped, in files that
4a_compose_sound.py writes:

    <day>_env.csv      1440 rows, 0..1, one column per looping layer. Gaps
                       already closed, envelopes already risen and released.
    <day>_unlocks.csv  one row per unlock, in seconds since 04:00.
    <day>.csv          the raw 0/1 day. Not read here -- kept as the record.

That split was arrived at the hard way. The shaping used to live here as a
chain of CHOPs, and that chain kept doing something other than what it looked
like it did: a table read transposed into 1440 channels, a blur where a
threshold was meant, a merge that came out longer than a day so the last two
thirds of the track were silence. None of it was visible until it was audible.
In Python every stage is a number, and 4a prints them all before you open this.

What is left here is what TouchDesigner is good at, and what never broke:

    4 looping players     one sample each, always playing, their level
                          driven by its own column of the env table:

                            drone   any use, read slowly -- how long this has
                                    been going on
                            noise   any use, read quickly -- I am at a screen
                            laptop  both devices at once
                            doom    the feeds

                          drone and noise follow the same 0/1 column at
                          different speeds, which is why the env file is keyed
                          by layer rather than by data.

    6 one-shot players    the unlock, round-robined so a flurry layers
                          instead of cutting itself off
    6 faders to drag while it plays:
                          drone_gain, noise_gain, laptop_gain, doom_gain,
                          unlock_gain, master

HOW THE DAY REACHES THE SOUND

One Execute DAT, `driver`, running once a frame. It reads the env table
(cached -- only re-read when the table changes), works out which minute the
clock is in, and writes that minute's value onto each layer's `_env` Math CHOP.
Then it fires any unlocks that have come due.

    drone.wav -> [drone] -> [drone_env x] -> [drone_gain x] -> mix
                             driven, 0..1    yours to drag

Two multiplies rather than one so the data and your hand are never fighting
over the same number. `driver` only ever writes to `_env`; the `_gain` faders
are yours and it never touches them.

The parameter `driver` writes to is not hard-coded. This script finds out what
a Math CHOP's multiply is called in THIS build and bakes the answer into the
DAT text, because that name is the last thing in this file that could differ
between TouchDesigner versions.

TIMING

Everything runs off the timeline -- `me.time.seconds`, the playbar. This script
stretches the timeline to exactly TRACK_S seconds, so the day maps onto it 1:1:
frame 1 is 04:00, the last frame is 03:59 the next morning, and the transport
buttons mean what they say. Rewind rewinds. Pause pauses the day. Dragging the
playbar scrubs to an hour, and the unlocks re-seek to wherever you dropped it.

    It used to run off `absTime`, TouchDesigner's wall clock, frozen at the
    value it held when this script last ran -- which made Run Script the only
    rewind, because `absTime` cannot be restarted. There is no API for it: it
    counts from when TouchDesigner launched and nothing resets it. Pressing
    rewind in the GUI moved the timeline, which the piece then ignored, so the
    day kept running from wherever the wall clock had wandered to. The tell was
    that it never opened in silence.

The timeline length is therefore load-bearing, not cosmetic. A fresh project's
is 600 frames at 60 fps, exactly 10 seconds; left alone the day would wrap six
times a minute. It is stretched to TRACK_S below.

The players are still Sequential rather than the default "Locked to Timeline".
They have to be -- on the default every sample would jump back to its own start
each time the timeline wraps. The cost is that they free-run: pausing the
timeline holds the day still but the beds keep sounding, which is what you want
while dragging a fader and worth knowing before you trust a pause mid-record.

SAMPLES

From sounds/td/, not sounds/use/. Same recordings, conformed to one rate and
channel count -- the Math CHOP that mixes them resamples to its first input and
matches channels by name, so a 24 kHz file dragged the whole mix down and a
mono file summed into the left channel only.

To swap a sound, do NOT drop a file into sounds/td/. Point SOURCES in
4d_conform_samples.py at the new recording, run it, and paste the block it prints
over SAMPLES, PEAK and UNLOCK_S below.
"""

import os

try:
    import td
except ImportError:  # only ever runs inside TouchDesigner
    raise SystemExit("Paste this into a Text DAT inside TouchDesigner and run it there.")

# === THE DESIGN ============================================================

VAULT = "/Users/user/projects/obsidian-vault/01_projects/mdit/designing-with-data"
DAY = "2026-08-08"  # 06, 07 or 08 August

TRACK_S = 60.0  # a whole day, this long. 24 minutes of real time a second.

# Unlocks round-robin these players, because one player re-cued mid-ring cuts
# itself off instead of layering. How many you need scales INVERSELY with
# TRACK_S: the sample is a fixed 0.46 s, so shortening the track makes it cover
# more of the day, not less, and more unlocks ring at once.
#
#     TRACK_S=60   0.46 s covers 11 min   6 is enough (nothing cut off)
#     TRACK_S=30   0.46 s covers 22 min   6 cuts off 4 on Aug 6; 8 clears it
#
# The report redoes this against the day you are building. Trust it over this.
UNLOCK_VOICES = 6

# The faders. Starting positions -- drag them in TouchDesigner while it plays,
# then copy what you settled on back here so the next build starts there.
#
# Not a balance between the recordings: they sit 23 dB apart (see PEAK), so
# these are scale factors on unrelated material. The drone is already near full
# scale at 0.8; the unlock is nowhere near it at 0.9.
GAIN = {
    "drone": 0.8,
    "noise": 0.4,
    "laptop": 0.5,
    "doom": 0.7,
    "unlock": 0.9,
}

# One knob on the sum, because the layers add. The report works out what the
# mix will peak at before you play it, and says so if this is wrong.
MASTER_GAIN = 0.6

SAMPLES = {
    "drone": "sounds/td/drone.wav",
    "noise": "sounds/td/noise.wav",
    "laptop": "sounds/td/laptop.wav",
    "doom": "sounds/td/doom.wav",
    "unlock": "sounds/td/unlock.wav",
}

# Measured off the files. 4d_conform_samples.py prints these ready to paste.
PEAK = {"drone": 0.912, "laptop": 0.197, "doom": 0.617, "noise": 0.519, "unlock": 0.063}
UNLOCK_S = 0.460  # length of the unlock sample, for the voice-stealing check

# The looping layers. Each reads the <day>_env.csv column of its OWN name --
# 4a writes that file keyed by layer, not by data column, precisely so there is
# no mapping here to fall out of step with it. `drone` and `noise` both follow
# `use` in 4a, slowly and quickly; that is 4a's business, not this file's.
BEDS = ("drone", "noise", "laptop", "doom")

# How the env table reaches the four `_env` Math CHOPs. Both work; they differ
# in whether you can SEE the connection in the network.
#
#   "script"      `driver` writes the parameter once a frame. There is no wire
#                 and no dashed line, because an imperative write from a script
#                 isn't a dependency TouchDesigner knows how to draw. Same
#                 mechanism as the unlocks, which is the one thing here that
#                 has never broken.
#
#   "expression"  each Multiply parameter holds an expression that reads the
#                 table itself. TouchDesigner then DOES draw a dashed link from
#                 `env` to each `_env`, so the data path is visible and you can
#                 click the parameter and read what drives it. `driver` is left
#                 handling only the unlocks.
#
# Try "expression" if you want the link on screen. If the levels stop moving,
# the report's `levels` block will say so and you can put this back.
DRIVE_LEVELS = "script"

# ===========================================================================

MINUTES = 1440  # 24hrs
DAY_SECONDS = 86400
SOUND = os.path.join(VAULT, "pipeline", "renders", "sound")
ENV_CSV = os.path.join(SOUND, DAY + "_env.csv")
UNLOCKS_CSV = os.path.join(SOUND, DAY + "_unlocks.csv")

# Which row of the env table the playbar is in, as an expression string. +1
# because row 0 is the header. The modulo is a guard, not the wrap: the
# timeline is TRACK_S long so it has already wrapped by then. It only earns its
# keep if the timeline gets stretched by hand -- then the day still lasts
# TRACK_S instead of running off the end of the table.
#
# Only used when DRIVE_LEVELS == "expression"; `driver` computes the same thing
# in Python.
LEVEL_ROW = (
    f"int(me.time.seconds % {TRACK_S:g} / {TRACK_S:g} * {MINUTES}) + 1"
)

problems = []
home = me.parent()  # build alongside this DAT


def make(kind, name, col, row):
    """One operator, replacing any earlier one of the same name."""
    old = home.op(name)
    if old:
        old.destroy()
    cls = getattr(td, kind, None)
    if cls is None:
        problems.append(f'no "{kind}" in this build -- create {name} by hand')
        return None
    try:
        o = home.create(cls, name)
    except Exception as e:
        problems.append(f"{name}: couldn't create a {kind} -- {e}")
        return None
    o.nodeX, o.nodeY = col * 200, row * -150
    return o


def par(o, names, value=None, expr=None):
    """Set the first of `names` this build has. Returns which one. Never raises."""
    if o is None:
        return None
    for name in (names,) if isinstance(names, str) else names:
        p = getattr(o.par, name, None)
        if p is not None:
            try:
                if expr is None:
                    p.val = value
                else:
                    p.expr = expr
            except Exception as e:
                problems.append(f"{o.name}.{name}: wouldn't take {value!r} -- {e}")
            return name
    problems.append(f"{o.name}: no parameter {names} -- set it by hand")
    return None


def menu(o, names, wanted):
    """Set a menu parameter, and print the real choices if `wanted` isn't one."""
    if o is None:
        return
    for name in (names,) if isinstance(names, str) else names:
        p = getattr(o.par, name, None)
        if p is None:
            continue
        options = list(getattr(p, "menuNames", None) or [])
        if options and wanted not in options:
            problems.append(
                f"{o.name}.{name}: no '{wanted}' in this build -- choices are {options}"
            )
            return
        try:
            p.val = wanted
        except Exception as e:
            problems.append(f"{o.name}.{name}: wouldn't take '{wanted}' -- {e}")
        return
    problems.append(f"{o.name}: no menu {names} -- set it by hand")


def pulse(o, name):
    if o is None:
        return
    p = getattr(o.par, name, None)
    if p is None:
        problems.append(f'{o.name}: no parameter "{name}" -- pulse it by hand')
        return
    try:
        p.pulse()
    except Exception as e:
        problems.append(f"{o.name}.{name}: wouldn't pulse -- {e}")


def wire(src, dst, index=0):
    if src is None or dst is None:
        return
    try:
        dst.inputConnectors[index].connect(src)
    except Exception:
        problems.append(f"{dst.name}: nothing to wire {src.name} into at input {index}")


# The Execute DAT's body. Deliberately a plain string, not an f-string, so its
# dicts and % formatting need no escaping. The constants get prepended.
DRIVER_BODY = '''
import bisect

env = {}       # layer -> 1440 floats, read from the env table
n_env = -1
times = []     # unlock instants, in track seconds
n_unlocks = -1
idx = 0
last = 0.0
voice = 0


def read_env():
    """Cache the env table. Only re-reads when the table itself changed."""
    global env, n_env
    table = op('env')
    if table is None or table.numRows == n_env:
        return
    n_env = table.numRows
    head = [c.val for c in table.row(0)]
    env = {}
    for layer in BEDS:
        if layer in head:
            k = head.index(layer)
            env[layer] = [float(r[k].val or 0) for r in table.rows()[1:]]


def read_unlocks():
    global times, n_unlocks, idx, last
    table = op('unlocks')
    if table is None or table.numRows == n_unlocks:
        return
    n_unlocks = table.numRows
    times = sorted(
        float(r[0].val) / DAY_SECONDS * TRACK_S
        for r in table.rows()[1:]
        if r[0].val.strip()
    )
    last = me.time.seconds % TRACK_S
    idx = bisect.bisect_right(times, last)  # pick up where the playbar already is


def onFrameStart(frame):
    global idx, last, voice

    read_env()
    read_unlocks()

    now = me.time.seconds % TRACK_S

    # The levels. One row of the env table per minute of the day. Skipped when
    # the build put expressions on those parameters instead -- then they read
    # the table themselves and writing here would fight them.
    if DRIVE_LEVELS == 'script':
        row = int(now / TRACK_S * MINUTES)
        for layer, values in env.items():
            target = op(layer + '_env')
            if target is not None and values:
                setattr(target.par, GAIN_PAR, values[min(row, len(values) - 1)])

    # The unlocks. Not on that grid -- these are the exact logged instants, so
    # a pair 3.6 s apart in the day stays 2.5 ms apart in the track.
    #
    # `idx` walks forward through `times` one frame at a time, which is only
    # true while the playbar is doing the same. Any jump and it has to be found
    # again: the wrap at the end of the day, the rewind button, a drag of the
    # playbar. Backwards is the obvious one. Forwards matters just as much --
    # without it, scrubbing across an hour fires every unlock in that hour into
    # one frame.
    if now < last or now - last > SCRUB_S:
        idx = bisect.bisect_right(times, now)
    last = now

    while idx < len(times) and times[idx] <= now:
        player = op('unlock%d' % (voice % VOICES))
        if player is not None:
            player.par.cuepulse.pulse()
        voice += 1
        idx += 1
    return
'''


# Nodes earlier versions of this script made, which nothing makes now. They
# would otherwise sit there disconnected, still cooking, looking like part of
# the network. Only names this script has owned are listed -- nothing you made
# by hand is touched.
RETIRED = (
    "day to_chop close_gaps gate gate_bias flip_a erode envelopes unlock_times "
    "sel_use sel_doom sel_laptop lock"
).split()


def sweep():
    gone = [n for n in RETIRED if home.op(n) is not None]
    for name in gone:
        try:
            home.op(name).destroy()
        except Exception as e:
            problems.append(f"{name}: left over from an older build, couldn't delete -- {e}")
    return gone


def build():
    """Everything, in one call so a surprise can't cost you the report."""

    # === THE DAY, ALREADY SHAPED ==========================================

    env = make("tableDAT", "env", 0, 0)
    par(env, "file", ENV_CSV)
    par(env, "loadonstart", True)
    pulse(env, "loadonstartpulse")

    unlocks = make("tableDAT", "unlocks", 0, 1)
    par(unlocks, "file", UNLOCKS_CSV)
    par(unlocks, "loadonstart", True)
    pulse(unlocks, "loadonstartpulse")

    # === THE THREE BEDS ====================================================
    #
    # Play Mode has to be Sequential. On its default, "Locked to Timeline",
    # every one of these restarts each time the timeline wraps.
    gain_par = None
    for row, layer in enumerate(BEDS):
        player = make("audiofileinCHOP", layer, 2, row)
        par(player, "file", os.path.join(VAULT, SAMPLES[layer]))
        menu(player, "playmode", "sequential")
        par(player, "play", True)
        par(player, ("loop", "repeat"), True)

        # The level the data controls. Starts at 0 so nothing blares before the
        # first frame has run. See DRIVE_LEVELS for who moves it after that.
        driven = make("mathCHOP", layer + "_env", 3, row)
        gain_par = par(driven, ("gain", "mult", "multiply"), 0.0) or gain_par
        if DRIVE_LEVELS == "expression" and gain_par:
            # +1 skips the header row. Reading the DAT here is what makes
            # TouchDesigner draw the dashed link from `env` to this node.
            par(driven, gain_par, expr=f"float(op('env')[{LEVEL_ROW}, '{layer}'].val)")
        wire(player, driven)

        # Yours. `driver` never writes here.
        fader = make("mathCHOP", layer + "_gain", 4, row)
        par(fader, ("gain", "mult", "multiply"), GAIN[layer])
        wire(driven, fader)

    # === THE UNLOCKS =======================================================
    #
    # Several players rather than one: a single Audio File In restarts from the
    # top when re-cued, so two unlocks close together would clip the first off
    # -- exactly the moments worth hearing.
    voices = [f"unlock{i}" for i in range(UNLOCK_VOICES)]
    for row, name in enumerate(voices):
        player = make("audiofileinCHOP", name, 2, 4 + row)
        par(player, "file", os.path.join(VAULT, SAMPLES["unlock"]))
        menu(player, "playmode", "sequential")
        par(player, "play", True)
        par(player, ("loop", "repeat"), False)

    unlock_mix = make("mathCHOP", "unlock_mix", 3, 5)
    menu(unlock_mix, "chopop", "add")
    for i, name in enumerate(voices):
        wire(home.op(name), unlock_mix, i)

    unlock_gain = make("mathCHOP", "unlock_gain", 4, 5)
    par(unlock_gain, ("gain", "mult", "multiply"), GAIN["unlock"])
    wire(unlock_mix, unlock_gain)

    # === THE MIX ===========================================================

    mix = make("mathCHOP", "mix", 5, 2)
    menu(mix, "chopop", "add")
    for i, name in enumerate([b + "_gain" for b in BEDS] + ["unlock_gain"]):
        wire(home.op(name), mix, i)

    master = make("mathCHOP", "master", 6, 2)
    par(master, ("gain", "mult", "multiply"), MASTER_GAIN)
    wire(mix, master)

    # Belt and braces. If the report says the budget fits this never engages;
    # it is here so dragging a fader too far can't send anything ugly out.
    limit = make("limitCHOP", "limit", 7, 2)
    menu(limit, "type", "clamp")
    par(limit, ("min", "minimum"), -1.0)
    par(limit, ("max", "maximum"), 1.0)
    wire(master, limit)

    out = make("audiodeviceoutCHOP", "out", 8, 2)
    wire(limit if limit is not None else master, out)

    # === THE ONE SCRIPT ====================================================

    driver = make("executeDAT", "driver", 0, 3)
    par(driver, "framestart", True)
    if driver is not None:
        if gain_par is None:
            problems.append(
                "driver: couldn't find what a Math CHOP's multiply is called in this "
                "build, so the levels won't move. Run 4e_td_probe.py with "
                "WHAT = 'mathCHOP' and tell me the name."
            )
        # Anything bigger than this between two frames is a scrub, not
        # playback, so the unlocks re-seek instead of firing the gap. Fifteen
        # frames: loose enough that a dropped-frames hiccup still plays through,
        # tight enough that a drag of the playbar never machine-guns.
        try:
            rate = home.time.rate or 60.0
        except Exception:
            rate = 60.0
        head = (
            "# Written by 4b_touchdesigner_build.py. Edit that, not this.\n"
            f"TRACK_S = {TRACK_S:g}\n"
            f"MINUTES = {MINUTES}\n"
            f"DAY_SECONDS = {DAY_SECONDS}\n"
            f"VOICES = {UNLOCK_VOICES}\n"
            f"SCRUB_S = {15.0 / rate:.6f}\n"
            f"GAIN_PAR = {gain_par or 'gain'!r}\n"
            f"BEDS = {BEDS!r}\n"
            f"DRIVE_LEVELS = {DRIVE_LEVELS!r}\n"
        )
        driver.text = head + DRIVER_BODY

    # === THE TIMELINE ======================================================

    # Load-bearing, not cosmetic: the timeline IS the day now, so its length is
    # the day's length. A fresh project's 600 frames would wrap it six times a
    # minute.
    try:
        timeline = home.time
        want = int(round(TRACK_S * timeline.rate))
        if timeline.end != want:
            timeline.end = want
    except Exception:
        problems.append(
            f"timeline: couldn't set it -- set End to {TRACK_S:g} x fps frames by hand"
        )

    # Back to 04:00, so Run Script still means what it used to mean. Now it is
    # the same rewind the transport button does, rather than a second private
    # one that only this script knew about.
    try:
        home.time.frame = home.time.start
    except Exception:
        problems.append(
            "timeline: couldn't rewind the playbar -- press rewind before you record"
        )

    return gain_par


gain_par = None
swept = []
try:
    swept = sweep()
    gain_par = build()
except Exception as e:
    problems.append(f"the build stopped early on {e!r} -- everything after it is missing")


# === DOES IT ACTUALLY WORK =================================================

print(f"built {DAY} in {home.path}")
if swept:
    print(f"  removed    {len(swept)} nodes from the old CHOP chain: {' '.join(swept)}")

env = home.op("env")
unlocks = home.op("unlocks")

try:
    timeline = home.time
    seconds = timeline.end / timeline.rate
    print(f"  timeline   {timeline.end} frames at {timeline.rate:g} fps = {seconds:.1f} s")
    if abs(seconds - TRACK_S) > 0.1:
        problems.append(f"timeline: {seconds:.1f} s, not {TRACK_S:g} -- it will wrap early")
except Exception:
    pass

# The env table is now the whole data path, so check its shape and read the
# peak of each column. That is what the layer will actually reach, which makes
# the budget further down exact rather than a worst case that never happens.
env_peak = {}
if env is not None:
    print(
        f"  env        {env.numRows} rows x {env.numCols} cols "
        f"(want {MINUTES + 1} x {len(BEDS)})"
    )
    if env.numRows < 2:
        problems.append(
            f"env: nothing loaded from {ENV_CSV} -- run 4a_compose_sound.py first, "
            "it writes this alongside the day"
        )
    else:
        if env.numRows != MINUTES + 1:
            problems.append(
                f"env: {env.numRows} rows, wanted {MINUTES + 1} (header + one per minute). "
                "The day will still last TRACK_S but won't line up with the unlocks."
            )
        head = [c.val for c in env.row(0)]
        for layer in BEDS:
            column = layer
            if column not in head:
                problems.append(
                    f"env: no column '{column}' for {layer} -- header is {head}. "
                    "Check ENVELOPES in 4a_compose_sound.py."
                )
                continue
            k = head.index(column)
            try:
                values = [float(r[k].val or 0) for r in env.rows()[1:]]
            except ValueError:
                problems.append(f"env: column '{column}' has something that isn't a number")
                continue
            env_peak[layer] = max(values) if values else 0.0
            loud = sum(1 for v in values if v > 0.05) / max(len(values), 1)
            print(
                f"    {layer:8s} follows '{column}'  peak {env_peak[layer]:.2f}  "
                f"audible {loud * 100:5.1f}% of the day"
            )
            if env_peak[layer] <= 0.0:
                problems.append(f"env: '{column}' is zero all day, so {layer} is never heard.")
            elif loud > 0.97:
                problems.append(
                    f"env: '{column}' is above 0.05 for {loud * 100:.0f}% of the day, so "
                    f"{layer} plays essentially all track. Check its rise/fall in "
                    "ENVELOPES in 4a_compose_sound.py."
                )

stack = 1
if unlocks is not None:
    n = max(unlocks.numRows - 1, 0)
    print(f"  unlocks    {n} moments")
    if n == 0:
        problems.append(f"unlocks: nothing loaded from {UNLOCKS_CSV} -- run 4a first")
    else:
        try:
            moments = sorted(float(r[0].val) for r in unlocks.rows()[1:] if r[0].val.strip())
            track = [m / DAY_SECONDS * TRACK_S for m in moments]
            tightest = min((b - a for a, b in zip(track, track[1:])), default=0.0)
            print(f"  tightest   {tightest * 1000:.1f} ms apart in the track")
            stack = max(sum(1 for b in track if 0 <= a - b < UNLOCK_S) for a in track)
            print(f"  stacking   {stack} ringing at once at the worst moment")

            def cut_at(n_voices):
                """Walking the same round-robin `driver` walks, how many unlocks
                land on a player that hasn't finished? Those restart instead of
                layering, which is the thing you can hear."""
                busy = [-1e9] * n_voices
                cut = 0
                for i, when in enumerate(track):
                    if when - busy[i % n_voices] < UNLOCK_S:
                        cut += 1
                    busy[i % n_voices] = when
                return cut

            cut = cut_at(UNLOCK_VOICES)
            print(f"  stealing   {cut} of {len(track)} cut short at {UNLOCK_VOICES} voices")
            if cut:
                enough = next((v for v in range(UNLOCK_VOICES + 1, 64) if not cut_at(v)), None)
                problems.append(
                    f"unlock voices: {cut} unlocks retrigger a player still ringing, so they "
                    "restart instead of layering. "
                    + (
                        f"UNLOCK_VOICES = {enough} clears it."
                        if enough
                        else "Even 64 doesn't clear it -- shorten the sample or lengthen the track."
                    )
                )
        except (ValueError, IndexError):
            problems.append(f"unlocks: couldn't read column 'sec' -- check {UNLOCKS_CSV}")

# Is the data actually reaching the level? `driver` writes to the `_env` Math
# CHOPs and nothing else does, so if one is missing or its multiply is called
# something unexpected, that layer plays flat out and loops -- which sounds
# exactly like a broken envelope but isn't one.
print("\n  levels")
if gain_par:
    if DRIVE_LEVELS == "expression":
        print(f"    each _env.par.{gain_par} reads the env table itself (dashed link on screen)")
    else:
        print(f"    driver writes .par.{gain_par} on each _env (no wire -- see DRIVE_LEVELS)")
for layer in BEDS:
    driven, fader = home.op(layer + "_env"), home.op(layer + "_gain")
    if driven is None or fader is None:
        problems.append(f"{layer}: _env or _gain missing, so this layer has no level control")
        continue
    p = getattr(driven.par, gain_par or "gain", None)
    if p is None:
        problems.append(
            f"{layer}_env: no '{gain_par or 'gain'}' parameter, so driver can't move it "
            f"and {layer} will play flat out."
        )
        continue
    try:
        print(f"    {layer:8s} env {p.eval():.3f} (driver moves this)  fader {GAIN[layer]:.2f}")
    except Exception:
        pass

# What the mix will peak at, from the measured level of each file and the
# measured peak of each envelope. Not a worst case -- this is the number.
beds = sum(PEAK[l] * GAIN[l] * env_peak.get(l, 1.0) for l in BEDS)
peak = (beds + stack * PEAK["unlock"] * GAIN["unlock"]) * MASTER_GAIN
print(
    f"\n  peak       {peak:.2f} of full scale "
    f"(beds {beds * MASTER_GAIN:.2f} + {stack} unlocks, master {MASTER_GAIN:g})"
)
if peak > 1.0:
    problems.append(
        f"mix: peaks at {peak:.2f} -- `limit` will clamp it. Drop MASTER_GAIN to "
        f"{MASTER_GAIN / peak:.2f} or below."
    )
elif peak < 0.35:
    problems.append(
        f"mix: only peaks at {peak:.2f} -- {1 / peak:.1f}x of headroom going spare. "
        f"MASTER_GAIN could go to {MASTER_GAIN / peak:.2f}."
    )

for layer in BEDS:
    path = os.path.join(VAULT, SAMPLES[layer])
    if not os.path.exists(path):
        problems.append(f"{layer}: no sample at {path} -- run 4d_conform_samples.py")

if problems:
    print("\nset these by hand:")
    for line in problems:
        print(f"  - {line}")
else:
    print("\neverything set. Run Script again to rewind to 04:00.")
