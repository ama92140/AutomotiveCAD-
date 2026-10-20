# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Répétitions (CATIA « Répétition d'objets », « Répétition de points et de plans », « Plans entre deux autres »).

  Répétition de points et de plans : points régulièrement espacés (abscisse curviligne) sur une courbe, entre un premier et
                  un second point facultatifs ; plans normaux à la courbe en option.
  Plans entre deux autres : plans équidistants (plans parallèles) ou à pas angulaire constant autour de la droite d'intersection.
  Répétition d'objets : recalcule une fonction source en faisant varier un de ses paramètres numériques (valeur = source + k·pas,
                  k = 1…n ; pas nul : le pas est la valeur de la source, d'où les multiples).
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _shape

_REFINE_STEPS = 40


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _ordered_wire(shape):
    if not shape.Edges:
        raise AsInputError("AS_INPUT_INVALID", "Une courbe est attendue.", location="Repeat", data={"field": "Curve"})
    return shape if shape.ShapeType == "Wire" else Part.Wire(Part.__sortEdges__(shape.Edges))


def _at_length(edges, total, d):
    """Point and unit tangent at curvilinear abscissa ``d`` of an ordered edge list."""
    d = min(max(d, 0.0), total)
    acc = 0.0
    for e in edges:
        if d <= acc + e.Length + 1e-12 or e is edges[-1]:
            local = min(max(d - acc, 0.0), e.Length)
            rev = e.Orientation == "Reversed"
            u = e.getParameterByLength(e.Length - local if rev else local)
            t = _v(e.tangentAt(u))
            return _v(e.valueAt(u)), (-t if rev else t)
        acc += e.Length
    raise AssertionError("unreachable")


def _abscissa_of(edges, total, point, samples=2000):
    """Curvilinear abscissa of the curve point nearest to ``point`` (coarse scan, then local refinement)."""
    ds = np.linspace(0.0, total, samples)
    dist = [np.linalg.norm(_at_length(edges, total, d)[0] - point) for d in ds]
    k = int(np.argmin(dist))
    lo, hi = ds[max(k - 1, 0)], ds[min(k + 1, samples - 1)]
    for _ in range(_REFINE_STEPS):
        a, b = lo + (hi - lo) / 3.0, hi - (hi - lo) / 3.0
        if np.linalg.norm(_at_length(edges, total, a)[0] - point) <= np.linalg.norm(_at_length(edges, total, b)[0] - point):
            hi = b
        else:
            lo = a
    return 0.5 * (lo + hi)


def _square(centre, normal, size):
    """Square face of side ``size`` centred on ``centre`` in the plane of normal ``normal``."""
    n = normal / np.linalg.norm(normal)
    helper = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(n, helper)
    u /= np.linalg.norm(u)
    w = np.cross(n, u)
    h = 0.5 * size
    corners = [centre + a * h * u + b * h * w for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    pts = [_fc(c) for c in corners]
    return Part.Face(Part.makePolygon(pts + [pts[0]]))


# ---------------------------------------------------------------------------
# Points & planes repetition
# ---------------------------------------------------------------------------

_PP_MODES = ["Instances", "Instances et espacement"]


def _read_points_planes(obj):
    wire = _ordered_wire(_shape(obj, "Curve"))
    spec = {"wire": wire, "first": None, "second": None, "reverse": bool(obj.Reverse), "mode": str(obj.Mode),
            "n": int(obj.Instances), "spacing": float(obj.Spacing), "ends": bool(obj.WithEndPoints), "planes": bool(obj.NormalPlanes)}
    for key, name in (("first", "FirstPoint"), ("second", "SecondPoint")):
        if not _is_unset(getattr(obj, name)):
            vertices = _shape(obj, name).Vertexes
            if not vertices:
                raise AsInputError("AS_INPUT_INVALID", "%s : un point est attendu." % name, location="Repeat", data={"field": name})
            spec[key] = _v(vertices[0].Point)
    if spec["n"] < 1:
        raise AsInputError("AS_INPUT_INVALID", "Au moins une instance est attendue.", location="Repeat", data={"field": "Instances"})
    if spec["mode"] == "Instances et espacement" and spec["spacing"] <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Espacement nul.", location="Repeat", data={"field": "Spacing"})
    return spec


def _compute_points_planes(spec, topdata):
    wire = spec["wire"]
    edges = list(wire.OrderedEdges)
    total = float(sum(e.Length for e in edges))
    s_first = 0.0 if spec["first"] is None else _abscissa_of(edges, total, spec["first"])
    s_second = None if spec["second"] is None else _abscissa_of(edges, total, spec["second"])
    if s_second is not None:
        if spec["reverse"]:
            s_first, s_second = s_second, s_first                 # same segment, walked from the other end
        forward = s_second >= s_first
        s_end = s_second
    else:
        if spec["first"] is None and spec["reverse"]:
            s_first = total                                       # default start: the curve end the walk leaves from
        forward = not spec["reverse"]
        s_end = total if forward else 0.0
    sign = 1.0 if forward else -1.0
    span = abs(s_end - s_first)
    n = spec["n"]
    if spec["mode"] == "Instances":
        if spec["ends"]:
            steps = [span * k / (n - 1) for k in range(n)] if n > 1 else [0.0]
        else:
            steps = [span * k / (n + 1) for k in range(1, n + 1)]
    else:
        steps = [spec["spacing"] * k for k in (range(n) if spec["ends"] else range(1, n + 1))]
        kept = [d for d in steps if d <= span + 1e-9]
        if len(kept) < len(steps):
            topdata.diagnostics.warning("AS_REPEAT_TRUNCATED", location="Repeat", data={"kept": len(kept), "asked": len(steps)},
                                        message_fr="%d instance(s) sur %d : l'espacement dépasse la longueur disponible." % (len(kept), len(steps)))
        steps = kept
    if not steps:
        raise AsInputError("AS_RESULT_INVALID", "Répétition : aucun point dans la zone.", location="Repeat")
    size = max(total / 10.0, 10.0)
    shapes = []
    for d in steps:
        p, t = _at_length(edges, total, s_first + sign * d)
        shapes.append(Part.Vertex(_fc(p)))
        if spec["planes"]:
            shapes.append(_square(p, t, size))
    topdata.diagnostics.info("AS_REPEAT_BUILT", location="Repeat", data={"count": len(steps)},
                             message_fr="%d point(s)%s construit(s)." % (len(steps), " et plans" if spec["planes"] else ""))
    result = Part.Compound(shapes)
    _journal(topdata, result, "face" if spec["planes"] else "edge")
    return result


PointsPlanesProxy = _proxy("AdvancedPointsPlanesRepetition", "PointsPlanesRepetition", ("Vertex", "Face", "Compound"),
                           _read_points_planes, _compute_points_planes)


def make_points_planes_object(doc, name="AdvancedPointsPlanesRepetition"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "FirstPoint", "Premier point (défaut : extrémité de la courbe)")
    _prop(obj, "App::PropertyLinkSub", "Curve", "Courbe")
    _prop(obj, "App::PropertyLinkSub", "SecondPoint", "Second point, limite facultative (défaut : autre extrémité)")
    _prop(obj, "App::PropertyBool", "Reverse", "Inverser la direction")
    _prop(obj, "App::PropertyEnumeration", "Mode", "Paramètres")
    obj.Mode = _PP_MODES
    obj.Mode = "Instances"
    _prop(obj, "App::PropertyInteger", "Instances", "Nombre d'instances")
    _prop(obj, "App::PropertyFloat", "Spacing", "Espacement (mm)")
    _prop(obj, "App::PropertyBool", "WithEndPoints", "Avec les extrémités")
    _prop(obj, "App::PropertyBool", "NormalPlanes", "Créer aussi des plans normaux")
    obj.Reverse = obj.NormalPlanes = False
    obj.WithEndPoints = True
    obj.Instances, obj.Spacing = 5, 10.0
    ensure_result_properties(obj)
    PointsPlanesProxy(obj)
    obj.Document.recompute()
    return obj


# ---------------------------------------------------------------------------
# Planes between two planes
# ---------------------------------------------------------------------------

def _plane_of(shape, name):
    faces = shape.Faces
    if not faces or type(faces[0].Surface).__name__ != "Plane":
        raise AsInputError("AS_INPUT_INVALID", "%s : un plan est attendu." % name, location="Repeat", data={"field": name})
    f = faces[0]
    n = _v(f.Surface.Axis)
    return _v(f.CenterOfMass), n / np.linalg.norm(n), f.BoundBox.DiagonalLength


def _read_planes_between(obj):
    c1, n1, s1 = _plane_of(_shape(obj, "Plane1"), "Plane1")
    c2, n2, s2 = _plane_of(_shape(obj, "Plane2"), "Plane2")
    if int(obj.Instances) < 1:
        raise AsInputError("AS_INPUT_INVALID", "Au moins une instance est attendue.", location="Repeat", data={"field": "Instances"})
    return {"c1": c1, "n1": n1, "c2": c2, "n2": n2, "size": max(s1, s2, 1.0), "n": int(obj.Instances), "reverse": bool(obj.Reverse)}


def _rotate(v, axis, angle):
    k = axis / np.linalg.norm(axis)
    return v * math.cos(angle) + np.cross(k, v) * math.sin(angle) + k * np.dot(k, v) * (1.0 - math.cos(angle))


def _compute_planes_between(spec, topdata):
    c1, n1, c2, n2, n = spec["c1"], spec["n1"], spec["c2"], spec["n2"], spec["n"]
    tol = default_tolerance().resolution_length
    cross = np.cross(n1, n2)
    faces = []
    if np.linalg.norm(cross) < 1e-9:
        gap = float(np.dot(c2 - c1, n1))
        if abs(gap) <= tol:
            raise AsInputError("AS_INPUT_INVALID", "Les deux plans sont confondus.", location="Repeat")
        for k in range(1, n + 1):
            faces.append(_square(c1 + n1 * gap * k / (n + 1), n1, spec["size"]))
        mode = "parallèles"
    else:
        axis = cross / np.linalg.norm(cross)
        # point of the intersection line nearest to the middle of the two plane centres
        a = np.array([n1, n2, axis])
        rhs = np.array([np.dot(n1, c1), np.dot(n2, c2), np.dot(axis, 0.5 * (c1 + c2))])
        origin = np.linalg.solve(a, rhs)
        phi = math.atan2(float(np.dot(np.cross(n1, n2), axis)), float(np.dot(n1, n2)))
        if spec["reverse"]:
            phi -= math.copysign(math.pi, phi)
        for k in range(1, n + 1):
            faces.append(_square(origin, _rotate(n1, axis, phi * k / (n + 1)), spec["size"]))
        mode = "à pas angulaire %.4g°" % math.degrees(phi / (n + 1))
    topdata.diagnostics.info("AS_REPEAT_BUILT", location="Repeat", data={"count": len(faces)},
                             message_fr="%d plan(s) %s." % (len(faces), mode))
    result = Part.Compound(faces)
    _journal(topdata, result, "face")
    return result


PlanesBetweenProxy = _proxy("AdvancedPlanesBetween", "PlanesBetween", ("Face", "Compound"), _read_planes_between, _compute_planes_between)


def make_planes_between_object(doc, name="AdvancedPlanesBetween"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Plane1", "Plan 1")
    _prop(obj, "App::PropertyLinkSub", "Plane2", "Plan 2")
    _prop(obj, "App::PropertyInteger", "Instances", "Nombre de plans entre les deux")
    _prop(obj, "App::PropertyBool", "Reverse", "Inverser la direction (plans non parallèles : autre dièdre)")
    obj.Instances, obj.Reverse = 3, False
    ensure_result_properties(obj)
    PlanesBetweenProxy(obj)
    obj.Document.recompute()
    return obj


# ---------------------------------------------------------------------------
# Object repetition
# ---------------------------------------------------------------------------

class _Shadow:
    """Reads like the source feature except for one numeric parameter, so the source's own reader/computer can be re-run."""

    def __init__(self, source, name, value):
        object.__setattr__(self, "_src", source)
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_value", value)

    def __getattr__(self, attr):
        if attr == object.__getattribute__(self, "_name"):
            return object.__getattribute__(self, "_value")
        return getattr(object.__getattribute__(self, "_src"), attr)


def _read_object_repetition(obj):
    if _is_unset(obj.Source):
        raise AsInputError("AS_INPUT_MISSING", "Source non définie.", location="Repeat", data={"field": "Source"})
    src = obj.Source[0] if isinstance(obj.Source, (tuple, list)) else obj.Source
    proxy = getattr(src, "Proxy", None)
    if proxy is None or not hasattr(proxy, "reader"):
        raise AsInputError("AS_INPUT_INVALID", "La source n'est pas une fonction AdvancedSurface répétable.", location="Repeat", data={"field": "Source"})
    name = str(obj.Parameter).strip()
    if name not in src.PropertiesList:
        raise AsInputError("AS_INPUT_INVALID", "Paramètre « %s » introuvable sur la source." % name, location="Repeat", data={"field": "Parameter"})
    base = getattr(src, name)
    base = float(getattr(base, "Value", base)) if not isinstance(base, (bool, str)) else None
    if base is None:
        raise AsInputError("AS_INPUT_INVALID", "Le paramètre « %s » doit être numérique." % name, location="Repeat", data={"field": "Parameter"})
    if int(obj.Instances) < 1:
        raise AsInputError("AS_INPUT_INVALID", "Au moins une instance est attendue.", location="Repeat", data={"field": "Instances"})
    step = float(obj.Step) if abs(float(obj.Step)) > 1e-12 else base
    return {"src": src, "proxy": proxy, "name": name, "base": base, "step": step, "n": int(obj.Instances),
            "integer": isinstance(getattr(src, name), int)}


def _compute_object_repetition(spec, topdata):
    shapes = []
    for k in range(1, spec["n"] + 1):
        value = spec["base"] + k * spec["step"]
        shadow = _Shadow(spec["src"], spec["name"], int(round(value)) if spec["integer"] else value)
        inner = spec["proxy"].reader(shadow)
        shapes.append(spec["proxy"].computer(inner, topdata))
    topdata.diagnostics.info("AS_REPEAT_BUILT", location="Repeat", data={"count": len(shapes)},
                             message_fr="%d instance(s) de « %s » (%s de %.6g à %.6g)." % (
                                 len(shapes), spec["src"].Label, spec["name"], spec["base"] + spec["step"],
                                 spec["base"] + spec["n"] * spec["step"]))
    return Part.Compound(shapes)


ObjectRepetitionProxy = _proxy("AdvancedObjectRepetition", "ObjectRepetition", ("Edge", "Face", "Vertex", "Compound"),
                               _read_object_repetition, _compute_object_repetition)


def make_object_repetition_object(doc, name="AdvancedObjectRepetition"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLink", "Source", "Fonction à répéter")
    _prop(obj, "App::PropertyString", "Parameter", "Paramètre numérique à faire varier (ex. Distance)")
    _prop(obj, "App::PropertyInteger", "Instances", "Nombre d'instances")
    _prop(obj, "App::PropertyFloat", "Step", "Pas (0 : valeur de la source)")
    obj.Instances, obj.Step = 3, 0.0
    ensure_result_properties(obj)
    ObjectRepetitionProxy(obj)
    obj.Document.recompute()
    return obj
