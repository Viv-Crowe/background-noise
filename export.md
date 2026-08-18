# Getting the track out of TouchDesigner

## Why this is a recording and not a render

The levels follow the timeline: the build stretches it to exactly `TRACK_S`
seconds, so frame 1 is 04:00 and the last frame is 03:59 the next morning. That
is what makes it tweakable — drag a fader and the balance changes while you
listen — and it is why the transport buttons work.

**Rewind is the rewind.** Press it, or drag the playbar back to frame 1, and
the day starts again at 04:00. Run Script rewinds too, as a side effect of
rebuilding. Either is fine before a take.

> This used to be `absTime`, TouchDesigner's wall clock, and Run Script was the
> only rewind — `absTime` cannot be restarted, so the transport did nothing and
> the day ran on from wherever the clock had wandered to. If you have an old
> build open, the tell is that it never starts in silence.

The samples are the part that does not follow the timeline. The Audio File In
players are in Sequential play mode — they have to be, or every one of them
would snap back to its own start each time the timeline wrapped — and they
free-run at wall speed. So:

- **Pausing holds the day but not the sound.** The envelopes freeze; the beds
  keep ringing at whatever level they froze at. Fine for setting a fader,
  not something to do mid-take.
- **There is still nothing to render offline.** A non-realtime render would
  walk the envelopes correctly now, but the players would not keep step with
  it. Untested, and not worth testing at a sixty-second track length.

So: you play it once, in real time, and record what comes out. At `TRACK_S = 60`
that is a sixty-second wait. This is the honest trade for the tool choice — a
DAW would have given you an offline bounce, but not the live tweaking.

---

## Route A — BlackHole (records exactly what TD outputs)

A virtual audio device: TouchDesigner plays into it, ffmpeg records out of it.
Nothing is re-encoded and nothing else on the machine leaks in.

**One-time setup** (needs an admin password and a reboot):

```sh
brew install blackhole-2ch
```

Then, so you can still hear it while recording, make a device that goes to both
your speakers and BlackHole:

1. Open **Audio MIDI Setup** (`open -a "Audio MIDI Setup"`)
2. `+` bottom-left → **Create Multi-Output Device**
3. Tick **BlackHole 2ch** and your normal output (MacBook Pro Speakers)
4. Set BlackHole as the **Primary Device**, and tick *Drift Correction* on the
   other one
5. Rename it something like `TD + Speakers`

**Each time you export:**

1. In TouchDesigner, select the `out` node (Audio Device Out CHOP) and set its
   **Device** to `TD + Speakers`
2. Find the BlackHole input index — it moves, so check every time:

   ```sh
   ffmpeg -hide_banner -f avfoundation -list_devices true -i "" 2>&1 | sed -n '/audio devices/,$p'
   ```

3. Start recording. Give it a few seconds more than `TRACK_S`, then trim:

   ```sh
   cd pipeline/renders/sound
   ffmpeg -f avfoundation -i ":N" -t 65 -ar 48000 -ac 2 -c:a pcm_s16le raw_2026-08-06.wav
   ```

   (replace `N` with the BlackHole index)

4. In TouchDesigner, press **rewind** on the transport. The day starts at
   04:00 and the first bar or so is silence — that silence is your edit point
   in step 6. (**Run Script** on the build DAT does the same thing, and is what
   you want if you changed a gain and need the network rebuilt anyway.)
5. Wait for it to finish, `Ctrl-C` the ffmpeg.
6. Trim to the clean pass — find where the drone comes in and cut from there:

   ```sh
   ffmpeg -i raw_2026-08-06.wav -ss 2.0 -t 60 -c:a pcm_s16le 2026-08-06.wav
   ```

The ordering matters: start ffmpeg *before* you rewind, so the recording is
already running when the day begins.

---

## Route B — Movie File Out TOP (stays inside TouchDesigner, no reboot)

Worth knowing because it is the TouchDesigner-native answer and needs no driver
install, which matters if you don't want to reboot mid-assignment.

A Movie File Out TOP has an **Audio CHOP** parameter. Point it at `master`,
feed its video input something tiny (a Constant TOP at 32×32 — you are throwing
the picture away), set the file to `.mov`, and pulse Record for the length of
the piece. Then strip the video off:

```sh
ffmpeg -i out.mov -vn -c:a pcm_s16le 2026-08-06.wav
```

Same realtime constraint — recording it is still a live pass. The parameter is
named `Audio CHOP` in the UI; I have not verified its scripting name on
2025.33070, so wire this one by hand rather than adding it to the build script.

**Which to use:** A if you want the clean signal path and don't mind the reboot,
B if you want to stay in TouchDesigner. A is less fiddly once set up.

---

## Checking what you got

```sh
ffprobe -v error -show_entries format=duration -show_entries stream=sample_rate,channels \
        -of default=nw=1 2026-08-06.wav
ffmpeg -hide_banner -nostats -i 2026-08-06.wav -af volumedetect -f null /dev/null 2>&1 | grep volume
```

Want: 60.0 s, 48000, 2 channels, and a `max_volume` a little under 0 dB. If it
reads exactly `0.0 dB` you clipped — drop `MASTER_GAIN` and go again. The build
script predicts this number before you record, so they should agree.
