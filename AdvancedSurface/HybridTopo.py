# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Opérations hybrides (P2, suite) : Extrapolate, Untrim, Disassemble, Invert, Near

  Extrapolate : prolonge une courbe (G1 droite, G2 arc osculateur) ou une arête de face (bande réglée
                tangente à la face, continuité G1)
  Untrim      : rend à une face sa surface support non découpée (bornes naturelles)
  Disassemble : éclate un élément en ses cellules (faces ou arêtes)
  Invert      : inverse l'orientation (sens de courbe, normale de face)
  Near        : sélectionne l'élément d'un groupe le plus proche d'un point ou d'un élément
"""

import math

import FreeCAD as App
import Part
import numpy as np

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _ANY, _shape, _shapes, _fc, _join_curves

_SAMPLES = 65


# ---------------------------------------------------------------------------
# Extrapolate
# ---------------------------------------------------------------------------

def _curve_end(edge, at_end):
    """(point, outward travel tangent, curvature vector) at one end of an edge."""
    u = edge.LastParameter if at_end else edge.FirstParameter
    p, t = _v(edge.valueAt(u)), _v(edge.tangentAt(u))
    t = t if at_end else -t
    try:
        k = _v(edge.normalAt(u)) * edge.curvatureAt(u)
    except Exception:
        k = np.zeros(3)
    return p, t, k


def extend_curve(p, t, k, length, continuity, tol=None):
    """Extension of a curve leaving ``p`` along unit tangent ``t`` over ``length``.

    G1: straight segment. G2: osculating circle arc (same curvature at the junction)."""
    tol = tol or default_tolerance()
    t = t / np.linalg.norm(t)
    kappa = float(np.linalg.norm(k))
    if continuity == "G2" and kappa > 1e-9:
        n = k / kappa
        radius = 1.0 / kappa
        theta = length / radius
        if theta >= 2 * math.pi - 1e-6:
            raise AsInputError("AS_INPUT_INVALID",
                               "Extrapolate G2 : l'arc dépasse un tour (rayon osculateur %.4g mm)." % radius,
                               location="Hybrid", data={"radius": radius})
        centre = p + radius * n

        def at(phi):
            return centre + radius * (-n * math.cos(phi) + t * math.sin(phi))
        return ("arc", p, at(theta / 2.0), at(theta))
    return ("line", p, p + length * t)


def _read_extrapolate(obj):
    length = float(obj.Length)
    if length <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Longueur d'extrapolation invalide.", location="Hybrid", data={"field": "Length"})
    continuity = str(obj.Continuity)
    edge = _shape(obj, "Line1")
    if edge.ShapeType != "Edge":
        raise AsInputError("AS_INPUT_INVALID", "Extrapolate : une arête est attendue.", location="Hybrid", data={"field": "Line1"})
    spec = {"edge": edge, "length": length, "continuity": continuity, "at_end": bool(obj.AtEnd),
            "assemble": bool(obj.Assemble), "face": None}
    target = obj.Line1[0]
    faces = target.Shape.ancestorsOfType(edge, Part.Face)
    if faces:
        if len(faces) > 1:
            raise AsInputError("AS_ELEMENT_AMBIGUOUS", "Extrapolate : l'arête borde %d faces." % len(faces),
                               location="Hybrid", data={"field": "Line1", "faces": len(faces)})
        if continuity == "G2":
            raise AsInputError("AS_CONTINUITY_DOWNGRADED",
                               "Extrapolate de surface : seule la continuité G1 est disponible.", location="Hybrid",
                               data={"requested": "G2"})
        spec["face"] = faces[0]
    return spec


def _outward(face, edge, u):
    """Unit vector tangent to the face, normal to the edge and pointing away from the face."""
    p, t = edge.valueAt(u), edge.tangentAt(u)
    uu, vv = face.Surface.parameter(p)
    n = face.normalAt(uu, vv)
    o = n.cross(t)
    o.normalize()
    probe = p - o * (default_tolerance().resolution_length * 5.0)
    inside = face.isInside(probe, default_tolerance().resolution_length, True)
    return o if inside else o * -1.0


def _compute_extrapolate(spec, topdata):
    edge = spec["edge"]
    if spec["face"] is None:
        p, t, k = _curve_end(edge, spec["at_end"])
        piece = extend_curve(p, t, k, spec["length"], spec["continuity"])
        ext = Part.LineSegment(_fc(piece[1]), _fc(piece[2])).toShape() if piece[0] == "line" else \
            Part.Arc(_fc(piece[1]), _fc(piece[2]), _fc(piece[3])).toShape()
        result = ext
        if spec["assemble"]:
            result = _join_curves([edge, ext], default_tolerance().resolution_length, None)[0]
        _journal(topdata, result, "edge")
        return result
    face = spec["face"]
    us = np.linspace(edge.FirstParameter, edge.LastParameter, _SAMPLES)
    base, far = [], []
    for u in us:
        p = edge.valueAt(float(u))
        base.append(p)
        far.append(p + _outward(face, edge, float(u)) * spec["length"])
    c0, c1 = Part.BSplineCurve(), Part.BSplineCurve()
    c0.interpolate(base)
    c1.interpolate(far)
    strip = Part.makeRuledSurface(c0.toShape(), c1.toShape())
    _journal(topdata, strip, "face")
    return strip


# ---------------------------------------------------------------------------
# Untrim
# ---------------------------------------------------------------------------

def _read_untrim(obj):
    face = _shape(obj, "Line1")
    if not face.Faces:
        raise AsInputError("AS_INPUT_INVALID", "Untrim : une face est attendue.", location="Hybrid", data={"field": "Line1"})
    return {"face": face.Faces[0]}


def _compute_untrim(spec, topdata):
    face = spec["face"]
    u0, u1, v0, v1 = face.Surface.bounds()
    if not all(math.isfinite(x) and abs(x) < 1e12 for x in (u0, u1, v0, v1)):
        topdata.diagnostics.warning("AS_UNSUPPORTED_SUPPORT", location="Hybrid",
                                    message_fr="Untrim : surface non bornée, bornes de la face conservées.")
        u0, u1, v0, v1 = face.ParameterRange
    result = face.Surface.toShape(u0, u1, v0, v1)
    _journal(topdata, result, "face")
    return result


# ---------------------------------------------------------------------------
# Disassemble / Invert / Near
# ---------------------------------------------------------------------------

def _read_disassemble(obj):
    return {"shapes": _shapes(obj, "Elements")}


def _compute_disassemble(spec, topdata):
    cells = []
    for s in spec["shapes"]:
        cells.extend(s.Faces if s.Faces else s.Edges if s.Edges else s.Vertexes)
    if not cells:
        raise AsInputError("AS_INPUT_INVALID", "Disassemble : aucun élément à éclater.", location="Hybrid")
    result = cells[0] if len(cells) == 1 else Part.Compound(cells)
    _journal(topdata, result, "face" if result.Faces else "edge")
    return result


def _read_invert(obj):
    return {"shape": _shape(obj, "Line1")}


def _compute_invert(spec, topdata):
    result = spec["shape"].copy()
    result.reverse()
    _journal(topdata, result, "face" if result.Faces else "edge")
    return result


def _read_near(obj):
    group = _shape(obj, "Line1")
    ref = Part.Vertex(_fc(_v(obj.Point1))) if _is_point_ref(obj) else _shape(obj, "Line2")
    return {"group": group, "ref": ref}


def _is_point_ref(obj):
    from WireframeFeatures import _is_unset
    return _is_unset(getattr(obj, "Line2", None))


def _compute_near(spec, topdata):
    group = spec["group"]
    cells = group.SubShapes if group.ShapeType == "Compound" and group.SubShapes else None
    if cells is None:
        cells = group.Faces if group.Faces else group.Edges
    if not cells:
        raise AsInputError("AS_INPUT_INVALID", "Near : le groupe est vide.", location="Hybrid", data={"field": "Line1"})
    best = min(cells, key=lambda c: c.distToShape(spec["ref"])[0])
    _journal(topdata, best, "face" if best.Faces else "edge")
    return best


# ---------------------------------------------------------------------------
# Proxies / factories
# ---------------------------------------------------------------------------

ExtrapolateProxy = _proxy("AdvancedExtrapolate", "Extrapolate", _ANY, _read_extrapolate, _compute_extrapolate)
UntrimProxy = _proxy("AdvancedUntrim", "Untrim", _ANY, _read_untrim, _compute_untrim)
DisassembleProxy = _proxy("AdvancedDisassemble", "Disassemble", _ANY, _read_disassemble, _compute_disassemble)
InvertProxy = _proxy("AdvancedInvert", "Invert", _ANY, _read_invert, _compute_invert)
NearProxy = _proxy("AdvancedNear", "Near", _ANY, _read_near, _compute_near)


def _finish(obj, proxy_cls, doc):
    ensure_result_properties(obj)
    proxy_cls(obj)
    doc.recompute()
    return obj


def _link(doc, name, links):
    obj = doc.addObject("Part::FeaturePython", name)
    for n in links:
        _prop(obj, "App::PropertyLinkSub", n, "Élément de référence")
    return obj


def make_extrapolate_object(doc, name="AdvancedExtrapolate"):
    if doc is None:
        return None
    obj = _link(doc, name, ("Line1",))
    _prop(obj, "App::PropertyFloat", "Length", "Longueur d'extrapolation (mm)")
    _prop(obj, "App::PropertyEnumeration", "Continuity", "Continuité")
    obj.Continuity = ["G1", "G2"]
    obj.Continuity = "G1"
    _prop(obj, "App::PropertyBool", "AtEnd", "Courbe : prolonger la fin (sinon le début)")
    _prop(obj, "App::PropertyBool", "Assemble", "Courbe : assembler avec la courbe d'origine")
    obj.Length, obj.AtEnd, obj.Assemble = 5.0, True, False
    return _finish(obj, ExtrapolateProxy, doc)


def make_untrim_object(doc, name="AdvancedUntrim"):
    if doc is None:
        return None
    return _finish(_link(doc, name, ("Line1",)), UntrimProxy, doc)


def make_disassemble_object(doc, name="AdvancedDisassemble"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Éléments à éclater")
    return _finish(obj, DisassembleProxy, doc)


def make_invert_object(doc, name="AdvancedInvert"):
    if doc is None:
        return None
    return _finish(_link(doc, name, ("Line1",)), InvertProxy, doc)


def make_near_object(doc, name="AdvancedNear"):
    if doc is None:
        return None
    obj = _link(doc, name, ("Line1", "Line2"))
    _prop(obj, "App::PropertyVector", "Point1", "Point de référence (si aucun élément de référence)")
    return _finish(obj, NearProxy, doc)
