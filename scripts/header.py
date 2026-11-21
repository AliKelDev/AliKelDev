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
ROLE = "GROWTH SALES ENGINEER, GITGUARDIAN"
FIELDS = "AI ENGINEERING & AGENTS / QUANTITATIVE RESEARCH"
APPROACH = "HANDS-ON, PRAGMATIC, PROBLEM-FOCUSED"
NOW = "CURRENTLY POKING AT: MULTI-AGENT COORDINATION"
NEXT = "EVENTUALLY: DRONE SWARMS"
HANDLE = "ALIKELDEV"

# ---------------------------------------------------------------- Signal tokens, per ground

THEMES = {
    "night": dict(
        panel="#0b0a08", sunken="#070605", fg="#efeadf", fg2="#b9b3a6", fg3="#8d877b", fg4="#5f5a51",
        line="#27241e", line2="#3a362d", grid="#efeadf", grid_a=0.05, index="#ff9a1f",
        trace="#ff9a1f", glow="#ff9a1f", glow_a=0.55, beam_a=0.16, ch="#8d877b", readout="#b9b3a6",
    ),
    "paper": dict(
        panel="#f2eee5", sunken="#e7e1d3", fg="#16150f", fg2="#57534a", fg3="#6f6a5c", fg4="#aaa395",
        line="#ddd6c7", line2="#cbc2af", grid="#16150f", grid_a=0.06, index="#9a5200",
        trace="#bd6500", glow="#e07f00", glow_a=0.35, beam_a=0.1, ch="#645f53", readout="#57534a",
    ),
}

W, H = 830, 280
PX, PY, PW, PH = 14, 14, 802, 252  # the panel
PAD = 24
X0, X1 = PX + PAD, PX + PW - PAD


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
        self.key = key
        self.used: dict[int, str] = {}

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
    """The Signal label: an amber index, a gap, then mono caps. `col` pins where the words start,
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


def trace_path(width: float, mid: float, amp: float, k_main: int, k_ripple: int, step=2.0) -> str:
    """Two tiled copies of a wave whose components all repeat every `width`, so it loops seamlessly."""
    pts = []
    x = 0.0
    while x <= width * 2 + 0.01:
        env = 0.62 + 0.38 * math.sin(2 * math.pi * x / width)
        y = mid + amp * env * math.sin(2 * math.pi * x * k_main / width) + amp * 0.25 * math.sin(2 * math.pi * x * k_ripple / width + 1.3)
        pts.append(f"{'M' if x == 0 else 'L'}{_n(x)} {_n(y)}")
        x += step
    return "".join(pts)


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
    archivo = Face("a", fonts / "@fontsource-variable/archivo/files/archivo-latin-wdth-normal.woff2", {"wght": 640, "wdth": 125})
    mono = Face("m", fonts / "@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-500-normal.woff2")
    pixel = Face("p", fonts / "@fontsource/vt323/files/vt323-latin-400-normal.woff2")

    # ---- wide layout, for the README column (about 830 px)
    name_size = 56
    _, name_w = archivo.run(NAME, name_size, -0.02)
    scope_x = max(X0 + name_w + 44, 560)
    scope_y, scope_h = 82, 122
    scope_w = X1 - scope_x
    bar = 60
    COL = 34
    foot = 224

    wide = []
    wide.append(f'<g class="boot b0">{label(mono, t, "00", HANDLE, X0, 41.5, 11, t["fg3"], col=COL)}'
                f'{label(mono, t, None, APPROACH, X1, 41.5, 11, t["fg3"], anchor="end")}</g>')
    wide.append(hairline(PX, PX + PW, bar, t["line"]))
    wide.append(f'<g class="boot b1">{text(archivo, NAME, X0 - 2, 140, name_size, t["fg"], -0.02)[0]}</g>')
    wide.append(f'<g class="boot b2">{label(mono, t, "01", ROLE, X0, 174, 12, t["fg2"], col=COL)}</g>')
    wide.append(f'<g class="boot b3">{label(mono, t, "02", FIELDS, X0, 197, 11, t["fg3"], col=COL)}</g>')

    # the scope
    k_main, k_ripple = 3, 11
    trace = trace_path(scope_w, scope_y + scope_h / 2, scope_h * 0.21, k_main, k_ripple)
    cols = "".join(f"M{_n(scope_x + scope_w * i / 8)} {scope_y}V{scope_y + scope_h}" for i in range(1, 8))
    rows = "".join(f"M{scope_x} {_n(scope_y + scope_h * i / 4)}H{scope_x + scope_w}" for i in (1, 3))
    wide.append(
        f'<g class="boot b2">'
        f'<clipPath id="scope"><rect x="{_n(scope_x)}" y="{scope_y}" width="{_n(scope_w)}" height="{scope_h}" rx="10"/></clipPath>'
        f'<g clip-path="url(#scope)">'
        f'<rect x="{_n(scope_x)}" y="{scope_y}" width="{_n(scope_w)}" height="{scope_h}" fill="{t["sunken"]}"/>'
        f'<path d="{cols}{rows}" stroke="{t["line"]}" stroke-width="1" vector-effect="non-scaling-stroke"/>'
        f'<path d="M{_n(scope_x)} {scope_y + scope_h / 2}H{_n(scope_x + scope_w)}" stroke="{t["line2"]}" stroke-width="1" vector-effect="non-scaling-stroke"/>'
        f'<g transform="translate({_n(scope_x)} 0)"><g class="run run-w" filter="url(#bloom)">'
        f'<path d="{trace}" fill="none" stroke="{t["trace"]}" stroke-width="1.6" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'
        f'</g></g>'
        f'<g transform="translate({_n(scope_x)} 0)"><rect class="beam beam-w" x="-70" y="{scope_y}" width="70" height="{scope_h}" fill="url(#beam)"/></g>'
        f'</g>'
        f'<rect x="{_n(scope_x)}" y="{scope_y}" width="{_n(scope_w)}" height="{scope_h}" rx="10" fill="none" stroke="{t["line"]}" stroke-width="1" vector-effect="non-scaling-stroke"/>'
        f'{label(mono, t, None, "CH", scope_x + 12, scope_y + 19, 8.5, t["ch"])}'
        f'{text(pixel, "01", scope_x + 33, scope_y + 20, 17, t["readout"])[0]}'
        f'</g>'
    )
    wide.append(hairline(PX, PX + PW, foot, t["line"], "draw d2"))
    wide.append(f'<g class="boot b4">{label(mono, t, "03", NOW, X0, 249, 11, t["fg3"], col=COL)}'
                f'{label(mono, t, None, NEXT, X1, 249, 11, t["fg3"], anchor="end")}</g>')
    wide.append(marks(PX, PY, PW, PH, 7, 9, t["fg4"]))

    # ---- narrow layout, for phones: the same image shown about 360 px wide
    # One SVG unit is ~0.43 px there, so everything is drawn larger.
    nlabel = 23
    NCOL = 58
    narrow = []
    narrow.append(f'<g class="boot b0">{label(mono, t, "00", HANDLE, X0 + 2, 52, nlabel, t["fg3"], tracking=0.14, col=NCOL)}</g>')
    narrow.append(hairline(PX, PX + PW, 76, t["line"]))
    nsize = 78
    _, nw = archivo.run(NAME, nsize, -0.02)
    nsize = min(nsize, nsize * (X1 - X0 - 8) / nw)
    narrow.append(f'<g class="boot b1">{text(archivo, NAME, X0, 152, nsize, t["fg"], -0.02)[0]}</g>')
    rsize = 24
    _, rw = mono.run(ROLE, rsize, 0.06)
    rw += NCOL
    rsize = min(rsize, rsize * (X1 - X0 - 8) / rw)
    narrow.append(f'<g class="boot b2">{label(mono, t, "01", ROLE, X0 + 2, 202, rsize, t["fg2"], tracking=0.06, col=NCOL * rsize / nlabel)}</g>')
    band_w = PW
    ntrace = trace_path(band_w, 241, 8, 5, 19, step=3)
    narrow.append(
        f'<g class="boot b3" clip-path="url(#panel)" mask="url(#edges)">'
        f'<g transform="translate({PX} 0)"><g class="run run-n" filter="url(#bloom)">'
        f'<path d="{ntrace}" fill="none" stroke="{t["trace"]}" stroke-width="1.5" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'
        f'</g></g></g>'
    )
    narrow.append(marks(PX, PY, PW, PH, 10, 22, t["fg4"]))

    css = f"""
.n{{display:none}}
@media (max-width:700px){{.w{{display:none}}.n{{display:inline}}}}
.boot{{animation:boot .9s cubic-bezier(.16,1,.3,1) both}}
.b0{{animation-delay:.1s}}.b1{{animation-delay:.28s}}.b2{{animation-delay:.46s}}.b3{{animation-delay:.58s}}.b4{{animation-delay:.74s}}
.draw{{transform-box:fill-box;transform-origin:0 50%;animation:draw 1.4s cubic-bezier(.16,1,.3,1) .12s both}}
.d2{{animation-delay:.6s}}
.run-w{{animation:run-w 7s linear infinite}}
.run-n{{animation:run-n 12s linear infinite}}
.beam-w{{animation:beam-w 6s cubic-bezier(.65,0,.35,1) infinite}}
@keyframes boot{{from{{opacity:.2;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
@keyframes draw{{from{{transform:scaleX(0)}}to{{transform:none}}}}
@keyframes run-w{{to{{transform:translateX(-{_n(scope_w)}px)}}}}
@keyframes run-n{{to{{transform:translateX(-{band_w}px)}}}}
@keyframes beam-w{{from{{transform:translateX(0)}}to{{transform:translateX({_n(scope_w + 70)}px)}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
"""

    defs = (
        f"<style>{' '.join(css.split())}</style>"
        f'<linearGradient id="beam" x1="0" x2="1"><stop offset="0" stop-color="{t["trace"]}" stop-opacity="0"/>'
        f'<stop offset=".85" stop-color="{t["trace"]}" stop-opacity="{t["beam_a"] / 2}"/><stop offset="1" stop-color="{t["trace"]}" stop-opacity="{t["beam_a"]}"/></linearGradient>'
        f'<radialGradient id="fadeg" cx=".5" cy="0" r="1" gradientTransform="matrix(.9 0 0 1.2 .05 0)"><stop offset=".25" stop-color="#fff"/><stop offset=".95" stop-color="#fff" stop-opacity="0"/></radialGradient>'
        f'<mask id="fade" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}"><rect x="{PX}" y="{PY}" width="{PW}" height="{PH}" fill="url(#fadeg)"/></mask>'
        f'<linearGradient id="edgeg" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".12" stop-color="#fff"/><stop offset=".88" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        f'<mask id="edges" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}"><rect x="{PX}" y="{PY}" width="{PW}" height="{PH}" fill="url(#edgeg)"/></mask>'
        f'<filter id="bloom" x="-5%" y="-40%" width="110%" height="180%" color-interpolation-filters="sRGB">'
        f'<feDropShadow dx="0" dy="0" stdDeviation="2" flood-color="{t["glow"]}" flood-opacity="{t["glow_a"]}"/></filter>'
        f'<clipPath id="panel"><rect x="{PX}" y="{PY}" width="{PW}" height="{PH}" rx="14"/></clipPath>'
    )
    glyphs = archivo.defs() + mono.defs() + pixel.defs()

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
