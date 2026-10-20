# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Fil de fer : Plane / Line / Circle (équivalent CATIA GSD Wireframe)

Chaque feature a un sous-type (propriété ``SubType``) et s'exécute dans le cadre de
build GSD (tolérances CGM, diagnostics typés, journal, niveau d'algorithme).
La géométrie vient de ``advanced_surface_core.wireframe.construct`` (numpy pur) ;
ce module ne fait que lire les propriétés, résoudre les références FreeCAD et
convertir en ``Part``.

Sous-types
  Plane  : Décalé | Parallèle par un point | Angle/Normal à un plan | Par trois points | Par deux droites |
           Par un point et une droite | Par une courbe plane | Normale à une courbe | Tangent à une surface | Equation | Moyen
  Line   : Point-Point | Point-Direction | Angle/Normale à une courbe | Tangente | Normale à une surface | Bissectrice
  Circle : Centre - Rayon | Centre - Point | 2 Points - Rayon | 3 Points | Center - Axe | Bitangent - Rayon |
           Bitangent - Point | Tritangent | Centre - Tangente

Références (LinkSub) : droites = arête, plans = face plane (ou datum), Moyen = ``Points``.
"""

import math
import os

import FreeCAD as App
import Part
import numpy as np

from advanced_surface_core.diagnostic import AsInputError, AsInternalError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_core.wireframe import construct as C
from advanced_surface_services.common import execute_with_build

G = "AdvancedSurface"

PLANE_TYPES = ["Décalé", "Parallèle par un point", "Angle/Normal à un plan", "Par trois points", "Par deux droites",
               "Par un point et une droite", "Par une courbe plane", "Normale à une courbe", "Tangent à une surface",
               "Equation", "Moyen"]
LINE_ANGLE = "Angle/Normale à une courbe"
LINE_TYPES = ["Point-Point", "Point-Direction", LINE_ANGLE, "Tangente", "Normale à une surface", "Bissectrice"]
LENGTH_TYPES = ["Longueur", "Point Début Infini", "Infinie", "Point Fin Infini"]
CIRCLE_TYPES = ["Centre - Rayon", "Centre - Point", "2 Points - Rayon", "3 Points", "Center - Axe", "Bitangent - Rayon",
                "Bitangent - Point", "Tritangent", "Centre - Tangente"]
LIMIT_MODES = ["Arc", "Complet", "Entre points", "Complémentaire"]

# Références (LinkSub) obligatoires par sous-type.
_REQUIRED_LINKS = {
    "Plane": {"Décalé": ("RefPlane",), "Parallèle par un point": ("RefPlane",), "Angle/Normal à un plan": ("AxisLine", "RefPlane"),
              "Par deux droites": ("Line1", "Line2"), "Par un point et une droite": ("Line1",), "Par une courbe plane": ("Line1",),
              "Normale à une courbe": ("Line1",), "Tangent à une surface": ("RefSurface",)},
    "Line": {"Angle/Normale à une courbe": ("Line1",), "Tangente": ("Line1", "Line2"), "Bissectrice": ("Line1", "Line2"),
             "Normale à une surface": ("RefSurface",)},
    "Circle": {"Center - Axe": ("Line1",), "Bitangent - Rayon": ("Line1", "Line2"), "Bitangent - Point": ("Line1", "Line2"),
               "Tritangent": ("Line1", "Line2", "Line3"), "Centre - Tangente": ("CenterElement", "Line1")},
}

_ICON = os.path.join(App.getResourceDir(), "Mod", "AdvancedSurface", "Gui", "Resources", "icons",
                     "AdvancedSurface_Workbench.svg")


# ---------------------------------------------------------------------------
# Résolution des références
# ---------------------------------------------------------------------------

def _v(vec):
    return np.array([vec.x, vec.y, vec.z], float)


def _fc(arr):
    return App.Vector(float(arr[0]), float(arr[1]), float(arr[2]))


def _is_unset(ref):
    return not ref or (isinstance(ref, (tuple, list)) and not ref[0])


def _element(ref, kind):
    """Sous-élément ``kind`` ('Edge' ou 'Face') d'un LinkSub ; objet entier accepté s'il n'en a qu'un."""
    obj = ref[0] if isinstance(ref, (tuple, list)) else ref
    subs = []
    if isinstance(ref, (tuple, list)) and len(ref) > 1:
        subs = [s for s in (ref[1] if isinstance(ref[1], (list, tuple)) else [ref[1]]) if s]
    shape = obj.Shape
    if subs:
        return shape.getElement(subs[0])
    items = shape.Edges if kind == "Edge" else shape.Faces
    if len(items) != 1:
        raise ValueError("%d %s(s) dans '%s' : préciser lequel" % (len(items), kind, getattr(obj, "Name", obj)))
    return items[0]


def _line_from_ref(ref, name):
    """Droite portée par une arête : sa direction si elle est rectiligne, sinon la corde (ou la tangente
    de départ pour une courbe fermée)."""
    try:
        edge = _element(ref, "Edge")
        p0 = edge.valueAt(edge.FirstParameter)
        d = edge.tangentAt(edge.FirstParameter)
        if type(edge.Curve).__name__ not in ("Line", "LineSegment"):
            chord = edge.valueAt(edge.LastParameter) - p0
            if chord.Length > default_tolerance().resolution_length:
                d = chord
        return C.line_point_direction(_v(p0), _v(d))
    except AsInputError:
        raise
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "%s : référence de droite illisible (%s)." % (name, exc),
                           location="Wireframe", data={"field": name}) from exc


def _plane_from_ref(ref, name):
    try:
        face = _element(ref, "Face")
        surf = face.Surface
        if type(surf).__name__ != "Plane":
            raise ValueError("la face n'est pas plane (%s)" % type(surf).__name__)
        u, v = surf.parameter(face.CenterOfMass)
        return C.plane_from_point_normal(_v(surf.value(u, v)), _v(face.normalAt(u, v)))
    except AsInputError:
        raise
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "%s : référence de plan illisible (%s)." % (name, exc),
                           location="Wireframe", data={"field": name}) from exc


def _check_links(kind, sub, obj):
    for name in _REQUIRED_LINKS.get(kind, {}).get(sub, ()):
        if _is_unset(getattr(obj, name, None)):
            raise AsInputError("AS_INPUT_MISSING", "%s non défini (sous-type « %s »)." % (name, sub),
                               location="Wireframe", data={"field": name, "subtype": sub})


def _pick(solutions, index, what):
    if not solutions:
        raise AsInputError("AS_INPUT_INVALID", "Aucune solution pour %s." % what, location="Wireframe")
    if not 0 <= index < len(solutions):
        raise AsInputError("AS_INPUT_INVALID",
                           "Solution %d inexistante pour %s (%d solutions)." % (index, what, len(solutions)),
                           location="Wireframe", data={"field": "Solution", "count": len(solutions)})
    return solutions[index]


def _journal(topdata, shape, role):
    op = topdata.journal.begin_op("Wireframe")
    ids = topdata.journal.ids
    topdata.journal.report_creation(op, [ids.next(op, role) for _ in (shape.Faces if role == "face" else shape.Edges)],
                                    role=role)


# ---------------------------------------------------------------------------
# Plane
# ---------------------------------------------------------------------------

def _project_axis(axis, plane):
    """Axis line projected on the plane (its direction and a point of it)."""
    d = axis.direction - float(np.dot(axis.direction, plane.normal)) * plane.normal
    if np.linalg.norm(d) <= default_tolerance().resolution_angle:
        raise AsInputError("AS_INPUT_INVALID", "L'axe de rotation est normal au plan de référence : projection impossible.",
                           location="Wireframe", data={"field": "AxisLine"})
    return C.Line(plane.project(axis.origin), d / np.linalg.norm(d))


def _edge_plane(edge):
    pts = [_v(edge.valueAt(u)) for u in np.linspace(edge.FirstParameter, edge.LastParameter, 33)]
    plane, rms = C.plane_mean(pts)
    if rms > default_tolerance().resolution_length * 10:
        raise AsInputError("AS_INPUT_INVALID", "La courbe n'est pas plane (écart %.3g mm)." % rms, location="Wireframe",
                           data={"field": "Line1"})
    return plane


def _point_on_edge(edge, ref):
    """Parameter of the chosen point on the edge (nearest), else of its middle (by length)."""
    if _is_unset(ref):
        return edge.getParameterByLength(edge.Length / 2.0)
    return min(max(edge.Curve.parameter(_fc(_point_of(ref, "RefPoint"))), edge.FirstParameter), edge.LastParameter)


def _equation_plane(obj):
    from WireframeCurves import reference_axes
    n_local = np.array([float(obj.EqA), float(obj.EqB), float(obj.EqC)])
    nn = float(np.linalg.norm(n_local))
    if nn <= default_tolerance().eps_length:
        raise AsInputError("AS_INPUT_INVALID", "Équation de plan dégénérée (A = B = C = 0).", location="Wireframe",
                           data={"field": "EqA"})
    axes = reference_axes(getattr(obj, "RefAxes", None))
    origin, rot = (axes if axes is not None else (np.zeros(3), np.eye(3)))
    n = rot @ n_local
    n = n / np.linalg.norm(n)
    if not _is_unset(getattr(obj, "RefPoint", None)):                     # the plane goes through the chosen point
        return C.Plane(_point_of(obj.RefPoint, "RefPoint"), n)
    return C.Plane(origin + float(obj.EqD) / nn * n, n)


def _read_plane(obj):
    sub = getattr(obj, "SubType", PLANE_TYPES[0])
    _check_links("Plane", sub, obj)
    P = [_v(getattr(obj, n)) for n in ("Point1", "Point2", "Point3")]
    spec = {"sub": sub, "size": max(float(getattr(obj, "Size", 100.0)), default_tolerance().resolution_length)}
    if sub == "Décalé":
        distance = float(obj.Distance)
        spec["plane"] = C.plane_offset(_plane_from_ref(obj.RefPlane, "RefPlane"), -distance if bool(obj.Reverse) else distance)
    elif sub == "Parallèle par un point":
        spec["plane"] = C.plane_from_point_normal(P[0], _plane_from_ref(obj.RefPlane, "RefPlane").normal)
    elif sub == "Angle/Normal à un plan":
        ref = _plane_from_ref(obj.RefPlane, "RefPlane")
        axis = _line_from_ref(obj.AxisLine, "AxisLine")
        if bool(obj.ProjectAxis):
            axis = _project_axis(axis, ref)
        spec["plane"] = C.plane_angle(ref, axis, float(obj.Angle))
    elif sub == "Par trois points":
        spec["plane"] = C.plane_from_3_points(*P)
    elif sub == "Par deux droites":
        l1, l2 = _line_from_ref(obj.Line1, "Line1"), _line_from_ref(obj.Line2, "Line2")
        n = np.cross(l1.direction, l2.direction)
        if not bool(obj.ForbidNonCoplanar) and np.linalg.norm(n) > np.sin(default_tolerance().resolution_angle):
            spec["plane"] = C.Plane(l1.origin, n / np.linalg.norm(n))     # skew lines: through the first, parallel to the second
        else:
            spec["plane"] = C.plane_from_2_lines(l1, l2)
    elif sub == "Par un point et une droite":
        spec["plane"] = C.plane_from_point_line(P[0], _line_from_ref(obj.Line1, "Line1"))
    elif sub == "Par une courbe plane":
        spec["plane"] = _edge_plane(_element(obj.Line1, "Edge"))
    elif sub == "Normale à une courbe":
        edge = _element(obj.Line1, "Edge")
        u = _point_on_edge(edge, obj.RefPoint)
        spec["plane"] = C.plane_from_point_normal(_v(edge.valueAt(u)), _v(edge.tangentAt(u)))
    elif sub == "Tangent à une surface":
        face = _element(obj.RefSurface, "Face")
        if _is_unset(obj.RefPoint):
            u0, u1, v0, v1 = face.ParameterRange
            u, v = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
        else:
            u, v = face.Surface.parameter(_fc(_point_of(obj.RefPoint, "RefPoint")))
        spec["plane"] = C.plane_from_point_normal(_v(face.valueAt(u, v)), _v(face.normalAt(u, v)))
    elif sub == "Equation":
        spec["plane"] = _equation_plane(obj)
    elif sub == "Moyen":
        pts = [_v(p) for p in getattr(obj, "Points", [])]
        spec["plane"], spec["rms"] = C.plane_mean(pts)
    else:
        raise AsInputError("AS_INPUT_INVALID", "Sous-type de plan inconnu : %s" % sub, location="Wireframe")
    return spec


def _compute_plane(spec, topdata):
    pl = spec["plane"]
    s = spec["size"]
    shape = Part.Plane(_fc(pl.origin), _fc(pl.normal)).toShape(-s / 2, s / 2, -s / 2, s / 2)
    if "rms" in spec:
        topdata.diagnostics.info("AS_PLANE_MEAN_RMS", location="Wireframe",
                                 message_fr="Écart quadratique moyen au plan : %.6g mm." % spec["rms"],
                                 data={"rms": spec["rms"]})
    _journal(topdata, shape, "face")
    return shape


# ---------------------------------------------------------------------------
# Line
# ---------------------------------------------------------------------------

_INFINITE = 1e4                                  # mm : length given to the "infinite" ends of a line (the view is fitted around it)


def _point_of(ref, name):
    """Position designated by a vertex sub-element or by an object reduced to one vertex."""
    target = ref[0] if isinstance(ref, (tuple, list)) else ref
    subs = [s for s in (ref[1] if isinstance(ref, (tuple, list)) and len(ref) > 1 and isinstance(ref[1], (list, tuple))
                        else [ref[1]] if isinstance(ref, (tuple, list)) and len(ref) > 1 else []) if s]
    try:
        if subs and subs[0].startswith("Vertex"):
            return _v(target.Shape.getElement(subs[0]).Point)
        if len(target.Shape.Vertexes) == 1 and not target.Shape.Edges:
            return _v(target.Shape.Vertexes[0].Point)
    except Exception:
        pass
    raise AsInputError("AS_INPUT_INVALID", "%s : un point est attendu." % name, location="Wireframe", data={"field": name})


def _line_param(line, point):
    return float(np.dot(_v(point) - line.origin, line.direction)) if not isinstance(point, np.ndarray) \
        else float(np.dot(point - line.origin, line.direction))


def _until_param(line, ref, near, name):
    """Abscissa on ``line`` of the element ``ref`` (point, curve or surface) the line must extend to."""
    target = ref[0] if isinstance(ref, (tuple, list)) else ref
    subs = [s for s in (ref[1] if isinstance(ref, (tuple, list)) and len(ref) > 1 and isinstance(ref[1], (list, tuple))
                        else [ref[1]] if isinstance(ref, (tuple, list)) and len(ref) > 1 else []) if s]
    fail = AsInputError("AS_INPUT_INVALID", "%s : la droite ne rencontre pas cet élément." % name, location="Wireframe",
                        data={"field": name})
    try:
        shape = target.Shape.getElement(subs[0]) if subs else target.Shape
        if shape.ShapeType == "Vertex" or (not shape.Edges and len(shape.Vertexes) == 1):
            return _line_param(line, shape.Vertexes[0].Point)
        fc_line = Part.Line()
        fc_line.Location, fc_line.Direction = _fc(line.origin), _fc(line.direction)
        if shape.ShapeType == "Face" or (not subs and shape.Faces):
            face = shape if shape.ShapeType == "Face" else shape.Faces[0]
            ts = [_line_param(line, np.array([h.X, h.Y, h.Z])) for g in fc_line.intersect(face.Surface) or [] for h in g]
        else:
            edge = shape if shape.ShapeType == "Edge" else shape.Edges[0]
            seg = Part.LineSegment(_fc(line.point_at(-_INFINITE)), _fc(line.point_at(_INFINITE))).toShape()
            dist, sols, _info = seg.distToShape(edge)
            ts = [_line_param(line, _v(a)) for a, _b in sols[:1]]
    except AsInputError:
        raise
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "%s : élément illisible (%s)." % (name, exc), location="Wireframe",
                           data={"field": name}) from exc
    if not ts:
        raise fail
    return min(ts, key=lambda t: abs(t - near))


def _curve_normal(edge, tangent):
    """Normal of the plane in which the angle is measured: the curve's plane, else the Z axis (X when the curve is vertical)."""
    pts = [_v(edge.valueAt(u)) for u in np.linspace(edge.FirstParameter, edge.LastParameter, 17)]
    try:
        plane, rms = C.plane_mean(pts)
        if rms <= default_tolerance().resolution_length * 10 and type(edge.Curve).__name__ not in ("Line", "LineSegment"):
            return plane.normal
    except AsInputError:
        pass
    axis = np.array([0.0, 0.0, 1.0]) if abs(tangent[2]) < 0.999 else np.array([1.0, 0.0, 0.0])
    return axis


def _on_curve_point(edge, ref):
    """Parameter and position on ``edge`` of the chosen point (nearest point of the curve), else the start of the curve."""
    if _is_unset(ref):
        u = edge.FirstParameter
    else:
        u = min(max(edge.Curve.parameter(_fc(_point_of(ref, "RefPoint"))), edge.FirstParameter), edge.LastParameter)
    return u, _v(edge.valueAt(u)), _v(edge.tangentAt(u))


def _surface_point_normal(face, ref):
    if _is_unset(ref):
        u0, u1, v0, v1 = face.ParameterRange
        u, v = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
    else:
        u, v = face.Surface.parameter(_fc(_point_of(ref, "RefPoint")))
    return _v(face.valueAt(u, v)), _v(face.normalAt(u, v))


def _read_line(obj):
    sub = getattr(obj, "SubType", LINE_TYPES[0])
    _check_links("Line", sub, obj)
    p1, p2 = _v(obj.Point1), _v(obj.Point2)
    base = 0.0                                              # length of the defining segment (Point-Point, Tangente)
    notes = []
    if sub == "Point-Point":
        line = C.line_point_point(p1, p2)
        base = float(np.linalg.norm(p2 - p1))
    elif sub == "Point-Direction":
        line = C.line_point_direction(p1, _v(obj.Direction))
    elif sub == LINE_ANGLE:
        edge = _element(obj.Line1, "Edge")
        _u, point, tangent = _on_curve_point(edge, obj.RefPoint)
        if not _is_unset(obj.Support):
            normal = _plane_from_ref(obj.Support, "Support").normal
        else:
            normal = _curve_normal(edge, tangent)
        line = C.line_angle(C.Line(point, tangent / np.linalg.norm(tangent)), point, float(obj.Angle), plane_normal=normal)
    elif sub == "Tangente":
        from LineTangents import bi_tangent_segments, mono_tangent_points
        e1 = _element(obj.Line1, "Edge")
        if str(obj.TangentMode) == "Mono-Tangente":
            start = _point_of(obj.Line2, "Line2")
            sols = [(start, c) for c in mono_tangent_points(e1, start)]
        else:
            sols = bi_tangent_segments(e1, _element(obj.Line2, "Edge"))
        a, b = _pick_wrapped(sols, int(obj.Solution), "la droite tangente")
        line = C.line_point_point(a, b)
        base = float(np.linalg.norm(b - a))
    elif sub == "Bissectrice":
        line = C.line_bisecting(_line_from_ref(obj.Line1, "Line1"), _line_from_ref(obj.Line2, "Line2"),
                                int(obj.Solution) % 2)
        if not _is_unset(obj.BisectorPoint):                  # through the chosen point instead of the intersection
            line = C.Line(_point_of(obj.BisectorPoint, "BisectorPoint"), line.direction)
    elif sub == "Normale à une surface":
        point, normal = _surface_point_normal(_element(obj.RefSurface, "Face"), obj.RefPoint)
        line = C.Line(point, normal / np.linalg.norm(normal))
    else:
        raise AsInputError("AS_INPUT_INVALID", "Sous-type de droite inconnu : %s" % sub, location="Wireframe")
    if sub in ("Point-Direction", "Bissectrice") and not _is_unset(obj.Support):
        notes.append("Le support n'est pas pris en compte pour ce type de droite.")
    if bool(obj.Reverse):                                    # same segment, walked the other way round
        line = C.Line(line.point_at(base), -line.direction)
    start, end = float(obj.Length2), float(obj.Length1)
    if bool(obj.Symmetric):
        start = end
    t0, t1 = -start, base + end
    if not _is_unset(obj.StartUntil):
        t0 = _until_param(line, obj.StartUntil, t0, "StartUntil")
    if not _is_unset(obj.EndUntil):
        t1 = _until_param(line, obj.EndUntil, t1, "EndUntil")
    length_type = str(obj.LengthType)
    if length_type in ("Infinie", "Point Début Infini"):
        t0 = -_INFINITE
    if length_type in ("Infinie", "Point Fin Infini"):
        t1 = base + _INFINITE
    if t1 - t0 <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Longueur du segment nulle (Début + Fin).",
                           location="Wireframe", data={"field": "Length1"})
    return {"line": line, "t0": t0, "t1": t1, "notes": notes}


def _pick_wrapped(solutions, index, what):
    if not solutions:
        raise AsInputError("AS_INPUT_INVALID", "Aucune solution pour %s." % what, location="Wireframe")
    return solutions[index % len(solutions)]                 # « Solution suivante » cycles through the solutions


def _compute_line(spec, topdata):
    ln = spec["line"]
    shape = Part.LineSegment(_fc(ln.point_at(spec["t0"])), _fc(ln.point_at(spec["t1"]))).toShape()
    for note in spec.get("notes", ()):
        topdata.diagnostics.warning("AS_LINE_SUPPORT_IGNORED", location="Wireframe", message_fr=note)
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Circle
# ---------------------------------------------------------------------------

def _circle_support(obj):
    return None if _is_unset(obj.Support) else _plane_from_ref(obj.Support, "Support")


def _circle_normal(obj, support):
    """Axis of the circle : the typed direction (« Calcul de l'axe »), else the support plane's normal, else the stored one."""
    if bool(obj.AxisManual) or support is None:
        return _v(obj.Normal)
    return np.asarray(support.normal, float)


def _read_circle(obj):
    sub = getattr(obj, "SubType", CIRCLE_TYPES[0])
    _check_links("Circle", sub, obj)
    support = _circle_support(obj)
    on_support = bool(obj.OnSupport3 if sub == "3 Points" else obj.OnSupport) and support is not None
    flat = (lambda p: np.asarray(support.project(p), float)) if on_support else (lambda p: p)
    p1, p2, p3 = (flat(_v(getattr(obj, n))) for n in ("Point1", "Point2", "Point3"))
    normal = _circle_normal(obj, support)
    notes = []
    arc_points = None
    if sub == "Centre - Rayon":
        circ = C.circle_center_radius(flat(_v(obj.Center)), normal, float(obj.Radius))
    elif sub == "Centre - Point":
        circ = C.circle_center_point(flat(_v(obj.Center)), p1, normal)
    elif sub == "3 Points":
        circ = C.circle_3_points(p1, p2, p3)
        arc_points = (p1, p2, p3)
    elif sub == "2 Points - Rayon":
        side = int(obj.Side) * (1 if int(obj.Solution) % 2 == 0 else -1)           # « Solution suivante » flips the side
        circ = C.circle_2_points_radius(p1, p2, float(obj.Radius), normal, side)
        arc_points = (p1, None, p2)
    elif sub == "Center - Axe":
        axis = _line_from_ref(obj.Line1, "Line1")
        centre = axis.project(p1) if bool(obj.ProjectPoint) else _v(obj.Point1)
        circ = C.circle_center_radius(centre, axis.direction, float(obj.Radius))
    elif sub == "Bitangent - Rayon":
        circ = _pick(C.circle_bitangent_lines_radius(_line_from_ref(obj.Line1, "Line1"),
                                                     _line_from_ref(obj.Line2, "Line2"), float(obj.Radius)),
                     int(obj.Solution), "le cercle bitangent")
        notes.extend(_trim_notes(obj, (1, 2)))
    elif sub == "Bitangent - Point":
        from CircleTangents import bitangent_point, plane_of
        e1, e2 = _element(obj.Line1, "Edge"), _element(obj.Line2, "Edge")
        pts = [_v(e.valueAt(u)) for e in (e1, e2) for u in np.linspace(e.FirstParameter, e.LastParameter, 25)] + [p1]
        plane = support if support is not None else plane_of(pts)
        circ = _pick_wrapped(bitangent_point(e1, e2, p1, plane), int(obj.Solution), "le cercle bitangent")
        notes.extend(_trim_notes(obj, (1, 2)))
    elif sub == "Tritangent":
        circ = _pick(C.circle_tritangent(_line_from_ref(obj.Line1, "Line1"), _line_from_ref(obj.Line2, "Line2"),
                                         _line_from_ref(obj.Line3, "Line3")), int(obj.Solution),
                     "le cercle tritangent")
        notes.extend(_trim_notes(obj, (1, 3)))
    elif sub == "Centre - Tangente":
        from CircleTangents import center_tangent, plane_of
        edge = _element(obj.Line1, "Edge")
        centre = flat(_point_of(obj.CenterElement, "CenterElement"))
        axis = normal if (bool(obj.AxisManual) or support is not None) else plane_of(
            [centre] + [_v(edge.valueAt(u)) for u in np.linspace(edge.FirstParameter, edge.LastParameter, 25)]).normal
        circ = _pick_wrapped(center_tangent(edge, centre, axis), int(obj.Solution), "le cercle tangent")
    else:
        raise AsInputError("AS_INPUT_INVALID", "Sous-type de cercle inconnu : %s" % sub, location="Wireframe")
    return {"circle": circ, "a0": float(obj.StartAngle), "a1": float(obj.EndAngle), "mode": str(obj.LimitMode),
            "arc_points": arc_points, "notes": notes}


def _trim_notes(obj, which):
    return ["Découpe et assemblage de l'élément %d : non appliqué." % k for k in which if bool(getattr(obj, "Trim%d" % k))]


def _arc_angles(spec):
    """(start, end) in degrees of the arc to draw, or None for the full circle."""
    c, mode = spec["circle"], spec["mode"]
    pts = spec["arc_points"]
    if mode == "Complet":
        return None
    if mode in ("Entre points", "Complémentaire") and pts is not None:
        a, mid, b = pts
        a0, a1 = math.degrees(c.angle_of(a)), math.degrees(c.angle_of(b))
        if mid is not None:                                          # three points : the arc goes through the middle one
            am = math.degrees(c.angle_of(mid))
            if (am - a0) % 360.0 > (a1 - a0) % 360.0:
                a0, a1 = a1, a0
        if mode == "Complémentaire":
            a0, a1 = a1, a0
        return a0, a1
    a0, a1 = spec["a0"], spec["a1"]
    if abs(a1 - a0) >= 360.0 - 1e-9 or a1 == a0:
        return None
    return a0, a1


def _compute_circle(spec, topdata):
    c = spec["circle"]
    angles = _arc_angles(spec)
    if angles is None:
        shape = Part.Circle(_fc(c.center), _fc(c.normal), c.radius).toShape()
    else:
        a0, a1 = angles
        if a1 < a0:
            a1 += 360.0
        am = math.radians((a0 + a1) / 2.0)
        shape = Part.Arc(_fc(c.point_at(math.radians(a0))), _fc(c.point_at(am)),
                         _fc(c.point_at(math.radians(a1)))).toShape()
    if shape.isNull():
        raise AsInternalError("GSMMODELINTERNAL_ERR_2800", "Cercle : forme nulle.", location="Wireframe")
    for note in spec.get("notes", ()):
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Wireframe", message_fr=note)
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Proxies, factories
# ---------------------------------------------------------------------------

class _WireframeProxy:
    Type = "AdvancedWireframe"
    label = "Wireframe"
    expected = ("Edge", "Wire")
    reader = staticmethod(lambda obj: None)
    computer = staticmethod(lambda spec, td: None)

    def __init__(self, obj):
        obj.Proxy = self
        try:                                              # fournisseur de vue lisible (points/courbes) ; GUI seulement
            from ViewProviders import attach_result_view
            attach_result_view(obj)
        except ImportError:
            pass

    def execute(self, obj):
        execute_with_build(obj, self.label, self.expected, self.reader, self.computer)

    def onChanged(self, obj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass


class PlaneProxy(_WireframeProxy):
    Type = "AdvancedPlane"
    label = "Plane"
    expected = ("Face",)
    reader = staticmethod(_read_plane)
    computer = staticmethod(_compute_plane)


class LineProxy(_WireframeProxy):
    Type = "AdvancedLine"
    label = "Line"
    reader = staticmethod(_read_line)
    computer = staticmethod(_compute_line)


class CircleProxy(_WireframeProxy):
    Type = "AdvancedCircle"
    label = "Circle"
    reader = staticmethod(_read_circle)
    computer = staticmethod(_compute_circle)


def _prop(obj, ptype, name, doc_str):
    if not hasattr(obj, name):
        obj.addProperty(ptype, name, G, doc_str)


def _common(obj, types):
    _prop(obj, "App::PropertyEnumeration", "SubType", "Sous-type de construction")
    obj.SubType = types
    obj.SubType = types[0]
    for n in ("Point1", "Point2", "Point3"):
        _prop(obj, "App::PropertyVector", n, "Point de définition")
    _prop(obj, "App::PropertyLinkSub", "Line1", "Droite (arête) de référence 1")
    _prop(obj, "App::PropertyLinkSub", "Line2", "Droite (arête) de référence 2")
    _prop(obj, "App::PropertyLinkSub", "RefPlane", "Plan (face plane) de référence")
    _prop(obj, "App::PropertyInteger", "Solution", "Indice de solution (bitangent, tritangent, bissectrice)")
    _prop(obj, "App::PropertyFloat", "Angle", "Angle (degrés)")
    _prop(obj, "App::PropertyFloat", "Distance", "Distance de décalage (mm)")
    _prop(obj, "App::PropertyVector", "Normal", "Normale")
    obj.Normal = App.Vector(0, 0, 1)
    obj.Solution = 0


def make_plane_object(doc, name="AdvancedPlane"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _common(obj, PLANE_TYPES)
    _prop(obj, "App::PropertyFloat", "Size", "Côté du carré d'affichage (mm)")
    _prop(obj, "App::PropertyFloat", "EqA", "A de A·x + B·y + C·z = D")
    _prop(obj, "App::PropertyFloat", "EqB", "B de A·x + B·y + C·z = D")
    _prop(obj, "App::PropertyFloat", "EqC", "C de A·x + B·y + C·z = D")
    _prop(obj, "App::PropertyFloat", "EqD", "D de A·x + B·y + C·z = D (mm)")
    _prop(obj, "App::PropertyVectorList", "Points", "Points du plan moyen")
    _prop(obj, "App::PropertyLinkSub", "AxisLine", "Axe de rotation (droite ou arête)")
    _prop(obj, "App::PropertyLinkSub", "RefSurface", "Surface")
    _prop(obj, "App::PropertyLinkSub", "RefPoint", "Point de référence")
    _prop(obj, "App::PropertyLinkSub", "RefAxes", "Système d'axes (défaut : absolu)")
    _prop(obj, "App::PropertyBool", "ProjectAxis", "Projeter l'axe de rotation sur le plan de référence")
    _prop(obj, "App::PropertyBool", "ForbidNonCoplanar", "Interdire les droites non coplanaires")
    _prop(obj, "App::PropertyBool", "Reverse", "Inverser la direction")
    obj.Size = 100.0
    obj.EqA = obj.EqB = 0.0
    obj.EqC = 1.0
    obj.EqD = 20.0
    obj.Distance = 20.0
    obj.Angle = 0.0
    obj.ProjectAxis = obj.ForbidNonCoplanar = obj.Reverse = False
    obj.Points = []
    ensure_result_properties(obj)
    PlaneProxy(obj)
    doc.recompute()
    return obj


def make_line_object(doc, name="AdvancedLine"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _common(obj, LINE_TYPES)
    _prop(obj, "App::PropertyVector", "Direction", "Direction")
    _prop(obj, "App::PropertyFloat", "Length1", "Fin : extension après le point d'arrivée (mm)")
    _prop(obj, "App::PropertyFloat", "Length2", "Début : extension avant le point de départ (mm)")
    _prop(obj, "App::PropertyLinkSub", "StartUntil", "Début : jusqu'à (point, courbe ou surface)")
    _prop(obj, "App::PropertyLinkSub", "EndUntil", "Fin : jusqu'à (point, courbe ou surface)")
    _prop(obj, "App::PropertyEnumeration", "LengthType", "Type de longueur")
    obj.LengthType = LENGTH_TYPES
    obj.LengthType = LENGTH_TYPES[0]
    _prop(obj, "App::PropertyBool", "Symmetric", "Extension symétrique")
    _prop(obj, "App::PropertyBool", "Reverse", "Inverser la direction")
    _prop(obj, "App::PropertyLinkSub", "Support", "Support")
    _prop(obj, "App::PropertyBool", "OnSupport", "Géométrie sur support")
    _prop(obj, "App::PropertyLinkSub", "RefPoint", "Point de référence")
    _prop(obj, "App::PropertyLinkSub", "BisectorPoint", "Bissectrice : point de passage (défaut : intersection)")
    _prop(obj, "App::PropertyLinkSub", "RefSurface", "Surface")
    _prop(obj, "App::PropertyEnumeration", "TangentMode", "Options de tangence")
    obj.TangentMode = ["Mono-Tangente", "Bi-Tangente"]
    obj.TangentMode = "Mono-Tangente"
    obj.Direction = App.Vector(1, 0, 0)
    obj.Point2 = App.Vector(10, 0, 0)                      # 10 mm : une droite de 1 mm se réduit à ses extrémités à l'écran
    obj.Length1 = 0.0                                      # Point-Point : la droite va d'un point à l'autre, sans extension
    obj.Length2 = 0.0
    obj.Angle = 45.0
    obj.Symmetric = obj.Reverse = obj.OnSupport = False
    ensure_result_properties(obj)
    LineProxy(obj)
    doc.recompute()
    return obj


def make_circle_object(doc, name="AdvancedCircle"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _common(obj, CIRCLE_TYPES)
    _prop(obj, "App::PropertyLinkSub", "Line3", "Droite (arête) de référence 3")
    _prop(obj, "App::PropertyVector", "Center", "Centre")
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon (mm)")
    _prop(obj, "App::PropertyInteger", "Side", "2 Points - Rayon : côté du centre (+1 / -1)")
    _prop(obj, "App::PropertyFloat", "StartAngle", "Début : angle de début (degrés)")
    _prop(obj, "App::PropertyFloat", "EndAngle", "Fin : angle de fin (degrés)")
    _prop(obj, "App::PropertyEnumeration", "LimitMode", "Relimitations du cercle")
    obj.LimitMode = LIMIT_MODES
    obj.LimitMode = "Complet"
    _prop(obj, "App::PropertyLinkSub", "Support", "Support (plan)")
    _prop(obj, "App::PropertyLinkSub", "CenterElement", "Élément centre (point)")
    _prop(obj, "App::PropertyBool", "OnSupport", "Géométrie sur support")
    _prop(obj, "App::PropertyBool", "OnSupport3", "Géométrie sur support (3 Points)")
    _prop(obj, "App::PropertyBool", "AxisManual", "Calcul de l'axe : direction de l'axe imposée")
    _prop(obj, "App::PropertyBool", "ProjectPoint", "Projection du point sur l'axe / la droite")
    for k in (1, 2, 3):
        _prop(obj, "App::PropertyBool", "Trim%d" % k, "Découpe et assemblage de l'élément %d" % k)
    obj.Radius = 10.0
    obj.Side = 1
    obj.StartAngle = 0.0
    obj.EndAngle = 180.0
    obj.OnSupport = obj.OnSupport3 = obj.AxisManual = False
    obj.ProjectPoint = True
    obj.Trim1 = obj.Trim2 = obj.Trim3 = False
    ensure_result_properties(obj)
    CircleProxy(obj)
    doc.recompute()
    return obj
