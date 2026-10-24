# -*- coding: utf-8 -*-
"""Step 41B: projection helpers and approval-gated agent route."""

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
for extra in (str(ROOT / "Automotive"), str(ROOT / "AutomotiveCore"), str(ROOT / "tests")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from ai.runtime import RuntimeError as AgentRuntimeError, SafeAgentRuntime  # noqa: E402
from core.geometry.semantic_split_execution import _project, _slice_points  # noqa: E402
from test_automotive_core_semantic_split_vdl import valid_semantic_split_payload  # noqa: E402


class Vector:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z


class App:
    Vector = Vector


class Projected:
    def __init__(self, length):
        self.Length = length
        self.Edges = [object()]

    def isNull(self):
        return False


class Master:
    def __init__(self, reject_positive=False):
        self.calls = []
        self.reject_positive = reject_positive

    def makeParallelProjection(self, source, vector):
        self.calls.append((source, vector.y))
        if self.reject_positive and vector.y > 0:
            raise RuntimeError("no hit")
        return Projected(10.0 if vector.y > 0 else 8.0)


class Report:
    def __init__(self, command, dry_run=False):
        self.ok, self.command, self.message = True, command, "ok"
        self.created_objects, self.modified_objects = [], []
        self.errors, self.warnings, self.dry_run = [], [], dry_run
        self.would_create = ["SemanticZone_FrontFender"] if dry_run else []
        self.would_modify = []


class Bridge:
    def __init__(self):
        self.plans, self.dry_runs, self.executions = [], [], []

    def plan(self, command, params=None, targets=None):
        self.plans.append(command)
        return {"ok": True, "issues": []}

    def dry_run(self, command, params=None, targets=None):
        self.dry_runs.append(command)
        return Report(command, True)

    def execute(self, command, params=None, targets=None):
        self.executions.append(command)
        return Report(command)


def test_projection_uses_both_y_directions_and_selects_deterministically():
    master = Master()
    projected, direction = _project(master, object(), App, True)
    assert projected.Length == 10.0 and direction == "+Y"
    assert [call[1] for call in master.calls] == [1.0, -1.0]


def test_projection_falls_back_to_negative_y_when_positive_has_no_hit():
    master = Master(reject_positive=True)
    projected, direction = _project(master, object(), App, True)
    assert projected.Length == 8.0 and direction == "-Y"


def test_normalized_parameter_slice_interpolates_and_reverses():
    points = [(0, 0, 0), (10, 0, 0), (20, 0, 0)]
    assert _slice_points(points, 0.25, 0.75)[0] == (5.0, 0.0, 0.0)
    assert _slice_points(points, 0.75, 0.25)[0] == (15.0, 0.0, 0.0)


def test_agent_semantic_split_stops_before_execution_and_requires_digest():
    bridge = Bridge()
    runtime = SafeAgentRuntime(bridge)
    plan = runtime.propose_semantic_split(valid_semantic_split_payload())
    assert plan["status"] == "CONFIRMATION_REQUIRED"
    assert bridge.plans == ["AUTO_CreateSemanticSplitZones"]
    assert bridge.dry_runs == ["AUTO_CreateSemanticSplitZones"]
    assert bridge.executions == []
    try:
        runtime.execute(plan["plan_id"])
    except AgentRuntimeError as exc:
        assert "confirmation" in str(exc).lower()
    else:
        raise AssertionError("execution must require approval")
    executed = runtime.confirm_and_execute(plan["plan_id"], plan["digest"])
    assert executed["status"] == "EXECUTED"
    assert bridge.executions == ["AUTO_CreateSemanticSplitZones"]


def test_agent_rejects_invalid_contract_before_bridge_plan():
    payload = valid_semantic_split_payload()
    payload["projection"]["axis"] = "Z"
    bridge = Bridge()
    try:
        SafeAgentRuntime(bridge).propose_semantic_split(payload)
    except AgentRuntimeError as exc:
        assert "refusé" in str(exc)
    else:
        raise AssertionError("invalid contract accepted")
    assert bridge.plans == [] and bridge.dry_runs == []


def test_command_is_registered_with_five_predicted_outputs():
    from automotive_core import command_registry
    assert command_registry.is_registered("AUTO_CreateSemanticSplitZones")
    command = command_registry.get_spec("AUTO_CreateSemanticSplitZones").command
    params = command.validate_params({"contract_json": json.dumps(
        valid_semantic_split_payload()), "output_prefix": "Zone"})
    assert command.predict_created(params, None) == [
        "Zone_FrontFender", "Zone_FrontDoor", "Zone_RearDoor",
        "Zone_QuarterPanel", "Zone_RockerShared"]
