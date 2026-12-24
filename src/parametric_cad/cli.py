"""Command-line interface for parametric-cad-kit."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .export import dxf_r12, spec_summary, stl_ascii, stl_binary
from .parts import MATERIALS, PART_BUILDERS, make_part

PART_ARGS = {
    "flange": [
        ("outer-diameter", 120.0, "outside diameter"),
        ("bore-diameter", 50.0, "centre bore diameter"),
        ("thickness", 12.0, "plate thickness"),
        ("bolt-circle-diameter", 90.0, "bolt circle diameter"),
        ("bolt-count", 6, "number of bolt holes"),
        ("bolt-hole-diameter", 11.0, "bolt hole diameter"),
    ],
    "l-bracket": [
        ("leg-a", 80.0, "base leg length"),
        ("leg-b", 60.0, "upright leg height"),
        ("width", 40.0, "bracket width"),
        ("thickness", 6.0, "material thickness"),
        ("hole-diameter", 6.6, "hole in upright leg"),
        ("slot-length", 18.0, "overall slot length in base leg"),
        ("slot-width", 6.6, "slot width in base leg"),
    ],
    "spur-gear": [
        ("teeth", 20, "number of teeth"),
        ("module", 2.0, "module"),
        ("bore-diameter", 8.0, "bore diameter"),
        ("face-width", 10.0, "face width"),
        ("pressure-angle", 20.0, "pressure angle, degrees"),
    ],
    "stepped-bushing": [
        ("flange-diameter", 30.0, "flange outside diameter"),
        ("flange-thickness", 4.0, "flange thickness"),
        ("body-diameter", 22.0, "body outside diameter"),
        ("body-length", 20.0, "body length"),
        ("bore-diameter", 12.0, "bore diameter"),
    ],
}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="parametric-cad",
        description="Generate parametric mechanical parts as STL, DXF and JSON (millimetres).",
    )
    p.add_argument("--version", action="version", version=f"parametric-cad-kit {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list parts, parameters and materials")

    for kind, args in PART_ARGS.items():
        sp = sub.add_parser(kind, help=f"generate a {kind}")
        for name, default, help_ in args:
            typ = int if isinstance(default, int) else float
            sp.add_argument(f"--{name}", type=typ, default=default, help=f"{help_} (default {default})")
        sp.add_argument("--material", choices=sorted(MATERIALS), default="mild-steel")
        sp.add_argument("--quantity", type=int, default=1, help="BOM quantity")
        sp.add_argument("-o", "--out", default="output", help="output directory (default ./output)")
        sp.add_argument("--name", help="base file name (default: part name)")
        sp.add_argument("--binary", action="store_true", help="write binary STL instead of ASCII")
        sp.add_argument("--json", action="store_true", help="print the JSON summary to stdout")
        sp.add_argument("--no-files", action="store_true", help="do not write files")

    e = sub.add_parser("examples", help="generate all four default parts")
    e.add_argument("-o", "--out", default="examples")
    e.add_argument("--material", choices=sorted(MATERIALS), default="mild-steel")
    return p


def _print_summary(s: dict) -> None:
    pr = s["properties"]
    bb = pr["bounding_box_mm"]["size"]
    print(f"Part: {s['part']}")
    print("  Parameters: " + ", ".join(f"{k}={v:g}" for k, v in s["parameters"].items()))
    print(f"  Volume:        {pr['volume_mm3']:,.1f} mm^3 ({pr['volume_cm3']:,.2f} cm^3)")
    print(f"  Surface area:  {pr['surface_area_mm2']:,.1f} mm^2")
    print(f"  Bounding box:  {bb[0]:g} x {bb[1]:g} x {bb[2]:g} mm")
    print(f"  Mass:          {pr['mass_g']:,.1f} g ({pr['material_label']}, {pr['density_g_cm3']} g/cm^3)")
    print("  Mass by material: " + ", ".join(f"{k} {v:,.1f} g" for k, v in pr["mass_all_materials_g"].items()))
    print(f"  Mesh:          {pr['triangles']} triangles, watertight={pr['watertight']}")


def _generate(kind: str, params: dict, material: str, quantity: int, out: str, name, binary: bool, write: bool):
    part = make_part(kind, **params)
    summary = spec_summary(part, material, quantity)
    written = []
    if write:
        d = Path(out)
        d.mkdir(parents=True, exist_ok=True)
        base = name or kind
        stl = d / f"{base}.stl"
        if binary:
            stl.write_bytes(stl_binary(part.mesh, base))
        else:
            stl.write_text(stl_ascii(part.mesh, base), encoding="ascii")
        dxf = d / f"{base}.dxf"
        dxf.write_text(dxf_r12(part.drawing), encoding="ascii")
        js = d / f"{base}.json"
        js.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        written = [stl, dxf, js]
    return summary, written


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "list":
            print("Parts:")
            for kind, ps in PART_ARGS.items():
                print(f"  {kind}")
                for name, default, help_ in ps:
                    print(f"      --{name:<22} {help_} (default {default})")
            print("Materials: " + ", ".join(f"{k} ({d} g/cm^3)" for k, (d, _) in MATERIALS.items()))
            return 0
        if args.command == "examples":
            for kind in PART_BUILDERS:
                summary, files = _generate(kind, {}, args.material, 1, args.out, None, False, True)
                _print_summary(summary)
                print("  Wrote: " + ", ".join(str(f) for f in files))
                print()
            return 0
        kind = args.command
        params = {name.replace("-", "_"): getattr(args, name.replace("-", "_")) for name, _, _ in PART_ARGS[kind]}
        summary, files = _generate(kind, params, args.material, args.quantity, args.out, args.name,
                                   args.binary, not args.no_files)
        if args.json:
            print(json.dumps(summary, indent=2))
        else:
            _print_summary(summary)
            if files:
                print("  Wrote: " + ", ".join(str(f) for f in files))
        return 0
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
