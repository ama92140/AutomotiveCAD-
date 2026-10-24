# -*- coding: utf-8 -*-
"""Étape 8 : ergonomie calibrée à partir de ergo_data (données réelles)."""

from __future__ import annotations

import ast
import json
import os
import sys
import uuid
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (str(REPO_ROOT), str(REPO_ROOT / "AdvancedSurface"),
              str(REPO_ROOT / "Automotive")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import automotive_api  # noqa: F401 — enregistre AUTO_* (+ ergonomie)
from automotive_core import errors
from automotive_core.agent_bridge import AgentBridge
from automotive_core.command_api import CommandAPI

pytestmark = pytest.mark.freecad

ERGO_TOOLS = (
    "AUTO_AuditErgoData", "AUTO_ValidateDriverZoneContract",
    "AUTO_CreateDriverErgonomics",
    "AUTO_CompareErgonomicReferences", "AUTO_SyncDriverHPoint",
    "AUTO_ComputeDriverHeelPoint", "AUTO_SyncDriverHeelPoint",
    "AUTO_ListMannequins", "AUTO_PlaceMannequin",
    "AUTO_DescribeErgonomics", "AUTO_ValidateErgonomics",
)


@pytest.fixture(autouse=True)
def _fresh_workbench_modules():
    from conftest import _purge_workbench_modules

    _purge_workbench_modules()
    yield


@pytest.fixture
def doc():
    doc = App.newDocument("Ergo_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


@pytest.fixture
def api(doc):
    return CommandAPI(doc)


def _legacy_vehicle(doc, hx=1000.0, hy=400.0, hz=280.0):
    from features.obj_vehicle import makeVehicle

    App.setActiveDocument(doc.Name)
    v = makeVehicle("ErgoCar", params={"name": "ErgoCar", "label": "ErgoCar",
                                       "wheelbase_mm": 2700.0})
    v.HxX, v.HxY, v.HxZ = hx, hy, hz
    return v


def _first_mannequin_id():
    from ergonomics.mannequin_catalog import list_mannequins

    mans = list_mannequins()
    return mans[0]["id"] if mans else None


# ---------------------------------------------------------------------------
# ergo_data scan / catalogue (données réelles)
# ---------------------------------------------------------------------------

def test_scan_ergo_data():
    from ergonomics.mannequin_catalog import scan_ergo_data

    scan = scan_ergo_data()
    assert scan["exists"] is True
    # au moins un point de référence H50 réel
    assert "H50" in scan["refs"]
    assert any("SYNTH" in e["file"] for e in scan["refs"]["H50"])


def test_mannequin_catalog_uses_existing_files_only():
    from ergonomics.mannequin_catalog import list_mannequins

    mans = list_mannequins()
    assert mans, "au moins le mannequin corps H50 doit exister"
    for m in mans:
        assert os.path.isfile(m["path"]), m["path"]
        assert m["size"] > 0
    # aucun mannequin corps F05/H95 (dossiers .keep vides dans ce dépôt)
    profiles = {m["profile"] for m in mans}
    assert profiles == {"H50"}


def test_validate_mannequin_step():
    from ergonomics.mannequin_catalog import (
        list_mannequins,
        validate_mannequin_file,
    )

    entry = list_mannequins()[0]
    report = validate_mannequin_file(entry["path"])
    assert report["importable"] is True
    assert report["verts"] > 0
    assert report["bbox"] is not None
    # fichier absent → rapport propre, pas d'exception
    bad = validate_mannequin_file("nonexistent.stp")
    assert bad["importable"] is False and bad["issues"]


# ---------------------------------------------------------------------------
# Point H : comparaison / sync
# ---------------------------------------------------------------------------

def test_compare_hpoints_equal(doc, api, core_errors):
    _legacy_vehicle(doc, hx=1000.0, hy=400.0, hz=280.0)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})
    summary = json.loads(api.run_command("AUTO_CompareErgonomicReferences").message)
    assert summary["has_legacy_vehicle"] and summary["has_driver_hpoint"]
    assert summary["equal_within_tolerance"] is True
    assert summary["distance_mm"] == pytest.approx(0.0, abs=1e-6)


def test_compare_hpoints_difference(doc, api, core_errors):
    _legacy_vehicle(doc, hx=1000.0)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})
    doc.getObject("ErgoCar").HxX = 1080.0  # écart 80 mm
    summary = json.loads(api.run_command("AUTO_CompareErgonomicReferences").message)
    assert summary["equal_within_tolerance"] is False
    assert summary["distance_mm"] == pytest.approx(80.0, abs=1e-3)
    assert "divergence" in summary["recommendation"]


def test_sync_hpoint_vehicle_to_reference(doc, api, core_errors):
    _legacy_vehicle(doc, hx=1010.0, hy=395.0, hz=285.0)
    api.run_command("AUTO_CreateVehicleContext")
    report = api.run_command("AUTO_SyncDriverHPoint",
                             params={"direction": "vehicle_to_reference"})
    assert report.ok, report.message
    from ergonomics.hpoint_calibration import find_driver_hpoint, hpoint_of

    assert hpoint_of(find_driver_hpoint(doc)) == pytest.approx([1010.0, 395.0, 285.0])


def test_sync_hpoint_reference_to_vehicle(doc, api, core_errors):
    _legacy_vehicle(doc, hx=1000.0)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})
    from ergonomics.hpoint_calibration import find_driver_hpoint

    find_driver_hpoint(doc).X = 1123.0  # l'utilisateur déplace la référence
    report = api.run_command("AUTO_SyncDriverHPoint",
                             params={"direction": "reference_to_vehicle"})
    assert report.ok, report.message
    assert doc.getObject("ErgoCar").HxX.Value == pytest.approx(1123.0)


def test_sync_hpoint_dry_run_no_change(doc, api, core_errors):
    _legacy_vehicle(doc, hx=1000.0)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})
    doc.getObject("ErgoCar").HxX = 1200.0
    undo_before = list(doc.UndoNames)

    report = api.run_command("AUTO_SyncDriverHPoint",
                             params={"direction": "vehicle_to_reference"}, dry_run=True)
    assert report.ok and report.dry_run
    from ergonomics.hpoint_calibration import find_driver_hpoint, hpoint_of

    assert report.would_modify == [find_driver_hpoint(doc).Name]
    assert hpoint_of(find_driver_hpoint(doc))[0] == pytest.approx(1000.0)  # inchangé
    assert list(doc.UndoNames) == undo_before


# ---------------------------------------------------------------------------
# Point talon (heuristique marquée)
# ---------------------------------------------------------------------------

def test_compute_heel_point_is_deterministic():
    from ergonomics.heel_point import compute_driver_heel_point

    a = compute_driver_heel_point([1000.0, 400.0, 280.0])
    b = compute_driver_heel_point([1000.0, 400.0, 280.0])
    assert a["point"] == b["point"]


def test_compute_heel_point_reports_source():
    from ergonomics.heel_point import compute_driver_heel_point

    result = compute_driver_heel_point([1000.0, 400.0, 280.0])
    assert set(result) >= {"point", "method", "source_files", "is_heuristic",
                           "warnings", "missing_data"}
    assert result["method"] == "HEURISTIC_HPOINT_OFFSET_MVP"


def test_heel_fallback_is_marked_heuristic(doc, api, core_errors):
    _legacy_vehicle(doc)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_CreateDriverErgonomics")
    report = api.run_command("AUTO_SyncDriverHeelPoint")
    assert report.ok, report.message
    from features.obj_vehicle_references import find_references
    from features.vehicle_ergonomics import get_driver_ergonomics

    assert find_references(doc, ["HeelPoint"])
    ergo = get_driver_ergonomics(doc)
    assert ergo.IsHeelPointHeuristic is True
    assert ergo.HeelPointSource == "HEURISTIC"
    # valeur utilisateur → non heuristique
    doc2 = App.newDocument("HeelUser")
    try:
        a2 = CommandAPI(doc2)
        App.setActiveDocument(doc2.Name)
        from features.obj_vehicle import makeVehicle

        v = makeVehicle("C2", params={"name": "C2"})
        v.HxX, v.HxY, v.HxZ = 1000.0, 400.0, 280.0
        a2.run_command("AUTO_CreateVehicleContext")
        a2.run_command("AUTO_CreateDriverErgonomics")
        a2.run_command("AUTO_SyncDriverHeelPoint", params={"z": 150.0})
        assert get_driver_ergonomics(doc2).HeelPointSource == "USER"
    finally:
        App.closeDocument(doc2.Name)


def test_vdl_anchor_gate_matches_document_without_mutation(doc, api, core_errors):
    _legacy_vehicle(doc, hx=1000.0, hy=400.0, hz=280.0)
    assert api.run_command("AUTO_CreateVehicleContext").ok
    assert api.run_command(
        "AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"}).ok
    assert api.run_command(
        "AUTO_SyncDriverHeelPoint", params={"x": 1350.0, "y": 400.0, "z": 80.0}).ok
    params = {
        "h_x": 1000.0, "h_y": 400.0, "h_z": 280.0,
        "heel_x": 1350.0, "heel_y": 400.0, "heel_z": 80.0,
        "tolerance_mm": 0.001,
    }
    before = [(o.Name, tuple(o.PropertiesList)) for o in doc.Objects]
    undo_before = list(doc.UndoNames)
    dry = api.run_command("AUTO_ValidateDriverZoneContract", params=params, dry_run=True)
    assert dry.ok, dry.message
    executed = api.run_command("AUTO_ValidateDriverZoneContract", params=params)
    assert executed.ok, executed.message
    summary = json.loads(executed.message)
    assert summary["status"] == "MATCH"
    assert summary["mutated"] is False
    assert list(doc.UndoNames) == undo_before
    assert [(o.Name, tuple(o.PropertiesList)) for o in doc.Objects] == before


def test_vdl_anchor_gate_blocks_dry_run_on_divergence(doc, api, core_errors):
    _legacy_vehicle(doc, hx=1000.0, hy=400.0, hz=280.0)
    assert api.run_command("AUTO_CreateVehicleContext").ok
    assert api.run_command(
        "AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"}).ok
    assert api.run_command(
        "AUTO_SyncDriverHeelPoint", params={"x": 1350.0, "y": 400.0, "z": 80.0}).ok
    report = api.run_command(
        "AUTO_ValidateDriverZoneContract",
        params={
            "h_x": 1010.0, "h_y": 400.0, "h_z": 280.0,
            "heel_x": 1350.0, "heel_y": 400.0, "heel_z": 80.0,
            "tolerance_mm": 0.1,
        },
        dry_run=True,
    )
    assert not report.ok
    assert "divergence" in report.message.lower()


# ---------------------------------------------------------------------------
# DriverErgonomics
# ---------------------------------------------------------------------------

def test_create_driver_ergonomics(doc, api, core_errors):
    _legacy_vehicle(doc)
    api.run_command("AUTO_CreateVehicleContext")
    report = api.run_command("AUTO_CreateDriverErgonomics",
                             params={"percentile": "H50", "row": 1, "side": "driver"})
    assert report.ok, report.message
    ergo = doc.getObject(report.created_objects[0])
    assert ergo.Percentile == "H50"
    assert ergo.LegacyVehicle is not None
    # unicité
    again = api.run_command("AUTO_CreateDriverErgonomics")
    assert not again.ok and "existe déjà" in again.message


# ---------------------------------------------------------------------------
# Mannequins
# ---------------------------------------------------------------------------

def test_place_mannequin(doc, api, core_errors):
    rid = _first_mannequin_id()
    assert rid is not None
    _legacy_vehicle(doc, hx=1000.0, hy=400.0, hz=280.0)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})
    report = api.run_command("AUTO_PlaceMannequin", params={"resource_id": rid})
    assert report.ok, report.message
    inst = doc.getObject(report.created_objects[0])
    assert not inst.Shape.isNull()
    # placé sur le point H (origine locale mannequin = point H)
    assert list(inst.Placement.Base) == pytest.approx([1000.0, 400.0, 280.0])


def test_no_duplicate_mannequin_when_replace_false(doc, api, core_errors):
    rid = _first_mannequin_id()
    _legacy_vehicle(doc)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})
    api.run_command("AUTO_PlaceMannequin", params={"resource_id": rid})
    again = api.run_command("AUTO_PlaceMannequin", params={"resource_id": rid})
    assert not again.ok and "déjà placé" in again.message
    from features.vehicle_ergonomics import find_mannequin_instances

    assert len(find_mannequin_instances(doc, rid)) == 1
    # replace_existing=True → toujours 1
    ok = api.run_command("AUTO_PlaceMannequin",
                         params={"resource_id": rid, "replace_existing": True})
    assert ok.ok
    assert len(find_mannequin_instances(doc, rid)) == 1


def test_mannequin_follows_hpoint_recompute(doc, api, core_errors):
    rid = _first_mannequin_id()
    _legacy_vehicle(doc, hx=1000.0, hy=400.0, hz=280.0)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})
    report = api.run_command("AUTO_PlaceMannequin", params={"resource_id": rid})
    inst = doc.getObject(report.created_objects[0])
    # déplacer le point H → le mannequin suit au recompute
    from ergonomics.hpoint_calibration import find_driver_hpoint

    find_driver_hpoint(doc).X = 1150.0
    doc.recompute()
    assert inst.Placement.Base.x == pytest.approx(1150.0)


def test_mannequin_save_reload(doc, api, tmp_path, core_errors):
    rid = _first_mannequin_id()
    _legacy_vehicle(doc)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})
    report = api.run_command("AUTO_PlaceMannequin", params={"resource_id": rid})
    inst_name = report.created_objects[0]
    path = str(tmp_path / "ergo.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)

    reopened = App.openDocument(path)
    try:
        inst = reopened.getObject(inst_name)
        assert inst is not None
        assert type(inst.Proxy).__name__ == "MannequinInstanceProxy"
        assert not inst.Shape.isNull()  # géométrie stockée, pas de ré-import
    finally:
        App.closeDocument(reopened.Name)


# ---------------------------------------------------------------------------
# Undo/redo, describe, validate
# ---------------------------------------------------------------------------

def test_ergonomics_undo_redo(doc, api, core_errors):
    _legacy_vehicle(doc)
    api.run_command("AUTO_CreateVehicleContext")
    report = api.run_command("AUTO_CreateDriverErgonomics")
    name = report.created_objects[0]
    assert "Créer ergonomie conducteur" in doc.UndoNames
    doc.undo()
    assert doc.getObject(name) is None
    doc.redo()
    assert doc.getObject(name) is not None


def test_describe_ergonomics_read_only(doc, api, core_errors):
    _legacy_vehicle(doc)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_CreateDriverErgonomics")
    undo_before = list(doc.UndoNames)
    report = api.run_command("AUTO_DescribeErgonomics")
    assert report.ok
    summary = json.loads(report.message)
    assert summary["has_driver_ergonomics"] is True
    assert summary["percentile"] == "H50"
    assert list(doc.UndoNames) == undo_before  # aucune transaction


def test_validate_ergonomics_incomplete_data(doc, api, core_errors):
    # document vide : validation INCOMPLETE, pas d'exception
    report = api.run_command("AUTO_ValidateErgonomics")
    assert report.ok
    summary = json.loads(report.message)
    assert summary["status"] in ("INCOMPLETE", "WARNING", "INVALID")
    assert "aucun point H" in summary["missing_data"]
    assert "conformité" in summary["disclaimer"]


# ---------------------------------------------------------------------------
# AgentBridge
# ---------------------------------------------------------------------------

def test_agent_bridge_lists_ergonomics_tools(doc, core_errors):
    bridge = AgentBridge(doc, agent_name="ergo-test")
    tools = {t["name"]: t for t in bridge.list_tools()}
    for name in ERGO_TOOLS:
        assert name in tools, name
        assert "ergonomics" in tools[name]["tags"]
    assert "heel" in tools["AUTO_ComputeDriverHeelPoint"]["tags"]
    assert "hpoint" in tools["AUTO_SyncDriverHPoint"]["tags"]
    # la description du talon signale le fallback heuristique
    assert "HEURISTIQUE" in tools["AUTO_ComputeDriverHeelPoint"]["description"].upper()


def test_agent_bridge_dry_run_place_mannequin(doc, core_errors):
    rid = _first_mannequin_id()
    _legacy_vehicle(doc)
    bridge = AgentBridge(doc, agent_name="ergo-test")
    bridge.execute("AUTO_CreateVehicleContext")
    bridge.execute("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})
    n_before = len(doc.Objects)
    report = bridge.dry_run("AUTO_PlaceMannequin", params={"resource_id": rid})
    assert report.ok and report.dry_run
    assert report.would_create == ["Mannequin"]
    assert len(doc.Objects) == n_before  # rien créé


def test_missing_resource_returns_typed_error(doc, api, core_errors):
    _legacy_vehicle(doc)
    api.run_command("AUTO_CreateVehicleContext")
    api.run_command("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})
    report = api.run_command("AUTO_PlaceMannequin",
                             params={"resource_id": "H50/Inexistant"})
    assert not report.ok
    assert "inconnu" in report.message.lower()
    assert len([o for o in doc.Objects
                if getattr(o, "AutomotiveType", "") == "MannequinInstance"]) == 0


# ---------------------------------------------------------------------------
# Règle d'architecture
# ---------------------------------------------------------------------------

def test_no_FreeCADGui_import_in_ergonomics_core():
    import ergonomics

    forbidden = {"FreeCADGui", "PySide", "PySide2", "PySide6", "Qt",
                 "shiboken2", "shiboken6"}
    package_dir = os.path.dirname(os.path.abspath(ergonomics.__file__))
    checked = 0
    for dirpath, _dirs, files in os.walk(package_dir):
        for filename in files:
            if not filename.endswith(".py"):
                continue
            path = os.path.join(dirpath, filename)
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), filename=path)
            for node in ast.walk(tree):
                roots = []
                if isinstance(node, ast.Import):
                    roots = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    roots = [node.module.split(".")[0]]
                bad = set(roots) & forbidden
                assert not bad, "%s importe %s" % (path, bad)
            checked += 1
    assert checked >= 4  # __init__, ergo_paths, mannequin_catalog,
    #                      hpoint_calibration, heel_point
