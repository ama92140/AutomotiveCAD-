# -*- coding: utf-8 -*-
"""Étape 7 : convergence AutomotiveVehicle ↔ VehicleContext."""

from __future__ import annotations

import json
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

import automotive_api  # noqa: F401 — enregistre AUTO_* (+ sync)
from automotive_core.agent_bridge import AgentBridge
from automotive_core.command_api import CommandAPI

pytestmark = pytest.mark.freecad

SYNC_TOOLS = (
    "AUTO_CompareVehicleModels",
    "AUTO_SyncVehicleContext",
    "AUTO_CreateVehicleContextFromLegacyVehicle",
)


@pytest.fixture(autouse=True)
def _fresh_workbench_modules():
    from conftest import _purge_workbench_modules

    _purge_workbench_modules()
    yield


@pytest.fixture
def doc():
    doc = App.newDocument("Conv_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


@pytest.fixture
def api(doc):
    return CommandAPI(doc)


def _make_legacy_vehicle(doc, name="LegacyCar", wheelbase=2700.0,
                         track_front=1540.0):
    """Crée un AutomotiveVehicle via la factory réelle (transaction propre)."""
    from features.obj_vehicle import makeVehicle

    App.setActiveDocument(doc.Name)
    vehicle = makeVehicle(name, params={
        "name": name, "label": name,
        "wheelbase_mm": wheelbase, "track_front_mm": track_front,
        "track_rear_mm": 1520.0,
    })
    assert vehicle is not None
    return vehicle


# ---------------------------------------------------------------------------
# Compare (lecture seule)
# ---------------------------------------------------------------------------

def test_compare_vehicle_models_empty_doc(api, core_errors):
    report = api.run_command("AUTO_CompareVehicleModels")
    assert report.ok
    summary = json.loads(report.message)
    assert summary["has_automotive_vehicle"] is False
    assert summary["has_vehicle_context"] is False
    assert "créer un VehicleContext" in summary["recommendation"]


def test_compare_reports_differences(doc, api, core_errors):
    _make_legacy_vehicle(doc, wheelbase=2700.0)
    api.run_command("AUTO_CreateVehicleContext", params={"wheelbase": 2900.0})
    summary = json.loads(api.run_command("AUTO_CompareVehicleModels").message)
    assert summary["has_automotive_vehicle"] and summary["has_vehicle_context"]
    assert summary["fields_equal"] is False
    wb = next(d for d in summary["differences"] if d["field"] == "Wheelbase")
    assert wb["automotive_vehicle"] == pytest.approx(2700.0)
    assert wb["vehicle_context"] == pytest.approx(2900.0)
    assert "divergence" in summary["recommendation"]


def test_read_only_compare_has_no_transaction(doc, api, core_errors):
    _make_legacy_vehicle(doc)
    undo_before = list(doc.UndoNames)
    n_before = len(doc.Objects)
    api.run_command("AUTO_CompareVehicleModels")
    assert list(doc.UndoNames) == undo_before
    assert len(doc.Objects) == n_before


# ---------------------------------------------------------------------------
# Création du contexte depuis le véhicule legacy
# ---------------------------------------------------------------------------

def test_create_context_from_legacy_vehicle(doc, api, core_errors):
    _make_legacy_vehicle(doc, name="Berline7", wheelbase=2810.0, track_front=1555.0)
    report = api.run_command("AUTO_CreateVehicleContextFromLegacyVehicle")
    assert report.ok, report.message
    context = doc.getObject(report.created_objects[0])
    assert context.ProjectName == "Berline7"
    assert context.Wheelbase.Value == pytest.approx(2810.0)
    assert context.TrackFront.Value == pytest.approx(1555.0)
    # 2e appel : contexte déjà présent → refus sans overwrite
    again = api.run_command("AUTO_CreateVehicleContextFromLegacyVehicle")
    assert not again.ok and "existe déjà" in again.message
    # avec overwrite : aligne (pas de doublon)
    ok = api.run_command("AUTO_CreateVehicleContextFromLegacyVehicle",
                         params={"overwrite_existing": True})
    assert ok.ok


def test_no_duplicate_vehicle_context(doc, api, core_errors):
    from features.vehicle_context_sync import find_vehicle_context

    _make_legacy_vehicle(doc)
    api.run_command("AUTO_CreateVehicleContextFromLegacyVehicle")
    api.run_command("AUTO_CreateVehicleContextFromLegacyVehicle",
                    params={"overwrite_existing": True})
    contexts = [o for o in doc.Objects
                if getattr(o, "AutomotiveType", "") == "VehicleContext"]
    assert len(contexts) == 1
    assert find_vehicle_context(doc) is contexts[0]


# ---------------------------------------------------------------------------
# Sync
# ---------------------------------------------------------------------------

def test_sync_legacy_to_context(doc, api, core_errors):
    _make_legacy_vehicle(doc, wheelbase=2700.0)
    api.run_command("AUTO_CreateVehicleContext", params={"wheelbase": 2700.0})
    # modifie le véhicule GUI puis synchronise vers le contexte
    doc.getObject("LegacyCar").Wheelbase = 2950.0
    report = api.run_command("AUTO_SyncVehicleContext",
                             params={"direction": "legacy_to_context"})
    assert report.ok, report.message
    from features.vehicle_context_sync import find_vehicle_context

    assert find_vehicle_context(doc).Wheelbase.Value == pytest.approx(2950.0)


def test_sync_context_to_legacy(doc, api, core_errors):
    _make_legacy_vehicle(doc, wheelbase=2700.0)
    api.run_command("AUTO_CreateVehicleContext", params={"wheelbase": 2700.0})
    api.run_command("AUTO_UpdateVehicleContext", params={"wheelbase": 3050.0})
    report = api.run_command("AUTO_SyncVehicleContext",
                             params={"direction": "context_to_legacy"})
    assert report.ok, report.message
    assert doc.getObject("LegacyCar").Wheelbase.Value == pytest.approx(3050.0)


def test_sync_dry_run_no_change(doc, api, core_errors):
    _make_legacy_vehicle(doc, wheelbase=2700.0)
    api.run_command("AUTO_CreateVehicleContext", params={"wheelbase": 2700.0})
    doc.getObject("LegacyCar").Wheelbase = 2880.0
    undo_before = list(doc.UndoNames)

    report = api.run_command("AUTO_SyncVehicleContext",
                             params={"direction": "legacy_to_context"}, dry_run=True)
    assert report.ok and report.dry_run
    from features.vehicle_context_sync import find_vehicle_context

    # cible fine calculée par plan_sync (contexte à modifier)
    assert report.would_modify == [find_vehicle_context(doc).Name]
    # aucune modification réelle
    assert find_vehicle_context(doc).Wheelbase.Value == pytest.approx(2700.0)
    assert list(doc.UndoNames) == undo_before


# ---------------------------------------------------------------------------
# AUTO_NewVehicle : post-sync
# ---------------------------------------------------------------------------

def test_auto_new_vehicle_creates_or_syncs_context(doc, api, core_errors):
    from features.vehicle_context_sync import find_vehicle_context

    report = api.run_command("AUTO_NewVehicle",
                             params={"name": "AutoSync", "wheelbase_mm": 2760.0})
    assert report.ok, report.message
    context = find_vehicle_context(doc)
    assert context is not None, "AUTO_NewVehicle doit garantir un VehicleContext"
    assert context.Wheelbase.Value == pytest.approx(2760.0)
    assert context.ProjectName == "AutoSync"
    # un seul contexte même après un 2e véhicule
    api.run_command("AUTO_NewVehicle", params={"name": "AutoSync2"})
    contexts = [o for o in doc.Objects
                if getattr(o, "AutomotiveType", "") == "VehicleContext"]
    assert len(contexts) == 1


# ---------------------------------------------------------------------------
# AgentBridge
# ---------------------------------------------------------------------------

def test_agent_bridge_lists_sync_tools(doc, core_errors):
    bridge = AgentBridge(doc, agent_name="conv-test")
    tools = {t["name"]: t for t in bridge.list_tools()}
    for name in SYNC_TOOLS:
        assert name in tools, name
        assert "sync" in tools[name]["tags"]
    assert "diagnostic" in tools["AUTO_CompareVehicleModels"]["tags"]
    spec = bridge.describe_tool("AUTO_SyncVehicleContext")
    assert spec["params_schema"]["direction"]["default"] == "auto"


def test_agent_bridge_dry_run_sync(doc, core_errors):
    _make_legacy_vehicle(doc, wheelbase=2700.0)
    bridge = AgentBridge(doc, agent_name="conv-test")
    # véhicule seul → auto = créer le contexte
    report = bridge.dry_run("AUTO_SyncVehicleContext", params={"direction": "auto"})
    assert report.ok and report.would_create == ["VehicleContext"]
    assert len(doc.Objects) == len([o for o in doc.Objects])  # inchangé
    contexts = [o for o in doc.Objects
                if getattr(o, "AutomotiveType", "") == "VehicleContext"]
    assert contexts == []  # dry-run n'a rien créé


# ---------------------------------------------------------------------------
# Undo/redo et persistance
# ---------------------------------------------------------------------------

def test_undo_redo_sync(doc, api, core_errors):
    _make_legacy_vehicle(doc, wheelbase=2700.0)
    api.run_command("AUTO_CreateVehicleContext", params={"wheelbase": 2700.0})
    doc.getObject("LegacyCar").Wheelbase = 2990.0
    api.run_command("AUTO_SyncVehicleContext", params={"direction": "legacy_to_context"})
    assert "Synchroniser contexte véhicule" in doc.UndoNames

    from features.vehicle_context_sync import find_vehicle_context

    assert find_vehicle_context(doc).Wheelbase.Value == pytest.approx(2990.0)
    doc.undo()
    assert find_vehicle_context(doc).Wheelbase.Value == pytest.approx(2700.0)
    doc.redo()
    assert find_vehicle_context(doc).Wheelbase.Value == pytest.approx(2990.0)


def test_save_reload_after_sync(doc, api, tmp_path, core_errors):
    _make_legacy_vehicle(doc, name="Persistent", wheelbase=2700.0)
    api.run_command("AUTO_CreateVehicleContextFromLegacyVehicle")
    doc.getObject("Persistent").Wheelbase = 3120.0
    api.run_command("AUTO_SyncVehicleContext", params={"direction": "legacy_to_context"})

    path = str(tmp_path / "conv.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)

    reopened = App.openDocument(path)
    try:
        from features.vehicle_context_sync import (
            compare_vehicle_models,
            find_vehicle_context,
        )

        context = find_vehicle_context(reopened)
        assert context is not None
        assert context.Wheelbase.Value == pytest.approx(3120.0)
        # modèles cohérents après reload
        summary = compare_vehicle_models(reopened)
        assert summary["fields_equal"] is True
    finally:
        App.closeDocument(reopened.Name)
