# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Features de type GSO (P6) : Junction, Bump, Wrap, Morphing, Seat Diabolo

Les noms et les entrées viennent du décompilé (``GSOJunction``, ``BumpDefine``, ``WrapCurveDefine``,
``DirWrapSurfaceDefine``, ``TopSimulation``/``TopDeformation``, ``TopProject``/``TopSplit*``) ; les algorithmes
ne sont pas lus : ce sont les constructions standard qui reproduisent le comportement documenté (§9.6, règle [D]).

  Junction   : surface de raccord entre deux courbes avec points de couplage, tangence aux supports (G0/G1/G2)
  Bump       : bosse à profil quintique C2 dans une zone fermée, appliquée à une face
  Wrap       : report d'une courbe ou d'une face d'une surface de référence vers une surface cible
  Morph      : déformation d'espace par fonctions radiales passant exactement par les couples de contrôle
  SeatDiabolo: parois de dépouille de part et d'autre d'une courbe de joint, limitées par des surfaces de base
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import gso as G
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_core.wireframe import construct as C
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _ANY, _shape, _pieces
from GuidedLoft import CurveWalker
from BlendSurfaceFeature import (_blend_tangent_dir, _make_blend_section, _make_g2_section, _support_curvature_vector,
                                 _shape_from_linksub)

_GRID = 40


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _face_of(obj, name):
    shape = _shape(obj, name)
    if not shape.Faces:
        raise AsInputError("AS_INPUT_INVALID", "%s : une face est attendue." % name, location="GSO", data={"field": name})
    return shape.Faces[0]


def _wire_of(shape, name):
    if not shape.Edges:
        raise AsInputError("AS_INPUT_INVALID", "%s : une courbe est attendue." % name, location="GSO", data={"field": name})
    return shape if shape.ShapeType == "Wire" else Part.Wire(shape.Edges)


def _regrid(face, mover, n):
    """New face on the parametric domain of ``face``: grid points moved by ``mover(points, uv, normals)``."""
    surf = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    us, vs = np.linspace(u0, u1, n), np.linspace(v0, v1, n)
    pts, uvs, nrm = [], [], []
    for v in vs:
        for u in us:
            p = surf.value(float(u), float(v))
            nn = face.normalAt(float(u), float(v))
            pts.append([p.x, p.y, p.z])
            uvs.append([u, v])
            nrm.append([nn.x, nn.y, nn.z])
    moved = np.asarray(mover(np.array(pts), np.array(uvs), np.array(nrm)), float).reshape(n, n, 3)
    out = Part.BSplineSurface()
    out.interpolate([[_fc(moved[j, i]) for i in range(n)] for j in range(n)])
    shape = out.toShape()
    if shape.isNull():
        raise AsInputError("AS_RESULT_INVALID", "Surface déformée vide.", location="GSO")
    return shape


def _spline_through(points, closed):
    bs = Part.BSplineCurve()
    pts = [_fc(p) for p in points]
    if closed:
        bs.interpolate(pts[:-1] if (pts[0] - pts[-1]).Length < 1e-9 else pts, PeriodicFlag=True)
    else:
        bs.interpolate(pts)
    return bs.toShape()


# ---------------------------------------------------------------------------
# Junction
# ---------------------------------------------------------------------------

def _read_junction(obj):
    w1 = _wire_of(_shape(obj, "Curve1"), "Curve1")
    w2 = _wire_of(_shape(obj, "Curve2"), "Curve2")
    c1, c2 = list(obj.CouplingPoints1), list(obj.CouplingPoints2)
    if len(c1) != len(c2):
        raise AsInputError("AS_INPUT_INVALID", "Points de couplage : %d sur la courbe 1, %d sur la courbe 2." % (len(c1), len(c2)),
                           location="Junction", data={"count1": len(c1), "count2": len(c2)})
    count = int(obj.Sections)
    if count < 3:
        raise AsInputError("AS_INPUT_INVALID", "Au moins 3 sections.", location="Junction", data={"field": "Sections"})
    spec = {"w1": CurveWalker(w1), "w2": CurveWalker(w2), "c1": c1, "c2": c2, "count": count,
            "cont1": str(obj.Continuity1), "cont2": str(obj.Continuity2), "tension": max(0.05, float(obj.Tension)),
            "supp1": None, "supp2": None}
    for i, name in ((1, "Support1"), (2, "Support2")):
        if spec["cont%d" % i] != "G0":
            if _is_unset(getattr(obj, name)):
                raise AsInputError("AS_INPUT_MISSING", "%s requis pour une continuité %s." % (name, spec["cont%d" % i]),
                                   location="Junction", data={"field": name})
            spec["supp%d" % i] = _shape_from_linksub(getattr(obj, name))
    return spec


def _compute_junction(spec, topdata):
    w1, w2 = spec["w1"], spec["w2"]
    f1 = [w1.fraction(_v(p)) for p in spec["c1"]]
    f2 = [w2.fraction(_v(p)) for p in spec["c2"]]
    order = np.argsort(f1)
    f1, f2 = [f1[i] for i in order], [f2[i] for i in order]
    try:
        m1, m2 = G.coupling_map(f1, f2)
    except ValueError as exc:
        raise AsInputError("AS_COUPLING_INCONSISTENT", "Points de couplage incohérents : %s." % exc, location="Junction") from exc
    s = np.linspace(0.0, 1.0, spec["count"])
    a, b = m1(s), m2(s)
    h = 1e-4

    def tangent(walker, f):
        p0, p1 = walker.point(max(f - h, 0.0)), walker.point(min(f + h, 1.0))
        d = p1 - p0
        return d.normalize() if d.Length > 1e-12 else App.Vector(0, 0, 1)
    ends = []
    for fa, fb in zip(a, b):
        p1, p2 = w1.point(float(fa)), w2.point(float(fb))
        t1, t2 = tangent(w1, float(fa)), tangent(w2, float(fb))
        chord1, chord2 = p2 - p1, p1 - p2
        bt1 = _blend_tangent_dir(p1, t1, spec["supp1"], p2) if spec["supp1"] is not None else (chord1.normalize() if chord1.Length > 1e-9 else t1)
        bt2 = _blend_tangent_dir(p2, t2, spec["supp2"], p1) if spec["supp2"] is not None else (chord2.normalize() if chord2.Length > 1e-9 else t2)
        ends.append((p1, bt1, p2, bt2))
    g2 = spec["cont1"] == "G2" and spec["cont2"] == "G2"
    if "G2" in (spec["cont1"], spec["cont2"]) and not g2:
        topdata.diagnostics.warning("AS_CONTINUITY_DOWNGRADED", location="Junction",
                                    message_fr="G2 demandée d'un seul côté : raccord en G1 des deux côtés.")
    curv = None
    if g2:
        curv = [(_support_curvature_vector(spec["supp1"], p1, bt1), _support_curvature_vector(spec["supp2"], p2, bt2))
                for p1, bt1, p2, bt2 in ends]
        if any(k1 is None or k2 is None for k1, k2 in curv):
            topdata.diagnostics.warning("AS_CONTINUITY_DOWNGRADED", location="Junction",
                                        message_fr="Courbure du support illisible : sections G1.")
            curv = None
    profiles = []
    for i, (p1, bt1, p2, bt2) in enumerate(ends):
        sec = (_make_g2_section(p1, bt1, curv[i][0], p2, bt2, curv[i][1], spec["tension"]) if curv is not None
               else _make_blend_section(p1, bt1, p2, bt2, spec["tension"]))
        if sec is not None:
            profiles.append(sec)
    if len(profiles) < 2:
        raise AsInputError("AS_SECTIONS_INSUFFICIENT", "Junction : sections insuffisantes.", location="Junction",
                           data={"valid_sections": len(profiles)})
    result = Part.makeLoft(profiles, False, False, False)
    topdata.diagnostics.info("AS_JUNCTION_BUILT", location="Junction", data={"couplings": len(f1), "sections": len(profiles)},
                             message_fr="Junction : %d couplage(s), %d sections." % (len(f1), len(profiles)))
    _journal(topdata, result, "face")
    return result


# ---------------------------------------------------------------------------
# Bump
# ---------------------------------------------------------------------------

def _read_bump(obj):
    face = _face_of(obj, "Face1")
    zone = _wire_of(_shape(obj, "Curve1"), "Curve1")
    if not zone.isClosed():
        raise AsInputError("AS_CONTOUR_OPEN", "La courbe de zone de la bosse doit être fermée.", location="Bump", data={"field": "Curve1"})
    n = int(obj.Grid)
    if n < 8:
        raise AsInputError("AS_INPUT_INVALID", "Grille : au moins 8 points par direction.", location="Bump", data={"field": "Grid"})
    return {"face": face, "zone": zone, "height": float(obj.Height), "grid": n, "sharp": float(obj.Sharpness),
            "dir": _v(obj.Direction) if bool(obj.UseDirection) else None}


def _compute_bump(spec, topdata):
    tol = default_tolerance()
    poly3 = np.array([[p.x, p.y, p.z] for p in spec["zone"].discretize(Number=200)])
    try:
        plane, rms = C.plane_mean(poly3)
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "Zone de la bosse dégénérée (%s)." % exc, location="Bump") from exc
    if rms > 0.05 * max(np.ptp(poly3, axis=0).max(), tol.resolution_length):
        raise AsInputError("AS_UNSUPPORTED_SUPPORT", "La courbe de zone doit être (presque) plane (écart %.3g mm)." % rms,
                           location="Bump", data={"rms": float(rms)})
    e1, e2 = plane.basis()
    to2d = lambda pts: np.stack([(pts - plane.origin) @ e1, (pts - plane.origin) @ e2], axis=1)           # noqa: E731
    poly2 = to2d(poly3)
    try:
        G.bump_weights(poly2[:1], poly2, None)
    except ValueError as exc:
        raise AsInputError("AS_INPUT_INVALID", "Zone de la bosse vide ou dégénérée.", location="Bump") from exc
    height, direction = spec["height"], spec["dir"]
    if direction is not None:
        direction = direction / np.linalg.norm(direction)

    def mover(points, uvs, normals):
        w = G.bump_weights(to2d(points), poly2, None, spec["sharp"])
        axis = normals if direction is None else np.tile(direction, (len(points), 1))
        return points + (height * w)[:, None] * axis
    if len(spec["face"].Edges) > 4:
        topdata.diagnostics.warning("AS_BUMP_FULL_DOMAIN", location="Bump",
                                    message_fr="Face découpée : la bosse est appliquée sur le domaine paramétrique complet.")
    result = _regrid(spec["face"], mover, spec["grid"])
    _journal(topdata, result, "face")
    return result


# ---------------------------------------------------------------------------
# Wrap
# ---------------------------------------------------------------------------

def _read_wrap(obj):
    src = _shape(obj, "Element1")
    if not (src.Edges or src.Faces):
        raise AsInputError("AS_INPUT_INVALID", "Wrap : une courbe ou une face est attendue.", location="Wrap", data={"field": "Element1"})
    return {"src": src, "ref": _face_of(obj, "RefSurface"), "target": _face_of(obj, "TargetSurface"),
            "scale": float(obj.HeightScale), "grid": int(obj.Grid)}


class _Mapper:
    def __init__(self, ref, target, scale):
        self.ref, self.target, self.scale = ref, target, scale

    def map_point(self, p):
        q = App.Vector(*map(float, p))
        d, pairs, _ = self.ref.distToShape(Part.Vertex(q))
        closest = pairs[0][0]
        u, v = self.ref.Surface.parameter(closest)
        n = self.ref.normalAt(u, v)
        h = float((q - closest).dot(n))
        a, b = G.normalise_uv(u, v, self.ref.ParameterRange)
        u2, v2 = G.denormalise_uv(a, b, self.target.ParameterRange)
        s = self.target.Surface.value(u2, v2)
        n2 = self.target.normalAt(u2, v2)
        out = s + n2 * G.wrap_height(h, self.scale)
        return np.array([out.x, out.y, out.z])


def _compute_wrap(spec, topdata):
    m = _Mapper(spec["ref"], spec["target"], spec["scale"])
    src = spec["src"]
    if src.Faces:
        face = src.Faces[0]
        result = _regrid(face, lambda pts, uv, nrm: np.array([m.map_point(p) for p in pts]), max(spec["grid"], 8))
        _journal(topdata, result, "face")
        return result
    edges = []
    for e in src.Edges:
        pts = [m.map_point(_v(e.valueAt(float(u)))) for u in np.linspace(e.FirstParameter, e.LastParameter, 60)]
        edges.append(_spline_through(pts, e.isClosed()))
    result = edges[0] if len(edges) == 1 else Part.Compound(edges)
    _journal(topdata, result, "edge")
    return result


# ---------------------------------------------------------------------------
# Morph
# ---------------------------------------------------------------------------

def _read_morph(obj):
    src, dst = list(obj.Sources), list(obj.Targets)
    if len(src) != len(dst):
        raise AsInputError("AS_INPUT_INVALID", "%d point(s) source pour %d cible(s)." % (len(src), len(dst)), location="Morph",
                           data={"sources": len(src), "targets": len(dst)})
    if len(src) < 4:
        raise AsInputError("AS_INPUT_MISSING", "Morphing : au moins 4 couples de contrôle (%d)." % len(src), location="Morph",
                           data={"count": len(src)})
    shape = _shape(obj, "Line1")
    if shape.Solids or shape.Shells:
        raise AsInputError("AS_UNSUPPORTED_SUPPORT", "Morphing de volumes ou de coques non géré : choisir courbes ou faces.", location="Morph")
    try:
        field = G.RBFDeformation([_v(p) for p in src], [_v(p) for p in dst], float(obj.Smoothing))
    except ValueError as exc:
        raise AsInputError("AS_INPUT_INVALID", "Points de contrôle : %s." % exc, location="Morph") from exc
    return {"shape": shape, "field": field, "grid": int(obj.Grid)}


def _compute_morph(spec, topdata):
    field, shape = spec["field"], spec["shape"]
    if shape.Faces:
        faces = [_regrid(f, lambda pts, uv, nrm: field.apply(pts), max(spec["grid"], 8)) for f in shape.Faces]
        result = faces[0] if len(faces) == 1 else Part.Compound(faces)
        _journal(topdata, result, "face")
        return result
    if shape.Edges:
        edges = []
        for e in shape.Edges:
            pts = field.apply(np.array([_v(e.valueAt(float(u))) for u in np.linspace(e.FirstParameter, e.LastParameter, 80)]))
            edges.append(_spline_through(pts, e.isClosed()))
        result = edges[0] if len(edges) == 1 else Part.Compound(edges)
        _journal(topdata, result, "edge")
        return result
    pts = field.apply(np.array([[v.Point.x, v.Point.y, v.Point.z] for v in shape.Vertexes]))
    result = Part.Compound([Part.Vertex(_fc(p)) for p in pts])
    _journal(topdata, result, "vertex")
    return result


# ---------------------------------------------------------------------------
# Seat diabolo
# ---------------------------------------------------------------------------

def _read_seat(obj):
    curve = _wire_of(_shape(obj, "Curve1"), "Curve1")
    if not curve.isClosed():
        raise AsInputError("AS_CONTOUR_OPEN", "La courbe de joint doit être fermée.", location="Seat", data={"field": "Curve1"})
    pull = _v(obj.PullDirection)
    if np.linalg.norm(pull) <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Direction de dépouille nulle.", location="Seat", data={"field": "PullDirection"})
    draft = float(obj.Draft)
    if not -80.0 < draft < 80.0:
        raise AsInputError("AS_INPUT_INVALID", "Angle de dépouille hors de ]-80°, 80°[.", location="Seat", data={"field": "Draft"})
    up, down = float(obj.LengthUp), float(obj.LengthDown)
    if up < 0 or down < 0 or up + down <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Longueurs de parois invalides.", location="Seat", data={"up": up, "down": down})
    pts = np.array([[p.x, p.y, p.z] for p in curve.discretize(Number=60)])
    plane, rms = C.plane_mean(pts)
    unit = pull / np.linalg.norm(pull)
    if rms > 0.01 * np.ptp(pts, axis=0).max() or abs(float(np.dot(plane.normal, unit))) < math.cos(math.radians(1.0)):
        raise AsInputError("AS_UNSUPPORTED_SUPPORT",
                           "La courbe de joint doit être plane et perpendiculaire à la direction de dépouille (écart %.3g mm)." % rms,
                           location="Seat", data={"rms": float(rms)})
    spec = {"curve": curve, "dir": unit, "draft": draft, "up": up, "down": down, "base_up": None, "base_down": None}
    for key, name in (("base_up", "BaseUp"), ("base_down", "BaseDown")):
        if not _is_unset(getattr(obj, name)):
            spec[key] = _shape(obj, name)
    return spec


def _offset(wire, distance):
    """Planar offset: positive distance widens the wire (larger perimeter), whichever the orientation."""
    if abs(distance) < 1e-12:
        return wire
    a, b = wire.makeOffset2D(distance, 0, False, False), wire.makeOffset2D(-distance, 0, False, False)
    wider, narrower = (a, b) if a.Length >= b.Length else (b, a)
    return wider if distance > 0 else narrower


def _wall(curve, direction, length, draft_deg, sign):
    if length <= 1e-12:
        return None
    far = _offset(curve, length * math.tan(math.radians(draft_deg)))
    far = far.copy()
    far.translate(_fc(sign * length * direction))
    return Part.makeLoft([curve, far], False, True, False)


def _trim(wall, base, curve):
    pieces = _pieces(wall, base)
    if len(pieces) < 2:
        return wall
    ref = Part.Vertex(curve.Vertexes[0].Point)
    return min(pieces, key=lambda p: p.distToShape(ref)[0])


def _compute_seat(spec, topdata):
    walls = []
    for length, sign, base in ((spec["up"], 1.0, spec["base_up"]), (spec["down"], -1.0, spec["base_down"])):
        w = _wall(spec["curve"], spec["dir"], length, spec["draft"], sign)
        if w is None:
            continue
        if base is not None:
            w = _trim(w, base, spec["curve"])
        walls.append(w)
    result = walls[0] if len(walls) == 1 else Part.Compound(walls)
    topdata.diagnostics.info("AS_SEAT_BUILT", location="Seat", data={"walls": len(walls)},
                             message_fr="Seat Diabolo : %d paroi(s)." % len(walls))
    _journal(topdata, result, "face")
    return result


JunctionProxy = _proxy("AdvancedJunction", "Junction", ("Shell", "Face", "Compound"), _read_junction, _compute_junction)
BumpProxy = _proxy("AdvancedBump", "Bump", ("Face", "Shell", "Compound"), _read_bump, _compute_bump)
WrapProxy = _proxy("AdvancedWrap", "Wrap", _ANY, _read_wrap, _compute_wrap)
MorphProxy = _proxy("AdvancedMorph", "Morph", _ANY, _read_morph, _compute_morph)
SeatProxy = _proxy("AdvancedSeatDiabolo", "SeatDiabolo", ("Shell", "Face", "Compound"), _read_seat, _compute_seat)


def _finish(obj, proxy_cls):
    ensure_result_properties(obj)
    proxy_cls(obj)
    obj.Document.recompute()
    return obj


def _new(doc, name, links):
    obj = doc.addObject("Part::FeaturePython", name)
    for n, d in links:
        _prop(obj, "App::PropertyLinkSub", n, d)
    return obj


def make_junction_object(doc, name="AdvancedJunction"):
    if doc is None:
        return None
    obj = _new(doc, name, [("Curve1", "Courbe 1"), ("Curve2", "Courbe 2"), ("Support1", "Support de la courbe 1"),
                           ("Support2", "Support de la courbe 2")])
    _prop(obj, "App::PropertyVectorList", "CouplingPoints1", "Points de couplage sur la courbe 1")
    _prop(obj, "App::PropertyVectorList", "CouplingPoints2", "Points de couplage correspondants sur la courbe 2")
    for n in ("Continuity1", "Continuity2"):
        _prop(obj, "App::PropertyEnumeration", n, "Continuité côté courbe")
        setattr(obj, n, ["G0", "G1", "G2"])
        setattr(obj, n, "G0")
    _prop(obj, "App::PropertyFloat", "Tension", "Ampleur de la tangence")
    _prop(obj, "App::PropertyInteger", "Sections", "Nombre de sections")
    obj.CouplingPoints1, obj.CouplingPoints2, obj.Tension, obj.Sections = [], [], 0.5, 41
    return _finish(obj, JunctionProxy)


def make_bump_object(doc, name="AdvancedBump"):
    if doc is None:
        return None
    obj = _new(doc, name, [("Face1", "Face à déformer"), ("Curve1", "Courbe fermée limitant la bosse")])
    _prop(obj, "App::PropertyFloat", "Height", "Hauteur de la bosse (mm, signée)")
    _prop(obj, "App::PropertyFloat", "Sharpness", "Exposant du profil (>1 : plus pointu)")
    _prop(obj, "App::PropertyBool", "UseDirection", "Déplacer selon une direction fixe (sinon la normale)")
    _prop(obj, "App::PropertyVector", "Direction", "Direction de la bosse")
    _prop(obj, "App::PropertyInteger", "Grid", "Points par direction de la grille")
    obj.Height, obj.Sharpness, obj.UseDirection, obj.Direction, obj.Grid = 2.0, 1.0, False, App.Vector(0, 0, 1), _GRID
    return _finish(obj, BumpProxy)


def make_wrap_object(doc, name="AdvancedWrap"):
    if doc is None:
        return None
    obj = _new(doc, name, [("Element1", "Courbe ou face à reporter"), ("RefSurface", "Surface de référence"),
                           ("TargetSurface", "Surface cible")])
    _prop(obj, "App::PropertyFloat", "HeightScale", "Échelle de la hauteur au-dessus de la surface")
    _prop(obj, "App::PropertyInteger", "Grid", "Points par direction (faces)")
    obj.HeightScale, obj.Grid = 1.0, _GRID
    return _finish(obj, WrapProxy)


def make_morph_object(doc, name="AdvancedMorph"):
    if doc is None:
        return None
    obj = _new(doc, name, [("Line1", "Courbe ou face à déformer")])
    _prop(obj, "App::PropertyVectorList", "Sources", "Points de contrôle de départ")
    _prop(obj, "App::PropertyVectorList", "Targets", "Positions d'arrivée")
    _prop(obj, "App::PropertyFloat", "Smoothing", "Lissage (0 = interpolation exacte)")
    _prop(obj, "App::PropertyInteger", "Grid", "Points par direction (faces)")
    obj.Sources, obj.Targets, obj.Smoothing, obj.Grid = [], [], 0.0, _GRID
    return _finish(obj, MorphProxy)


def make_seat_diabolo_object(doc, name="AdvancedSeatDiabolo"):
    if doc is None:
        return None
    obj = _new(doc, name, [("Curve1", "Courbe de joint fermée"), ("BaseUp", "Surface limitant la paroi haute"),
                           ("BaseDown", "Surface limitant la paroi basse")])
    _prop(obj, "App::PropertyVector", "PullDirection", "Direction de dépouille")
    _prop(obj, "App::PropertyFloat", "Draft", "Angle de dépouille (degrés, > 0 : s'évase en s'éloignant du joint)")
    _prop(obj, "App::PropertyFloat", "LengthUp", "Longueur de la paroi côté +")
    _prop(obj, "App::PropertyFloat", "LengthDown", "Longueur de la paroi côté -")
    obj.PullDirection, obj.Draft, obj.LengthUp, obj.LengthDown = App.Vector(0, 0, 1), 5.0, 10.0, 10.0
    return _finish(obj, SeatProxy)
