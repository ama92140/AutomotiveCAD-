# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Fil de fer (opérations sur supports) : Boundary, Intersection, Projection, Combine, Parallel

Ces opérations s'appuient sur OpenCASCADE (sections, projections, décalages 2D) ; ce module apporte le cadre
GSD : lecture validée des entrées, erreurs typées, journal et niveau d'algorithme.

  Boundary     : contour d'une face (complet ou arête choisie) avec propagation en tangence (< 0,5°)
  Intersection : section de deux éléments (arêtes, faces, volumes)
  Projection   : projection d'une courbe/point sur un support, selon la normale ou une direction
  Combine      : courbe 3D à l'intersection de deux extrusions de courbes planes
  Parallel     : courbe parallèle à une courbe plane à distance donnée (support plan)
"""

import math

import FreeCAD as App
import Part
import numpy as np

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_core.wireframe import construct as C
from advanced_surface_services.common import execute_with_build
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _Proxy, _proxy, _need

_ANY = ("Vertex", "Edge", "Wire", "Compound")


def _shape(obj, name):
    """Shape of a link/sub-link field: the selected sub-element, or the whole object shape."""
    ref = getattr(obj, name, None)
    if _is_unset(ref):
        raise AsInputError("AS_INPUT_MISSING", "%s non défini." % name, location="Wireframe", data={"field": name})
    target = ref[0] if isinstance(ref, (tuple, list)) else ref
    subs = []
    if isinstance(ref, (tuple, list)) and len(ref) > 1:
        subs = [s for s in (ref[1] if isinstance(ref[1], (list, tuple)) else [ref[1]]) if s]
    try:
        shape = target.Shape.getElement(subs[0]) if subs else target.Shape
    except Exception as exc:
        raise AsInputError("AS_ELEMENT_LOST", "%s : élément introuvable (%s)." % (name, exc), location="Wireframe",
                           data={"field": name}) from exc
    if shape.isNull():
        raise AsInputError("AS_INPUT_INVALID", "%s : forme vide." % name, location="Wireframe", data={"field": name})
    return shape


def _unit(vec, name):
    d = _v(vec)
    if np.linalg.norm(d) <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "%s : direction nulle." % name, location="Wireframe", data={"field": name})
    return d / np.linalg.norm(d)


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _wire_of(edges):
    return Part.Wire(Part.__sortEdges__(edges)) if len(edges) > 1 else Part.Wire(edges)


def _result(shape, topdata, empty_code, empty_msg):
    if shape is None or shape.isNull() or not (shape.Edges or shape.Vertexes):
        raise AsInputError(empty_code, empty_msg, location="Wireframe")
    _journal(topdata, shape, "edge" if shape.Edges else "vertex")
    return shape


# ---------------------------------------------------------------------------
# Boundary
# ---------------------------------------------------------------------------

def _tangent_at(edge, vertex_point):
    u = edge.FirstParameter if (edge.valueAt(edge.FirstParameter) - vertex_point).Length <= \
        (edge.valueAt(edge.LastParameter) - vertex_point).Length else edge.LastParameter
    t = _v(edge.tangentAt(u))
    # orient away from the junction vertex: at the end parameter the outgoing direction is -t
    return -t if u == edge.LastParameter and u != edge.FirstParameter else t


def propagate_edges(start, edges, angle_deg, tol=None):
    """Edges reachable from ``start`` through vertices where both tangents are aligned within ``angle_deg``."""
    tol = tol or default_tolerance()
    limit = math.radians(angle_deg)
    chosen = [start]
    todo = [start]
    while todo:
        cur = todo.pop()
        for end in (cur.valueAt(cur.FirstParameter), cur.valueAt(cur.LastParameter)):
            for other in edges:
                if any(other.isSame(c) for c in chosen):
                    continue
                if min((other.valueAt(other.FirstParameter) - end).Length,
                       (other.valueAt(other.LastParameter) - end).Length) > tol.resolution_length:
                    continue
                a, b = _tangent_at(cur, end), _tangent_at(other, end)
                if abs(math.pi - math.acos(float(np.clip(np.dot(a, b), -1, 1)))) <= limit:
                    chosen.append(other)
                    todo.append(other)
    return chosen


PROPAGATIONS = ["Toutes les courbes frontières", "Continuité en point", "Continuité en tangence", "Pas de propagation"]


def _free_edges(parent):
    """Boundary edges of a surface: the edges used by one face only (every edge of a lone face)."""
    return [e for e in parent.Edges if len(parent.ancestorsOfType(e, Part.Face)) <= 1] if parent.Faces else list(parent.Edges)


def _same_point(a, b):
    return (a - b).Length <= default_tolerance().resolution_length


def _touching(edge, others):
    ends = (edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter))
    return [o for o in others if any(_same_point(p, q) for p in ends
                                     for q in (o.valueAt(o.FirstParameter), o.valueAt(o.LastParameter)))]


def _connected(start, pool):
    """Edges of ``pool`` reachable from ``start`` through shared vertices, whatever the angle."""
    chosen, todo = [start], [start]
    while todo:
        cur = todo.pop()
        for other in _touching(cur, pool):
            if not any(other.isSame(c) for c in chosen):
                chosen.append(other)
                todo.append(other)
    return chosen


def _chain_points(edges):
    """Edges in chain order with the start point of each one (and the end of the last)."""
    wire = Part.Wire(Part.__sortEdges__(edges))
    ordered = wire.OrderedEdges
    pts = []
    for e in ordered:
        fwd = e.Orientation == "Forward"
        pts.append(e.valueAt(e.FirstParameter if fwd else e.LastParameter))
    last = ordered[-1]
    pts.append(last.valueAt(last.LastParameter if last.Orientation == "Forward" else last.FirstParameter))
    return ordered, pts, wire.isClosed()


def _limit_chain(edges, picked, limits):
    """Part of the chain ``edges`` that contains ``picked`` and is bounded by the limit points (one or two)."""
    ordered, pts, closed = _chain_points(edges)
    n = len(ordered)
    mid = lambda e: e.valueAt(0.5 * (e.FirstParameter + e.LastParameter))                          # noqa: E731
    k = next(i for i, e in enumerate(ordered) if _same_point(mid(e), mid(picked)))                  # ordered edges are copies
    idx = []
    for p in limits:
        hits = [i for i in range(n + (0 if closed else 1)) if _same_point(pts[i], p)]
        if not hits:
            raise AsInputError("AS_INPUT_INVALID", "Limite : le point n'appartient pas à la courbe frontière.",
                               location="Wireframe", data={"field": "Limit1"})
        idx.append(hits[0])
    if not closed:
        a = max([i for i in idx if i <= k], default=0)
        b = min([i for i in idx if i > k], default=n)
        return ordered[a:b]
    if len(idx) == 1:                                             # closed curve cut open at the limit
        return ordered[idx[0]:] + ordered[:idx[0]]
    start = min(idx, key=lambda i: (k - i) % n)
    stop = min(idx, key=lambda i: ((i - k) % n) or n)
    count = ((stop - start) % n) or n
    return [ordered[(start + t) % n] for t in range(count)]


def _read_boundary(obj):
    shape = _shape(obj, "Line1")
    ref = obj.Line1
    target = ref[0] if isinstance(ref, (tuple, list)) else ref
    mode = str(obj.Propagation) if hasattr(obj, "Propagation") else None
    limits = []
    for name in ("Limit1", "Limit2"):
        if hasattr(obj, name) and not _is_unset(getattr(obj, name)):
            limits.append(_shape(obj, name).Vertexes[0].Point)
    if mode is None:                                                 # objects saved before the CATIA dialog
        mode = PROPAGATIONS[2] if (shape.ShapeType == "Edge" and bool(getattr(obj, "Propagate", False))) else \
            PROPAGATIONS[3] if shape.ShapeType == "Edge" else PROPAGATIONS[0]
    if shape.ShapeType == "Edge":
        parent = target.Shape
        pool = _free_edges(parent)
        if not any(shape.isSame(e) for e in pool):
            pool = list(parent.Edges)
        return {"edge": shape, "pool": pool, "mode": mode, "angle": float(getattr(obj, "PropagationAngle", 0.5)),
                "limits": limits}
    if not shape.Faces:
        raise AsInputError("AS_INPUT_INVALID", "Boundary : une face ou une arête est attendue.", location="Wireframe",
                           data={"field": "Line1"})
    face = shape.Faces[0]
    edges = list(face.OuterWire.Edges) if shape.ShapeType == "Face" and mode != PROPAGATIONS[0] else _free_edges(shape)
    return {"edges": edges, "mode": "faces", "limits": limits}


def _compute_boundary(spec, topdata):
    if spec["mode"] == "faces":
        edges = spec["edges"]
    else:
        mode, edge, pool = spec["mode"], spec["edge"], spec["pool"]
        if mode == PROPAGATIONS[3]:
            edges = [edge]
        elif mode == PROPAGATIONS[2]:
            edges = propagate_edges(edge, pool, spec["angle"])
        elif mode == PROPAGATIONS[1]:
            edges = _connected(edge, pool)
        else:                                                         # all the boundary curves of the surface
            edges = pool
        if spec["limits"] and edge is not None:
            comp = _connected(edge, edges)
            edges = _limit_chain(comp, edge, spec["limits"])
    if len(edges) == 1:
        shape = edges[0]
    else:
        try:
            shape = Part.Wire(Part.__sortEdges__(edges))
        except Part.OCCError:
            shape = Part.Compound(edges)                              # several disjoint boundary curves
    return _result(shape, topdata, "AS_RESULT_INVALID", "Boundary : aucune arête.")


# ---------------------------------------------------------------------------
# Intersection
# ---------------------------------------------------------------------------

CURVE_RESULTS = ["Courbe", "Points"]
SOLID_RESULTS = ["Contour", "Surface"]
_INFINITE = 1e4                                  # mm : length of a linear support "extended" for the intersection


def _read_intersection(obj):
    return {"a": _shape(obj, "Line1"), "b": _shape(obj, "Line2"),
            "ext": (bool(obj.ExtendLinear1), bool(obj.ExtendLinear2)), "curve_result": str(obj.CurveResult),
            "solid_result": str(obj.SolidResult), "extrapolate": bool(obj.ExtrapolateFirst),
            "segments": bool(obj.NonIntersecting)}


def _extended(shape, with_conics):
    """Linear supports (a straight edge, a planar face) extended far beyond their limits; with ``with_conics`` a circular arc
    becomes the full circle. Anything else is returned unchanged."""
    if shape.Faces and not shape.Solids and len(shape.Faces) == 1:
        surf = shape.Faces[0].Surface
        if type(surf).__name__ == "Plane":
            return Part.Plane(surf).toShape(-_INFINITE, _INFINITE, -_INFINITE, _INFINITE)
        return shape
    if len(shape.Edges) == 1 and not shape.Faces:
        e = shape.Edges[0]
        curve = e.Curve
        kind = type(curve).__name__
        if kind in ("Line", "LineSegment"):
            p0, p1 = e.valueAt(e.FirstParameter), e.valueAt(e.LastParameter)
            d = p1 - p0
            if d.Length > 1e-12:
                d.normalize()
                return Part.LineSegment(p0 - d * _INFINITE, p0 + d * _INFINITE).toShape()
        elif with_conics and kind in ("ArcOfCircle", "Circle"):
            return Part.Circle(curve.Center, curve.Axis, curve.Radius).toShape()
    return shape


def _compute_intersection(spec, topdata):
    a, b = spec["a"], spec["b"]
    if spec["ext"][0] or spec["segments"]:
        a = _extended(a, False)
    if spec["ext"][1] or spec["segments"]:
        b = _extended(b, False)
    if spec["extrapolate"]:
        a = _extended(a, True)
    solid_vs_surface = (a.Solids and not b.Solids and b.Faces) or (b.Solids and not a.Solids and a.Faces)
    try:
        if solid_vs_surface and spec["solid_result"] == "Surface":          # the part of the surface inside the solid
            sec = (a.common(b) if a.Solids else b.common(a))
        else:
            sec = a.section(b)
    except Part.OCCError as exc:
        raise AsInputError("AS_INPUT_INVALID", "Intersection : calcul impossible (%s)." % exc, location="Wireframe") from exc
    curves_only = not (a.Faces or b.Faces or a.Solids or b.Solids)
    if curves_only and spec["curve_result"] == "Points":
        verts = list(sec.Vertexes)
        sec = verts[0] if len(verts) == 1 else Part.Compound(verts) if verts else sec
    elif sec.Edges and not sec.Faces:
        try:
            sec = Part.Wire(Part.__sortEdges__(sec.Edges)) if len(sec.Edges) > 1 else sec.Edges[0]
        except Exception:
            pass
    return _result(sec, topdata, "AS_NO_INTERSECTION", "Les éléments ne se coupent pas.")


# ---------------------------------------------------------------------------
# Projection
# ---------------------------------------------------------------------------

PROJECTION_TYPES = ["Normale", "Selon une direction"]
SMOOTHING = ["Aucun", "Tangence", "Courbure"]
COMBINE_TYPES = ["Normales", "Selon des directions"]
_CONTINUITY = {"Tangence": "C1", "Courbure": "C2"}


def _read_projection(obj):
    spec = {"curve": _shape(obj, "Line1"), "support": _shape(obj, "Line2"), "dir": None,
            "nearest": bool(obj.NearestSolution), "smoothing": str(obj.Smoothing)}
    if not spec["support"].Faces:
        raise AsInputError("AS_INPUT_INVALID", "Projection : le support doit contenir une face.", location="Wireframe",
                           data={"field": "Line2"})
    if str(obj.SubType) == "Selon une direction":
        spec["dir"] = _unit(obj.Direction, "Direction")
    return spec


def _components(shape):
    """Connected pieces of a curve result (wires, or lone edges)."""
    edges = shape.Edges
    if len(edges) <= 1:
        return [shape]
    return [Part.Wire(g) if len(g) > 1 else g[0] for g in Part.sortEdges(edges)]


def _all_components(shape):
    pieces = _components(shape)
    return pieces[0] if len(pieces) == 1 else Part.Compound(pieces)


def _nearest_component(shape, reference):
    """The connected piece of ``shape`` closest to ``reference`` (CATIA « Solution la plus proche »)."""
    pieces = _components(shape)
    if len(pieces) <= 1:
        return shape
    return min(pieces, key=lambda c: c.distToShape(reference)[0])


def _smooth(shape, mode):
    """Each connected piece replaced by one B-spline approximating it with G1 (tangence) or G2 (courbure) continuity."""
    out = []
    for piece in _components(shape):
        try:
            pts = piece.discretize(Number=max(60, 12 * len(piece.Edges)))
            bs = Part.BSplineCurve()
            bs.approximate(Points=pts, DegMin=3, DegMax=8, Tolerance=1e-3, Continuity=_CONTINUITY[mode])
            out.append(bs.toShape())
        except Exception:
            out.append(piece)                                       # not approximable (point, degenerate): keep as is
    return out[0] if len(out) == 1 else Part.Compound(out)


def _compute_projection(spec, topdata):
    support, curve = spec["support"], spec["curve"]
    try:
        if spec["dir"] is None:
            res = support.project([curve])
        else:
            res = support.makeParallelProjection(curve, _fc(spec["dir"]))
    except Part.OCCError as exc:
        raise AsInputError("AS_PROJECTION_EMPTY", "Projection impossible (%s)." % exc, location="Wireframe") from exc
    if res.Edges and spec["nearest"]:
        res = _nearest_component(res, curve)
    elif res.Edges and len(res.Edges) > 1:
        res = _all_components(res)
    if res.Edges and spec["smoothing"] in _CONTINUITY:
        res = _smooth(res, spec["smoothing"])
    return _result(res, topdata, "AS_PROJECTION_EMPTY", "La projection ne produit aucune géométrie.")


# ---------------------------------------------------------------------------
# Combine
# ---------------------------------------------------------------------------

def _planar_normal(shape, name):
    """Normal of the plane of a planar curve (the « Normales » type extrudes each curve along its own plane normal)."""
    pts = []
    for e in shape.Edges:
        pts.extend(_v(e.valueAt(u)) for u in np.linspace(e.FirstParameter, e.LastParameter, 17))
    try:
        plane, rms = C.plane_mean(pts)
    except AsInputError:
        plane, rms = None, None
    if plane is None or rms > default_tolerance().resolution_length * 10:
        raise AsInputError("AS_INPUT_INVALID", "Combinaison « Normales » : %s doit être une courbe plane non rectiligne." % name,
                           location="Wireframe", data={"field": name})
    return np.asarray(plane.normal, float)


def _read_combine(obj):
    a, b = _shape(obj, "Line1"), _shape(obj, "Line2")
    if str(obj.SubType) == "Normales":
        da, db = _planar_normal(a, "Line1"), _planar_normal(b, "Line2")
    else:
        da, db = _unit(obj.Direction, "Direction"), _unit(obj.Direction2, "Direction2")
    return {"a": a, "b": b, "da": da, "db": db, "nearest": bool(obj.NearestSolution)}


def _extrude_both(shape, d, length):
    """Extrusion of a curve in both senses along ``d`` (a surface of 2·length)."""
    moved = shape.copy()
    moved.translate(_fc(-d * length))
    return moved.extrude(_fc(2.0 * d * length))


def _compute_combine(spec, topdata):
    bb = spec["a"].BoundBox
    bb.add(spec["b"].BoundBox)
    length = max(bb.DiagonalLength, default_tolerance().resolution_length) * 2.0
    sa, sb = _extrude_both(spec["a"], spec["da"], length), _extrude_both(spec["b"], spec["db"], length)
    sec = sa.section(sb)
    if sec.Edges and spec["nearest"]:
        sec = _nearest_component(sec, spec["a"])
    elif sec.Edges:
        sec = _all_components(sec)
    return _result(sec, topdata, "AS_NO_INTERSECTION", "Combine : les extrusions ne se coupent pas.")


# ---------------------------------------------------------------------------
# Parallel
# ---------------------------------------------------------------------------

CORNER_TYPES = ["Pointu", "Arrondi"]
PARALLEL_MODES = ["Euclidien", "Géodésique"]


def _law_object(obj):
    ref = getattr(obj, "Law", None)
    return ref[0] if isinstance(ref, (tuple, list)) else ref


def _curved_support(obj, curve):
    """Face of the ``Support`` field when the parallel must be drawn on it: a curved surface, or a plane the curve does not
    lie on (the curve is then projected first). None for a plane holding the curve (exact planar offset)."""
    if _is_unset(getattr(obj, "Support", None)):
        return None
    support = _shape(obj, "Support")
    if not support.Faces:
        return None
    face = support.Faces[0]
    if type(face.Surface).__name__ != "Plane":
        return face
    plane = face.Surface
    for e in curve.Edges:
        for u in np.linspace(e.FirstParameter, e.LastParameter, 5):
            if abs((e.valueAt(u) - plane.Position).dot(plane.Axis)) > 1e-4:
                return face
    return None


def _walk(surf, point, direction, distance, steps=8):
    """Point reached from ``point`` after ``distance`` along ``direction`` while staying on the surface."""
    h = distance / steps
    q = point
    for _ in range(steps):
        u, v = surf.parameter(_fc(q + direction * h))
        q = _v(surf.value(u, v))
        n = _v(surf.normal(u, v))
        direction = direction - n * float(np.dot(direction, n))
        norm = np.linalg.norm(direction)
        if norm < 1e-12:
            break
        direction = direction / norm
    return q


def _parallel_on_surface(spec, topdata):
    """Parallel of a curve on a curved surface: samples are projected on the surface (when the curve does not lie on it),
    then each one is moved by ``d`` along the surface, perpendicular to the curve (Euclidean : chord ``d`` ; geodesic :
    length ``d`` along the surface)."""
    face, wire, d = spec["face"], spec["wire"], spec["d"]
    surf = face.Surface
    count = max(60, min(400, int(wire.Length / max(abs(d), 1e-3) * 4) + 60))
    raw = [_v(p) for p in wire.discretize(count)]
    pts, moved = [], 0.0
    for p in raw:
        u, v = surf.parameter(_fc(p))
        q = _v(surf.value(u, v))
        moved = max(moved, float(np.linalg.norm(q - p)))
        pts.append(q)
    if moved > 1e-4:
        topdata.diagnostics.info("AS_PARALLEL_PROJECTED", location="Wireframe", data={"max_shift": moved},
                                 message_fr="Parallèle : la courbe ne repose pas sur le support, elle est d'abord projetée "
                                            "sur la surface (écart maximal %.4g mm)." % moved)
    closed = wire.isClosed()
    sides = [1.0, -1.0] if spec["both"] else [-1.0 if spec["reverse"] else 1.0]
    results = []
    for sign in sides:
        out = []
        for i, p in enumerate(pts):
            a = pts[i - 1] if (closed or i > 0) else pts[0]
            b = pts[(i + 1) % len(pts)] if closed else pts[min(i + 1, len(pts) - 1)]
            u, v = surf.parameter(_fc(p))
            n = _v(surf.normal(u, v))
            side = np.cross(n, b - a)
            if np.linalg.norm(side) < 1e-12:
                raise AsInputError("AS_RESULT_INVALID", "Parallel : tangente à la courbe indéterminée.", location="Wireframe")
            side = side / np.linalg.norm(side) * sign * (1.0 if d > 0 else -1.0)
            g = abs(d)
            q = _walk(surf, p, side, g)
            if spec["mode"] == "Euclidien":                                  # make the chord, not the arc, equal to |d|
                for _ in range(4):
                    chord = float(np.linalg.norm(q - p))
                    if chord < 1e-12:
                        break
                    g *= abs(d) / chord
                    q = _walk(surf, p, side, g)
            out.append(q)
        curve = Part.BSplineCurve()
        if closed:
            curve.interpolate([_fc(q) for q in out[:-1]], PeriodicFlag=True)
        else:
            curve.interpolate([_fc(q) for q in out])
        results.append(curve.toShape())
    return Part.Compound(results) if len(results) > 1 else results[0]


def _read_parallel(obj):
    curve = _shape(obj, "Line1")
    edges = curve.Edges
    if not edges:
        raise AsInputError("AS_INPUT_INVALID", "Parallel : courbe attendue.", location="Wireframe", data={"field": "Line1"})
    wire = curve if curve.ShapeType == "Wire" else Part.Wire(edges)
    face = _curved_support(obj, curve)
    if face is not None:
        if str(getattr(obj, "OffsetMode", "Constante")) == "Loi" or _law_object(obj) is not None:
            raise AsInputError("AS_UNSUPPORTED_SUPPORT", "Parallel : la loi n'est gérée que sur un support plan.",
                               location="Wireframe", data={"field": "Law"})
        d = float(obj.Distance)
        if abs(d) <= default_tolerance().resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "Parallel : distance nulle.", location="Wireframe", data={"field": "Distance"})
        side_point = None
        if not _is_unset(getattr(obj, "RefPoint", None)):
            from WireframeFeatures import _point_of
            side_point = _point_of(obj.RefPoint, "RefPoint")
        return {"face": face, "wire": wire, "d": d, "reverse": bool(obj.Reverse), "both": bool(obj.BothSides),
                "mode": str(obj.ParallelMode), "side_point": side_point, "smoothing": str(obj.Smoothing)}
    pts = []
    for e in edges:
        pts.extend(_v(e.valueAt(u)) for u in np.linspace(e.FirstParameter, e.LastParameter, 7))
    try:
        plane, rms = C.plane_mean(pts)
    except AsInputError:
        # collinear points: any plane containing the line, normal given by the support
        plane, rms = None, 0.0
    if plane is not None and rms > default_tolerance().resolution_length * 10:
        raise AsInputError("AS_UNSUPPORTED_SUPPORT",
                           "Parallel : seul le support plan est géré (écart au plan moyen %.3g mm)." % rms,
                           location="Wireframe", data={"rms": rms})
    normal = None if plane is None else np.asarray(plane.normal, float)
    if not _is_unset(getattr(obj, "Support", None)):                      # the support plane gives the side direction
        from WireframeFeatures import _plane_from_ref
        normal = np.asarray(_plane_from_ref(obj.Support, "Support").normal, float)
    common = {"wire": wire, "reverse": bool(obj.Reverse), "both": bool(obj.BothSides), "smoothing": str(obj.Smoothing),
              "side_point": None}
    if not _is_unset(getattr(obj, "RefPoint", None)):
        from WireframeFeatures import _point_of
        common["side_point"] = _point_of(obj.RefPoint, "RefPoint")
    law_obj = _law_object(obj)
    if str(getattr(obj, "OffsetMode", "Constante")) == "Loi" or law_obj is not None:
        from LawOps import law_plane_normal, law_values
        if law_obj is None:
            raise AsInputError("AS_INPUT_MISSING", "Loi non définie.", location="Wireframe", data={"field": "Law"})
        # a straight curve has no plane of its own: use the plane of the law (reference line + definition curve)
        normal = law_plane_normal(law_obj) if normal is None else normal
        return dict(common, law=law_values(law_obj), normal=normal)
    d = float(obj.Distance)
    if abs(d) <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Parallel : distance nulle.", location="Wireframe", data={"field": "Distance"})
    return dict(common, d=d, normal=normal, round=str(obj.Corner) == "Arrondi")


def _offset_constant(wire, d, normal, rounded):
    """Planar offset of ``wire`` by the signed distance ``d`` (a lone straight edge is simply translated)."""
    edges = wire.Edges
    if len(edges) == 1 and type(edges[0].Curve).__name__ in ("Line", "LineSegment") and normal is not None:
        e = edges[0]
        t = e.tangentAt(e.FirstParameter)
        side = _fc(np.cross(normal, _v(t)))
        side.normalize()
        shift = side * d                                                  # baked in the geometry, not in a Placement
        return Part.LineSegment(e.valueAt(e.FirstParameter) + shift, e.valueAt(e.LastParameter) + shift).toShape()
    return wire.makeOffset2D(d, 0 if rounded else 2, False, not wire.isClosed())


def _compute_parallel(spec, topdata):
    sign = -1.0 if spec["reverse"] else 1.0
    if "face" in spec:
        res = _parallel_on_surface(spec, topdata)
        if spec["side_point"] is not None and not spec["both"]:           # keep the side of the chosen point
            other = _parallel_on_surface(dict(spec, reverse=not spec["reverse"]), topdata)
            probe = Part.Vertex(_fc(spec["side_point"]))
            res = min((res, other), key=lambda w: w.distToShape(probe)[0])
    elif "law" in spec:
        from LawOps import variable_offset
        res = variable_offset(spec["wire"], spec["normal"], spec["law"] * sign, spec["both"])
    else:
        try:
            plus = _offset_constant(spec["wire"], spec["d"] * sign, spec["normal"], spec["round"])
            minus = _offset_constant(spec["wire"], -spec["d"] * sign, spec["normal"], spec["round"])
        except Part.OCCError as exc:
            raise AsInputError("AS_RESULT_INVALID", "Parallel : décalage impossible (%s)." % exc, location="Wireframe") from exc
        if spec["both"]:
            res = Part.Compound([plus, minus])
        elif spec["side_point"] is not None:                              # the side of the chosen point
            probe = Part.Vertex(_fc(spec["side_point"]))
            res = min((plus, minus), key=lambda w: w.distToShape(probe)[0])
        else:
            res = plus
    if res.Edges and spec["smoothing"] in _CONTINUITY:
        res = _smooth(res, spec["smoothing"])
    return _result(res, topdata, "AS_RESULT_INVALID", "Parallel : résultat vide.")


# ---------------------------------------------------------------------------
# Proxies / factories
# ---------------------------------------------------------------------------

BoundaryProxy = _proxy("AdvancedBoundary", "Boundary", _ANY, _read_boundary, _compute_boundary)
IntersectionProxy = _proxy("AdvancedIntersection", "Intersection", _ANY + ("Face", "Shell"), _read_intersection,
                           _compute_intersection)
ProjectionProxy = _proxy("AdvancedProjection", "Projection", _ANY, _read_projection, _compute_projection)
CombineProxy = _proxy("AdvancedCombine", "Combine", _ANY, _read_combine, _compute_combine)
ParallelProxy = _proxy("AdvancedParallel", "Parallel", _ANY, _read_parallel, _compute_parallel)


def _base(doc, name, links=("Line1",)):
    obj = doc.addObject("Part::FeaturePython", name)
    for n in links:
        _prop(obj, "App::PropertyLinkSub", n, "Élément de référence")
    return obj


def _finish(obj, proxy_cls, doc):
    ensure_result_properties(obj)
    proxy_cls(obj)
    doc.recompute()
    return obj


def make_boundary_object(doc, name="AdvancedBoundary"):
    if doc is None:
        return None
    obj = _base(doc, name)
    _prop(obj, "App::PropertyEnumeration", "SubType", "Contour")
    obj.SubType = ["Complet", "Toutes les arêtes"]
    obj.SubType = "Complet"
    _prop(obj, "App::PropertyBool", "Propagate", "Arête : propager en continuité tangente")
    _prop(obj, "App::PropertyFloat", "PropagationAngle", "Seuil de tangence (degrés)")
    obj.Propagate, obj.PropagationAngle = False, 0.5
    _prop(obj, "App::PropertyEnumeration", "Propagation", "Type de propagation")
    obj.Propagation = PROPAGATIONS
    obj.Propagation = PROPAGATIONS[0]
    _prop(obj, "App::PropertyLinkSub", "Limit1", "Limite 1 (sommet)")
    _prop(obj, "App::PropertyLinkSub", "Limit2", "Limite 2 (sommet)")
    return _finish(obj, BoundaryProxy, doc)


def make_intersection_object(doc, name="AdvancedIntersection"):
    if doc is None:
        return None
    obj = _base(doc, name, ("Line1", "Line2"))
    _prop(obj, "App::PropertyBool", "ExtendLinear1", "Étend les supports linéaires pour intersection (premier élément)")
    _prop(obj, "App::PropertyBool", "ExtendLinear2", "Étend les supports linéaires pour intersection (second élément)")
    _prop(obj, "App::PropertyEnumeration", "CurveResult", "Intersection courbe/courbe : résultat")
    obj.CurveResult = CURVE_RESULTS
    obj.CurveResult = CURVE_RESULTS[0]
    _prop(obj, "App::PropertyEnumeration", "SolidResult", "Intersection pièce/surface : résultat")
    obj.SolidResult = SOLID_RESULTS
    obj.SolidResult = SOLID_RESULTS[0]
    _prop(obj, "App::PropertyBool", "ExtrapolateFirst", "Extrapole l'intersection sur le premier élément")
    _prop(obj, "App::PropertyBool", "NonIntersecting", "Intersection de segments de droites non-sécants")
    obj.ExtendLinear1 = obj.ExtendLinear2 = obj.ExtrapolateFirst = obj.NonIntersecting = False
    return _finish(obj, IntersectionProxy, doc)


def make_projection_object(doc, name="AdvancedProjection"):
    if doc is None:
        return None
    obj = _base(doc, name, ("Line1", "Line2"))
    _prop(obj, "App::PropertyEnumeration", "SubType", "Type de projection")
    obj.SubType = PROJECTION_TYPES
    obj.SubType = PROJECTION_TYPES[0]
    _prop(obj, "App::PropertyVector", "Direction", "Direction de projection")
    _prop(obj, "App::PropertyBool", "NearestSolution", "Solution la plus proche")
    _prop(obj, "App::PropertyEnumeration", "Smoothing", "Lissage")
    obj.Smoothing = SMOOTHING
    obj.Smoothing = SMOOTHING[0]
    obj.Direction, obj.NearestSolution = App.Vector(0, 0, -1), True
    return _finish(obj, ProjectionProxy, doc)


def make_combine_object(doc, name="AdvancedCombine"):
    if doc is None:
        return None
    obj = _base(doc, name, ("Line1", "Line2"))
    _prop(obj, "App::PropertyEnumeration", "SubType", "Type de combinaison")
    obj.SubType = COMBINE_TYPES
    obj.SubType = COMBINE_TYPES[0]
    _prop(obj, "App::PropertyVector", "Direction", "Direction d'extrusion de la courbe 1")
    _prop(obj, "App::PropertyVector", "Direction2", "Direction d'extrusion de la courbe 2")
    _prop(obj, "App::PropertyBool", "NearestSolution", "Solution la plus proche")
    obj.Direction, obj.Direction2 = App.Vector(0, 0, 1), App.Vector(1, 0, 0)
    obj.NearestSolution = True
    return _finish(obj, CombineProxy, doc)


def make_parallel_object(doc, name="AdvancedParallel"):
    if doc is None:
        return None
    obj = _base(doc, name)
    _prop(obj, "App::PropertyLinkSub", "Support", "Support (plan) : donne le côté du décalage")
    _prop(obj, "App::PropertyLinkSub", "RefPoint", "Point : le décalage est du côté de ce point")
    _prop(obj, "App::PropertyFloat", "Distance", "Constante : distance (mm), signe = côté")
    _prop(obj, "App::PropertyEnumeration", "ParallelMode", "Mode de parallèle")
    obj.ParallelMode = PARALLEL_MODES
    obj.ParallelMode = PARALLEL_MODES[0]
    _prop(obj, "App::PropertyEnumeration", "Corner", "Type de coin")
    obj.Corner = CORNER_TYPES
    obj.Corner = "Arrondi"
    _prop(obj, "App::PropertyEnumeration", "Smoothing", "Lissage")
    obj.Smoothing = SMOOTHING
    obj.Smoothing = SMOOTHING[0]
    _prop(obj, "App::PropertyBool", "Reverse", "Inverser la direction")
    obj.Reverse = False
    obj.Distance = 5.0
    _prop(obj, "App::PropertyEnumeration", "OffsetMode", "Décalage constant ou défini par une loi")
    obj.OffsetMode = ["Constante", "Loi"]
    obj.OffsetMode = "Constante"
    _prop(obj, "App::PropertyLinkSub", "Law", "Loi (remplace la distance constante)")
    _prop(obj, "App::PropertyBool", "BothSides", "Garder les deux côtés")
    obj.BothSides = False
    return _finish(obj, ParallelProxy, doc)
