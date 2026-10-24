# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Patch : surface ajustée sur des points, des courbes et des bords (Rhino « Patch »)

Les points (sommets, maillage, nuage de points) et les échantillons des courbes sont ajustés par une surface B-spline à ``SegmentsU`` x
``SegmentsV`` portées (voir advanced_surface_core.patch_fit) : paramétrage sur le meilleur plan ou sur une surface de départ,
moindres carrés avec régularisation de plaque mince (rigidité) et attraction éventuelle vers la surface de départ. Si les courbes
forment un contour fermé, la surface peut être limitée à ce contour.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import nurbs_fit as NF
from advanced_surface_core import patch_fit as PF
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from DeviationOps import _source_points
from HybridOps import _shape, _shapes
from NurbsStructureOps import _build_surface, _surface_grid
from WireframeCurves import _proxy
from WireframeFeatures import _is_unset, _journal, _prop

MAX_POINTS = 20000
MIN_POINTS = 6


def _curve_points(obj, spacing):
    shapes = []
    try:
        shapes = _shapes(obj, "Curves")
    except AsInputError:
        return np.zeros((0, 3)), []
    edges = [e for s in shapes for e in s.Edges]
    out = []
    for e in edges:
        count = max(8, int(e.Length / spacing) + 1) if spacing > 0 else 24
        out.extend([p.x, p.y, p.z] for p in (e.valueAt(float(t)) for t in np.linspace(e.FirstParameter, e.LastParameter, count)))
    return np.array(out, float).reshape(-1, 3), edges


def _read(obj):
    try:
        points = _source_points(obj)
    except AsInputError:
        points = np.zeros((0, 3))
    spacing = float(obj.Spacing)
    curve_pts, edges = _curve_points(obj, spacing)
    data = np.vstack([points, curve_pts])
    if len(data) < MIN_POINTS:
        raise AsInputError("AS_INPUT_MISSING", "Patch : choisissez au moins %d points (points, nuage, maillage ou courbes)." % MIN_POINTS,
                           location="Patch", data={"field": "Points"})
    nu, nv, pu, pv = int(obj.SegmentsU), int(obj.SegmentsV), int(obj.DegreeU), int(obj.DegreeV)
    if not (1 <= pu <= NF.MAX_DEGREE and 1 <= pv <= NF.MAX_DEGREE) or nu < 1 or nv < 1:
        raise AsInputError("AS_INPUT_INVALID", "Patch : degrés de 1 à %d et au moins une portée dans chaque direction." % NF.MAX_DEGREE,
                           location="Patch", data={"field": "SegmentsU"})
    if float(obj.Stiffness) < 0.0 or float(obj.Attraction) < 0.0:
        raise AsInputError("AS_INPUT_INVALID", "Patch : la rigidité et l'attraction ne peuvent pas être négatives.", location="Patch",
                           data={"field": "Stiffness"})
    start = None
    if not _is_unset(getattr(obj, "StartSurface", None)):
        start = _shape(obj, "StartSurface")
        if not start.Faces:
            raise AsInputError("AS_INPUT_INVALID", "Patch : la surface de départ doit être une face.", location="Patch",
                               data={"field": "StartSurface"})
        start = start.Faces[0]
    return {"data": data, "edges": edges, "nu": nu + pu, "nv": nv + pv, "pu": pu, "pv": pv, "stiffness": float(obj.Stiffness),
            "attraction": float(obj.Attraction), "start": start, "keep_edges": bool(obj.KeepEdges), "trim": bool(obj.AutoTrim)}


def _start_parameters(face, data):
    """(uv in [0, 1]^2 of the data projected on the start face, domain)."""
    surf = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    uv = np.empty((len(data), 2))
    for k, p in enumerate(data):
        u, v = surf.parameter(App.Vector(*p))
        uv[k] = ((u - u0) / (u1 - u0), (v - v0) / (v1 - v0))
    return np.clip(uv, 0.0, 1.0)


def _start_poles(face, nu, nv, pu, pv):
    """Poles (nu, nv, 3) of the patch grid that best reproduce the start face, with the same linear parameters."""
    m = 30
    grid = _surface_grid(face, m, m)
    s = (np.arange(m) / (m - 1.0))
    uu, vv = np.meshgrid(s, s, indexing="ij")
    uv = np.stack([uu.ravel(), vv.ravel()], axis=1)
    poles, _info = PF.fit_patch(grid.reshape(-1, 3), uv, nu, nv, pu, pv, stiffness=0.0)
    return poles


def _trim(face_surface, edges, tol):
    """Face of ``face_surface`` limited by the closed chain of ``edges`` (None when they do not form a closed contour)."""
    if not edges:
        return None
    try:
        wires = Part.sortEdges(edges)
    except Exception:
        return None
    best = None
    for group in wires:
        wire = Part.Wire(group)
        if wire.isClosed() and (best is None or wire.BoundBox.DiagonalLength > best.BoundBox.DiagonalLength):
            best = wire
    if best is None:
        return None
    pts = best.discretize(Number=240)
    uv, last = [], None
    for p in pts:
        u, v = face_surface.parameter(p)
        if last is None or abs(u - last[0]) + abs(v - last[1]) > 1e-9:
            uv.append((u, v))
            last = (u, v)
    if len(uv) < 4:
        return None
    if abs(uv[0][0] - uv[-1][0]) + abs(uv[0][1] - uv[-1][1]) <= 1e-9:      # closed polygon: the last point is the first one
        uv[-1] = uv[0]
    else:
        uv.append(uv[0])
    segments = [Part.Geom2d.Line2dSegment(App.Base.Vector2d(*a), App.Base.Vector2d(*b)).toShape(face_surface) for a, b in zip(uv[:-1], uv[1:])]
    face = Part.Face(Part.Wire(segments))
    return face if face.isValid() and face.Area > 0.0 else None


def _compute(spec, topdata):
    data = spec["data"]
    if len(data) > MAX_POINTS:
        data = data[np.unique(np.linspace(0, len(data) - 1, MAX_POINTS).astype(int))]
    nu, nv, pu, pv = spec["nu"], spec["nv"], spec["pu"], spec["pv"]
    x0, fixed, frame = None, None, None
    if spec["start"] is not None:
        uv = _start_parameters(spec["start"], data)
        x0 = _start_poles(spec["start"], nu, nv, pu, pv)
        if spec["keep_edges"]:
            fixed = np.zeros((nu, nv), bool)
            fixed[0], fixed[-1], fixed[:, 0], fixed[:, -1] = True, True, True, True
    else:
        uv, frame = PF.plane_parameters(data, margin=0.02 if spec["trim"] else 0.0)
        if spec["keep_edges"]:
            topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Patch", data={"option": "KeepEdges"},
                                        message_fr="Patch : « conserver les bords » demande une surface de départ ; l'option est ignorée.")
    try:
        poles, info = PF.fit_patch(data, uv, nu, nv, pu, pv, spec["stiffness"], x0, spec["attraction"], fixed)
    except (ValueError, np.linalg.LinAlgError) as exc:
        raise AsInputError("AS_INPUT_INVALID", "Patch : ajustement impossible (%s)." % exc, location="Patch") from exc
    surf = _build_surface(poles, pu, pv)
    result = surf.toShape()
    trimmed = False
    if spec["trim"]:
        face = None
        try:
            face = _trim(surf, spec["edges"], 1e-6)
        except Exception:
            face = None
        if face is not None:
            result, trimmed = face, True
        else:
            topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Patch", data={"option": "AutoTrim"},
                                        message_fr="Patch : les courbes ne forment pas un contour fermé, la surface n'est pas limitée.")
    info.update({"poles": [nu, nv], "degree": [pu, pv], "trimmed": trimmed, "stiffness": spec["stiffness"], "start": spec["start"] is not None})
    topdata.diagnostics.info("AS_FIT_REPORT", location="Patch", data=info,
                             message_fr="Patch : %d point(s), %d x %d pôles, écart rms %.4g mm, maximal %.4g mm (rigidité %.4g)%s."
                                        % (info["points"], nu, nv, info["rms"], info["max_deviation"], spec["stiffness"],
                                           ", limité au contour" if trimmed else ""))
    _journal(topdata, result, "face")
    return result


PatchProxy = _proxy("AdvancedPatch", "Patch", ("Face", "Shell", "Compound"), _read, _compute)


def make_patch_object(doc, name="AdvancedPatch"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Points", "Points, nuage de points ou maillage")
    _prop(obj, "App::PropertyLinkSubList", "Curves", "Courbes et bords à approcher")
    _prop(obj, "App::PropertyLinkSub", "StartSurface", "Surface de départ")
    _prop(obj, "App::PropertyFloat", "Stiffness", "Rigidité (grande valeur : surface plus plane)")
    _prop(obj, "App::PropertyFloat", "Attraction", "Attraction vers la surface de départ")
    _prop(obj, "App::PropertyFloat", "Spacing", "Espacement des échantillons sur les courbes (mm, 0 = automatique)")
    _prop(obj, "App::PropertyInteger", "SegmentsU", "Portées en U")
    _prop(obj, "App::PropertyInteger", "SegmentsV", "Portées en V")
    _prop(obj, "App::PropertyInteger", "DegreeU", "Degré en U")
    _prop(obj, "App::PropertyInteger", "DegreeV", "Degré en V")
    _prop(obj, "App::PropertyBool", "KeepEdges", "Conserver les bords de la surface de départ")
    _prop(obj, "App::PropertyBool", "AutoTrim", "Limiter au contour fermé formé par les courbes")
    obj.Stiffness, obj.Attraction, obj.Spacing = 1.0, 1.0, 0.0
    obj.SegmentsU, obj.SegmentsV, obj.DegreeU, obj.DegreeV = 6, 6, 3, 3
    obj.KeepEdges, obj.AutoTrim = False, False
    ensure_result_properties(obj)
    PatchProxy(obj)
    obj.Document.recompute()
    return obj
