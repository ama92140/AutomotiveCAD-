# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Écart de points à des surfaces (Rhino « ÉcartPoints », contrôle de rétro-ingénierie)

Les points peuvent être des sommets, un maillage (Mesh), un nuage de points (Points), ou des points échantillonnés sur des courbes
et des faces. L'écart de chaque point à la surface la plus proche est calculé exactement (BRepExtrema) jusqu'à
``EXACT_LIMIT`` points, puis par la recherche du sommet le plus proche d'un maillage fin des faces au-delà. Le résultat est le
composé des points testés (colorés du bleu « bon » au rouge « mauvais » par ColorMapView) et, en option, de segments reliant les
plus mauvais points à leur point le plus proche ; le rapport donne les statistiques.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import colormap as CM
from advanced_surface_core import deviation as DV
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_services.common import execute_with_build
from WireframeFeatures import _journal, _prop
from WireframeCurves import _Proxy
from HybridOps import _shapes

EXACT_LIMIT = 4000
MAX_INDICATORS = 2000
_LAST = {}                                             # (document, object) -> values of the last computation


def _vec(p):
    return [p.x, p.y, p.z]


def _shape_points(shape):
    """Points of a shape: its vertices when it is only made of vertices, a grid on faces, a polyline sampling on edges."""
    if shape.Faces:
        pts = []
        for face in shape.Faces:
            u0, u1, v0, v1 = face.ParameterRange
            for u in np.linspace(u0, u1, 14):
                for v in np.linspace(v0, v1, 14):
                    try:
                        if face.isPartOfDomain(float(u), float(v)):
                            pts.append(_vec(face.valueAt(float(u), float(v))))
                    except Exception:
                        continue
        return pts
    if shape.Edges:
        return [_vec(e.valueAt(float(t))) for e in shape.Edges for t in np.linspace(e.FirstParameter, e.LastParameter, 40)]
    return [_vec(v.Point) for v in shape.Vertexes]


def _source_points(obj):
    pts = []
    for target, subs in list(getattr(obj, "Points", []) or []):
        subs = [s for s in (subs if isinstance(subs, (list, tuple)) else [subs]) if s]
        if subs:
            for sub in subs:
                pts.extend(_shape_points(target.Shape.getElement(sub)))
        elif hasattr(target, "Mesh") and hasattr(target.Mesh, "Points"):
            pts.extend(_vec(p.Vector) for p in target.Mesh.Points)
        elif hasattr(target, "Points") and hasattr(target.Points, "Points"):
            pts.extend(_vec(p) for p in target.Points.Points)
        elif hasattr(target, "Shape"):
            pts.extend(_shape_points(target.Shape))
    if not pts:
        raise AsInputError("AS_INPUT_MISSING", "Écart de points : choisissez des points, un maillage, un nuage ou des courbes.",
                           location="Deviation", data={"field": "Points"})
    return np.array(pts, float)


def _read(obj):
    faces = []
    for shape in _shapes(obj, "Surfaces"):
        faces.extend(shape.Faces)
    if not faces:
        raise AsInputError("AS_INPUT_MISSING", "Écart de points : choisissez au moins une face ou un solide.", location="Deviation",
                           data={"field": "Surfaces"})
    good, bad, ignore = float(obj.Good), float(obj.Bad), float(obj.Ignore)
    if good < 0.0 or bad <= good or ignore < 0.0 or int(obj.MaxPoints) < 10:
        raise AsInputError("AS_INPUT_INVALID", "Écarts : 0 <= bon < mauvais, « ignorer » >= 0 et au moins 10 points attendus.",
                           location="Deviation", data={"field": "Bad"})
    return {"points": _source_points(obj), "faces": faces, "signed": bool(obj.Signed), "good": good, "bad": bad, "ignore": ignore,
            "indicators": bool(obj.Indicators), "cap": int(obj.MaxPoints), "key": (obj.Document.Name, obj.Name)}


def _exact_distances(points, faces):
    shape = Part.Compound(faces)
    dist, closest, normals = np.zeros(len(points)), np.zeros_like(points), np.zeros_like(points)
    for k, p in enumerate(points):
        d, pairs, infos = Part.Vertex(App.Vector(*p)).distToShape(shape)
        dist[k] = d
        q = pairs[0][1]
        closest[k] = _vec(q)
        info = infos[0][3:] if len(infos[0]) > 3 else infos[0]
        try:
            face = faces[int(info[1])]
            n = face.normalAt(*info[2])
            normals[k] = _vec(n)
        except Exception:
            normals[k] = (0.0, 0.0, 0.0)
    return dist, closest, normals


def _mesh_distances(points, faces):
    from ColorMapView import deflection_for, refinement_for, sample_faces
    sample = sample_faces(faces, deflection_for(faces, "Fine"), False, refinement_for(faces, "Fine"))
    if sample is None:
        raise AsInputError("AS_INPUT_INVALID", "Écart de points : les faces n'ont pas pu être maillées.", location="Deviation")
    d, closest, tri = DV.nearest_on_mesh(points, sample["points"], sample["tris"])
    corners = sample["tris"][tri]
    normals = sample["normals"][corners].sum(axis=1)                                 # average of the three vertex normals
    length = np.linalg.norm(normals, axis=1)
    length[length < 1e-300] = 1.0
    return d, closest, normals / length[:, None]


def _compute(spec, topdata):
    points = spec["points"]
    subsampled = 0
    if len(points) > spec["cap"]:                                    # evenly spread subset
        keep = np.unique(np.linspace(0, len(points) - 1, spec["cap"]).astype(int))
        subsampled, points = len(points), points[keep]
    exact = len(points) <= EXACT_LIMIT
    dist, closest, normals = (_exact_distances if exact else _mesh_distances)(points, spec["faces"])
    values = DV.signed_distance(points, closest, normals, dist) if spec["signed"] else dist
    keep = np.ones(len(points), bool) if spec["ignore"] <= 0.0 else dist <= spec["ignore"]
    if not keep.any():
        raise AsInputError("AS_INPUT_INVALID", "Écart de points : tous les points sont au-delà de la distance ignorée.", location="Deviation",
                           data={"field": "Ignore"})
    points, closest, values = points[keep], closest[keep], values[keep]
    stats = DV.statistics(values, spec["good"], spec["bad"])
    stats.update({"method": "exact" if exact else "mesh", "ignored": int((~keep).sum()), "subsampled_from": int(subsampled),
                  "good_limit": spec["good"], "bad_limit": spec["bad"], "signed": spec["signed"]})
    shapes = [Part.Vertex(App.Vector(*p)) for p in points]
    if spec["indicators"]:
        order = np.argsort(-np.abs(values))[:MAX_INDICATORS]
        for k in order:
            if np.linalg.norm(points[k] - closest[k]) > 1e-9:
                shapes.append(Part.LineSegment(App.Vector(*points[k]), App.Vector(*closest[k])).toShape())
    result = Part.Compound(shapes)
    _LAST[spec["key"]] = [float(v) for v in values]
    accuracy = "" if exact else " (distance au sommet de maillage le plus proche : précision limitée par la finesse du maillage)"
    topdata.diagnostics.info("AS_DEVIATION_REPORT", location="Deviation", data=stats,
                             message_fr="Écarts : %d point(s), moyenne %.4g, médiane %.4g, écart type %.4g, extrêmes %.4g à %.4g mm ; "
                                        "%.0f %% bons (<= %.4g), %.0f %% mauvais (>= %.4g)%s."
                                        % (stats["count"], stats["mean"], stats["median"], stats["std"], stats["min"], stats["max"],
                                           100 * stats["good"], spec["good"], 100 * stats["bad"], spec["bad"], accuracy))
    _journal(topdata, result, "edge")
    return result


class _DeviationProxy(_Proxy):
    Type = "AdvancedPointDeviation"
    label = "PointDeviation"
    expected = ("Compound",)
    colormap = "deviation"
    reader = staticmethod(_read)
    computer = staticmethod(_compute)

    def __init__(self, obj):
        obj.Proxy = self
        self._attach(obj)

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self._attach(obj)

    @staticmethod
    def _attach(obj):
        try:
            from ColorMapView import attach_color_map_view
            attach_color_map_view(obj)
        except ImportError:
            pass

    def execute(self, obj):
        execute_with_build(obj, self.label, self.expected, type(self).reader, type(self).computer)
        values = _LAST.pop((obj.Document.Name, obj.Name), None)
        if values is not None:
            obj.DeviationValues = values


def make_point_deviation_object(doc, name="AdvancedPointDeviation"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Points", "Points, maillage, nuage de points ou courbes")
    _prop(obj, "App::PropertyLinkSubList", "Surfaces", "Faces ou solides de référence")
    _prop(obj, "App::PropertyBool", "Signed", "Écarts signés (selon la normale de la surface)")
    _prop(obj, "App::PropertyFloat", "Good", "Écart d'un bon point : en bleu (mm)")
    _prop(obj, "App::PropertyFloat", "Bad", "Écart d'un mauvais point : en rouge (mm)")
    _prop(obj, "App::PropertyFloat", "Ignore", "Distance au-delà de laquelle un point est ignoré (mm, 0 = aucune)")
    _prop(obj, "App::PropertyBool", "Indicators", "Segments vers la surface pour les plus mauvais points")
    _prop(obj, "App::PropertyInteger", "MaxPoints", "Nombre maximal de points testés")
    _prop(obj, "App::PropertyFloatList", "DeviationValues", "Écart de chaque point affiché (calculé)")
    obj.Signed, obj.Good, obj.Bad, obj.Ignore, obj.Indicators, obj.MaxPoints = False, 0.1, 0.5, 0.0, False, 20000
    ensure_result_properties(obj)
    _DeviationProxy(obj)
    obj.Document.recompute()
    return obj
