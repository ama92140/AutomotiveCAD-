# -*- coding: utf-8 -*-
"""Step 49: headless controller behind the FreeCAD Composite RAG dock."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT / "AutomotiveCore"), str(ROOT / "Automotive"), str(ROOT / "tests")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from automotive_core.composite_rag import CompositeIndexStore
from test_composite_rag_cad_plan import FakeDocument, FakeRunner
from test_composite_rag_specialized import geometry_query, specialized_sources
from ui.composite_rag_controller import CompositeRAGController


def controller_with_index(tmp_path):
    path = tmp_path / "vehicle-index.json"
    CompositeIndexStore(path).save(specialized_sources())
    return CompositeRAGController(), path


def queried_controller(tmp_path):
    controller, path = controller_with_index(tmp_path)
    controller.query(str(path), geometry_query().text, "geometry_plan", ("GFE13",))
    return controller, path


def test_controller_starts_empty_and_requires_index_and_prompt():
    controller = CompositeRAGController()
    assert controller.state.state == "empty"
    for index, prompt in (("", "porte"), ("index.json", "")):
        try:
            controller.query(index, prompt)
        except ValueError:
            pass
        else:
            raise AssertionError("incomplete UI query accepted")


def test_query_populates_evidence_and_contradiction_views(tmp_path):
    controller, _ = queried_controller(tmp_path)
    assert controller.state.state == "queried"
    rows = controller.evidence_rows()
    assert len(rows) >= 8
    assert {row["retriever"] for row in rows} >= {
        "lexical", "vector", "ontology", "spatial", "geometry",
        "parametric", "procedural", "validation",
    }
    assert controller.contradiction_rows() == ()


def test_compile_and_preview_follow_a_strict_one_way_state_machine(tmp_path):
    controller, _ = queried_controller(tmp_path)
    plan = controller.compile_plan()
    assert controller.state.state == "planned" and plan.executable
    preview = controller.preview_plan(FakeRunner())
    assert controller.state.state == "previewed" and preview.ok
    assert controller.approval_phrase().startswith("APPROUVER ")


def test_approval_requires_exact_visible_phrase(tmp_path):
    controller, _ = queried_controller(tmp_path)
    controller.compile_plan(); controller.preview_plan(FakeRunner())
    try:
        controller.approve("oui")
    except ValueError as exc:
        assert "incorrecte" in str(exc)
    else:
        raise AssertionError("weak approval accepted")
    controller.approve(controller.approval_phrase())
    assert controller.state.state == "approved" and controller.state.approval_digest


def test_successful_ui_execution_reaches_executed_state(tmp_path):
    controller, _ = queried_controller(tmp_path)
    controller.compile_plan(); controller.preview_plan(FakeRunner())
    controller.approve(controller.approval_phrase())
    report = controller.execute(FakeRunner(), FakeDocument())
    assert report.ok and controller.state.state == "executed"
    assert controller.state.execution.audit_digest == report.audit_digest


def test_execution_failure_is_visible_and_rolled_back(tmp_path):
    controller, _ = queried_controller(tmp_path)
    controller.compile_plan(); controller.preview_plan(FakeRunner())
    controller.approve(controller.approval_phrase())
    failing = controller.state.plan.steps[2].command
    document = FakeDocument()
    report = controller.execute(FakeRunner(failing), document)
    assert not report.ok and report.rolled_back and document.undo_count == 2
    assert controller.state.state == "failed" and failing in controller.state.error


def test_rejection_clears_approval_and_prevents_execution(tmp_path):
    controller, _ = queried_controller(tmp_path)
    controller.compile_plan(); controller.preview_plan(FakeRunner())
    controller.reject()
    assert controller.state.state == "rejected" and not controller.state.approval_digest
    try:
        controller.execute(FakeRunner(), FakeDocument())
    except ValueError as exc:
        assert "approbation" in str(exc)
    else:
        raise AssertionError("rejected plan executed")


def test_new_query_invalidates_old_plan_preview_and_approval(tmp_path):
    controller, path = queried_controller(tmp_path)
    controller.compile_plan(); controller.preview_plan(FakeRunner())
    controller.approve(controller.approval_phrase())
    old_digest = controller.state.approval_digest
    controller.query(str(path), geometry_query().text + " interface", "geometry_plan", ("GFE13",))
    assert controller.state.state == "queried"
    assert controller.state.plan is None and controller.state.preview is None
    assert controller.state.approval_digest == "" and old_digest


def test_invalid_index_moves_controller_to_failed_state(tmp_path):
    controller = CompositeRAGController()
    try:
        controller.query(str(tmp_path / "missing.json"), "dessine porte")
    except ValueError:
        pass
    else:
        raise AssertionError("missing index accepted")
    assert controller.state.state == "failed" and controller.state.error


def test_audit_snapshot_contains_every_visible_stage_and_is_json_serializable(tmp_path):
    controller, _ = queried_controller(tmp_path)
    controller.compile_plan(); controller.preview_plan(FakeRunner())
    snapshot = controller.audit_snapshot()
    encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True)
    assert '"response"' in encoded and '"plan"' in encoded and '"preview"' in encoded
    assert snapshot["state"] == "previewed"


def test_freecad_gui_command_and_dock_are_wired_into_the_workbench():
    commands = (ROOT / "Automotive" / "AutomotiveCommands.py").read_text(encoding="utf-8")
    dock = (ROOT / "Automotive" / "ui" / "docks" / "composite_rag_dock.py").read_text(encoding="utf-8")
    assert "Automotive_CompositeRAG_Toggle" in commands
    assert "CompositeRAGDock" in dock and "QInputDialog" in dock
    assert "QMessageBox.question" in dock and "CommandAPI" in dock
