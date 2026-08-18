# pipeline

Every script that turns the logged days into the piece. Run them in the order
below — the number in the filename *is* the run order.

## The naming rule

A filename starting with a digit is **something you run**. A filename without
one is a **shared module** the numbered scripts import. Python identifiers
can't start with a digit, so anything imported by name has to stay unnumbered —
that constraint is doing useful work here, and the split is honest:

| file | run it? | imported by |
| --- | --- | --- |
| `parse_manual_data.py` | for a summary | 8 scripts |
| `parse_laptop_activity.py` | for a summary | `2d`, `4a` |
| `parse_phone_sessions.py` | to write the sessions CSV | `2c` |

`5a_doc_envelope_stages.py` needs `4a_compose_sound.py`, which *is* numbered —
it loads it through `importlib` and says so at the import.

## Stage 1 — collection

Raw exports become tidy CSVs. Sources live in `raw_data/`.

```
parse_manual_data.py        raw_data.md            -> Entry objects (the spine)
parse_laptop_activity.py    aw-laptop-data1.csv    -> events, minute grids
1a_parse_phone.py           aw-jelly-star.json     -> jelly_star_data.csv
                                                      jelly_star_unlocks.csv
parse_phone_sessions.py     aw-jelly-star.json     -> jelly_star_sessions.csv
```

The two phone parsers read the same export and used to write the same file,
whichever ran last winning. They now write separate CSVs. Their row builders
(`app_rows` and `to_rows`) are still line-for-line equivalent — worth merging
if either one changes.

## What is in the repo, and what isn't

`raw_data.md` — the manual check-in log — is tracked. Everything under
`raw_data/` is not: the ActivityWatch laptop export carries a `title` column
that leaks document names, URLs and message subjects, and the phone JSON and
`jelly_star_*.csv` timelines record which app was open minute by minute.
`security-register.md` sets the rule: ship derived metrics, never the source.

So a fresh clone can run the manual-data half of the pipeline — stages 2a, 2b
and 3 — straight away. Stages 2c, 2d and 4 need the activity exports put back
into `raw_data/` by hand. The derived signals in `renders/sound/` are tracked;
they are envelope levels and unlock offsets, with no app names in them.

## Stage 2 — processing

Plots that describe the logged data. Nothing downstream depends on them.

```
2a_plot_coverage.py         -> renders/coverage.{md,png,svg}
2b_plot_day_timeseries.py   -> renders/manual_data/
2c_plot_phone_activity.py   -> renders/phone_activity.{png,svg}
2d_plot_switch_rate.py      -> renders/switch_rate.{png,svg}
```

## Stage 3 — fabrication

```
3a_draw_circles.py          -> renders/day_circles.{png,svg}
                               renders/lines/<design>_<date>.svg
                               renders/template_<date>.svg   (print at 100%)
```

## Stage 4 — sound

`4d` is one-time asset prep; run it before `4b` but it's independent of `4a`.

```
4d_conform_samples.py       sounds/       -> sounds/td/     (48k stereo)
4a_compose_sound.py         stage-1 CSVs  -> renders/sound/*.csv
4b_touchdesigner_build.py   paste into a Text DAT in TouchDesigner
4e_td_probe.py              same — a debug helper for inspecting the network
4c_plot_sound_sheet.py      renders/sound/ -> renders/sound/sound_sheet.{png,svg}
```

## Stage 5 — documentation

Diagrams for the report. These explain the method rather than showing data,
which is why they're separated from the stage-2 plots.

```
5a_doc_envelope_stages.py   -> renders/diagrams/envelope_stages.{png,svg}
5b_doc_bending.py           -> renders/diagrams/bending.{png,svg}
5c_doc_sine_wave.py         -> renders/diagrams/sine_diagram.{png,svg}
```

`_doc_pipeline_strip.py` also lives here but is kept out of the repo, so it
carries no number and sits outside the run order. It is self-contained — it
draws the strip from constants in its own file and reads nothing the other
stages produce, so its absence breaks nothing.

## A note on the near-duplicates

`close_gaps` / `lag` / `slew` appear in `4a`, `4c` and `_doc_pipeline_strip` and look like
copy-paste. They aren't: `4a` edits run-lengths, `4c` mirrors TouchDesigner's
blur-then-threshold nodes, and the strip is a dependency-free version for the
diagram. Collapsing them would change the output. Each says so in its
docstring.
