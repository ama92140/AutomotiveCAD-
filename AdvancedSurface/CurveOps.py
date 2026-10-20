# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Courbes (CATIA « Courbe » / Spline, « Courbe isoparamétrique », « Décalage de courbe 3D »)

  Spline : courbe passant par des points, avec contraintes de tangente (direction, tension) et de courbure
           (direction, rayon) en des points choisis, type Wilson-Fowler, fermeture, projection sur un support.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import constrained_spline as CS
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.mathkit import spline as _wf
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _shape, _shapes

_PER_SPAN = 32


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


# ---------------------------------------------------------------------------
# Spline
# ---------------------------------------------------------------------------

def _point_of(shape, index):
    if shape.ShapeType == "Vertex":
        return _v(shape.Point)
    if len(shape.Vertexes) == 1 and not shape.Edges:
        return _v(shape.Vertexes[0].Point)
    raise AsInputError("AS_INPUT_INVALID", "Point %d : un point (sommet) est attendu." % index, location="Spline",
                       data={"field": "Points", "index": index})


def _optional_list(values, count, name, is_vector):
    """List property -> per-point values (None for 'no constraint': null vector / zero)."""
    out = []
    for i, x in enumerate(values):
        if is_vector:
            vec = _v(x)
            out.append(None if np.linalg.norm(vec) < 1e-12 else vec)
        else:
            out.append(float(x))
    if len(out) > count:
        raise AsInputError("AS_INPUT_INVALID", "%s : %d valeurs pour %d points." % (name, len(out), count), location="Spline",
                           data={"field": name, "count": len(out), "points": count})
    return out + [None] * (count - len(out))


def _read_spline(obj):
    shapes = _shapes(obj, "Points")
    pts = [_point_of(s, i + 1) for i, s in enumerate(shapes)]
    closed = bool(obj.Closed)
    if len(pts) < 2:
        raise AsInputError("AS_INPUT_MISSING", "Courbe : au moins 2 points (%d)." % len(pts), location="Spline",
                           data={"field": "Points", "count": len(pts)})
    if closed and len(pts) < 3:
        raise AsInputError("AS_INPUT_INVALID", "Courbe fermée : au moins 3 points.", location="Spline", data={"field": "Closed"})
    res = default_tolerance().resolution_length
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            if np.linalg.norm(pts[i] - pts[j]) < res:
                raise AsInputError("AS_INPUT_INVALID", "Les points %d et %d sont plus proches que la résolution (%g mm)." % (i + 1, j + 1, res),
                                   location="Spline", data={"points": [i + 1, j + 1]})
    n = len(pts)
    tangents = _optional_list(obj.TangentDirs, n, "TangentDirs", True)
    tensions = [t if (t is not None and t != 0.0) else 1.0 for t in _optional_list(obj.Tensions, n, "Tensions", False)]
    curv_dirs = _optional_list(obj.CurvatureDirs, n, "CurvatureDirs", True)
    radii = [r if (r is not None and r != 0.0) else None for r in _optional_list(obj.CurvatureRadii, n, "CurvatureRadii", False)]
    start = _v(obj.StartDirection)
    end = _v(obj.EndDirection)
    spec = {"pts": np.array(pts), "closed": closed, "tangents": tangents, "tensions": tensions, "curv_dirs": curv_dirs, "radii": radii,
            "start": None if np.linalg.norm(start) < 1e-12 else start, "end": None if np.linalg.norm(end) < 1e-12 else end,
            "wf": bool(obj.WilsonFowler), "support": None}
    if bool(obj.UseSupport):
        face = _shape(obj, "Support")
        if not face.Faces:
            raise AsInputError("AS_INPUT_INVALID", "Support : un plan ou une surface est attendu.", location="Spline", data={"field": "Support"})
        spec["support"] = face.Faces[0]
    return spec


def _wilson_fowler_samples(spec):
    hs = _wf.wilson_fowler(spec["pts"], closed=spec["closed"], start_tangent=spec["start"], end_tangent=spec["end"])
    s = np.linspace(0.0, 1.0, _PER_SPAN + 1)[:, None]
    out = []
    for k, poles in enumerate(hs.bezier_poles()):
        p0, p1, p2, p3 = (np.asarray(q, float) for q in poles)
        pts = (1 - s) ** 3 * p0 + 3 * s * (1 - s) ** 2 * p1 + 3 * s ** 2 * (1 - s) * p2 + s ** 3 * p3
        out.append(pts if k == 0 else pts[1:])
    return np.vstack(out)


def _fit(samples, closed, end_tangents=None):
    """Interpolating cubic B-spline through the dense samples (exact at every sample, C2). The end tangents are imposed:
    the analytic ones when known, else the chord direction of the first/last sample pair."""
    bs = Part.BSplineCurve()
    pts = [_fc(p) for p in samples]
    if closed:
        bs.interpolate(pts[:-1], PeriodicFlag=True)
        return bs.toShape()
    if end_tangents is None:
        end_tangents = (samples[1] - samples[0], samples[-1] - samples[-2])
    t0, t1 = (np.asarray(t, float) / np.linalg.norm(t) for t in end_tangents)
    params = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(samples, axis=0), axis=1))])
    bs.interpolate(Points=pts, Parameters=[float(x) for x in params], InitialTangent=_fc(t0), FinalTangent=_fc(t1))
    return bs.toShape()


def _project(samples, face):
    out = []
    for p in samples:
        out.append(_v(face.distToShape(Part.Vertex(_fc(p)))[1][0][0]))
    return np.array(out)


def _compute_spline(spec, topdata):
    constrained = any(t is not None for t in spec["tangents"]) or any(r is not None for r in spec["radii"])
    end_tangents = None
    try:
        if spec["wf"]:
            if constrained:
                topdata.diagnostics.warning("AS_SPLINE_WF_IGNORED", location="Spline",
                                            message_fr="Type Wilson-Fowler : seules les directions de départ et d'arrivée sont prises en compte.")
            samples = _wilson_fowler_samples(spec)
        else:
            nodes = CS.constrained_nodes(spec["pts"], spec["closed"], spec["tangents"], spec["tensions"], spec["curv_dirs"],
                                         spec["radii"], spec["start"], spec["end"])
            samples = CS.sample(nodes, _PER_SPAN)
            if not nodes.closed:
                end_tangents = (nodes.v[0], nodes.v[-1])
    except CS.SplineError as exc:
        raise AsInputError("AS_INPUT_INVALID", "Courbe : %s." % exc, location="Spline") from exc
    if spec["support"] is not None:
        samples = _project(samples, spec["support"])
        end_tangents = None                       # the projected curve has other end tangents than the free one
    try:
        shape = _fit(samples, spec["closed"], end_tangents)
    except Part.OCCError as exc:
        raise AsInputError("AS_RESULT_INVALID", "Courbe : ajustement impossible (%s)." % exc, location="Spline") from exc
    topdata.diagnostics.info("AS_SPLINE_BUILT", location="Spline", data={"points": len(spec["pts"]), "constrained": constrained},
                             message_fr="Courbe par %d points%s." % (len(spec["pts"]), ", avec contraintes" if constrained else ""))
    _journal(topdata, shape, "edge")
    return shape


SplineProxy = _proxy("AdvancedSpline", "Spline", ("Edge", "Wire"), _read_spline, _compute_spline)


def make_spline_object(doc, name="AdvancedSpline"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Points", "Points de la courbe")
    _prop(obj, "App::PropertyBool", "Closed", "Fermer la courbe")
    _prop(obj, "App::PropertyBool", "WilsonFowler", "Type Wilson-Fowler")
    _prop(obj, "App::PropertyBool", "UseSupport", "Géométrie sur support (la courbe est projetée)")
    _prop(obj, "App::PropertyLinkSub", "Support", "Support : plan ou surface")
    _prop(obj, "App::PropertyVectorList", "TangentDirs", "Direction de tangente par point (une ligne x y z par point, 0 0 0 = libre)")
    _prop(obj, "App::PropertyFloatList", "Tensions", "Tension de tangente par point (1 = vitesse naturelle)")
    _prop(obj, "App::PropertyVectorList", "CurvatureDirs", "Direction de courbure par point (projetée normalement à la tangente)")
    _prop(obj, "App::PropertyFloatList", "CurvatureRadii", "Rayon de courbure par point (0 = libre ; exige une tangente au même point)")
    _prop(obj, "App::PropertyVector", "StartDirection", "Direction de départ (0 0 0 = libre)")
    _prop(obj, "App::PropertyVector", "EndDirection", "Direction d'arrivée (0 0 0 = libre)")
    obj.Closed = obj.WilsonFowler = obj.UseSupport = False
    obj.TangentDirs, obj.Tensions, obj.CurvatureDirs, obj.CurvatureRadii = [], [], [], []
    ensure_result_properties(obj)
    SplineProxy(obj)
    obj.Document.recompute()
    return obj
