# -*- coding: utf-8 -*-
"""Interopérabilité CAO locale : détection, import neutre et audit.

Les formats propriétaires sont reconnus mais jamais prétendus lisibles sans
traducteur externe licencié. Aucun appel réseau, aucun exécutable externe.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

SUPPORTED_BREP = {".step": "STEP", ".stp": "STEP", ".iges": "IGES",
                  ".igs": "IGES", ".brep": "BREP", ".brp": "BREP"}
SUPPORTED_MESH = {".stl": "STL", ".obj": "OBJ", ".ply": "PLY"}
OPTIONAL_2D = {".dxf": "DXF", ".svg": "SVG"}
OPEN_ONLY = {".fcstd": "FreeCAD document"}
PROPRIETARY = {
    ".catpart": "CATIA Part", ".catproduct": "CATIA Product",
    ".3dxml": "3DXML", ".sldprt": "SOLIDWORKS Part",
    ".sldasm": "SOLIDWORKS Assembly", ".prt": "NX/Creo Part",
    ".asm": "Creo Assembly", ".x_t": "Parasolid text",
    ".x_b": "Parasolid binary", ".jt": "JT",
}


def format_catalog():
    rows = []
    for mapping, status, fidelity in (
        (SUPPORTED_BREP, "SUPPORTED", "B-Rep exact ; métadonnées selon traducteur"),
        (SUPPORTED_MESH, "SUPPORTED", "Maillage tessellé ; non paramétrique"),
        (OPTIONAL_2D, "RUNTIME_OPTIONAL", "Dépend des modules DXF/SVG installés"),
        (OPEN_ONLY, "OPEN_ONLY", "Document natif à ouvrir, pas à fusionner"),
        (PROPRIETARY, "EXTERNAL_TRANSLATOR_REQUIRED", "SDK/convertisseur licencié requis"),
    ):
        for extension, name in mapping.items():
            rows.append({"extension": extension, "format": name,
                         "status": status, "fidelity": fidelity})
    return sorted(rows, key=lambda row: row["extension"])


def _spec(extension):
    extension = extension.lower()
    for mapping, status in ((SUPPORTED_BREP, "SUPPORTED"),
                            (SUPPORTED_MESH, "SUPPORTED"),
                            (OPTIONAL_2D, "RUNTIME_OPTIONAL"),
                            (OPEN_ONLY, "OPEN_ONLY"),
                            (PROPRIETARY, "EXTERNAL_TRANSLATOR_REQUIRED")):
        if extension in mapping:
            return mapping[extension], status
    return "Unknown", "UNSUPPORTED"


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe_cad_file(path, max_size_mb=2048.0):
    raw = str(path or "").strip()
    if "://" in raw:
        raise ValueError("Les URL ne sont pas acceptées ; fichier local requis")
    file_path = Path(raw).expanduser()
    if not file_path.is_file():
        raise FileNotFoundError("Fichier CAO introuvable : %s" % file_path)
    size = file_path.stat().st_size
    if size > float(max_size_mb) * 1024 * 1024:
        raise ValueError("Fichier supérieur à la limite autorisée")
    fmt, status = _spec(file_path.suffix)
    return {"file_name": file_path.name, "extension": file_path.suffix.lower(),
            "format": fmt, "status": status, "size_bytes": size,
            "sha256": _sha256(file_path), "local_only": True,
            "importable": status == "SUPPORTED"}


def _add_provenance(obj, probe):
    def add(ptype, name, description):
        if name not in obj.PropertiesList:
            obj.addProperty(ptype, name, "Import", description)
    add("App::PropertyString", "ImportFormat", "Format détecté")
    add("App::PropertyString", "SourceFileName", "Nom du fichier sans chemin")
    add("App::PropertyString", "SourceSHA256", "Empreinte du fichier source")
    add("App::PropertyString", "ImportedUTC", "Horodatage UTC")
    obj.ImportFormat = probe["format"]
    obj.SourceFileName = probe["file_name"]
    obj.SourceSHA256 = probe["sha256"]
    obj.ImportedUTC = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def import_cad_file(doc, path, name="ImportedCAD", max_size_mb=2048.0):
    """Builder pur à appeler sous TransactionGuard."""
    if doc is None:
        raise ValueError("Document cible manquant")
    probe = probe_cad_file(path, max_size_mb=max_size_mb)
    if probe["status"] != "SUPPORTED":
        if probe["status"] == "EXTERNAL_TRANSLATOR_REQUIRED":
            raise ValueError("%s exige un traducteur externe licencié" % probe["format"])
        if probe["status"] == "OPEN_ONLY":
            raise ValueError("Un FCStd doit être ouvert avec FreeCAD, pas importé dans un document")
        raise ValueError("Format non importable dans ce runtime : %s" % probe["format"])

    path = str(Path(path).expanduser())
    if probe["extension"] in SUPPORTED_BREP:
        import Part
        shape = Part.read(path)
        if shape is None or shape.isNull():
            raise ValueError("Le traducteur %s n'a produit aucune géométrie" % probe["format"])
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
    else:
        import Mesh
        mesh = Mesh.Mesh(path)
        if mesh.CountFacets <= 0:
            raise ValueError("Le maillage importé est vide")
        obj = doc.addObject("Mesh::Feature", name)
        obj.Mesh = mesh
    _add_provenance(obj, probe)
    obj.Label = "%s — %s" % (probe["format"], probe["file_name"])
    return obj


def audit_imported_object(obj):
    if obj is None or "SourceSHA256" not in getattr(obj, "PropertiesList", []):
        raise ValueError("L'objet n'est pas issu de la passerelle d'import")
    report = {"object": obj.Name, "format": str(obj.ImportFormat),
              "source_file": str(obj.SourceFileName), "sha256": str(obj.SourceSHA256),
              "valid": False, "representation": "unknown", "issues": [], "metrics": {}}
    shape = getattr(obj, "Shape", None)
    if shape is not None:
        report["representation"] = "brep"
        report["valid"] = not shape.isNull() and bool(shape.isValid())
        report["metrics"] = {"solids": len(shape.Solids), "shells": len(shape.Shells),
                             "faces": len(shape.Faces), "edges": len(shape.Edges),
                             "volume_mm3": float(shape.Volume)}
    else:
        mesh = getattr(obj, "Mesh", None)
        report["representation"] = "mesh"
        report["valid"] = mesh is not None and mesh.CountFacets > 0
        report["metrics"] = {"facets": int(mesh.CountFacets),
                             "points": int(mesh.CountPoints)} if mesh is not None else {}
    if not report["valid"]:
        report["issues"].append("Géométrie importée vide ou invalide")
    return report
