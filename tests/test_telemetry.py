# -*- coding: utf-8 -*-
"""Étape 16 : télémétrie locale privée et performances CommandAPI."""

from __future__ import annotations

import ast
import json
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

App = pytest.importorskip("FreeCAD")
pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (str(REPO_ROOT), str(REPO_ROOT / "AutomotiveCore"),
              str(REPO_ROOT / "Automotive"), str(REPO_ROOT / "AdvancedSurface")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import automotive_api  # noqa: F401
from automotive_core.command_api import CommandAPI
from automotive_core.telemetry import (
    EVENT_KEYS,
    FORBIDDEN_KEYS,
    LocalTelemetry,
    TelemetryError,
    analyze_telemetry,
    default_telemetry_dir,
    get_telemetry,
    make_command_event,
    validate_event,
)

pytestmark = pytest.mark.freecad


def _report(ok=True):
    return SimpleNamespace(
        ok=ok, created_objects=["SensitiveObject"], modified_objects=[],
        warnings=[{"message": "secret warning"}],
        errors=[] if ok else [{"message": "secret error"}],
        message="document ClientSecret failure")


@pytest.fixture(autouse=True)
def _reset_global_telemetry(monkeypatch):
    monkeypatch.delenv("AUTOMOTIVE_TELEMETRY", raising=False)
    monkeypatch.delenv("AUTOMOTIVE_TELEMETRY_DIR", raising=False)
    get_telemetry().reset_configuration()
    yield
    get_telemetry().reset_configuration()


def test_disabled_by_default_writes_nothing(tmp_path):
    recorder = LocalTelemetry(directory=tmp_path)
    assert recorder.enabled is False
    assert recorder.record_command("AUTO_Test", _report(), 1.0) is False
    assert not list(tmp_path.iterdir())


def test_environment_opt_in_and_directory_override(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMOTIVE_TELEMETRY", "true")
    monkeypatch.setenv("AUTOMOTIVE_TELEMETRY_DIR", str(tmp_path))
    recorder = LocalTelemetry()
    assert recorder.enabled is True
    assert recorder.path.parent == tmp_path.resolve()
    assert recorder.record_command("AUTO_Test", _report(), 2.5)
    assert recorder.path.is_file()


def test_event_schema_contains_only_anonymous_metrics():
    event = make_command_event("AUTO_Test", _report(False), 12.3456, False, "session")
    assert set(event) == EVENT_KEYS
    assert not FORBIDDEN_KEYS.intersection(event)
    assert event["created_count"] == 1
    assert event["warning_count"] == 1 and event["error_count"] == 1
    raw = json.dumps(event)
    for secret in ("SensitiveObject", "secret warning", "secret error",
                   "ClientSecret", "document"):
        assert secret not in raw


def test_invalid_command_or_duration_is_not_recorded(tmp_path):
    recorder = LocalTelemetry(enabled=True, directory=tmp_path)
    assert recorder.record_command("../../bad command", _report(), 1.0) is False
    assert recorder.record_command("AUTO_Test", _report(), -1.0) is False
    assert not recorder.path.exists()


def test_schema_rejects_any_extra_sensitive_field():
    event = make_command_event("AUTO_Test", _report(), 1.0, False, "session")
    event["prompt"] = "dessine le projet secret"
    with pytest.raises(TelemetryError, match="Schéma"):
        validate_event(event)


def test_default_windows_path_uses_freecad_user_state(monkeypatch):
    monkeypatch.setenv("APPDATA", r"C:\Users\tester\AppData\Roaming")
    monkeypatch.delenv("AUTOMOTIVE_TELEMETRY_DIR", raising=False)
    path = str(default_telemetry_dir()).replace("\\", "/")
    assert "FreeCAD/v1-1/AutomotiveCAD/telemetry" in path


def test_rotation_keeps_bounded_number_of_files(tmp_path):
    recorder = LocalTelemetry(enabled=True, directory=tmp_path,
                              max_bytes=1024, backups=2)
    for _index in range(80):
        assert recorder.record_command("AUTO_Test", _report(), 1.0)
    names = sorted(path.name for path in tmp_path.iterdir())
    assert names == ["telemetry.jsonl", "telemetry.jsonl.1", "telemetry.jsonl.2"]


def test_analyzer_computes_nearest_rank_percentiles(tmp_path):
    recorder = LocalTelemetry(enabled=True, directory=tmp_path)
    for duration in (1.0, 2.0, 3.0, 4.0, 100.0):
        recorder.record_command("AUTO_Fast", _report(), duration)
    recorder.record_command("AUTO_Fail", _report(False), 10.0, dry_run=True)
    report = analyze_telemetry(tmp_path)
    fast = report["commands"]["AUTO_Fast"]
    assert fast == {
        "samples": 5, "successes": 5, "failures": 0, "success_rate": 1.0,
        "dry_runs": 0, "p50_ms": 3.0, "p95_ms": 100.0, "max_ms": 100.0,
    }
    fail = report["commands"]["AUTO_Fail"]
    assert fail["failures"] == 1 and fail["dry_runs"] == 1


def test_analyzer_ignores_and_counts_corrupt_lines(tmp_path):
    recorder = LocalTelemetry(enabled=True, directory=tmp_path)
    recorder.record_command("AUTO_Test", _report(), 1.0)
    with recorder.path.open("a", encoding="utf-8") as stream:
        stream.write("not-json\n")
        stream.write('{"prompt":"secret"}\n')
    report = analyze_telemetry(tmp_path)
    assert report["valid_events"] == 1
    assert report["invalid_lines"] == 2


def test_command_api_integration_records_no_document_or_object_names(tmp_path):
    doc = App.newDocument("TelemetrySecret_%s" % uuid.uuid4().hex[:8])
    try:
        recorder = get_telemetry()
        recorder.configure(enabled=True, directory=tmp_path)
        report = CommandAPI(doc).run_command(
            "AUTO_CreateConstructionPoint",
            params={"x": 123.456, "y": 0.0, "z": 0.0})
        assert report.ok
        data = recorder.path.read_text(encoding="utf-8")
        event = json.loads(data.strip())
        assert event["command"] == "AUTO_CreateConstructionPoint"
        assert event["created_count"] == 1 and event["duration_ms"] >= 0.0
        assert doc.Name not in data
        # Le nom technique de commande contient légitimement
        # "ConstructionPoint" ; vérifier le schéma fermé plutôt qu'une
        # recherche de sous-chaîne qui produirait un faux positif.
        assert set(event) == EVENT_KEYS
        assert not FORBIDDEN_KEYS.intersection(event)
        assert "created_objects" not in event and "modified_objects" not in event
        assert "123.456" not in data and "params" not in data
    finally:
        App.closeDocument(doc.Name)


def test_telemetry_failure_never_changes_command_result(tmp_path):
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("block", encoding="utf-8")
    get_telemetry().configure(enabled=True, directory=blocker)
    doc = App.newDocument("TelemetryFailure_%s" % uuid.uuid4().hex[:8])
    try:
        report = CommandAPI(doc).run_command("AUTO_AuditErgoData")
        assert report.ok
    finally:
        App.closeDocument(doc.Name)


def test_telemetry_module_has_no_network_or_gui_imports():
    path = REPO_ROOT / "AutomotiveCore" / "automotive_core" / "telemetry.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    forbidden = {"FreeCAD", "FreeCADGui", "requests", "urllib", "http", "socket"}
    assert not forbidden.intersection(imports)


def test_performance_report_schema_has_no_sensitive_dimensions(tmp_path):
    recorder = LocalTelemetry(enabled=True, directory=tmp_path)
    recorder.record_command("AUTO_Test", _report(), 5.0)
    report = analyze_telemetry(tmp_path)
    raw = json.dumps(report)
    assert report["source"] == "local_anonymized_telemetry"
    assert not any(key in raw for key in ('"prompt"', '"params"', '"targets"',
                                           '"document"', '"object"', '"geometry"'))


def test_telemetry_is_included_in_industrial_bundle(tmp_path):
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from scripts.release_bundle import build_release_bundle
    import zipfile
    bundle = tmp_path / "telemetry-bundle.zip"
    build_release_bundle(REPO_ROOT, bundle)
    with zipfile.ZipFile(bundle) as archive:
        assert "Mod/AutomotiveCore/automotive_core/telemetry.py" in archive.namelist()
