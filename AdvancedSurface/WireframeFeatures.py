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
  Plane  : 3 points | Point et normale | Équation | 2 droites | Point et droite | Décalage | Angle | Moyen
  Line   : Point-Point | Point-Direction | Angle | Bissectrice | Normale à un plan
  Circle : Centre-Rayon | Centre-Point | 3 points | 2 points-Rayon | Centre-Axe | Bitangent-Rayon | Tritangent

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

PLANE_TYPES = ["3 points", "Point et normale", "Équation", "2 droites", "Point et droite",
               "Décalage", "Angle", "Moyen"]
LINE_TYPES = ["Point-Point", "Point-Direction", "Angle", "Bissectrice", "Normale à un plan"]
CIRCLE_TYPES = ["Centre-Rayon", "Centre-Point", "3 points", "2 points-Rayon", "Centre-Axe",
                "Bitangent-Rayon", "Tritangent"]

# Références (LinkSub) obligatoires par sous-type.
_REQUIRED_LINKS = {
    "Plane": {"2 droites": ("Line1", "Line2"), "Point et droite": ("Line1",),
              "Décalage": ("RefPlane",), "Angle": ("RefPlane", "Line1")},
    "Line": {"Angle": ("Line1",), "Bissectrice": ("Line1", "Line2"), "Normale à un plan": ("RefPlane",)},
    "Circle": {"Centre-Axe": ("Line1",), "Bitangent-Rayon": ("Line1", "Line2"),
               "Tritangent": ("Line1", "Line2", "Line3")},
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

def _read_plane(obj):
    sub = getattr(obj, "SubType", PLANE_TYPES[0])
    _check_links("Plane", sub, obj)
    P = [_v(getattr(obj, n)) for n in ("Point1", "Point2", "Point3")]
    spec = {"sub": sub, "size": max(float(getattr(obj, "Size", 100.0)), default_tolerance().resolution_length)}
    if sub == "3 points":
        spec["plane"] = C.plane_from_3_points(*P)
    elif sub == "Point et normale":
        spec["plane"] = C.plane_from_point_normal(P[0], _v(obj.Normal))
    elif sub == "Équation":
        eq = list(getattr(obj, "Equation", [0, 0, 1, 0])) + [0.0] * 4
        spec["plane"] = C.plane_from_equation(*eq[:4])
    elif sub == "2 droites":
        spec["plane"] = C.plane_from_2_lines(_line_from_ref(obj.Line1, "Line1"), _line_from_ref(obj.Line2, "Line2"))
    elif sub == "Point et droite":
        spec["plane"] = C.plane_from_point_line(P[0], _line_from_ref(obj.Line1, "Line1"))
    elif sub == "Décalage":
        spec["plane"] = C.plane_offset(_plane_from_ref(obj.RefPlane, "RefPlane"), float(obj.Distance))
    elif sub == "Angle":
        spec["plane"] = C.plane_angle(_plane_from_ref(obj.RefPlane, "RefPlane"),
                                      _line_from_ref(obj.Line1, "Line1"), float(obj.Angle))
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

def _read_line(obj):
    sub = getattr(obj, "SubType", LINE_TYPES[0])
    _check_links("Line", sub, obj)
    p1, p2 = _v(obj.Point1), _v(obj.Point2)
    if sub == "Point-Point":
        line = C.line_point_point(p1, p2)
        t0, t1 = 0.0, float(np.linalg.norm(p2 - p1))
        if not getattr(obj, "UseExtents", False):
            return {"line": line, "t0": t0, "t1": t1}
    elif sub == "Point-Direction":
        line = C.line_point_direction(p1, _v(obj.Direction))
    elif sub == "Angle":
        line = C.line_angle(_line_from_ref(obj.Line1, "Line1"), p1, float(obj.Angle))
    elif sub == "Bissectrice":
        line = C.line_bisecting(_line_from_ref(obj.Line1, "Line1"), _line_from_ref(obj.Line2, "Line2"),
                                int(obj.Solution))
    elif sub == "Normale à un plan":
        line = C.line_normal_to_plane(_plane_from_ref(obj.RefPlane, "RefPlane"), p1)
    else:
        raise AsInputError("AS_INPUT_INVALID", "Sous-type de droite inconnu : %s" % sub, location="Wireframe")
    start, end = -float(obj.Length2), float(obj.Length1)
    if end - start <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Longueur du segment nulle (Length1 + Length2).",
                           location="Wireframe", data={"field": "Length1"})
    return {"line": line, "t0": start, "t1": end}


def _compute_line(spec, topdata):
    ln = spec["line"]
    shape = Part.LineSegment(_fc(ln.point_at(spec["t0"])), _fc(ln.point_at(spec["t1"]))).toShape()
    _journal(topdata, shape, "edge")
    return shape


# ---------------------------------------------------------------------------
# Circle
# ---------------------------------------------------------------------------

def _read_circle(obj):
    sub = getattr(obj, "SubType", CIRCLE_TYPES[0])
    _check_links("Circle", sub, obj)
    p1, p2, p3 = _v(obj.Point1), _v(obj.Point2), _v(obj.Point3)
    if sub == "Centre-Rayon":
        circ = C.circle_center_radius(_v(obj.Center), _v(obj.Normal), float(obj.Radius))
    elif sub == "Centre-Point":
        circ = C.circle_center_point(_v(obj.Center), p1, _v(obj.Normal))
    elif sub == "3 points":
        circ = C.circle_3_points(p1, p2, p3)
    elif sub == "2 points-Rayon":
        circ = C.circle_2_points_radius(p1, p2, float(obj.Radius), _v(obj.Normal), int(obj.Side))
    elif sub == "Centre-Axe":
        circ = C.circle_center_axis(p1, _line_from_ref(obj.Line1, "Line1"))
    elif sub == "Bitangent-Rayon":
        circ = _pick(C.circle_bitangent_lines_radius(_line_from_ref(obj.Line1, "Line1"),
                                                     _line_from_ref(obj.Line2, "Line2"), float(obj.Radius)),
                     int(obj.Solution), "le cercle bitangent")
    elif sub == "Tritangent":
        circ = _pick(C.circle_tritangent(_line_from_ref(obj.Line1, "Line1"), _line_from_ref(obj.Line2, "Line2"),
                                         _line_from_ref(obj.Line3, "Line3")), int(obj.Solution),
                     "le cercle tritangent")
    else:
        raise AsInputError("AS_INPUT_INVALID", "Sous-type de cercle inconnu : %s" % sub, location="Wireframe")
    return {"circle": circ, "a0": float(obj.StartAngle), "a1": float(obj.EndAngle)}


def _compute_circle(spec, topdata):
    c = spec["circle"]
    a0, a1 = spec["a0"], spec["a1"]
    if abs(a1 - a0) >= 360.0 - 1e-9 or a1 == a0:
        shape = Part.Circle(_fc(c.center), _fc(c.normal), c.radius).toShape()
    else:
        if a1 < a0:
            a1 += 360.0
        am = math.radians((a0 + a1) / 2.0)
        shape = Part.Arc(_fc(c.point_at(math.radians(a0))), _fc(c.point_at(am)),
                         _fc(c.point_at(math.radians(a1)))).toShape()
    if shape.isNull():
        raise AsInternalError("GSMMODELINTERNAL_ERR_2800", "Cercle : forme nulle.", location="Wireframe")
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
    _prop(obj, "App::PropertyFloatList", "Equation", "a, b, c, d de a·x + b·y + c·z + d = 0")
    _prop(obj, "App::PropertyVectorList", "Points", "Points du plan moyen")
    obj.Size = 100.0
    obj.Equation = [0.0, 0.0, 1.0, 0.0]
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
    _prop(obj, "App::PropertyFloat", "Length1", "Longueur côté + (mm)")
    _prop(obj, "App::PropertyFloat", "Length2", "Longueur côté - (mm)")
    _prop(obj, "App::PropertyBool", "UseExtents", "Point-Point : utiliser Length1/Length2 au lieu des deux points")
    obj.Direction = App.Vector(1, 0, 0)
    obj.Point2 = App.Vector(10, 0, 0)                      # 10 mm : une droite de 1 mm se réduit à ses extrémités à l'écran
    obj.Length1 = 10.0
    obj.Length2 = 0.0
    obj.UseExtents = False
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
    _prop(obj, "App::PropertyInteger", "Side", "2 points-Rayon : côté du centre (+1 / -1)")
    _prop(obj, "App::PropertyFloat", "StartAngle", "Angle de début (degrés)")
    _prop(obj, "App::PropertyFloat", "EndAngle", "Angle de fin (degrés) ; égal au début = cercle complet")
    obj.Radius = 10.0
    obj.Side = 1
    obj.StartAngle = 0.0
    obj.EndAngle = 360.0
    ensure_result_properties(obj)
    CircleProxy(obj)
    doc.recompute()
    return obj
