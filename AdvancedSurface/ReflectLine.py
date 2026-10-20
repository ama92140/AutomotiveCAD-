# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Ligne de reflet (Reflect Line, CATIA GSD ``TopReflectLine``)

Courbes d'une surface où la normale fait un angle constant avec une direction :
  Type cylindrique : direction fixe ; type conique : direction de l'origine vers chaque point.
  Référence de l'angle : « Normal » (angle entre la direction et la normale ; 90° = contour apparent) ou
  « Tangent » (angle entre la direction et le plan tangent).
Une famille de lignes (``Count`` lignes séparées de ``AngleStep``) permet de lire la forme comme avec des
isophotes. Les courbes sont suivies dans le domaine (u, v) de la face par le marcheur d'implicites, densifiées,
puis tronquées à la zone réelle de la face (faces découpées).
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import reflect as RL
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _shape

_DENSE = 160


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _read(obj):
    shape = _shape(obj, "Face1")
    if not shape.Faces:
        raise AsInputError("AS_INPUT_INVALID", "Ligne de reflet : une face est attendue.", location="Reflect", data={"field": "Face1"})
    kind = str(obj.SubType)
    try:
        direction = RL.cylindrical(_v(obj.Direction)) if kind == "Cylindriques" else RL.conical(_v(obj.Origin))
    except ValueError:
        raise AsInputError("AS_INPUT_INVALID", "Direction nulle.", location="Reflect", data={"field": "Direction"}) from None
    count = int(obj.Count)
    if count < 1:
        raise AsInputError("AS_INPUT_INVALID", "Au moins une ligne.", location="Reflect", data={"field": "Count"})
    grid = int(obj.Grid)
    if grid < 6:
        raise AsInputError("AS_INPUT_INVALID", "Grille : au moins 6 points par direction.", location="Reflect", data={"field": "Grid"})
    return {"face": shape.Faces[0], "direction": direction, "angle": float(obj.Angle), "step": float(obj.AngleStep),
            "count": count, "ref": str(obj.AngleReference), "grid": grid}


def _runs(flags):
    """Index ranges (start, stop) of consecutive True values."""
    out, start = [], None
    for i, f in enumerate(list(flags) + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            out.append((start, i))
            start = None
    return out


def _edge_of(points, closed):
    if len(points) == 2:
        return Part.LineSegment(_fc(points[0]), _fc(points[1])).toShape()
    bs = Part.BSplineCurve()
    pts = [_fc(p) for p in points]
    if closed:
        bs.interpolate(pts[:-1], PeriodicFlag=True)
    else:
        bs.interpolate(pts)
    return bs.toShape()


def _lines_for(face, spec, angle, tol):
    surf = face.Surface
    point = lambda u, v: _v(surf.value(float(u), float(v)))                                                # noqa: E731
    normal = lambda u, v: _v(face.normalAt(float(u), float(v)))                                            # noqa: E731
    u0, u1, v0, v1 = face.ParameterRange
    lo, hi = np.array([u0, v0]), np.array([u1, v1])
    F = RL.field(point, normal, spec["direction"], RL.target(angle, spec["ref"]))
    edges = []
    for branch in RL.reflect_curves(F, lo, hi, spec["grid"], tol):
        uv = RL.densify(F, branch.points, _DENSE, lo, hi, tol)
        pts = np.array([point(u, v) for u, v in uv])
        inside = [face.isInside(_fc(p), tol.resolution_length, True) for p in pts]
        for a, b in _runs(inside):
            run = pts[a:b]
            if len(run) < 2:
                continue
            closed = len(run) > 3 and np.linalg.norm(run[0] - run[-1]) < 1e-6
            edges.append(_edge_of(run, closed))
    return edges


def _compute(spec, topdata):
    tol = default_tolerance()
    edges = []
    for k in range(spec["count"]):
        edges.extend(_lines_for(spec["face"], spec, spec["angle"] + k * spec["step"], tol))
    if not edges:
        raise AsInputError("AS_NO_REFLECT_LINE",
                           "Aucune ligne de reflet : la normale n'atteint pas cet angle sur la face (changer l'angle, la direction ou la référence).",
                           location="Reflect", data={"angle": spec["angle"]})
    result = edges[0] if len(edges) == 1 else Part.Compound(edges)
    topdata.diagnostics.info("AS_REFLECT_BUILT", location="Reflect", data={"curves": len(edges), "lines": spec["count"]},
                             message_fr="Ligne de reflet : %d courbe(s) pour %d angle(s)." % (len(edges), spec["count"]))
    _journal(topdata, result, "edge")
    return result


ReflectProxy = _proxy("AdvancedReflectLine", "ReflectLine", ("Edge", "Wire", "Compound"), _read, _compute)


def make_reflect_line_object(doc, name="AdvancedReflectLine"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Face1", "Surface support")
    _prop(obj, "App::PropertyEnumeration", "SubType", "Type : cylindriques (direction) ou conique (origine)")
    obj.SubType = ["Cylindriques", "Conique"]
    obj.SubType = "Cylindriques"
    _prop(obj, "App::PropertyVector", "Direction", "Direction (type cylindrique)")
    _prop(obj, "App::PropertyVector", "Origin", "Origine (type conique)")
    _prop(obj, "App::PropertyFloat", "Angle", "Angle de la ligne de reflet (degrés)")
    _prop(obj, "App::PropertyEnumeration", "AngleReference", "Angle mesuré depuis la normale ou depuis le plan tangent")
    obj.AngleReference = ["Normal", "Tangent"]
    obj.AngleReference = "Normal"
    _prop(obj, "App::PropertyInteger", "Count", "Nombre de lignes (famille d'angles)")
    _prop(obj, "App::PropertyFloat", "AngleStep", "Écart d'angle entre deux lignes de la famille (degrés)")
    _prop(obj, "App::PropertyInteger", "Grid", "Échantillonnage de départ (points par direction)")
    obj.Direction, obj.Origin = App.Vector(0, 0, 1), App.Vector(0, 0, 100)
    obj.Angle, obj.Count, obj.AngleStep, obj.Grid = 90.0, 1, 5.0, 24
    ensure_result_properties(obj)
    ReflectProxy(obj)
    obj.Document.recompute()
    return obj
