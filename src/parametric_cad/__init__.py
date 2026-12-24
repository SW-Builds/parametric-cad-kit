"""parametric-cad-kit: parametric mechanical parts exported as STL, DXF and JSON.

Pure Python, standard library only. All dimensions are millimetres.
"""

from .mesh import Mesh
from .parts import MATERIALS, PART_BUILDERS, Part, flange, l_bracket, make_part, spur_gear, stepped_bushing
from .export import dxf_r12, mass_properties, spec_summary, stl_ascii, stl_binary

__version__ = "0.1.0"

__all__ = [
    "Mesh", "MATERIALS", "PART_BUILDERS", "Part", "flange", "l_bracket", "make_part", "spur_gear",
    "stepped_bushing", "dxf_r12", "mass_properties", "spec_summary", "stl_ascii", "stl_binary", "__version__",
]
