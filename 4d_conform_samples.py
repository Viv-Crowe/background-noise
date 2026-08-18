#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
Conforms the raw samples into the ones TouchDesigner can load.

Run this whenever you swap a sound. Point SOURCES at the new file, run it, and
paste the block it prints into 4b_touchdesigner_build.py. That is the whole
loop -- you should never have to hand-edit a path in the build script.

    uv run 4d_conform_samples.py

Why this step exists at all. The Math CHOP that mixes the layers resamples
every input to match its FIRST input, and matches channels by NAME. So a pack
of samples straight off Freesound causes two faults you cannot hear as faults,
only as a mix that sounds slightly wrong:

  - a 24 kHz file wired to input 0 drags the whole mix down to 24 kHz,
    including the click transients that most need the top octave
  - a mono file only carries `chan1`, so it sums into the left channel and
    nothing else -- one speaker, no centre image

Both vanish if everything is 48 kHz stereo before TouchDesigner sees it. That
is all this does. It does NOT touch levels: the recordings are 23 dB apart from
each other and deciding what to do about that is a mix decision, made in the
build script where you can hear it. What it does instead is measure them, so
the build script can tell you what the mix is going to peak at.

Originals are left alone in sounds/use/. Everything under sounds/td/ is
derived and safe to delete -- `sounds/` is gitignored either way.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

# === THE DESIGN ============================================================

# layer -> the recording it comes from, relative to the vault project root.
# Swap a path here, re-run, paste the printed block into 4b. The layer names
# are what the build script asks for, so they can't drift apart.
SOURCES = {
    "drone": "sounds/use/freesound_community-rumbling-drone-59370.mp3",
    "laptop": "sounds/use/buzzing_static.mp3",
    "doom": "sounds/use/slot-machine-sound_short.wav",
    "noise": "sounds/use/noise_amp_04.wav",
    "unlock": "sounds/use/phone_unlock_freesound_community-moto-g4-smartphone-sounds-49921.wav",
}

RATE = 48000
CHANNELS = 2

# ===========================================================================

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "sounds" / "td"


def need(tool: str) -> None:
    if shutil.which(tool) is None:
        sys.exit(f"{tool} not found -- brew install ffmpeg")


def probe(path: Path) -> tuple[int, int, float]:
    """(sample rate, channels, seconds)."""
    out = subprocess.run(
        ["ffprobe", "-v", "error",
         "-show_entries", "stream=sample_rate,channels",
         "-show_entries", "format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    stream = data["streams"][0]
    return int(stream["sample_rate"]), int(stream["channels"]), float(data["format"]["duration"])


def peak(path: Path) -> float:
    """Peak level, 0..1. `volumedetect` reports dBFS."""
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
         "-af", "volumedetect", "-f", "null", "/dev/null"],
        capture_output=True, text=True,
    ).stderr
    m = re.search(r"max_volume:\s*(-?[\d.]+) dB", out)
    return 10 ** (float(m.group(1)) / 20) if m else float("nan")


def conform(layer: str, source: Path) -> Path:
    dest = OUT / f"{layer}.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(source),
         "-ar", str(RATE), "-ac", str(CHANNELS), "-c:a", "pcm_s16le", str(dest)],
        check=True,
    )
    return dest


def main() -> None:
    need("ffmpeg")
    need("ffprobe")
    OUT.mkdir(parents=True, exist_ok=True)

    peaks: dict[str, float] = {}
    seconds: dict[str, float] = {}

    print(f"{'layer':8s} {'source':>28s}  ->  {'conformed':>26s}")
    for layer, rel in SOURCES.items():
        source = ROOT / rel
        if not source.exists():
            sys.exit(f"{layer}: no such file -- {source}")
        was = probe(source)
        dest = conform(layer, source)
        now = probe(dest)
        peaks[layer] = peak(dest)
        seconds[layer] = now[2]
        changed = []
        if was[0] != now[0]:
            changed.append(f"{was[0] // 1000}k->{now[0] // 1000}k")
        if was[1] != now[1]:
            changed.append("mono->stereo" if was[1] == 1 else f"{was[1]}ch->{now[1]}ch")
        note = ", ".join(changed) or "rate and channels already fine"
        print(f"{layer:8s} {source.name[:28]:>28s}  ->  {dest.name:>26s}  {note}")

    print(f"\nall {len(SOURCES)} now {RATE // 1000} kHz, {CHANNELS} ch, in {OUT}")

    print("\n--- paste into 4b_touchdesigner_build.py ---\n")
    print("SAMPLES = {")
    for layer in SOURCES:
        print(f'    "{layer}": "sounds/td/{layer}.wav",')
    print("}\n")
    print("PEAK = {" + ", ".join(f'"{k}": {v:.3f}' for k, v in peaks.items()) + "}")
    print(f"UNLOCK_S = {seconds['unlock']:.3f}")

    print("\n--- what these mean ---\n")
    loudest = max(peaks, key=peaks.get)
    quietest = min(peaks, key=peaks.get)
    spread = 20 * math.log10(peaks[loudest] / peaks[quietest])
    for layer in SOURCES:
        db = 20 * math.log10(peaks[layer]) if peaks[layer] > 0 else float("-inf")
        print(f"  {layer:8s} peak {peaks[layer]:.3f} ({db:6.1f} dB)   {seconds[layer]:7.3f} s")
    print(
        f"\n  {quietest} sits {spread:.0f} dB below {loudest}, so GAIN in the build script is "
        f"\n  not a balance between them -- it is a scale factor on four unrelated "
        f"\n  recordings. The build script prints the resulting peak on every run."
    )
    print(
        f"\n  the unlock is {seconds['unlock']:.2f} s long. At TRACK_S=60 that covers "
        f"{seconds['unlock'] / 60 * 1440:.0f} min\n  of real time, at TRACK_S=30 it covers "
        f"{seconds['unlock'] / 30 * 1440:.0f} min -- which is why UNLOCK_VOICES has to go\n"
        f"  up when the track gets shorter, not down."
    )


if __name__ == "__main__":
    main()
