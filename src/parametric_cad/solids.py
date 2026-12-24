"""Solid builders: extrusions of profiles with holes, and solids of revolution."""

from __future__ import annotations

import math

from .mesh import Mesh, Vec
from .shapes2d import Pt, circle, signed_area, triangulate

REVOLVE_SEGMENTS = 96


def _map_point(p: Pt, z: float, plane: str) -> Vec:
    x, y = p
    if plane == "xy":
        return (x, y, z)
    if plane == "xz":  # profile (u, v) = (x, z); extrusion along -y so orientation is kept
        return (x, -z, y)
    if plane == "yz":  # profile (u, v) = (y, z); extrusion along x
        return (z, x, y)
    raise ValueError("plane must be 'xy', 'xz' or 'yz'")


def extrude(
    outer: list[Pt],
    holes: list[list[Pt]] | None = None,
    height: float = 1.0,
    z0: float = 0.0,
    plane: str = "xy",
) -> Mesh:
    """Extrude a closed 2D profile with optional holes into a closed solid.

    ``plane`` selects how profile coordinates map to 3D:
    ``xy`` extrudes along +z, ``xz`` maps (u, v) -> (x, z) and extrudes along -y,
    ``yz`` maps (u, v) -> (y, z) and extrudes along +x.
    """
    holes = holes or []
    z1 = z0 + height
    tris = []
    outer_ccw = outer if signed_area(outer) > 0 else outer[::-1]
    holes_cw = [h if signed_area(h) < 0 else h[::-1] for h in holes]

    for a, b, c in triangulate(outer_ccw, holes_cw):
        top = (_map_point(a, z1, plane), _map_point(b, z1, plane), _map_point(c, z1, plane))
        bot = (_map_point(a, z0, plane), _map_point(c, z0, plane), _map_point(b, z0, plane))
        tris.append(top)
        tris.append(bot)

    def wall(loop: list[Pt]) -> None:
        n = len(loop)
        for i in range(n):
            p = loop[i]
            q = loop[(i + 1) % n]
            p0 = _map_point(p, z0, plane)
            q0 = _map_point(q, z0, plane)
            p1 = _map_point(p, z1, plane)
            q1 = _map_point(q, z1, plane)
            tris.append((p0, q0, q1))
            tris.append((p0, q1, p1))

    wall(outer_ccw)
    for h in holes_cw:
        wall(h)
    return Mesh(tris)


def revolve(profile: list[tuple[float, float]], segments: int = REVOLVE_SEGMENTS) -> Mesh:
    """Revolve a closed (radius, z) profile around the z axis.

    The profile must not cross the axis (radius >= 0). Profile orientation is
    normalised so the resulting solid has outward-facing triangles.
    """
    prof = list(profile)
    if signed_area(prof) < 0:
        prof = prof[::-1]
    if any(r < -1e-9 for r, _ in prof):
        raise ValueError("revolve profile radius must be >= 0")
    tris = []
    n = len(prof)

    def pt(r: float, z: float, k: int) -> Vec:
        a = 2 * math.pi * k / segments
        return (r * math.cos(a), r * math.sin(a), z)

    for i in range(n):
        r1, z1 = prof[i]
        r2, z2 = prof[(i + 1) % n]
        if abs(r1) < 1e-12 and abs(r2) < 1e-12:
            continue
        for k in range(segments):
            a1 = pt(r1, z1, k)
            a2 = pt(r1, z1, k + 1)
            b1 = pt(r2, z2, k)
            b2 = pt(r2, z2, k + 1)
            # profile is CCW in (r, z); outward normal points to the right of travel
            if abs(r1) < 1e-12:
                tris.append((a1, b2, b1))
            elif abs(r2) < 1e-12:
                tris.append((a1, a2, b1))
            else:
                tris.append((a1, b2, b1))
                tris.append((a1, a2, b2))
    return Mesh(tris)


def ring(cx: float, cy: float, r: float) -> list[Pt]:
    return circle(cx, cy, r)
