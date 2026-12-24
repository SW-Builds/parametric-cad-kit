"""Triangle mesh container and mesh analysis (volume, area, bounding box).

Meshes are lists of triangles; each triangle is a tuple of three ``(x, y, z)``
vertices in millimetres, wound counter-clockwise when seen from outside.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

Vec = tuple[float, float, float]
Tri = tuple[Vec, Vec, Vec]


def sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a: Vec) -> float:
    return math.sqrt(dot(a, a))


def unit(a: Vec) -> Vec:
    n = norm(a)
    return (0.0, 0.0, 0.0) if n == 0 else (a[0] / n, a[1] / n, a[2] / n)


@dataclass
class Mesh:
    """A triangle soup representing one or more closed solids."""

    triangles: list[Tri] = field(default_factory=list)
    name: str = "part"

    def extend(self, other: "Mesh") -> "Mesh":
        self.triangles.extend(other.triangles)
        return self

    # -- analysis -----------------------------------------------------------
    def volume(self) -> float:
        """Enclosed volume (mm^3) via the divergence theorem (signed tetrahedra)."""
        v = 0.0
        for a, b, c in self.triangles:
            v += dot(a, cross(b, c))
        return abs(v) / 6.0

    def surface_area(self) -> float:
        """Total triangle area (mm^2)."""
        s = 0.0
        for a, b, c in self.triangles:
            s += 0.5 * norm(cross(sub(b, a), sub(c, a)))
        return s

    def bounding_box(self) -> dict:
        xs = [p[0] for t in self.triangles for p in t]
        ys = [p[1] for t in self.triangles for p in t]
        zs = [p[2] for t in self.triangles for p in t]
        mn = (min(xs), min(ys), min(zs))
        mx = (max(xs), max(ys), max(zs))
        return {
            "min": [round(v, 4) for v in mn],
            "max": [round(v, 4) for v in mx],
            "size": [round(mx[i] - mn[i], 4) for i in range(3)],
        }

    def is_closed(self, tol: int = 6) -> bool:
        """True if every directed edge is matched by the opposite edge (watertight, oriented)."""
        edges: dict = {}
        for tri in self.triangles:
            pts = [tuple(round(c, tol) for c in p) for p in tri]
            for i in range(3):
                e = (pts[i], pts[(i + 1) % 3])
                edges[e] = edges.get(e, 0) + 1
        for (a, b), n in edges.items():
            if n != 1 or edges.get((b, a), 0) != 1:
                return False
        return True

    def translated_to_origin(self) -> "Mesh":
        """Return a copy whose bounding-box minimum sits at (0, 0, 0)."""
        bb = self.bounding_box()
        dx, dy, dz = bb["min"]
        return Mesh(
            [tuple((p[0] - dx, p[1] - dy, p[2] - dz) for p in t) for t in self.triangles],  # type: ignore[misc]
            self.name,
        )
