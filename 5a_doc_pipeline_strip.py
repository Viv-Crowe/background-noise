"""The pipeline strip for page 7 — logged event to sixty seconds of track.

A tall SVG (120 x 190 mm) meant to sit at the left of the sound spread with
sound_sheet.svg beside it. Width is set by W alone — every glyph is drawn
between BAND_L and BAND_R — so the strip can be re-proportioned in one edit.

Everything is real text and real vectors, so in Affinity you can select the
text and apply the document's Body / Caption styles without re-typing anything.

    uv run 5a_doc_pipeline_strip.py
    -> pipeline/renders/diagrams/pipeline_strip.svg
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# the document's three colours, nothing else

INK = "#1A1A1A"
ACCENT = "#DEE7CD"
CREAM = "#F2EDE4"

FONT = "Helvetica Neue, Helvetica, Arial, sans-serif"

# 10 units = 1 mm. W is the only width knob — the glyphs all scale from it.
# The current captions need at least 1133 (113 mm) to sit on one line each.
W = 1200
PANEL_H = 420
GAP = 75
PAD = 28

# the band every glyph draws into: y = 112 .. 222, x = BAND_L .. BAND_R
BAND_L = PAD
BAND_R = W - PAD
LABEL_R = 140  # row labels are right-aligned to here ("on a device" is 101 wide)
PLOT_L = 152  # ...so the plotted rows start here

# ---------------------------------------------------------------------------
# the stages, numbered from 1 by their position in this list

STAGES = [
    # {
    #     "title": "LOG",
    #     "tool": "ActivityWatch · Tasker",
    #     "lines": [
    #         "Phone unlocks, laptop active and idle,",
    #         "app in focus. Mental state is",
    #         "logged by hand, on an hourly form.",
    #     ],
    # },
    {
        "title": "PARSE",
        "tool": "Python",
        "lines": [
            "One row per minute: 1440 rows a day, starting at 04:00.",
            "Each minute is on or off for: at a screen · both",
            "devices at once · doomscrolling.",
        ],
    },
    {
        "title": "SMOOTH",
        "tool": "Python",
        "lines": [
            "A break under 3 minutes doesn't count. Each column is then read at a custom speed —",
            "rise is the time to get 63% of the way up to fade the sounds in and out.",
        ],
        "params": "drone 120/15 · static 10/5 · both 10/8 · doom 30/5",
    },
    {
        "title": "PLAY",
        "tool": "TouchDesigner",
        "lines": [
            "Four loops run the whole day; each envelope sets the",
            "gain on one — drone, static, slot machine.",
            "Unlocks fire on precise timestamps, round-robined over six",
            "voices, so they layer instead of cutting previous ones off.",
        ],
    },
    {
        "title": "MIX",
        "tool": "TouchDesigner",
        "lines": [
            "Summed, limited, and captured. "
            "24 hours from 04:00 plays as 60 seconds so one",
            "logged minute is 42 ms of track.",
        ],
    },
]


# ---------------------------------------------------------------------------
# glyphs. each returns svg drawn in the band y = 112 .. 222, x = BAND_L .. BAND_R


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ticks() was only used by glyph_log — commented out with it.
# def ticks(x0, x1, y_base, heights, width=3.5, colour=INK, opacity=1.0):
#     """A little barcode. heights is a list; they get spread across x0..x1."""
#     out = []
#     step = (x1 - x0) / max(len(heights) - 1, 1)
#     for i, h in enumerate(heights):
#         x = x0 + i * step
#         out.append(
#             f'<rect x="{x:.1f}" y="{y_base - h:.1f}" width="{width}" '
#             f'height="{h:.1f}" fill="{colour}" opacity="{opacity}"/>'
#         )
#     return "".join(out)


# def glyph_log():
#     """A phone and a laptop, throwing off two rows of events."""
#     o = []
#     # phone
#     o.append(
#         f'<rect x="28" y="120" width="46" height="86" rx="8" fill="none" '
#         f'stroke="{INK}" stroke-width="4"/>'
#     )
#     o.append(f'<rect x="43" y="130" width="16" height="4" rx="2" fill="{INK}"/>')
#     # laptop
#     o.append(
#         f'<rect x="96" y="132" width="94" height="60" rx="5" fill="none" '
#         f'stroke="{INK}" stroke-width="4"/>'
#     )
#     o.append(f'<rect x="86" y="198" width="114" height="8" rx="4" fill="{INK}"/>')
#     # the two event rows they produce
#     o.append(f'<line x1="228" y1="163" x2="832" y2="163" stroke="{INK}" '
#              f'stroke-width="1.5" opacity="0.25"/>')
#     unlocks = [0, 26, 26, 0, 26, 0, 0, 26, 26, 26, 0, 26, 0, 26, 26, 0, 26, 0,
#                26, 26, 0, 26, 0, 0, 26, 26, 0, 26, 26, 0]
#     o.append(ticks(232, 828, 158, [h for h in unlocks], 4, INK))
#     runs = [(0, 3), (5, 9), (12, 13), (16, 22), (24, 29)]
#     for a, b in runs:
#         x0 = 232 + a * (596 / 29)
#         x1 = 232 + b * (596 / 29)
#         o.append(
#             f'<rect x="{x0:.1f}" y="180" width="{x1 - x0:.1f}" height="22" '
#             f'rx="2" fill="{INK}" opacity="0.55"/>'
#         )
#     return "".join(o)


def glyph_parse():
    """The per-minute table: three binary rows on a grid."""
    o = []
    cols = 30
    rows = [
        (0, "on a device", [1, 1, 0, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 0,
                    1, 1, 1, 0, 1, 1, 1, 1, 0, 1]),
        (1, "both", [0, 1, 0, 0, 1, 0, 0, 0, 0, 1, 1, 0, 0, 1, 0, 0, 1, 0, 0, 0,
                     1, 1, 0, 0, 0, 1, 0, 0, 0, 0]),
        (2, "doom", [0, 0, 0, 0, 0, 1, 1, 0, 0, 0, 0, 0, 1, 1, 1, 0, 0, 0, 0, 0,
                     0, 0, 1, 0, 0, 0, 0, 1, 1, 0]),
    ]
    ch = 22
    x0 = PLOT_L
    pitch = (BAND_R - x0) / cols  # the grid fills the band, whatever W is
    cw = pitch - 5
    for r, label, vals in rows:
        y = 112 + r * (ch + 6)
        o.append(
            f'<text x="{LABEL_R}" y="{y + ch - 7}" font-family="{FONT}" '
            f'font-size="20" fill="{INK}" opacity="0.6" '
            f'text-anchor="end">{label}</text>'
        )
        for c in range(cols):
            x = x0 + c * pitch
            fill = INK if vals[c] else "none"
            op = "1" if vals[c] else "0.28"
            o.append(
                f'<rect x="{x:.1f}" y="{y}" width="{cw:.1f}" height="{ch}" rx="2" '
                f'fill="{fill}" stroke="{INK}" stroke-width="1.5" '
                f'opacity="{op}"/>'
            )
    o.append(
        f'<text x="{BAND_L}" y="216" font-family="{FONT}" font-size="19" '
        f'fill="{INK}" opacity="0.5">one column = one minute</text>'
    )
    return "".join(o)


def lag(mask, rise, fall, dt=1.0):
    """The same one-pole lag the sound uses. rise/fall are times to 63%."""
    import math

    out = []
    y = 0.0
    for v in mask:
        tau = rise if v > y else fall
        a = 1.0 - math.exp(-dt / max(tau, 1e-6))
        y += a * (v - y)
        out.append(y)
    return out


def glyph_smooth():
    """A gap getting filled, and the envelope that comes out of it."""
    o = []
    n = 120
    mask = [0.0] * n
    for a, b in [(10, 30), (34, 52), (56, 58), (66, 96)]:
        for i in range(a, b):
            mask[i] = 1.0
    # gap-closed version — the 34..52 run joins the one before it
    closed = list(mask)
    for i in range(30, 34):
        closed[i] = 1.0
    for i in range(52, 56):
        closed[i] = 1.0

    x0, x1 = BAND_L, BAND_R
    step = (x1 - x0) / n

    # raw, as logged
    for i, v in enumerate(mask):
        if v:
            o.append(
                f'<rect x="{x0 + i * step:.1f}" y="114" width="{step + 0.6:.1f}" '
                f'height="16" fill="{INK}" opacity="0.55"/>'
            )
    # the two filled gaps, called out in the accent
    for a, b in [(30, 34), (52, 56)]:
        o.append(
            f'<rect x="{x0 + a * step:.1f}" y="112" '
            f'width="{(b - a) * step:.1f}" height="20" fill="{ACCENT}" '
            f'stroke="{INK}" stroke-width="1.5"/>'
        )

    # envelope
    env = lag(closed, 9.0, 6.0)
    base, height = 216, 74
    pts = " ".join(
        f"{x0 + i * step:.1f},{base - v * height:.1f}" for i, v in enumerate(env)
    )
    o.append(
        f'<polygon points="{x0},{base} {pts} {x1},{base}" fill="{INK}" '
        f'opacity="0.14"/>'
    )
    o.append(
        f'<polyline points="{pts}" fill="none" stroke="{INK}" stroke-width="3.5" '
        f'stroke-linejoin="round"/>'
    )
    o.append(
        f'<line x1="{x0}" y1="{base}" x2="{x1}" y2="{base}" stroke="{INK}" '
        f'stroke-width="1.5" opacity="0.3"/>'
    )
    return "".join(o)


def glyph_play():
    """Four beds at four gains, plus the six one-shot voices."""
    o = []
    beds = [("drone", 0.86), ("noise", 0.34), ("static", 0.62),  ("slot", 0.5)]
    # the six voices sit against the right edge; the bars take what is left
    voice_l = BAND_R - 126  # 3 circles at r=17, spaced 46
    bar_w = voice_l - 40 - PLOT_L
    for i, (name, level) in enumerate(beds):
        y = 114 + i * 22
        o.append(
            f'<text x="{LABEL_R}" y="{y + 13}" font-family="{FONT}" '
            f'font-size="19" fill="{INK}" opacity="0.6" '
            f'text-anchor="end">{name}</text>'
        )
        o.append(
            f'<rect x="{PLOT_L}" y="{y}" width="{bar_w:.0f}" height="16" rx="3" '
            f'fill="{INK}" opacity="0.12"/>'
        )
        o.append(
            f'<rect x="{PLOT_L}" y="{y}" width="{bar_w * level:.0f}" height="16" '
            f'rx="3" fill="{INK}" opacity="0.75"/>'
        )
    # six unlock voices
    for v in range(6):
        cx = voice_l + 17 + (v % 3) * 46
        cy = 128 + (v // 3) * 46
        o.append(
            f'<circle cx="{cx}" cy="{cy}" r="17" fill="{ACCENT}" stroke="{INK}" '
            f'stroke-width="2.5"/>'
        )
    o.append(
        f'<text x="{BAND_R}" y="216" font-family="{FONT}" font-size="19" '
        f'fill="{INK}" opacity="0.5" text-anchor="end">6 unlock voices</text>'
    )
    return "".join(o)


def glyph_mix():
    """Everything converging, and the sixty seconds that come out."""
    o = []
    for i in range(5):
        y = 118 + i * 22
        o.append(
            f'<path d="M{BAND_L} {y} L 200 {y} Q 262 {y} 262 166 L 300 166" '
            f'fill="none" stroke="{INK}" stroke-width="3" opacity="0.45"/>'
        )
    o.append(
        f'<rect x="300" y="146" width="72" height="40" rx="4" fill="{ACCENT}" '
        f'stroke="{INK}" stroke-width="3"/>'
    )
    o.append(
        f'<text x="336" y="172" font-family="{FONT}" font-size="20" fill="{INK}" '
        f'text-anchor="middle">mix</text>'
    )
    o.append(
        f'<line x1="372" y1="166" x2="404" y2="166" stroke="{INK}" '
        f'stroke-width="3"/>'
    )
    # the track
    import math

    pts = []
    track_l = 408  # just clear of the mix box; the track runs out to the edge
    for i in range(101):
        t = i / 100
        x = track_l + t * (BAND_R - track_l)
        env = (
            0.25
            + 0.75 * math.sin(math.pi * min(t * 1.35, 1.0)) ** 1.4
            + 0.12 * math.sin(t * 34)
        )
        pts.append((x, 166 - env * 30, 166 + env * 30))
    top = " ".join(f"{x:.1f},{a:.1f}" for x, a, _ in pts)
    bot = " ".join(f"{x:.1f},{b:.1f}" for x, _, b in reversed(pts))
    o.append(f'<polygon points="{top} {bot}" fill="{INK}" opacity="0.7"/>')
    o.append(
        f'<text x="{track_l}" y="216" font-family="{FONT}" font-size="19" '
        f'fill="{INK}" opacity="0.5">04:00</text>'
    )
    o.append(
        f'<text x="{BAND_R}" y="216" font-family="{FONT}" font-size="19" '
        f'fill="{INK}" opacity="0.5" text-anchor="end">60 s later</text>'
    )
    return "".join(o)


GLYPHS = [glyph_parse, glyph_smooth, glyph_play, glyph_mix]  # glyph_log,


# ---------------------------------------------------------------------------


def panel(stage, glyph, y_top, n):
    o = [f'<g transform="translate(0 {y_top})">']
    o.append(f'<rect x="0" y="0" width="{W}" height="{PANEL_H}" fill="{CREAM}"/>')

    # number badge
    o.append(f'<rect x="{PAD}" y="14" width="76" height="76" fill="{ACCENT}"/>')
    o.append(
        f'<text x="{PAD + 38}" y="70" font-family="{FONT}" font-size="46" '
        f'font-weight="700" fill="{INK}" text-anchor="middle">{n}</text>'
    )

    # title + tool tag
    o.append(
        f'<text x="{PAD + 96}" y="70" font-family="{FONT}" font-size="42" '
        f'font-weight="700" fill="{INK}" letter-spacing="3">'
        f'{esc(stage["title"])}</text>'
    )
    o.append(
        f'<text x="{W - PAD}" y="70" font-family="{FONT}" font-size="26" '
        f'fill="{INK}" opacity="0.55" text-anchor="end">'
        f'{esc(stage["tool"])}</text>'
    )

    o.append(glyph())

    # caption
    for i, line in enumerate(stage["lines"]):
        o.append(
            f'<text x="{PAD}" y="{268 + i * 36}" font-family="{FONT}" '
            f'font-size="28" fill="{INK}" opacity="0.8">{esc(line)}</text>'
        )
    if stage.get("params"):
        y = 268 + len(stage["lines"]) * 36 + 6
        o.append(
            f'<rect x="{PAD - 8}" y="{y - 22}" width="{W - 2 * PAD + 16}" '
            f'height="32" fill="{ACCENT}" opacity="0.55"/>'
        )
        o.append(
            f'<text x="{PAD}" y="{y}" font-family="{FONT}" font-size="25" '
            f'fill="{INK}">{esc(stage["params"])}</text>'
        )

    o.append("</g>")
    return "".join(o)


def connector(y_top):
    cx = PAD + 38
    return (
        f'<g transform="translate(0 {y_top})">'
        f'<line x1="{cx}" y1="14" x2="{cx}" y2="46" stroke="{INK}" '
        f'stroke-width="4"/>'
        f'<polygon points="{cx - 12},46 {cx + 12},46 {cx},64" fill="{INK}"/>'
        f"</g>"
    )


def build():
    total = len(STAGES) * PANEL_H + (len(STAGES) - 1) * GAP
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W / 10:.0f}mm" '
        f'height="{total / 10:.0f}mm" viewBox="0 0 {W} {total}">',
        "<!-- 10 units = 1 mm. Text is live: select it in Affinity and apply "
        "the document Body / Caption styles. -->",
    ]
    y = 0
    for i, stage in enumerate(STAGES):
        out.append(panel(stage, GLYPHS[i], y, i + 1))
        y += PANEL_H
        if i < len(STAGES) - 1:
            out.append(connector(y))
            y += GAP
    out.append("</svg>")

    dest = Path(__file__).parent / "renders" / "diagrams" / "pipeline_strip.svg"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(out))
    print(f"wrote {dest}  ({W / 10:.0f} x {total / 10:.0f} mm)")
    return dest


if __name__ == "__main__":
    build()
