# -*- coding: utf-8 -*-
"""Bilan ergonomique traçable (étape 10).

Le rapport consolide uniquement les objets et ressources réellement présents.
Il ne déduit aucun angle articulaire, aucune conformité SAE et aucun volume
alloué absent du dépôt. Sorties : dictionnaire JSON-safe et bundle JSON/HTML.
Aucun import FreeCADGui, PySide ou moteur PDF externe.
"""

from __future__ import annotations

import html
import json
import os
import re
import tempfile
from datetime import datetime, timezone

SCHEMA_NAME = "automotive.ergonomics.report"
SCHEMA_VERSION = 1
NORMATIVE_STATUS = "NOT_ASSESSED"

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def _point_values(obj):
    if obj is None:
        return None
    try:
        return [round(obj.X.Value, 3), round(obj.Y.Value, 3), round(obj.Z.Value, 3)]
    except Exception:
        return None


def _now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def build_ergonomics_report(doc) -> dict:
    """Construit un rapport complet, sans modifier le document."""
    from ergonomics.comfort_relation import (
        evaluate_hpoint_comfort,
        hpoint_relation_coords,
    )
    from ergonomics.hpoint_calibration import (
        find_driver_hpoint,
        find_legacy_hpoint,
        hpoint_of,
    )
    from ergonomics.mannequin_catalog import scan_ergo_data
    from ergonomics.vision import available_eye_points
    from features.obj_vehicle_context import context_snapshot, get_vehicle_context
    from features.obj_vehicle_references import find_references
    from features.vehicle_context_sync import find_automotive_vehicle
    from features.vehicle_ergonomics import (
        find_ergo_offset_points,
        find_ergo_reference_shapes,
        find_mannequin_instances,
        find_vision_lines,
        get_driver_ergonomics,
    )

    if doc is None:
        from automotive_core import errors

        raise errors.UserInputError("build_ergonomics_report : document requis")

    context = get_vehicle_context(doc)
    vehicle = find_automotive_vehicle(doc)
    ergo = get_driver_ergonomics(doc)
    hpoint_obj = find_driver_hpoint(doc)
    hpoint = find_legacy_hpoint(vehicle) or hpoint_of(hpoint_obj)
    heels = find_references(doc, ["HeelPoint"])
    heel = _point_values(heels[0]) if heels else None
    heel_heuristic = bool(getattr(ergo, "IsHeelPointHeuristic", True)) if ergo else True

    if hpoint is not None and heel is not None:
        relation_coords = hpoint_relation_coords(hpoint, heel)
        comfort = evaluate_hpoint_comfort(relation_coords)
        comfort["relation_coordinates"] = relation_coords
    else:
        comfort = evaluate_hpoint_comfort(None)
        if hpoint is None:
            comfort["warnings"].append("point H manquant")
        if heel is None:
            comfort["warnings"].append("point talon manquant")
    if heel_heuristic:
        comfort["warnings"].append(
            "point talon heuristique : résultat informatif, non calibré")

    mannequins = [
        {
            "name": obj.Name,
            "resource_id": obj.ResourceId,
            "profile": obj.Percentile,
            "row": obj.Row,
            "side": obj.Side,
            "source_file": obj.ResourcePath,
            "reference_point": obj.ReferencePoint.Name if obj.ReferencePoint else None,
        }
        for obj in find_mannequin_instances(doc)
    ]
    reference_points = [
        {
            "name": obj.Name,
            "kind": obj.PointKind,
            "profile": obj.Percentile,
            "rg": obj.RG,
            "offset_mm": [obj.OffsetX.Value, obj.OffsetY.Value, obj.OffsetZ.Value],
            "source_file": obj.DataFile,
        }
        for obj in find_ergo_offset_points(doc)
    ]
    vision_lines = [
        {
            "name": obj.Name,
            "eye_point": obj.EyePoint.Name if obj.EyePoint else None,
            "angle_down_deg": float(obj.AngleDownDeg),
            "length_mm": obj.Length.Value,
            "angle_source": "USER",
            "normative": False,
        }
        for obj in find_vision_lines(doc)
    ]
    head_envelopes = [
        {"name": obj.Name, "profile": obj.Percentile, "source_file": obj.DataFile}
        for obj in find_ergo_reference_shapes(doc, "HeadEnvelope")
    ]

    scan = scan_ergo_data()
    missing = []
    if hpoint is None:
        missing.append("point H")
    if heel is None:
        missing.append("point talon")
    elif heel_heuristic:
        missing.append("point talon calibré / AA27")
    if not mannequins:
        missing.append("mannequin placé")
    if not reference_points:
        missing.append("points œil/sommet de tête placés")
    if not vision_lines:
        missing.append("lignes de vision utilisateur")
    missing.extend([
        "landmarks articulaires identifiés",
        "angles articulaires validables",
        "volumes segmentaires/alloués",
        "corps mannequins F05 et H95",
    ])

    checks = [
        {"id": "hpoint", "status": "PASS" if hpoint is not None else "MISSING",
         "detail": "source véhicule prioritaire"},
        {"id": "heel_point",
         "status": ("MISSING" if heel is None else
                    "WARNING" if heel_heuristic else "PASS"),
         "detail": "heuristique explicitement marquée" if heel_heuristic else "valeur explicite"},
        {"id": "comfort_relation", "status": comfort["status"],
         "detail": "diagnostic géométrique, repère non certifié"},
        {"id": "mannequin", "status": "PASS" if mannequins else "MISSING",
         "detail": "%d mannequin(s) placé(s)" % len(mannequins)},
        {"id": "vision", "status": "INFORMATIVE" if vision_lines else "MISSING",
         "detail": "angles utilisateur, non normatifs"},
        {"id": "joint_angles", "status": "NOT_AVAILABLE",
         "detail": "aucun mapping de landmarks articulaires vérifié"},
        {"id": "allocated_volumes", "status": "NOT_AVAILABLE",
         "detail": "dossiers ergo_data/volumes vides"},
    ]
    status = "INCOMPLETE" if hpoint is None else "READY_WITH_LIMITATIONS"

    return {
        "schema": SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "generated_utc": _now_utc(),
        "document": {"name": doc.Name, "label": doc.Label},
        "status": status,
        "normative_status": NORMATIVE_STATUS,
        "vehicle": {
            "legacy_name": vehicle.Name if vehicle else None,
            "context": context_snapshot(context) if context else None,
        },
        "occupant": {
            "profile": getattr(ergo, "Percentile", None) if ergo else None,
            "population": getattr(ergo, "Population", "") if ergo else "",
            "row": getattr(ergo, "Row", None) if ergo else None,
            "side": getattr(ergo, "Side", None) if ergo else None,
        },
        "hpoint": {"absolute_mm": hpoint,
                   "source": getattr(ergo, "HPointSource", "UNSET") if ergo else "UNSET"},
        "heel_point": {"absolute_mm": heel, "is_heuristic": heel_heuristic,
                       "source": getattr(ergo, "HeelPointSource", "UNSET") if ergo else "UNSET"},
        "comfort_relation": comfort,
        "mannequins": mannequins,
        "reference_points": reference_points,
        "vision_lines": vision_lines,
        "head_envelopes": head_envelopes,
        "available_reference_points": len(available_eye_points()),
        "ergo_data": {
            "exists": scan["exists"],
            "mannequin_files": sum(len(v) for v in scan["mannequins"].values()),
            "reference_files": sum(len(v) for v in scan["refs"].values()),
            "volume_files": sum(len(v) for v in scan["volumes"].values()),
        },
        "checks": checks,
        "missing_data": list(dict.fromkeys(missing)),
        "warnings": list(dict.fromkeys(comfort["warnings"])),
        "disclaimer": (
            "Bilan technique fondé sur les données locales identifiées. "
            "Aucune conformité SAE, réglementaire ou biomécanique n'est affirmée."
        ),
    }


def validate_report_schema(report: dict) -> list:
    """Retourne les anomalies de schéma sans lever."""
    issues = []
    required = (
        "schema", "schema_version", "document", "status", "normative_status",
        "hpoint", "heel_point", "comfort_relation", "checks", "missing_data",
        "warnings", "disclaimer",
    )
    for key in required:
        if key not in report:
            issues.append("clé manquante : %s" % key)
    if report.get("schema") != SCHEMA_NAME:
        issues.append("schema inattendu")
    if report.get("schema_version") != SCHEMA_VERSION:
        issues.append("version de schema inattendue")
    if report.get("normative_status") != NORMATIVE_STATUS:
        issues.append("normative_status doit rester NOT_ASSESSED")
    return issues


def report_to_html(report: dict) -> str:
    """Rendu HTML autonome, échappé et sans dépendance externe."""
    esc = lambda value: html.escape(str(value if value is not None else "—"))
    rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td></tr>" %
        (esc(item.get("id")), esc(item.get("status")), esc(item.get("detail")))
        for item in report.get("checks", [])
    )
    missing = "".join("<li>%s</li>" % esc(value)
                      for value in report.get("missing_data", [])) or "<li>Aucune</li>"
    warnings = "".join("<li>%s</li>" % esc(value)
                       for value in report.get("warnings", [])) or "<li>Aucun</li>"
    return """<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<title>Bilan ergonomique Automotive</title>
<style>body{font-family:Arial,sans-serif;margin:32px;color:#20242a}
table{border-collapse:collapse;width:100%%}th,td{border:1px solid #bbb;padding:7px;text-align:left}
.warning{background:#fff4d6;padding:12px;border-left:4px solid #d89000}code{background:#eee;padding:2px 4px}</style>
</head><body>
<h1>Bilan ergonomique Automotive</h1>
<p><strong>Document :</strong> %s<br><strong>Généré :</strong> %s<br>
<strong>Statut :</strong> %s<br><strong>Évaluation normative :</strong> %s</p>
<h2>Points principaux</h2>
<p>Point H : <code>%s</code><br>Point talon : <code>%s</code><br>
Talon heuristique : %s<br>Relation de confort : %s</p>
<h2>Contrôles</h2><table><thead><tr><th>Contrôle</th><th>Statut</th><th>Détail</th></tr></thead>
<tbody>%s</tbody></table>
<h2>Données manquantes</h2><ul>%s</ul>
<h2>Avertissements</h2><ul>%s</ul>
<p class="warning"><strong>Limite :</strong> %s</p>
</body></html>""" % (
        esc(report.get("document", {}).get("label")), esc(report.get("generated_utc")),
        esc(report.get("status")), esc(report.get("normative_status")),
        esc(report.get("hpoint", {}).get("absolute_mm")),
        esc(report.get("heel_point", {}).get("absolute_mm")),
        esc(report.get("heel_point", {}).get("is_heuristic")),
        esc(report.get("comfort_relation", {}).get("status")), rows, missing,
        warnings, esc(report.get("disclaimer")),
    )


def default_report_directory() -> str:
    try:
        import FreeCAD as App

        return os.path.join(App.getUserAppDataDir(), "Automotive", "Reports")
    except Exception:
        return os.path.join(tempfile.gettempdir(), "Automotive", "Reports")


def _safe_basename(value: str) -> str:
    cleaned = _SAFE_NAME.sub("_", str(value or "ergonomics_report")).strip("._")
    while ".." in cleaned:
        cleaned = cleaned.replace("..", "_")
    return cleaned or "ergonomics_report"


def _atomic_write(path: str, content: str) -> None:
    folder = os.path.dirname(path)
    fd, temporary = tempfile.mkstemp(prefix=".ergo_report_", dir=folder, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def write_report_bundle(report: dict, folder: str = None, basename: str = None) -> dict:
    """Écrit le même rapport en JSON canonique et HTML autonome."""
    issues = validate_report_schema(report)
    if issues:
        from automotive_core import errors

        raise errors.UserInputError("Rapport invalide : %s" % "; ".join(issues))
    target = os.path.abspath(os.path.expanduser(folder or default_report_directory()))
    os.makedirs(target, exist_ok=True)
    base = _safe_basename(basename or (
        "ergonomics_%s_%s" % (
            report["document"]["name"],
            report["generated_utc"].replace(":", "").replace("+00:00", "Z"),
        )))
    json_path = os.path.join(target, base + ".json")
    html_path = os.path.join(target, base + ".html")
    _atomic_write(json_path, json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    _atomic_write(html_path, report_to_html(report))
    return {"json": json_path, "html": html_path, "schema_version": SCHEMA_VERSION}
