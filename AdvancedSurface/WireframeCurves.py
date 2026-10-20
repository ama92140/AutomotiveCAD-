# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Fil de fer (suite) : Point, Conic, Helix, Spiral, Polyline, Connect, Corner, Spine, Extremum

Même principe que ``WireframeFeatures`` : sous-types, validation typée, journal, niveau d'algorithme.
La géométrie pure est dans ``advanced_surface_core.wireframe`` (construct, curves) ; ce module lit les
propriétés FreeCAD, résout les références et construit les ``Part``.

  Point    : Coordonnées | Sur courbe | Sur plan | Entre deux points | Centre | Tangent | Extrémité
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

POINT_TYPES = ["Coordonnées", "Sur courbe", "Sur plan", "Entre deux points", "Centre", "Tangent", "Extrémité"]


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


def _read_point(obj):
    sub = getattr(obj, "SubType", POINT_TYPES[0])
    p1, p2 = _v(obj.Point1), _v(obj.Point2)
    if sub == "Coordonnées":
        return {"p": coordinates_in_reference(p1, getattr(obj, "RefPoint", None), getattr(obj, "RefAxes", None))}
    if sub == "Entre deux points":
        ratio = float(obj.Ratio)
        if np.linalg.norm(p2 - p1) <= default_tolerance().resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "Les deux points sont confondus.", location="Wireframe")
        return {"p": p1 + ratio * (p2 - p1)}
    if sub == "Sur plan":
        _need(obj, ("RefPlane",), sub)
        return {"p": _plane_from_ref(obj.RefPlane, "RefPlane").project(p1)}
    _need(obj, ("Line1",), sub)
    edge = _edge(obj, "Line1")
    tol = default_tolerance()
    first, last = edge.FirstParameter, edge.LastParameter
    if sub == "Extrémité":
        return {"p": _v(edge.valueAt(last if bool(obj.FromEnd) else first))}
    if sub == "Centre":
        curve = edge.Curve
        if type(curve).__name__ not in ("Circle", "ArcOfCircle"):
            raise AsInputError("AS_INPUT_INVALID", "Centre : la courbe n'est pas un cercle ou un arc de cercle.",
                               location="Wireframe", data={"field": "Line1"})
        return {"p": _v(curve.Center)}
    if sub == "Sur courbe":
        length = edge.Length
        d = float(obj.Ratio) * length if bool(obj.UseRatio) else float(obj.Distance)
        if bool(obj.FromEnd):
            d = length - d
        if d < -tol.resolution_length or d > length + tol.resolution_length:
            raise AsInputError("AS_INPUT_INVALID",
                               "Position hors de la courbe (%.6g mm pour une longueur de %.6g mm)." % (d, length),
                               location="Wireframe", data={"field": "Distance", "length": length})
        d = min(max(d, 0.0), length)
        return {"p": _v(edge.valueAt(edge.getParameterByLength(d)))}
    if sub == "Tangent":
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

def _read_conic(obj):
    p0, p2 = _v(obj.Point1), _v(obj.Point2)
    t0, t2 = _v(obj.Direction), _v(obj.Direction2)
    if bool(obj.UsePassPoint):
        arc, kind = K.conic_from_passing_point(p0, t0, p2, t2, _v(obj.Point3))
    else:
        arc, kind = K.conic_from_tangents(p0, t0, p2, t2, float(obj.Parameter))
    return {"arc": arc, "kind": kind}


def _compute_conic(spec, topdata):
    shape = _to_bspline(spec["arc"]).toShape()
    topdata.diagnostics.info("AS_CONIC_KIND", location="Wireframe", message_fr="Conique : %s." % spec["kind"],
                             data={"kind": spec["kind"]})
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Helix / Spiral
# ---------------------------------------------------------------------------

def _placement(origin, axis):
    axis = np.asarray(axis, float)
    if np.linalg.norm(axis) <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Axe nul.", location="Wireframe", data={"field": "Direction"})
    return App.Placement(_fc(origin), App.Rotation(App.Vector(0, 0, 1), _fc(axis / np.linalg.norm(axis))))


def _bake(shape, placement):
    """Apply ``placement`` to the geometry itself so the result does not depend on the object Placement."""
    out = shape.transformGeometry(placement.toMatrix())
    out.Placement = App.Placement()
    return out


def _read_helix(obj):
    r, pitch, h = float(obj.Radius), float(obj.Pitch), float(obj.Height)
    taper, left = float(obj.Taper), bool(obj.LeftHanded)
    pts = K.helix_points(r, pitch, h, taper_deg=taper, left_handed=left)       # validation + tapered curve
    return {"pts": pts, "r": r, "pitch": pitch, "h": h, "taper": taper, "left": left,
            "placement": _placement(_v(obj.Point1), _v(obj.Direction))}


def _compute_helix(spec, topdata):
    if abs(spec["taper"]) < 1e-12:
        shape = Part.makeHelix(spec["pitch"], spec["h"], spec["r"], 0.0, spec["left"])      # exact cylindrical helix
    else:
        bs = Part.BSplineCurve()
        bs.interpolate([_fc(p) for p in spec["pts"]])
        shape = bs.toShape()
    shape = _bake(shape, spec["placement"])
    _journal(topdata, shape, "edge")
    return shape


def _read_spiral(obj):
    pts = K.spiral_points(float(obj.Radius), float(obj.EndRadius), float(obj.Turns), clockwise=bool(obj.Clockwise))
    return {"pts": pts, "placement": _placement(_v(obj.Point1), _v(obj.Direction))}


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


def _read_connect(obj):
    _need(obj, ("Line1", "Line2"), "Raccord")
    e1, e2 = _edge(obj, "Line1"), _edge(obj, "Line2")
    p0, t0, k0 = _end_condition(e1, bool(obj.End1), arriving=False)
    p1, t1, k1 = _end_condition(e2, bool(obj.End2), arriving=True)
    curve = K.connect_curve(p0, t0, p1, t1, continuity=str(obj.Continuity), tension0=float(obj.Tension1),
                            tension1=float(obj.Tension2), curvature0=k0, curvature1=k1)
    return {"curve": curve}


def _compute_connect(spec, topdata):
    shape = _to_bspline(spec["curve"]).toShape()
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Corner (planar, straight edges)
# ---------------------------------------------------------------------------

def _read_corner(obj):
    _need(obj, ("Line1", "Line2"), "Coin")
    l1, l2 = _line_from_ref(obj.Line1, "Line1"), _line_from_ref(obj.Line2, "Line2")
    circ = _pick(C.circle_bitangent_lines_radius(l1, l2, float(obj.Radius)), int(obj.Solution), "le coin")
    t1, t2 = l1.project(circ.center), l2.project(circ.center)
    corner = C.line_line_intersection(l1, l2)
    if corner is None:
        raise AsInputError("AS_INPUT_INVALID", "Coin : les droites sont parallèles.", location="Wireframe")
    toward = corner - circ.center
    mid = circ.center + circ.radius * toward / np.linalg.norm(toward) if np.linalg.norm(toward) > 1e-12 else t1
    return {"t1": t1, "mid": mid, "t2": t2}


def _compute_corner(spec, topdata):
    shape = Part.Arc(_fc(spec["t1"]), _fc(spec["mid"]), _fc(spec["t2"])).toShape()
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Spine
# ---------------------------------------------------------------------------

def _read_spine(obj):
    curves = list(getattr(obj, "Curves", []) or [])
    if len(curves) < 2:
        raise AsInputError("AS_INPUT_MISSING", "Spine : au moins 2 courbes de section requises (%d)." % len(curves),
                           location="Wireframe", data={"field": "Curves", "count": len(curves)})
    centres = []
    for i, c in enumerate(curves):
        try:
            shp = c.Shape
            centres.append(_v(shp.CenterOfMass if shp.Edges and not shp.Faces else shp.CenterOfMass))
        except Exception as exc:
            raise AsInputError("AS_INPUT_INVALID", "Section [%d] illisible : %s" % (i, exc), location="Wireframe",
                               data={"field": "Curves", "index": i}) from exc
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
    _prop(obj, "App::PropertyBool", "UseRatio", "Sur courbe : utiliser le rapport au lieu de la distance")
    _prop(obj, "App::PropertyBool", "FromEnd", "Sur courbe / extrémité : depuis la fin")
    _prop(obj, "App::PropertyLinkSub", "RefPoint", "Point de référence (défaut : origine)")
    _prop(obj, "App::PropertyLinkSub", "RefAxes", "Système d'axes (défaut : absolu)")
    obj.Direction = App.Vector(1, 0, 0)
    obj.Ratio = 0.5
    obj.UseRatio = False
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
    obj.Point1, obj.Point2 = App.Vector(0, 0, 0), App.Vector(20, 0, 0)
    obj.Direction, obj.Direction2 = App.Vector(1, 1, 0), App.Vector(1, -1, 0)
    obj.Parameter = 0.5
    obj.UsePassPoint = False
    return _finish(obj, ConicProxy, doc)


def make_helix_object(doc, name="AdvancedHelix"):
    if doc is None:
        return None
    obj = _new(doc, name, HelixProxy)
    for n, t, d in (("Radius", "App::PropertyFloat", "Rayon de départ (mm)"), ("Pitch", "App::PropertyFloat", "Pas (mm)"),
                    ("Height", "App::PropertyFloat", "Hauteur (mm)"), ("Taper", "App::PropertyFloat", "Dépouille (degrés)"),
                    ("LeftHanded", "App::PropertyBool", "Hélice à gauche")):
        _prop(obj, t, n, d)
    obj.Radius, obj.Pitch, obj.Height, obj.Taper, obj.LeftHanded = 10.0, 5.0, 20.0, 0.0, False
    return _finish(obj, HelixProxy, doc)


def make_spiral_object(doc, name="AdvancedSpiral"):
    if doc is None:
        return None
    obj = _new(doc, name, SpiralProxy)
    for n, t, d in (("Radius", "App::PropertyFloat", "Rayon de départ (mm)"),
                    ("EndRadius", "App::PropertyFloat", "Rayon d'arrivée (mm)"),
                    ("Turns", "App::PropertyFloat", "Nombre de tours"),
                    ("Clockwise", "App::PropertyBool", "Sens horaire")):
        _prop(obj, t, n, d)
    obj.Radius, obj.EndRadius, obj.Turns, obj.Clockwise = 2.0, 20.0, 3.0, False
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
    _prop(obj, "App::PropertyLinkSub", "Line1", "Courbe 1")
    _prop(obj, "App::PropertyLinkSub", "Line2", "Courbe 2")
    _prop(obj, "App::PropertyBool", "End1", "Courbe 1 : extrémité de fin (sinon début)")
    _prop(obj, "App::PropertyBool", "End2", "Courbe 2 : extrémité de fin (sinon début)")
    _prop(obj, "App::PropertyEnumeration", "Continuity", "Continuité")
    obj.Continuity = ["G0", "G1", "G2"]
    obj.Continuity = "G1"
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
    obj.Radius, obj.Solution = 5.0, 0
    ensure_result_properties(obj)
    return _finish(obj, CornerProxy, doc)


def make_spine_object(doc, name="AdvancedSpine"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkList", "Curves", "Courbes de section ordonnées")
    obj.Curves = []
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
