# -*- coding: utf-8 -*-
"""Étape 9 : géométries ergonomiques de référence issues d'ergo_data."""

from __future__ import annotations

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

import automotive_api  # noqa: F401 — enregistre les commandes Automotive
from automotive_core.agent_bridge import AgentBridge
from automotive_core.command_api import CommandAPI

pytestmark = pytest.mark.freecad

STEP9_TOOLS = (
    "AUTO_DescribeErgoReferenceGeometry",
    "AUTO_EvaluateHPointComfort",
    "AUTO_CreateErgoReferencePoint",
    "AUTO_PlaceH95HeadEnvelope",
    "AUTO_CreateVisionLine",
)


@pytest.fixture(autouse=True)
def _fresh_workbench_modules():
    from conftest import _purge_workbench_modules

    _purge_workbench_modules()
    yield


@pytest.fixture
def doc():
    document = App.newDocument("ErgoRef_%s" % uuid.uuid4().hex[:8])
    yield document
    try:
        App.closeDocument(document.Name)
    except Exception:
        pass


@pytest.fixture
def api(doc):
    return CommandAPI(doc)


def _legacy_vehicle(doc, hx=1000.0, hy=400.0, hz=500.0):
    from features.obj_vehicle import makeVehicle

    App.setActiveDocument(doc.Name)
    vehicle = makeVehicle("ErgoRefCar", params={"name": "ErgoRefCar",
                                                "label": "ErgoRefCar",
                                                "wheelbase_mm": 2700.0})
    vehicle.HxX, vehicle.HxY, vehicle.HxZ = hx, hy, hz
    return vehicle


def _prepare_hpoint(doc, api, hx=1000.0, hy=400.0, hz=500.0):
    _legacy_vehicle(doc, hx=hx, hy=hy, hz=hz)
    assert api.run_command("AUTO_CreateVehicleContext").ok
    assert api.run_command(
        "AUTO_SyncDriverHPoint",
        params={"direction": "vehicle_to_reference"}).ok
    from ergonomics.hpoint_calibration import find_driver_hpoint

    return find_driver_hpoint(doc)


def test_real_reference_points_inventory():
    from ergonomics.vision import available_eye_points

    points = available_eye_points()
    assert len(points) == 12  # 3 profils x 2 rangs x (œil + sommet tête)
    assert {(p["profile"], p["rg"], p["kind"]) for p in points} == {
        (profile, rg, kind)
        for profile in ("F05", "H50", "H95")
        for rg in (1, 2)
        for kind in ("Oeil", "SommetTete")
    }
    for point in points:
        assert len(point["offset"]) == 3
        assert os.path.isfile(
            str(REPO_ROOT / "Automotive" / "ergo_data" / point["source_file"]))


def test_comfort_relation_is_read_from_step():
    from ergonomics.comfort_relation import (
        describe_comfort_relation,
        load_comfort_relation,
        sample_relation_curve,
    )

    shape = load_comfort_relation()
    desc = describe_comfort_relation(shape)
    samples = sample_relation_curve(shape, count=9)
    assert desc["source_file"] == "refs/Relation confort Hx.stp"
    assert desc["primary"]["type"] != "Line"
    assert len(desc["curves"]) >= 2
    assert len(samples) == 9
    assert all(point[1] == pytest.approx(0.0) for point in samples)
    assert "non certifiée" in desc["frame_assumption"]


def test_comfort_projection_on_a_sample_is_on_relation():
    from ergonomics.comfort_relation import (
        STATUS_ON,
        evaluate_hpoint_comfort,
        load_comfort_relation,
        sample_relation_curve,
    )

    shape = load_comfort_relation()
    sample = sample_relation_curve(shape, count=5)[2]
    report = evaluate_hpoint_comfort(sample, shape, tolerance_mm=0.01)
    assert report["status"] == STATUS_ON
    assert report["distance_mm"] == pytest.approx(0.0, abs=1e-4)


def test_relation_coordinates_follow_iso_direction():
    from ergonomics.comfort_relation import hpoint_relation_coords

    # ISO 4130 : X+ vers l'avant, le talon est devant le point H.
    assert hpoint_relation_coords([1000, 400, 300], [1350, 400, 100]) == [350.0, 0.0, 200.0]


def test_vision_line_requires_user_geometry_only():
    from automotive_core import errors
    from ergonomics.vision import vision_line_points

    start, end = vision_line_points([10.0, 20.0, 30.0], 0.0, 100.0)
    assert start == [10.0, 20.0, 30.0]
    assert end == pytest.approx([110.0, 20.0, 30.0])
    with pytest.raises(errors.UserInputError):
        vision_line_points(start, 0.0, 0.0)


def test_describe_reference_geometry_is_read_only(doc, api, core_errors):
    undo_before = list(doc.UndoNames)
    report = api.run_command("AUTO_DescribeErgoReferenceGeometry")
    assert report.ok, report.message
    summary = json.loads(report.message)
    assert summary["status"] == "COMPLETE"
    assert len(summary["reference_points"]) == 12
    assert summary["comfort_relation"]["source_file"] == "refs/Relation confort Hx.stp"
    assert summary["head_envelope_h95"]["profile"] == "H95"
    assert "aucune conformité" in summary["disclaimer"]
    assert list(doc.UndoNames) == undo_before


def test_create_eye_point_from_real_offset_and_follow_hpoint(doc, api, core_errors):
    hpoint = _prepare_hpoint(doc, api)
    report = api.run_command(
        "AUTO_CreateErgoReferencePoint",
        params={"profile": "H50", "rg": 2, "kind": "Oeil"})
    assert report.ok, report.message
    eye = doc.getObject(report.created_objects[0])
    assert eye.PointKind == "Oeil"
    assert eye.DataFile.endswith("MannequinRG2_Point_Oeil_H50_SYNTH.stp")
    assert eye.ReferencePoint == hpoint
    assert not eye.Shape.isNull()
    before = eye.Shape.Vertexes[0].Point
    hpoint.X = hpoint.X.Value + 75.0
    doc.recompute()
    after = eye.Shape.Vertexes[0].Point
    assert after.x - before.x == pytest.approx(75.0)


def test_eye_point_dry_run_does_not_modify_document(doc, api, core_errors):
    _prepare_hpoint(doc, api)
    before = {o.Name for o in doc.Objects}
    report = api.run_command(
        "AUTO_CreateErgoReferencePoint",
        params={"profile": "F05", "rg": 1, "kind": "SommetTete"},
        dry_run=True)
    assert report.ok and report.dry_run
    assert report.would_create == ["ErgoHeadTop_F05_RG1"]
    assert {o.Name for o in doc.Objects} == before


def test_create_vision_line_requires_eye_target_and_explicit_angle(doc, api, core_errors):
    _prepare_hpoint(doc, api)
    eye_report = api.run_command(
        "AUTO_CreateErgoReferencePoint",
        params={"profile": "H50", "rg": 2, "kind": "Oeil"})
    eye_name = eye_report.created_objects[0]

    missing = api.run_command("AUTO_CreateVisionLine", targets=[eye_name])
    assert not missing.ok and "angle_down_deg" in missing.message

    wrong_target = api.run_command(
        "AUTO_CreateVisionLine",
        params={"angle_down_deg": 0.0}, targets=["DriverHPoint"])
    assert not wrong_target.ok

    dry = api.run_command(
        "AUTO_CreateVisionLine",
        params={"angle_down_deg": 0.0, "length_mm": 1200.0},
        targets=[eye_name], dry_run=True)
    assert dry.ok and dry.would_create == ["VisionLine_%s" % eye_name]

    created = api.run_command(
        "AUTO_CreateVisionLine",
        params={"angle_down_deg": 0.0, "length_mm": 1200.0},
        targets=[eye_name])
    assert created.ok, created.message
    line = doc.getObject(created.created_objects[0])
    assert line.Shape.Length == pytest.approx(1200.0)
    assert line.EyePoint.Name == eye_name


def test_h95_head_envelope_uses_real_shape_and_follows_hpoint(doc, api, core_errors):
    hpoint = _prepare_hpoint(doc, api)
    report = api.run_command("AUTO_PlaceH95HeadEnvelope")
    assert report.ok, report.message
    envelope = doc.getObject(report.created_objects[0])
    assert envelope.Percentile == "H95"
    assert envelope.DataFile == "refs/H95/tete_H95%_2015_Courbe_ZX.stp"
    assert not envelope.Shape.isNull()
    assert envelope.ReferencePoint == hpoint
    assert envelope.Placement.Base.x == pytest.approx(hpoint.X.Value)
    hpoint.Z = hpoint.Z.Value + 40.0
    doc.recompute()
    assert envelope.Placement.Base.z == pytest.approx(hpoint.Z.Value)


def test_step9_objects_undo_redo_and_save_reload(doc, api, tmp_path, core_errors):
    _prepare_hpoint(doc, api)
    eye_report = api.run_command(
        "AUTO_CreateErgoReferencePoint",
        params={"profile": "H95", "rg": 2, "kind": "Oeil"})
    eye_name = eye_report.created_objects[0]
    line_report = api.run_command(
        "AUTO_CreateVisionLine",
        params={"angle_down_deg": 0.0, "length_mm": 1500.0},
        targets=[eye_name])
    line_name = line_report.created_objects[0]
    head_report = api.run_command("AUTO_PlaceH95HeadEnvelope")
    head_name = head_report.created_objects[0]

    assert "Placer enveloppe tête H95" in doc.UndoNames
    doc.undo()
    assert doc.getObject(head_name) is None
    doc.redo()
    assert doc.getObject(head_name) is not None

    path = str(tmp_path / "ergo_step9.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    reopened = App.openDocument(path)
    try:
        for name, proxy_name in (
                (eye_name, "ErgoOffsetPointProxy"),
                (line_name, "VisionLineProxy"),
                (head_name, "ErgoReferenceShapeProxy")):
            obj = reopened.getObject(name)
            assert obj is not None
            assert type(obj.Proxy).__name__ == proxy_name
            assert not obj.Shape.isNull()
    finally:
        App.closeDocument(reopened.Name)


def test_comfort_evaluation_marks_heuristic_heel(doc, api, core_errors):
    _prepare_hpoint(doc, api)
    assert api.run_command("AUTO_CreateDriverErgonomics").ok
    assert api.run_command("AUTO_SyncDriverHeelPoint").ok
    report = api.run_command("AUTO_EvaluateHPointComfort")
    assert report.ok, report.message
    summary = json.loads(report.message)
    assert summary["status"] in ("ON_RELATION", "NEAR_RELATION", "OUTSIDE_RELATION")
    assert summary["heel_is_heuristic"] is True
    assert any("ne vaut pas calibration" in warning for warning in summary["warnings"])
    assert "non certifiée" in summary["frame_assumption"]


def test_agent_bridge_exposes_all_step9_tools(doc, core_errors):
    bridge = AgentBridge(doc, agent_name="ergo-reference-test")
    tools = {tool["name"]: tool for tool in bridge.list_tools()}
    for name in STEP9_TOOLS:
        assert name in tools
        assert "ergonomics" in tools[name]["tags"]
    vision = tools["AUTO_CreateVisionLine"]
    assert vision["params_schema"]["angle_down_deg"]["default"] is None
    assert vision["targets_schema"]
    assert any("jamais une norme" in risk for risk in vision["risks"])
