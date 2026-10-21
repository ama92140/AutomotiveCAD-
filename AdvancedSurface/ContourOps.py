# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Contour (CATIA « Contour », ``CATGSMContourOperator`` : ``SetListOfWires``, ``SetExtrapolOption``)

Assemble en un contour continu les courbes choisies, portées par une surface. Deux extrémités plus proches que la distance
d'extrapolation sont raccordées (segment de comblement) ; au-delà, les courbes forment des chaînes séparées et le calcul
est refusé avec un message typé. Les courbes éloignées de la surface sont signalées.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from WireframeFeatures import _journal, _prop
from WireframeCurves import _proxy
from HybridOps import _shape

_FLOOR = 1e-7                                    # mm : below this, two ends are the same point


def _read(obj):
    face = _shape(obj, "Surface")
    if not face.Faces:
        raise AsInputError("AS_INPUT_INVALID", "Contour : une surface est attendue.", location="Contour", data={"field": "Surface"})
    curves = list(obj.Curves or [])
    if not curves:
        raise AsInputError("AS_INPUT_MISSING", "Contour : au moins une courbe.", location="Contour", data={"field": "Curves"})
    edges = []
    for c in curves:
        edges.extend(c.Shape.Edges)
    if not edges:
        raise AsInputError("AS_INPUT_INVALID", "Contour : les courbes choisies n'ont aucune arête.", location="Contour",
                           data={"field": "Curves"})
    dist = float(obj.ExtrapolDistance)
    if dist < 0.0:
        raise AsInputError("AS_INPUT_INVALID", "Distance d'extrapolation négative.", location="Contour",
                           data={"field": "ExtrapolDistance"})
    return {"face": face.Faces[0], "edges": edges, "dist": dist}


def _bridged(edges, dist):
    """Edges in chain order, with a straight filler between consecutive edges whose ends do not coincide."""
    out = []
    for i, e in enumerate(edges):
        out.append(e)
        nxt = edges[i + 1] if i + 1 < len(edges) else (edges[0] if len(edges) > 2 else None)    # a loop is also closed
        if nxt is None:
            break
        ends = [e.valueAt(e.FirstParameter), e.valueAt(e.LastParameter)]
        starts = [nxt.valueAt(nxt.FirstParameter), nxt.valueAt(nxt.LastParameter)]
        gap, pa, pb = min(((p.distanceToPoint(q), p, q) for p in ends for q in starts), key=lambda t: t[0])
        if _FLOOR < gap <= max(dist, _FLOOR):
            out.append(Part.LineSegment(pa, pb).toShape())
    return out


def _compute(spec, topdata):
    face, dist = spec["face"], spec["dist"]
    chains = Part.sortEdges(spec["edges"], max(dist, _FLOOR))
    if len(chains) > 1:
        raise AsInputError("AS_INPUT_INVALID", "Contour : les courbes forment %d chaînes séparées (distance d'extrapolation %g mm)."
                           % (len(chains), dist), location="Contour", data={"field": "Curves", "chains": len(chains)})
    edges = _bridged(list(chains[0]), dist)                       # the chain is already in order ; fillers close the small gaps
    if len(edges) == 1:
        shape = edges[0]
    else:
        try:
            shape = Part.Wire(edges)
        except Part.OCCError:
            shape = Part.Wire(Part.__sortEdges__(edges))
    far = [e for e in spec["edges"] if face.distToShape(e)[0] > max(dist, 1e-3)]
    if far:
        topdata.diagnostics.warning("AS_CONTOUR_OFF_SURFACE", location="Contour", data={"edges": len(far)},
                                    message_fr="Contour : %d courbe(s) ne reposent pas sur la surface." % len(far))
    topdata.diagnostics.info("AS_CONTOUR_BUILT", location="Contour", data={"edges": len(edges), "closed": bool(shape.isClosed())},
                             message_fr="Contour %s de %d arête(s)." % ("fermé" if shape.isClosed() else "ouvert", len(edges)))
    _journal(topdata, shape, "edge")
    return shape


ContourProxy = _proxy("AdvancedContour", "Contour", ("Edge", "Wire"), _read, _compute)


def make_contour_object(doc, name="AdvancedContour"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Surface", "Surface support")
    _prop(obj, "App::PropertyLinkList", "Curves", "Courbes du contour")
    _prop(obj, "App::PropertyFloat", "ExtrapolDistance", "Distance d'extrapolation (mm)")
    obj.Curves = []
    obj.ExtrapolDistance = 0.003
    ensure_result_properties(obj)
    ContourProxy(obj)
    obj.Document.recompute()
    return obj
