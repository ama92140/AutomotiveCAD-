# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Surfaces simples du menu « Plus » de NX : Surface réglée (Ruled), Plan limité (Bounded Plane), Tube

  Surface réglée : surface engendrée par les droites qui joignent des points correspondants de deux courbes (alignement par
                   paramètre ou par longueur d'arc ; la seconde courbe est retournée si elle va à contresens).
  Plan limité    : face plane limitée par des courbes fermées planes (le contour extérieur, plus des trous éventuels).
  Tube           : conduite de diamètre extérieur (et intérieur) donnés le long d'un chemin, en solide ou en paroi seule.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _journal, _prop
from WireframeCurves import _proxy
from HybridOps import _shape, _shapes

RULED_ALIGNMENTS = ["Paramètre", "Longueur d'arc"]
TUBE_OUTPUTS = ["Solide", "Surface"]


def _wire(shape, name):
    if not shape.Edges:
        raise AsInputError("AS_INPUT_INVALID", "%s : une courbe est attendue." % name, location="BasicSurfaces", data={"field": name})
    if shape.ShapeType == "Wire":
        return shape
    return Part.Wire(shape.Edges) if len(shape.Edges) == 1 else Part.Wire(Part.__sortEdges__(shape.Edges))


def _ends(wire):
    a, b = wire.Vertexes[0].Point, wire.Vertexes[-1].Point
    first = wire.OrderedEdges[0]
    last = wire.OrderedEdges[-1]
    start = first.valueAt(first.FirstParameter if first.Orientation != "Reversed" or len(wire.Edges) == 1 else first.LastParameter)
    end = last.valueAt(last.LastParameter if last.Orientation != "Reversed" or len(wire.Edges) == 1 else last.FirstParameter)
    return start, end


# ---------------------------------------------------------------------------
# Ruled surface
# ---------------------------------------------------------------------------

def _read_ruled(obj):
    w1, w2 = _wire(_shape(obj, "Curve1"), "Curve1"), _wire(_shape(obj, "Curve2"), "Curve2")
    return {"w1": w1, "w2": w2, "by_length": str(obj.Alignment) == RULED_ALIGNMENTS[1]}


def _compute_ruled(spec, topdata):
    from SectionsSurface import _curve_from, _sample
    w1, w2 = spec["w1"], spec["w2"]
    s1, e1 = _ends(w1)
    s2, e2 = _ends(w2)
    reverse = (s1 - s2).Length + (e1 - e2).Length > (s1 - e2).Length + (e1 - s2).Length
    if spec["by_length"]:
        (p1, c1), (p2, c2) = _sample(w1, 120, True), _sample(w2, 120, True)
        if reverse:
            p2 = p2[::-1].copy()
        w1, w2 = _curve_from(p1, c1), _curve_from(p2, c2)
    elif reverse:
        w2 = Part.Wire([e.reversed() for e in reversed(w2.OrderedEdges)]) if len(w2.Edges) > 1 else Part.Wire([w2.Edges[0].reversed()])
    try:
        result = Part.makeLoft([w1, w2], False, True, False)
    except Part.OCCError as exc:
        raise AsInputError("AS_RESULT_INVALID", "Surface réglée : construction impossible (%s)." % exc, location="BasicSurfaces") from exc
    if result.isNull() or not result.Faces:
        raise AsInputError("AS_RESULT_INVALID", "Surface réglée : surface vide.", location="BasicSurfaces")
    _journal(topdata, result, "face")
    return result


RuledProxy = _proxy("AdvancedRuled", "Ruled", ("Face", "Shell", "Compound"), _read_ruled, _compute_ruled)


def make_ruled_object(doc, name="AdvancedRuled"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Curve1", "Première courbe")
    _prop(obj, "App::PropertyLinkSub", "Curve2", "Seconde courbe")
    _prop(obj, "App::PropertyEnumeration", "Alignment", "Alignement des courbes")
    obj.Alignment = RULED_ALIGNMENTS
    obj.Alignment = RULED_ALIGNMENTS[0]
    ensure_result_properties(obj)
    RuledProxy(obj)
    obj.Document.recompute()
    return obj


# ---------------------------------------------------------------------------
# Bounded plane
# ---------------------------------------------------------------------------

def _read_bounded(obj):
    shapes = _shapes(obj, "Boundary")
    edges = [e for s in shapes for e in s.Edges]
    if not edges:
        raise AsInputError("AS_INPUT_MISSING", "Plan limité : choisissez les courbes du contour.", location="BasicSurfaces",
                           data={"field": "Boundary"})
    return {"edges": edges}


def _compute_bounded(spec, topdata):
    wires = []
    for chain in Part.sortEdges(spec["edges"]):
        w = Part.Wire(chain)
        if not w.isClosed():
            raise AsInputError("AS_INPUT_INVALID", "Plan limité : les courbes doivent former des contours fermés.", location="BasicSurfaces",
                               data={"field": "Boundary"})
        wires.append(w)
    try:
        face = Part.makeFace(wires, "Part::FaceMakerBullseye")
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "Plan limité : les contours ne sont pas plans (%s)." % exc, location="BasicSurfaces",
                           data={"field": "Boundary"}) from exc
    if face.isNull() or not face.Faces or face.Area <= default_tolerance().resolution_length:
        raise AsInputError("AS_RESULT_INVALID", "Plan limité : surface vide.", location="BasicSurfaces")
    _journal(topdata, face, "face")
    return face


BoundedProxy = _proxy("AdvancedBoundedPlane", "BoundedPlane", ("Face", "Compound"), _read_bounded, _compute_bounded)


def make_bounded_plane_object(doc, name="AdvancedBoundedPlane"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Boundary", "Courbes fermées planes : contour extérieur et trous")
    ensure_result_properties(obj)
    BoundedProxy(obj)
    obj.Document.recompute()
    return obj


# ---------------------------------------------------------------------------
# Tube
# ---------------------------------------------------------------------------

def _read_tube(obj):
    path = _wire(_shape(obj, "Path"), "Path")
    outer, inner = float(obj.OuterDiameter), float(obj.InnerDiameter)
    tol = default_tolerance().resolution_length
    if outer <= tol:
        raise AsInputError("AS_INPUT_INVALID", "Tube : diamètre extérieur invalide.", location="BasicSurfaces", data={"field": "OuterDiameter"})
    if inner < 0.0 or inner >= outer:
        raise AsInputError("AS_INPUT_INVALID", "Tube : le diamètre intérieur doit être positif et inférieur au diamètre extérieur.",
                           location="BasicSurfaces", data={"field": "InnerDiameter"})
    return {"path": path, "outer": outer, "inner": inner, "output": str(obj.Output)}


def _pipe(path, radius, solid):
    start, _end = _ends(path)
    first = path.OrderedEdges[0]
    t = first.tangentAt(first.FirstParameter if first.Orientation != "Reversed" or len(path.Edges) == 1 else first.LastParameter)
    if first.Orientation == "Reversed" and len(path.Edges) > 1:
        t = t * -1.0
    profile = Part.Wire([Part.makeCircle(radius, start, t)])
    return path.makePipeShell([profile], solid, True, 0)


def _compute_tube(spec, topdata):
    solid = spec["output"] == TUBE_OUTPUTS[0]
    try:
        result = _pipe(spec["path"], 0.5 * spec["outer"], solid)
        if solid and spec["inner"] > 0.0:
            result = result.cut(_pipe(spec["path"], 0.5 * spec["inner"], True))
    except Part.OCCError as exc:
        raise AsInputError("AS_RESULT_INVALID", "Tube : construction impossible (%s)." % exc, location="BasicSurfaces") from exc
    if result.isNull() or not result.Faces:
        raise AsInputError("AS_RESULT_INVALID", "Tube : résultat vide.", location="BasicSurfaces")
    _journal(topdata, result, "face")
    return result


TubeProxy = _proxy("AdvancedTube", "Tube", ("Solid", "Shell", "Compound", "Face"), _read_tube, _compute_tube)


def make_tube_object(doc, name="AdvancedTube"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Path", "Chemin du tube")
    _prop(obj, "App::PropertyFloat", "OuterDiameter", "Diamètre extérieur (mm)")
    _prop(obj, "App::PropertyFloat", "InnerDiameter", "Diamètre intérieur (mm, 0 = plein)")
    _prop(obj, "App::PropertyEnumeration", "Output", "Résultat")
    obj.Output = TUBE_OUTPUTS
    obj.Output = TUBE_OUTPUTS[0]
    obj.OuterDiameter, obj.InnerDiameter = 10.0, 0.0
    ensure_result_properties(obj)
    TubeProxy(obj)
    obj.Document.recompute()
    return obj
