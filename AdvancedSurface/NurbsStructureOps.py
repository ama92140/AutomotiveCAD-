# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Structure NURBS (Rhino : Reconstruire, AjusterCourbe / AjusterSurf, ChangerDegré, InsérerNœud / EnleverNœud)

  * Reconstruire : courbe ou surface de degré et de nombre de pôles imposés, nœuds régulièrement espacés, ajustée par moindres
                  carrés sur la géométrie d'origine (voir advanced_surface_core.nurbs_fit) ; l'écart maximal est rapporté.
  * Ajuster      : plus petit nombre de pôles qui reste dans une tolérance (allège une courbe ou une surface trop dense).
  * Changer le degré : élévation exacte du degré ; une baisse est une approximation avec écart rapporté.
  * Nœuds        : insertion (au milieu de chaque intervalle ou à une position) ou suppression des nœuds qui ne changent pas la
                  forme de plus de la tolérance.

Le résultat est un composé des courbes et surfaces reconstruites : une face donne sa surface support restreinte au domaine
paramétrique de la face (non limitée), une arête donne sa courbe sur son intervalle.
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import nurbs_fit as NF
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from WireframeFeatures import _journal, _prop
from WireframeCurves import _proxy
from HybridOps import _shapes

MAX_SAMPLES = 150


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------

def _targets(obj):
    """Faces (or, when a shape has none, edges) designated by the ``Elements`` field."""
    out = []
    for shape in _shapes(obj, "Elements"):
        out.extend(shape.Faces if shape.Faces else shape.Edges)
    if not out:
        raise AsInputError("AS_INPUT_INVALID", "Choisissez au moins une courbe ou une face.", location="Nurbs", data={"field": "Elements"})
    return out


def _bspline_curve(edge):
    """B-spline curve of an edge on its parameter interval (exact for B-splines, converted otherwise)."""
    return edge.Curve.toBSpline(edge.FirstParameter, edge.LastParameter)


def _bspline_surface(face):
    """B-spline surface of a face restricted to the parameter rectangle of the face."""
    nurbs = face.toNurbs().Faces[0]
    surf = nurbs.Surface.copy()
    try:
        surf.segment(*nurbs.ParameterRange)
    except Exception:
        pass
    return surf


def _vec(p):
    return np.array([p.x, p.y, p.z], float)


def _curve_points(edge, count):
    ts = np.linspace(edge.FirstParameter, edge.LastParameter, count)
    return np.array([_vec(edge.valueAt(float(t))) for t in ts])


def _surface_grid(face, mu, mv):
    surf = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    us, vs = np.linspace(u0, u1, mu), np.linspace(v0, v1, mv)
    return np.array([[_vec(surf.value(float(u), float(v))) for v in vs] for u in us])


def _build_curve(poles, degree):
    n = len(poles)
    knots, mults = NF.uniform_knots(n, degree)
    curve = Part.BSplineCurve()
    curve.buildFromPolesMultsKnots([App.Vector(*p) for p in poles], [int(m) for m in mults], [float(k) for k in knots], False, degree)
    return curve


def _build_surface(poles, pu, pv):
    nu, nv = poles.shape[:2]
    ku, mu = NF.uniform_knots(nu, pu)
    kv, mv = NF.uniform_knots(nv, pv)
    surf = Part.BSplineSurface()
    surf.buildFromPolesMultsKnots([[App.Vector(*poles[i, j]) for j in range(nv)] for i in range(nu)], [int(m) for m in mu],
                                  [int(m) for m in mv], [float(k) for k in ku], [float(k) for k in kv], False, False, pu, pv)
    return surf


def _curve_deviation(edge, curve, count=120):
    """Largest distance from points of the original edge to the new curve (projection)."""
    worst = 0.0
    for p in _curve_points(edge, count):
        v = App.Vector(*p)
        try:
            u = curve.parameter(v)
            worst = max(worst, (curve.value(u) - v).Length)
        except Exception:
            continue
    return worst


def _surface_deviation(face, surf, count=24):
    worst = 0.0
    for row in _surface_grid(face, count, count):
        for p in row:
            v = App.Vector(*p)
            try:
                u, w = surf.parameter(v)
                worst = max(worst, (surf.value(u, w) - v).Length)
            except Exception:
                continue
    return worst


def _describe(geom):
    if hasattr(geom, "UDegree"):
        return {"degree": [int(geom.UDegree), int(geom.VDegree)], "poles": [int(geom.NbUPoles), int(geom.NbVPoles)]}
    return {"degree": [int(geom.Degree)], "poles": [int(geom.NbPoles)]}


def _check_degree(value, field):
    if not 1 <= int(value) <= NF.MAX_DEGREE:
        raise AsInputError("AS_INPUT_INVALID", "Le degré doit être compris entre 1 et %d." % NF.MAX_DEGREE, location="Nurbs",
                           data={"field": field})
    return int(value)


def _report(topdata, operation, items, label):
    worst = max([i["deviation"] for i in items] or [0.0])
    topdata.diagnostics.info("AS_NURBS_REPORT", location="Nurbs", data={"operation": operation, "items": items, "max_deviation": worst},
                             message_fr="%s : %d élément(s), écart maximal %.4g mm. %s"
                                        % (operation, len(items), worst, label))
    return worst


def _finish(topdata, shapes):
    result = Part.Compound(shapes)
    _journal(topdata, result, "face" if result.Faces else "edge")
    return result


def _pole_text(items):
    return " ; ".join("%s -> %s" % ("x".join(map(str, i["before"]["poles"])), "x".join(map(str, i["after"]["poles"]))) for i in items[:4]) \
        + (" ; …" if len(items) > 4 else "")


# ---------------------------------------------------------------------------
# Rebuild
# ---------------------------------------------------------------------------

def _read_rebuild(obj):
    spec = {"targets": _targets(obj), "du": _check_degree(obj.DegreeU, "DegreeU"), "dv": _check_degree(obj.DegreeV, "DegreeV"),
            "nu": int(obj.PointsU), "nv": int(obj.PointsV)}
    if spec["nu"] < 0 or spec["nv"] < 0:
        raise AsInputError("AS_INPUT_INVALID", "Le nombre de points ne peut pas être négatif (0 = celui de l'original).", location="Nurbs",
                           data={"field": "PointsU"})
    return spec


def _rebuild_one(target, du, dv, nu, nv):
    """(new geometry, old geometry description) of a rebuilt edge or face."""
    if target.ShapeType == "Edge":
        old = _bspline_curve(target)
        n = max(nu or old.NbPoles, du + 1)
        samples = _curve_points(target, min(max(8 * n, 200), 2000))
        poles, _t, _dev = NF.fit_curve(samples, n, du)
        new = _build_curve(poles, du)
        return new, _describe(old), _curve_deviation(target, new)
    old = _bspline_surface(target)
    nu_, nv_ = max(nu or old.NbUPoles, du + 1), max(nv or old.NbVPoles, dv + 1)
    m = min(max(4 * max(nu_, nv_), 40), MAX_SAMPLES)
    poles, _p, _dev = NF.fit_surface(_surface_grid(target, m, m), nu_, nv_, du, dv)
    new = _build_surface(poles, du, dv)
    return new, _describe(old), _surface_deviation(target, new)


def _compute_rebuild(spec, topdata):
    shapes, items = [], []
    for target in spec["targets"]:
        new, before, deviation = _rebuild_one(target, spec["du"], spec["dv"], spec["nu"], spec["nv"])
        shapes.append(new.toShape())
        items.append({"kind": target.ShapeType, "before": before, "after": _describe(new), "deviation": deviation})
    _report(topdata, "Reconstruire", items, "Pôles : %s." % _pole_text(items))
    return _finish(topdata, shapes)


# ---------------------------------------------------------------------------
# Fit within a tolerance
# ---------------------------------------------------------------------------

def _read_fit(obj):
    tol = float(obj.Tolerance)
    if tol <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "La tolérance doit être positive.", location="Nurbs", data={"field": "Tolerance"})
    cap = int(obj.MaxPoints)
    if cap < 3:
        raise AsInputError("AS_INPUT_INVALID", "Nombre maximal de points : au moins 3.", location="Nurbs", data={"field": "MaxPoints"})
    return {"targets": _targets(obj), "du": _check_degree(obj.DegreeU, "DegreeU"), "dv": _check_degree(obj.DegreeV, "DegreeV"),
            "tol": tol, "cap": cap}


def _compute_fit(spec, topdata):
    shapes, items, unmet = [], [], 0
    tol = spec["tol"]
    for target in spec["targets"]:
        if target.ShapeType == "Edge":
            old = _bspline_curve(target)
            samples = _curve_points(target, 600)
            poles, _t, dev, n = NF.smallest_curve_fit(samples, spec["du"], 0.8 * tol, spec["cap"])
            new = _build_curve(poles, spec["du"])
            deviation = _curve_deviation(target, new)
        else:
            old = _bspline_surface(target)
            grid = _surface_grid(target, MAX_SAMPLES // 2, MAX_SAMPLES // 2)
            poles, _p, dev, nu, nv = NF.smallest_surface_fit(grid, spec["du"], spec["dv"], 0.8 * tol, min(spec["cap"], MAX_SAMPLES // 2 - 1))
            new = _build_surface(poles, spec["du"], spec["dv"])
            deviation = _surface_deviation(target, new)
        if deviation > tol:
            unmet += 1
        shapes.append(new.toShape())
        items.append({"kind": target.ShapeType, "before": _describe(old), "after": _describe(new), "deviation": deviation})
    if unmet:
        topdata.diagnostics.warning("AS_TOLERANCE_EXCEEDED", location="Nurbs", data={"tolerance": tol, "unmet": unmet},
                                    message_fr="Ajuster : la tolérance de %.4g mm n'est pas atteinte pour %d élément(s) avec %d points au plus."
                                               % (tol, unmet, spec["cap"]))
    _report(topdata, "Ajuster", items, "Pôles : %s (tolérance %.4g mm)." % (_pole_text(items), tol))
    return _finish(topdata, shapes)


# ---------------------------------------------------------------------------
# Degree change
# ---------------------------------------------------------------------------

def _read_degree(obj):
    return {"targets": _targets(obj), "du": _check_degree(obj.DegreeU, "DegreeU"), "dv": _check_degree(obj.DegreeV, "DegreeV")}


def _compute_degree(spec, topdata):
    shapes, items = [], []
    for target in spec["targets"]:
        if target.ShapeType == "Edge":
            old = _bspline_curve(target)
            if spec["du"] >= old.Degree:
                new = old.copy()
                if spec["du"] > old.Degree:
                    new.increaseDegree(spec["du"])
                deviation = 0.0
            else:                                                       # a lower degree is an approximation with the same pole count
                new, _b, deviation = _rebuild_one(target, spec["du"], spec["dv"], old.NbPoles, 0)
        else:
            old = _bspline_surface(target)
            du, dv = spec["du"], spec["dv"]
            if du >= old.UDegree and dv >= old.VDegree:
                new = old.copy()
                if du > old.UDegree or dv > old.VDegree:
                    new.increaseDegree(du, dv)
                deviation = 0.0
            else:
                new, _b, deviation = _rebuild_one(target, du, dv, old.NbUPoles, old.NbVPoles)
        shapes.append(new.toShape())
        items.append({"kind": target.ShapeType, "before": _describe(old), "after": _describe(new), "deviation": deviation})
    _report(topdata, "Changer le degré", items, "Pôles : %s." % _pole_text(items))
    return _finish(topdata, shapes)


# ---------------------------------------------------------------------------
# Knots
# ---------------------------------------------------------------------------

MODES = ["Insérer", "Supprimer"]
DIRECTIONS = ["U et V", "U", "V"]


def _read_knots(obj):
    tol = float(obj.Tolerance)
    if str(obj.Mode) == "Supprimer" and tol <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "La tolérance doit être positive pour supprimer des nœuds.", location="Nurbs",
                           data={"field": "Tolerance"})
    fraction = float(obj.Parameter)
    if not bool(obj.Automatic) and not 0.0 < fraction < 1.0 and str(obj.Mode) == "Insérer":
        raise AsInputError("AS_INPUT_INVALID", "Position du nœud : un rapport strictement compris entre 0 et 1 est attendu.",
                           location="Nurbs", data={"field": "Parameter"})
    return {"targets": _targets(obj), "mode": str(obj.Mode), "direction": str(obj.Direction), "auto": bool(obj.Automatic),
            "fraction": fraction, "tol": tol}


def _insert_curve_knots(curve, auto, fraction):
    knots = [float(k) for k in curve.getKnots()]
    first, last = knots[0], knots[-1]
    new = [0.5 * (a + b) for a, b in zip(knots[:-1], knots[1:])] if auto else [first + fraction * (last - first)]
    for u in new:
        curve.insertKnot(u, 1, 0.0)


def _remove_curve_knots(curve, tol):
    removed = 0
    for index in range(curve.NbKnots - 1, 1, -1):                       # interior knots (1-based), from the end so the indices stay valid
        try:
            if curve.removeKnot(index, 0, tol):
                removed += 1
        except Exception:
            continue
    return removed


def _insert_surface_knots(surf, direction, auto, fraction):
    for axis in ("U", "V"):
        if direction not in ("U et V", axis):
            continue
        knots = [float(k) for k in (surf.getUKnots() if axis == "U" else surf.getVKnots())]
        first, last = knots[0], knots[-1]
        new = [0.5 * (a + b) for a, b in zip(knots[:-1], knots[1:])] if auto else [first + fraction * (last - first)]
        for u in new:
            (surf.insertUKnot if axis == "U" else surf.insertVKnot)(u, 1, 0.0)


def _remove_surface_knots(surf, direction, tol):
    removed = 0
    for axis in ("U", "V"):
        if direction not in ("U et V", axis):
            continue
        count = surf.NbUKnots if axis == "U" else surf.NbVKnots
        for index in range(count - 1, 1, -1):
            try:
                if (surf.removeUKnot if axis == "U" else surf.removeVKnot)(index, 0, tol):
                    removed += 1
            except Exception:
                continue
    return removed


def _compute_knots(spec, topdata):
    shapes, items, changed = [], [], 0
    for target in spec["targets"]:
        if target.ShapeType == "Edge":
            old = _bspline_curve(target)
            new = old.copy()
            if spec["mode"] == "Insérer":
                _insert_curve_knots(new, spec["auto"], spec["fraction"])
                changed += 1
            else:
                changed += _remove_curve_knots(new, spec["tol"])
            deviation = _curve_deviation(target, new, 60)
        else:
            old = _bspline_surface(target)
            new = old.copy()
            if spec["mode"] == "Insérer":
                _insert_surface_knots(new, spec["direction"], spec["auto"], spec["fraction"])
                changed += 1
            else:
                changed += _remove_surface_knots(new, spec["direction"], spec["tol"])
            deviation = _surface_deviation(target, new, 12)
        shapes.append(new.toShape())
        items.append({"kind": target.ShapeType, "before": _describe(old), "after": _describe(new), "deviation": deviation})
    if spec["mode"] == "Supprimer" and changed == 0:
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Nurbs", data={"tolerance": spec["tol"]},
                                    message_fr="Nœuds : aucun nœud ne peut être supprimé dans la tolérance de %.4g mm." % spec["tol"])
    _report(topdata, "Nœuds (%s)" % spec["mode"].lower(), items, "Pôles : %s." % _pole_text(items))
    return _finish(topdata, shapes)


RebuildProxy = _proxy("AdvancedRebuild", "Rebuild", ("Compound",), _read_rebuild, _compute_rebuild)
FitProxy = _proxy("AdvancedFit", "Fit", ("Compound",), _read_fit, _compute_fit)
DegreeProxy = _proxy("AdvancedChangeDegree", "ChangeDegree", ("Compound",), _read_degree, _compute_degree)
KnotsProxy = _proxy("AdvancedKnots", "Knots", ("Compound",), _read_knots, _compute_knots)


def _new(doc, name):
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Courbes ou faces")
    return obj


def _int(obj, name, doc_str, value):
    _prop(obj, "App::PropertyInteger", name, doc_str)
    setattr(obj, name, value)


def _float(obj, name, doc_str, value):
    _prop(obj, "App::PropertyFloat", name, doc_str)
    setattr(obj, name, value)


def _done(obj, proxy_cls):
    ensure_result_properties(obj)
    proxy_cls(obj)
    obj.Document.recompute()
    return obj


def make_rebuild_object(doc, name="AdvancedRebuild"):
    if doc is None:
        return None
    obj = _new(doc, name)
    _int(obj, "DegreeU", "Degré (U)", 3)
    _int(obj, "DegreeV", "Degré (V)", 3)
    _int(obj, "PointsU", "Nombre de points (U), 0 = comme l'original", 0)
    _int(obj, "PointsV", "Nombre de points (V), 0 = comme l'original", 0)
    return _done(obj, RebuildProxy)


def make_fit_object(doc, name="AdvancedFit"):
    if doc is None:
        return None
    obj = _new(doc, name)
    _float(obj, "Tolerance", "Écart maximal toléré (mm)", 0.01)
    _int(obj, "DegreeU", "Degré (U)", 3)
    _int(obj, "DegreeV", "Degré (V)", 3)
    _int(obj, "MaxPoints", "Nombre maximal de points par direction", 60)
    return _done(obj, FitProxy)


def make_change_degree_object(doc, name="AdvancedChangeDegree"):
    if doc is None:
        return None
    obj = _new(doc, name)
    _int(obj, "DegreeU", "Nouveau degré (U)", 5)
    _int(obj, "DegreeV", "Nouveau degré (V)", 5)
    return _done(obj, DegreeProxy)


def make_knots_object(doc, name="AdvancedKnots"):
    if doc is None:
        return None
    obj = _new(doc, name)
    _prop(obj, "App::PropertyEnumeration", "Mode", "Opération")
    obj.Mode = MODES
    obj.Mode = "Insérer"
    _prop(obj, "App::PropertyEnumeration", "Direction", "Direction")
    obj.Direction = DIRECTIONS
    obj.Direction = "U et V"
    _prop(obj, "App::PropertyBool", "Automatic", "Un nœud au milieu de chaque intervalle")
    obj.Automatic = True
    _float(obj, "Parameter", "Position du nœud (rapport 0 à 1 du domaine)", 0.5)
    _float(obj, "Tolerance", "Écart maximal toléré pour la suppression (mm)", 0.01)
    return _done(obj, KnotsProxy)
