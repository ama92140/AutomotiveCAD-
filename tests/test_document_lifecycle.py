# -*- coding: utf-8 -*-
"""Étape 17 : santé, récupération et migration des documents Automotive."""

from __future__ import annotations

import ast
import hashlib
import json
import sys
import uuid
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (str(REPO_ROOT), str(REPO_ROOT / "Automotive"),
              str(REPO_ROOT / "AutomotiveCore")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import automotive_api  # noqa: F401
from automotive_core.command_api import CommandAPI
from automotive_core.transactions import TransactionGuard
from document_lifecycle import (
    CURRENT_DOCUMENT_SCHEMA,
    CURRENT_VEHICLE_PROTOCOL,
    audit_document_health,
    create_recovery_snapshot,
    document_infos,
    make_document_info,
    migrate_document_in_place,
    plan_document_migration,
)
from features.obj_vehicle import ensure_vehicle_schema

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    document = App.newDocument("Lifecycle_%s" % uuid.uuid4().hex[:8])
    yield document
    App.closeDocument(document.Name)


def _vehicle(doc, protocol=CURRENT_VEHICLE_PROTOCOL):
    obj = doc.addObject("App::FeaturePython", "Vehicle")
    ensure_vehicle_schema(obj)
    obj.AutomotiveType = "Vehicle"
    obj.ProtocolVersion = protocol
    return obj


def test_new_document_requires_metadata_migration_without_mutation(doc):
    before = [obj.Name for obj in doc.Objects]
    audit = audit_document_health(doc)
    assert audit["status"] == "NEEDS_MIGRATION"
    assert audit["counts"]["document_info"] == 0
    assert [obj.Name for obj in doc.Objects] == before


def test_migration_creates_current_document_info(doc):
    with TransactionGuard(doc, "test migration") as guard:
        changed = migrate_document_in_place(doc)
    assert not guard.failed and len(changed) == 1
    info = document_infos(doc)[0]
    assert info.SchemaVersion == CURRENT_DOCUMENT_SCHEMA
    assert len(info.DocumentUUID) == 32
    assert audit_document_health(doc)["status"] == "HEALTHY"


def test_legacy_vehicle_is_upgraded_and_existing_zeroes_are_preserved(doc):
    vehicle = _vehicle(doc, 9)
    vehicle.Assiette = 0.0
    vehicle.HxX = 987.5
    with TransactionGuard(doc, "test migration") as guard:
        changed = migrate_document_in_place(doc)
    assert not guard.failed and vehicle in changed
    assert vehicle.ProtocolVersion == CURRENT_VEHICLE_PROTOCOL
    assert float(vehicle.Assiette) == 0.0
    assert float(vehicle.HxX.Value) == pytest.approx(987.5)


def test_unversioned_vehicle_receives_missing_schema_properties(doc):
    vehicle = doc.addObject("App::FeaturePython", "LegacyVehicle")
    vehicle.addProperty("App::PropertyString", "AutomotiveType", "Automotive")
    vehicle.AutomotiveType = "Vehicle"
    vehicle.addProperty("App::PropertyFloat", "Assiette", "Geometry")
    vehicle.Assiette = 0.0
    with TransactionGuard(doc, "test migration") as guard:
        migrate_document_in_place(doc)
    assert not guard.failed
    assert vehicle.ProtocolVersion == CURRENT_VEHICLE_PROTOCOL
    assert "Wheelbase" in vehicle.PropertiesList
    assert float(vehicle.Assiette) == 0.0


def test_migration_is_idempotent(doc):
    _vehicle(doc, 9)
    with TransactionGuard(doc, "first"):
        migrate_document_in_place(doc)
    info = document_infos(doc)[0]
    history = list(info.MigrationHistory)
    plan = plan_document_migration(doc)
    assert plan["actions"] == []
    with TransactionGuard(doc, "second"):
        changed = migrate_document_in_place(doc)
    assert changed == []
    assert list(info.MigrationHistory) == history


def test_future_document_schema_is_refused_without_downgrade(doc):
    info = make_document_info(doc)
    info.SchemaVersion = CURRENT_DOCUMENT_SCHEMA + 1
    audit = audit_document_health(doc)
    assert audit["status"] == "INCOMPATIBLE" and not audit["compatible"]
    assert not plan_document_migration(doc)["can_migrate"]
    with TransactionGuard(doc, "future") as guard:
        migrate_document_in_place(doc)
    assert guard.failed
    assert info.SchemaVersion == CURRENT_DOCUMENT_SCHEMA + 1


def test_future_vehicle_protocol_is_refused(doc):
    vehicle = _vehicle(doc, CURRENT_VEHICLE_PROTOCOL + 1)
    make_document_info(doc)
    assert audit_document_health(doc)["status"] == "INCOMPATIBLE"
    assert not plan_document_migration(doc)["can_migrate"]
    assert vehicle.ProtocolVersion == CURRENT_VEHICLE_PROTOCOL + 1


def test_duplicate_document_info_is_invalid(doc):
    make_document_info(doc)
    duplicate = doc.addObject("App::FeaturePython", "AutomotiveDocumentInfoDuplicate")
    duplicate.addProperty("App::PropertyString", "AutomotiveType", "Automotive")
    duplicate.AutomotiveType = "DocumentInfo"
    assert audit_document_health(doc)["status"] == "INVALID"


def test_duplicate_vehicle_context_is_invalid(doc):
    make_document_info(doc)
    for index in range(2):
        obj = doc.addObject("App::FeaturePython", "Context%d" % index)
        obj.addProperty("App::PropertyString", "AutomotiveType", "Automotive")
        obj.AutomotiveType = "VehicleContext"
    assert audit_document_health(doc)["status"] == "INVALID"


def test_recovery_snapshot_has_anonymous_name_and_verified_manifest(doc, tmp_path):
    secret = doc.addObject("App::FeaturePython", "ClientSecretProject")
    secret.addProperty("App::PropertyString", "AutomotiveType", "Automotive")
    secret.AutomotiveType = "Test"
    doc.recompute()
    result = create_recovery_snapshot(doc, tmp_path)
    path = Path(result["path"])
    manifest_path = Path(result["manifest_path"])
    assert path.is_file() and manifest_path.is_file()
    assert doc.Name not in path.name and "ClientSecretProject" not in path.name
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert "document_name" not in manifest and "project_name" not in manifest


def test_recovery_snapshot_reopens(doc, tmp_path):
    _vehicle(doc, 9)
    result = create_recovery_snapshot(doc, tmp_path)
    reopened = App.openDocument(result["path"])
    try:
        assert reopened.getObject("Vehicle") is not None
    finally:
        App.closeDocument(reopened.Name)


def test_command_api_exposes_audit_snapshot_and_migration(doc, tmp_path):
    names = {tool["name"] for tool in CommandAPI(doc).list_tools()}
    assert {"AUTO_AuditDocumentHealth", "AUTO_CreateRecoverySnapshot",
            "AUTO_MigrateDocumentSchema"}.issubset(names)
    audit = CommandAPI(doc).run_command("AUTO_AuditDocumentHealth")
    assert audit.ok and json.loads(audit.message)["status"] == "NEEDS_MIGRATION"
    migrated = CommandAPI(doc).run_command(
        "AUTO_MigrateDocumentSchema",
        {"create_snapshot": True, "recovery_directory": str(tmp_path)})
    assert migrated.ok and audit_document_health(doc)["status"] == "HEALTHY"
    snapshots = list(tmp_path.glob("*.FCStd"))
    assert len(snapshots) == 1
    recovery = App.openDocument(str(snapshots[0]))
    try:
        # La copie précède bien toute création de métadonnées de migration.
        assert not document_infos(recovery)
    finally:
        App.closeDocument(recovery.Name)


def test_command_dry_run_predicts_without_writing_or_modifying(doc, tmp_path):
    report = CommandAPI(doc).run_command(
        "AUTO_MigrateDocumentSchema",
        {"create_snapshot": True, "recovery_directory": str(tmp_path)},
        dry_run=True)
    assert report.ok and report.would_create == ["AutomotiveDocumentInfo"]
    assert not document_infos(doc) and not list(tmp_path.iterdir())


def test_migration_is_undoable_and_redoable(doc):
    doc.UndoMode = 1
    _vehicle(doc, 9)
    result = CommandAPI(doc).run_command(
        "AUTO_MigrateDocumentSchema", {"create_snapshot": False})
    assert result.ok and document_infos(doc)
    doc.undo()
    assert not document_infos(doc)
    doc.redo()
    assert document_infos(doc)[0].SchemaVersion == CURRENT_DOCUMENT_SCHEMA


def test_saved_migrated_document_remains_healthy(doc, tmp_path):
    _vehicle(doc, 9)
    with TransactionGuard(doc, "migration"):
        migrate_document_in_place(doc)
    path = tmp_path / "migrated.FCStd"
    doc.saveCopy(str(path))
    reopened = App.openDocument(str(path))
    try:
        assert audit_document_health(reopened)["status"] == "HEALTHY"
    finally:
        App.closeDocument(reopened.Name)


def test_lifecycle_modules_do_not_import_gui_or_network():
    for name in ("document_lifecycle.py", "document_lifecycle_api.py"):
        tree = ast.parse((REPO_ROOT / "Automotive" / name).read_text(encoding="utf-8"))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        assert not {"FreeCADGui", "requests", "urllib", "http", "socket"}.intersection(imports)
