# parametric-cad-kit

Parametric mechanical parts, generated in pure Python and in the browser.

**parametric-cad-kit** builds four common mechanical parts from a handful of dimensions and exports them as CAD-ready **STL** (3D mesh), **DXF** (2D drawing) and a **JSON** spec / bill-of-materials summary with volume, surface area, bounding box and estimated mass. It uses only the Python standard library: no CAD kernel, no binary dependencies.

![Browser previewer showing a spur gear](docs/preview-spur-gear.png)

## Features

- **Four parametric parts**
  | Part | Parameters (defaults) |
  | --- | --- |
  | Bolted mounting flange | outer diameter (120), bore (50), thickness (12), bolt circle diameter (90), bolt count (6), bolt hole diameter (11) |
  | Slotted L-bracket | leg A (80), leg B (60), width (40), thickness (6), hole diameter (6.6), slot length (18), slot width (6.6) |
  | Spur gear | teeth (20), module (2), bore (8), face width (10), pressure angle (20 deg), with true involute tooth flanks |
  | Stepped bushing / spacer | flange diameter (30), flange thickness (4), body diameter (22), body length (20), bore (12) |
- **Exports**: ASCII or binary STL, AutoCAD R12 DXF (layers for outline, hidden lines, centre lines and text), JSON spec/BOM.
- **Mass properties**: volume, surface area, bounding box, watertight check, and mass for mild steel (7.85 g/cm3), 304 stainless (8.00), 6061 aluminium (2.70) and HDPE (0.95).
- **Browser previewer** (`index.html`): live sliders, a 2D blueprint view, a rotatable and zoomable shaded 3D preview, mass properties, and one-click STL / DXF / JSON downloads. No build step, ready for GitHub Pages.
- **Input checks**: impossible combinations (overlapping bolt holes, a bore larger than the body, and so on) are rejected with a clear message.

All dimensions are millimetres.

## Quickstart: command line

```bash
git clone https://github.com/SW-Builds/parametric-cad-kit.git
cd parametric-cad-kit

# run without installing
PYTHONPATH=src python3 -m parametric_cad list

# or install the "parametric-cad" command
pip install .
```

Generate parts (each writes `<name>.stl`, `<name>.dxf` and `<name>.json` to `./output`):

```bash
parametric-cad flange --outer-diameter 120 --bore-diameter 50 --thickness 12 \
    --bolt-circle-diameter 90 --bolt-count 6 --bolt-hole-diameter 11 --material aluminium-6061

parametric-cad l-bracket --leg-a 80 --leg-b 60 --width 40 --thickness 6 --slot-length 18

parametric-cad spur-gear --teeth 24 --module 2.5 --bore-diameter 10 --face-width 12

parametric-cad stepped-bushing --flange-diameter 30 --body-diameter 22 --bore-diameter 12

parametric-cad examples -o examples     # all four default parts
```

Useful options: `--json` prints the summary as JSON, `--no-files` skips writing files, `--binary` writes a binary STL, `-o DIR` chooses the output folder, `--name` sets the file name, `--quantity N` sets the BOM quantity.

### Example output

```text
$ parametric-cad flange --material aluminium-6061
Part: flange
  Parameters: outer_diameter=120, bore_diameter=50, thickness=12, bolt_circle_diameter=90, bolt_count=6, bolt_hole_diameter=11
  Volume:        105,178.9 mm^3 (105.18 cm^3)
  Surface area:  26,424.0 mm^2
  Bounding box:  120 x 120 x 12 mm
  Mass:          284.0 g (6061 aluminium, 2.7 g/cm^3)
  Mass by material: mild-steel 825.6 g, stainless-304 841.4 g, aluminium-6061 284.0 g, hdpe 99.9 g
  Mesh:          2328 triangles, watertight=True
  Wrote: output/flange.stl, output/flange.dxf, output/flange.json
```

The generated files for the default parts are committed in [`examples/`](examples/).

## Quickstart: web app

Open `index.html` in any modern browser (double-click it, no server needed), or serve the folder:

```bash
python3 -m http.server 8000
# then visit http://localhost:8000
```

Pick a part, drag the sliders, choose a material, then use **Download STL**, **Download DXF** or **Download JSON**. Drag the 3D view to rotate and scroll to zoom. Add `#l-bracket`, `#spur-gear` or `#stepped-bushing` to the URL to open a specific part.

To publish on GitHub Pages: push the repository, then in **Settings > Pages** choose **Deploy from a branch**, branch `main`, folder `/ (root)`. The previewer is then served at `https://sw-builds.github.io/parametric-cad-kit/`.

The browser app is a JavaScript port of the Python geometry code and produces byte-identical STL and DXF files for the same parameters.

## Use as a library

```python
from parametric_cad import flange, spec_summary, stl_ascii, dxf_r12

part = flange(outer_diameter=150, bolt_count=8, bolt_circle_diameter=120)
print(spec_summary(part, "stainless-304")["properties"]["mass_g"])

open("flange.stl", "w").write(stl_ascii(part.mesh))
open("flange.dxf", "w").write(dxf_r12(part.drawing))
```

## How it works

- **Profiles and holes.** Flat parts are 2D profiles with holes. Holes are merged into the outer loop with bridge edges, and the result is triangulated with ear clipping, all in pure Python (`shapes2d.py`).
- **Solids.** Profiles are extruded into closed solids with top, bottom and side walls (`solids.py`). The stepped bushing is a revolved (radius, z) profile. The L-bracket is built as one manifold solid from a base plate and an upright.
- **Gear teeth.** Spur gear outlines use the standard full-depth involute: pitch diameter = module x teeth, addendum = module, dedendum = 1.25 x module, default pressure angle 20 degrees. Root fillets are not modelled.
- **Properties.** Volume uses the divergence theorem (sum of signed tetrahedra), surface area sums triangle areas, and mass = volume x density.
- **Validation.** Generated STL files were checked as watertight with consistent winding, and DXF files open without audit errors in an independent DXF library.

Geometry is intended for prototyping, visualisation, 3D printing and education. Check tolerances, fits and strength before manufacture.

## Tests

```bash
python3 -m unittest discover -s tests -v
# or, if pytest is installed:
python3 -m pytest -q
```

The tests check STL structure and normals, watertight meshes, DXF sections and entities, volumes against analytic values, mass by material, input validation and CLI file generation.

## Project layout

```text
parametric-cad-kit/
|-- index.html                 browser previewer (GitHub Pages ready)
|-- pyproject.toml
|-- LICENSE
|-- README.md
|-- docs/                      preview screenshots
|-- examples/                  STL, DXF and JSON for the four default parts
|-- src/parametric_cad/
|   |-- mesh.py                triangle mesh and analysis
|   |-- shapes2d.py            circles, slots, triangulation
|   |-- solids.py              extrusion and revolution
|   |-- parts.py               the four parametric parts and drawings
|   |-- export.py              STL, DXF and JSON writers
|   +-- cli.py                 command-line interface
+-- tests/test_cad_kit.py
```

## License

MIT (c) 2026 Stephen Whyte / SW-Builds. See [LICENSE](LICENSE).
