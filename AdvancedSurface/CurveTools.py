# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Outils de courbes : courbe moyenne, courbe par pôles de surface, chanfrein de courbes, congé de sommets (Rhino)

Comparaison avec l'existant : la courbe de raccord (Connect) et le coin (Corner) restent, ainsi que la combinaison (la « courbe à partir
de deux vues » de Rhino) ; l'extrapolation prolonge déjà les courbes. Ce module ajoute ce qui manquait :

  * Courbe moyenne      : courbe à mi-chemin (ou à un rapport donné) entre deux courbes appariées par abscisse curviligne, ajustée par
                          une B-spline à peu de pôles ; les courbes fermées sont réalignées (sens et jointure).
  * Courbe par pôles de surface : rangée de pôles d'une surface, en courbe interpolée ou en courbe dont ce sont les pôles.
  * Chanfrein de courbes : segment entre deux courbes à une distance donnée de leur intersection (prolongée pour des droites), les
                          courbes sont raccourcies et peuvent être jointes.
  * Congé de sommets    : arcs (ou chanfreins) de rayon donné aux sommets d'une polyligne, avec réduction du rayon quand les segments
                          sont trop courts.
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import nurbs_fit as NF
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from HybridOps import _shape
from NurbsStructureOps import _bspline_surface, _build_curve
from WireframeCurves import _proxy
from WireframeFeatures import _journal, _prop


def _vec(p):
    return np.array([p.x, p.y, p.z], float)


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _curve_shape(obj, name):
    shape = _shape(obj, name)
    if not shape.Edges:
        raise AsInputError("AS_INPUT_INVALID", "%s : une courbe est attendue." % name, location="Curves", data={"field": name})
    return shape


def _wire_of(shape):
    return shape if shape.ShapeType == "Wire" else Part.Wire(Part.sortEdges(shape.Edges)[0])


def _samples(shape, count):
    wire = _wire_of(shape)
    return np.array([_vec(p) for p in wire.discretize(Number=count)]), wire.isClosed()


# ---------------------------------------------------------------------------
# Mean curve
# ---------------------------------------------------------------------------

def align_samples(a, b, closed):
    """``b`` re-ordered to follow ``a``: reversed when its ends are closer the other way, cyclically shifted for closed curves."""
    if closed:
        ring_a, ring_b = a[:-1], b[:-1]
        best = None
        for flip in (False, True):
            r = ring_b[::-1] if flip else ring_b
            for shift in range(len(r)):
                d = float(np.sum(np.linalg.norm(ring_a - np.roll(r, shift, axis=0), axis=1)))
                if best is None or d < best[0]:
                    best = (d, flip, shift)
        _d, flip, shift = best
        r = np.roll(ring_b[::-1] if flip else ring_b, shift, axis=0)
        return np.vstack([r, r[:1]])
    straight = np.linalg.norm(a[0] - b[0]) + np.linalg.norm(a[-1] - b[-1])
    crossed = np.linalg.norm(a[0] - b[-1]) + np.linalg.norm(a[-1] - b[0])
    return b[::-1] if crossed < straight else b


def _read_mean(obj):
    weight = float(obj.Weight)
    if not 0.0 <= weight <= 1.0:
        raise AsInputError("AS_INPUT_INVALID", "Le rapport doit être compris entre 0 et 1.", location="Curves", data={"field": "Weight"})
    tol = float(obj.Tolerance)
    if tol <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "La tolérance doit être positive.", location="Curves", data={"field": "Tolerance"})
    return {"c1": _curve_shape(obj, "Curve1"), "c2": _curve_shape(obj, "Curve2"), "weight": weight, "tol": tol}


def _compute_mean(spec, topdata):
    a, closed1 = _samples(spec["c1"], 400)
    b, closed2 = _samples(spec["c2"], 400)
    if closed1 != closed2:
        raise AsInputError("AS_INPUT_INVALID", "Courbe moyenne : les deux courbes doivent être toutes les deux ouvertes ou fermées.", location="Curves",
                           data={"field": "Curve2"})
    b = align_samples(a, b, closed1)
    mid = (1.0 - spec["weight"]) * a + spec["weight"] * b
    poles, _t, dev, n = NF.smallest_curve_fit(mid, 3, 0.5 * spec["tol"], 120)
    result = _build_curve(poles, 3).toShape()
    topdata.diagnostics.info("AS_FIT_REPORT", location="Curves", data={"poles": [n], "max_deviation": float(dev), "points": len(mid)},
                             message_fr="Courbe moyenne : %d pôles, écart à la moyenne des échantillons %.4g mm." % (n, dev))
    _journal(topdata, result, "edge")
    return result


# ---------------------------------------------------------------------------
# Curve through the poles of a surface
# ---------------------------------------------------------------------------

TYPES = ["Interpolée", "Points de contrôle"]
DIRECTIONS = ["U", "V"]


def _read_poles_curve(obj):
    shape = _shape(obj, "Face1")
    if not shape.Faces:
        raise AsInputError("AS_INPUT_INVALID", "Face1 : une face est attendue.", location="Curves", data={"field": "Face1"})
    return {"face": shape.Faces[0], "direction": str(obj.Direction), "index": int(obj.Index), "type": str(obj.CurveType)}


def _compute_poles_curve(spec, topdata):
    surf = _bspline_surface(spec["face"])
    grid = surf.getPoles()
    nu, nv = len(grid), len(grid[0])
    lines = [[grid[i][j] for i in range(nu)] for j in range(nv)] if spec["direction"] == "U" else [list(row) for row in grid]
    count = len(lines)
    if not 0 <= spec["index"] <= count:
        raise AsInputError("AS_INPUT_INVALID", "Rangée %d inexistante : la surface en compte %d dans cette direction (0 = toutes)." % (spec["index"], count),
                           location="Curves", data={"field": "Index"})
    chosen = lines if spec["index"] == 0 else [lines[spec["index"] - 1]]
    curves = []
    for pts in chosen:
        if spec["type"] == TYPES[0]:
            c = Part.BSplineCurve()
            c.interpolate(pts)
            curves.append(c.toShape())
        else:
            curves.append(_build_curve(np.array([_vec(p) for p in pts]), min(3, len(pts) - 1)).toShape())
    result = curves[0] if len(curves) == 1 else Part.Compound(curves)
    topdata.diagnostics.info("AS_NURBS_REPORT", location="Curves", data={"curves": len(curves), "poles": len(chosen[0])},
                             message_fr="Courbe par pôles : %d courbe(s) de %d pôles (direction %s, %s)." % (len(curves), len(chosen[0]), spec["direction"], spec["type"].lower()))
    _journal(topdata, result, "edge")
    return result


# ---------------------------------------------------------------------------
# Curve chamfer
# ---------------------------------------------------------------------------

def _intersection(e1, e2, tol):
    """Point where two curves meet (the infinite lines are intersected when both edges are straight)."""
    inter = e1.section(e2)
    if inter.Vertexes:
        return inter.Vertexes[0].Point
    if type(e1.Curve).__name__ == "Line" and type(e2.Curve).__name__ == "Line":
        l1, l2 = e1.Curve, e2.Curve
        p, d1 = _vec(l1.Location), _vec(l1.Direction)
        q, d2 = _vec(l2.Location), _vec(l2.Direction)
        n = np.cross(d1, d2)
        if np.linalg.norm(n) > 1e-9:
            t = float(np.dot(np.cross(q - p, d2), n)) / float(np.dot(n, n))
            u = float(np.dot(np.cross(q - p, d1), n)) / float(np.dot(n, n))
            a, b = p + t * d1, q + u * d2
            if np.linalg.norm(a - b) <= max(tol, 1e-6):
                return _fc(0.5 * (a + b))
    raise AsInputError("AS_NO_INTERSECTION", "Chanfrein : les deux courbes ne se coupent pas (même en prolongeant des droites).", location="Curves",
                       data={"field": "Curve2"})


def _read_chamfer(obj):
    d1, d2 = float(obj.Distance1), float(obj.Distance2)
    for name, value in (("Distance1", d1), ("Distance2", d2)):
        if value <= default_tolerance().resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "Distance de chanfrein invalide (%g)." % value, location="Curves", data={"field": name})
    c1, c2 = _curve_shape(obj, "Curve1"), _curve_shape(obj, "Curve2")
    if len(c1.Edges) != 1 or len(c2.Edges) != 1:
        raise AsInputError("AS_INPUT_INVALID", "Chanfrein : chaque courbe doit être une seule arête.", location="Curves", data={"field": "Curve1"})
    return {"e1": c1.Edges[0], "e2": c2.Edges[0], "d1": d1, "d2": d2, "flip1": bool(obj.Flip1), "flip2": bool(obj.Flip2), "join": bool(obj.Join),
            "tol": float(obj.JoinTolerance)}


def _chamfer_side(edge, apex, distance, flip, name):
    """(point of the chamfer on ``edge``, kept piece of the edge) : the side of the apex with the longer part, unless ``flip``."""
    curve = edge.Curve
    first, last = edge.FirstParameter, edge.LastParameter
    t0 = curve.parameter(apex)
    before = Part.Edge(curve, first, max(min(t0, last), first)).Length if t0 > first else 0.0
    after = Part.Edge(curve, min(max(t0, first), last), last).Length if t0 < last else 0.0
    forward = (after >= before) != flip                       # keep the part towards ``last`` ?
    room = after if forward else before
    if distance >= room:
        raise AsInputError("AS_INPUT_INVALID", "Chanfrein : la distance %.4g mm dépasse la partie conservée de la courbe (%.4g mm)." % (distance, room),
                           location="Curves", data={"field": name})
    t1 = curve.parameterAtDistance(distance if forward else -distance, t0)
    piece = Part.Edge(curve, t1, last) if forward else Part.Edge(curve, first, t1)
    return curve.value(t1), piece


def _compute_chamfer(spec, topdata):
    apex = _intersection(spec["e1"], spec["e2"], spec["tol"])
    p1, piece1 = _chamfer_side(spec["e1"], apex, spec["d1"], spec["flip1"], "Distance1")
    p2, piece2 = _chamfer_side(spec["e2"], apex, spec["d2"], spec["flip2"], "Distance2")
    segment = Part.makeLine(p1, p2)
    if spec["join"]:
        wire = Part.Wire(Part.sortEdges([piece1, segment, piece2])[0])
        result = wire if wire.isClosed() or len(wire.Edges) == 3 else Part.Compound([piece1, segment, piece2])
    else:
        result = Part.Compound([piece1, segment, piece2])
    topdata.diagnostics.info("AS_RIBBON_BUILT", location="Curves", data={"length": segment.Length},
                             message_fr="Chanfrein de courbes : segment de %.4g mm, distances %.4g / %.4g mm." % (segment.Length, spec["d1"], spec["d2"]))
    _journal(topdata, result, "edge")
    return result


# ---------------------------------------------------------------------------
# Vertex fillet / chamfer of a polyline
# ---------------------------------------------------------------------------

MODES = ["Congé", "Chanfrein"]


def _read_vertex(obj):
    shape = _curve_shape(obj, "Curve1")
    radius = float(obj.Radius)
    if radius <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Rayon ou distance invalide (%g)." % radius, location="Curves", data={"field": "Radius"})
    edges = Part.sortEdges(shape.Edges)
    if len(edges) != 1:
        raise AsInputError("AS_INPUT_INVALID", "Congé de sommets : les segments doivent former une seule chaîne.", location="Curves", data={"field": "Curve1"})
    for e in edges[0]:
        if type(e.Curve).__name__ != "Line":
            raise AsInputError("AS_UNSUPPORTED_SUPPORT", "Congé de sommets : seules les polylignes (segments droits) sont gérées.", location="Curves",
                               data={"field": "Curve1"})
    return {"wire": Part.Wire(edges[0]), "radius": radius, "mode": str(obj.Mode)}


def _polyline_points(wire):
    """Ordered corner points of a wire of straight edges (closed wires repeat their first point)."""
    pts = [_vec(v.Point) for v in wire.OrderedVertexes]
    if wire.isClosed():
        pts.append(pts[0])
    return pts


def round_polyline(points, radius, chamfer=False):
    """Edges of the polyline ``points`` with its corners rounded by arcs of radius ``radius`` (or cut by chamfers of setback ``radius``).

    Returns (edges, scale) where ``scale`` < 1 when the radius had to be reduced to fit the segments."""
    pts = [np.asarray(p, float) for p in points]
    closed = np.linalg.norm(pts[0] - pts[-1]) < 1e-9
    ring = pts[:-1] if closed else pts
    n = len(ring)
    corners = range(n) if closed else range(1, n - 1)
    info = {}
    for i in corners:
        a, v, b = ring[(i - 1) % n], ring[i], ring[(i + 1) % n]
        d1, d2 = (v - a), (b - v)
        l1, l2 = np.linalg.norm(d1), np.linalg.norm(d2)
        d1, d2 = d1 / l1, d2 / l2
        cos = float(np.clip(d1 @ d2, -1.0, 1.0))
        phi = math.acos(cos)                                         # turning angle
        if phi < 1e-6 or abs(math.pi - phi) < 1e-6:
            continue
        setback = radius if chamfer else radius * math.tan(0.5 * phi)
        info[i] = (d1, d2, phi, setback)
    scale = 1.0
    segments = n if closed else n - 1
    for k in range(segments):
        i, j = k, (k + 1) % n
        length = float(np.linalg.norm(ring[j] - ring[i]))
        need = info.get(i, (0, 0, 0, 0.0))[3] + info.get(j, (0, 0, 0, 0.0))[3]
        if need > length:
            scale = min(scale, length / need)
    edges = []
    starts, ends = {}, {}
    for i, (d1, d2, phi, setback) in info.items():
        s = setback * scale
        v = ring[i]
        t1, t2 = v - d1 * s, v + d2 * s
        starts[i], ends[i] = t1, t2
    for k in range(segments):
        i, j = k, (k + 1) % n
        a = ends.get(i, ring[i])
        b = starts.get(j, ring[j])
        if np.linalg.norm(b - a) > 1e-9:
            edges.append(Part.makeLine(_fc(a), _fc(b)))
        if j in info:
            d1, d2, phi, setback = info[j]
            t1, t2, v = starts[j], ends[j], ring[j]
            if chamfer:
                edges.append(Part.makeLine(_fc(t1), _fc(t2)))
            else:
                r = radius * scale
                normal = d2 - d1 * float(d1 @ d2)
                normal /= np.linalg.norm(normal)
                centre = t1 + normal * r
                away = v - centre
                mid = centre + away / np.linalg.norm(away) * r
                edges.append(Part.Arc(_fc(t1), _fc(mid), _fc(t2)).toShape())
    return edges, scale


def _compute_vertex(spec, topdata):
    pts = _polyline_points(spec["wire"])
    edges, scale = round_polyline(pts, spec["radius"], spec["mode"] == MODES[1])
    if not edges:
        raise AsInputError("AS_RESULT_INVALID", "Congé de sommets : aucun sommet à arrondir (segments alignés).", location="Curves")
    if scale < 1.0:
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Curves", data={"scale": scale},
                                    message_fr="Congé de sommets : valeur réduite à %.4g mm pour tenir dans les segments." % (spec["radius"] * scale))
    wire = Part.Wire(Part.sortEdges(edges)[0])
    topdata.diagnostics.info("AS_RIBBON_BUILT", location="Curves", data={"edges": len(edges)},
                             message_fr="%s de sommets : %d segment(s) et arc(s)." % (spec["mode"], len(edges)))
    _journal(topdata, wire, "edge")
    return wire


MeanProxy = _proxy("AdvancedMeanCurve", "MeanCurve", ("Edge", "Wire"), _read_mean, _compute_mean)
PolesCurveProxy = _proxy("AdvancedPolesCurve", "PolesCurve", ("Edge", "Wire", "Compound"), _read_poles_curve, _compute_poles_curve)
ChamferCurveProxy = _proxy("AdvancedChamferCurve", "ChamferCurve", ("Wire", "Compound"), _read_chamfer, _compute_chamfer)
VertexRoundProxy = _proxy("AdvancedVertexRound", "VertexRound", ("Wire",), _read_vertex, _compute_vertex)


def _finish(obj, proxy_cls):
    ensure_result_properties(obj)
    proxy_cls(obj)
    obj.Document.recompute()
    return obj


def make_mean_curve_object(doc, name="AdvancedMeanCurve"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Curve1", "Première courbe")
    _prop(obj, "App::PropertyLinkSub", "Curve2", "Seconde courbe")
    _prop(obj, "App::PropertyFloat", "Weight", "Rapport entre les deux courbes (0 = première, 1 = seconde)")
    _prop(obj, "App::PropertyFloat", "Tolerance", "Écart maximal de l'ajustement (mm)")
    obj.Weight, obj.Tolerance = 0.5, 0.01
    return _finish(obj, MeanProxy)


def make_poles_curve_object(doc, name="AdvancedPolesCurve"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Face1", "Surface")
    _prop(obj, "App::PropertyEnumeration", "Direction", "Direction de la rangée de pôles")
    obj.Direction = DIRECTIONS
    obj.Direction = "U"
    _prop(obj, "App::PropertyInteger", "Index", "Numéro de la rangée (0 = toutes)")
    _prop(obj, "App::PropertyEnumeration", "CurveType", "Type de courbe")
    obj.CurveType = TYPES
    obj.CurveType = TYPES[0]
    obj.Index = 1
    return _finish(obj, PolesCurveProxy)


def make_chamfer_curve_object(doc, name="AdvancedChamferCurve"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Curve1", "Première courbe")
    _prop(obj, "App::PropertyLinkSub", "Curve2", "Seconde courbe")
    _prop(obj, "App::PropertyFloat", "Distance1", "Distance sur la première courbe (mm)")
    _prop(obj, "App::PropertyFloat", "Distance2", "Distance sur la seconde courbe (mm)")
    _prop(obj, "App::PropertyBool", "Flip1", "Garder l'autre côté de la première courbe")
    _prop(obj, "App::PropertyBool", "Flip2", "Garder l'autre côté de la seconde courbe")
    _prop(obj, "App::PropertyBool", "Join", "Joindre les trois éléments")
    _prop(obj, "App::PropertyFloat", "JoinTolerance", "Jeu toléré pour prolonger des droites (mm)")
    obj.Distance1, obj.Distance2, obj.Flip1, obj.Flip2, obj.Join, obj.JoinTolerance = 2.0, 2.0, False, False, True, 0.01
    return _finish(obj, ChamferCurveProxy)


def make_vertex_round_object(doc, name="AdvancedVertexRound"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Curve1", "Polyligne")
    _prop(obj, "App::PropertyEnumeration", "Mode", "Congé ou chanfrein")
    obj.Mode = MODES
    obj.Mode = MODES[0]
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon du congé ou distance du chanfrein (mm)")
    obj.Radius = 2.0
    return _finish(obj, VertexRoundProxy)
