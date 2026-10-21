# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Fil de fer (suite) : Point, Conic, Helix, Spiral, Polyline, Connect, Corner, Spine, Extremum

Même principe que ``WireframeFeatures`` : sous-types, validation typée, journal, niveau d'algorithme.
La géométrie pure est dans ``advanced_surface_core.wireframe`` (construct, curves) ; ce module lit les
propriétés FreeCAD, résout les références et construit les ``Part``.

  Point    : Coordonnées | Sur courbe | Sur plan | Sur surface | Centre | Tangent sur courbe | Entre deux points
  Conic    : tangentes aux extrémités + paramètre (0.5 = parabole) ou point de passage
  Helix    : rayon, pas, hauteur, dépouille, sens, axe
  Spiral   : rayons de départ/arrivée, tours, sens
  Polyline : sommets + rayons de coin, ouverte ou fermée
  Connect  : raccord G0/G1/G2 entre deux courbes (tensions, extrémités au choix)
  Corner   : arc de rayon donné entre deux droites coplanaires (4 solutions)
  Spine    : spline passant par les centres des courbes de section
  Extremum : point d'une arête/face extrême selon une direction (DIRECT + affinage)
"""

import math

import FreeCAD as App
import Part
import numpy as np

from advanced_surface_core.diagnostic import AsInputError, AsInternalError
from advanced_surface_core.mathkit import direct as _direct
from advanced_surface_core.mathkit import spline as _spline
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_core.wireframe import construct as C
from advanced_surface_core.wireframe import curves as K
from advanced_surface_services.common import execute_with_build
from WireframeFeatures import (_common, _element, _fc, _is_unset, _journal, _line_from_ref,
                               _pick, _plane_from_ref, _prop, _v)

POINT_TYPES = ["Coordonnées", "Sur courbe", "Sur plan", "Sur surface", "Centre du cercle / de la sphère / de l'ellipse",
               "Tangent sur courbe", "Entre deux points"]
POINT_CENTER = POINT_TYPES[4]
POINT_TANGENT = POINT_TYPES[5]
CURVE_MODES = ["Distance sur la courbe", "Distance selon direction", "Fraction de longueur de courbe"]


def _need(obj, names, sub):
    for name in names:
        if _is_unset(getattr(obj, name, None)):
            raise AsInputError("AS_INPUT_MISSING", "%s non défini (sous-type « %s »)." % (name, sub),
                               location="Wireframe", data={"field": name, "subtype": sub})


def _edge(obj, name):
    try:
        return _element(getattr(obj, name), "Edge")
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "%s : référence de courbe illisible (%s)." % (name, exc),
                           location="Wireframe", data={"field": name}) from exc


def _vertex_shape(point):
    return Part.Vertex(_fc(point))


def _to_bspline(bezier):
    """Courbe de Bézier (éventuellement rationnelle) -> Part.BSplineCurve."""
    deg = bezier.degree
    poles = [_fc(p) for p in bezier.poles]
    bs = Part.BSplineCurve()
    if bezier.weights is None:
        bs.buildFromPolesMultsKnots(poles, [deg + 1, deg + 1], [0.0, 1.0], False, deg)
    else:
        bs.buildFromPolesMultsKnots(poles, [deg + 1, deg + 1], [0.0, 1.0], False, deg,
                                    [float(w) for w in bezier.weights])
    return bs


def _hermite_to_bspline(hs):
    """HermiteSpline (spans de Bézier cubiques) -> Part.BSplineCurve (nœuds intérieurs de multiplicité 3)."""
    spans = hs.bezier_poles()
    poles = [_fc(spans[0][0])]
    for s in spans:
        poles.extend(_fc(p) for p in s[1:])
    n = len(spans)
    mults = [4] + [3] * (n - 1) + [4]
    bs = Part.BSplineCurve()
    bs.buildFromPolesMultsKnots(poles, mults, [float(i) for i in range(n + 1)], False, 3)
    return bs


# ---------------------------------------------------------------------------
# Point
# ---------------------------------------------------------------------------

def _target_and_sub(ref):
    target = ref[0] if isinstance(ref, (tuple, list)) else ref
    subs = []
    if isinstance(ref, (tuple, list)) and len(ref) > 1:
        subs = [x for x in (ref[1] if isinstance(ref[1], (list, tuple)) else [ref[1]]) if x]
    return target, subs


def _placement_of(target):
    getter = getattr(target, "getGlobalPlacement", None)
    return getter() if callable(getter) else target.Placement


def reference_origin(ref, name="RefPoint"):
    """Position du point de référence : sommet sélectionné, objet réduit à un sommet, ou origine d'un objet à placement ;
    None si aucun point n'est défini (origine par défaut)."""
    if _is_unset(ref):
        return None
    target, subs = _target_and_sub(ref)
    try:
        if subs and subs[0].startswith("Vertex"):
            return _v(target.Shape.getElement(subs[0]).Point)
        shape = getattr(target, "Shape", None)
        if shape is not None and not shape.isNull() and len(shape.Vertexes) == 1 and not shape.Edges:
            return _v(shape.Vertexes[0].Point)
        return _v(_placement_of(target).Base)
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "%s : point de référence illisible (%s)." % (name, exc),
                           location="Wireframe", data={"field": name}) from exc


def reference_axes(ref, name="RefAxes"):
    """(origine, matrice 3x3 dont les colonnes sont les axes X, Y, Z) du système d'axes choisi ; None = axes absolus."""
    if _is_unset(ref):
        return None
    target, _subs = _target_and_sub(ref)
    try:
        pl = _placement_of(target)
        cols = [_v(pl.Rotation.multVec(App.Vector(*e))) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        return _v(pl.Base), np.array(cols).T
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "%s : système d'axes illisible (%s)." % (name, exc),
                           location="Wireframe", data={"field": name}) from exc


def coordinates_in_reference(xyz, ref_point, ref_axes):
    """Point absolu des coordonnées ``xyz`` exprimées dans le système d'axes, à partir du point de référence
    (par défaut : l'origine du système d'axes, ou l'origine absolue)."""
    axes = reference_axes(ref_axes)
    origin = reference_origin(ref_point)
    if origin is None:
        origin = axes[0] if axes is not None else np.zeros(3)
    rot = axes[1] if axes is not None else np.eye(3)
    return origin + rot @ np.asarray(xyz, float)


def _unit(v, what="Direction"):
    n = float(np.linalg.norm(v))
    if n <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Direction nulle.", location="Wireframe", data={"field": what})
    return v / n


def _edge_or_face(obj, name):
    """Edge, or Face when the link names one (sphere centre, surface support)."""
    target, subs = _target_and_sub(getattr(obj, name))
    if subs and subs[0].startswith("Face"):
        return target.Shape.getElement(subs[0])
    return _edge(obj, name)


def _face(obj, name):
    try:
        return _element(getattr(obj, name), "Face")
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "%s : référence de surface illisible (%s)." % (name, exc),
                           location="Wireframe", data={"field": name}) from exc


def _scan_root(g, s0, s1, n=400):
    """First zero of ``g`` on [s0, s1] (arc-length abscissae, s0 may exceed s1), refined by bisection; None if none."""
    ss = np.linspace(s0, s1, n + 1)
    prev_s, prev_g = ss[0], g(ss[0])
    for s in ss[1:]:
        cur = g(s)
        if prev_g == 0.0 or prev_g * cur < 0.0:
            lo, hi, glo = prev_s, s, prev_g
            for _ in range(60):
                mid = 0.5 * (lo + hi)
                gm = g(mid)
                if glo * gm <= 0.0:
                    hi = mid
                else:
                    lo, glo = mid, gm
            return 0.5 * (lo + hi)
        prev_s, prev_g = s, cur
    return None


def _on_curve(obj, edge):
    """Point of the ``Sur courbe`` type. The reference is the nearest end of the curve (the start, or the end when the
    direction is reversed) or the chosen point projected on the curve; the position is measured from it, towards the far end
    (towards the start when reversed)."""
    tol = default_tolerance().resolution_length
    length = edge.Length
    reverse = bool(obj.FromEnd)
    if _is_unset(getattr(obj, "RefPoint", None)):
        s_ref = length if reverse else 0.0
    else:
        ref = reference_origin(obj.RefPoint)
        s_ref = _arclength_of(edge, ref)
    sgn = -1.0 if reverse else 1.0
    at = lambda s: _v(edge.valueAt(edge.getParameterByLength(float(min(max(s, 0.0), length)))))     # noqa: E731
    mode = str(obj.CurveMode)
    p_ref = at(s_ref)
    if mode == CURVE_MODES[2]:
        s = s_ref + sgn * float(obj.Ratio) * length
    else:
        d = float(obj.Distance)
        if mode == CURVE_MODES[1]:                                             # distance measured along a direction
            u = _unit(_v(obj.Direction))
            s = _scan_root(lambda t: float(np.dot(at(t) - p_ref, u)) - d, s_ref, length if sgn > 0 else 0.0)
            if s is None:
                raise AsInputError("AS_INPUT_INVALID", "Aucun point de la courbe à %.6g mm de la référence selon cette direction." % d,
                                   location="Wireframe", data={"field": "Distance"})
        elif bool(obj.Euclidean):                                              # straight-line distance to the reference
            s = _scan_root(lambda t: float(np.linalg.norm(at(t) - p_ref)) - d, s_ref, length if sgn > 0 else 0.0)
            if s is None:
                raise AsInputError("AS_INPUT_INVALID", "Aucun point de la courbe à %.6g mm (euclidien) de la référence." % d,
                                   location="Wireframe", data={"field": "Distance"})
        else:
            s = s_ref + sgn * d
    if s < -tol or s > length + tol:
        raise AsInputError("AS_INPUT_INVALID",
                           "Position hors de la courbe (%.6g mm pour une longueur de %.6g mm)." % (s, length),
                           location="Wireframe", data={"field": "Distance", "length": length})
    return at(s)


def _arclength_of(edge, point):
    """Arc-length abscissa of the point of ``edge`` nearest to ``point``."""
    u = edge.Curve.parameter(_fc(point))
    u = min(max(u, edge.FirstParameter), edge.LastParameter)
    return float(Part.Edge(edge.Curve, edge.FirstParameter, u).Length) if u > edge.FirstParameter else 0.0


def _plane_frame(face):
    """(origin, u axis, v axis, normal) of a planar face, in the orientation of its plane."""
    surf = face.Surface
    if type(surf).__name__ != "Plane":
        raise AsInputError("AS_INPUT_INVALID", "RefPlane : la face n'est pas plane (%s)." % type(surf).__name__,
                           location="Wireframe", data={"field": "RefPlane"})
    rot = surf.Rotation
    ax = [_v(rot.multVec(App.Vector(*e))) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    return _v(surf.Position), ax[0], ax[1], ax[2]


def _project_on_surface(face, point, direction):
    """Intersection of the line (point, direction) with the face nearest to ``point``; None when there is none."""
    line = Part.Line()
    line.Location, line.Direction = _fc(point), _fc(direction)
    best = None
    try:
        hits = line.intersect(face.Surface)
    except Exception:
        hits = []
    for group in hits or []:
        for h in group:
            p = np.array([h.X, h.Y, h.Z])
            if face.isInside(_fc(p), default_tolerance().resolution_length * 10, True):
                if best is None or np.linalg.norm(p - point) < np.linalg.norm(best - point):
                    best = p
    return best


def _on_plane(obj):
    _need(obj, ("RefPlane",), "Sur plan")
    face = _face(obj, "RefPlane")
    o, u, v, n = _plane_frame(face)
    ref = reference_origin(obj.RefPoint)
    base = np.zeros(3) if ref is None else ref
    base = base - float(np.dot(base - o, n)) * n                                 # the reference lies on the plane
    p = base + float(obj.PlaneH) * u + float(obj.PlaneV) * v
    if not _is_unset(getattr(obj, "ProjSurface", None)):                          # projected along the plane normal
        hit = _project_on_surface(_face(obj, "ProjSurface"), p, n)
        if hit is None:
            raise AsInputError("AS_INPUT_INVALID", "Projection : la normale au plan ne rencontre pas la surface.",
                               location="Wireframe", data={"field": "ProjSurface"})
        p = hit
    return p


def _nearest_on_face(face, point):
    u, v = face.Surface.parameter(_fc(point))
    return _v(face.valueAt(u, v)), (u, v)


def _on_surface(obj):
    """Point of the ``Sur surface`` type: from the reference (default: the middle of the surface) walk ``Distance`` over the
    surface along the section of the surface by the plane holding the direction and the normal at the reference."""
    _need(obj, ("RefSurface",), "Sur surface")
    face = _face(obj, "RefSurface")
    ref = reference_origin(obj.RefPoint)
    if ref is None:
        u0, u1, v0, v1 = face.ParameterRange
        ref = _v(face.valueAt(0.5 * (u0 + u1), 0.5 * (v0 + v1)))
    p_ref, (u, v) = _nearest_on_face(face, ref)
    n = _v(face.normalAt(u, v))
    direction = _v(obj.Direction)
    t = direction - float(np.dot(direction, n)) * n
    if np.linalg.norm(t) <= 1e-9 * max(np.linalg.norm(direction), 1.0):
        raise AsInputError("AS_INPUT_INVALID", "Sur surface : la direction est normale à la surface.", location="Wireframe",
                           data={"field": "Direction"})
    t = t / np.linalg.norm(t)
    d = float(obj.Distance)
    if abs(d) <= default_tolerance().resolution_length:
        return p_ref
    cut = np.cross(t, n)
    cut = cut / np.linalg.norm(cut)
    wires = face.slice(_fc(cut), float(np.dot(cut, p_ref)))
    if not wires:
        raise AsInputError("AS_INPUT_INVALID", "Sur surface : aucune section dans cette direction.", location="Wireframe")
    here = Part.Vertex(_fc(p_ref))
    wire = min(wires, key=lambda w: w.distToShape(here)[0])
    pts = np.array([_v(q) for q in wire.discretize(Number=4000)])
    i = int(np.argmin(np.linalg.norm(pts - p_ref, axis=1)))
    step = 1 if float(np.dot(pts[min(i + 5, len(pts) - 1)] - pts[max(i - 5, 0)], t)) >= 0.0 else -1
    if d < 0.0:
        step, d = -step, -d
    if wire.isClosed():                                                       # a closed section can be walked all the way round
        pts = pts[:-1]
        walk = pts[(i % len(pts) + step * np.arange(len(pts) + 1)) % len(pts)]
    else:
        walk = pts[i::step] if step > 0 else pts[i::-1]
    walk = walk.copy()
    walk[0] = p_ref                                                          # start exactly at the reference
    seg = np.linalg.norm(np.diff(walk, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    if len(walk) < 2 or d > cum[-1] + default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Sur surface : la distance dépasse la surface (%.6g mm disponibles)." % cum[-1],
                           location="Wireframe", data={"field": "Distance"})
    return np.array([np.interp(d, cum, walk[:, k]) for k in range(3)])


def _center_of(shape):
    if shape.ShapeType == "Face":
        surf = shape.Surface
        if type(surf).__name__ not in ("Sphere", "Cylinder", "Cone", "Torus"):
            raise AsInputError("AS_INPUT_INVALID", "Centre : la surface n'est pas une sphère.", location="Wireframe",
                               data={"field": "Line1"})
        return _v(surf.Center)
    curve = shape.Curve
    if type(curve).__name__ not in ("Circle", "ArcOfCircle", "Ellipse", "ArcOfEllipse"):
        raise AsInputError("AS_INPUT_INVALID", "Centre : la courbe n'est pas un cercle, un arc ou une ellipse.",
                           location="Wireframe", data={"field": "Line1"})
    return _v(curve.Center)


def _read_point(obj):
    sub = getattr(obj, "SubType", POINT_TYPES[0])
    p1, p2 = _v(obj.Point1), _v(obj.Point2)
    if sub == "Coordonnées":
        return {"p": coordinates_in_reference(p1, getattr(obj, "RefPoint", None), getattr(obj, "RefAxes", None))}
    if sub == "Entre deux points":
        if np.linalg.norm(p2 - p1) <= default_tolerance().resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "Les deux points sont confondus.", location="Wireframe")
        a, b = (p2, p1) if bool(obj.FromEnd) else (p1, p2)                    # reversed: the ratio is measured from point 2
        p = a + float(obj.Ratio) * (b - a)
        if not _is_unset(getattr(obj, "Support", None)):
            hit = _nearest_on_face(_face(obj, "Support"), p)
            p = hit[0]
        return {"p": p}
    if sub == "Sur plan":
        return {"p": _on_plane(obj)}
    if sub == "Sur surface":
        return {"p": _on_surface(obj)}
    _need(obj, ("Line1",), sub)
    if sub == POINT_CENTER:
        return {"p": _center_of(_edge_or_face(obj, "Line1"))}
    edge = _edge(obj, "Line1")
    tol = default_tolerance()
    first, last = edge.FirstParameter, edge.LastParameter
    if sub == "Sur courbe":
        return {"p": _on_curve(obj, edge)}
    if sub == POINT_TANGENT:
        direction = _v(obj.Direction)
        if np.linalg.norm(direction) <= tol.resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "Direction nulle.", location="Wireframe", data={"field": "Direction"})
        direction = direction / np.linalg.norm(direction)
        # points où la tangente est colinéaire à la direction : (T x d) . n = 0 dans le plan de la courbe
        n = _curve_plane_normal(edge, direction)
        from advanced_surface_core.mathkit import solvex

        def g(u):
            t = _v(edge.tangentAt(u))
            return float(np.dot(np.cross(t, direction), n))
        roots = solvex.solve_roots(g, first, last, method="adaptive", samples=96, tol=tol)
        roots = [u for u in roots if abs(np.dot(_v(edge.tangentAt(u)), direction)) > 0.5]
        if not roots:
            raise AsInputError("AS_INPUT_INVALID", "Aucun point de tangence selon cette direction.", location="Wireframe")
        u = _pick(roots, int(obj.Solution), "le point tangent")
        return {"p": _v(edge.valueAt(u))}
    raise AsInputError("AS_INPUT_INVALID", "Sous-type de point inconnu : %s" % sub, location="Wireframe")


def _curve_plane_normal(edge, direction):
    pts = [_v(edge.valueAt(u)) for u in np.linspace(edge.FirstParameter, edge.LastParameter, 9)]
    try:
        plane, rms = C.plane_mean(pts)
        if rms <= default_tolerance().resolution_length * 10:
            return plane.normal
    except AsInputError:
        pass
    raise AsInputError("AS_INPUT_INVALID", "Point tangent : la courbe doit être plane.", location="Wireframe",
                       data={"field": "Line1"})


def _compute_point(spec, topdata):
    shape = _vertex_shape(spec["p"])
    _journal(topdata, shape, "vertex")
    return shape


# ---------------------------------------------------------------------------
# Conic
# ---------------------------------------------------------------------------

def _support_plane(obj):
    """Support plane (conic, corner), or None when no support is chosen."""
    if _is_unset(getattr(obj, "Support", None)):
        return None
    return _plane_from_ref(obj.Support, "Support")


def _flatten(vec, normal, origin=None):
    """Point (``origin`` given) or direction projected on the plane of normal ``normal`` through ``origin``."""
    vec = np.asarray(vec, float)
    if origin is None:
        return vec - float(np.dot(vec, normal)) * normal
    return vec - float(np.dot(vec - origin, normal)) * normal


def _read_conic(obj):
    p0, p2 = _v(obj.Point1), _v(obj.Point2)
    t0, t2 = _v(obj.Direction), _v(obj.Direction2)
    notes = []
    if bool(obj.UseTangentPoint):                                   # the tangents meet at the chosen point
        corner = _v(obj.TangentPoint)
        t0, t2 = corner - p0, p2 - corner
    through = _v(obj.Point3)
    support = _support_plane(obj)
    if support is not None:                                         # the conic is drawn in the support plane
        normal, origin = np.asarray(support.normal, float), np.asarray(support.origin, float)
        p0, p2, through = (_flatten(p, normal, origin) for p in (p0, p2, through))
        t0, t2 = _flatten(t0, normal), _flatten(t2, normal)
    for name in ("PassPoint2", "PassPoint3", "PassTangent1", "PassTangent2"):
        if not _is_unset(getattr(obj, name, None)):
            notes.append("Imposition « %s » : non appliquée (un seul point de passage est géré)." % name)
    if bool(obj.UsePassPoint) or not bool(obj.UseParameter):
        arc, kind = K.conic_from_passing_point(p0, t0, p2, t2, through)
    else:
        arc, kind = K.conic_from_tangents(p0, t0, p2, t2, float(obj.Parameter))
    return {"arc": arc, "kind": kind, "notes": notes}


def _compute_conic(spec, topdata):
    shape = _to_bspline(spec["arc"]).toShape()
    topdata.diagnostics.info("AS_CONIC_KIND", location="Wireframe", message_fr="Conique : %s." % spec["kind"],
                             data={"kind": spec["kind"]})
    for note in spec.get("notes", ()):
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Wireframe", message_fr=note)
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Helix / Spiral
# ---------------------------------------------------------------------------

HELIX_TYPES = ["Pas & Hauteur", "Pas & Révolutions", "Révolutions & Hauteur"]
HELIX_VARIATIONS = ["Angle de variation", "Profil"]
ORIENTATIONS = ["Sens inverse des aiguilles", "Sens des aiguilles"]
TAPER_SENSES = ["Diminution", "Augmentation"]
SPIRAL_TYPES = ["Angle & Rayon", "Angle & Pas", "Rayon & Pas"]


def _placement(origin, axis, xdir=None, start_angle=0.0):
    """Frame of a helix / spiral : origin, Z along ``axis``, X towards ``xdir`` (any perpendicular by default) turned by
    ``start_angle`` degrees about the axis."""
    axis = np.asarray(axis, float)
    if np.linalg.norm(axis) <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Axe nul.", location="Wireframe", data={"field": "Direction"})
    z = axis / np.linalg.norm(axis)
    x = C._xdir_for(z, None if xdir is None else np.asarray(xdir, float))
    a = math.radians(start_angle)
    x = x * math.cos(a) + np.cross(z, x) * math.sin(a)
    y = np.cross(z, x)
    return App.Placement(_fc(origin), App.Rotation(_fc(x), _fc(y), _fc(z), "ZXY"))


def _bake(shape, placement):
    """Apply ``placement`` to the geometry itself so the result does not depend on the object Placement."""
    out = shape.transformGeometry(placement.toMatrix())
    out.Placement = App.Placement()
    return out


def _helix_axis(obj):
    """(foot of the start point on the axis, unit axis, start radius, direction of the start point or None)."""
    tol = default_tolerance().resolution_length
    start = _v(obj.Point1)
    if not _is_unset(getattr(obj, "AxisRef", None)):
        line = _line_from_ref(obj.AxisRef, "AxisRef")
        axis, origin = np.asarray(line.direction, float), np.asarray(line.origin, float)
        foot = origin + float(np.dot(start - origin, axis)) * axis
        radial = start - foot
        radius = float(np.linalg.norm(radial))
        if radius > tol:                                           # the start point gives the radius and the angle origin
            return foot, (-axis if bool(obj.Reverse) else axis), radius, radial / radius
        return start, (-axis if bool(obj.Reverse) else axis), float(obj.Radius), None
    axis = _v(obj.Direction)
    if np.linalg.norm(axis) <= tol:
        raise AsInputError("AS_INPUT_INVALID", "Axe nul.", location="Wireframe", data={"field": "Direction"})
    axis = axis / np.linalg.norm(axis)
    return start, (-axis if bool(obj.Reverse) else axis), float(obj.Radius), None


def _profile_radius(obj, foot, axis):
    """Radius as a function of the height along the axis, from the profile curve (a curve in a plane holding the axis)."""
    edge = _edge(obj, "ProfileRef")
    pts = np.array([_v(edge.valueAt(u)) for u in np.linspace(edge.FirstParameter, edge.LastParameter, 200)])
    s = (pts - foot) @ axis
    r = np.linalg.norm((pts - foot) - np.outer(s, axis), axis=1)
    order = np.argsort(s)
    s, r = s[order], r[order]
    if s[-1] - s[0] <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Profil : la courbe doit s'étendre le long de l'axe.", location="Wireframe",
                           data={"field": "ProfileRef"})
    return lambda z: np.interp(z, s, r)


def _read_helix(obj):
    foot, axis, r, xdir = _helix_axis(obj)
    kind = str(obj.HelixType)
    pitch, height, turns = float(obj.Pitch), float(obj.Height), float(obj.Revolutions)
    if kind == "Pas & Révolutions":
        height = pitch * turns
    elif kind == "Révolutions & Hauteur":
        if turns <= default_tolerance().resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "Hélice : le nombre de révolutions doit être positif.", location="Wireframe",
                               data={"field": "Revolutions"})
        pitch = height / turns
    left = str(obj.Orientation) == "Sens des aiguilles"
    placement = _placement(foot, axis, xdir, float(obj.StartAngle))
    if str(obj.VariationMode) == "Profil":
        _need(obj, ("ProfileRef",), "Profil")
        if pitch <= default_tolerance().resolution_length or height <= default_tolerance().resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "Pas et hauteur de l'hélice doivent être strictement positifs.",
                               location="Wireframe", data={"pitch": pitch, "height": height})
        radius_of = _profile_radius(obj, foot, axis)
        n = max(8, int(math.ceil(height / pitch * 36)))
        t = np.linspace(0.0, 1.0, n + 1)
        z = height * t
        ang = 2.0 * math.pi * (height / pitch) * t * (-1.0 if left else 1.0)
        rad = np.array([float(radius_of(zz)) for zz in z])
        if np.any(rad <= default_tolerance().resolution_length):
            raise AsInputError("AS_INPUT_INVALID", "Le rayon du profil s'annule le long de l'hélice.", location="Wireframe",
                               data={"field": "ProfileRef"})
        pts = np.column_stack([rad * np.cos(ang), rad * np.sin(ang), z])
        return {"pts": pts, "exact": None, "placement": placement}
    taper = float(obj.Taper) * (1.0 if str(obj.TaperSense) == "Augmentation" else -1.0)
    pts = K.helix_points(r, pitch, height, taper_deg=taper, left_handed=left)       # validation + tapered curve
    exact = (pitch, height, r, left) if abs(taper) < 1e-12 else None
    return {"pts": pts, "exact": exact, "placement": placement}


def _compute_helix(spec, topdata):
    if spec["exact"] is not None:
        pitch, height, r, left = spec["exact"]
        shape = Part.makeHelix(pitch, height, r, 0.0, left)                      # exact cylindrical helix
    else:
        bs = Part.BSplineCurve()
        bs.interpolate([_fc(p) for p in spec["pts"]])
        shape = bs.toShape()
    shape = _bake(shape, spec["placement"])
    _journal(topdata, shape, "edge")
    return shape


def _read_spiral(obj):
    tol = default_tolerance().resolution_length
    support = _support_plane(obj)
    if support is not None:                                        # the spiral lies in the support plane
        normal, centre = np.asarray(support.normal, float), _flatten(_v(obj.Point1), np.asarray(support.normal, float),
                                                                       np.asarray(support.origin, float))
    else:
        normal, centre = _v(obj.Direction), _v(obj.Point1)
    xdir = None
    if not _is_unset(getattr(obj, "RefDirection", None)):
        d = _line_from_ref(obj.RefDirection, "RefDirection").direction
        unit = normal / max(np.linalg.norm(normal), 1e-12)
        flat = np.asarray(d, float) - float(np.dot(d, unit)) * unit
        xdir = flat if np.linalg.norm(flat) > tol else None
    r0, kind = float(obj.Radius), str(obj.SpiralType)
    total = float(obj.Turns) + float(obj.EndAngle) / 360.0
    if kind == "Angle & Rayon":
        r1 = float(obj.EndRadius)
    elif kind == "Angle & Pas":
        r1 = r0 + float(obj.Pitch) * total
    else:                                                          # Rayon & Pas : the number of turns follows
        pitch = float(obj.Pitch)
        if abs(pitch) <= tol:
            raise AsInputError("AS_INPUT_INVALID", "Spirale : le pas doit être non nul.", location="Wireframe",
                               data={"field": "Pitch"})
        r1 = float(obj.EndRadius)
        total = (r1 - r0) / pitch
    pts = K.spiral_points(r0, r1, total, clockwise=str(obj.Orientation) == "Sens des aiguilles")
    return {"pts": pts, "placement": _placement(centre, normal, xdir)}


def _compute_spiral(spec, topdata):
    bs = Part.BSplineCurve()
    bs.interpolate([_fc(p) for p in spec["pts"]])
    shape = bs.toShape()
    shape = _bake(shape, spec["placement"])
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Polyline
# ---------------------------------------------------------------------------

def _read_polyline(obj):
    verts = [_v(p) for p in getattr(obj, "Vertices", [])]
    pieces = K.polyline_with_corners(verts, list(getattr(obj, "Radii", [])), bool(obj.Closed))
    return {"pieces": pieces}


def _compute_polyline(spec, topdata):
    edges = []
    for piece in spec["pieces"]:
        if piece[0] == "line":
            edges.append(Part.LineSegment(_fc(piece[1]), _fc(piece[2])).toShape())
        else:
            edges.append(Part.Arc(_fc(piece[1]), _fc(piece[2]), _fc(piece[3])).toShape())
    wire = Part.Wire(edges)
    _journal(topdata, wire, "edge")
    return wire


# ---------------------------------------------------------------------------
# Connect
# ---------------------------------------------------------------------------

def _end_condition(edge, at_end: bool, arriving: bool):
    """(point, travel tangent, curvature vector) at one end of ``edge`` for a curve that leaves (or arrives at) it.

    A connect curve *leaving* curve 1 continues the curve beyond its end: at the end of the edge the
    travel direction is the edge tangent; at its start it is the opposite. The mirror applies when arriving.
    """
    u = edge.LastParameter if at_end else edge.FirstParameter
    p = _v(edge.valueAt(u))
    t = _v(edge.tangentAt(u))
    away_from_curve = (at_end and not arriving) or ((not at_end) and arriving)
    # leaving at the edge's end -> continue along +t ; arriving at the edge's start -> continue along +t
    t = t if away_from_curve else -t
    try:
        k = _v(edge.normalAt(u)) * edge.curvatureAt(u)
    except Exception:
        k = np.zeros(3)                                    # straight or degenerate: zero curvature
    return p, t, k


CONNECT_TYPES = ["Normal", "Courbe de référence"]
CONTINUITIES = ["Point", "Tangence", "Courbure"]
_G_OF = {"Point": "G0", "Tangence": "G1", "Courbure": "G2"}


def _end_of(edge, ref, default_end):
    """True for the end of the curve, False for its start: the one nearest to the chosen point, else ``default_end``."""
    if _is_unset(ref):
        return bool(default_end)
    p = reference_origin(ref)
    a, b = _v(edge.valueAt(edge.FirstParameter)), _v(edge.valueAt(edge.LastParameter))
    return bool(np.linalg.norm(p - b) < np.linalg.norm(p - a))


def _read_connect(obj):
    if str(obj.SubType) == "Courbe de référence":
        _need(obj, ("RefCurve", "ConnPoint1", "ConnPoint2"), "Courbe de référence")
        ref = _edge(obj, "RefCurve")
        u = [min(max(ref.Curve.parameter(_fc(reference_origin(getattr(obj, n)))), ref.FirstParameter), ref.LastParameter)
             for n in ("ConnPoint1", "ConnPoint2")]
        if abs(u[1] - u[0]) <= 1e-12:
            raise AsInputError("AS_INPUT_INVALID", "Courbe de référence : les deux points se projettent au même endroit.",
                               location="Wireframe", data={"field": "ConnPoint2"})
        return {"reference": Part.Edge(ref.Curve, min(u), max(u)), "reverse": u[0] > u[1], "notes": _connect_notes(obj)}
    _need(obj, ("Line1", "Line2"), "Raccord")
    e1, e2 = _edge(obj, "Line1"), _edge(obj, "Line2")
    p0, t0, k0 = _end_condition(e1, _end_of(e1, obj.ConnPoint1, obj.End1), arriving=False)
    p1, t1, k1 = _end_condition(e2, _end_of(e2, obj.ConnPoint2, obj.End2), arriving=True)
    if bool(obj.ReverseDir1):
        t0 = -t0
    if bool(obj.ReverseDir2):
        t1 = -t1
    c1, c2 = str(obj.Continuity), str(obj.Continuity2)
    order = {"Point": 0, "Tangence": 1, "Courbure": 2}
    cont = _G_OF[max(c1, c2, key=lambda c: order[c])]               # one curve degree for both ends : the highest continuity
    curve = K.connect_curve(p0, t0, p1, t1, continuity=cont, tension0=float(obj.Tension1), tension1=float(obj.Tension2),
                            curvature0=k0 if c1 == "Courbure" else None, curvature1=k1 if c2 == "Courbure" else None)
    return {"curve": curve, "notes": _connect_notes(obj)}


def _connect_notes(obj):
    return ["Découpe des appuis : non appliquée."] if bool(obj.TrimSupports) else []


def _compute_connect(spec, topdata):
    if "reference" in spec:
        shape = spec["reference"]
    else:
        shape = _to_bspline(spec["curve"]).toShape()
    for note in spec.get("notes", ()):
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Wireframe", message_fr=note)
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Corner (planar, straight edges)
# ---------------------------------------------------------------------------

CORNER_TYPES = ["Coin sur support", "Coin en 3D"]


def _corner_plane(obj):
    """(origin or None, normal) of the plane in which the corner is drawn: the support plane, or the plane normal to the chosen
    direction (« Coin en 3D ») ; None when the elements' own plane is used."""
    if str(obj.SubType) == "Coin sur support":
        support = _support_plane(obj)
        return None if support is None else (np.asarray(support.origin, float), np.asarray(support.normal, float))
    if _is_unset(getattr(obj, "DirRef", None)):
        return None
    target, subs = _target_and_sub(obj.DirRef)
    shape = target.Shape.getElement(subs[0]) if subs else target.Shape
    if shape.Faces:
        plane = _plane_from_ref(obj.DirRef, "DirRef")
        return np.asarray(plane.origin, float), np.asarray(plane.normal, float)
    d = _line_from_ref(obj.DirRef, "DirRef").direction
    return None, np.asarray(d, float) / np.linalg.norm(d)


def _read_corner(obj):
    _need(obj, ("Line1", "Line2"), "Coin")
    l1, l2 = _line_from_ref(obj.Line1, "Line1"), _line_from_ref(obj.Line2, "Line2")
    plane = _corner_plane(obj)
    if plane is not None:                                           # both elements are first projected in the corner plane
        origin, normal = plane
        origin = l1.origin if origin is None else origin
        d1, d2 = _flatten(l1.direction, normal), _flatten(l2.direction, normal)
        if min(np.linalg.norm(d1), np.linalg.norm(d2)) <= 1e-9:
            raise AsInputError("AS_INPUT_INVALID", "Coin : un élément est perpendiculaire au plan du coin.", location="Wireframe")
        l1 = C.Line(_flatten(l1.origin, normal, origin), d1 / np.linalg.norm(d1))
        l2 = C.Line(_flatten(l2.origin, normal, origin), d2 / np.linalg.norm(d2))
    circ = _pick(C.circle_bitangent_lines_radius(l1, l2, float(obj.Radius)), int(obj.Solution), "le coin")
    t1, t2 = l1.project(circ.center), l2.project(circ.center)
    corner = C.line_line_intersection(l1, l2)
    if corner is None:
        raise AsInputError("AS_INPUT_INVALID", "Coin : les droites sont parallèles.", location="Wireframe")
    toward = corner - circ.center
    mid = circ.center + circ.radius * toward / np.linalg.norm(toward) if np.linalg.norm(toward) > 1e-12 else t1
    notes = ["Coin sur sommet : non appliqué."] if bool(obj.OnVertex) else []
    pieces = []
    for flag, name, tangent in ((bool(obj.Trim1), "Line1", t1), (bool(obj.Trim2), "Line2", t2)):
        if flag:                                                    # keep the part of the element away from the corner
            e = _edge(obj, name)
            ends = [_v(e.valueAt(e.FirstParameter)), _v(e.valueAt(e.LastParameter))]
            far = max(ends, key=lambda q: np.linalg.norm(q - corner))
            if np.linalg.norm(far - tangent) > default_tolerance().resolution_length:
                pieces.append((far, tangent))
    return {"t1": t1, "mid": mid, "t2": t2, "pieces": pieces, "notes": notes}


def _compute_corner(spec, topdata):
    arc = Part.Arc(_fc(spec["t1"]), _fc(spec["mid"]), _fc(spec["t2"])).toShape()
    shape = arc
    if spec["pieces"]:                                              # « Découpe et assemblage » : trimmed elements + corner arc
        edges = [Part.LineSegment(_fc(a), _fc(b)).toShape() for a, b in spec["pieces"]] + [arc]
        shape = Part.Wire(Part.__sortEdges__(edges))
    for note in spec.get("notes", ()):
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Wireframe", message_fr=note)
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Spine
# ---------------------------------------------------------------------------

def _section_plane(shape):
    """Plane of a planar section (a planar face, or a planar curve), else None."""
    if shape.Faces and type(shape.Faces[0].Surface).__name__ == "Plane":
        f = shape.Faces[0]
        return C.Plane(_v(f.CenterOfMass), np.asarray(_v(f.normalAt(0.0, 0.0)), float))
    if shape.Edges and not shape.Faces:
        pts = [_v(e.valueAt(u)) for e in shape.Edges for u in np.linspace(e.FirstParameter, e.LastParameter, 9)]
        try:
            plane, rms = C.plane_mean(pts)
        except AsInputError:
            return None
        return plane if rms <= default_tolerance().resolution_length * 10 else None
    return None


def _guided_centre(plane, guides, fallback):
    """Centre of a section given by the guides: the mean of the points where the guides cross the section's plane."""
    big = 1e4
    face = Part.Plane(_fc(plane.origin), _fc(plane.normal)).toShape(-big, big, -big, big)
    pts = []
    for g in guides:
        try:
            pts.extend(_v(v.Point) for v in g.Shape.section(face).Vertexes)
        except Exception:
            continue
    return np.mean(pts, axis=0) if pts else fallback


def _read_spine(obj):
    curves = list(getattr(obj, "Curves", []) or [])
    guides = list(getattr(obj, "Guides", []) or [])
    if len(curves) < 2:
        raise AsInputError("AS_INPUT_MISSING", "Spine : au moins 2 courbes de section requises (%d)." % len(curves),
                           location="Wireframe", data={"field": "Curves", "count": len(curves)})
    centres = []
    for i, c in enumerate(curves):
        try:
            shp = c.Shape
            centre = _v(shp.CenterOfMass)
            plane = _section_plane(shp) if guides else None
            if plane is not None:
                centre = _guided_centre(plane, guides, centre)
            centres.append(centre)
        except Exception as exc:
            raise AsInputError("AS_INPUT_INVALID", "Section [%d] illisible : %s" % (i, exc), location="Wireframe",
                               data={"field": "Curves", "index": i}) from exc
    if not bool(obj.StartComputed) and not _is_unset(obj.StartPoint):          # imposed starting point of the spine
        centres.insert(0, reference_origin(obj.StartPoint, "StartPoint"))
    if bool(obj.Reverse):
        centres.reverse()
    return {"hs": _spline.wilson_fowler(np.array(centres))}


def _compute_spine(spec, topdata):
    shape = _hermite_to_bspline(spec["hs"]).toShape()
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Extremum
# ---------------------------------------------------------------------------

def _best(candidates, sign):
    return max(candidates, key=lambda c: sign * c[0])


def _extremum_on_edge(edge, d, sign):
    f = lambda p: -sign * float(np.dot(_v(edge.valueAt(float(p[0]))), d))              # noqa: E731
    res = _direct.minimize_direct(f, [edge.FirstParameter], [edge.LastParameter], max_evals=400)
    pt = _v(edge.valueAt(float(res.x[0])))
    return float(np.dot(pt, d)), pt


def _extremum_on_face(face, d, sign):
    u0, u1, v0, v1 = face.ParameterRange
    surf = face.Surface
    cands = []
    f = lambda p: -sign * float(np.dot(_v(surf.value(float(p[0]), float(p[1]))), d))   # noqa: E731
    res = _direct.minimize_direct(f, [u0, v0], [u1, v1], max_evals=1500)
    pt = App.Vector(*surf.value(float(res.x[0]), float(res.x[1])))
    if face.isInside(pt, default_tolerance().resolution_length, True):
        cands.append((float(np.dot(_v(pt), d)), _v(pt)))
    for e in face.Edges:
        cands.append(_extremum_on_edge(e, d, sign))
    return _best(cands, sign)


def _read_extremum(obj):
    _need(obj, ("Line1",), "Extremum")
    d = _v(obj.Direction)
    if np.linalg.norm(d) <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Direction nulle.", location="Wireframe", data={"field": "Direction"})
    ref = obj.Line1
    target = ref[0] if isinstance(ref, (tuple, list)) else ref
    subs = [s for s in (ref[1] if isinstance(ref, (tuple, list)) and len(ref) > 1 else []) if s]
    shape = target.Shape.getElement(subs[0]) if subs else target.Shape
    if shape.isNull():
        raise AsInputError("AS_INPUT_INVALID", "Forme de référence vide.", location="Wireframe", data={"field": "Line1"})
    return {"shape": shape, "d": d / np.linalg.norm(d), "sign": 1.0 if bool(obj.Maximum) else -1.0}


def _compute_extremum(spec, topdata):
    shape, d, sign = spec["shape"], spec["d"], spec["sign"]
    cands = []
    if shape.ShapeType == "Edge":
        cands.append(_extremum_on_edge(shape, d, sign))
    elif shape.Faces:
        cands.extend(_extremum_on_face(f, d, sign) for f in shape.Faces)
    elif shape.Edges:
        cands.extend(_extremum_on_edge(e, d, sign) for e in shape.Edges)
    else:
        cands.extend((float(np.dot(_v(v.Point), d)), _v(v.Point)) for v in shape.Vertexes)
    if not cands:
        raise AsInternalError("GSMMODELINTERNAL_ERR_2800", "Extremum : aucune géométrie exploitable.", location="Wireframe")
    value, pt = _best(cands, sign)
    out = _vertex_shape(pt)
    _journal(topdata, out, "vertex")
    return out


# ---------------------------------------------------------------------------
# Proxies / factories
# ---------------------------------------------------------------------------

class _Proxy:
    Type = "AdvancedWireframe"
    label = "Wireframe"
    expected = ("Edge", "Wire")

    def __init__(self, obj):
        obj.Proxy = self
        try:                                              # fournisseur de vue lisible (points/courbes) ; GUI seulement
            from ViewProviders import attach_result_view
            attach_result_view(obj)
        except ImportError:
            pass

    def execute(self, obj):
        execute_with_build(obj, self.label, self.expected, type(self).reader, type(self).computer)

    def onChanged(self, obj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass


def _proxy(name, label, expected, reader, computer):
    return type(name, (_Proxy,), {"Type": name, "label": label, "expected": expected,
                                  "reader": staticmethod(reader), "computer": staticmethod(computer)})


PointProxy = _proxy("AdvancedPoint", "Point", ("Vertex",), _read_point, _compute_point)
ConicProxy = _proxy("AdvancedConic", "Conic", ("Edge", "Wire"), _read_conic, _compute_conic)
HelixProxy = _proxy("AdvancedHelix", "Helix", ("Edge", "Wire"), _read_helix, _compute_helix)
SpiralProxy = _proxy("AdvancedSpiral", "Spiral", ("Edge", "Wire"), _read_spiral, _compute_spiral)
PolylineProxy = _proxy("AdvancedPolyline", "Polyline", ("Wire",), _read_polyline, _compute_polyline)
ConnectProxy = _proxy("AdvancedConnect", "Connect", ("Edge", "Wire"), _read_connect, _compute_connect)
CornerProxy = _proxy("AdvancedCorner", "Corner", ("Edge", "Wire"), _read_corner, _compute_corner)
SpineProxy = _proxy("AdvancedSpine", "Spine", ("Edge", "Wire"), _read_spine, _compute_spine)
ExtremumProxy = _proxy("AdvancedExtremum", "Extremum", ("Vertex",), _read_extremum, _compute_extremum)


def _new(doc, name, proxy_cls):
    obj = doc.addObject("Part::FeaturePython", name)
    for pname, ptype, doc_str in (("Point1", "App::PropertyVector", "Point de définition"),
                                  ("Point2", "App::PropertyVector", "Second point"),
                                  ("Direction", "App::PropertyVector", "Direction / axe")):
        _prop(obj, ptype, pname, doc_str)
    obj.Direction = App.Vector(0, 0, 1)
    ensure_result_properties(obj)
    return obj


def _finish(obj, proxy_cls, doc):
    proxy_cls(obj)
    doc.recompute()
    return obj


def make_point_object(doc, name="AdvancedPoint"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _common(obj, POINT_TYPES)
    _prop(obj, "App::PropertyVector", "Direction", "Direction (point tangent)")
    _prop(obj, "App::PropertyFloat", "Ratio", "Rapport (0..1) : sur courbe / entre deux points")
    _prop(obj, "App::PropertyEnumeration", "CurveMode", "Distance à la référence")
    obj.CurveMode = CURVE_MODES
    obj.CurveMode = CURVE_MODES[0]
    _prop(obj, "App::PropertyBool", "Euclidean", "Distance euclidienne (sinon géodésique, le long de la courbe)")
    _prop(obj, "App::PropertyBool", "FromEnd", "Inverser la direction")
    _prop(obj, "App::PropertyFloat", "PlaneH", "H : abscisse dans le plan")
    _prop(obj, "App::PropertyFloat", "PlaneV", "V : ordonnée dans le plan")
    _prop(obj, "App::PropertyLinkSub", "RefSurface", "Surface support")
    _prop(obj, "App::PropertyLinkSub", "ProjSurface", "Surface de projection (facultative)")
    _prop(obj, "App::PropertyLinkSub", "Support", "Support (facultatif)")
    _prop(obj, "App::PropertyLinkSub", "RefPoint", "Point de référence (défaut : origine)")
    _prop(obj, "App::PropertyLinkSub", "RefAxes", "Système d'axes (défaut : absolu)")
    obj.Direction = App.Vector(1, 0, 0)
    obj.Ratio = 0.5
    obj.Euclidean = False
    obj.PlaneH = obj.PlaneV = 0.0
    obj.FromEnd = False
    obj.Distance = 0.0
    obj.Point2 = App.Vector(1, 0, 0)
    ensure_result_properties(obj)
    return _finish(obj, PointProxy, doc)


def make_conic_object(doc, name="AdvancedConic"):
    if doc is None:
        return None
    obj = _new(doc, name, ConicProxy)
    _prop(obj, "App::PropertyVector", "Direction2", "Tangente à l'arrivée")
    _prop(obj, "App::PropertyVector", "Point3", "Point de passage")
    _prop(obj, "App::PropertyBool", "UsePassPoint", "Imposer le point de passage au lieu du paramètre")
    _prop(obj, "App::PropertyFloat", "Parameter", "Paramètre de conique ]0,1[ : 0.5 parabole, <0.5 ellipse, >0.5 hyperbole")
    _prop(obj, "App::PropertyLinkSub", "Support", "Support (plan de la conique)")
    _prop(obj, "App::PropertyBool", "UseTangentPoint", "Pt Tgt Intersection : les tangentes se coupent en un point")
    _prop(obj, "App::PropertyVector", "TangentPoint", "Point d'intersection des tangentes")
    _prop(obj, "App::PropertyBool", "UseParameter", "Paramètre : conique définie par son paramètre")
    _prop(obj, "App::PropertyLinkSub", "PassPoint2", "Point 2 imposé")
    _prop(obj, "App::PropertyLinkSub", "PassPoint3", "Point 3 imposé")
    _prop(obj, "App::PropertyLinkSub", "PassTangent1", "Tangente 1 imposée")
    _prop(obj, "App::PropertyLinkSub", "PassTangent2", "Tangente 2 imposée")
    _prop(obj, "App::PropertyBool", "ParabolicDefault", "Résultat parabolique par défaut")
    obj.Point1, obj.Point2 = App.Vector(0, 0, 0), App.Vector(20, 0, 0)
    obj.Direction, obj.Direction2 = App.Vector(1, 1, 0), App.Vector(1, -1, 0)
    obj.Parameter = 0.5
    obj.UsePassPoint = False
    obj.UseTangentPoint = False
    obj.TangentPoint = App.Vector(10, 10, 0)
    obj.UseParameter = True
    obj.ParabolicDefault = True
    return _finish(obj, ConicProxy, doc)


def make_helix_object(doc, name="AdvancedHelix"):
    if doc is None:
        return None
    obj = _new(doc, name, HelixProxy)
    for n, t, d in (("Radius", "App::PropertyFloat", "Rayon de départ (mm), si le point de départ est sur l'axe"),
                    ("Pitch", "App::PropertyFloat", "Pas (mm)"), ("Height", "App::PropertyFloat", "Hauteur (mm)"),
                    ("Revolutions", "App::PropertyFloat", "Révolutions"),
                    ("Taper", "App::PropertyFloat", "Angle de variation du rayon (degrés)"),
                    ("StartAngle", "App::PropertyFloat", "Angle de départ (degrés)"),
                    ("AxisRef", "App::PropertyLinkSub", "Axe : droite ou arête"),
                    ("ProfileRef", "App::PropertyLinkSub", "Profil : courbe donnant le rayon le long de l'axe"),
                    ("Reverse", "App::PropertyBool", "Inverser la direction")):
        _prop(obj, t, n, d)
    for n, choices, d in (("HelixType", HELIX_TYPES, "Type"), ("Orientation", ORIENTATIONS, "Orientation"),
                          ("VariationMode", HELIX_VARIATIONS, "Variation du rayon"),
                          ("TaperSense", TAPER_SENSES, "Sens de la variation du rayon")):
        _prop(obj, "App::PropertyEnumeration", n, d)
        setattr(obj, n, choices)
        setattr(obj, n, choices[0])
    obj.Radius, obj.Pitch, obj.Height, obj.Revolutions, obj.Taper, obj.StartAngle = 10.0, 5.0, 20.0, 4.0, 0.0, 0.0
    obj.Reverse = False
    return _finish(obj, HelixProxy, doc)


def make_spiral_object(doc, name="AdvancedSpiral"):
    if doc is None:
        return None
    obj = _new(doc, name, SpiralProxy)
    for n, t, d in (("Radius", "App::PropertyFloat", "Rayon début (mm)"), ("EndRadius", "App::PropertyFloat", "Rayon fin (mm)"),
                    ("Turns", "App::PropertyFloat", "Révolutions"), ("EndAngle", "App::PropertyFloat", "Angle fin (degrés)"),
                    ("Pitch", "App::PropertyFloat", "Pas (mm)"),
                    ("Support", "App::PropertyLinkSub", "Support (plan de la spirale)"),
                    ("RefDirection", "App::PropertyLinkSub", "Direction de référence (origine de l'angle)")):
        _prop(obj, t, n, d)
    for n, choices, d in (("SpiralType", SPIRAL_TYPES, "Type"), ("Orientation", ORIENTATIONS, "Orientation")):
        _prop(obj, "App::PropertyEnumeration", n, d)
        setattr(obj, n, choices)
        setattr(obj, n, choices[0])
    obj.Radius, obj.EndRadius, obj.Turns, obj.EndAngle, obj.Pitch = 2.0, 20.0, 3.0, 0.0, 5.0
    return _finish(obj, SpiralProxy, doc)


def make_polyline_object(doc, name="AdvancedPolyline"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyVectorList", "Vertices", "Sommets")
    _prop(obj, "App::PropertyFloatList", "Radii", "Rayon de coin par sommet (0 = vif)")
    _prop(obj, "App::PropertyBool", "Closed", "Polyligne fermée")
    obj.Vertices = []
    obj.Radii = []
    obj.Closed = False
    ensure_result_properties(obj)
    return _finish(obj, PolylineProxy, doc)


def make_connect_object(doc, name="AdvancedConnect"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyEnumeration", "SubType", "Type du raccordement")
    obj.SubType = CONNECT_TYPES
    obj.SubType = CONNECT_TYPES[0]
    _prop(obj, "App::PropertyLinkSub", "RefCurve", "Courbe de référence")
    _prop(obj, "App::PropertyLinkSub", "ConnPoint1", "Première courbe : point de raccord")
    _prop(obj, "App::PropertyLinkSub", "ConnPoint2", "Seconde courbe : point de raccord")
    _prop(obj, "App::PropertyLinkSub", "Line1", "Première courbe")
    _prop(obj, "App::PropertyLinkSub", "Line2", "Seconde courbe")
    _prop(obj, "App::PropertyBool", "End1", "Courbe 1 : extrémité de fin (sinon début)")
    _prop(obj, "App::PropertyBool", "End2", "Courbe 2 : extrémité de fin (sinon début)")
    _prop(obj, "App::PropertyBool", "ReverseDir1", "Première courbe : inverser la direction")
    _prop(obj, "App::PropertyBool", "ReverseDir2", "Seconde courbe : inverser la direction")
    _prop(obj, "App::PropertyBool", "TrimSupports", "Découpe des appuis")
    _prop(obj, "App::PropertyEnumeration", "Continuity", "Continuité (première courbe)")
    obj.Continuity = CONTINUITIES
    obj.Continuity = "Tangence"
    _prop(obj, "App::PropertyEnumeration", "Continuity2", "Continuité (seconde courbe)")
    obj.Continuity2 = CONTINUITIES
    obj.Continuity2 = "Tangence"
    obj.ReverseDir1 = obj.ReverseDir2 = obj.TrimSupports = False
    _prop(obj, "App::PropertyFloat", "Tension1", "Tension côté courbe 1")
    _prop(obj, "App::PropertyFloat", "Tension2", "Tension côté courbe 2")
    obj.End1, obj.End2, obj.Tension1, obj.Tension2 = True, False, 1.0, 1.0
    ensure_result_properties(obj)
    return _finish(obj, ConnectProxy, doc)


def make_corner_object(doc, name="AdvancedCorner"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Line1", "Droite 1")
    _prop(obj, "App::PropertyLinkSub", "Line2", "Droite 2")
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon (mm)")
    _prop(obj, "App::PropertyInteger", "Solution", "Indice de solution (0..3)")
    _prop(obj, "App::PropertyEnumeration", "SubType", "Type de coin")
    obj.SubType = CORNER_TYPES
    obj.SubType = CORNER_TYPES[0]
    _prop(obj, "App::PropertyBool", "OnVertex", "Coin sur sommet")
    _prop(obj, "App::PropertyBool", "Trim1", "Découpe et assemblage de l'élément 1")
    _prop(obj, "App::PropertyBool", "Trim2", "Découpe et assemblage de l'élément 2")
    _prop(obj, "App::PropertyLinkSub", "Support", "Support (plan du coin)")
    _prop(obj, "App::PropertyLinkSub", "DirRef", "Direction (droite ou plan) : coin en 3D")
    obj.Radius, obj.Solution = 5.0, 0
    obj.OnVertex = obj.Trim1 = obj.Trim2 = False
    ensure_result_properties(obj)
    return _finish(obj, CornerProxy, doc)


def make_spine_object(doc, name="AdvancedSpine"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkList", "Curves", "Sections ou plans ordonnés")
    _prop(obj, "App::PropertyLinkList", "Guides", "Guides : les sections sont centrées sur leurs points d'intersection")
    _prop(obj, "App::PropertyBool", "StartComputed", "Point de début calculé")
    _prop(obj, "App::PropertyLinkSub", "StartPoint", "Point de début")
    _prop(obj, "App::PropertyBool", "Reverse", "Inverser la direction")
    obj.Curves = []
    obj.Guides = []
    obj.StartComputed = True
    obj.Reverse = False
    ensure_result_properties(obj)
    return _finish(obj, SpineProxy, doc)


def make_extremum_object(doc, name="AdvancedExtremum"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Line1", "Élément (arête, face ou objet)")
    _prop(obj, "App::PropertyVector", "Direction", "Direction")
    _prop(obj, "App::PropertyBool", "Maximum", "Maximum (sinon minimum)")
    obj.Direction = App.Vector(0, 0, 1)
    obj.Maximum = True
    ensure_result_properties(obj)
    return _finish(obj, ExtremumProxy, doc)
