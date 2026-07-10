# -*- coding: utf-8 -*-
"""Catalogue de mannequins dérivé des fichiers RÉELLEMENT présents.

Aucun nom codé en dur : le catalogue est construit en scannant
ergo_data/mannequins/<PROFILE>/*.stp. Un profil sans fichier corps
importable (F05/H95 = .keep vides dans ce dépôt) N'APPARAÎT PAS comme
mannequin plaçable — seuls les points de référence (refs/) le concernent.

Convention de placement (VÉRIFIÉE dans les données, étape 8) :
- le fichier refs/<P>/Point_Repere-Mannequin*.stp est un point unique à
  (0,0,0) → l'origine locale du mannequin EST son point H ;
- placer un mannequin = amener son origine locale (0,0,0) sur le point H
  véhicule, dans le référentiel ISO 4130 (X+ avant, Y+ gauche, Z=0 sol).
Aucun décalage arbitraire : l'offset de placement est exactement le point H.

Logique pure : importe Part (géométrie) mais jamais FreeCADGui.
"""

from __future__ import annotations

import os

from automotive_core import errors
from ergonomics.ergo_paths import PROFILES, ergo_data_root


def _read_shape(path):
    import Part

    shape = Part.Shape()
    shape.read(path)
    return shape


def scan_ergo_data(root: str = None) -> dict:
    """Inventaire brut des fichiers .stp présents, par catégorie/profil.

    Ne lit PAS la géométrie (rapide, sûr) : liste chemins + tailles.
    """
    root = root or ergo_data_root()
    result = {"root": root, "exists": os.path.isdir(root),
              "mannequins": {}, "refs": {}, "volumes": {}}
    if not result["exists"]:
        return result
    for category in ("mannequins", "refs", "volumes"):
        cat_dir = os.path.join(root, category)
        if not os.path.isdir(cat_dir):
            continue
        for dirpath, _dirs, files in os.walk(cat_dir):
            profile = _profile_of(dirpath)
            for fn in sorted(files):
                if not fn.lower().endswith((".stp", ".step")):
                    continue
                path = os.path.join(dirpath, fn)
                result[category].setdefault(profile, []).append({
                    "file": fn,
                    "path": path,
                    "rel": os.path.relpath(path, root),
                    "size": os.path.getsize(path),
                })
    return result


def _profile_of(dirpath: str) -> str:
    base = os.path.basename(dirpath)
    return base if base in PROFILES else "common"


def _resource_id(profile: str, filename: str) -> str:
    """Identifiant stable : profil + nom de fichier sans extension."""
    stem = os.path.splitext(filename)[0].replace(" ", "_").replace("%", "pct")
    return "%s/%s" % (profile, stem)


def list_mannequins(root: str = None) -> list:
    """Mannequins plaçables : profils ayant un fichier corps importable.

    Chaque entrée : id, profile, path, rel, size (géométrie non lue ici).
    """
    scan = scan_ergo_data(root)
    out = []
    for profile, entries in scan["mannequins"].items():
        for entry in entries:
            out.append({
                "id": _resource_id(profile, entry["file"]),
                "profile": profile,
                "file": entry["file"],
                "path": entry["path"],
                "rel": entry["rel"],
                "size": entry["size"],
            })
    return sorted(out, key=lambda e: e["id"])


def reference_points(profile: str, root: str = None) -> dict:
    """Points de référence (œil, sommet tête, repère H) d'un profil, lus
    depuis refs/<profile>/*.stp. Coordonnées dans le repère local (mm),
    origine = point H. Retourne {label: [x,y,z]}."""
    root = root or ergo_data_root()
    refs_dir = os.path.join(root, "refs", profile)
    points = {}
    if not os.path.isdir(refs_dir):
        return points
    for fn in sorted(os.listdir(refs_dir)):
        if not fn.lower().endswith((".stp", ".step")):
            continue
        path = os.path.join(refs_dir, fn)
        try:
            shape = _read_shape(path)
            if shape.Vertexes:
                v = shape.Vertexes[0].Point
                points[os.path.splitext(fn)[0]] = [round(v.x, 3), round(v.y, 3), round(v.z, 3)]
        except Exception:
            continue
    return points


def validate_mannequin_file(path: str) -> dict:
    """Contrôle d'un fichier mannequin, sans jamais lever.

    Retourne {exists, importable, shape_type, verts, edges, bbox, center,
    diagonal, issues:[...]}.
    """
    report = {"path": path, "exists": os.path.isfile(path), "importable": False,
              "shape_type": None, "verts": 0, "edges": 0, "faces": 0,
              "bbox": None, "center": None, "diagonal": 0.0, "issues": []}
    if not report["exists"]:
        report["issues"].append("fichier absent")
        return report
    if os.path.getsize(path) == 0:
        report["issues"].append("fichier vide")
        return report
    try:
        shape = _read_shape(path)
    except Exception as exc:
        report["issues"].append("import échoué : %s" % exc)
        return report
    if shape.isNull():
        report["issues"].append("shape nul après import")
        return report
    report["importable"] = True
    report["shape_type"] = shape.ShapeType
    report["verts"] = len(shape.Vertexes)
    report["edges"] = len(shape.Edges)
    report["faces"] = len(shape.Faces)
    bb = shape.BoundBox
    report["bbox"] = [round(bb.XMin, 1), round(bb.YMin, 1), round(bb.ZMin, 1),
                      round(bb.XMax, 1), round(bb.YMax, 1), round(bb.ZMax, 1)]
    report["center"] = [round(bb.Center.x, 1), round(bb.Center.y, 1), round(bb.Center.z, 1)]
    report["diagonal"] = round(bb.DiagonalLength, 1)
    return report


def describe_mannequin(resource_id: str, root: str = None) -> dict:
    """Description complète d'un mannequin (métadonnées + validation)."""
    for entry in list_mannequins(root):
        if entry["id"] == resource_id:
            validation = validate_mannequin_file(entry["path"])
            return {**entry, "validation": validation,
                    "reference_points": reference_points(entry["profile"], root)}
    raise errors.UserInputError(
        "Mannequin inconnu : '%s' (disponibles : %s)"
        % (resource_id, ", ".join(e["id"] for e in list_mannequins(root)) or "aucun")
    )


def load_mannequin_shape(resource_id: str, root: str = None):
    """Part.Shape d'un mannequin. Lève ImportExportError si illisible."""
    for entry in list_mannequins(root):
        if entry["id"] == resource_id:
            report = validate_mannequin_file(entry["path"])
            if not report["importable"]:
                raise errors.ImportExportError(
                    "Mannequin '%s' illisible : %s"
                    % (resource_id, "; ".join(report["issues"]))
                )
            return _read_shape(entry["path"])
    raise errors.UserInputError("Mannequin inconnu : '%s'" % resource_id)


def resolve_mannequin_origin(shape, metadata=None):
    """Origine locale du mannequin = son point H.

    Convention vérifiée (Point_Repere à 0,0,0) : le repère local du STEP est
    ancré au point H → l'origine de placement est (0,0,0) local. Retourne un
    App.Vector nul (aucun décalage caché). metadata réservé aux évolutions.
    """
    import FreeCAD

    return FreeCAD.Vector(0.0, 0.0, 0.0)


def placement_for_hpoint(shape, hpoint_xyz, metadata=None):
    """App.Placement amenant l'origine locale (point H) sur le point H
    véhicule. Aucune rotation (repères ISO 4130 alignés — hypothèse
    documentée, ajustable via CalibrationOffset côté objet)."""
    import FreeCAD

    origin = resolve_mannequin_origin(shape, metadata)
    target = FreeCAD.Vector(*hpoint_xyz)
    return FreeCAD.Placement(target - origin, FreeCAD.Rotation())
