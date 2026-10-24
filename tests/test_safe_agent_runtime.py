# -*- coding: utf-8 -*-
"""Étape 11 : runtime sûr des agents pilotes Diagnostic + Ergonomie."""

from __future__ import annotations

import ast
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (str(REPO_ROOT), str(REPO_ROOT / "Automotive"),
              str(REPO_ROOT / "AutomotiveCore")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from ai.pilot_agents.diagnostic_agent import DiagnosticPilotAgent
from ai.pilot_agents.ergonomics_runtime_agent import ErgonomicsPilotAgent
from ai.runtime import RuntimeError, SafeAgentRuntime
from ai.runtime_protocol import PlannedAction


def _report(command, ok=True, dry_run=False, message="ok"):
    return SimpleNamespace(
        ok=ok, command=command, message=message,
        created_objects=[], modified_objects=[], errors=[], warnings=[],
        dry_run=dry_run, would_create=[], would_modify=[],
    )


class FakeBridge:
    def __init__(self, fail_plan=None, fail_dry=None, fail_execute=None):
        self.fail_plan = fail_plan
        self.fail_dry = fail_dry
        self.fail_execute = fail_execute
        self.plans = []
        self.dry_runs = []
        self.executions = []

    def plan(self, command, params=None, targets=None):
        self.plans.append((command, params or {}, targets or []))
        if command == self.fail_plan:
            return {"ok": False, "issues": ["refus test"]}
        return {"ok": True, "issues": []}

    def dry_run(self, command, params=None, targets=None):
        self.dry_runs.append((command, params or {}, targets or []))
        return _report(command, command != self.fail_dry, True,
                       "dry-run test" if command != self.fail_dry else "dry-run refusé")

    def execute(self, command, params=None, targets=None):
        self.executions.append((command, params or {}, targets or []))
        return _report(command, command != self.fail_execute, False,
                       "exécution test" if command != self.fail_execute else "exécution refusée")


def test_pilot_modules_never_import_freecad_or_part():
    folder = REPO_ROOT / "Automotive" / "ai" / "pilot_agents"
    for path in folder.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
        assert not any(name in ("FreeCAD", "FreeCADGui", "Part") for name in imports)


def test_unknown_agent_is_rejected():
    with pytest.raises(RuntimeError, match="inconnu"):
        SafeAgentRuntime(FakeBridge()).propose("design", "analyse")


def test_agent_allowlist_blocks_unapproved_tool():
    class RogueAgent:
        name = "rogue"
        allowed_tools = frozenset({"AUTO_DescribeErgonomics"})

        def propose(self, prompt):
            return [PlannedAction("AS_CreateLoft")]

    runtime = SafeAgentRuntime(FakeBridge(), agents=[RogueAgent()])
    with pytest.raises(RuntimeError, match="liste blanche"):
        runtime.propose("rogue", "attaque")


def test_bridge_planning_refusal_is_propagated():
    runtime = SafeAgentRuntime(FakeBridge(fail_plan="AUTO_ValidateErgonomics"))
    with pytest.raises(RuntimeError, match="Plan refusé"):
        runtime.propose("diagnostic", "vérifie")


def test_proposal_runs_dry_run_and_waits_for_confirmation():
    bridge = FakeBridge()
    plan = SafeAgentRuntime(bridge).propose("diagnostic", "fais un bilan")
    assert plan["status"] == "CONFIRMATION_REQUIRED"
    assert len(plan["dry_runs"]) == 1
    assert bridge.executions == []


def test_dry_run_failure_never_executes():
    bridge = FakeBridge(fail_dry="AUTO_ValidateErgonomics")
    runtime = SafeAgentRuntime(bridge)
    plan = runtime.propose("diagnostic", "vérifie")
    assert plan["status"] == "DRY_RUN_FAILED"
    with pytest.raises(RuntimeError, match="(?i)confirmation"):
        runtime.execute(plan["plan_id"])
    assert bridge.executions == []


def test_execute_without_confirmation_is_refused():
    bridge = FakeBridge()
    runtime = SafeAgentRuntime(bridge)
    plan = runtime.propose("diagnostic", "rapport")
    with pytest.raises(RuntimeError, match="Confirmation"):
        runtime.execute(plan["plan_id"])
    assert bridge.executions == []


def test_wrong_digest_invalidates_plan():
    bridge = FakeBridge()
    runtime = SafeAgentRuntime(bridge)
    plan = runtime.propose("diagnostic", "rapport")
    with pytest.raises(RuntimeError, match="Empreinte"):
        runtime.confirm(plan["plan_id"], "digest-modifie")
    assert bridge.executions == []


def test_explicit_confirmation_executes_once():
    bridge = FakeBridge()
    runtime = SafeAgentRuntime(bridge)
    plan = runtime.propose("diagnostic", "rapport")
    result = runtime.confirm_and_execute(plan["plan_id"], plan["digest"])
    assert result["status"] == "EXECUTED"
    assert len(bridge.executions) == 1
    with pytest.raises(RuntimeError):
        runtime.execute(plan["plan_id"])
    assert len(bridge.executions) == 1


def test_rejected_plan_cannot_execute():
    bridge = FakeBridge()
    runtime = SafeAgentRuntime(bridge)
    plan = runtime.propose("diagnostic", "rapport")
    assert runtime.reject(plan["plan_id"])["status"] == "REJECTED"
    with pytest.raises(RuntimeError):
        runtime.execute(plan["plan_id"])
    assert bridge.executions == []


def test_expired_plan_cannot_be_confirmed():
    runtime = SafeAgentRuntime(FakeBridge(), ttl_seconds=1)
    plan = runtime.propose("diagnostic", "rapport")
    runtime._plans[plan["plan_id"]].created_at = time.time() - 2
    with pytest.raises(RuntimeError, match="expiré"):
        runtime.confirm(plan["plan_id"], plan["digest"])


def test_sequence_stops_on_first_execution_failure():
    class TwoActions:
        name = "two"
        allowed_tools = frozenset({"A", "B"})

        def propose(self, prompt):
            return [PlannedAction("A"), PlannedAction("B")]

    bridge = FakeBridge(fail_execute="A")
    runtime = SafeAgentRuntime(bridge, agents=[TwoActions()])
    plan = runtime.propose("two", "go")
    result = runtime.confirm_and_execute(plan["plan_id"], plan["digest"])
    assert result["status"] == "FAILED"
    assert [entry[0] for entry in bridge.executions] == ["A"]


def _valid_vdl_payload():
    return {
        "schema_version": "vdl-1.0",
        "request_id": "runtime-vdl-001",
        "zone": "driver_zone",
        "frame": "vehicle.VODM",
        "vehicle_context": {
            "segment": "C-SUV", "architecture": "HEV", "drive_side": "left",
        },
        "anchors": {
            "h_point": {
                "value_mm": [1250.0, -355.0, 620.0],
                "source_id": "VehicleContext.Hx", "status": "imported", "confidence": 1.0,
            },
            "heel_point": {
                "value_mm": [1561.496, -355.0, 120.0],
                "source_id": "Ergonomics.AA27", "status": "calculated", "confidence": 0.9,
            },
        },
        "resources": {
            "mannequin_resource_id": "H50/Mannequin_50_pct", "row": 1, "side": "driver",
        },
        "preconditions": {"anchor_tolerance_mm": 0.1},
        "requirements": ["preserve_pedal_clearance"],
        "operations": ["place_mannequin"],
        "validation": ["local_ergonomics_check"],
        "objectives": [],
    }


def test_vdl_runtime_dry_runs_and_requires_human_confirmation():
    bridge = FakeBridge()
    runtime = SafeAgentRuntime(bridge)
    plan = runtime.propose_vdl(_valid_vdl_payload())
    assert plan["agent"] == "spatial-vdl"
    assert plan["status"] == "CONFIRMATION_REQUIRED"
    assert plan["metadata"]["request_id"] == "runtime-vdl-001"
    assert [item[0] for item in bridge.dry_runs] == [
        "AUTO_ValidateDriverZoneContract", "AUTO_PlaceMannequin",
        "AUTO_ValidateErgonomics"
    ]
    assert bridge.executions == []
    with pytest.raises(RuntimeError, match="Confirmation"):
        runtime.execute(plan["plan_id"])


def test_vdl_runtime_executes_only_after_matching_digest_confirmation():
    bridge = FakeBridge()
    runtime = SafeAgentRuntime(bridge)
    plan = runtime.propose_vdl(_valid_vdl_payload())
    result = runtime.confirm_and_execute(plan["plan_id"], plan["digest"])
    assert result["status"] == "EXECUTED"
    assert [item[0] for item in bridge.executions] == [
        "AUTO_ValidateDriverZoneContract", "AUTO_PlaceMannequin",
        "AUTO_ValidateErgonomics"
    ]


def test_vdl_runtime_refuses_unimplemented_geometry_before_bridge():
    bridge = FakeBridge()
    payload = _valid_vdl_payload()
    payload["operations"] = ["construct_steering_envelope"]
    with pytest.raises(RuntimeError, match="NO_COMMAND_MAPPING"):
        SafeAgentRuntime(bridge).propose_vdl(payload)
    assert bridge.plans == []
    assert bridge.dry_runs == []
    assert bridge.executions == []


def test_ergonomics_requires_explicit_mannequin_resource():
    with pytest.raises(ValueError, match="identifiant réel"):
        ErgonomicsPilotAgent().propose("Pose un mannequin et vérifie les angles")


def test_ergonomics_mannequin_scenario_is_auditable_sequence():
    actions = ErgonomicsPilotAgent().propose(
        "Pose le mannequin H50/Mannequin_50_pct et vérifie les angles")
    assert [action.command for action in actions] == [
        "AUTO_PlaceMannequin", "AUTO_ValidateErgonomics"]
    assert actions[0].params["resource_id"] == "H50/Mannequin_50_pct"


def test_vision_line_requires_explicit_angle_and_target():
    agent = ErgonomicsPilotAgent()
    with pytest.raises(ValueError, match="angle"):
        agent.propose("Crée une ligne de vision")
    action = agent.propose(
        "Crée une ligne de vision angle -6.5 deg cible ErgoEye_H50_RG2")[0]
    assert action.command == "AUTO_CreateVisionLine"
    assert action.params["angle_down_deg"] == -6.5
    assert action.targets == ["ErgoEye_H50_RG2"]


def test_diagnostic_agent_only_proposes_read_only_allowlist():
    agent = DiagnosticPilotAgent()
    for prompt in ("audit ressources", "rapport", "vérifie", "point H", "décris"):
        actions = agent.propose(prompt)
        assert len(actions) == 1
        assert actions[0].command in agent.allowed_tools


def test_two_pilots_cover_all_seventeen_ergonomics_tools():
    tools = DiagnosticPilotAgent.allowed_tools | ErgonomicsPilotAgent.allowed_tools
    assert tools == {
        "AUTO_AuditErgoData", "AUTO_ListMannequins",
        "AUTO_CreateDriverErgonomics", "AUTO_CompareErgonomicReferences",
        "AUTO_SyncDriverHPoint", "AUTO_ComputeDriverHeelPoint",
        "AUTO_SyncDriverHeelPoint", "AUTO_PlaceMannequin",
        "AUTO_DescribeErgoReferenceGeometry", "AUTO_EvaluateHPointComfort",
        "AUTO_CreateErgoReferencePoint", "AUTO_PlaceH95HeadEnvelope",
        "AUTO_CreateVisionLine", "AUTO_BuildErgonomicsReport",
        "AUTO_ExportErgonomicsReport", "AUTO_DescribeErgonomics",
        "AUTO_ValidateErgonomics",
    }
