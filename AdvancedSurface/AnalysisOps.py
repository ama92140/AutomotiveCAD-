# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Analyses (P5) : peigne de courbure, contrôle de raccord G0-G3, dépouille, distance, courbure

Chaque analyse est une feature : le résultat numérique (statistiques, niveau atteint, points les plus
défavorables) est rangé dans les diagnostics typés (``AS_*_REPORT``, champ ``data``) et une forme de
visualisation est produite (poils du peigne, poils d'erreur, segments min/max, points extrêmes).
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import analysis as AN
from advanced_surface_core import colormap as CM
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.mathkit import direct as _direct
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _Proxy, _proxy
from HybridOps import _ANY, _shape, _shapes

_LEVELS = ["G0", "G1", "G2", "G3"]


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _need_face(shape, name):
    if not shape.Faces:
        raise AsInputError("AS_INPUT_INVALID", "%s : une face est attendue." % name, location="Analysis", data={"field": name})
    return shape.Faces[0]


def _segments(pairs):
    edges = [Part.LineSegment(_fc(a), _fc(b)).toShape() for a, b in pairs if np.linalg.norm(np.asarray(b) - np.asarray(a)) > 1e-9]
    return edges


# ---------------------------------------------------------------------------
# Curve comb
# ---------------------------------------------------------------------------

def _curvature_vector(edge, u):
    try:
        return _v(edge.normalAt(u)) * float(edge.curvatureAt(u))
    except Exception:
        return np.zeros(3)                                 # straight edge: no normal, zero curvature


def _read_comb(obj):
    curve = _shape(obj, "Line1")
    if not curve.Edges:
        raise AsInputError("AS_INPUT_INVALID", "Peigne : une courbe est attendue.", location="Analysis", data={"field": "Line1"})
    density = int(obj.Density)
    if density < 3:
        raise AsInputError("AS_INPUT_INVALID", "Densité du peigne : au moins 3 points.", location="Analysis", data={"field": "Density"})
    return {"edges": curve.Edges, "density": density, "scale": float(obj.Scale), "length": float(obj.HairLength)}


def _compute_comb(spec, topdata):
    pts, kvs = [], []
    for e in spec["edges"]:
        for u in np.linspace(e.FirstParameter, e.LastParameter, spec["density"]):
            pts.append(_v(e.valueAt(float(u))))
            kvs.append(_curvature_vector(e, float(u)))
    stats = AN.curve_stats(kvs)
    scale = spec["scale"] if spec["scale"] > 0 else AN.auto_scale(kvs, spec["length"])
    hairs = AN.comb_hairs(pts, kvs, scale)
    shapes = _segments(hairs)
    ends = [h[1] for h in hairs]
    if len(ends) >= 2 and stats.max_curvature > 1e-12:
        try:
            shapes.append(Part.makePolygon([_fc(p) for p in ends]))
        except Exception:
            pass
    if not shapes:
        shapes = [e for e in spec["edges"]]                  # straight curve: nothing to draw, return the curve itself
    result = Part.Compound(shapes)
    topdata.diagnostics.info(
        "AS_COMB_REPORT", location="Analysis",
        data={"max_curvature": stats.max_curvature, "min_radius": None if math.isinf(stats.min_radius) else stats.min_radius,
              "mean_curvature": stats.mean_curvature, "inflections": stats.inflections, "scale": scale},
        message_fr="Peigne : courbure max %.4g /mm (rayon min %s mm), %d inflexion(s)."
                   % (stats.max_curvature, "∞" if math.isinf(stats.min_radius) else "%.4g" % stats.min_radius, stats.inflections))
    _journal(topdata, result, "edge")
    return result


# ---------------------------------------------------------------------------
# Connect checker
# ---------------------------------------------------------------------------

class _FaceProbe:
    def __init__(self, face):
        self.face = face
        self.surf = face.Surface
        self.centre = face.CenterOfMass

    def uv(self, p):
        return self.surf.parameter(_fc(p))

    def normal(self, u, v):
        n = self.face.normalAt(u, v)
        return np.array([n.x, n.y, n.z])

    def kvec(self, u, v, direction):
        try:
            kmax, kmin = self.surf.curvature(u, v, "Max"), self.surf.curvature(u, v, "Min")
            dmax = self.surf.curvatureDirections(u, v)[0]
            n = self.surf.normal(u, v)
            d = np.asarray(direction, float)
            n3 = np.array([n.x, n.y, n.z])
            d = d - np.dot(d, n3) * n3                     # direction in the tangent plane at (u, v)
            if np.linalg.norm(d) < 1e-9:
                return None
            return AN.normal_curvature_vector(kmax, kmin, [dmax.x, dmax.y, dmax.z], n3, d)
        except Exception:
            return None

    def inward(self, p, tangent):
        u, v = self.uv(p)
        n = self.normal(u, v)
        d = np.cross(n, tangent)
        if np.linalg.norm(d) < 1e-12:
            return None
        d = d / np.linalg.norm(d)
        if np.dot(d, _v(self.centre) - np.asarray(p)) < 0:
            d = -d
        return d


def _closest_edge(fa, fb):
    best = None
    for e in fa.Edges:
        pts = [e.valueAt(e.FirstParameter + (e.LastParameter - e.FirstParameter) * k / 4.0) for k in range(5)]
        score = sum(fb.distToShape(Part.Vertex(p))[0] for p in pts) / 5.0
        if best is None or score < best[0]:
            best = (score, e)
    return best[1]


def _station(edge, pa, pb, t, eps):
    e = edge
    u = e.FirstParameter + t * (e.LastParameter - e.FirstParameter)
    p = _v(e.valueAt(u))
    tangent = _v(e.tangentAt(u))
    q = pb.face.distToShape(Part.Vertex(_fc(p)))[1][0][0]
    q = np.array([q.x, q.y, q.z])
    ua, va = pa.uv(p)
    ub, vb = pb.uv(q)
    da, db = pa.inward(p, tangent), pb.inward(q, tangent)
    ka = pa.kvec(ua, va, da) if da is not None else None
    kb = pb.kvec(ub, vb, db) if db is not None else None
    dka = dkb = None
    if ka is not None and kb is not None:
        pa2, pb2 = p + eps * da, q + eps * db
        ua2, va2 = pa.uv(pa2)
        ub2, vb2 = pb.uv(pb2)
        ka2, kb2 = pa.kvec(ua2, va2, da), pb.kvec(ub2, vb2, db)
        if ka2 is not None and kb2 is not None:
            dka, dkb = (ka2 - ka) / eps, (kb2 - kb) / eps
    return AN.ContinuitySample(t, float(np.linalg.norm(p - q)), pa.normal(ua, va), pb.normal(ub, vb), ka, kb, dka, dkb), p


def _read_checker(obj):
    fa, fb = _need_face(_shape(obj, "Face1"), "Face1"), _need_face(_shape(obj, "Face2"), "Face2")
    n = int(obj.Samples)
    if n < 5:
        raise AsInputError("AS_INPUT_INVALID", "Au moins 5 échantillons.", location="Analysis", data={"field": "Samples"})
    return {"fa": fa, "fb": fb, "n": n, "rounds": int(obj.RefineRounds), "required": str(obj.Required),
            "angle": float(obj.AngleTolerance), "curv": float(obj.CurvatureTolerance), "var": float(obj.VariationTolerance),
            "gap": float(obj.GapTolerance), "hair": float(obj.HairLength)}


def _compute_checker(spec, topdata):
    pa, pb = _FaceProbe(spec["fa"]), _FaceProbe(spec["fb"])
    edge = _closest_edge(spec["fa"], spec["fb"])
    gap_probe = pb.face.distToShape(Part.Vertex(edge.valueAt(edge.FirstParameter)))[0]
    if gap_probe > max(1.0, 0.1 * spec["fa"].BoundBox.DiagonalLength):
        raise AsInputError("AS_NO_COMMON_EDGE", "Aucun bord commun : les faces sont à %.3g mm." % gap_probe, location="Analysis",
                           data={"distance": gap_probe})
    eps = max(0.01 * min(spec["fa"].BoundBox.DiagonalLength, spec["fb"].BoundBox.DiagonalLength), 1e-3)
    ts = list(np.linspace(0.0, 1.0, spec["n"]))
    cache = {}

    def get(t):
        if t not in cache:
            cache[t] = _station(edge, pa, pb, t, eps)
        return cache[t]

    gap_tol = spec["gap"] if spec["gap"] > 0 else None
    for _ in range(max(0, spec["rounds"])):                 # refine around the worst stations
        rep = AN.continuity_report([get(t)[0] for t in ts], gap_tol, spec["angle"], spec["curv"], spec["var"])
        score = [max(r["gap"] / (gap_tol or default_tolerance().resolution_length), r["angle_deg"] / spec["angle"],
                     (r["curvature_delta"] or 0.0) / spec["curv"]) for r in rep.per_sample]
        worst = sorted(range(len(ts)), key=lambda i: -score[i])[:3]
        for i in worst:
            for j in (i - 1, i + 1):
                if 0 <= j < len(ts):
                    ts.append(0.5 * (ts[i] + ts[j]))
        ts = sorted(set(ts))
    stations = [get(t) for t in ts]
    rep = AN.continuity_report([s[0] for s in stations], gap_tol, spec["angle"], spec["curv"], spec["var"])
    level = _LEVELS.index(spec["required"])
    met = rep.achieved != "NONE" and _LEVELS.index(rep.achieved) >= level
    data = {"achieved": rep.achieved, "required": spec["required"], "gap_max": rep.gap_max, "gap_mean": rep.gap_mean,
            "angle_max_deg": rep.angle_max_deg, "curvature_max": rep.curvature_max, "variation_max": rep.variation_max,
            "worst_t": rep.worst_t, "samples": len(stations)}
    msg = "Raccord %s (exigé %s) : écart %.3g mm, angle %.3g°%s%s." % (
        rep.achieved, spec["required"], rep.gap_max, rep.angle_max_deg or 0.0,
        "" if rep.curvature_max is None else ", courbure %.3g /mm" % rep.curvature_max,
        "" if rep.variation_max is None else ", variation %.3g /mm²" % rep.variation_max)
    if met:
        topdata.diagnostics.info("AS_CONNECT_REPORT", location="Analysis", data=data, message_fr=msg)
    else:
        topdata.diagnostics.warning("AS_CONTINUITY_NOT_MET", location="Analysis", data=data, message_fr=msg)
    # error hairs along the edge, on face A's normal side, length proportional to the worst normalised error
    pairs = []
    for (s, p), row in zip(stations, rep.per_sample):
        err = max(row["gap"] / (gap_tol or default_tolerance().resolution_length), row["angle_deg"] / spec["angle"],
                  (row["curvature_delta"] or 0.0) / spec["curv"])
        pairs.append((p, p + s.normal_a / np.linalg.norm(s.normal_a) * spec["hair"] * min(err, 3.0) / 3.0))
    shapes = _segments(pairs)
    shapes.append(Part.makePolygon([_fc(p) for _, p in zip(stations, [st[1] for st in stations])]))
    result = Part.Compound(shapes)
    _journal(topdata, result, "edge")
    return result


# ---------------------------------------------------------------------------
# Draft
# ---------------------------------------------------------------------------

def _read_draft(obj):
    pull = _v(obj.PullDirection)
    if np.linalg.norm(pull) <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Direction de démoulage nulle.", location="Analysis", data={"field": "PullDirection"})
    shapes = _shapes(obj, "Elements")
    faces = [f for s in shapes for f in s.Faces]
    if not faces:
        raise AsInputError("AS_INPUT_INVALID", "Dépouille : des faces sont attendues.", location="Analysis", data={"field": "Elements"})
    return {"faces": faces, "pull": pull, "minimum": float(obj.MinDraft)}


def _compute_draft(spec, topdata):
    angles, weights, per_face = [], [], []
    for index, face in enumerate(spec["faces"], 1):
        u0, u1, v0, v1 = face.ParameterRange
        local = []
        for i in range(6):
            for j in range(6):
                u, v = u0 + (u1 - u0) * (0.05 + 0.9 * i / 5.0), v0 + (v1 - v0) * (0.05 + 0.9 * j / 5.0)
                try:
                    p = face.valueAt(u, v)
                    if not face.isInside(p, default_tolerance().resolution_length, True):
                        continue
                    n = face.normalAt(u, v)
                    local.append(AN.draft_angle_deg([n.x, n.y, n.z], spec["pull"]))
                except Exception:
                    continue
        if not local:
            continue
        per_face.append((index, min(local), max(local), min(abs(a) for a in local)))
        angles.extend(local)
        weights.extend([face.Area / len(local)] * len(local))
    if not angles:
        raise AsInputError("AS_INPUT_INVALID", "Dépouille : aucun point exploitable sur les faces.", location="Analysis")
    summary = AN.draft_summary(angles, weights, spec["minimum"])
    summary["faces"] = [{"face": i, "min_deg": lo, "max_deg": hi} for i, lo, hi, _m in per_face]
    summary["under_draft_faces"] = [i for i, _lo, _hi, least in per_face if least < spec["minimum"]]
    msg = "Dépouille : de %.2f° à %.2f°, %.1f %% de la surface sous %.1f°." % (
        summary["min_deg"], summary["max_deg"], 100.0 * summary["under_fraction"], spec["minimum"])
    if summary["under_fraction"] > 0.0:
        topdata.diagnostics.warning("AS_DRAFT_UNDER", location="Analysis", data=summary, message_fr=msg)
    else:
        topdata.diagnostics.info("AS_DRAFT_REPORT", location="Analysis", data=summary, message_fr=msg)
    result = Part.Compound(spec["faces"])
    _journal(topdata, result, "face")
    return result


# ---------------------------------------------------------------------------
# Distance
# ---------------------------------------------------------------------------

def _samples_on(shape, per_edge=9, grid=6):
    pts = [v.Point for v in shape.Vertexes]
    for e in shape.Edges:
        pts.extend(e.valueAt(e.FirstParameter + (e.LastParameter - e.FirstParameter) * k / (per_edge - 1)) for k in range(per_edge))
    for f in shape.Faces:
        u0, u1, v0, v1 = f.ParameterRange
        for i in range(grid):
            for j in range(grid):
                p = f.valueAt(u0 + (u1 - u0) * i / (grid - 1), v0 + (v1 - v0) * j / (grid - 1))
                if f.isInside(p, 1e-6, True):
                    pts.append(p)
    return pts


def _read_distance(obj):
    return {"a": _shape(obj, "Line1"), "b": _shape(obj, "Line2")}


def _compute_distance(spec, topdata):
    a, b = spec["a"], spec["b"]
    dmin, pairs, _ = a.distToShape(b)
    pmin_a, pmin_b = pairs[0]
    best = (-1.0, None, None)
    for p in _samples_on(a):
        d, pp, _ = b.distToShape(Part.Vertex(p))
        if d > best[0]:
            best = (d, p, pp[0][0])
    dmax, pa, pb = best
    # refine the one-sided maximum with DIRECT on a face/edge of A carrying the worst sample
    host = None
    for f in a.Faces:
        if f.distToShape(Part.Vertex(pa))[0] < 1e-6:
            host = f
            break
    if host is not None:
        u0, u1, v0, v1 = host.ParameterRange

        def neg(x):
            q = host.valueAt(float(x[0]), float(x[1]))
            if not host.isInside(q, 1e-6, True):
                return 0.0
            return -b.distToShape(Part.Vertex(q))[0]
        res = _direct.minimize_direct(neg, [u0, v0], [u1, v1], max_evals=300)
        if -res.fx > dmax:
            q = host.valueAt(float(res.x[0]), float(res.x[1]))
            dmax, pa, pb = -res.fx, q, b.distToShape(Part.Vertex(q))[1][0][0]
    segs = [Part.LineSegment(pmin_a, pmin_b).toShape()] if dmin > 1e-9 else []
    if dmax > 1e-9:
        segs.append(Part.LineSegment(pa, pb).toShape())
    result = Part.Compound(segs) if segs else Part.Compound([Part.Vertex(pmin_a)])
    topdata.diagnostics.info("AS_DISTANCE_REPORT", location="Analysis", data={"min": dmin, "max": dmax},
                             message_fr="Distance : minimale %.4g mm, maximale (de 1 vers 2) %.4g mm." % (dmin, dmax))
    _journal(topdata, result, "edge")
    return result


# ---------------------------------------------------------------------------
# Surface curvature
# ---------------------------------------------------------------------------

def _read_curvature(obj):
    faces = []
    for shape in _shapes(obj, "Elements"):
        faces.extend(shape.Faces)
    if not faces:
        raise AsInputError("AS_INPUT_INVALID", "Courbure : choisissez au moins une face.", location="Analysis", data={"field": "Elements"})
    return {"faces": faces, "mode": str(obj.Mode), "auto": bool(obj.AutoRange), "blue": float(obj.BlueValue), "red": float(obj.RedValue),
            "precision": str(obj.Precision)}


def _compute_curvature(spec, topdata):
    from ColorMapView import curvature_field, deflection_for, refinement_for, sample_faces
    faces = spec["faces"]
    sample = sample_faces(faces, deflection_for(faces, spec["precision"]), True, refinement_for(faces, spec["precision"]))
    ok = None if sample is None else np.isfinite(sample["kmax"]) & np.isfinite(sample["kmin"])
    if sample is None or not ok.any():
        raise AsInputError("AS_INPUT_INVALID", "Courbure : aucun point exploitable.", location="Analysis")
    s = AN.surface_curvature_summary(sample["kmax"][ok], sample["kmin"][ok])
    values, blue, red = curvature_field(sample, spec["mode"], spec["auto"], spec["blue"], spec["red"])
    s.update({"mode": spec["mode"], "blue": float(blue), "red": float(red), "vertices": int(len(ok)),
              "out_of_range": CM.out_of_range_fraction(values[ok], blue, red)})
    unit = "mm" if spec["mode"] in CM.RADIUS_MODES else ("1/mm²" if spec["mode"] == "Gaussienne" else "1/mm")
    topdata.diagnostics.info("AS_CURVATURE_REPORT", location="Analysis", data=s,
                             message_fr="Courbure (%s) : bleu = %.4g %s, rouge = %.4g %s, %.1f %% hors intervalle ; |k| max %.4g /mm, "
                                        "Gauss de %.3g à %.3g, %.0f %% développable."
                                        % (spec["mode"], blue, unit, red, unit, 100 * s["out_of_range"], max(s["kmax_abs"], s["kmin_abs"]),
                                           s["gauss_min"], s["gauss_max"], 100 * s["developable_fraction"]))
    result = Part.Compound(list(faces))                    # same faces : the colour map is drawn on top of them by the view provider
    _journal(topdata, result, "face")
    return result


# ---------------------------------------------------------------------------
# Poles and knots (NX « Show Poles » / « Show Knots »)
# ---------------------------------------------------------------------------

def _read_poles(obj):
    shape = _shape(obj, "Line1")
    if not shape.Faces and not shape.Edges:
        raise AsInputError("AS_INPUT_INVALID", "Pôles et nœuds : une face ou une courbe est attendue.", location="Analysis",
                           data={"field": "Line1"})
    spec = {"shape": shape, "poles": bool(obj.ShowPoles), "net": bool(obj.ShowNet), "knots": bool(obj.ShowKnots)}
    if not (spec["poles"] or spec["net"] or spec["knots"]):
        raise AsInputError("AS_INPUT_INVALID", "Pôles et nœuds : rien à afficher (cochez au moins une option).",
                           location="Analysis", data={"field": "ShowPoles"})
    return spec


def _distinct(values, tol=1e-9):
    out = []
    for v in values:
        if not out or abs(v - out[-1]) > tol:
            out.append(v)
    return out


def _surface_poles(face, spec):
    surf = face.toNurbs().Faces[0].Surface
    grid = surf.getPoles()
    parts = []
    if spec["net"]:
        for row in grid:
            parts.append(Part.makePolygon([App.Vector(p) for p in row]))
        for j in range(len(grid[0])):
            parts.append(Part.makePolygon([App.Vector(row[j]) for row in grid]))
    if spec["poles"]:
        parts.extend(Part.Vertex(App.Vector(p)) for row in grid for p in row)
    if spec["knots"]:
        for u in _distinct(surf.getUKnots())[1:-1]:
            parts.append(surf.uIso(u).toShape())
        for v in _distinct(surf.getVKnots())[1:-1]:
            parts.append(surf.vIso(v).toShape())
    return parts, len(grid) * len(grid[0])


def _curve_poles(edge, spec):
    curve = edge.toNurbs().Edges[0].Curve
    poles = [App.Vector(p) for p in curve.getPoles()]
    parts = []
    if spec["net"] and len(poles) > 1:
        parts.append(Part.makePolygon(poles))
    if spec["poles"]:
        parts.extend(Part.Vertex(p) for p in poles)
    if spec["knots"]:
        parts.extend(Part.Vertex(curve.value(k)) for k in _distinct(curve.getKnots()))
    return parts, len(poles)


def _compute_poles(spec, topdata):
    shape = spec["shape"]
    parts, count = [], 0
    for face in shape.Faces:
        p, n = _surface_poles(face, spec)
        parts.extend(p)
        count += n
    if not shape.Faces:
        for edge in shape.Edges:
            p, n = _curve_poles(edge, spec)
            parts.extend(p)
            count += n
    result = Part.Compound(parts)
    topdata.diagnostics.info("AS_POLES_REPORT", location="Analysis", data={"poles": count},
                             message_fr="Pôles et nœuds : %d pôle(s) affiché(s) en %d élément(s)." % (count, len(parts)))
    _journal(topdata, result, "edge")
    return result


def _color_proxy(name, label, expected, reader, computer, kind):
    """Proxy d'une analyse dont le résultat (les faces analysées) est dessiné en carte de couleur par ColorMapView."""
    def init(self, obj):
        obj.Proxy = self
        try:
            from ColorMapView import attach_color_map_view
            attach_color_map_view(obj)
        except ImportError:
            pass

    def restored(self, obj):
        obj.Proxy = self
        try:
            from ColorMapView import attach_color_map_view
            attach_color_map_view(obj)
        except ImportError:
            pass

    return type(name, (_Proxy,), {"Type": name, "label": label, "expected": expected, "colormap": kind, "__init__": init,
                                  "onDocumentRestored": restored, "reader": staticmethod(reader), "computer": staticmethod(computer)})


PolesProxy = _proxy("AdvancedPoles", "Poles", ("Compound",), _read_poles, _compute_poles)
CombProxy = _proxy("AdvancedCurveComb", "CurveComb", ("Compound",), _read_comb, _compute_comb)
CheckerProxy = _proxy("AdvancedConnectChecker", "ConnectChecker", ("Compound",), _read_checker, _compute_checker)
DraftProxy = _proxy("AdvancedDraftAnalysis", "DraftAnalysis", ("Compound",), _read_draft, _compute_draft)
DistanceProxy = _proxy("AdvancedDistanceAnalysis", "DistanceAnalysis", ("Compound",), _read_distance, _compute_distance)
CurvatureProxy = _color_proxy("AdvancedSurfaceCurvature", "SurfaceCurvature", ("Compound",), _read_curvature, _compute_curvature, "curvature")


def _finish(obj, proxy_cls):
    ensure_result_properties(obj)
    proxy_cls(obj)
    obj.Document.recompute()
    return obj


def _new(doc, name, links=()):
    obj = doc.addObject("Part::FeaturePython", name)
    for n, d in links:
        _prop(obj, "App::PropertyLinkSub", n, d)
    return obj


def make_comb_object(doc, name="AdvancedCurveComb"):
    if doc is None:
        return None
    obj = _new(doc, name, [("Line1", "Courbe à analyser")])
    _prop(obj, "App::PropertyInteger", "Density", "Points par arête")
    _prop(obj, "App::PropertyFloat", "Scale", "Échelle des poils (0 = automatique)")
    _prop(obj, "App::PropertyFloat", "HairLength", "Longueur du poil le plus long en mode automatique (mm)")
    obj.Density, obj.Scale, obj.HairLength = 60, 0.0, 10.0
    return _finish(obj, CombProxy)


def make_poles_object(doc, name="AdvancedPoles"):
    """Pôles, polygone de contrôle et nœuds d'une surface ou d'une courbe (une version NURBS est affichée si besoin)."""
    if doc is None:
        return None
    obj = _new(doc, name, [("Line1", "Face ou courbe")])
    _prop(obj, "App::PropertyBool", "ShowPoles", "Afficher les pôles")
    _prop(obj, "App::PropertyBool", "ShowNet", "Afficher le polygone de contrôle")
    _prop(obj, "App::PropertyBool", "ShowKnots", "Afficher les nœuds (isoparamétriques pour une face)")
    obj.ShowPoles, obj.ShowNet, obj.ShowKnots = True, True, False
    return _finish(obj, PolesProxy)


def make_connect_checker_object(doc, name="AdvancedConnectChecker"):
    if doc is None:
        return None
    obj = _new(doc, name, [("Face1", "Première face"), ("Face2", "Seconde face")])
    _prop(obj, "App::PropertyInteger", "Samples", "Échantillons initiaux le long du bord commun")
    _prop(obj, "App::PropertyInteger", "RefineRounds", "Passes de raffinement autour des maxima")
    _prop(obj, "App::PropertyEnumeration", "Required", "Continuité exigée")
    obj.Required = _LEVELS
    obj.Required = "G1"
    for n, d, v in (("GapTolerance", "Tolérance G0 (mm, 0 = résolution)", 0.0), ("AngleTolerance", "Tolérance G1 (degrés)", 0.5),
                    ("CurvatureTolerance", "Tolérance G2 (1/mm)", 0.01), ("VariationTolerance", "Tolérance G3 (1/mm²)", 0.01),
                    ("HairLength", "Longueur maximale des poils d'erreur (mm)", 10.0)):
        _prop(obj, "App::PropertyFloat", n, d)
        setattr(obj, n, v)
    obj.Samples, obj.RefineRounds = 21, 2
    return _finish(obj, CheckerProxy)


def make_draft_object(doc, name="AdvancedDraftAnalysis"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Faces à analyser")
    _prop(obj, "App::PropertyVector", "PullDirection", "Direction de démoulage")
    _prop(obj, "App::PropertyFloat", "MinDraft", "Dépouille minimale (degrés)")
    obj.PullDirection, obj.MinDraft = App.Vector(0, 0, 1), 3.0
    return _finish(obj, DraftProxy)


def make_distance_object(doc, name="AdvancedDistanceAnalysis"):
    if doc is None:
        return None
    return _finish(_new(doc, name, [("Line1", "Premier élément"), ("Line2", "Second élément")]), DistanceProxy)


def add_color_map_properties(obj):
    """Précision du maillage d'affichage, partagée par les analyses en carte de couleur."""
    _prop(obj, "App::PropertyEnumeration", "Precision", "Précision du maillage d'affichage")
    obj.Precision = ["Rapide", "Normale", "Fine"]
    obj.Precision = "Normale"


def make_curvature_object(doc, name="AdvancedSurfaceCurvature"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Faces à analyser")
    _prop(obj, "App::PropertyEnumeration", "Mode", "Grandeur analysée")
    obj.Mode = CM.CURVATURE_MODES
    obj.Mode = "Gaussienne"
    _prop(obj, "App::PropertyBool", "AutoRange", "Intervalle automatique")
    _prop(obj, "App::PropertyFloat", "BlueValue", "Valeur affichée en bleu")
    _prop(obj, "App::PropertyFloat", "RedValue", "Valeur affichée en rouge")
    obj.AutoRange, obj.BlueValue, obj.RedValue = True, -0.01, 0.01
    add_color_map_properties(obj)
    return _finish(obj, CurvatureProxy)
