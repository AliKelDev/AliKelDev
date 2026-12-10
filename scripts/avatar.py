"""Draws profile-picture options in the Signal style, as SVG then PNG (GitHub avatars are raster).

Everything is drawn, nothing generated: the K is Archivo shaped with HarfBuzz and turned into
paths, the orbits are arcs and ellipses, the orb is the header's orb. Avatars are shown in a
circle, so everything that matters stays inside the inscribed circle.

Usage:
    uv run -q --with uharfbuzz --with fonttools --with brotli --with playwright==1.64.1 \
        python scripts/avatar.py --fonts ../ReactVite-Template-V2/node_modules --out <dir>
"""

from __future__ import annotations

import argparse
import asyncio
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import header as h  # noqa: E402  (the header's type, palette and arc helpers)

S = 1000  # canvas
C = S / 2


def n(v: float) -> str:
    return h._n(v)


def defs(t: dict, glow: float) -> str:
    return (
        f'<radialGradient id="orbfill" cx=".38" cy=".35" r=".65"><stop offset="0" stop-color="#fff" stop-opacity=".95"/>'
        f'<stop offset=".4" stop-color="{t["signal"]}"/><stop offset="1" stop-color="{t["deep"]}"/></radialGradient>'
        f'<filter id="soft" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="{glow}"/></filter>'
        f'<filter id="haze" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="{glow * 3}"/></filter>'
        f'<radialGradient id="vig" cx=".5" cy=".46" r=".62"><stop offset=".55" stop-color="#000" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="#000" stop-opacity="{t.get("vig", .45)}"/></radialGradient>'
        f'<radialGradient id="gridfade" cx=".5" cy=".5" r=".5"><stop offset=".2" stop-color="#fff"/>'
        f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
        f'<mask id="gm" maskUnits="userSpaceOnUse" x="0" y="0" width="{S}" height="{S}"><rect width="{S}" height="{S}" fill="url(#gridfade)"/></mask>'
    )


def ground(t: dict, cell=50) -> str:
    lines = []
    x = cell
    while x < S:
        lines.append(f"M{x} 0V{S}M0 {x}H{S}")
        x += cell
    return (
        f'<rect width="{S}" height="{S}" fill="{t["panel"]}"/>'
        f'<path d="{"".join(lines)}" stroke="{t["grid"]}" stroke-opacity="{t["grid_a"] * 1.1:.3f}" stroke-width="1.4" mask="url(#gm)"/>'
    )


def orb(t: dict, x: float, y: float, r: float) -> str:
    return (
        f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r * 4.2)}" fill="{t["signal"]}" opacity="{t["orb_glow"] * .55:.2f}" filter="url(#haze)"/>'
        f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r * 2.1)}" fill="{t["signal"]}" opacity="{t["orb_glow"]:.2f}" filter="url(#soft)"/>'
        f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="url(#orbfill)"/>'
    )


def arc(t: dict, p1, p2, p3, width: float, gid: str, fade=(.06, .45, .8, .98)) -> tuple[str, tuple]:
    cx, cy, r = h.circle_through(p1, p2, p3)
    cross = (p2[0] - p1[0]) * (p3[1] - p2[1]) - (p2[1] - p1[1]) * (p3[0] - p2[0])
    sweep = 1 if cross > 0 else 0
    d = h.arc_d(p1, p3, r, sweep)
    a, b, c, e = fade
    g = (
        f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{n(p1[0])}" y1="{n(p1[1])}" x2="{n(p3[0])}" y2="{n(p3[1])}">'
        f'<stop offset="{a}" stop-color="{t["signal"]}" stop-opacity="0"/>'
        f'<stop offset="{b}" stop-color="{t["signal"]}" stop-opacity="{t["arc_a"]}"/>'
        f'<stop offset="{c}" stop-color="{t["signal"]}" stop-opacity="{t["arc_a"] * .7:.2f}"/>'
        f'<stop offset="{e}" stop-color="{t["signal"]}" stop-opacity="0"/></linearGradient>'
    )
    body = (
        f'<path d="{d}" fill="none" stroke="url(#{gid})" stroke-opacity="{t["halo_a"] / t["arc_a"]:.2f}" stroke-width="{n(width * 6)}" filter="url(#soft)"/>'
        f'<path d="{d}" fill="none" stroke="url(#{gid})" stroke-width="{n(width)}" stroke-linecap="round"/>'
    )
    return g + body, (cx, cy, r, sweep)


def point_on(circle, p1, p3, frac: float):
    cx, cy, r, sweep = circle
    a0 = math.atan2(p1[1] - cy, p1[0] - cx)
    a1 = math.atan2(p3[1] - cy, p3[0] - cx)
    if sweep == 1 and a1 < a0:
        a1 += 2 * math.pi
    if sweep == 0 and a1 > a0:
        a1 -= 2 * math.pi
    a = a0 + (a1 - a0) * frac
    return cx + r * math.cos(a), cy + r * math.sin(a)


def stars(t: dict, seed: int, count: int, avoid=None) -> str:
    rnd = random.Random(seed)
    out = []
    while len(out) < count:
        x, y = rnd.uniform(150, 850), rnd.uniform(150, 850)
        if math.hypot(x - C, y - C) > 400 or (avoid and avoid(x, y)):
            continue
        r = rnd.choice([1.6, 2, 2.4, 3.2])
        out.append(f'<circle cx="{n(x)}" cy="{n(y)}" r="{r}" fill="{t["fg"]}" opacity="{rnd.uniform(.25, .6):.2f}"/>')
    return "".join(out)


def svg(t: dict, inner: str, glow=9.0) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {S} {S}" width="{S}" height="{S}">'
        f"<defs>{defs(t, glow)}</defs>{ground(t)}{inner}"
        f'<rect width="{S}" height="{S}" fill="url(#vig)"/></svg>\n'
    )


def k_mark(face: h.Face, t: dict, size: float, cx: float, cy: float, fill: str) -> tuple[str, dict]:
    """The letter K centred on its ink (not its advance)."""
    import uharfbuzz as hb

    buf = hb.Buffer()
    buf.add_str("K")
    buf.guess_segment_properties()
    hb.shape(face.font, buf)
    gid = buf.glyph_infos[0].codepoint
    ext = face.font.get_glyph_extents(gid)
    s = size / face.upem
    ink_w, ink_h = ext.width * s, -ext.height * s
    x = cx - ext.x_bearing * s - ink_w / 2
    y = cy + ink_h / 2  # baseline: the ink's top sits ink_h above it
    inner, _ = face.run("K", size)
    box = dict(left=cx - ink_w / 2, right=cx + ink_w / 2, top=cy - ink_h / 2, bottom=cy + ink_h / 2)
    return f'<g fill="{fill}" transform="translate({n(x)} {n(y)}) scale({size / 100:.4f})">{inner}</g>', box


def option_orbit(t: dict) -> str:
    p1, p2, p3 = (-40, 930), (430, 470), (1060, 250)
    body, circ = arc(t, p1, p2, p3, 3.4, "o1")
    q1, q2, q3 = (-60, 990), (470, 540), (1080, 330)
    far, _ = arc(t, q1, q2, q3, 2.2, "o2", fade=(.25, .5, .7, .9))
    far = far.replace('stroke-linecap="round"', f'stroke-dasharray="7 11" stroke-opacity="{t["far_a"] * 1.6:.2f}"')
    ox, oy = point_on(circ, p1, p3, .54)
    return stars(t, 7, 9, avoid=lambda x, y: abs(y - (930 - (x + 40) * .6)) < 90) + far + body + orb(t, ox, oy, 15)


def option_k(face: h.Face, t: dict) -> str:
    k, box = k_mark(face, t, 640, C - 6, C + 8, t["fg"])
    p1, p2, p3 = (-40, 860), (480, 560), (1060, 330)
    body, circ = arc(t, p1, p2, p3, 3.2, "k1")
    # the orb rests where the i's dot would: above the K's upper arm, like the wordmark
    ox, oy = box["right"] - 18, box["top"] - 54
    return body + k + orb(t, ox, oy, 22)


def option_rings(t: dict) -> str:
    """Two orbits linked like the two rings of the current avatar, one passing over the other."""
    rx, ry, tilt = 330, 128, 30

    def ell(rot: float, gid: str, dash="") -> str:
        return (
            f'<ellipse cx="{C}" cy="{C}" rx="{rx}" ry="{ry}" transform="rotate({rot} {C} {C})" fill="none" '
            f'stroke="{t["signal"]}" stroke-opacity="{t["halo_a"]:.2f}" stroke-width="16" filter="url(#soft)"/>'
            f'<ellipse cx="{C}" cy="{C}" rx="{rx}" ry="{ry}" transform="rotate({rot} {C} {C})" fill="none" '
            f'stroke="{t["signal"]}" stroke-opacity="{t["arc_a"]}" stroke-width="3.2"{dash}/>'
        )

    def at(rot: float, ang: float):
        a, r = math.radians(ang), math.radians(rot)
        x, y = rx * math.cos(a), ry * math.sin(a)
        return C + x * math.cos(r) - y * math.sin(r), C + x * math.sin(r) + y * math.cos(r)

    # Where the rings cross, ring A passes over B at the two crossings on the vertical axis and
    # under it at the other two: that alternation is what makes them read as linked. A's parameter
    # angle at the vertical crossings: tan(a) = tan(90-tilt... ) solved below.
    a_cross = math.degrees(math.atan2(math.cos(math.radians(tilt)) * rx, math.sin(math.radians(tilt)) * ry))
    overs = []
    for i, ang in enumerate((a_cross, a_cross + 180)):
        x, y = at(tilt, ang)
        overs.append(
            # a short soft-edged mask, a thin dark gap to break B, then A's crisp line (no glow: a
            # clipped blur shows hard edges)
            f'<radialGradient id="og{i}"><stop offset=".55" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
            f'<mask id="over{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{S}" height="{S}"><circle cx="{n(x)}" cy="{n(y)}" r="34" fill="url(#og{i})"/></mask>'
            f'<g mask="url(#over{i})"><ellipse cx="{C}" cy="{C}" rx="{rx}" ry="{ry}" transform="rotate({tilt} {C} {C})" fill="none" '
            f'stroke="{t["panel"]}" stroke-width="13"/><ellipse cx="{C}" cy="{C}" rx="{rx}" ry="{ry}" transform="rotate({tilt} {C} {C})" fill="none" '
            f'stroke="{t["signal"]}" stroke-opacity="{t["arc_a"]}" stroke-width="3.2"/></g>'
        )
    a_over = "".join(overs)
    o1 = at(tilt, 196)
    o2 = at(-tilt, 20)
    return (
        stars(t, 3, 11, avoid=lambda x, y: math.hypot(x - C, y - C) < 120)
        + ell(tilt, "a") + ell(-tilt, "b") + a_over
        + orb(t, *o1, 14) + orb(t, *o2, 11)
        + f'<circle cx="{C}" cy="{C}" r="5" fill="{t["fg"]}" opacity=".7"/>'
    )


def option_k_signal(face: h.Face, t: dict) -> str:
    """The K as described on 10 Dec: one light source (the orb) that the letter knows about.

    Layers, back to front: a faint lamp behind the letter, the orbit (it passes behind the K, which
    is what gives depth), the orb's wide and tight halos (behind the K, so they never wash over
    it), the K itself pressed into the ground (inner shadow from above, a whisper of grain), the
    violet sheen the orb casts on the K (strongest at the upper arm's tip, gone by the stem), and
    last the orb's core, which never touches the letter.
    """
    kx, ky, ksize = C - 28, C + 10, 650
    k, box = k_mark(face, t, ksize, kx, ky, t["fg"])
    ox, oy, orb_r = box["right"] - 14, box["top"] - 66, 21

    # the orbit: enters bottom left, hides behind the K, brightest where it comes out, fades away
    p1, p2, p3 = (-60, 880), (470, 575), (1070, 330)
    cx, cy, r = h.circle_through(p1, p2, p3)
    cross = (p2[0] - p1[0]) * (p3[1] - p2[1]) - (p2[1] - p1[1]) * (p3[0] - p2[0])
    sweep = 1 if cross > 0 else 0
    d = h.arc_d(p1, p3, r, sweep)
    rf = r + 30
    a0, a1 = math.atan2(p1[1] - cy, p1[0] - cx), math.atan2(p3[1] - cy, p3[0] - cx)
    if sweep == 1 and a1 < a0:
        a1 += 2 * math.pi
    if sweep == 0 and a1 > a0:
        a1 -= 2 * math.pi
    fa, fb = a0 + (a1 - a0) * 0.58, a0 + (a1 - a0) * 0.9
    f1 = (cx + rf * math.cos(fa), cy + rf * math.sin(fa))
    f2 = (cx + rf * math.cos(fb), cy + rf * math.sin(fb))
    sig, deep = t["signal"], t["deep"]
    defs_ = (
        f'<radialGradient id="lamp" gradientUnits="userSpaceOnUse" cx="{n(kx)}" cy="{n(ky - 20)}" r="460">'
        f'<stop offset="0" stop-color="{t.get("lamp", "#241f1a")}" stop-opacity=".9"/><stop offset="1" stop-color="{t.get("lamp", "#241f1a")}" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="orbitg" gradientUnits="userSpaceOnUse" x1="{n(p1[0])}" y1="{n(p1[1])}" x2="{n(p3[0])}" y2="{n(p3[1])}">'
        f'<stop offset=".04" stop-color="{sig}" stop-opacity="0"/><stop offset=".3" stop-color="{sig}" stop-opacity=".38"/>'
        f'<stop offset=".72" stop-color="{sig}" stop-opacity=".95"/><stop offset=".86" stop-color="{sig}" stop-opacity=".55"/>'
        f'<stop offset=".99" stop-color="{sig}" stop-opacity="0"/></linearGradient>'
        f'<radialGradient id="sheen" gradientUnits="userSpaceOnUse" cx="{n(ox)}" cy="{n(oy)}" r="430">'
        f'<stop offset="0" stop-color="{sig}" stop-opacity="{t.get("sheen", .42)}"/><stop offset=".3" stop-color="{sig}" stop-opacity="{t.get("sheen", .42) * .45:.3f}"/>'
        f'<stop offset=".62" stop-color="{sig}" stop-opacity="0"/></radialGradient>'
        f'<mask id="kmask" maskUnits="userSpaceOnUse" x="0" y="0" width="{S}" height="{S}">{k.replace(t["fg"], "#fff", 1)}</mask>'
        # pressed into the ground: an inner shadow from above, and the edge softened by a hair
        f'<filter id="press" x="-10%" y="-10%" width="120%" height="120%">'
        f'<feGaussianBlur in="SourceGraphic" stdDeviation=".6" result="soft"/>'
        f'<feOffset in="SourceAlpha" dy="5" result="off"/><feGaussianBlur in="off" stdDeviation="4" result="blur"/>'
        f'<feComposite in="SourceAlpha" in2="blur" operator="out" result="rim"/>'
        f'<feFlood flood-color="#000" flood-opacity="{t.get("press", .32)}"/><feComposite in2="rim" operator="in" result="shade"/>'
        f'<feMerge><feMergeNode in="soft"/><feMergeNode in="shade"/></feMerge></filter>'
        # letterpress grain: monochrome noise, very faint, only inside the K (through kmask)
        f'<filter id="grain" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="11"/>'
        f'<feColorMatrix type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.2 .62"/></filter>'
        f'<filter id="wide" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="40"/></filter>'
    )
    orbit_body = (
        f'<path d="{d}" fill="none" stroke="url(#orbitg)" stroke-opacity=".55" stroke-width="20" filter="url(#soft)"/>'
        f'<path d="{d}" fill="none" stroke="url(#orbitg)" stroke-width="3.4" stroke-linecap="round"/>'
        f'<path d="{h.arc_d(f1, f2, rf, sweep)}" fill="none" stroke="{sig}" stroke-opacity="{t["far_a"] * 1.4:.2f}" stroke-width="2.2" stroke-dasharray="7 11"/>'
    )
    halos = (
        f'<circle cx="{n(ox)}" cy="{n(oy)}" r="{n(orb_r * 7)}" fill="{sig}" opacity="{t["orb_glow"] * .5:.2f}" filter="url(#wide)"/>'
        f'<circle cx="{n(ox)}" cy="{n(oy)}" r="{n(orb_r * 2.3)}" fill="{sig}" opacity="{t["orb_glow"] * .95:.2f}" filter="url(#soft)"/>'
    )
    core = (
        f'<circle cx="{n(ox)}" cy="{n(oy)}" r="{n(orb_r * 1.25)}" fill="{deep}" opacity=".35" filter="url(#soft)"/>'
        f'<circle cx="{n(ox)}" cy="{n(oy)}" r="{n(orb_r)}" fill="url(#orbfill)"/>'
    )
    k_pressed = f'<g filter="url(#press)">{k}</g>'
    grain = f'<rect width="{S}" height="{S}" filter="url(#grain)" mask="url(#kmask)" opacity="{t.get("grain", .3)}"/>'
    sheen = f'<rect width="{S}" height="{S}" fill="url(#sheen)" mask="url(#kmask)"/>'
    lamp = f'<rect width="{S}" height="{S}" fill="url(#lamp)"/>'
    return f"<defs>{defs_}</defs>{lamp}{orbit_body}{halos}{k_pressed}{grain}{sheen}{core}"


async def to_png(svgs: dict[str, Path], size: int = 1000):
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": size, "height": size})
        for name, path in svgs.items():
            await pg.goto(path.resolve().as_uri())
            await pg.wait_for_timeout(200)
            await pg.screenshot(path=str(path.with_suffix(".png")))
        await b.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonts", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    night, paper = dict(h.THEMES["night"]), dict(h.THEMES["paper"])
    paper["vig"] = .08
    archivo_file = args.fonts / "@fontsource-variable/archivo/files/archivo-latin-wdth-normal.woff2"

    def face():
        return h.Face("a", archivo_file, {"wght": 640, "wdth": 125})

    made = {}
    for name, t, build in (
        ("1-orbit", night, lambda t: svg(t, option_orbit(t))),
        ("2-k-night", night, lambda t: (lambda f: svg(t, f"<defs>{f[1].defs()}</defs>" + f[0]))((option_k(fc := face(), t), fc))),
        ("3-rings", night, lambda t: svg(t, option_rings(t))),
        ("4-k-paper", paper, lambda t: (lambda f: svg(t, f"<defs>{f[1].defs()}</defs>" + f[0]))((option_k(fc := face(), t), fc))),
        ("5-k-signal", night, lambda t: (lambda f: svg(t, f"<defs>{f[1].defs()}</defs>" + f[0], glow=10))((option_k_signal(fc := face(), t), fc))),
    ):
        path = args.out / f"avatar-{name}.svg"
        path.write_text(build(t), encoding="utf-8")
        made[name] = path
    asyncio.run(to_png(made))
    for p in made.values():
        print(p.with_suffix(".png"))


if __name__ == "__main__":
    main()
