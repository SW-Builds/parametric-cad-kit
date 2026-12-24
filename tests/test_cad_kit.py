"""Tests for parametric-cad-kit (unittest, standard library only)."""

import io
import json
import math
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from parametric_cad import (  # noqa: E402
    MATERIALS, dxf_r12, flange, l_bracket, make_part, spec_summary, spur_gear,
    stepped_bushing, stl_ascii, stl_binary,
)
from parametric_cad.cli import main  # noqa: E402

PARTS = {
    "flange": flange,
    "l-bracket": l_bracket,
    "spur-gear": spur_gear,
    "stepped-bushing": stepped_bushing,
}


def parse_ascii_stl(text):
    """Minimal ASCII STL parser; returns list of triangles. Raises on malformed input."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines[0].startswith("solid ") or not lines[-1].startswith("endsolid "):
        raise ValueError("bad STL header/footer")
    tris, i = [], 1
    while i < len(lines) - 1:
        if not lines[i].startswith("facet normal "):
            raise ValueError("expected facet")
        normal = [float(x) for x in lines[i].split()[2:]]
        if len(normal) != 3 or lines[i + 1] != "outer loop":
            raise ValueError("bad facet")
        verts = []
        for k in range(3):
            parts = lines[i + 2 + k].split()
            if parts[0] != "vertex" or len(parts) != 4:
                raise ValueError("bad vertex")
            verts.append(tuple(float(x) for x in parts[1:]))
        if lines[i + 5] != "endloop" or lines[i + 6] != "endfacet":
            raise ValueError("bad facet end")
        tris.append((normal, verts))
        i += 7
    return tris


def dxf_pairs(text):
    lines = text.splitlines()
    if len(lines) % 2:
        raise ValueError("DXF must have code/value pairs")
    return [(int(lines[i]), lines[i + 1]) for i in range(0, len(lines), 2)]


class TestSTL(unittest.TestCase):
    def test_ascii_stl_structure(self):
        for name, fn in PARTS.items():
            with self.subTest(part=name):
                mesh = fn().mesh
                tris = parse_ascii_stl(stl_ascii(mesh, name))
                self.assertEqual(len(tris), len(mesh.triangles))
                self.assertGreater(len(tris), 100)
                for normal, verts in tris:
                    self.assertAlmostEqual(math.sqrt(sum(c * c for c in normal)), 1.0, places=4)
                    # normal agrees with winding
                    a, b, c = verts
                    u = [b[i] - a[i] for i in range(3)]
                    v = [c[i] - a[i] for i in range(3)]
                    cr = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
                    self.assertGreaterEqual(sum(cr[i] * normal[i] for i in range(3)), -1e-6)

    def test_binary_stl(self):
        mesh = flange().mesh
        data = stl_binary(mesh)
        count = struct.unpack("<I", data[80:84])[0]
        self.assertEqual(count, len(mesh.triangles))
        self.assertEqual(len(data), 84 + 50 * count)

    def test_meshes_are_watertight(self):
        for name, fn in PARTS.items():
            with self.subTest(part=name):
                self.assertTrue(fn().mesh.is_closed())


class TestDXF(unittest.TestCase):
    def test_dxf_sections_and_entities(self):
        for name, fn in PARTS.items():
            with self.subTest(part=name):
                pairs = dxf_pairs(dxf_r12(fn().drawing))
                self.assertEqual(pairs[-1], (0, "EOF"))
                sections = [pairs[i + 1][1] for i, p in enumerate(pairs) if p == (0, "SECTION")]
                self.assertEqual(sections, ["HEADER", "TABLES", "ENTITIES"])
                self.assertIn((1, "AC1009"), pairs)
                start = pairs.index((2, "ENTITIES"))
                kinds = [v for c, v in pairs[start:] if c == 0 and v != "ENDSEC"]
                self.assertTrue({"POLYLINE", "CIRCLE", "LINE"} & set(kinds) or "POLYLINE" in kinds)
                self.assertEqual(kinds.count("POLYLINE"), kinds.count("SEQEND"))
                self.assertGreater(kinds.count("POLYLINE") + kinds.count("CIRCLE"), 0)
                # every POLYLINE has vertices
                self.assertGreater(kinds.count("VERTEX"), 0)

    def test_flange_has_expected_circles(self):
        pairs = dxf_pairs(dxf_r12(flange(bolt_count=6).drawing))
        circles = sum(1 for c, v in pairs if c == 0 and v == "CIRCLE")
        self.assertEqual(circles, 6 + 3)  # bolt holes + OD + bore + bolt circle


class TestProperties(unittest.TestCase):
    def test_volume_matches_analytic(self):
        for name, fn in PARTS.items():
            with self.subTest(part=name):
                p = fn()
                self.assertAlmostEqual(p.mesh.volume(), p.analytic_volume, delta=0.005 * p.analytic_volume)

    def test_flange_exact_volume_polygon(self):
        p = flange(outer_diameter=100, bore_diameter=40, thickness=10, bolt_circle_diameter=70,
                   bolt_count=4, bolt_hole_diameter=10)
        # polygonised circles slightly underestimate area; allow 0.5 %
        self.assertAlmostEqual(p.mesh.volume(), p.analytic_volume, delta=0.005 * p.analytic_volume)
        bb = p.mesh.bounding_box()["size"]
        self.assertAlmostEqual(bb[0], 100, places=3)
        self.assertAlmostEqual(bb[2], 10, places=6)

    def test_mass_by_material(self):
        p = stepped_bushing()
        vol_cm3 = p.mesh.volume() / 1000
        for mat, (dens, _) in MATERIALS.items():
            s = spec_summary(p, mat)
            self.assertAlmostEqual(s["properties"]["mass_g"], vol_cm3 * dens, places=1)
        self.assertEqual(set(spec_summary(p)["properties"]["mass_all_materials_g"]), set(MATERIALS))

    def test_scaling_volume(self):
        a = stepped_bushing().mesh.volume()
        b = stepped_bushing(flange_thickness=8.0).mesh.volume()
        self.assertGreater(b, a)

    def test_gear_dimensions(self):
        p = spur_gear(teeth=20, module=2)
        self.assertEqual(p.params["pitch_diameter"], 40)
        self.assertEqual(p.params["tip_diameter"], 44)
        self.assertEqual(p.params["root_diameter"], 35)
        self.assertAlmostEqual(p.mesh.bounding_box()["size"][2], 10, places=6)

    def test_invalid_inputs(self):
        bad = [
            lambda: flange(bore_diameter=200),
            lambda: flange(bolt_count=1),
            lambda: flange(bolt_circle_diameter=55),
            lambda: l_bracket(thickness=100),
            lambda: l_bracket(slot_length=2, slot_width=6),
            lambda: spur_gear(teeth=5),
            lambda: spur_gear(bore_diameter=60),
            lambda: stepped_bushing(bore_diameter=25),
            lambda: stepped_bushing(body_diameter=40),
            lambda: make_part("widget"),
            lambda: spec_summary(flange(), "unobtainium"),
        ]
        for f in bad:
            with self.assertRaises(ValueError):
                f()


class TestCLI(unittest.TestCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_cli_generates_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in PARTS:
                code, out, err = self.run_cli(name, "-o", tmp, "--material", "aluminium-6061")
                self.assertEqual(code, 0, err)
                for ext in ("stl", "dxf", "json"):
                    self.assertTrue((Path(tmp) / f"{name}.{ext}").exists())
                parse_ascii_stl((Path(tmp) / f"{name}.stl").read_text())
                dxf_pairs((Path(tmp) / f"{name}.dxf").read_text())
                data = json.loads((Path(tmp) / f"{name}.json").read_text())
                self.assertEqual(data["part"], name)
                self.assertEqual(data["properties"]["material"], "aluminium-6061")
                self.assertTrue(data["properties"]["watertight"])

    def test_cli_json_and_custom_params(self):
        code, out, err = self.run_cli("flange", "--outer-diameter", "150", "--bolt-count", "8",
                                      "--bolt-circle-diameter", "120", "--json", "--no-files")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["parameters"]["outer_diameter"], 150)
        self.assertEqual(data["parameters"]["bolt_count"], 8)
        self.assertEqual(data["properties"]["bounding_box_mm"]["size"][0], 150)

    def test_cli_binary_and_examples(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = self.run_cli("spur-gear", "--binary", "-o", tmp)
            self.assertEqual(code, 0, err)
            data = (Path(tmp) / "spur-gear.stl").read_bytes()
            self.assertEqual(struct.unpack("<I", data[80:84])[0] * 50 + 84, len(data))
            code, _, err = self.run_cli("examples", "-o", tmp)
            self.assertEqual(code, 0, err)
            self.assertEqual(len(list(Path(tmp).glob("*.dxf"))), 4)

    def test_cli_error(self):
        code, _, err = self.run_cli("flange", "--bore-diameter", "500", "--no-files")
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_cli_list(self):
        code, out, _ = self.run_cli("list")
        self.assertEqual(code, 0)
        for name in PARTS:
            self.assertIn(name, out)


if __name__ == "__main__":
    unittest.main()
