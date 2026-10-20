# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Loi (CATIA « Law ») et décalage variable.

  Loi : fonction de la position le long d'une droite de référence, définie par une courbe (distance signée entre la droite
        et la courbe). Le résultat est la courbe-graphe de la loi ; les autres fonctions relisent la loi avec ``law_values``.
  Courbe parallèle à loi : ``variable_offset`` décale une courbe plane d'une distance donnée par la loi (option « deux côtés »).
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import law as L
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from WireframeFeatures import _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _shape

_UNITS = ["Aucune", "Degré", "Radian", "Grade"]
_GRAPH_SAMPLES = 101


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _sorted_wire(shape):
    return shape if shape.ShapeType == "Wire" else Part.Wire(Part.__sortEdges__(shape.Edges))


def _read_law(obj):
    ref, definition = _shape(obj, "Reference"), _shape(obj, "Definition")
    if not ref.Edges or not definition.Edges:
        raise AsInputError("AS_INPUT_INVALID", "Loi : une droite et une courbe sont attendues.", location="Law")
    e = ref.Edges[0]
    a, b = _v(e.valueAt(e.FirstParameter)), _v(e.valueAt(e.LastParameter))
    if np.linalg.norm(b - a) <= 1e-9:
        raise AsInputError("AS_INPUT_INVALID", "Loi : droite de référence dégénérée.", location="Law", data={"field": "Reference"})
    from CurveOps import _wire_samples
    pts, _tans = _wire_samples(_sorted_wire(definition), 400)
    return {"origin": a, "direction": b - a, "length": float(np.linalg.norm(b - a)), "pts": pts,
            "x_on_def": bool(obj.XOnDefinition), "scale": float(obj.Scale),
            "unit": str(obj.Unit) if bool(obj.Heterogeneous) else "Aucune"}


def _values(spec):
    values, zone = L.law_from_curve(spec["origin"], spec["direction"], spec["length"], spec["pts"], spec["x_on_def"], _GRAPH_SAMPLES)
    return values * spec["scale"], zone


def _compute_law(spec, topdata):
    values, (lo, hi) = _values(spec)
    d = spec["direction"] / np.linalg.norm(spec["direction"])
    # graph drawn in the plane of the definition curve: abscissa along the line, ordinate along the dominant offset
    w = spec["pts"] - spec["origin"]
    perp = w - np.outer(w @ d, d)
    r = perp[int(np.argmax(np.linalg.norm(perp, axis=1) > 1e-9))]
    r = r / max(np.linalg.norm(r), 1e-12)
    xs = np.linspace(lo, hi, len(values))
    bs = Part.BSplineCurve()
    bs.interpolate([_fc(spec["origin"] + x * d + y * r) for x, y in zip(xs, values)])
    shape = bs.toShape()
    topdata.diagnostics.info("AS_LAW_BUILT", location="Law",
                             data={"min": float(values.min()), "max": float(values.max()), "unit": spec["unit"]},
                             message_fr="Loi construite : de %.4g à %.4g (%s)." % (values.min(), values.max(), spec["unit"]))
    _journal(topdata, shape, "edge")
    return shape


LawProxy = _proxy("AdvancedLaw", "Law", ("Edge",), _read_law, _compute_law)


def law_values(law_obj):
    """Samples of a law feature (scale applied, unit converted to radians for angular laws)."""
    spec = _read_law(law_obj)
    values, _zone = _values(spec)
    return values * L.UNIT_FACTORS[spec["unit"]]


def law_plane_normal(law_obj):
    """Normal of the plane holding the reference line and the definition curve (used for straight curves to offset)."""
    spec = _read_law(law_obj)
    d = spec["direction"] / np.linalg.norm(spec["direction"])
    w = spec["pts"] - spec["origin"]
    perp = w - np.outer(w @ d, d)
    r = perp[int(np.argmax(np.linalg.norm(perp, axis=1) > 1e-9))]
    n = np.cross(d, r)
    return n / np.linalg.norm(n)


def variable_offset(wire, normal, values, both_sides, n=240):
    """Planar offset of ``wire`` by a law: the offset at each station (curvilinear fraction) is the law value."""
    from CurveOps import _wire_samples
    pts, tans = _wire_samples(wire, n)
    side = np.cross(np.asarray(normal, float), tans)
    norms = np.linalg.norm(side, axis=1)
    side /= np.where(norms < 1e-12, 1.0, norms)[:, None]
    off = L.evaluate(values, np.linspace(0.0, 1.0, n))
    closed = bool(wire.isClosed())
    out = []
    for sgn in ((1.0, -1.0) if both_sides else (1.0,)):
        q = pts + sgn * off[:, None] * side
        bs = Part.BSplineCurve()
        if closed:
            bs.interpolate([_fc(p) for p in q[:-1]], PeriodicFlag=True)
        else:
            bs.interpolate([_fc(p) for p in q])
        out.append(bs.toShape())
    return out[0] if len(out) == 1 else Part.Compound(out)


def make_law_object(doc, name="AdvancedLaw"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Reference", "Droite de référence")
    _prop(obj, "App::PropertyLinkSub", "Definition", "Courbe de définition")
    _prop(obj, "App::PropertyBool", "XOnDefinition", "Paramètre X sur la définition")
    _prop(obj, "App::PropertyFloat", "Scale", "Échelle (amplitude)")
    _prop(obj, "App::PropertyBool", "Heterogeneous", "Loi hétérogène (grandeur avec unité)")
    _prop(obj, "App::PropertyEnumeration", "Unit", "Unité appliquée")
    obj.Unit = _UNITS
    obj.Unit = "Aucune"
    obj.XOnDefinition = obj.Heterogeneous = False
    obj.Scale = 1.0
    ensure_result_properties(obj)
    LawProxy(obj)
    obj.Document.recompute()
    return obj
