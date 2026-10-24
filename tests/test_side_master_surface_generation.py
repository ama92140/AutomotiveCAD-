# -*- coding: utf-8 -*-
"""Step 40: controlled first Side Master surface generation."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
for extra in (str(ROOT), str(ROOT / "Automotive"), str(ROOT / "AutomotiveCore"),
              str(ROOT / "tests")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from ai.runtime import RuntimeError as AgentRuntimeError, SafeAgentRuntime  # noqa: E402
from automotive_core.spatial_ontology import validate_side_master_payload  # noqa: E402
from core.geometry.side_master_surface import plan_side_master_surface  # noqa: E402
from section_comparison_api import GenerateSideMasterSurfaceCommand  # noqa: E402
from test_side_master_vdl_document_validation import contract_and_document  # noqa: E402


class GeneratedObject:
    def __init__(self, name):
        self.Name = name
        self.Label = name

    def addProperty(self, _kind, name, _group):
        setattr(self, name, None)
        return self


class GenerationDocument:
    def __init__(self, source_doc):
        self.Name = "SideMasterGenerationTest"
        self._objects = dict(source_doc._objects)
        self.opened = []
        self.committed = 0
        self.aborted = 0
        self.recomputed = 0
        self._snapshot = None

    @property
    def Objects(self):
        return list(self._objects.values())

    def getObject(self, name):
        return self._objects.get(name)

    def addObject(self, _kind, name):
        obj = GeneratedObject(name)
        self._objects[name] = obj
        return obj

    def openTransaction(self, label):
        self.opened.append(label)
        self._snapshot = set(self._objects)

    def commitTransaction(self):
        self.committed += 1
        self._snapshot = None

    def abortTransaction(self):
        self.aborted += 1
        for name in list(self._objects):
            if name not in self._snapshot:
                del self._objects[name]
        self._snapshot = None

    def recompute(self):
        self.recomputed += 1


class Face:
    Area = 123456.0


class SurfaceShape:
    Faces = [Face()]

    def isNull(self):
        return False

    def isValid(self):
        return True


class FakePart:
    fail = False

    @classmethod
    def makeRuledSurface(cls, first, second):
        assert first is not None and second is not None
        if cls.fail:
            raise RuntimeError("forced kernel failure")
        return SurfaceShape()

    @staticmethod
    def Wire(edges):
        return SimpleNamespace(Edges=list(edges))


class Report:
    def __init__(self, command, ok=True, dry_run=False):
        self.ok = ok
        self.command = command
        self.message = "ok" if ok else "failed"
        self.created_objects = []
        self.modified_objects = []
        self.errors = []
        self.warnings = []
        self.dry_run = dry_run
        self.would_create = ["SideMasterSurface"] if dry_run and ok else []
        self.would_modify = []


class Bridge:
    def __init__(self):
        self.plans, self.dry_runs, self.executions = [], [], []

    def plan(self, command, params=None, targets=None):
        self.plans.append((command, params or {}, targets or []))
        return {"ok": True, "issues": []}

    def dry_run(self, command, params=None, targets=None):
        self.dry_runs.append((command, params or {}, targets or []))
        return Report(command, dry_run=True)

    def execute(self, command, params=None, targets=None):
        self.executions.append((command, params or {}, targets or []))
        return Report(command)


class _Raises:
    def __init__(self, exception, text):
        self.exception, self.text = exception, text

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        assert kind is not None and issubclass(kind, self.exception)
        assert self.text.lower() in str(value).lower()
        return True


def _fixture():
    payload, request, source = contract_and_document()
    return payload, request, GenerationDocument(source)


def test_generation_plan_is_deterministic_and_read_only():
    _payload, request, doc = _fixture()
    before = set(doc._objects)
    plan = plan_side_master_surface(doc, request, "SideMasterSurface")
    assert plan["status"] == "READY"
    assert plan["strategy"] == "ruled_beltline_rocker_v1"
    assert plan["source_roles"] == ["beltline", "rocker"]
    assert plan["coverage"] == "lower_side_band_only"
    assert plan["would_create"] == ["SideMasterSurface"]
    assert set(doc._objects) == before


def test_command_dry_run_revalidates_and_predicts_one_object_without_transaction():
    payload, _request, doc = _fixture()
    command = GenerateSideMasterSurfaceCommand()
    params = command.validate_params({
        "contract_json": json.dumps(payload), "output_name": "SideMasterSurface"})
    report = command.dry_run_report(doc, params, None)
    assert report["would_create"] == ["SideMasterSurface"]
    assert doc.opened == [] and doc.committed == 0 and doc.aborted == 0


def test_success_creates_one_auditable_surface_in_one_transaction():
    payload, _request, doc = _fixture()
    previous = sys.modules.get("Part")
    sys.modules["Part"] = FakePart
    FakePart.fail = False
    try:
        result = GenerateSideMasterSurfaceCommand().run(doc, params={
            "contract_json": json.dumps(payload), "output_name": "SideMasterSurface"})
    finally:
        if previous is None:
            sys.modules.pop("Part", None)
        else:
            sys.modules["Part"] = previous
    assert result.ok and result.obj_names == ["SideMasterSurface"]
    obj = doc.getObject("SideMasterSurface")
    assert obj.AutomotiveType == "SideMasterSurface"
    assert obj.GenerationStrategy == "ruled_beltline_rocker_v1"
    assert obj.SourceRoles == ["beltline", "rocker"]
    assert obj.FaceCount == 1 and obj.AreaMM2 > 0 and obj.IsValid is True
    assert doc.opened == ["Générer surface maîtresse du flanc"]
    assert doc.committed == 1 and doc.aborted == 0 and doc.recomputed == 1


def test_kernel_failure_aborts_transaction_and_leaves_document_intact():
    payload, _request, doc = _fixture()
    before = set(doc._objects)
    previous = sys.modules.get("Part")
    sys.modules["Part"] = FakePart
    FakePart.fail = True
    try:
        result = GenerateSideMasterSurfaceCommand().run(doc, params={
            "contract_json": json.dumps(payload), "output_name": "SideMasterSurface"})
    finally:
        FakePart.fail = False
        if previous is None:
            sys.modules.pop("Part", None)
        else:
            sys.modules["Part"] = previous
    assert not result.ok
    assert set(doc._objects) == before
    assert doc.committed == 0 and doc.aborted == 1 and doc.recomputed == 0


def test_existing_output_is_blocked_before_any_transaction():
    payload, request, doc = _fixture()
    doc._objects["SideMasterSurface"] = GeneratedObject("SideMasterSurface")
    with _Raises(ValueError, "existe déjà"):
        plan_side_master_surface(doc, request, "SideMasterSurface")
    command = GenerateSideMasterSurfaceCommand()
    params = command.validate_params({"contract_json": json.dumps(payload),
                                      "output_name": "SideMasterSurface"})
    with _Raises(Exception, "existe déjà"):
        command.dry_run_report(doc, params, None)
    assert doc.opened == []


def test_agent_path_requires_matching_human_confirmation_digest():
    payload, _request, _doc = _fixture()
    bridge = Bridge()
    runtime = SafeAgentRuntime(bridge)
    plan = runtime.propose_side_master_generation(payload)
    assert plan["status"] == "CONFIRMATION_REQUIRED"
    assert plan["metadata"]["coverage"] == "lower_side_band_only"
    assert [item[0] for item in bridge.dry_runs] == ["AUTO_GenerateSideMasterSurface"]
    assert bridge.executions == []
    with _Raises(AgentRuntimeError, "confirmation"):
        runtime.execute(plan["plan_id"])
    executed = runtime.confirm_and_execute(plan["plan_id"], plan["digest"])
    assert executed["status"] == "EXECUTED"
    assert [item[0] for item in bridge.executions] == ["AUTO_GenerateSideMasterSurface"]


def test_agent_path_rejects_modified_digest():
    payload, _request, _doc = _fixture()
    runtime = SafeAgentRuntime(Bridge())
    plan = runtime.propose_side_master_generation(payload)
    with _Raises(AgentRuntimeError, "empreinte"):
        runtime.confirm(plan["plan_id"], "bad-digest")


def test_invalid_side_master_is_rejected_before_bridge_planning():
    payload, _request, _doc = _fixture()
    payload["curves"][0]["role"] = "invalid"
    bridge = Bridge()
    with _Raises(AgentRuntimeError, "refusé"):
        SafeAgentRuntime(bridge).propose_side_master_generation(payload)
    assert bridge.plans == [] and bridge.dry_runs == [] and bridge.executions == []
