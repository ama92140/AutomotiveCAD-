# -*- coding: utf-8 -*-
"""Step 48: typed CAD plan compilation, preview, approval and rollback."""
import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT / "AutomotiveCore"), str(ROOT / "Automotive"), str(ROOT / "tests")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from automotive_core.composite_rag import (
    CADExecutionPlan, CADPlanStep, CompositeIndexStore, CompositeRAGEngine,
    compile_cad_plan, execute_cad_plan, plan_from_dict, preview_cad_plan,
    validate_plan_policy,
)
from test_composite_rag_specialized import geometry_query, specialized_sources


class FakeRunner:
    def __init__(self, fail_command=None):
        self.fail_command = fail_command
        self.calls = []

    def run_command(self, command, params=None, targets=None, dry_run=False):
        self.calls.append((command, dict(params or {}), tuple(targets or ()), dry_run))
        failed = not dry_run and command == self.fail_command
        return SimpleNamespace(
            ok=not failed, message="forced failure" if failed else "ok",
            would_create=[] if not dry_run else ["preview_" + command],
            would_modify=[],
            created_objects=[] if failed or dry_run else ["created_" + command],
            modified_objects=[],
        )


class FakeDocument:
    def __init__(self):
        self.undo_count = 0

    def undo(self):
        self.undo_count += 1


def response():
    return CompositeRAGEngine(specialized_sources()).query(geometry_query())


def plan():
    return compile_cad_plan(response())


def test_compiler_creates_typed_linear_plan_from_sourced_bindings():
    result = plan()
    assert result.executable and result.approval_required and not result.blockers
    assert len(result.steps) == 6
    assert result.steps[0].depends_on == () and result.steps[1].depends_on == ("S01",)
    assert result.steps[0].params["contract_json"] == "{}"
    assert result.steps[0].evidence_ids[0].startswith("procedural:")


def test_plan_digest_and_policy_are_deterministic():
    first, second = plan(), plan()
    assert first == second and len(first.digest) == 64
    assert not validate_plan_policy(first)
    assert plan_from_dict(first.to_dict()) == first


def test_tampered_plan_is_rejected_before_preview():
    payload = plan().to_dict()
    payload["steps"][0]["params"]["output_prefix"] = "TAMPERED"
    try:
        plan_from_dict(payload)
    except ValueError as exc:
        assert "digest" in str(exc)
    else:
        raise AssertionError("tampered plan accepted")


def test_policy_rejects_unknown_command_and_future_dependency():
    original = plan()
    bad_step = CADPlanStep("S01", "AUTO_Unknown", {}, (), ("S99",), ("e",))
    bad = CADExecutionPlan(
        original.plan_id, original.query_id, (bad_step,), original.citation_ids,
        (), True, True, original.digest,
    )
    issues = validate_plan_policy(bad)
    assert any("non autorisée" in item for item in issues)
    assert any("dépendance" in item for item in issues)


def test_preview_dry_runs_every_step_without_real_execution():
    runner = FakeRunner()
    preview = preview_cad_plan(plan(), runner)
    assert preview.ok and len(preview.steps) == 6
    assert len(preview.approval_digest) == 64
    assert all(call[3] is True for call in runner.calls)
    assert len(preview.would_create) == 6


def test_failed_dry_run_blocks_approval():
    class DryFailRunner(FakeRunner):
        def run_command(self, command, params=None, targets=None, dry_run=False):
            report = super().run_command(command, params, targets, dry_run)
            if command == "AUTO_GenerateSheetBodies":
                report.ok = False
            return report
    preview = preview_cad_plan(plan(), DryFailRunner())
    assert not preview.ok and any("dry-run refusé" in item for item in preview.blockers)


def test_execution_requires_exact_human_approval_digest():
    current_plan = plan(); runner = FakeRunner(); preview = preview_cad_plan(current_plan, runner)
    for approval in ("", "obsolete"):
        try:
            execute_cad_plan(current_plan, preview, runner, FakeDocument(), approval)
        except ValueError as exc:
            assert "approbation" in str(exc)
        else:
            raise AssertionError("execution without exact approval accepted")


def test_forged_preview_and_disabled_approval_are_rejected():
    current_plan = plan(); preview = preview_cad_plan(current_plan, FakeRunner())
    forged = replace(preview, steps=())
    try:
        execute_cad_plan(current_plan, forged, FakeRunner(), FakeDocument(), forged.approval_digest)
    except ValueError as exc:
        assert "falsifiée" in str(exc)
    else:
        raise AssertionError("forged preview accepted")
    assert "approbation obligatoire" in ";".join(
        validate_plan_policy(replace(current_plan, approval_required=False))
    )


def test_successful_execution_uses_registered_steps_and_returns_audit_digest():
    current_plan = plan(); preview_runner = FakeRunner()
    preview = preview_cad_plan(current_plan, preview_runner)
    runner = FakeRunner(); document = FakeDocument()
    report = execute_cad_plan(
        current_plan, preview, runner, document, preview.approval_digest
    )
    assert report.ok and not report.rolled_back and document.undo_count == 0
    assert len(report.executed_steps) == len(current_plan.steps)
    assert len(report.created_objects) == len(current_plan.steps)
    assert len(report.audit_digest) == 64


def test_failure_rolls_back_every_previously_committed_step():
    current_plan = plan(); preview = preview_cad_plan(current_plan, FakeRunner())
    failing_command = current_plan.steps[2].command
    document = FakeDocument()
    report = execute_cad_plan(
        current_plan, preview, FakeRunner(failing_command), document,
        preview.approval_digest,
    )
    assert not report.ok and report.rolled_back
    assert document.undo_count == 2
    assert report.created_objects == () and failing_command in report.failure


def test_plan_without_sourced_command_params_is_not_executable():
    snapshot = specialized_sources()
    source = snapshot.procedure_sources[0]
    from automotive_core.composite_rag import ProcedureSource
    incomplete = ProcedureSource(
        source.source_key, source.title, source.description, source.source_id,
        source.version, source.entity_ids, source.commands, source.approved,
    )
    altered = type(snapshot)(
        snapshot.index_id, snapshot.revision, snapshot.created_at, snapshot.documents,
        snapshot.graph, snapshot.vector_dimensions, snapshot.geometry_sources,
        snapshot.parametric_sources, (incomplete,), snapshot.validation_sources,
    )
    result = compile_cad_plan(CompositeRAGEngine(altered).query(geometry_query()))
    assert not result.executable
    assert any("paramètres non sourcés" in item for item in result.blockers)


def test_compilation_command_is_read_only_and_returns_plan(tmp_path):
    path = tmp_path / "index.json"
    CompositeIndexStore(path).save(specialized_sources())
    from section_comparison_api import CompileCompositeCADPlanCommand
    query = {
        "query_id": "q-plan", "text": geometry_query().text,
        "requested_output": "geometry_plan", "explicit_gfe": ["GFE13"],
        "allow_inference": False,
    }
    result = CompileCompositeCADPlanCommand().run(None, params={
        "query_json": json.dumps(query), "index_path": str(path), "limit": 10,
    })
    payload = json.loads(result.message)
    assert result.ok and payload["executable"] and len(payload["digest"]) == 64


def test_specialized_command_bindings_survive_index_round_trip(tmp_path):
    path = tmp_path / "index.json"; store = CompositeIndexStore(path)
    store.save(specialized_sources()); loaded = store.load()
    source = loaded.procedure_sources[0]
    assert source.command_params["AUTO_GenerateSheetBodies"]["contract_json"] == "{}"
