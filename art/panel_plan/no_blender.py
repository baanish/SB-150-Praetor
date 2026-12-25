"""mrb150_airframe's geometry and layout.py's sheets without Blender: the scripts' own source, run over a small Vector."""
import ast, json, math, sys, types
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[2]
OUT = str(REPO / ".cache/art/panel_plan")
Path(OUT).mkdir(parents=True, exist_ok=True)


class Vector:
    __slots__ = ("x", "y", "z")
    def __init__(self, v=(0, 0, 0)):
        self.x, self.y, self.z = (float(a) for a in v)
    def __iter__(self): return iter((self.x, self.y, self.z))
    def __getitem__(self, i): return (self.x, self.y, self.z)[i]
    def __add__(s, o): return Vector((s.x + o.x, s.y + o.y, s.z + o.z))
    def __sub__(s, o): return Vector((s.x - o.x, s.y - o.y, s.z - o.z))
    def __mul__(s, k): return Vector((s.x * k, s.y * k, s.z * k))
    __rmul__ = __mul__
    def __truediv__(s, k): return s * (1 / k)
    def __neg__(s): return s * -1
    def dot(s, o): o = Vector(o); return s.x * o.x + s.y * o.y + s.z * o.z
    def cross(s, o): o = Vector(o); return Vector((s.y * o.z - s.z * o.y, s.z * o.x - s.x * o.z, s.x * o.y - s.y * o.x))
    @property
    def length(s): return math.sqrt(s.dot(s))
    def normalized(s): return s / (s.length or 1.0)
    def lerp(s, o, f): return s + (o - s) * f
    def copy(s): return Vector(s)
    def __repr__(s): return "V(%.3f %.3f %.3f)" % tuple(s)


WANT_F = {"ell", "nose_law", "crown_z", "body_profile", "bay_floor", "naca", "section", "interp", "chord_axes", "chord", "thick", "wing_mac", "qc", "le_at",
          "wing_section", "lower_surface_z", "inside_body", "stage_geom", "end_round", "place_engines", "strut_line", "fin_out", "fin_root_x", "fin_le",
          "fin_chord", "fin_cdir", "tail_joint", "stab_cdir", "stab_le", "stab_chord", "skin_x", "skin_point"}


def airframe():
    src = (REPO / "art/blender/mrb150_airframe.py").read_text(encoding="utf-8")
    ns = dict(Vector=Vector, math=math, np=np, ENGINES=[], CENT_SPEC=types.SimpleNamespace(WINGTIP_LATERAL=2.3, TELE=((0, 1.0),)))
    for node in ast.parse(src).body:
        if isinstance(node, ast.FunctionDef) and node.name not in WANT_F:
            continue
        if not isinstance(node, (ast.FunctionDef, ast.Assign)):
            continue
        try:
            exec(compile(ast.Module([node], []), "airframe", "exec"), ns)
        except Exception as e:
            pass
    m = types.SimpleNamespace(**{k: v for k, v in ns.items() if not k.startswith("__")})
    ns["place_engines"]()
    m.ENGINES = ns["ENGINES"]
    return m, ns


def layout_module(m):
    src = (REPO / "art/blender/mrb150/layout.py").read_text(encoding="utf-8").replace("from .cowl import SLEEVE", "SLEEVE = 3.603")
    mod = types.ModuleType("layout")
    exec(compile(src, "layout.py", "exec"), mod.__dict__)
    return mod
