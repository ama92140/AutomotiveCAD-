# -*- coding: utf-8 -*-
"""Étape 6 : Vehicle Architecture Tools MVP.

VehicleContext, références paramétriques (axes/plans/roues), points de
package MVP, exposition AgentBridge, dry-run, undo/redo, persistance.
"""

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

import automotive_api  # noqa: F401 — enregistre AUTO_* (+ architecture véhicule)
from automotive_core import errors
from automotive_core.agent_bridge import AgentBridge
from automotive_core.command_api import CommandAPI

pytestmark = pytest.mark.freecad

VEHICLE_TOOLS = (
    "AUTO_CreateVehicleContext",
    "AUTO_UpdateVehicleContext",
    "AUTO_CreateVehicleReferences",
    "AUTO_CreateWheelReferences",
    "AUTO_CreateDriverHPoint",
    "AUTO_CreateDriverHeelPoint",
    "AUTO_DescribeVehicleArchitecture",
)


@pytest.fixture(autouse=True)
def _fresh_workbench_modules():
    from conftest import _purge_workbench_modules

    _purge_workbench_modules()
    yield


@pytest.fixture
def doc():
    doc = App.newDocument("VehArch_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


@pytest.fixture
def api(doc):
    return CommandAPI(doc)


def _create_context(api, **overrides):
    params = {"project_name": "TestArchi", "wheelbase": 2700.0}
    params.update(overrides)
    report = api.run_command("AUTO_CreateVehicleContext", params=params)
    assert report.ok, report.message
    return report.created_objects[0]


# ---------------------------------------------------------------------------
# VehicleContext
# ---------------------------------------------------------------------------

def test_create_vehicle_context(doc, api, core_errors):
    name = _create_context(api, vehicle_code="VX-01", track_front=1560.0)
    context = doc.getObject(name)
    assert context.ProjectName == "TestArchi"
    assert context.VehicleCode == "VX-01"
    assert context.Wheelbase.Value == pytest.approx(2700.0)
    assert context.TrackFront.Value == pytest.approx(1560.0)
    assert context.TrackRear.Value == pytest.approx(1520.0)  # défaut
    assert "essieu arrière" in context.OriginConvention
    assert "ISO 4130" in context.AxisConvention
    # unicité : une 2e création est refusée proprement
    again = api.run_command("AUTO_CreateVehicleContext")
    assert not again.ok and "existe déjà" in again.message


def test_vehicle_context_persistence(doc, api, tmp_path, core_errors):
    name = _create_context(api, wheelbase=2850.0)
    path = str(tmp_path / "context.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)

    reopened = App.openDocument(path)
    try:
        context = reopened.getObject(name)
        assert context is not None
        assert type(context.Proxy).__name__ == "VehicleContextProxy"
        assert context.Wheelbase.Value == pytest.approx(2850.0)
        assert context.AutomotiveType == "VehicleContext"
    finally:
        App.closeDocument(reopened.Name)


def test_update_vehicle_context(doc, api, core_errors):
    name = _create_context(api)
    report = api.run_command("AUTO_UpdateVehicleContext",
                             params={"wheelbase": 2950.0, "vehicle_code": "VX-02"})
    assert report.ok, report.message
    assert report.created_objects == []
    assert name in report.modified_objects
    context = doc.getObject(name)
    assert context.Wheelbase.Value == pytest.approx(2950.0)
    assert context.VehicleCode == "VX-02"
    assert context.TrackFront.Value == pytest.approx(1540.0)  # non touché

    empty = api.run_command("AUTO_UpdateVehicleContext", params={})
    assert not empty.ok and "aucun paramètre" in empty.message


# ---------------------------------------------------------------------------
# Références et roues
# ---------------------------------------------------------------------------

def test_create_vehicle_references(doc, api, core_errors):
    _create_context(api)
    report = api.run_command("AUTO_CreateVehicleReferences")
    assert report.ok, report.message
    # 7 références + le groupe conteneur créé à la volée (même transaction)
    created = set(report.created_objects)
    assert {"VehicleAxisX", "VehicleAxisY", "VehicleAxisZ", "PlaneY0",
            "PlaneGround", "PlaneFrontAxle", "PlaneRearAxle"} <= created
    assert created - {"VehicleAxisX", "VehicleAxisY", "VehicleAxisZ", "PlaneY0",
                      "PlaneGround", "PlaneFrontAxle", "PlaneRearAxle",
                      "VehicleArchitecture"} == set()
    for name in ("VehicleAxisX", "PlaneY0", "PlaneFrontAxle", "PlaneRearAxle"):
        obj = doc.getObject(name)
        assert obj is not None and not obj.Shape.isNull(), name
    # plan essieu avant à X = empattement (convention ISO 4130 : X=0 arrière)
    front_plane = doc.getObject("PlaneFrontAxle")
    assert front_plane.Shape.BoundBox.XMin == pytest.approx(2700.0, abs=1e-6)
    # sans contexte : refus propre
    empty_doc = App.newDocument("SansContexte")
    try:
        refused = CommandAPI(empty_doc).run_command("AUTO_CreateVehicleReferences")
        assert not refused.ok and "VehicleContext" in refused.message
    finally:
        App.closeDocument(empty_doc.Name)


def test_create_wheel_references(doc, api, core_errors):
    _create_context(api)
    report = api.run_command("AUTO_CreateWheelReferences")
    assert report.ok, report.message
    wheels = {"WheelFL", "WheelFR", "WheelRL", "WheelRR"}
    created = set(report.created_objects)
    assert wheels <= created
    assert created - wheels - {"VehicleArchitecture"} == set()
    wheel = doc.getObject("WheelFL")
    assert wheel.Shape.isValid()
    center = wheel.Shape.BoundBox.Center
    assert center.x == pytest.approx(2700.0, abs=1e-6)   # essieu avant
    assert center.y == pytest.approx(770.0, abs=1e-6)     # +voie/2 (gauche)
    assert center.z == pytest.approx(340.0, abs=1e-6)     # rayon


def test_wheel_positions_from_context(doc, api, core_errors):
    _create_context(api)
    api.run_command("AUTO_CreateWheelReferences")
    report = api.run_command("AUTO_UpdateVehicleContext",
                             params={"wheelbase": 3000.0, "track_front": 1600.0})
    assert report.ok
    doc.recompute()
    front_left = doc.getObject("WheelFL")
    center = front_left.Shape.BoundBox.Center
    assert center.x == pytest.approx(3000.0, abs=1e-6)  # suit l'empattement
    assert center.y == pytest.approx(800.0, abs=1e-6)   # suit la voie
    rear_left = doc.getObject("WheelRL")
    assert rear_left.Shape.BoundBox.Center.x == pytest.approx(0.0, abs=1e-6)


# ---------------------------------------------------------------------------
# Points de package MVP
# ---------------------------------------------------------------------------

def test_create_driver_hpoint(doc, api, core_errors):
    _create_context(api, wheelbase=2700.0)
    report = api.run_command("AUTO_CreateDriverHPoint")
    assert report.ok, report.message
    point = doc.getObject("DriverHPoint")
    assert point.PointKind == "HPoint"
    assert point.X.Value == pytest.approx(0.48 * 2700.0, abs=0.2)
    assert point.Y.Value == pytest.approx(370.0)
    assert point.Z.Value == pytest.approx(550.0)
    assert point.Shape.ShapeType == "Vertex"
    # surcharge partielle des défauts
    override = api.run_command("AUTO_CreateDriverHPoint", params={"z": 600.0})
    assert not override.ok  # existe déjà → refus propre
    assert "existe déjà" in override.message


def test_create_driver_heel_point(doc, api, core_errors):
    _create_context(api, wheelbase=2700.0)
    report = api.run_command("AUTO_CreateDriverHeelPoint", params={"y": 310.0})
    assert report.ok, report.message
    point = doc.getObject("DriverHeelPoint")
    assert point.PointKind == "HeelPoint"
    assert point.X.Value == pytest.approx(0.48 * 2700.0 + 350.0, abs=0.2)
    assert point.Y.Value == pytest.approx(310.0)  # surchargé
    assert point.Z.Value == pytest.approx(130.0)  # défaut MVP


# ---------------------------------------------------------------------------
# Description lecture seule
# ---------------------------------------------------------------------------

def test_describe_vehicle_architecture(doc, api, core_errors):
    _create_context(api, project_name="Berline D")
    api.run_command("AUTO_CreateWheelReferences")
    api.run_command("AUTO_CreateDriverHPoint")
    undo_before = list(doc.UndoNames)

    report = api.run_command("AUTO_DescribeVehicleArchitecture")
    assert report.ok, report.message
    summary = json.loads(report.message)
    assert summary["context"]["project_name"] == "Berline D"
    assert summary["context"]["wheelbase"] == pytest.approx(2700.0)
    assert len(summary["wheels"]) == 4
    assert summary["package_points"][0]["kind"] == "HPoint"
    # lecture seule : aucune transaction ajoutée
    assert list(doc.UndoNames) == undo_before


# ---------------------------------------------------------------------------
# AgentBridge
# ---------------------------------------------------------------------------

def test_agent_bridge_lists_vehicle_tools(doc, core_errors):
    bridge = AgentBridge(doc, agent_name="archi-test")
    tools = {t["name"]: t for t in bridge.list_tools()}
    for name in VEHICLE_TOOLS:
        assert name in tools, name
        assert tools[name]["headless_supported"] is True
        assert "vehicle" in tools[name]["tags"]
        assert tools[name]["examples"], name
    assert "architecture" in tools["AUTO_CreateVehicleContext"]["tags"]
    assert "ergonomics_mvp" in tools["AUTO_CreateDriverHPoint"]["tags"]
    spec = bridge.describe_tool("AUTO_CreateVehicleContext")
    assert spec["params_schema"]["wheelbase"]["type"] == "float"


def test_agent_bridge_dry_run_vehicle_context_no_change(doc, core_errors):
    bridge = AgentBridge(doc, agent_name="archi-test")
    report = bridge.dry_run("AUTO_CreateVehicleContext",
                            params={"wheelbase": 2800.0})
    assert report.ok and report.dry_run
    assert report.would_create == ["VehicleContext"]
    assert len(doc.Objects) == 0          # rien créé
    assert list(doc.UndoNames) == []      # aucune transaction

    update = bridge.dry_run("AUTO_UpdateVehicleContext", params={"wheelbase": 2900.0})
    assert update.ok and update.would_modify == ["VehicleContext"]
    assert len(doc.Objects) == 0


def test_agent_bridge_execute_vehicle_context(doc, core_errors):
    bridge = AgentBridge(doc, agent_name="archi-test")
    report = bridge.execute("AUTO_CreateVehicleContext",
                            params={"project_name": "ViaBridge"})
    assert report.ok, report.message
    assert doc.getObject(report.created_objects[0]).ProjectName == "ViaBridge"
    events = [e for e in bridge.get_journal() if e["kind"] == "execution"]
    assert events and events[0]["created_objects"] == report.created_objects


# ---------------------------------------------------------------------------
# Undo/redo et persistance globale
# ---------------------------------------------------------------------------

def test_undo_redo_vehicle_context(doc, api, core_errors):
    name = _create_context(api)
    assert "Créer contexte véhicule" in doc.UndoNames
    doc.undo()
    assert doc.getObject(name) is None
    doc.redo()
    assert doc.getObject(name) is not None
    # l'update aussi est annulable
    api.run_command("AUTO_UpdateVehicleContext", params={"wheelbase": 3100.0})
    assert doc.getObject(name).Wheelbase.Value == pytest.approx(3100.0)
    doc.undo()
    assert doc.getObject(name).Wheelbase.Value == pytest.approx(2700.0)


def test_save_reload_vehicle_architecture(doc, api, tmp_path, core_errors):
    _create_context(api, wheelbase=2750.0)
    api.run_command("AUTO_CreateVehicleReferences")
    api.run_command("AUTO_CreateWheelReferences")
    api.run_command("AUTO_CreateDriverHPoint")
    path = str(tmp_path / "archi.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)

    reopened = App.openDocument(path)
    try:
        # le paramétrage survit ET reste actif : modifier l'empattement
        # après réouverture repositionne les roues
        report = CommandAPI(reopened).run_command(
            "AUTO_UpdateVehicleContext", params={"wheelbase": 3200.0})
        assert report.ok, report.message
        reopened.recompute()
        wheel = reopened.getObject("WheelFL")
        assert wheel.Shape.BoundBox.Center.x == pytest.approx(3200.0, abs=1e-6)
        assert reopened.getObject("DriverHPoint").Shape.ShapeType == "Vertex"
        assert reopened.getObject("PlaneY0") is not None
    finally:
        App.closeDocument(reopened.Name)


# ---------------------------------------------------------------------------
# Règle d'architecture
# ---------------------------------------------------------------------------

def test_no_FreeCADGui_import_in_core():
    """Aucun import FreeCADGui/Qt dans automotive_core (nouveaux fichiers inclus)."""
    import automotive_core

    forbidden = {"FreeCADGui", "PySide", "PySide2", "PySide6", "Qt",
                 "shiboken2", "shiboken6"}
    package_dir = os.path.dirname(os.path.abspath(automotive_core.__file__))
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
                    roots = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    roots = [node.module.split(".")[0]]
                bad = set(roots) & forbidden
                assert not bad, "%s importe %s" % (path, bad)
            checked += 1
    assert checked >= 9  # errors, transactions, commands, registry, api,
    #                      selection, geomkit(2), agent_journal, agent_bridge…
