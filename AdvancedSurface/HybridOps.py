# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Opérations hybrides (P2) : Join, Split, Trim, Healing

Transcription du pipeline CATIA GSD (CATHybridOperators) : le Join fusionne d'abord les sommets puis les
arêtes dans la tolérance (MergeVertices -> MergeEdgesWithTol), le Split/Trim intersecte, déconnecte puis
garde ou retire les morceaux (Keep / Remove).

  Join    : assemble courbes (chaînage + fermeture des jeux <= tolérance) ou faces (couture)
  Split   : coupe un élément par un autre et garde le morceau le plus proche d'un point (ou son complément)
  Trim    : coupe deux éléments l'un par l'autre et garde un morceau de chacun
  Healing : répare un volume/une coque (fusion de sommets, orientation, tolérances)
"""

import math

import FreeCAD as App
import Part
import numpy as np

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_services.common import execute_with_build
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _proxy

_ANY = ("Vertex", "Edge", "Wire", "Shell", "Face", "Solid", "Compound", "CompSolid")


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _shapes(obj, name):
    """Shapes of a link-sub list field (selected sub-elements or whole object shapes)."""
    items = list(getattr(obj, name, []) or [])
    if not items:
        raise AsInputError("AS_INPUT_MISSING", "%s : aucun élément." % name, location="Hybrid", data={"field": name})
    out = []
    for target, subs in items:
        subs = [s for s in (subs if isinstance(subs, (list, tuple)) else [subs]) if s]
        try:
            out.extend(target.Shape.getElement(s) for s in subs) if subs else out.append(target.Shape)
        except Exception as exc:
            raise AsInputError("AS_ELEMENT_LOST", "%s : élément introuvable (%s)." % (name, exc), location="Hybrid",
                               data={"field": name}) from exc
    if any(s.isNull() for s in out):
        raise AsInputError("AS_INPUT_INVALID", "%s : forme vide." % name, location="Hybrid", data={"field": name})
    return out


def _shape(obj, name):
    ref = getattr(obj, name, None)
    if _is_unset(ref):
        raise AsInputError("AS_INPUT_MISSING", "%s non défini." % name, location="Hybrid", data={"field": name})
    target = ref[0] if isinstance(ref, (tuple, list)) else ref
    subs = []
    if isinstance(ref, (tuple, list)) and len(ref) > 1:
        subs = [s for s in (ref[1] if isinstance(ref[1], (list, tuple)) else [ref[1]]) if s]
    if getattr(target, "TypeId", "") == "App::Plane":              # origin plane: no Shape, only a placement
        placement = target.getGlobalPlacement() if hasattr(target, "getGlobalPlacement") else target.Placement
        return Part.Face(Part.Plane(placement.Base, placement.Rotation.multVec(App.Vector(0, 0, 1))).toShape(-1.0, 1.0, -1.0, 1.0))
    try:
        return target.Shape.getElement(subs[0]) if subs else target.Shape
    except Exception as exc:
        raise AsInputError("AS_ELEMENT_LOST", "%s : élément introuvable (%s)." % (name, exc), location="Hybrid",
                           data={"field": name}) from exc


def _unbounded_plane(shape, reference):
    """A plane is infinite for cutting: a single planar face becomes a plane far larger than ``reference``."""
    if len(shape.Faces) != 1 or shape.ShapeType not in ("Face", "Shell", "Compound"):
        return shape
    surf = shape.Faces[0].Surface
    if type(surf).__name__ != "Plane":
        return shape
    reach = max(1e3, 20.0 * reference.BoundBox.DiagonalLength)
    centre = reference.BoundBox.Center
    u, v = surf.parameter(centre)
    return surf.toShape(u - reach, u + reach, v - reach, v + reach)


# ---------------------------------------------------------------------------
# Join
# ---------------------------------------------------------------------------

def _end_points(edge):
    return edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)


def _snapped(edge, start=None, end=None):
    """Copy of ``edge`` whose end points are moved onto ``start``/``end`` (shift bounded by the join tolerance).

    Lines are rebuilt exactly; other curves become B-splines whose end poles are moved (G0 repair, like the
    CATIA vertex/edge merge inside the tolerance)."""
    p0, p1 = _end_points(edge)
    start = start if start is not None else p0
    end = end if end is not None else p1
    if (start - p0).Length < 1e-12 and (end - p1).Length < 1e-12:
        return edge
    if type(edge.Curve).__name__ in ("Line", "LineSegment"):
        return Part.LineSegment(start, end).toShape()
    bs = edge.Curve.toBSpline(edge.FirstParameter, edge.LastParameter)
    n = bs.NbPoles
    if (start - p0).Length >= 1e-12:
        bs.setPole(1, start)
    if (end - p1).Length >= 1e-12:
        bs.setPole(n, end)
    return bs.toShape()


def _chain(edges, tol):
    """Order and orient ``edges`` into a chain; close gaps up to ``tol``. Returns (edges, junction tangents)."""
    first = edges[0]
    remaining = list(edges[1:])
    chain = [first]
    # grow at the end, then at the start
    for at_end in (True, False):
        grown = True
        while grown and remaining:
            grown = False
            anchor = _oriented_ends(chain[-1])[1] if at_end else _oriented_ends(chain[0])[0]
            best = None
            for e in remaining:
                a, b = _oriented_ends(e)
                for rev, pt in ((False, a), (True, b)):
                    d = (pt - anchor).Length
                    if d <= tol and (best is None or d < best[0]):
                        best = (d, e, rev)
            if best is not None:
                _, e, rev = best
                remaining.remove(e)
                if at_end:
                    chain.append(_reversed(e) if rev else e)
                else:
                    chain.insert(0, _reversed(e) if not rev else e)
                grown = True
    return chain, remaining


def _reversed(edge):
    out = edge.copy()
    out.reverse()
    return out


def _oriented_ends(edge):
    """(start, end) following the edge orientation (reversed edges swap them)."""
    a, b = _end_points(edge)
    return (b, a) if edge.Orientation == "Reversed" else (a, b)


def _join_curves(edges, tol, topdata):
    pending = list(edges)
    wires = []
    while pending:
        chain, rest = _chain(pending, tol)
        pending = rest
        # snap each junction: next edge start moves onto previous edge end
        fixed = [chain[0]]
        for e in chain[1:]:
            prev_end = _oriented_ends(fixed[-1])[1]
            s, t = _oriented_ends(e)
            if (s - prev_end).Length > 1e-12:
                e = _snap_oriented(e, prev_end)
            fixed.append(e)
        s0, e_last = _oriented_ends(fixed[0])[0], _oriented_ends(fixed[-1])[1]
        if len(fixed) > 1 and 1e-12 < (s0 - e_last).Length <= tol:
            fixed[-1] = _snap_oriented(fixed[-1], None, s0)
        wires.append(Part.Wire(fixed))
    return wires


def _snap_oriented(edge, start=None, end=None):
    if edge.Orientation == "Reversed":
        out = _snapped(edge, start=end, end=start)
        if out is not edge:
            out.reverse()                                  # rebuilt geometry is Forward: restore the traversal sense
        return out
    return _snapped(edge, start=start, end=end)


def _junction_angles(wire):
    """Tangent break (degrees) at every junction between consecutive edges of a wire."""
    edges = wire.OrderedEdges
    angles = []
    pairs = list(zip(edges, edges[1:])) + ([(edges[-1], edges[0])] if wire.isClosed() and len(edges) > 1 else [])
    for a, b in pairs:
        ta = _tangent_out(a, True)
        tb = _tangent_out(b, False)
        angles.append(math.degrees(math.acos(float(np.clip(np.dot(ta, tb), -1.0, 1.0)))))
    return angles


def _tangent_out(edge, at_end):
    u = edge.LastParameter if at_end else edge.FirstParameter
    t = _v(edge.tangentAt(u))
    rev = edge.Orientation == "Reversed"
    return -t if rev else t


def _read_join(obj):
    elems = _shapes(obj, "Elements")
    tol = float(obj.Tolerance)
    if tol < 0:
        raise AsInputError("AS_INPUT_INVALID", "Tolérance négative.", location="Hybrid", data={"field": "Tolerance"})
    return {"elems": elems, "tol": tol if tol > 0 else default_tolerance().resolution_length,
            "connex": bool(obj.CheckConnexity), "tangent": bool(obj.CheckTangency),
            "angle": float(obj.AngleTolerance)}


def _compute_join(spec, topdata):
    elems, tol = spec["elems"], spec["tol"]
    faces = [f for s in elems for f in s.Faces]
    if faces:
        comp = Part.Compound(faces)
        comp.sewShape(tol)
        result = comp
        if comp.Shells:
            result = comp.Shells[0] if len(comp.Shells) == 1 and len(comp.Faces) == len(comp.Shells[0].Faces) else comp
        if len(comp.Shells) != 1 and spec["connex"]:
            raise AsInputError("AS_JOIN_DISCONNECTED",
                               "Join : les faces ne forment pas un seul ensemble connexe (%d morceaux)." % max(len(comp.Shells), 1),
                               location="Hybrid", data={"pieces": len(comp.Shells)})
        _journal(topdata, result, "face")
        return result
    edges = [e for s in elems for e in s.Edges]
    if not edges:
        raise AsInputError("AS_INPUT_INVALID", "Join : courbes ou faces attendues.", location="Hybrid", data={"field": "Elements"})
    wires = _join_curves(edges, tol, topdata)
    if len(wires) > 1 and spec["connex"]:
        raise AsInputError("AS_JOIN_DISCONNECTED", "Join : %d ensembles non connectés (jeu > %.3g mm)." % (len(wires), tol),
                           location="Hybrid", data={"pieces": len(wires), "tolerance": tol})
    if spec["tangent"]:
        for w in wires:
            worst = max(_junction_angles(w) or [0.0])
            if worst > spec["angle"]:
                raise AsInputError("AS_JOIN_NOT_TANGENT",
                                   "Join : rupture de tangence de %.3g° (seuil %.3g°)." % (worst, spec["angle"]),
                                   location="Hybrid", data={"angle": worst, "limit": spec["angle"]})
    result = wires[0] if len(wires) == 1 else Part.Compound(wires)
    _journal(topdata, result, "edge")
    return result


# ---------------------------------------------------------------------------
# Split / Trim
# ---------------------------------------------------------------------------

_FUZZY_LADDER = (0.0, 1e-4, 1e-3, 1e-2, 5e-2)                  # mm: fuzzy values tried until the cut separates the target


def _pieces(target, cutter):
    """Pieces of ``target`` after being cut by ``cutter`` (General Fuse = intersect + disconnect)."""
    if target.ShapeType in ("Shell", "Wire", "Compound"):       # the fuse map is per elementary argument
        parts = list(target.Faces) if target.Faces else list(target.Edges)
        if len(parts) != 1 or parts[0].ShapeType == target.ShapeType:
            return [piece for part in parts for piece in _pieces(part, cutter)]
        target = parts[0]
    pieces = []
    for fuzzy in _FUZZY_LADDER:                                  # a projected curve often stops a hair short of the boundary
        try:
            _, mapping = target.generalFuse([cutter], fuzzy)
        except Exception as exc:                                 # OCCT reports a failed fuse as a plain exception
            raise AsInputError("AS_INPUT_INVALID", "Découpe impossible (%s) : vérifiez que l'élément de coupe diffère de "
                               "l'élément à couper et qu'il le rencontre." % exc, location="Hybrid") from exc
        pieces = list(mapping[0])
        if len(pieces) >= 2:
            break
    return pieces


def _keep(pieces, point, other_side):
    if len(pieces) < 2:
        raise AsInputError("AS_NO_INTERSECTION", "L'élément de coupe ne découpe pas l'élément (aucune intersection).",
                           location="Hybrid")
    vertex = Part.Vertex(point)
    dists = [p.distToShape(vertex)[0] for p in pieces]
    nearest = int(np.argmin(dists))
    chosen = [p for i, p in enumerate(pieces) if (i != nearest) == other_side]
    return chosen


def _assemble(pieces, tol):
    if len(pieces) == 1:
        return pieces[0]
    if all(p.ShapeType == "Edge" for p in pieces):
        wires = _join_curves(pieces, tol, None)
        return wires[0] if len(wires) == 1 else Part.Compound(wires)
    comp = Part.Compound(pieces)
    comp.sewShape(tol)
    return comp.Shells[0] if len(comp.Shells) == 1 else comp


def _read_split(obj):
    target, cutter = _shape(obj, "Line1"), _shape(obj, "Line2")
    if target.isSame(cutter):
        raise AsInputError("AS_INPUT_INVALID", "L'élément de coupe est le même que l'élément à couper : choisissez une autre "
                           "courbe ou surface de coupe.", location="Hybrid", data={"field": "Line2"})
    return {"target": target, "cutter": _unbounded_plane(cutter, target), "cutter_raw": cutter, "point": _fc(_v(obj.Point1)),
            "other": bool(obj.OtherSide), "tol": default_tolerance().resolution_length}


def _lies_on(cutter, target, tol):
    """True when the cutter is (within ``tol``) on the target, i.e. it is a curve drawn on the surface."""
    try:
        return all(cutter.distToShape(target)[0] <= tol and Part.Vertex(p).distToShape(target)[0] <= tol
                   for p in (cutter.valueAt(cutter.FirstParameter + (cutter.LastParameter - cutter.FirstParameter) * t / 4.0)
                             for t in range(5))) if len(cutter.Edges) == 1 else False
    except Exception:
        return False


def _compute_split(spec, topdata):
    pieces = _pieces(spec["target"], spec["cutter"])
    if len(pieces) < 2 and not spec["target"].Faces and spec["cutter"].Faces and len(spec["target"].Edges) == 1 and             _lies_on(spec["target"].Edges[0], spec["cutter_raw"], max(spec["tol"], 1e-4)):
        # a curve cannot be cut by the surface it lies on: the roles are inverted, so cut the surface by the curve
        spec = dict(spec, target=spec["cutter_raw"], cutter=spec["target"])
        topdata.diagnostics.warning("AS_SPLIT_ROLES_SWAPPED", location="Hybrid",
                                    message_fr="Découpe : la courbe repose sur la surface, les rôles ont été inversés "
                                               "(la surface est découpée par la courbe).")
        pieces = _pieces(spec["target"], spec["cutter"])
    if len(pieces) < 2 and spec["target"].Faces and spec["cutter"].Edges and             _lies_on(spec["cutter"].Edges[0], spec["target"], max(spec["tol"], 1e-4)):
        raise AsInputError("AS_NO_INTERSECTION",
                           "La courbe repose sur la surface mais ne la traverse pas de bord à bord (elle s'arrête à l'intérieur) : "
                           "prolongez-la (projeter une courbe plus longue, ou Extrapoler) pour qu'elle atteigne les bords.",
                           location="Hybrid")
    kept = _keep(pieces, spec["point"], spec["other"])
    result = _assemble(kept, spec["tol"])
    _journal(topdata, result, "face" if result.Faces else "edge")
    return result


def _read_trim(obj):
    a, b = _shape(obj, "Line1"), _shape(obj, "Line2")
    return {"a": _unbounded_plane(a, b), "b": _unbounded_plane(b, a),
            "pa": _fc(_v(obj.Point1)), "pb": _fc(_v(obj.Point2)),
            "oa": bool(obj.OtherSide), "ob": bool(obj.OtherSide2), "tol": default_tolerance().resolution_length}


def _compute_trim(spec, topdata):
    ka = _keep(_pieces(spec["a"], spec["b"]), spec["pa"], spec["oa"])
    kb = _keep(_pieces(spec["b"], spec["a"]), spec["pb"], spec["ob"])
    parts = ka + kb
    result = _assemble(parts, spec["tol"])
    _journal(topdata, result, "face" if result.Faces else "edge")
    return result


# ---------------------------------------------------------------------------
# Healing
# ---------------------------------------------------------------------------

def _read_healing(obj):
    tol = float(obj.Tolerance)
    if tol <= 0:
        raise AsInputError("AS_INPUT_INVALID", "Tolérance de réparation invalide.", location="Hybrid", data={"field": "Tolerance"})
    return {"shape": _shape(obj, "Line1"), "tol": tol, "merge": bool(obj.MergeFaces)}


def _compute_healing(spec, topdata):
    shape = spec["shape"].copy()
    before = len(shape.Faces)
    try:
        shape.fix(spec["tol"], spec["tol"] * 0.1, spec["tol"] * 10.0)
        if spec["merge"] and shape.Faces:
            shape = shape.removeSplitter()
    except Part.OCCError as exc:
        raise AsInputError("AS_RESULT_INVALID", "Healing : réparation impossible (%s)." % exc, location="Hybrid") from exc
    if not shape.isValid():
        raise AsInputError("AS_RESULT_INVALID", "Healing : le résultat n'est pas valide.", location="Hybrid")
    topdata.diagnostics.info("AS_HEALING_DONE", location="Hybrid",
                             message_fr="Healing : %d face(s) -> %d." % (before, len(shape.Faces)),
                             data={"faces_before": before, "faces_after": len(shape.Faces)})
    _journal(topdata, shape, "face" if shape.Faces else "edge")
    return shape


# ---------------------------------------------------------------------------
# Proxies / factories
# ---------------------------------------------------------------------------

JoinProxy = _proxy("AdvancedJoin", "Join", _ANY, _read_join, _compute_join)
SplitProxy = _proxy("AdvancedSplit", "Split", _ANY, _read_split, _compute_split)
TrimProxy = _proxy("AdvancedTrim", "Trim", _ANY, _read_trim, _compute_trim)
HealingProxy = _proxy("AdvancedHealing", "Healing", _ANY, _read_healing, _compute_healing)


def _finish(obj, proxy_cls, doc):
    ensure_result_properties(obj)
    proxy_cls(obj)
    doc.recompute()
    return obj


def make_join_object(doc, name="AdvancedJoin"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Éléments à assembler")
    _prop(obj, "App::PropertyFloat", "Tolerance", "Tolérance de fusion (mm, 0 = tolérance de résolution)")
    _prop(obj, "App::PropertyBool", "CheckConnexity", "Erreur si le résultat n'est pas connexe")
    _prop(obj, "App::PropertyBool", "CheckTangency", "Erreur si rupture de tangence entre courbes")
    _prop(obj, "App::PropertyFloat", "AngleTolerance", "Seuil de tangence (degrés)")
    obj.Tolerance, obj.CheckConnexity, obj.CheckTangency, obj.AngleTolerance = 0.0, True, False, 0.5
    return _finish(obj, JoinProxy, doc)


def _split_base(doc, name):
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Line1", "Élément à couper")
    _prop(obj, "App::PropertyLinkSub", "Line2", "Élément de coupe")
    _prop(obj, "App::PropertyVector", "Point1", "Point désignant le morceau à garder")
    _prop(obj, "App::PropertyBool", "OtherSide", "Garder l'autre côté")
    obj.OtherSide = False
    return obj


def make_split_object(doc, name="AdvancedSplit"):
    if doc is None:
        return None
    return _finish(_split_base(doc, name), SplitProxy, doc)


def make_trim_object(doc, name="AdvancedTrim"):
    if doc is None:
        return None
    obj = _split_base(doc, name)
    _prop(obj, "App::PropertyVector", "Point2", "Point désignant le morceau à garder du 2e élément")
    _prop(obj, "App::PropertyBool", "OtherSide2", "2e élément : garder l'autre côté")
    obj.OtherSide2 = False
    return _finish(obj, TrimProxy, doc)


def make_healing_object(doc, name="AdvancedHealing"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Line1", "Élément à réparer")
    _prop(obj, "App::PropertyFloat", "Tolerance", "Tolérance de réparation (mm)")
    _prop(obj, "App::PropertyBool", "MergeFaces", "Fusionner les faces coplanaires/co-surfaciques")
    obj.Tolerance, obj.MergeFaces = 0.001, False
    return _finish(obj, HealingProxy, doc)
