"""Builds the two animated profile headers, assets/header-night.svg and assets/header-paper.svg.

GitHub shows README images through an image proxy, so the SVGs carry everything they need:
no external fonts, no scripts, no remote files. Text is shaped with HarfBuzz and drawn as
paths, one shape per glyph, reused with <use>. Motion is plain CSS keyframes inside the SVG,
and it stops for people who ask their system for reduced motion.

Usage (fonts come from the Signal starter's node_modules):

    uv run -q --with uharfbuzz --with fonttools --with brotli python scripts/header.py \
        --fonts ../ReactVite-Template-V2/node_modules
"""

from __future__ import annotations

import argparse
import io
import math
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- the copy (all from README.md)

NAME = "Jordan Montée"
ROLE = "Growth Sales Engineer, GitGuardian"
FIELDS = "AI ENGINEERING & AGENTS / QUANTITATIVE RESEARCH"
NOW = "CURRENTLY POKING AT: MULTI-AGENT COORDINATION"
NEXT = "EVENTUALLY: DRONE SWARMS"
HANDLE = "ALIKELDEV"
WORDMARK = ("al", "ı", "kel")  # "alikel" with a dotless i: the dot is drawn in the signal colour

# ---------------------------------------------------------------- Signal tokens, per ground

# Violet is the house signal. Night uses the luminous violet everywhere; paper uses #6a45f0 for
# large marks (the orbit, the orb, the wordmark's dot) and the ink violet #5a35d6 for small text.
THEMES = {
    "night": dict(
        panel="#0b0a08", fg="#efeadf", fg2="#b9b3a6", fg3="#8d877b", fg4="#5f5a51",
        line="#27241e", grid="#efeadf", grid_a=0.05, index="#9b7bff",
        signal="#9b7bff", deep="#7351f2", arc_a=0.85, halo_a=0.32, far_a=0.22, orb_glow=0.5,
    ),
    "paper": dict(
        panel="#f2eee5", fg="#16150f", fg2="#57534a", fg3="#6f6a5c", fg4="#aaa395",
        line="#ddd6c7", grid="#16150f", grid_a=0.06, index="#5a35d6",
        signal="#6a45f0", deep="#5a35d6", arc_a=0.8, halo_a=0.18, far_a=0.32, orb_glow=0.3,
    ),
}

W, H = 830, 280
PX, PY, PW, PH = 14, 14, 802, 252  # the panel
PAD = 24
X0, X1 = PX + PAD, PX + PW - PAD

# The orbit in each layout: three points the arc passes through (it starts and ends outside the
# panel), the far arc's offset (0 for none), the orb's radius, the line width, seconds per pass and
# where along the arc the orb rests when motion is reduced.
ORBIT_W = ((512, 300), (640, 150), (836, 70), -26, 4.2, 1.3, 46, 0.46)
# On phones the dome rises from the bottom edge, passes ~19 units under the end of the job title
# (baseline y=204, ink ends near x=585) and leaves through the right edge at about y=171.
ORBIT_N = ((-20, 300), (560, 228), (860, 160), 0, 8, 2.6, 34, 0.78)


# ---------------------------------------------------------------- type as paths


class Face:
    def __init__(self, key: str, path: Path, variations: dict[str, float] | None = None):
        buf = io.BytesIO()
        tt = TTFont(path)
        tt.flavor = None  # woff2 in, plain sfnt out, which HarfBuzz reads
        tt.save(buf)
        face = hb.Face(hb.Blob(buf.getvalue()))
        self.font = hb.Font(face)
        if variations:
            self.font.set_variations(variations)
        self.upem = face.upem
        self.ascender = tt["OS/2"].sTypoAscender / face.upem
        self.key = key
        self.used: dict[int, str] = {}

    def stem_center(self, ch: str) -> float:
        """The horizontal centre of a single glyph's ink, in ems from its origin."""
        buf = hb.Buffer()
        buf.add_str(ch)
        buf.guess_segment_properties()
        hb.shape(self.font, buf)
        ext = self.font.get_glyph_extents(buf.glyph_infos[0].codepoint)
        return (ext.x_bearing + ext.width / 2) / self.upem

    def glyph(self, gid: int) -> str:
        """Returns the id of a glyph drawn at 100 units per em, baseline at y=0."""
        gid_ref = f"{self.key}{gid}"
        if gid not in self.used:
            pen = _Pen(100 / self.upem)
            self.font.draw_glyph_with_pen(gid, pen)
            self.used[gid] = pen.d()
        return gid_ref

    def defs(self) -> str:
        return "".join(f'<path id="{self.key}{g}" d="{d}"/>' for g, d in sorted(self.used.items()) if d)

    def run(self, text: str, size: float, tracking: float = 0.0):
        """Shapes text. Returns (inner svg in 100-unit space, advance width in px at `size`)."""
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.font, buf, {"kern": True, "liga": True})
        x = 0.0
        parts = []
        scale = 100 / self.upem
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            ref = self.glyph(info.codepoint)
            if self.used[info.codepoint]:
                gx = x + pos.x_offset * scale
                parts.append(f'<use href="#{ref}" x="{gx:.1f}"/>')
            x += pos.x_advance * scale + tracking * 100
        x -= tracking * 100  # no trailing space after the last letter
        return "".join(parts), x * size / 100


class _Pen:
    def __init__(self, s: float):
        self.s = s
        self.out: list[str] = []

    def _p(self, pt):
        return f"{_n(pt[0] * self.s)} {_n(-pt[1] * self.s)}"

    def moveTo(self, pt):
        self.out.append("M" + self._p(pt))

    def lineTo(self, pt):
        self.out.append("L" + self._p(pt))

    def qCurveTo(self, *pts):
        self.out.append("Q" + " ".join(self._p(p) for p in pts))

    def curveTo(self, *pts):
        self.out.append("C" + " ".join(self._p(p) for p in pts))

    def closePath(self):
        self.out.append("Z")

    def endPath(self):
        pass

    def d(self) -> str:
        return "".join(self.out)


def _n(v: float) -> str:
    s = f"{v:.1f}"
    s = s.rstrip("0").rstrip(".") if "." in s else s
    return "0" if s in ("-0", "") else s


def text(face: Face, s: str, x: float, y: float, size: float, fill: str, tracking=0.0, anchor="start", cls=""):
    inner, width = face.run(s, size, tracking)
    if anchor == "end":
        x -= width
    c = f' class="{cls}"' if cls else ""
    return f'<g{c} fill="{fill}" transform="translate({_n(x)} {_n(y)}) scale({size / 100:.4f})">{inner}</g>', width


def label(mono: Face, t: dict, index: str | None, s: str, x: float, y: float, size: float, fill: str, tracking=0.16, anchor="start", col: float | None = None):
    """The Signal label: a violet index, a gap, then mono caps. `col` pins where the words start,
    so stacked labels line up even when their sizes differ."""
    if index is None:
        return text(mono, s, x, y, size, fill, tracking, anchor)[0]
    if col is None:
        _, iw = mono.run(index + "  ", size, tracking)
        col = iw + tracking * size
    idx, _ = text(mono, index, x, y, size, t["index"], tracking)
    rest, _ = text(mono, s, x + col, y, size, fill, tracking)
    return idx + rest


# ---------------------------------------------------------------- instruments


def circle_through(p1, p2, p3):
    """The circle through three points, as (cx, cy, r)."""
    (x1, y1), (x2, y2), (x3, y3) = p1, p2, p3
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    ux = ((x1 * x1 + y1 * y1) * (y2 - y3) + (x2 * x2 + y2 * y2) * (y3 - y1) + (x3 * x3 + y3 * y3) * (y1 - y2)) / d
    uy = ((x1 * x1 + y1 * y1) * (x3 - x2) + (x2 * x2 + y2 * y2) * (x1 - x3) + (x3 * x3 + y3 * y3) * (x2 - x1)) / d
    return ux, uy, math.hypot(x1 - ux, y1 - uy)


def arc_d(p1, p3, r, sweep):
    """An SVG arc from p1 to p3 on a circle of radius r (the minor arc)."""
    return f"M{_n(p1[0])} {_n(p1[1])}A{_n(r)} {_n(r)} 0 0 {sweep} {_n(p3[0])} {_n(p3[1])}"


def orbit(t: dict, key: str, start, mid, end, far_off: float, orb_r: float, width: float, dur: float, rest: float):
    """The Signal orbit: a thin glowing arc through three points, a fainter arc beside it, and an
    orb drifting slowly along the main one. The path runs past the panel at both ends, so the orb
    enters and leaves out of sight (the panel clips it) and the loop never visibly jumps."""
    cx, cy, r = circle_through(start, mid, end)
    # which way round: the sign of the cross product of (start->mid) x (mid->end)
    cross = (mid[0] - start[0]) * (end[1] - mid[1]) - (mid[1] - start[1]) * (end[0] - mid[0])
    sweep = 1 if cross > 0 else 0
    d = arc_d(start, end, r, sweep)
    # the far arc: same centre, a little further out, and only its middle stretch
    rf = r + far_off
    a0 = math.atan2(start[1] - cy, start[0] - cx)
    a1 = math.atan2(end[1] - cy, end[0] - cx)
    if sweep == 1 and a1 < a0:
        a1 += 2 * math.pi
    if sweep == 0 and a1 > a0:
        a1 -= 2 * math.pi
    # it starts above the footer hairline, so it never crowds "EVENTUALLY: DRONE SWARMS"
    fa, fb = a0 + (a1 - a0) * 0.32, a0 + (a1 - a0) * 0.82
    fp1 = (cx + rf * math.cos(fa), cy + rf * math.sin(fa))
    fp2 = (cx + rf * math.cos(fb), cy + rf * math.sin(fb))
    far = ""
    if far_off:  # 0 leaves the far arc out
        far = (f'<path class="far" d="{arc_d(fp1, fp2, rf, sweep)}" fill="none" stroke="{t["signal"]}" stroke-opacity="{t["far_a"]}" '
               f'stroke-width="{_n(width * 0.7)}" stroke-dasharray="{_n(width * 3)} {_n(width * 4.5)}"/>')
    g = f"orbit-{key}"
    return (
        f'<linearGradient id="{g}" gradientUnits="userSpaceOnUse" x1="{_n(start[0])}" y1="{_n(start[1])}" x2="{_n(end[0])}" y2="{_n(end[1])}">'
        f'<stop offset=".08" stop-color="{t["signal"]}" stop-opacity="0"/>'
        f'<stop offset=".4" stop-color="{t["signal"]}" stop-opacity="{t["arc_a"]}"/>'
        f'<stop offset=".75" stop-color="{t["signal"]}" stop-opacity="{t["arc_a"] * 0.7:.2f}"/>'
        f'<stop offset=".97" stop-color="{t["signal"]}" stop-opacity="0"/></linearGradient>'
        f'<g class="trail">'
        f'<path d="{d}" pathLength="1" fill="none" stroke="url(#{g})" stroke-opacity="{t["halo_a"] / t["arc_a"]:.2f}" stroke-width="{_n(width * 5)}" filter="url(#soft)"/>'
        f'<path d="{d}" pathLength="1" fill="none" stroke="url(#{g})" stroke-width="{_n(width)}" stroke-linecap="round"/>'
        f'</g>'
        f'{far}'
        f'<g class="orb" style="offset-path:path(\'{d}\');offset-distance:{_n(rest * 100)}%;animation-duration:{dur}s;animation-delay:-{_n(dur * 0.3)}s">'
        f'<circle r="{_n(orb_r * 2.4)}" fill="{t["signal"]}" opacity="{t["orb_glow"]}" filter="url(#soft)"/>'
        f'<circle r="{_n(orb_r)}" fill="url(#orbfill)"/>'
        f'</g>'
    )


def wordmark(face: "Face", t: dict, x: float, y: float, size: float, anchor="start"):
    """Lowercase "alikel", the i's dot replaced by a violet orb, as the Signal Wordmark draws it:
    a dot 0.26em wide whose top sits 0.02em above the font's ascender line, centred on the i."""
    a, i, k = WORDMARK
    inner_a, wa = face.run(a, size, -0.03)
    inner_i, wi = face.run(i, size, -0.03)
    inner_k, wk = face.run(k, size, -0.03)
    track = -0.03 * size
    total = wa + track + wi + track + wk
    if anchor == "end":
        x -= total
    s = size / 100
    xi = x + wa + track
    xk = xi + wi + track
    dot_x = xi + face.stem_center(i) * size
    dot_y = y - (face.ascender + 0.02 - 0.13) * size
    dot_r = 0.13 * size
    return (
        f'<g fill="{t["fg"]}">'
        f'<g transform="translate({_n(x)} {_n(y)}) scale({s:.4f})">{inner_a}</g>'
        f'<g transform="translate({_n(xi)} {_n(y)}) scale({s:.4f})">{inner_i}</g>'
        f'<g transform="translate({_n(xk)} {_n(y)}) scale({s:.4f})">{inner_k}</g></g>'
        f'<circle cx="{_n(dot_x)}" cy="{_n(dot_y)}" r="{_n(dot_r * 2.2)}" fill="{t["signal"]}" opacity="{t["orb_glow"] * 0.8:.2f}" filter="url(#soft)"/>'
        f'<circle cx="{_n(dot_x)}" cy="{_n(dot_y)}" r="{_n(dot_r)}" fill="{t["signal"]}"/>'
    ), total


def marks(x, y, w, h, off, size, color):
    """Registration marks: corner ticks floating just outside a panel."""
    a, b = x - off, y - off
    c, d = x + w + off, y + h + off
    paths = [
        f"M{a} {b + size}V{b}H{a + size}",
        f"M{c - size} {b}H{c}V{b + size}",
        f"M{a} {d - size}V{d}H{a + size}",
        f"M{c - size} {d}H{c}V{d - size}",
    ]
    return f'<path d="{"".join(paths)}" fill="none" stroke="{color}" stroke-width="1" vector-effect="non-scaling-stroke"/>'


def grid(color, alpha, cell=28):
    lines = []
    x = PX + cell
    while x < PX + PW:
        lines.append(f"M{x} {PY}V{PY + PH}")
        x += cell
    y = PY + cell
    while y < PY + PH:
        lines.append(f"M{PX} {y}H{PX + PW}")
        y += cell
    return f'<path d="{"".join(lines)}" stroke="{color}" stroke-opacity="{alpha}" stroke-width="1" vector-effect="non-scaling-stroke" mask="url(#fade)"/>'


def hairline(x1, x2, y, color, cls="draw"):
    return f'<path class="{cls}" d="M{x1} {y}H{x2}" stroke="{color}" stroke-width="1" vector-effect="non-scaling-stroke"/>'


# ---------------------------------------------------------------- the header


def build(theme: str, fonts: Path) -> str:
    t = THEMES[theme]
    archivo_file = fonts / "@fontsource-variable/archivo/files/archivo-latin-wdth-normal.woff2"
    archivo = Face("a", archivo_file, {"wght": 640, "wdth": 125})
    brand = Face("b", archivo_file, {"wght": 760, "wdth": 100})  # the wordmark, as the Signal Wordmark sets it
    plain = Face("r", archivo_file, {"wght": 420, "wdth": 100})  # the job title, quiet on purpose
    mono = Face("m", fonts / "@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-500-normal.woff2")

    # ---- wide layout, for the README column (about 830 px)
    name_size = 56
    bar = 60
    COL = 34
    foot = 224

    wide = []
    # the clip sits on a still outer group, so the boot slide never shows the orbit below the panel
    wide.append(f'<g clip-path="url(#panel)"><g class="boot b2">{orbit(t, "w", *ORBIT_W)}</g></g>')
    wide.append(f'<g class="boot b0">{label(mono, t, "00", HANDLE, X0, 41.5, 11, t["fg3"], col=COL)}'
                f'{wordmark(brand, t, X1, 44, 20, anchor="end")[0]}</g>')
    wide.append(hairline(PX, PX + PW, bar, t["line"]))
    wide.append(f'<g class="boot b1">{text(archivo, NAME, X0 - 2, 140, name_size, t["fg"], -0.02)[0]}</g>')
    wide.append(f'<g class="boot b2">{text(plain, ROLE, X0 - 1, 175, 16, t["fg2"])[0]}</g>')
    wide.append(f'<g class="boot b3">{label(mono, t, "01", FIELDS, X0, 201, 11, t["fg3"], col=COL)}</g>')
    wide.append(hairline(PX, PX + PW, foot, t["line"], "draw d2"))
    wide.append(f'<g class="boot b4">{label(mono, t, "02", NOW, X0, 249, 11, t["fg3"], col=COL)}'
                f'{label(mono, t, None, NEXT, X1, 249, 11, t["fg3"], anchor="end")}</g>')
    wide.append(marks(PX, PY, PW, PH, 7, 9, t["fg4"]))

    # ---- narrow layout, for phones: the same image shown about 360 px wide
    # One SVG unit is ~0.43 px there, so everything is drawn larger.
    nlabel = 23
    NCOL = 58
    narrow = []
    narrow.append(f'<g clip-path="url(#panel)"><g class="boot b3">{orbit(t, "n", *ORBIT_N)}</g></g>')
    narrow.append(f'<g class="boot b0">{label(mono, t, "00", HANDLE, X0 + 2, 54, nlabel, t["fg3"], tracking=0.14, col=NCOL)}'
                  f'{wordmark(brand, t, X1, 59, 38, anchor="end")[0]}</g>')
    narrow.append(hairline(PX, PX + PW, 76, t["line"]))
    nsize = 78
    _, nw = archivo.run(NAME, nsize, -0.02)
    nsize = min(nsize, nsize * (X1 - X0 - 8) / nw)
    narrow.append(f'<g class="boot b1">{text(archivo, NAME, X0, 152, nsize, t["fg"], -0.02)[0]}</g>')
    narrow.append(f'<g class="boot b2">{text(plain, ROLE, X0 + 1, 204, 34, t["fg2"])[0]}</g>')
    narrow.append(marks(PX, PY, PW, PH, 10, 22, t["fg4"]))

    css = """
.n{display:none}
@media (max-width:700px){.w{display:none}.n{display:inline}}
.boot{animation:boot .9s cubic-bezier(.16,1,.3,1) both}
.b0{animation-delay:.1s}.b1{animation-delay:.28s}.b2{animation-delay:.46s}.b3{animation-delay:.58s}.b4{animation-delay:.74s}
.draw{transform-box:fill-box;transform-origin:0 50%;animation:draw 1.4s cubic-bezier(.16,1,.3,1) .12s both}
.d2{animation-delay:.6s}
.trail path{stroke-dasharray:1 1;animation:trail 2.6s cubic-bezier(.16,1,.3,1) .5s both}
.far{animation:fade 2.4s ease-out 1.2s both}
.orb{offset-rotate:0deg;animation:orb 1s linear infinite}
@keyframes boot{from{opacity:.2;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes draw{from{transform:scaleX(0)}to{transform:none}}
@keyframes trail{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
@keyframes fade{from{opacity:0}to{opacity:1}}
@keyframes orb{from{offset-distance:0%}to{offset-distance:100%}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
"""

    defs = (
        f"<style>{' '.join(css.split())}</style>"
        f'<radialGradient id="fadeg" cx=".5" cy="0" r="1" gradientTransform="matrix(.9 0 0 1.2 .05 0)"><stop offset=".25" stop-color="#fff"/><stop offset=".95" stop-color="#fff" stop-opacity="0"/></radialGradient>'
        f'<mask id="fade" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}"><rect x="{PX}" y="{PY}" width="{PW}" height="{PH}" fill="url(#fadeg)"/></mask>'
        f'<radialGradient id="orbfill" cx=".38" cy=".35" r=".65"><stop offset="0" stop-color="#fff" stop-opacity=".95"/>'
        f'<stop offset=".4" stop-color="{t["signal"]}"/><stop offset="1" stop-color="{t["deep"]}"/></radialGradient>'
        f'<filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3"/></filter>'
        f'<clipPath id="panel"><rect x="{PX}" y="{PY}" width="{PW}" height="{PH}" rx="14"/></clipPath>'
    )
    glyphs = archivo.defs() + brand.defs() + plain.defs() + mono.defs()

    title = f"{NAME}. Growth Sales Engineer, GitGuardian."
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t">'
        f'<title id="t">{title}</title>'
        f"<defs>{defs}{glyphs}</defs>"
        f'<rect x="{PX}" y="{PY}" width="{PW}" height="{PH}" rx="14" fill="{t["panel"]}"/>'
        f'<g clip-path="url(#panel)">{grid(t["grid"], t["grid_a"])}</g>'
        f'<g class="w">{"".join(wide)}</g>'
        f'<g class="n">{"".join(narrow)}</g>'
        f'<rect x="{PX}" y="{PY}" width="{PW}" height="{PH}" rx="14" fill="none" stroke="{t["line"]}" stroke-width="1" vector-effect="non-scaling-stroke"/>'
        f"</svg>\n"
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fonts", type=Path, required=True, help="a node_modules folder with the Signal fonts")
    args = ap.parse_args()
    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    for theme in THEMES:
        svg = build(theme, args.fonts)
        path = out / f"header-{theme}.svg"
        path.write_text(svg, encoding="utf-8", newline="\n")
        print(f"{path.relative_to(ROOT)}  {len(svg.encode()) / 1024:.1f} KB")


if __name__ == "__main__":
    main()
