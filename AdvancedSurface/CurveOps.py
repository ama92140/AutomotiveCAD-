# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Courbes (CATIA « Courbe » / Spline, « Courbe isoparamétrique », « Décalage de courbe 3D »)

  Spline        : courbe passant par des points, avec contraintes de tangente (direction, tension) et de courbure
                  (direction, rayon) en des points choisis, type Wilson-Fowler, fermeture, projection sur un support.
  Décalage 3D   : décalage d'une courbe dans les directions normales à la fois à la courbe et à la direction de tirage
                  (courbe plane perpendiculaire au tirage : décalage exact, coins en arcs ; sinon échantillonné, replis retirés).
  Isoparamétrique : courbe à u ou v constant d'une surface, passant par un point, dans la direction choisie
                  (élément de direction, ou U/V ; « Permuter U/V »), limitée à la face.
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


# ---------------------------------------------------------------------------
# Isoparametric curve
# ---------------------------------------------------------------------------

def _read_iso(obj):
    face = _shape(obj, "Support")
    if not face.Faces:
        raise AsInputError("AS_INPUT_INVALID", "Support : une face est attendue.", location="Isoparametric", data={"field": "Support"})
    face = face.Faces[0]
    spec = {"face": face, "point": None, "uv": None, "direction": None, "mode": str(obj.IsoDirection),
            "swap": bool(obj.SwapUV) or not _is_unset(obj.SwapCells)}
    if bool(obj.UseParameters):
        for name in ("U", "V"):
            value = float(getattr(obj, name))
            if not 0.0 <= value <= 1.0:
                raise AsInputError("AS_INPUT_INVALID", "%s : entre 0 et 1 (paramètre normalisé)." % name, location="Isoparametric",
                                   data={"field": name, "value": value})
        spec["uv"] = (float(obj.U), float(obj.V))
    elif not _is_unset(obj.Point):
        spec["point"] = _point_of(_shape(obj, "Point"), 1)
    if not _is_unset(obj.Direction):
        edge = _shape(obj, "Direction")
        if not edge.Edges:
            raise AsInputError("AS_INPUT_INVALID", "Direction : une droite est attendue.", location="Isoparametric", data={"field": "Direction"})
        e = edge.Edges[0]
        t = _v(e.tangentAt(e.FirstParameter))
        spec["direction"] = t
    return spec


def _compute_iso(spec, topdata):
    face, surf = spec["face"], spec["face"].Surface
    u0, u1, v0, v1 = face.ParameterRange
    if spec["uv"] is not None:
        u = u0 + spec["uv"][0] * (u1 - u0)
        v = v0 + spec["uv"][1] * (v1 - v0)
        point = surf.value(u, v)
    elif spec["point"] is not None:
        point = _fc(spec["point"])
        gap = face.distToShape(Part.Vertex(point))
        point_on = gap[1][0][0]
        if gap[0] > default_tolerance().resolution_length * 10:
            topdata.diagnostics.warning("AS_ISO_POINT_PROJECTED", location="Isoparametric", data={"distance": gap[0]},
                                        message_fr="Le point est à %.3g mm du support : il est projeté sur la face." % gap[0])
        u, v = surf.parameter(point_on)
        point = point_on
    else:
        u, v = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
        point = surf.value(u, v)
    # which isoparametric curve: the one whose tangent best follows the direction element, else U / V
    along_u = spec["mode"] == "U"                                  # "U": the curve runs along u (v is constant)
    if spec["direction"] is not None:
        tu, tv = surf.tangent(u, v)
        d = spec["direction"]
        du = abs(float(np.dot(_v(tu), d))) / max(np.linalg.norm(_v(tu)), 1e-12)
        dv = abs(float(np.dot(_v(tv), d))) / max(np.linalg.norm(_v(tv)), 1e-12)
        along_u = du >= dv
    if spec["swap"]:
        along_u = not along_u
    curve = surf.vIso(v) if along_u else surf.uIso(u)
    first, last = (u0, u1) if along_u else (v0, v1)
    edge = curve.toShape(first, last)
    inside = edge.common(face)
    pieces = list(inside.Edges)
    if not pieces:
        raise AsInputError("AS_RESULT_INVALID", "Courbe isoparamétrique : aucune partie dans la face.", location="Isoparametric")
    ref = Part.Vertex(point)
    best = min(pieces, key=lambda e: e.distToShape(ref)[0])
    topdata.diagnostics.info("AS_ISO_BUILT", location="Isoparametric",
                             data={"u": (u - u0) / (u1 - u0) if u1 != u0 else 0.0, "v": (v - v0) / (v1 - v0) if v1 != v0 else 0.0, "along": "u" if along_u else "v"},
                             message_fr="Courbe isoparamétrique à %s constant." % ("v" if along_u else "u"))
    _journal(topdata, best, "edge")
    return best


IsoProxy = _proxy("AdvancedIsoparametric", "Isoparametric", ("Edge", "Wire"), _read_iso, _compute_iso)


def make_isoparametric_object(doc, name="AdvancedIsoparametric"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Support", "Support : surface (face)")
    _prop(obj, "App::PropertyLinkSub", "Point", "Point par lequel passe la courbe (défaut : centre de la face)")
    _prop(obj, "App::PropertyLinkSub", "Direction", "Direction : droite dont la courbe suit le sens")
    _prop(obj, "App::PropertyEnumeration", "IsoDirection", "Direction par défaut : courbe le long de U ou de V")
    obj.IsoDirection = ["U", "V"]
    obj.IsoDirection = "U"
    _prop(obj, "App::PropertyBool", "SwapUV", "Permuter U/V")
    _prop(obj, "App::PropertyLinkSub", "SwapCells", "Cellules permutées : U et V y sont échangés")
    _prop(obj, "App::PropertyBool", "UseParameters", "Définir par paramètres U et V (normalisés de 0 à 1)")
    _prop(obj, "App::PropertyFloat", "U", "Paramètre U normalisé (de 0 à 1)")
    _prop(obj, "App::PropertyFloat", "V", "Paramètre V normalisé (de 0 à 1)")
    obj.SwapUV = obj.UseParameters = False
    obj.U = obj.V = 0.5
    ensure_result_properties(obj)
    IsoProxy(obj)
    obj.Document.recompute()
    return obj


# ---------------------------------------------------------------------------
# 3D curve offset
# ---------------------------------------------------------------------------

_OFFSET_SAMPLES = 240


def _pull_direction(obj):
    if not _is_unset(obj.PullRef):
        ref = obj.PullRef
        target = ref[0]
        subs = [x for x in (ref[1] if isinstance(ref[1], (list, tuple)) else [ref[1]]) if x]
        shape = target.Shape.getElement(subs[0]) if subs else target.Shape
        if shape.Faces:
            from WireframeFeatures import _plane_from_ref
            return _plane_from_ref(ref, "PullRef").normal
        if shape.Edges:
            from WireframeFeatures import _line_from_ref
            return _line_from_ref(ref, "PullRef").direction
        raise AsInputError("AS_INPUT_INVALID", "PullRef : une droite ou un plan est attendu.", location="Offset3D", data={"field": "PullRef"})
    d = _v(obj.Pull)
    if np.linalg.norm(d) < 1e-12:
        raise AsInputError("AS_INPUT_INVALID", "Direction de tirage nulle.", location="Offset3D", data={"field": "Pull"})
    return d


def _read_offset3d(obj):
    shape = _shape(obj, "Curve")
    if not shape.Edges:
        raise AsInputError("AS_INPUT_INVALID", "Décalage 3D : une courbe est attendue.", location="Offset3D", data={"field": "Curve"})
    wire = shape if shape.ShapeType == "Wire" else Part.Wire(Part.__sortEdges__(shape.Edges))
    pull = _pull_direction(obj)
    return {"wire": wire, "pull": pull / np.linalg.norm(pull), "offset": float(obj.Offset), "radius": float(obj.Radius),
            "tension": float(obj.Tension)}


def _wire_samples(wire, n):
    """Points and unit tangents at ``n`` stations spread by length along an ordered wire."""
    edges = wire.OrderedEdges
    total = sum(e.Length for e in edges)
    pts, tans = [], []
    for k in range(n):
        d = total * k / (n - 1)
        acc = 0.0
        for e in edges:
            if d <= acc + e.Length + 1e-12 or e is edges[-1]:
                local = min(max(d - acc, 0.0), e.Length)
                reversed_ = e.Orientation == "Reversed"
                u = e.getParameterByLength(e.Length - local if reversed_ else local)
                t = _v(e.tangentAt(u))
                pts.append(_v(e.valueAt(u)))
                tans.append(-t if reversed_ else t)
                break
            acc += e.Length
    return np.array(pts), np.array(tans)


def _tangent_continuous(wire, max_deg=0.5):
    edges = wire.OrderedEdges
    pairs = list(zip(edges, edges[1:])) + ([(edges[-1], edges[0])] if wire.isClosed() and len(edges) > 1 else [])
    worst = 0.0
    for a, b in pairs:
        ta = _v(a.tangentAt(a.LastParameter)) * (-1 if a.Orientation == "Reversed" else 1)
        tb = _v(b.tangentAt(b.FirstParameter)) * (-1 if b.Orientation == "Reversed" else 1)
        if a.Orientation == "Reversed":
            ta = -_v(a.tangentAt(a.FirstParameter))
        if b.Orientation == "Reversed":
            tb = -_v(b.tangentAt(b.LastParameter))
        worst = max(worst, float(np.degrees(np.arccos(np.clip(np.dot(ta, tb) / (np.linalg.norm(ta) * np.linalg.norm(tb)), -1, 1)))))
    return worst <= max_deg, worst


def _compute_offset3d(spec, topdata):
    wire, pull, offset = spec["wire"], spec["pull"], spec["offset"]
    if abs(offset) <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Décalage nul.", location="Offset3D", data={"field": "Offset"})
    ok, worst = _tangent_continuous(wire)
    if not ok:
        raise AsInputError("AS_INPUT_INVALID", "Le décalage 3D exige une courbe continue en tangence (rupture de %.3g°)." % worst,
                           location="Offset3D", data={"angle": worst})
    pts, tans = _wire_samples(wire, _OFFSET_SAMPLES)
    side = np.cross(pull, tans)
    norms = np.linalg.norm(side, axis=1)
    if np.any(norms < 1e-6):
        raise AsInputError("AS_INPUT_INVALID", "La courbe est colinéaire à la direction de tirage.", location="Offset3D", data={"field": "Pull"})
    side /= norms[:, None]
    # planar curve perpendicular to the pull direction: exact 2D offset (arcs at the corners)
    from advanced_surface_core.wireframe import construct as C
    try:
        plane, rms = C.plane_mean(pts)
        planar = rms <= 1e-4 * max(float(np.ptp(pts, axis=0).max()), 1.0) and abs(float(np.dot(plane.normal, pull))) > np.cos(np.radians(0.5))
    except Exception:
        planar = False
    if planar:
        a, b = wire.makeOffset2D(offset, 0, False, False), wire.makeOffset2D(-offset, 0, False, False)
        probe = pts[0] + offset * side[0]
        shape = min((a, b), key=lambda w: w.distToShape(Part.Vertex(_fc(probe)))[0])
        topdata.diagnostics.info("AS_OFFSET3D_BUILT", location="Offset3D", data={"exact": True},
                                 message_fr="Décalage 3D : courbe plane, décalage exact (coins en arcs).")
        _journal(topdata, shape, "edge")
        return shape
    q = pts + offset * side
    dq = np.gradient(q, axis=0)
    folded = np.einsum("ij,ij->i", dq, tans) <= 0.0
    keep = ~folded
    if folded.any():
        if keep.sum() < 4:
            raise AsInputError("AS_OFFSET3D_FOLD", "Le décalage (%g mm) dépasse le rayon de courbure de la courbe." % abs(offset),
                               location="Offset3D", data={"offset": offset})
        topdata.diagnostics.warning("AS_OFFSET3D_FOLD", location="Offset3D", data={"removed": int(folded.sum())},
                                    message_fr="Le décalage dépasse le rayon de courbure par endroits : %d échantillon(s) en repli retiré(s)." % int(folded.sum()))
    kept = q[keep]
    closed = bool(wire.isClosed()) and not folded.any()
    bs = Part.BSplineCurve()
    kept_pts = [_fc(p) for p in kept]
    if closed:
        bs.interpolate(kept_pts[:-1], PeriodicFlag=True)
    else:
        bs.interpolate(kept_pts)
    shape = bs.toShape()
    topdata.diagnostics.info("AS_OFFSET3D_BUILT", location="Offset3D", data={"exact": False},
                             message_fr="Décalage 3D de %g mm." % offset)
    _journal(topdata, shape, "edge")
    return shape


Offset3DProxy = _proxy("AdvancedOffset3D", "Offset3D", ("Edge", "Wire", "Compound"), _read_offset3d, _compute_offset3d)


def make_offset3d_object(doc, name="AdvancedOffset3D"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Curve", "Courbe à décaler (continue en tangence)")
    _prop(obj, "App::PropertyLinkSub", "PullRef", "Direction de tirage : droite ou plan (sa normale)")
    _prop(obj, "App::PropertyVector", "Pull", "Direction de tirage (si aucune droite ou plan n'est choisi)")
    _prop(obj, "App::PropertyFloat", "Offset", "Décalage (mm, négatif : côté opposé)")
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon des courbes de coin 3D (mm)")
    _prop(obj, "App::PropertyFloat", "Tension", "Tension des courbes de coin 3D")
    obj.Pull = App.Vector(0, 0, 1)
    obj.Offset, obj.Radius, obj.Tension = 5.0, 5.0, 1.0
    ensure_result_properties(obj)
    Offset3DProxy(obj)
    obj.Document.recompute()
    return obj
