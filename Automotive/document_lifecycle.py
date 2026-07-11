# -*- coding: utf-8 -*-
"""Cycle de vie des documents Automotive : audit, migration et récupération.

Les fonctions d'audit et de planification sont strictement en lecture seule.
``migrate_document_in_place`` est un builder pur : l'appelant doit l'exécuter
dans une transaction FreeCAD. Les copies de récupération restent locales et
n'incluent jamais le nom du projet dans leur nom ou leur manifeste.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import uuid


CURRENT_DOCUMENT_SCHEMA = 1
CURRENT_VEHICLE_PROTOCOL = 11
DOCUMENT_INFO_TYPE = "DocumentInfo"
DOCUMENT_INFO_NAME = "AutomotiveDocumentInfo"
DOCUMENT_INFO_PROPERTIES = {
    "AutomotiveType", "SchemaVersion", "DocumentUUID", "AppVersion",
    "CreatedUTC", "LastMigratedUTC", "MigrationHistory",
}


def _utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _objects_of_type(doc, automotive_type):
    if doc is None:
        return []
    return [obj for obj in doc.Objects
            if str(getattr(obj, "AutomotiveType", "")) == automotive_type]


def document_infos(doc):
    return _objects_of_type(doc, DOCUMENT_INFO_TYPE)


def automotive_vehicles(doc):
    return _objects_of_type(doc, "Vehicle")


def _int_property(obj, name):
    if name not in getattr(obj, "PropertiesList", []):
        return None
    try:
        return int(getattr(obj, name))
    except (TypeError, ValueError):
        return None


def audit_document_health(doc):
    """Retourne un diagnostic JSON-safe sans toucher au document."""
    if doc is None:
        return {
            "status": "INVALID", "compatible": False,
            "current_schema": CURRENT_DOCUMENT_SCHEMA,
            "issues": ["Aucun document"], "warnings": [], "counts": {},
        }

    infos = document_infos(doc)
    vehicles = automotive_vehicles(doc)
    contexts = _objects_of_type(doc, "VehicleContext")
    issues = []
    warnings = []
    needs_migration = False
    incompatible = False

    if len(infos) > 1:
        issues.append("Plusieurs AutomotiveDocumentInfo sont présents")
    elif not infos:
        needs_migration = True
        warnings.append("Métadonnées de schéma absentes")
    else:
        version = _int_property(infos[0], "SchemaVersion")
        missing = DOCUMENT_INFO_PROPERTIES.difference(infos[0].PropertiesList)
        if missing:
            needs_migration = True
            warnings.append("Métadonnées incomplètes : %s" % ", ".join(sorted(missing)))
        if version is None or version < CURRENT_DOCUMENT_SCHEMA:
            needs_migration = True
            warnings.append("Schéma de document ancien ou non versionné")
        elif version > CURRENT_DOCUMENT_SCHEMA:
            incompatible = True
            issues.append("Schéma de document plus récent que cette application")

    if len(contexts) > 1:
        issues.append("Plusieurs VehicleContext sont présents")

    for vehicle in vehicles:
        version = _int_property(vehicle, "ProtocolVersion")
        if version is None or version < CURRENT_VEHICLE_PROTOCOL:
            needs_migration = True
            warnings.append("Véhicule %s : protocole ancien ou absent" % vehicle.Name)
        elif version > CURRENT_VEHICLE_PROTOCOL:
            incompatible = True
            issues.append("Véhicule %s : protocole futur non pris en charge" % vehicle.Name)

    invalid = bool(issues) and not incompatible
    if incompatible:
        status = "INCOMPATIBLE"
    elif invalid:
        status = "INVALID"
    elif needs_migration:
        status = "NEEDS_MIGRATION"
    else:
        status = "HEALTHY"
    return {
        "status": status,
        "compatible": not incompatible,
        "current_schema": CURRENT_DOCUMENT_SCHEMA,
        "document_schema": (_int_property(infos[0], "SchemaVersion")
                            if len(infos) == 1 else None),
        "vehicle_protocol": CURRENT_VEHICLE_PROTOCOL,
        "issues": issues,
        "warnings": warnings,
        "counts": {
            "document_info": len(infos),
            "vehicles": len(vehicles),
            "vehicle_contexts": len(contexts),
        },
    }


def plan_document_migration(doc):
    """Plan déterministe et en lecture seule."""
    audit = audit_document_health(doc)
    actions = []
    if audit["status"] in ("INCOMPATIBLE", "INVALID"):
        return {"can_migrate": False, "actions": [], "audit": audit}
    infos = document_infos(doc)
    if not infos:
        actions.append("create_document_info")
    elif (DOCUMENT_INFO_PROPERTIES.difference(infos[0].PropertiesList)
          or (_int_property(infos[0], "SchemaVersion") or 0) < CURRENT_DOCUMENT_SCHEMA):
        actions.append("upgrade_document_schema")
    for vehicle in automotive_vehicles(doc):
        if (_int_property(vehicle, "ProtocolVersion") or 0) < CURRENT_VEHICLE_PROTOCOL:
            actions.append("upgrade_vehicle:%s" % vehicle.Name)
    return {"can_migrate": True, "actions": actions, "audit": audit}


def _add_property(obj, prop_type, name, group, description):
    if name not in obj.PropertiesList:
        obj.addProperty(prop_type, name, group, description)


def _ensure_document_info_schema(obj, document_uuid=None):
    """Ajoute les champs absents sans écraser les métadonnées existantes."""
    _add_property(obj, "App::PropertyString", "AutomotiveType", "Automotive", "Type interne")
    _add_property(obj, "App::PropertyInteger", "SchemaVersion", "Automotive", "Version du schéma document")
    _add_property(obj, "App::PropertyString", "DocumentUUID", "Automotive", "Identifiant anonyme stable")
    _add_property(obj, "App::PropertyString", "AppVersion", "Automotive", "Version ayant effectué la migration")
    _add_property(obj, "App::PropertyString", "CreatedUTC", "Automotive", "Création des métadonnées")
    _add_property(obj, "App::PropertyString", "LastMigratedUTC", "Automotive", "Dernière migration")
    _add_property(obj, "App::PropertyStringList", "MigrationHistory", "Automotive", "Historique des migrations")
    now = _utc_now()
    obj.AutomotiveType = DOCUMENT_INFO_TYPE
    if not str(getattr(obj, "DocumentUUID", "")):
        obj.DocumentUUID = document_uuid or uuid.uuid4().hex
    if not str(getattr(obj, "CreatedUTC", "")):
        obj.CreatedUTC = now
    if not str(getattr(obj, "AppVersion", "")):
        obj.AppVersion = "0.1.0"
    return obj


def make_document_info(doc, document_uuid=None):
    """Crée l'unique objet de métadonnées (builder, sans transaction)."""
    if document_infos(doc):
        raise RuntimeError("AutomotiveDocumentInfo existe déjà")
    obj = doc.addObject("App::FeaturePython", DOCUMENT_INFO_NAME)
    _ensure_document_info_schema(obj, document_uuid=document_uuid)
    now = _utc_now()
    obj.SchemaVersion = CURRENT_DOCUMENT_SCHEMA
    obj.AppVersion = "0.1.0"
    obj.LastMigratedUTC = now
    obj.MigrationHistory = ["document:0->%d@%s" % (CURRENT_DOCUMENT_SCHEMA, now)]
    obj.Label = "Informations document Automotive"
    for prop in ("AutomotiveType", "SchemaVersion", "DocumentUUID", "CreatedUTC"):
        try:
            obj.setEditorMode(prop, 1)
        except Exception:
            pass
    return obj


def _capture_existing_values(obj):
    """Capture légère des propriétés que ensure_vehicle_schema peut normaliser."""
    captured = {}
    for name in list(getattr(obj, "PropertiesList", [])):
        try:
            value = getattr(obj, name)
            if hasattr(value, "UserString"):
                value = value.UserString
            elif hasattr(value, "x") and hasattr(value, "y") and hasattr(value, "z"):
                value = (float(value.x), float(value.y), float(value.z))
            elif isinstance(value, list):
                value = list(value)
            captured[name] = value
        except Exception:
            pass
    return captured


def _restore_existing_values(obj, captured):
    import FreeCAD

    for name, value in captured.items():
        if name in ("ProtocolVersion", "AutomotiveType"):
            continue
        try:
            if isinstance(value, tuple) and len(value) == 3:
                value = FreeCAD.Vector(*value)
            setattr(obj, name, value)
        except Exception:
            # Certaines propriétés dérivées/Link sont volontairement en lecture seule.
            pass


def migrate_document_in_place(doc):
    """Applique le plan courant. À appeler uniquement sous transaction."""
    plan = plan_document_migration(doc)
    if not plan["can_migrate"]:
        raise RuntimeError("Migration refusée : %s" % "; ".join(plan["audit"]["issues"]))
    if not plan["actions"]:
        return []

    changed = []
    infos = document_infos(doc)
    if not infos:
        info = make_document_info(doc)
        changed.append(info)
    else:
        info = infos[0]
        old = _int_property(info, "SchemaVersion") or 0
        metadata_incomplete = bool(DOCUMENT_INFO_PROPERTIES.difference(info.PropertiesList))
        if old < CURRENT_DOCUMENT_SCHEMA or metadata_incomplete:
            now = _utc_now()
            _ensure_document_info_schema(info)
            info.SchemaVersion = CURRENT_DOCUMENT_SCHEMA
            info.AppVersion = "0.1.0"
            info.LastMigratedUTC = now
            history = list(getattr(info, "MigrationHistory", []))
            history.append("document:%d->%d@%s" % (old, CURRENT_DOCUMENT_SCHEMA, now))
            info.MigrationHistory = history
            changed.append(info)

    from features.obj_vehicle import ensure_vehicle_schema

    for vehicle in automotive_vehicles(doc):
        old = _int_property(vehicle, "ProtocolVersion") or 0
        if old >= CURRENT_VEHICLE_PROTOCOL:
            continue
        captured = _capture_existing_values(vehicle)
        ensure_vehicle_schema(vehicle)
        _restore_existing_values(vehicle, captured)
        vehicle.AutomotiveType = "Vehicle"
        vehicle.ProtocolVersion = CURRENT_VEHICLE_PROTOCOL
        changed.append(vehicle)
        history = list(getattr(info, "MigrationHistory", []))
        history.append("vehicle:%d->%d@%s" % (old, CURRENT_VEHICLE_PROTOCOL, _utc_now()))
        info.MigrationHistory = history
        info.LastMigratedUTC = _utc_now()
        if info not in changed:
            changed.append(info)
    return changed


def default_recovery_directory():
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "FreeCAD" / "v1-1" / "AutomotiveCAD" / "recovery"
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "FreeCAD" / "AutomotiveCAD" / "recovery"


def create_recovery_snapshot(doc, directory=None):
    """Écrit une FCStd + manifeste SHA-256, sans modifier le document."""
    if doc is None:
        raise RuntimeError("Aucun document à sauvegarder")
    save_copy = getattr(doc, "saveCopy", None)
    if not callable(save_copy):
        raise RuntimeError("Cette version de FreeCAD ne fournit pas Document.saveCopy")
    folder = Path(directory).expanduser() if directory else default_recovery_directory()
    folder.mkdir(parents=True, exist_ok=True)
    recovery_id = uuid.uuid4().hex
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = folder / ("automotive-recovery-%s-%s.FCStd" % (stamp, recovery_id[:12]))
    result = save_copy(str(path))
    if result is False or not path.is_file():
        raise RuntimeError("FreeCAD n'a pas créé la copie de récupération")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    audit = audit_document_health(doc)
    manifest = {
        "format": "automotive-recovery-v1",
        "recovery_id": recovery_id,
        "created_utc": _utc_now(),
        "sha256": digest,
        "size_bytes": path.stat().st_size,
        "document_schema": audit.get("document_schema"),
        "vehicle_protocol": CURRENT_VEHICLE_PROTOCOL,
        "file": path.name,
    }
    manifest_path = path.with_suffix(path.suffix + ".json")
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return {"path": str(path), "manifest_path": str(manifest_path), **manifest}
