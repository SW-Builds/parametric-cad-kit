"""2D profile helpers: circles, slots, rounded rectangles and ear-clipping triangulation."""

from __future__ import annotations

import math

Pt = tuple[float, float]

CIRCLE_SEGMENTS = 72
ARC_SEGMENTS = 24


def circle(cx: float, cy: float, r: float, n: int = CIRCLE_SEGMENTS, start: float = 0.0) -> list[Pt]:
    """Counter-clockwise polygon approximating a circle."""
    return [
        (cx + r * math.cos(start + 2 * math.pi * i / n), cy + r * math.sin(start + 2 * math.pi * i / n))
        for i in range(n)
    ]


def slot(cx: float, cy: float, length: float, width: float, angle_deg: float = 0.0, n: int = ARC_SEGMENTS) -> list[Pt]:
    """Obround slot centred at (cx, cy); ``length`` is the overall end-to-end length."""
    if length < width:
        raise ValueError("slot length must be at least the slot width")
    r = width / 2
    half = (length - width) / 2
    pts: list[Pt] = []
    # right semicircle (from -90 to +90 deg), then left semicircle (90 to 270)
    for i in range(n + 1):
        a = -math.pi / 2 + math.pi * i / n
        pts.append((half + r * math.cos(a), r * math.sin(a)))
    for i in range(n + 1):
        a = math.pi / 2 + math.pi * i / n
        pts.append((-half + r * math.cos(a), r * math.sin(a)))
    ca, sa = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
    return [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]


def signed_area(poly: list[Pt]) -> float:
    a = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        a += x1 * y2 - x2 * y1
    return a / 2


def perimeter(poly: list[Pt]) -> float:
    return sum(math.dist(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly)))


def _cross(o: Pt, a: Pt, b: Pt) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _point_in_tri(p: Pt, a: Pt, b: Pt, c: Pt) -> bool:
    d1 = _cross(a, b, p)
    d2 = _cross(b, c, p)
    d3 = _cross(c, a, p)
    has_neg = d1 < 0 or d2 < 0 or d3 < 0
    has_pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (has_neg and has_pos)


def _bridge_holes(outer: list[Pt], holes: list[list[Pt]]) -> list[Pt]:
    """Merge holes (CW) into the outer loop (CCW) with bridge edges (Eberly's method, simplified)."""
    poly = list(outer)
    # process holes from right to left by their rightmost vertex
    holes_sorted = sorted(holes, key=lambda h: -max(p[0] for p in h))
    for hole in holes_sorted:
        m_idx = max(range(len(hole)), key=lambda i: hole[i][0])
        m = hole[m_idx]
        # cast a ray from M to +x and find closest intersection with polygon edges
        best_x = math.inf
        best_edge = -1
        n = len(poly)
        for i in range(n):
            a = poly[i]
            b = poly[(i + 1) % n]
            if (a[1] > m[1]) == (b[1] > m[1]):
                continue
            x = a[0] + (m[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if x >= m[0] and x < best_x:
                best_x = x
                best_edge = i
        if best_edge < 0:
            raise ValueError("hole lies outside the outer boundary")
        ip = (best_x, m[1])
        a = poly[best_edge]
        b = poly[(best_edge + 1) % n]
        # candidate visible vertex: endpoint of the hit edge with larger x
        p_idx = best_edge if a[0] > b[0] else (best_edge + 1) % n
        p = poly[p_idx]
        if p != ip:
            # look for reflex vertices inside triangle (M, IP, P) closer in angle to the ray
            best = None
            for i, v in enumerate(poly):
                if v == p or v == m:
                    continue
                if _cross(poly[i - 1], v, poly[(i + 1) % n]) >= 0:
                    continue  # convex vertex
                if _point_in_tri(v, m, ip, p):
                    ang = abs(v[1] - m[1]) / max(v[0] - m[0], 1e-12)
                    if best is None or ang < best[0]:
                        best = (ang, i)
            if best is not None:
                p_idx = best[1]
        # splice: ... P -> M ... around hole ... M -> P ...
        hole_loop = hole[m_idx:] + hole[:m_idx]
        merged = poly[: p_idx + 1] + hole_loop + [hole_loop[0]] + [poly[p_idx]] + poly[p_idx + 1 :]
        poly = merged
    return poly


def triangulate(outer: list[Pt], holes: list[list[Pt]] | None = None) -> list[tuple[Pt, Pt, Pt]]:
    """Triangulate a simple polygon with optional holes. Returns CCW triangles."""
    outer = _dedupe(outer)
    if signed_area(outer) < 0:
        outer = outer[::-1]
    hs = []
    for h in holes or []:
        h = _dedupe(h)
        if signed_area(h) > 0:
            h = h[::-1]
        hs.append(h)
    poly = _bridge_holes(outer, hs) if hs else outer
    return _ear_clip(poly)


def _dedupe(poly: list[Pt], eps: float = 1e-9) -> list[Pt]:
    out: list[Pt] = []
    for p in poly:
        if not out or math.dist(out[-1], p) > eps:
            out.append(p)
    if len(out) > 1 and math.dist(out[0], out[-1]) <= eps:
        out.pop()
    return out


def _ear_clip(poly: list[Pt]) -> list[tuple[Pt, Pt, Pt]]:
    idx = list(range(len(poly)))
    tris: list[tuple[Pt, Pt, Pt]] = []
    guard = 0
    while len(idx) > 3:
        guard += 1
        if guard > 10 * len(poly) ** 2:
            raise RuntimeError("triangulation failed (degenerate polygon)")
        ear_found = False
        n = len(idx)
        for k in range(n):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % n]
            a, b, c = poly[i0], poly[i1], poly[i2]
            cr = _cross(a, b, c)
            if cr < -1e-12:
                continue  # reflex
            if abs(cr) <= 1e-12:
                # collinear vertex: drop it
                del idx[k]
                ear_found = True
                break
            ok = True
            for j in idx:
                if j in (i0, i1, i2):
                    continue
                pnt = poly[j]
                # ignore vertices coincident with the ear corners (bridge duplicates)
                if pnt in (a, b, c):
                    continue
                if _point_in_tri(pnt, a, b, c) and _cross(a, b, pnt) >= 0 and _cross(b, c, pnt) >= 0 and _cross(c, a, pnt) >= 0:
                    # strictly inside?
                    if _cross(a, b, pnt) > 0 or _cross(b, c, pnt) > 0 or _cross(c, a, pnt) > 0:
                        ok = False
                        break
            if ok:
                tris.append((a, b, c))
                del idx[k]
                ear_found = True
                break
        if not ear_found:
            raise RuntimeError("triangulation failed (no ear found)")
    if len(idx) == 3:
        a, b, c = (poly[i] for i in idx)
        if abs(_cross(a, b, c)) > 1e-12:
            tris.append((a, b, c) if _cross(a, b, c) > 0 else (a, c, b))
    return tris
