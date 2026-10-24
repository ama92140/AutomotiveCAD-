# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Chanfreins (Rhino « ChanfreinSurf », « ChanfreinBord »)

Comparaison avec l'existant : les congés d'AdvancedSurface (RibbonFillet) font le profil circulaire de la bille roulante, avec support
découpé et assemblé ; Rhino y ajoute le profil biseauté à deux distances. Cette commande réutilise la découpe et l'assemblage des
supports déjà écrits pour les congés et remplace seulement la section : un segment entre les deux points de contact.

  * Chanfrein de surfaces : deux faces qui se coupent ; le long de leur intersection, le point de contact sur chaque face est à la
    distance (de corde) choisie de l'intersection, dans la direction perpendiculaire à l'intersection et du côté de l'autre face
    (côté choisi par les normales signées, comme pour le congé). Les contacts sont reliés par une surface réglée.
  * Chanfrein d'arêtes : arêtes d'un volume, une ou deux distances (OpenCASCADE), avec propagation par tangence.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from RibbonFillet import _FaceSurface, _face, _on_face, _trimmed_assembly
from WireframeFeatures import _is_unset, _journal, _prop
from WireframeCurves import _proxy


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _vec(p):
    return np.array([p.x, p.y, p.z], float)


# ---------------------------------------------------------------------------
# Face chamfer
# ---------------------------------------------------------------------------

def _intersection_stations(f1, f2, count):
    """(points (n, 3), tangents (n, 3), closed) along the longest intersection curve of the two faces."""
    inter = f1.face.section(f2.face)
    edges = list(inter.Edges)
    if not edges:                                                         # faces meeting along a common boundary edge have no section
        tol = default_tolerance().resolution_length
        for e in f1.face.Edges:
            samples = [Part.Vertex(e.valueAt(e.FirstParameter + t * (e.LastParameter - e.FirstParameter))) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
            if all(v.distToShape(f2.face)[0] < 10 * tol for v in samples):
                edges.append(e)
    if not edges:
        raise AsInputError("AS_NO_INTERSECTION", "Chanfrein : les deux faces ne se coupent pas (prolongez-les ou rapprochez-les).",
                           location="Chamfer", data={"field": "Face2"})
    wires = []
    for group in Part.sortEdges(edges):
        wires.append(Part.Wire(group))
    wire = max(wires, key=lambda w: w.Length)
    pts = np.array([_vec(p) for p in wire.discretize(Number=count)])
    closed = wire.isClosed()
    tangents = np.gradient(pts, axis=0)
    if closed:
        tangents[0] = tangents[-1] = pts[1] - pts[-2]
    norm = np.linalg.norm(tangents, axis=1)
    norm[norm < 1e-12] = 1.0
    return pts, tangents / norm[:, None], closed


def _contact(face, origin, towards, distance, tol):
    """Point of ``face`` at chord distance ``distance`` from ``origin`` along the tangent direction ``towards``."""
    q = origin + distance * towards
    for _ in range(4):
        q = _vec(_on_face(face.face, _fc(q)))
        r = q - origin
        length = np.linalg.norm(r)
        if length < tol:
            raise AsInputError("AS_RESULT_INVALID", "Chanfrein : distance trop petite.", location="Chamfer")
        q = origin + r * (distance / length)
    q = _vec(_on_face(face.face, _fc(q)))
    if abs(np.linalg.norm(q - origin) - distance) > max(0.02 * distance, tol):
        raise AsInputError("AS_RESULT_INVALID", "Chanfrein : la distance %.4g mm sort de la face (réduisez-la)." % distance,
                           location="Chamfer", data={"distance": distance})
    return q


def _read_face_chamfer(obj):
    d1, d2 = float(obj.Distance1), float(obj.Distance2)
    tol = default_tolerance().resolution_length
    for name, value in (("Distance1", d1), ("Distance2", d2)):
        if value <= tol:
            raise AsInputError("AS_INPUT_INVALID", "Distance de chanfrein invalide (%g)." % value, location="Chamfer", data={"field": name})
    count = int(obj.Sections)
    if count < 3:
        raise AsInputError("AS_INPUT_INVALID", "Au moins 3 sections sont nécessaires.", location="Chamfer", data={"field": "Sections"})
    return {"f1": _FaceSurface(_face(obj, "Face1")), "f2": _FaceSurface(_face(obj, "Face2")), "d1": d1, "d2": d2, "count": count,
            "sign1": -1.0 if bool(obj.Flip1) else 1.0, "sign2": -1.0 if bool(obj.Flip2) else 1.0,
            "trim1": bool(obj.TrimSupport1), "trim2": bool(obj.TrimSupport2), "assemble": bool(obj.Assemble)}


def chamfer_contacts(spec):
    """Contact points on both faces along the intersection: (list of first contacts, list of second contacts, closed)."""
    f1, f2, tol = spec["f1"], spec["f2"], default_tolerance().resolution_length
    pts, tans, closed = _intersection_stations(f1, f2, spec["count"])
    first, second = [], []
    for p, t in zip(pts, tans):
        n1 = spec["sign1"] * f1.normal(*f1.closest_uv(p))
        n2 = spec["sign2"] * f2.normal(*f2.closest_uv(p))
        w1, w2 = np.cross(f1.normal(*f1.closest_uv(p)), t), np.cross(f2.normal(*f2.closest_uv(p)), t)
        w1 = w1 if float(w1 @ n2) >= 0.0 else -w1
        w2 = w2 if float(w2 @ n1) >= 0.0 else -w2
        for w, name in ((w1, "Face1"), (w2, "Face2")):
            if np.linalg.norm(w) < 1e-6:
                raise AsInputError("AS_INPUT_INVALID", "Chanfrein : les faces sont tangentes le long de leur intersection.", location="Chamfer",
                                   data={"field": name})
        if abs(float(w1 @ n2)) < 1e-6 or abs(float(w2 @ n1)) < 1e-6:
            raise AsInputError("AS_INPUT_INVALID", "Chanfrein : les faces sont tangentes le long de leur intersection.", location="Chamfer")
        w1, w2 = w1 / np.linalg.norm(w1), w2 / np.linalg.norm(w2)
        first.append(_contact(f1, p, w1, spec["d1"], tol))
        second.append(_contact(f2, p, w2, spec["d2"], tol))
    return first, second, closed


def _curve_through(points, closed):
    pts = [_fc(p) for p in points]
    curve = Part.BSplineCurve()
    if closed and (pts[0] - pts[-1]).Length < 1e-6:
        curve.interpolate(pts[:-1], PeriodicFlag=True)
    else:
        curve.interpolate(pts)
    return curve.toShape()


def _compute_face_chamfer(spec, topdata):
    first, second, closed = chamfer_contacts(spec)
    e1, e2 = _curve_through(first, closed), _curve_through(second, closed)
    ribbon = Part.makeRuledSurface(e1, e2)
    if ribbon.isNull() or not ribbon.Faces:
        raise AsInputError("AS_RESULT_INVALID", "Chanfrein : surface vide.", location="Chamfer")
    result = ribbon
    secs = [(a, 0.5 * (a + b), b, a) for a, b in zip(first, second)]
    if spec["trim1"] or spec["trim2"]:
        try:
            trimmed = _trimmed_assembly(spec, ribbon, secs, topdata)
            if trimmed is None or trimmed.isNull() or not trimmed.Faces:
                raise AsInputError("AS_RESULT_INVALID", "assemblage vide", location="Chamfer")
            result = trimmed
        except Exception as exc:                                       # the ribbon alone is still a valid chamfer
            topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Chamfer",
                                        message_fr="Chanfrein : découpe des supports impossible (%s) : surface de chanfrein seule." % exc)
    width = float(np.mean([np.linalg.norm(a - b) for a, b in zip(first, second)]))
    topdata.diagnostics.info("AS_RIBBON_BUILT", location="Chamfer", data={"points": len(first), "closed": closed, "width": width},
                             message_fr="Chanfrein : %d sections, distances %.4g / %.4g mm, largeur moyenne %.4g mm."
                                        % (len(first), spec["d1"], spec["d2"], width))
    _journal(topdata, result, "face")
    return result


# ---------------------------------------------------------------------------
# Edge chamfer
# ---------------------------------------------------------------------------

def _read_edge_chamfer(obj):
    if _is_unset(obj.Line1):
        raise AsInputError("AS_INPUT_MISSING", "Line1 non défini.", location="Chamfer", data={"field": "Line1"})
    solid = obj.Line1[0].Shape
    if not solid.Solids:
        raise AsInputError("AS_INPUT_INVALID", "Chanfrein d'arêtes : un volume est attendu.", location="Chamfer", data={"field": "Line1"})
    ref = obj.Line1
    names = [s for s in (ref[1] if isinstance(ref[1], (list, tuple)) else [ref[1]]) if s]
    edges = [solid.getElement(n) for n in names if n.startswith("Edge")] if names else list(solid.Edges)
    if not edges:
        raise AsInputError("AS_INPUT_MISSING", "Aucune arête à chanfreiner.", location="Chamfer", data={"field": "Line1"})
    d1 = float(obj.Distance1)
    d2 = float(obj.Distance2) if float(obj.Distance2) > 0.0 else d1
    for name, value in (("Distance1", d1), ("Distance2", d2)):
        if value <= default_tolerance().resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "Distance de chanfrein invalide (%g)." % value, location="Chamfer", data={"field": name})
    if str(obj.SelectionMode) == "Tangence" and names:
        from WireframeOps import propagate_edges
        picked, seen = [], []
        for e in edges:
            for p in propagate_edges(e, list(solid.Edges), 0.5):
                if not any(p.isSame(q) for q in seen):
                    seen.append(p)
                    picked.append(p)
        edges = picked
    return {"solid": solid, "edges": edges, "d1": d1, "d2": d2}


def _compute_edge_chamfer(spec, topdata):
    try:
        result = spec["solid"].makeChamfer(spec["d1"], spec["edges"]) if abs(spec["d1"] - spec["d2"]) < 1e-12 else \
            spec["solid"].makeChamfer(spec["d1"], spec["d2"], spec["edges"])
    except Part.OCCError as exc:
        raise AsInputError("AS_RESULT_INVALID", "Chanfrein impossible (%s) : distance trop grande pour la géométrie ?" % exc, location="Chamfer",
                           data={"distance": spec["d1"]}) from exc
    if not result.isValid() or not result.Solids or result.Volume <= 0.0:
        raise AsInputError("AS_RESULT_INVALID", "Chanfrein d'arêtes : résultat invalide (distance %.4g mm trop grande ?)." % spec["d1"],
                           location="Chamfer", data={"distance": spec["d1"]})
    topdata.diagnostics.info("AS_RIBBON_BUILT", location="Chamfer", data={"edges": len(spec["edges"])},
                             message_fr="Chanfrein : %d arête(s), distances %.4g / %.4g mm." % (len(spec["edges"]), spec["d1"], spec["d2"]))
    _journal(topdata, result, "face")
    return result


FaceChamferProxy = _proxy("AdvancedFaceChamfer", "FaceChamfer", ("Face", "Shell", "Compound"), _read_face_chamfer, _compute_face_chamfer)
EdgeChamferProxy = _proxy("AdvancedEdgeChamfer", "EdgeChamfer", ("Solid", "Compound", "CompSolid"), _read_edge_chamfer, _compute_edge_chamfer)


def make_face_chamfer_object(doc, name="AdvancedFaceChamfer"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Face1", "Première face")
    _prop(obj, "App::PropertyLinkSub", "Face2", "Seconde face")
    _prop(obj, "App::PropertyFloat", "Distance1", "Distance sur la première face (mm)")
    _prop(obj, "App::PropertyFloat", "Distance2", "Distance sur la seconde face (mm)")
    _prop(obj, "App::PropertyBool", "Flip1", "Côté opposé à la normale de la face 1")
    _prop(obj, "App::PropertyBool", "Flip2", "Côté opposé à la normale de la face 2")
    _prop(obj, "App::PropertyInteger", "Sections", "Nombre de sections le long de l'intersection")
    _prop(obj, "App::PropertyBool", "TrimSupport1", "Découpe et assemblage de la face 1")
    _prop(obj, "App::PropertyBool", "TrimSupport2", "Découpe et assemblage de la face 2")
    _prop(obj, "App::PropertyBool", "Assemble", "Assemblage")
    obj.Distance1, obj.Distance2, obj.Flip1, obj.Flip2, obj.Sections = 2.0, 2.0, False, False, 24
    obj.TrimSupport1 = obj.TrimSupport2 = obj.Assemble = True
    ensure_result_properties(obj)
    FaceChamferProxy(obj)
    obj.Document.recompute()
    return obj


def make_edge_chamfer_object(doc, name="AdvancedEdgeChamfer"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Line1", "Volume et arêtes (sans arête : toutes)")
    _prop(obj, "App::PropertyFloat", "Distance1", "Première distance (mm)")
    _prop(obj, "App::PropertyFloat", "Distance2", "Seconde distance (mm, 0 = identique)")
    _prop(obj, "App::PropertyEnumeration", "SelectionMode", "Mode de sélection")
    obj.SelectionMode = ["Tangence", "Arêtes"]
    obj.SelectionMode = "Tangence"
    obj.Distance1, obj.Distance2 = 1.0, 0.0
    ensure_result_properties(obj)
    EdgeChamferProxy(obj)
    obj.Document.recompute()
    return obj
