# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Développements et simplification (P4)

  Unfold   : aplatit une face quelconque par transformation conforme aux moindres carrés (LSCM) et
             rapporte la distorsion (aire, angles) ; contour livré comme face plane.
  Develop  : idem, mais pour une face développable : refuse si la distorsion dépasse la tolérance.
  Simplify : fusionne les faces voisines de même surface support (UnifySameDomain) et mesure l'écart
             interne maximal résultat/original (CATIA : MaxInnerDeviation).
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import flatten as FL
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _ANY, _shape, _shapes

_MAX_VERTICES = 4000


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _mesh(face, deflection):
    bb = face.BoundBox
    tol = deflection if deflection > 0 else max(bb.DiagonalLength / 200.0, default_tolerance().resolution_length)
    verts, tris = face.tessellate(tol)
    if len(verts) > _MAX_VERTICES:
        raise AsInputError("AS_INPUT_INVALID",
                           "Maillage trop fin (%d sommets, maximum %d) : augmenter la déflexion." % (len(verts), _MAX_VERTICES),
                           location="Unfold", data={"vertices": len(verts)})
    return np.array([[p.x, p.y, p.z] for p in verts]), np.array(tris, int)


def _plane_frame(origin, direction, normal):
    n = np.asarray(normal, float)
    if np.linalg.norm(n) < 1e-9:
        raise AsInputError("AS_INPUT_INVALID", "Normale du plan de dépliage nulle.", location="Unfold", data={"field": "AxisPlane"})
    n = n / np.linalg.norm(n)
    d = np.asarray(direction, float)
    d = d - np.dot(d, n) * n
    if np.linalg.norm(d) < 1e-9:
        raise AsInputError("AS_INPUT_INVALID", "Direction de référence parallèle à la normale du plan.", location="Unfold",
                           data={"field": "ReferenceDirection"})
    d = d / np.linalg.norm(d)
    return np.asarray(origin, float), d, np.cross(n, d)


def _read_unfold(obj):
    face = _shape(obj, "Line1")
    if not face.Faces:
        raise AsInputError("AS_INPUT_INVALID", "Une face est attendue.", location="Unfold", data={"field": "Line1"})
    return {"face": face.Faces[0], "deflection": float(obj.Deflection),
            "frame": _plane_frame(_v(obj.Origin), _v(obj.ReferenceDirection), _v(obj.AxisPlane)),
            "limit": None}


def _read_develop(obj):
    spec = _read_unfold(obj)
    spec["limit"] = float(obj.MaxDistortion)
    if spec["limit"] <= 0:
        raise AsInputError("AS_INPUT_INVALID", "Tolérance de distorsion invalide.", location="Develop", data={"field": "MaxDistortion"})
    return spec


def _compute_flat(spec, topdata, label):
    verts, tris = _mesh(spec["face"], spec["deflection"])
    try:
        flat = FL.flatten_lscm(verts, tris)
    except FL.FlattenError as exc:
        raise AsInputError("AS_UNFOLD_FAILED", "%s : aplatissement impossible (%s)." % (label, exc), location=label) from exc
    data = {"max_area": flat.max_area_distortion, "mean_area": flat.mean_area_distortion, "max_angle_deg": flat.max_angle_error}
    if spec["limit"] is not None and flat.max_area_distortion > spec["limit"]:
        raise AsInputError("AS_DEVELOP_NOT_DEVELOPABLE",
                           "Surface non développable : distorsion d'aire %.3g > %.3g." % (flat.max_area_distortion, spec["limit"]),
                           location=label, data=data)
    if spec["limit"] is None and flat.max_area_distortion > 0.05:
        topdata.diagnostics.warning("AS_UNFOLD_DISTORTION", location=label, data=data,
                                    message_fr="Dépliage : distorsion d'aire maximale %.1f %% (angle %.1f°)."
                                               % (100.0 * flat.max_area_distortion, flat.max_angle_error))
    else:
        topdata.diagnostics.info("AS_UNFOLD_REPORT", location=label, data=data,
                                 message_fr="%s : distorsion d'aire max %.2g, angle max %.2g°."
                                            % (label, flat.max_area_distortion, flat.max_angle_error))
    origin, ex, ey = spec["frame"]
    pts3 = [origin + p[0] * ex + p[1] * ey for p in flat.uv]
    loops = FL.boundary_loops(flat.triangles)
    if not loops:
        raise AsInputError("AS_UNFOLD_FAILED", "%s : contour introuvable." % label, location=label)

    def area(loop):
        q = flat.uv[loop]
        return 0.5 * float(np.dot(q[:, 0], np.roll(q[:, 1], -1)) - np.dot(q[:, 1], np.roll(q[:, 0], -1)))
    loops.sort(key=lambda lp: -abs(area(lp)))
    wires = [Part.makePolygon([_fc(pts3[i]) for i in lp] + [_fc(pts3[lp[0]])]) for lp in loops]
    face = Part.Face(wires) if len(wires) > 1 else Part.Face(wires[0])
    _journal(topdata, face, "face")
    return face


def _compute_unfold(spec, topdata):
    return _compute_flat(spec, topdata, "Unfold")


def _compute_develop(spec, topdata):
    return _compute_flat(spec, topdata, "Develop")


# ---------------------------------------------------------------------------
# Simplify
# ---------------------------------------------------------------------------

def _read_simplify(obj):
    shapes = _shapes(obj, "Elements")
    limit = float(obj.MaxDeviation)
    if limit <= 0:
        raise AsInputError("AS_INPUT_INVALID", "Écart maximal invalide.", location="Simplify", data={"field": "MaxDeviation"})
    return {"shapes": shapes, "limit": limit}


def _inner_deviation(original, result, grid=5):
    worst = 0.0
    for face in original.Faces:
        u0, u1, v0, v1 = face.ParameterRange
        for i in range(grid):
            for j in range(grid):
                u = u0 + (u1 - u0) * (0.1 + 0.8 * i / (grid - 1))
                v = v0 + (v1 - v0) * (0.1 + 0.8 * j / (grid - 1))
                try:
                    p = face.valueAt(u, v)
                    if face.isInside(p, 1e-6, True):
                        worst = max(worst, result.distToShape(Part.Vertex(p))[0])
                except Exception:
                    continue
    return worst


def _compute_simplify(spec, topdata):
    original = spec["shapes"][0] if len(spec["shapes"]) == 1 else Part.Compound(spec["shapes"])
    if not original.Faces:
        raise AsInputError("AS_INPUT_INVALID", "Simplify : des faces sont attendues.", location="Simplify", data={"field": "Elements"})
    try:
        result = original.removeSplitter()
    except Part.OCCError as exc:
        raise AsInputError("AS_RESULT_INVALID", "Simplify : fusion impossible (%s)." % exc, location="Simplify") from exc
    deviation = _inner_deviation(original, result)
    if deviation > spec["limit"]:
        raise AsInputError("AS_SIMPLIFY_DEVIATION", "Simplify : écart interne %.3g mm > %.3g mm." % (deviation, spec["limit"]),
                           location="Simplify", data={"deviation": deviation, "limit": spec["limit"]})
    topdata.diagnostics.info("AS_SIMPLIFY_DONE", location="Simplify",
                             data={"faces_before": len(original.Faces), "faces_after": len(result.Faces), "deviation": deviation},
                             message_fr="Simplify : %d face(s) -> %d, écart interne max %.2g mm."
                                        % (len(original.Faces), len(result.Faces), deviation))
    _journal(topdata, result, "face")
    return result


UnfoldProxy = _proxy("AdvancedUnfold", "Unfold", ("Face", "Compound"), _read_unfold, _compute_unfold)
DevelopProxy = _proxy("AdvancedDevelop", "Develop", ("Face", "Compound"), _read_develop, _compute_develop)
SimplifyProxy = _proxy("AdvancedSimplify", "Simplify", _ANY, _read_simplify, _compute_simplify)


def _flat_base(doc, name):
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Line1", "Face à aplatir")
    _prop(obj, "App::PropertyFloat", "Deflection", "Déflexion du maillage (mm, 0 = automatique)")
    _prop(obj, "App::PropertyVector", "Origin", "Origine de la face dépliée")
    _prop(obj, "App::PropertyVector", "ReferenceDirection", "Direction de référence (axe X de la face dépliée)")
    _prop(obj, "App::PropertyVector", "AxisPlane", "Normale du plan de dépliage")
    obj.Deflection, obj.Origin = 0.0, App.Vector(0, 0, 0)
    obj.ReferenceDirection, obj.AxisPlane = App.Vector(1, 0, 0), App.Vector(0, 0, 1)
    return obj


def _finish(obj, proxy_cls):
    ensure_result_properties(obj)
    proxy_cls(obj)
    obj.Document.recompute()
    return obj


def make_unfold_object(doc, name="AdvancedUnfold"):
    if doc is None:
        return None
    return _finish(_flat_base(doc, name), UnfoldProxy)


def make_develop_object(doc, name="AdvancedDevelop"):
    if doc is None:
        return None
    obj = _flat_base(doc, name)
    _prop(obj, "App::PropertyFloat", "MaxDistortion", "Distorsion d'aire maximale admise (rapport)")
    obj.MaxDistortion = 0.01
    return _finish(obj, DevelopProxy)


def make_simplify_object(doc, name="AdvancedSimplify"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Éléments à simplifier")
    _prop(obj, "App::PropertyFloat", "MaxDeviation", "Écart interne maximal admis (mm)")
    obj.MaxDeviation = 1e-3
    return _finish(obj, SimplifyProxy)
