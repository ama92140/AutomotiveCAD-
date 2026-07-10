# -*- coding: utf-8 -*-
"""Relation de confort Hx — exploitation de la courbe RÉELLE d'ergo_data.

Fichier source : ergo_data/refs/Relation confort Hx.stp (dataset Alliance,
audité étape 9, voir docs/ERGO_REFERENCE_GEOMETRY.md) :
- 2 lignes d'axes tracées à l'origine (Z 0→500, X 0→800) ;
- edge2 : B-spline plan Y=0, (100,0,803) → (600,0,320), L=737.8 mm
  → LA courbe de confort (locus des points H admissibles) ;
- edge3 : B-spline plan Y=100 (secondaire, exposée mais non primaire).

INTERPRÉTATION DU REPÈRE (hypothèse documentée, NON certifiée) :
- origine = point talon (AHP) — les axes sont tracés à l'origine et la
  plage (100..600 / 320..803 mm) correspond aux hauteurs/reculs H-point
  classiques talon→H ;
- x = distance horizontale talon → point H (positive vers l'ARRIÈRE) ;
- z = hauteur du point H au-dessus du talon ;
- la relation est SAGITTALE : la coordonnée latérale Y est ignorée.

Toute évaluation reporte cette hypothèse dans ses warnings.
Module pur : Part uniquement, pas de FreeCADGui, pas de transaction.
"""

from __future__ import annotations

import os

from automotive_core import errors
from ergonomics.ergo_paths import ergo_data_root

RELATION_FILE = os.path.join("refs", "Relation confort Hx.stp")

FRAME_ASSUMPTION = (
    "origine = point talon (AHP) ; x = distance horizontale talon->point H "
    "(vers l'arrière) ; z = hauteur du point H au-dessus du talon — "
    "hypothèse documentée (axes tracés dans le fichier), non certifiée"
)

STATUS_ON = "ON_RELATION"
STATUS_NEAR = "NEAR_RELATION"
STATUS_OUTSIDE = "OUTSIDE_RELATION"
STATUS_INCOMPLETE = "INCOMPLETE"


def relation_path() -> str:
    return os.path.join(ergo_data_root(), RELATION_FILE)


def load_comfort_relation(path: str = None):
    """Part.Shape de la relation de confort. Lève ImportExportError."""
    import Part

    path = path or relation_path()
    if not os.path.isfile(path):
        raise errors.ImportExportError(
            "Relation de confort introuvable : %s" % path)
    shape = Part.Shape()
    try:
        shape.read(path)
    except Exception as exc:
        raise errors.ImportExportError(
            "Relation de confort illisible : %s" % exc) from exc
    if shape.isNull() or not shape.Edges:
        raise errors.ImportExportError("Relation de confort vide")
    return shape


def extract_relation_curves(shape) -> list:
    """Arêtes COURBES du fichier (les lignes d'axes sont exclues).

    Retourne [{index, type, length, plane_y, first, last}] trié par index.
    """
    out = []
    for index, edge in enumerate(shape.Edges):
        kind = type(edge.Curve).__name__
        if kind == "Line":
            continue  # axes tracés, pas des relations
        first = edge.valueAt(edge.FirstParameter)
        last = edge.valueAt(edge.LastParameter)
        ys = {round(v.Point.y, 3) for v in edge.Vertexes}
        out.append({
            "index": index,
            "type": kind,
            "length": round(edge.Length, 2),
            "plane_y": sorted(ys)[0] if len(ys) == 1 else None,
            "first": [round(first.x, 2), round(first.y, 2), round(first.z, 2)],
            "last": [round(last.x, 2), round(last.y, 2), round(last.z, 2)],
        })
    return out


def primary_relation_curve(shape):
    """L'arête de la courbe de confort principale : B-spline du plan Y=0.

    Lève GeometryError si absente (fichier inattendu).
    """
    candidates = []
    for edge in shape.Edges:
        if type(edge.Curve).__name__ == "Line":
            continue
        ys = {round(v.Point.y, 3) for v in edge.Vertexes}
        if ys == {0.0}:
            candidates.append(edge)
    if not candidates:
        raise errors.GeometryError(
            "Relation de confort : aucune courbe dans le plan Y=0")
    return max(candidates, key=lambda e: e.Length)


def sample_relation_curve(shape_or_edge, count: int = 25) -> list:
    """Échantillonne la courbe principale : [[x, y, z], …] (count points)."""
    edge = (primary_relation_curve(shape_or_edge)
            if shape_or_edge.ShapeType != "Edge" else shape_or_edge)
    points = edge.discretize(Number=max(2, int(count)))
    return [[round(p.x, 3), round(p.y, 3), round(p.z, 3)] for p in points]


def describe_comfort_relation(shape=None, path: str = None) -> dict:
    """Métadonnées complètes de la relation (lecture seule)."""
    src = path or relation_path()
    shape = shape if shape is not None else load_comfort_relation(src)
    curves = extract_relation_curves(shape)
    primary = primary_relation_curve(shape)
    return {
        "source_file": os.path.relpath(src, ergo_data_root()).replace(os.sep, "/"),
        "curves": curves,
        "primary": {
            "type": type(primary.Curve).__name__,
            "length": round(primary.Length, 2),
            "x_range": [round(primary.BoundBox.XMin, 1), round(primary.BoundBox.XMax, 1)],
            "z_range": [round(primary.BoundBox.ZMin, 1), round(primary.BoundBox.ZMax, 1)],
        },
        "frame_assumption": FRAME_ASSUMPTION,
    }


def hpoint_relation_coords(hpoint_abs, heel_abs) -> list:
    """Point H absolu (ISO 4130) → coordonnées du repère de la relation.

    ISO 4130 : X+ vers l'avant ; le talon est DEVANT le point H →
    x_relation = heel.x − hpoint.x (recul talon→H) ;
    z_relation = hpoint.z − heel.z (hauteur H au-dessus du talon).
    Le Y latéral est ignoré (relation sagittale).
    """
    if hpoint_abs is None or heel_abs is None:
        raise errors.UserInputError(
            "hpoint_relation_coords : point H et point talon requis")
    dx = float(heel_abs[0]) - float(hpoint_abs[0])
    dz = float(hpoint_abs[2]) - float(heel_abs[2])
    return [round(dx, 3), 0.0, round(dz, 3)]


def project_hpoint_to_relation(hpoint_rel, relation_shape=None):
    """Projette un point (repère relation) sur la courbe principale.

    Retourne (nearest [x,y,z], distance_mm, curve_parameter).
    Le Y du point est forcé au plan de la courbe (relation sagittale).
    """
    import FreeCAD
    import Part

    if hpoint_rel is None or len(hpoint_rel) < 3:
        raise errors.UserInputError(
            "project_hpoint_to_relation : point [x,y,z] requis")
    shape = relation_shape if relation_shape is not None else load_comfort_relation()
    edge = primary_relation_curve(shape)
    plane_y = edge.Vertexes[0].Point.y
    probe = FreeCAD.Vector(float(hpoint_rel[0]), plane_y, float(hpoint_rel[2]))
    dist, pairs, _info = Part.Vertex(probe).distToShape(edge)
    if not pairs:
        raise errors.GeometryError(
            "Relation de confort : projection sans point de contact")
    nearest = pairs[0][1]
    try:
        parameter = round(edge.Curve.parameter(nearest), 6)
    except Exception:
        parameter = None
    return ([round(nearest.x, 3), round(nearest.y, 3), round(nearest.z, 3)],
            round(dist, 4), parameter)


def evaluate_hpoint_comfort(hpoint_rel, relation_shape=None,
                            tolerance_mm: float = 5.0,
                            near_tolerance_mm: float = 25.0,
                            source_file: str = None) -> dict:
    """Évalue un point H (repère relation) contre la courbe de confort.

    Statuts : ON_RELATION (≤ tolerance), NEAR_RELATION (≤ near_tolerance),
    OUTSIDE_RELATION, INCOMPLETE (entrées manquantes/illisibles).
    """
    result = {
        "status": STATUS_INCOMPLETE,
        "hpoint": None,
        "nearest_point": None,
        "distance_mm": None,
        "curve_parameter": None,
        "tolerance_mm": float(tolerance_mm),
        "near_tolerance_mm": float(near_tolerance_mm),
        "source_file": source_file or RELATION_FILE.replace(os.sep, "/"),
        "frame_assumption": FRAME_ASSUMPTION,
        "warnings": [],
    }
    if hpoint_rel is None:
        result["warnings"].append("point H (repère relation) manquant")
        return result
    try:
        shape = relation_shape if relation_shape is not None else load_comfort_relation()
        nearest, dist, parameter = project_hpoint_to_relation(hpoint_rel, shape)
    except errors.AutomotiveError as exc:
        result["warnings"].append(str(exc))
        return result
    except (TypeError, ValueError, IndexError) as exc:
        result["warnings"].append("point H invalide : %s" % exc)
        return result
    result["hpoint"] = [round(float(c), 3) for c in
                        (hpoint_rel[0], 0.0, hpoint_rel[2])]
    result["nearest_point"] = nearest
    result["distance_mm"] = dist
    result["curve_parameter"] = parameter
    if dist <= tolerance_mm:
        result["status"] = STATUS_ON
    elif dist <= near_tolerance_mm:
        result["status"] = STATUS_NEAR
    else:
        result["status"] = STATUS_OUTSIDE
    result["warnings"].append(
        "repère de la relation : " + FRAME_ASSUMPTION)
    return result
