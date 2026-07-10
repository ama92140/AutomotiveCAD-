# -*- coding: utf-8 -*-
"""Étape 10 : bilan ergonomique JSON/HTML traçable."""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (str(REPO_ROOT), str(REPO_ROOT / "AdvancedSurface"),
              str(REPO_ROOT / "Automotive")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import automotive_api  # noqa: F401
from automotive_core.agent_bridge import AgentBridge
from automotive_core.command_api import CommandAPI

pytestmark = pytest.mark.freecad


@pytest.fixture(autouse=True)
def _fresh_workbench_modules():
    from conftest import _purge_workbench_modules

    _purge_workbench_modules()
    yield


@pytest.fixture
def doc():
    document = App.newDocument("ErgoReport_%s" % uuid.uuid4().hex[:8])
    yield document
    try:
        App.closeDocument(document.Name)
    except Exception:
        pass


@pytest.fixture
def api(doc):
    return CommandAPI(doc)


def _prepare(doc, api):
    from features.obj_vehicle import makeVehicle

    App.setActiveDocument(doc.Name)
    vehicle = makeVehicle("ReportCar", params={"name": "ReportCar",
                                               "label": "ReportCar",
                                               "wheelbase_mm": 2700.0})
    vehicle.HxX, vehicle.HxY, vehicle.HxZ = 1000.0, 400.0, 500.0
    assert api.run_command("AUTO_CreateVehicleContext").ok
    assert api.run_command("AUTO_CreateDriverErgonomics").ok
    assert api.run_command(
        "AUTO_SyncDriverHPoint",
        params={"direction": "vehicle_to_reference"}).ok
    assert api.run_command("AUTO_SyncDriverHeelPoint").ok
    return vehicle


def test_empty_document_report_is_honest(doc):
    from ergonomics.reporting import build_ergonomics_report

    report = build_ergonomics_report(doc)
    assert report["status"] == "INCOMPLETE"
    assert report["normative_status"] == "NOT_ASSESSED"
    assert report["hpoint"]["absolute_mm"] is None
    assert "point H" in report["missing_data"]
    assert "Aucune conformité" in report["disclaimer"]


def test_prepared_report_contains_real_state(doc, api, core_errors):
    _prepare(doc, api)
    from ergonomics.reporting import build_ergonomics_report

    report = build_ergonomics_report(doc)
    assert report["status"] == "READY_WITH_LIMITATIONS"
    assert report["vehicle"]["legacy_name"] == "ReportCar"
    assert report["hpoint"]["absolute_mm"] == pytest.approx([1000.0, 400.0, 500.0])
    assert report["heel_point"]["is_heuristic"] is True
    assert report["comfort_relation"]["status"] in (
        "ON_RELATION", "NEAR_RELATION", "OUTSIDE_RELATION")
    assert report["ergo_data"]["reference_files"] > 0


def test_report_lists_unavailable_engineering_data(doc, api, core_errors):
    _prepare(doc, api)
    from ergonomics.reporting import build_ergonomics_report

    report = build_ergonomics_report(doc)
    assert "landmarks articulaires identifiés" in report["missing_data"]
    assert "angles articulaires validables" in report["missing_data"]
    assert "volumes segmentaires/alloués" in report["missing_data"]
    checks = {item["id"]: item for item in report["checks"]}
    assert checks["joint_angles"]["status"] == "NOT_AVAILABLE"
    assert checks["allocated_volumes"]["status"] == "NOT_AVAILABLE"


def test_report_includes_created_vision_references(doc, api, core_errors):
    _prepare(doc, api)
    eye = api.run_command(
        "AUTO_CreateErgoReferencePoint",
        params={"profile": "H50", "rg": 2, "kind": "Oeil"})
    assert eye.ok
    line = api.run_command(
        "AUTO_CreateVisionLine",
        params={"angle_down_deg": 0.0, "length_mm": 1500.0},
        targets=[eye.created_objects[0]])
    assert line.ok
    assert api.run_command("AUTO_PlaceH95HeadEnvelope").ok

    from ergonomics.reporting import build_ergonomics_report

    report = build_ergonomics_report(doc)
    assert report["reference_points"][0]["source_file"].endswith(".stp")
    assert report["vision_lines"][0]["angle_source"] == "USER"
    assert report["vision_lines"][0]["normative"] is False
    assert report["head_envelopes"][0]["profile"] == "H95"


def test_schema_validation_and_json_roundtrip(doc, api, core_errors):
    _prepare(doc, api)
    from ergonomics.reporting import build_ergonomics_report, validate_report_schema

    report = build_ergonomics_report(doc)
    assert validate_report_schema(report) == []
    decoded = json.loads(json.dumps(report, ensure_ascii=False))
    assert decoded["schema"] == "automotive.ergonomics.report"
    broken = dict(report)
    broken.pop("disclaimer")
    assert validate_report_schema(broken)


def test_html_escapes_document_label(doc):
    from ergonomics.reporting import build_ergonomics_report, report_to_html

    doc.Label = "<script>alert('x')</script>"
    rendered = report_to_html(build_ergonomics_report(doc))
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "NOT_ASSESSED" in rendered


def test_write_bundle_creates_json_and_html(doc, api, tmp_path, core_errors):
    _prepare(doc, api)
    from ergonomics.reporting import build_ergonomics_report, write_report_bundle

    paths = write_report_bundle(
        build_ergonomics_report(doc), folder=str(tmp_path),
        basename="rapport véhicule/../../dangereux")
    assert os.path.isfile(paths["json"])
    assert os.path.isfile(paths["html"])
    assert os.path.dirname(paths["json"]) == str(tmp_path)
    assert ".." not in os.path.basename(paths["json"])
    saved = json.loads(Path(paths["json"]).read_text(encoding="utf-8"))
    assert saved["normative_status"] == "NOT_ASSESSED"


def test_build_command_is_read_only(doc, api, core_errors):
    _prepare(doc, api)
    undo_before = list(doc.UndoNames)
    objects_before = [obj.Name for obj in doc.Objects]
    result = api.run_command("AUTO_BuildErgonomicsReport")
    assert result.ok, result.message
    report = json.loads(result.message)
    assert report["schema_version"] == 1
    assert [obj.Name for obj in doc.Objects] == objects_before
    assert list(doc.UndoNames) == undo_before


def test_export_command_writes_without_document_transaction(
        doc, api, tmp_path, core_errors):
    _prepare(doc, api)
    undo_before = list(doc.UndoNames)
    result = api.run_command(
        "AUTO_ExportErgonomicsReport",
        params={"folder": str(tmp_path), "basename": "ergo_test"})
    assert result.ok, result.message
    summary = json.loads(result.message)
    assert summary["status"] == "EXPORTED"
    assert os.path.isfile(summary["files"]["json"])
    assert os.path.isfile(summary["files"]["html"])
    assert list(doc.UndoNames) == undo_before


def test_agent_bridge_exposes_reporting_tools(doc, core_errors):
    bridge = AgentBridge(doc, agent_name="ergo-report-test")
    tools = {tool["name"]: tool for tool in bridge.list_tools()}
    assert "AUTO_BuildErgonomicsReport" in tools
    assert "AUTO_ExportErgonomicsReport" in tools
    assert "report" in tools["AUTO_BuildErgonomicsReport"]["tags"]
    assert any("NOT_ASSESSED" in risk
               for risk in tools["AUTO_BuildErgonomicsReport"]["risks"])
