# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Extraction et Extraction multiple (CATIA GSD « Extract », « Multiple Extract »)

Extrait des arêtes, faces ou sommets d'un élément avec propagation :
  Continuité en point      aucun trou (seul le seuil de distance agit)
  Continuité en tangence   seuils de distance et d'angle
  Continuité en courbure   courbes seulement ; tous les seuils
  Aucune propagation       l'élément choisi seul
La propagation s'arrête aux jonctions où plus de deux éléments se rejoignent (plusieurs solutions possibles).
Mode complémentaire : tout ce qui n'a pas été extrait. Fédération : le résultat reste un groupe d'éléments distincts
(composé) au lieu d'être assemblé en une courbe ou une coque. L'extraction multiple exige des éléments de même type.
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import propagation as PG
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _ANY, _join_curves

PROPAGATIONS = ["Continuité en point", "Continuité en tangence", "Continuité en courbure", "Aucune propagation"]
_DISTANCE_RANGE, _ANGLE_RANGE = (0.001, 0.1), (0.5, 5.0)


def _element_type(shape):
    return shape.ShapeType


def _resolve(obj):
    """Selected elements as (parent shape, element shape) pairs."""
    items = list(obj.Elements or [])
    if not items:
        raise AsInputError("AS_INPUT_MISSING", "Extraction : aucun élément à extraire.", location="Extract", data={"field": "Elements"})
    out = []
    for target, subs in items:
        subs = [s for s in (subs if isinstance(subs, (list, tuple)) else [subs]) if s]
        parent = target.Shape
        try:
            if subs:
                out.extend((parent, parent.getElement(s)) for s in subs)
            else:
                out.append((parent, parent))
        except Exception as exc:
            raise AsInputError("AS_ELEMENT_LOST", "Extraction : élément introuvable (%s)." % exc, location="Extract") from exc
    return out


def _read(obj, multiple):
    pairs = _resolve(obj)
    kinds = {e.ShapeType for _p, e in pairs}
    if multiple and len(kinds) > 1:
        raise AsInputError("AS_EXTRACT_MIXED_TYPES",
                           "Extraction multiple : tous les éléments doivent être du même type (%s)." % ", ".join(sorted(kinds)),
                           location="Extract", data={"types": sorted(kinds)})
    dist, ang, curv = float(obj.DistanceThreshold), float(obj.AngularThreshold), float(obj.CurvatureThreshold)
    for name, value, rng in (("DistanceThreshold", dist, _DISTANCE_RANGE), ("AngularThreshold", ang, _ANGLE_RANGE)):
        if not rng[0] <= value <= rng[1]:
            raise AsInputError("AS_INPUT_INVALID", "%s : entre %g et %g (valeur %g)." % (name, rng[0], rng[1], value), location="Extract",
                               data={"field": name, "value": value})
    if not 0.0 < curv <= 1.0:
        raise AsInputError("AS_INPUT_INVALID", "CurvatureThreshold : entre 0 et 1 (valeur %g)." % curv, location="Extract",
                           data={"field": "CurvatureThreshold", "value": curv})
    mode = str(obj.Propagation)
    if mode == PROPAGATIONS[2] and any(k in ("Face", "Shell", "Solid") for k in kinds):
        raise AsInputError("AS_EXTRACT_FACE_CURVATURE", "Continuité en courbure : le résultat est une courbe, choisir des arêtes.",
                           location="Extract", data={"types": sorted(kinds)})
    return {"pairs": pairs, "mode": mode, "dist": dist, "ang": math.radians(ang), "curv": curv, "complementary": bool(obj.Complementary),
            "federation": bool(obj.Federation)}


# ---------------------------------------------------------------------------
# edge graph
# ---------------------------------------------------------------------------

def _curv_vec(edge, u):
    try:
        return _v(edge.normalAt(u)) * float(edge.curvatureAt(u))
    except Exception:
        return np.zeros(3)


class _EdgeGraph:
    def __init__(self, edges, dist):
        self.edges = edges
        self.dist = dist
        self.ends = []                                       # (point at first param, point at last param)
        points = []
        for i, e in enumerate(edges):
            a, b = _v(e.valueAt(e.FirstParameter)), _v(e.valueAt(e.LastParameter))
            self.ends.append((a, b))
            points.extend([(i, 0, a), (i, 1, b)])
        cluster = list(range(len(points)))

        def find(x):
            while cluster[x] != x:
                cluster[x] = cluster[cluster[x]]
                x = cluster[x]
            return x
        for i in range(len(points)):
            for j in range(i + 1, len(points)):
                if np.linalg.norm(points[i][2] - points[j][2]) <= dist:
                    cluster[find(j)] = find(i)
        self.junction_of = {(p[0], p[1]): find(k) for k, p in enumerate(points)}
        members = {}
        for (edge, end), junction in self.junction_of.items():
            members.setdefault(junction, []).append((edge, end))
        self.links = {i: [] for i in range(len(edges))}
        for junction, ms in members.items():
            for (ea, ena) in ms:
                for (eb, enb) in ms:
                    if ea != eb:
                        self.links[ea].append((junction, eb))
        self.members = members

    def end_at(self, edge, junction):
        for end in (0, 1):
            if self.junction_of[(edge, end)] == junction:
                return end
        return 0

    def outward_tangent(self, edge, junction):
        e = self.edges[edge]
        if self.end_at(edge, junction) == 0:
            return _v(e.tangentAt(e.FirstParameter)), e.FirstParameter
        return -_v(e.tangentAt(e.LastParameter)), e.LastParameter

    def accept_tangent(self, a, b, junction, max_angle):
        ta, _ = self.outward_tangent(a, junction)
        tb, _ = self.outward_tangent(b, junction)
        cosang = float(np.clip(np.dot(ta, tb), -1.0, 1.0))
        return math.pi - math.acos(cosang) <= max_angle

    def accept_curvature(self, a, b, junction, ratio):
        _t, ua = self.outward_tangent(a, junction)
        _t, ub = self.outward_tangent(b, junction)
        return PG.curvature_continuous(_curv_vec(self.edges[a], ua), _curv_vec(self.edges[b], ub), ratio)

    def components(self, chosen):
        """Connected groups (by junction) among ``chosen`` edge indexes."""
        chosen = set(chosen)
        seen, groups = set(), []
        for start in sorted(chosen):
            if start in seen:
                continue
            stack, comp = [start], []
            seen.add(start)
            while stack:
                n = stack.pop()
                comp.append(n)
                for _j, other in self.links[n]:
                    if other in chosen and other not in seen:
                        seen.add(other)
                        stack.append(other)
            groups.append(sorted(comp))
        return groups


def _index_of(shapes, element):
    for i, s in enumerate(shapes):
        if s.isSame(element):
            return i
    return None


def _extract_edges(parent, selected, spec):
    edges = list(parent.Edges)
    graph = _EdgeGraph(edges, spec["dist"])
    starts = [i for i in (_index_of(edges, e) for e in selected) if i is not None]
    mode = spec["mode"]
    if mode == PROPAGATIONS[3]:
        chosen = list(starts)
    else:
        accept = None
        if mode == PROPAGATIONS[1]:
            accept = lambda a, b, j: graph.accept_tangent(a, b, j, spec["ang"])                  # noqa: E731
        elif mode == PROPAGATIONS[2]:
            accept = lambda a, b, j: graph.accept_tangent(a, b, j, spec["ang"]) and graph.accept_curvature(a, b, j, spec["curv"])   # noqa: E731
        chosen = PG.propagate(starts, graph.links, accept)
    if spec["complementary"]:
        chosen = PG.complement(range(len(edges)), chosen)
    return edges, graph, chosen


def _assemble_edges(edges, graph, chosen, spec):
    if spec["federation"]:
        return [edges[i] for i in chosen]
    out = []
    for comp in graph.components(chosen):
        wires = _join_curves([edges[i] for i in comp], spec["dist"], None)
        out.extend(wires)
    return out


# ---------------------------------------------------------------------------
# face graph
# ---------------------------------------------------------------------------

def _extract_faces(parent, selected, spec):
    faces = list(parent.Faces)
    links = {i: [] for i in range(len(faces))}
    shared = {}
    for edge in parent.Edges:
        owners = [i for i in (_index_of(faces, f) for f in parent.ancestorsOfType(edge, Part.Face)) if i is not None]
        if len(owners) < 2:
            continue
        key = len(shared)
        shared[key] = (edge, owners)
        for a in owners:
            for b in owners:
                if a != b:
                    links[a].append((key, b))

    def accept_tangent(a, b, key):
        edge, _owners = shared[key]
        for k in range(5):
            p = edge.valueAt(edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * (k + 0.5) / 5.0)
            normals = []
            for face in (faces[a], faces[b]):
                u, v = face.Surface.parameter(p)
                normals.append(_v(face.normalAt(u, v)))
            ang = math.acos(float(np.clip(np.dot(normals[0], normals[1]), -1.0, 1.0)))
            if min(ang, math.pi - ang) > spec["ang"]:
                return False
        return True

    starts = [i for i in (_index_of(faces, f) for f in selected) if i is not None]
    mode = spec["mode"]
    if mode == PROPAGATIONS[3]:
        chosen = list(starts)
    else:
        chosen = PG.propagate(starts, links, accept_tangent if mode == PROPAGATIONS[1] else None)
    if spec["complementary"]:
        chosen = PG.complement(range(len(faces)), chosen)
    return faces, chosen


def _compute(spec, topdata):
    parts = []
    by_parent = []
    for parent, element in spec["pairs"]:
        for entry in by_parent:
            if entry[0].isSame(parent):
                entry[1].append(element)
                break
        else:
            by_parent.append((parent, [element]))
    for parent, elements in by_parent:
        edge_sel = [e for e in elements if e.ShapeType == "Edge"]
        face_sel = [e for e in elements if e.ShapeType == "Face"]
        vert_sel = [e for e in elements if e.ShapeType == "Vertex"]
        other = [e for e in elements if e.ShapeType not in ("Edge", "Face", "Vertex")]
        if edge_sel:
            edges, graph, chosen = _extract_edges(parent, edge_sel, spec)
            parts.extend(_assemble_edges(edges, graph, chosen, spec))
        if face_sel:
            faces, chosen = _extract_faces(parent, face_sel, spec)
            picked = [faces[i] for i in chosen]
            if picked:
                if spec["federation"] or len(picked) == 1:
                    parts.extend(picked)
                else:
                    shell = Part.Shell(picked)
                    parts.append(shell)
        if vert_sel:
            parts.extend(vert_sel if not spec["complementary"] else
                         [v for v in parent.Vertexes if not any(v.isSame(s) for s in vert_sel)])
        for whole in other:                                   # whole object selected: its faces, else its edges
            parts.extend(whole.Faces if whole.Faces else whole.Edges if whole.Edges else whole.Vertexes)
    if not parts:
        raise AsInputError("AS_RESULT_INVALID", "Extraction : aucun élément extrait.", location="Extract")
    result = parts[0] if len(parts) == 1 else Part.Compound(parts)
    result = result.copy()
    topdata.diagnostics.info("AS_EXTRACT_DONE", location="Extract", data={"elements": len(parts), "mode": spec["mode"]},
                             message_fr="Extraction : %d élément(s), %s." % (len(parts), spec["mode"].lower()))
    _journal(topdata, result, "face" if result.Faces else "edge" if result.Edges else "vertex")
    return result


ExtractProxy = _proxy("AdvancedExtract", "Extract", _ANY, lambda obj: _read(obj, False), _compute)
MultipleExtractProxy = _proxy("AdvancedMultipleExtract", "MultipleExtract", _ANY, lambda obj: _read(obj, True), _compute)


def _make(doc, name, proxy):
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Élément(s) à extraire")
    _prop(obj, "App::PropertyEnumeration", "Propagation", "Type de propagation")
    obj.Propagation = PROPAGATIONS
    obj.Propagation = PROPAGATIONS[1]
    for n, d, v in (("DistanceThreshold", "Seuil de distance (mm, de 0,001 à 0,1)", 0.1),
                    ("AngularThreshold", "Seuil angulaire (degrés, de 0,5 à 5)", 0.5),
                    ("CurvatureThreshold", "Seuil de courbure (rapport de 0 à 1)", 0.98)):
        _prop(obj, "App::PropertyFloat", n, d)
        setattr(obj, n, v)
    _prop(obj, "App::PropertyBool", "Complementary", "Mode complémentaire (extraire ce qui n'est pas sélectionné)")
    _prop(obj, "App::PropertyBool", "Federation", "Fédération (garder les éléments groupés, sans les assembler)")
    obj.Complementary = obj.Federation = False
    ensure_result_properties(obj)
    proxy(obj)
    obj.Document.recompute()
    return obj


def make_extract_object(doc, name="AdvancedExtract"):
    return None if doc is None else _make(doc, name, ExtractProxy)


def make_multiple_extract_object(doc, name="AdvancedMultipleExtract"):
    return None if doc is None else _make(doc, name, MultipleExtractProxy)
