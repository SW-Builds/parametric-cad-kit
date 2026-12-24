"""Parametric mechanical parts.

Each part is described by a :class:`Part` holding its 3D mesh (for STL) and 2D
drawing geometry (for DXF), plus analytic checks where available. All
dimensions are millimetres.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .mesh import Mesh
from .shapes2d import circle, signed_area, slot, triangulate
from .solids import extrude, revolve

MATERIALS = {
    # name: (density g/cm^3, label)
    "mild-steel": (7.85, "Mild steel"),
    "stainless-304": (8.00, "304 stainless steel"),
    "aluminium-6061": (2.70, "6061 aluminium"),
    "hdpe": (0.95, "HDPE"),
}


def _pos(name: str, v: float, minimum: float = 0.0) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{name} must be a finite number")
    if v <= minimum:
        raise ValueError(f"{name} must be greater than {minimum} (got {v})")
    return float(v)


def _int(name: str, v: int, lo: int, hi: int) -> int:
    if isinstance(v, bool) or int(v) != v or not lo <= v <= hi:
        raise ValueError(f"{name} must be an integer from {lo} to {hi} (got {v})")
    return int(v)


@dataclass
class Drawing:
    """2D drawing primitives in millimetres."""

    polylines: list[tuple[list[tuple[float, float]], bool, str]] = field(default_factory=list)
    circles: list[tuple[float, float, float, str]] = field(default_factory=list)
    lines: list[tuple[float, float, float, float, str]] = field(default_factory=list)
    texts: list[tuple[float, float, float, str]] = field(default_factory=list)

    def polyline(self, pts, closed=True, layer="OUTLINE"):
        self.polylines.append((list(pts), closed, layer))

    def circle(self, x, y, r, layer="OUTLINE"):
        self.circles.append((x, y, r, layer))

    def line(self, x1, y1, x2, y2, layer="CENTER"):
        self.lines.append((x1, y1, x2, y2, layer))

    def text(self, x, y, h, s):
        self.texts.append((x, y, h, s))

    def center_mark(self, x, y, r, layer="CENTER"):
        e = r * 1.4
        self.line(x - e, y, x + e, y, layer)
        self.line(x, y - e, x, y + e, layer)


@dataclass
class Part:
    kind: str
    params: dict
    mesh: Mesh
    drawing: Drawing
    analytic_volume: float | None = None
    notes: list[str] = field(default_factory=list)


def _transform(mesh: Mesh, fn) -> Mesh:
    return Mesh([tuple(fn(p) for p in t) for t in mesh.triangles], mesh.name)  # type: ignore[misc]


def _title(d: Drawing, x: float, y: float, lines: list[str], h: float = 3.0) -> None:
    for i, s in enumerate(lines):
        d.text(x, y - i * h * 1.6, h, s)


# --------------------------------------------------------------------------- flange
def flange(
    outer_diameter: float = 120.0,
    bore_diameter: float = 50.0,
    thickness: float = 12.0,
    bolt_circle_diameter: float = 90.0,
    bolt_count: int = 6,
    bolt_hole_diameter: float = 11.0,
) -> Part:
    """Bolted mounting flange: annular plate with a bolt circle of through holes."""
    od = _pos("outer_diameter", outer_diameter)
    bore = _pos("bore_diameter", bore_diameter)
    t = _pos("thickness", thickness)
    bcd = _pos("bolt_circle_diameter", bolt_circle_diameter)
    n = _int("bolt_count", bolt_count, 2, 48)
    hd = _pos("bolt_hole_diameter", bolt_hole_diameter)
    if bore >= od:
        raise ValueError("bore_diameter must be smaller than outer_diameter")
    if bcd - hd <= bore or bcd + hd >= od:
        raise ValueError("bolt holes must lie between the bore and the outer edge (check bolt_circle_diameter / bolt_hole_diameter)")
    chord = bcd * math.sin(math.pi / n)
    if chord <= hd:
        raise ValueError("bolt holes overlap: reduce bolt_hole_diameter or bolt_count, or increase bolt_circle_diameter")

    holes_xy = [
        (bcd / 2 * math.cos(2 * math.pi * i / n + math.pi / n), bcd / 2 * math.sin(2 * math.pi * i / n + math.pi / n))
        for i in range(n)
    ]
    hole_polys = [circle(x, y, hd / 2) for x, y in holes_xy]
    mesh = extrude(circle(0, 0, od / 2), [circle(0, 0, bore / 2)] + hole_polys, thickness)
    mesh.name = "flange"

    d = Drawing()
    d.circle(0, 0, od / 2)
    d.circle(0, 0, bore / 2)
    d.circle(0, 0, bcd / 2, "CENTER")
    for x, y in holes_xy:
        d.circle(x, y, hd / 2)
        d.center_mark(x, y, hd / 2)
    d.center_mark(0, 0, od / 2 * 0.2)
    # side view (section-like outline) to the right
    sx = od * 0.75 + 15
    R, rb = od / 2, bore / 2
    d.polyline([(sx, -R), (sx + t, -R), (sx + t, R), (sx, R)])
    for rr in (rb, -rb):
        d.line(sx, rr, sx + t, rr, "HIDDEN")
    d.line(sx - 5, 0, sx + t + 5, 0)
    _title(d, -R, -R - 12, [
        "FLANGE",
        f"OD {od:g}  BORE {bore:g}  THK {t:g}",
        f"{n}x DIA {hd:g} ON BCD {bcd:g}",
        "ALL DIMENSIONS IN MM",
    ])

    vol = math.pi / 4 * (od ** 2 - bore ** 2 - n * hd ** 2) * t
    return Part(
        "flange",
        dict(outer_diameter=od, bore_diameter=bore, thickness=t, bolt_circle_diameter=bcd,
             bolt_count=n, bolt_hole_diameter=hd),
        mesh, d, vol,
        ["Bolt holes are equally spaced and clocked half a pitch from the horizontal axis."],
    )


# --------------------------------------------------------------------------- L-bracket
def l_bracket(
    leg_a: float = 80.0,
    leg_b: float = 60.0,
    width: float = 40.0,
    thickness: float = 6.0,
    hole_diameter: float = 6.6,
    slot_length: float = 18.0,
    slot_width: float = 6.6,
) -> Part:
    """Slotted L-bracket: base leg A with a slot, upright leg B with a round hole."""
    a = _pos("leg_a", leg_a)
    b = _pos("leg_b", leg_b)
    w = _pos("width", width)
    t = _pos("thickness", thickness)
    hd = _pos("hole_diameter", hole_diameter)
    sl = _pos("slot_length", slot_length)
    sw = _pos("slot_width", slot_width)
    if t >= a or t >= b:
        raise ValueError("thickness must be smaller than both legs")
    base_len = a - t  # free length of the base beyond the upright
    up_len = b - t
    if sl < sw:
        raise ValueError("slot_length must be at least slot_width")
    if sl + 2 * sw > base_len or sw * 3 > w:
        raise ValueError("slot does not fit on the base leg: reduce slot size or increase leg_a / width")
    if hd * 2 > up_len or hd * 3 > w:
        raise ValueError("hole does not fit on the upright leg: reduce hole_diameter or increase leg_b / width")

    # One manifold solid: base plate x in [0, a] plus upright x in [0, t], z in [t, b].
    # The base top face is split at x = t so the joint with the upright is shared cleanly.
    slot_cx = t + base_len / 2
    slot_poly = slot(slot_cx, w / 2, sl, sw, 0.0)
    if signed_area(slot_poly) > 0:
        slot_poly = slot_poly[::-1]
    tris = []

    def quad(p, q, r_, s_):
        tris.append((p, q, r_))
        tris.append((p, r_, s_))

    # Base bottom (z = 0), normal -z, with slot hole
    for p_, q_, r_ in triangulate([(0, 0), (t, 0), (a, 0), (a, w), (t, w), (0, w)], [slot_poly]):
        tris.append(((p_[0], p_[1], 0), (r_[0], r_[1], 0), (q_[0], q_[1], 0)))
    # Base top, free part x in [t, a] (z = t), normal +z, with slot hole
    for p_, q_, r_ in triangulate([(t, 0), (a, 0), (a, w), (t, w)], [slot_poly]):
        tris.append(((p_[0], p_[1], t), (q_[0], q_[1], t), (r_[0], r_[1], t)))
    # Slot walls through the base
    for i in range(len(slot_poly)):
        (x1, y1), (x2, y2) = slot_poly[i], slot_poly[(i + 1) % len(slot_poly)]
        quad((x1, y1, 0), (x2, y2, 0), (x2, y2, t), (x1, y1, t))
    # Base outer walls
    quad((a, 0, 0), (a, w, 0), (a, w, t), (a, 0, t))          # +x end
    # side walls are split at x = t to match the split of the base top face
    quad((a, w, 0), (t, w, 0), (t, w, t), (a, w, t))          # +y side
    quad((t, w, 0), (0, w, 0), (0, w, t), (t, w, t))
    quad((t, 0, 0), (a, 0, 0), (a, 0, t), (t, 0, t))          # -y side
    quad((0, 0, 0), (t, 0, 0), (t, 0, t), (0, 0, t))
    quad((0, w, 0), (0, 0, 0), (0, 0, t), (0, w, t))          # -x back of corner

    # Upright: profile in (y, z), extruded along x from 0 to t, hole along x.
    hole = circle(w / 2, t + up_len / 2, hd / 2)
    up = extrude([(0, t), (w, t), (w, b), (0, b)], [hole], t, plane="yz")
    # drop the underside of the upright: it coincides with the omitted part of the base top
    tris.extend(tri for tri in up.triangles if not all(abs(v[2] - t) < 1e-9 for v in tri))
    mesh = Mesh(tris, "l-bracket")

    d = Drawing()
    # Side profile of the L in (x, z)
    d.polyline([(0, 0), (a, 0), (a, t), (t, t), (t, b), (0, b)])
    # hole in upright seen from the side is hidden: show as hidden lines? show centre
    d.line(-3, t + up_len / 2, t + 3, t + up_len / 2)
    # Flat pattern-like views placed to the right: base footprint and upright face
    ox = a + 20
    d.polyline([(ox, 0), (ox + base_len, 0), (ox + base_len, w), (ox, w)])
    d.polyline(slot(ox + base_len / 2, w / 2, sl, sw), True)
    d.center_mark(ox + base_len / 2, w / 2, sw / 2)
    oy = w + 20
    d.polyline([(ox, oy), (ox + w, oy), (ox + w, oy + up_len), (ox, oy + up_len)])
    d.circle(ox + w / 2, oy + up_len / 2, hd / 2)
    d.center_mark(ox + w / 2, oy + up_len / 2, hd / 2)
    d.text(ox, -6, 3, "BASE LEG (TOP VIEW)")
    d.text(ox, oy + up_len + 3, 3, "UPRIGHT LEG (FACE VIEW)")
    _title(d, 0, -12, [
        "L-BRACKET",
        f"LEG A {a:g}  LEG B {b:g}  WIDTH {w:g}  THK {t:g}",
        f"SLOT {sl:g} x {sw:g}   HOLE DIA {hd:g}",
        "ALL DIMENSIONS IN MM",
    ])

    slot_area = (sl - sw) * sw + math.pi * sw ** 2 / 4
    vol = w * t * (a + b - t) - slot_area * t - math.pi * hd ** 2 / 4 * t
    return Part(
        "l-bracket",
        dict(leg_a=a, leg_b=b, width=w, thickness=t, hole_diameter=hd, slot_length=sl, slot_width=sw),
        mesh, d, vol,
        ["Inside corner is modelled sharp (no bend radius).", "Slot runs along the base leg; hole is centred on the upright leg."],
    )


# --------------------------------------------------------------------------- gear
def involute_gear_outline(teeth: int, module: float, pressure_angle_deg: float = 20.0, flank_points: int = 8,
                          tip_points: int = 3, root_points: int = 3) -> list[tuple[float, float]]:
    """Closed outline of a standard full-depth involute spur gear (no root fillet)."""
    z = teeth
    m = module
    alpha = math.radians(pressure_angle_deg)
    rp = m * z / 2
    rb = rp * math.cos(alpha)
    ra = rp + m
    rf = rp - 1.25 * m
    inv_a = math.tan(alpha) - alpha
    half_tooth = math.pi / (2 * z)  # half tooth angle at pitch circle
    r_start = max(rb, rf)

    def flank_angle(r: float) -> float:
        ar = math.acos(min(1.0, rb / r))
        return half_tooth + inv_a - (math.tan(ar) - ar)

    radii = [r_start + (ra - r_start) * i / flank_points for i in range(flank_points + 1)]
    pitch_angle = 2 * math.pi / z
    pts: list[tuple[float, float]] = []
    for k in range(z):
        c = k * pitch_angle  # tooth centre angle
        # root arc before the tooth (from previous tooth's end)
        start_root = c - pitch_angle / 2
        left_root = c - flank_angle(r_start) if r_start > rf else c - (half_tooth + inv_a)
        # radial line at root if root < base
        for i in range(root_points):
            ang = start_root + (left_root - start_root) * i / root_points
            pts.append((rf * math.cos(ang), rf * math.sin(ang)))
        if rf < rb:
            pts.append((rb * math.cos(left_root), rb * math.sin(left_root)))
        # left flank (lower angle side), going outward
        for r in radii:
            if r < rb:
                continue
            ang = c - flank_angle(r)
            pts.append((r * math.cos(ang), r * math.sin(ang)))
        tip_l = c - flank_angle(ra)
        tip_r = c + flank_angle(ra)
        for i in range(1, tip_points):
            ang = tip_l + (tip_r - tip_l) * i / tip_points
            pts.append((ra * math.cos(ang), ra * math.sin(ang)))
        # right flank, going inward
        for r in reversed(radii):
            if r < rb:
                continue
            ang = c + flank_angle(r)
            pts.append((r * math.cos(ang), r * math.sin(ang)))
        right_root = c + flank_angle(r_start) if r_start > rf else c + (half_tooth + inv_a)
        if rf < rb:
            pts.append((rb * math.cos(right_root), rb * math.sin(right_root)))
        end_root = c + pitch_angle / 2
        for i in range(1, root_points):
            ang = right_root + (end_root - right_root) * i / root_points
            pts.append((rf * math.cos(ang), rf * math.sin(ang)))
    return pts


def spur_gear(
    teeth: int = 20,
    module: float = 2.0,
    bore_diameter: float = 8.0,
    face_width: float = 10.0,
    pressure_angle: float = 20.0,
) -> Part:
    """Spur gear blank with standard full-depth involute teeth and a plain bore."""
    z = _int("teeth", teeth, 6, 200)
    m = _pos("module", module)
    bore = _pos("bore_diameter", bore_diameter)
    fw = _pos("face_width", face_width)
    pa = _pos("pressure_angle", pressure_angle)
    if not 14.0 <= pa <= 25.0:
        raise ValueError("pressure_angle must be between 14 and 25 degrees")
    rp = m * z / 2
    rf = rp - 1.25 * m
    ra = rp + m
    if rf <= 0 or bore / 2 >= rf - 0.5 * m:
        raise ValueError("bore_diameter is too large for this gear (must leave a rim under the tooth roots)")
    outline = involute_gear_outline(z, m, pa)
    outline = [q for i, q in enumerate(outline) if math.dist(q, outline[i - 1]) > 1e-9]
    mesh = extrude(outline, [circle(0, 0, bore / 2)], fw)
    mesh.name = "spur-gear"

    d = Drawing()
    d.polyline(outline)
    d.circle(0, 0, bore / 2)
    d.circle(0, 0, rp, "CENTER")
    d.center_mark(0, 0, bore / 2)
    sx = ra + 15
    d.polyline([(sx, -ra), (sx + fw, -ra), (sx + fw, ra), (sx, ra)])
    for rr in (bore / 2, -bore / 2):
        d.line(sx, rr, sx + fw, rr, "HIDDEN")
    d.line(sx - 5, 0, sx + fw + 5, 0)
    _title(d, -ra, -ra - 12, [
        "SPUR GEAR",
        f"TEETH {z}  MODULE {m:g}  PRESSURE ANGLE {pa:g}",
        f"PITCH DIA {2*rp:g}  TIP DIA {2*ra:g}  ROOT DIA {2*rf:g}",
        f"BORE {bore:g}  FACE WIDTH {fw:g}",
        "ALL DIMENSIONS IN MM",
    ])
    area = abs(signed_area(outline))
    # polygonised bore
    bore_area = abs(signed_area(circle(0, 0, bore / 2)))
    vol = (area - bore_area) * fw
    return Part(
        "spur-gear",
        dict(teeth=z, module=m, bore_diameter=bore, face_width=fw, pressure_angle=pa,
             pitch_diameter=2 * rp, tip_diameter=2 * ra, root_diameter=2 * rf),
        mesh, d, vol,
        ["Tooth flanks are true involutes; root fillets are omitted (sharp root).", "Plain bore without keyway."],
    )


# --------------------------------------------------------------------------- bushing
def stepped_bushing(
    flange_diameter: float = 30.0,
    flange_thickness: float = 4.0,
    body_diameter: float = 22.0,
    body_length: float = 20.0,
    bore_diameter: float = 12.0,
) -> Part:
    """Stepped bushing / spacer: flanged cylindrical bushing with a through bore."""
    fd = _pos("flange_diameter", flange_diameter)
    ft = _pos("flange_thickness", flange_thickness)
    bd = _pos("body_diameter", body_diameter)
    bl = _pos("body_length", body_length)
    bore = _pos("bore_diameter", bore_diameter)
    if bd >= fd:
        raise ValueError("body_diameter must be smaller than flange_diameter")
    if bore >= bd:
        raise ValueError("bore_diameter must be smaller than body_diameter")
    rf, rb, ri = fd / 2, bd / 2, bore / 2
    H = ft + bl
    # (radius, z) profile, flange at the bottom
    profile = [(ri, 0), (rf, 0), (rf, ft), (rb, ft), (rb, H), (ri, H)]
    mesh = revolve(profile)
    mesh.name = "stepped-bushing"

    d = Drawing()
    # axial section / side view: outline + hidden bore
    d.polyline([(-rf, 0), (rf, 0), (rf, ft), (rb, ft), (rb, H), (-rb, H), (-rb, ft), (-rf, ft)])
    d.line(-ri, 0, -ri, H, "HIDDEN")
    d.line(ri, 0, ri, H, "HIDDEN")
    d.line(0, -5, 0, H + 5)
    # end view to the right
    ox = rf + rb + 20
    d.circle(ox, H / 2, rf)
    d.circle(ox, H / 2, rb)
    d.circle(ox, H / 2, ri)
    d.center_mark(ox, H / 2, rf)
    _title(d, -rf, -14, [
        "STEPPED BUSHING",
        f"FLANGE DIA {fd:g} x {ft:g}   BODY DIA {bd:g} x {bl:g}",
        f"BORE DIA {bore:g}",
        "ALL DIMENSIONS IN MM",
    ])
    vol = math.pi * ((rf ** 2 - ri ** 2) * ft + (rb ** 2 - ri ** 2) * bl)
    return Part(
        "stepped-bushing",
        dict(flange_diameter=fd, flange_thickness=ft, body_diameter=bd, body_length=bl, bore_diameter=bore),
        mesh, d, vol, [],
    )


PART_BUILDERS = {
    "flange": flange,
    "l-bracket": l_bracket,
    "spur-gear": spur_gear,
    "stepped-bushing": stepped_bushing,
}


def make_part(kind: str, **params) -> Part:
    key = kind.lower().replace("_", "-")
    if key not in PART_BUILDERS:
        raise ValueError(f"unknown part {kind!r}; choose from {', '.join(PART_BUILDERS)}")
    clean = {k: v for k, v in params.items() if v is not None}
    return PART_BUILDERS[key](**clean)
