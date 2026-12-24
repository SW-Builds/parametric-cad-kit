"""Writers for ASCII STL, AutoCAD R12 DXF and JSON summaries (standard library only)."""

from __future__ import annotations

import json
import math
import struct

from .mesh import Mesh, cross, sub, unit
from .parts import MATERIALS, Drawing, Part


def stl_ascii(mesh: Mesh, name: str | None = None) -> str:
    """Serialise a mesh as ASCII STL."""
    label = (name or mesh.name or "part").replace(" ", "_")
    out = [f"solid {label}"]
    for a, b, c in mesh.triangles:
        n = unit(cross(sub(b, a), sub(c, a)))
        out.append("  facet normal " + " ".join(f"{v + 0.0:.6e}" for v in n))
        out.append("    outer loop")
        for p in (a, b, c):
            out.append(f"      vertex {p[0]:.6f} {p[1]:.6f} {p[2]:.6f}")
        out.append("    endloop")
        out.append("  endfacet")
    out.append(f"endsolid {label}")
    return "\n".join(out) + "\n"


def stl_binary(mesh: Mesh, name: str | None = None) -> bytes:
    """Serialise a mesh as binary STL."""
    header = f"parametric-cad-kit {name or mesh.name}".encode("ascii", "replace")[:80].ljust(80, b" ")
    buf = bytearray(header)
    buf += struct.pack("<I", len(mesh.triangles))
    for a, b, c in mesh.triangles:
        n = unit(cross(sub(b, a), sub(c, a)))
        buf += struct.pack("<12fH", *n, *a, *b, *c, 0)
    return bytes(buf)


_LAYERS = {"OUTLINE": 7, "HIDDEN": 8, "CENTER": 1, "TEXT": 3}


def dxf_r12(drawing: Drawing) -> str:
    """Serialise a :class:`Drawing` as an AutoCAD R12 (AC1009) ASCII DXF."""
    g: list[str] = []

    def add(*pairs):
        for code, value in pairs:
            g.append(str(code))
            g.append(str(value))

    add((0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1009"),
        (9, "$INSUNITS"), (70, 4), (9, "$MEASUREMENT"), (70, 1), (0, "ENDSEC"))
    add((0, "SECTION"), (2, "TABLES"))
    add((0, "TABLE"), (2, "LTYPE"), (70, 3))
    for lt, desc, pattern in (("CONTINUOUS", "Solid line", []), ("HIDDEN", "Hidden", [6.35, 3.175, -3.175]),
                              ("CENTER", "Center", [31.75, 19.05, -3.175, 3.175, -3.175])):
        add((0, "LTYPE"), (2, lt), (70, 0), (3, desc), (72, 65), (73, len(pattern)),
            (40, round(sum(abs(p) for p in pattern), 4)))
        for p in pattern:
            add((49, p))
    add((0, "ENDTAB"))
    add((0, "TABLE"), (2, "LAYER"), (70, len(_LAYERS)))
    for layer, color in _LAYERS.items():
        lt = layer if layer in ("HIDDEN", "CENTER") else "CONTINUOUS"
        add((0, "LAYER"), (2, layer), (70, 0), (62, color), (6, lt))
    add((0, "ENDTAB"), (0, "ENDSEC"))

    add((0, "SECTION"), (2, "ENTITIES"))
    for pts, closed, layer in drawing.polylines:
        add((0, "POLYLINE"), (8, layer), (66, 1), (70, 1 if closed else 0))
        for x, y in pts:
            add((0, "VERTEX"), (8, layer), (10, f"{x:.4f}"), (20, f"{y:.4f}"), (30, "0.0"))
        add((0, "SEQEND"), (8, layer))
    for x, y, r, layer in drawing.circles:
        add((0, "CIRCLE"), (8, layer), (10, f"{x:.4f}"), (20, f"{y:.4f}"), (30, "0.0"), (40, f"{r:.4f}"))
    for x1, y1, x2, y2, layer in drawing.lines:
        add((0, "LINE"), (8, layer), (10, f"{x1:.4f}"), (20, f"{y1:.4f}"), (30, "0.0"),
            (11, f"{x2:.4f}"), (21, f"{y2:.4f}"), (31, "0.0"))
    for x, y, h, s in drawing.texts:
        add((0, "TEXT"), (8, "TEXT"), (10, f"{x:.4f}"), (20, f"{y:.4f}"), (30, "0.0"), (40, f"{h:.4f}"), (1, s))
    add((0, "ENDSEC"), (0, "EOF"))
    return "\n".join(g) + "\n"


def mass_properties(part: Part, material: str = "mild-steel") -> dict:
    key = material.lower().strip()
    if key not in MATERIALS:
        raise ValueError(f"material must be one of {', '.join(MATERIALS)} (got {material!r})")
    density, label = MATERIALS[key]
    mesh = part.mesh
    vol = mesh.volume()
    return {
        "volume_mm3": round(vol, 2),
        "volume_cm3": round(vol / 1000, 3),
        "surface_area_mm2": round(mesh.surface_area(), 2),
        "bounding_box_mm": mesh.bounding_box(),
        "material": key,
        "material_label": label,
        "density_g_cm3": density,
        "mass_g": round(vol / 1000 * density, 2),
        "mass_all_materials_g": {k: round(vol / 1000 * d, 2) for k, (d, _) in MATERIALS.items()},
        "triangles": len(mesh.triangles),
        "watertight": mesh.is_closed(),
    }


def spec_summary(part: Part, material: str = "mild-steel", quantity: int = 1) -> dict:
    """JSON-serialisable spec / BOM summary for a part."""
    if quantity < 1:
        raise ValueError("quantity must be at least 1")
    props = mass_properties(part, material)
    return {
        "generator": "parametric-cad-kit",
        "part": part.kind,
        "units": "mm",
        "parameters": part.params,
        "properties": props,
        "bom": {
            "item": part.kind,
            "quantity": quantity,
            "material": props["material_label"],
            "unit_mass_g": props["mass_g"],
            "total_mass_g": round(props["mass_g"] * quantity, 2),
            "stock_envelope_mm": props["bounding_box_mm"]["size"],
        },
        "notes": part.notes,
    }


def spec_json(part: Part, material: str = "mild-steel", quantity: int = 1) -> str:
    return json.dumps(spec_summary(part, material, quantity), indent=2) + "\n"
