# -*- coding: utf-8 -*-
"""Step 42C: controlled four-band full side carrier generation."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
for extra in (str(ROOT / "AutomotiveCore"), str(ROOT / "Automotive"), str(ROOT / "tests")):
    if extra not in sys.path: sys.path.insert(0, extra)

from ai.runtime import RuntimeError as AgentError, SafeAgentRuntime  # noqa: E402
from automotive_core.spatial_ontology import validate_side_guide_network_payload  # noqa: E402
from core.geometry.full_side_master_surface import (  # noqa: E402
    STRATEGY, build_full_side_master, evaluate_full_side_master, plan_full_side_master)
from section_comparison_api import GenerateFullSideMasterCommand  # noqa: E402
from test_side_guide_network_vdl import Doc, valid_side_guide_network_payload  # noqa: E402


class Vector:
    def __init__(self, x, y, z): self.x, self.y, self.z = x, y, z


class Surface:
    Area = 1000.0
    Faces = [SimpleNamespace(Area=1000.0)]
    def isNull(self): return False
    def isValid(self): return True
    def distToShape(self, other): return (0.0, [], [])


class Compound(Surface):
    Area = 4000.0


class FakePart:
    fail = False
    @staticmethod
    def makePolygon(points): return list(points)
    @classmethod
    def makeLoft(cls, wires, solid, ruled):
        assert len(wires) == 9 and solid is False and ruled is False
        if cls.fail: raise RuntimeError("forced loft failure")
        return Surface()
    @staticmethod
    def makeCompound(shapes): assert len(shapes) == 4; return Compound()


FakeApp = SimpleNamespace(Vector=Vector, Console=SimpleNamespace(
    PrintError=lambda text: None, PrintWarning=lambda text: None, PrintMessage=lambda text: None))


class Generated:
    def __init__(self, name): self.Name = self.Label = name
    def addProperty(self, kind, name, group): setattr(self, name, None); return self


class GenerationDoc(Doc):
    def __init__(self, payload):
        super().__init__(payload); self.Name="FullSideGenerationTest"; self.opened=[]; self.committed=0; self.aborted=0
        self.recomputed=0; self.snapshot=None
    @property
    def Objects(self): return list(self.objects.values())
    def addObject(self, kind, name): obj=Generated(name); self.objects[name]=obj; return obj
    def openTransaction(self,label): self.opened.append(label); self.snapshot=set(self.objects)
    def commitTransaction(self): self.committed+=1; self.snapshot=None
    def abortTransaction(self):
        self.aborted+=1
        for name in list(self.objects):
            if name not in self.snapshot: del self.objects[name]
        self.snapshot=None
    def recompute(self): self.recomputed+=1


def _fixture():
    payload=valid_side_guide_network_payload(); result=validate_side_guide_network_payload(payload)
    assert result.ok
    return payload,result.request,GenerationDoc(payload)


def _modules():
    old=(sys.modules.get("Part"),sys.modules.get("FreeCAD"))
    sys.modules["Part"],sys.modules["FreeCAD"]=FakePart,FakeApp
    return old


def _restore(old):
    for name,value in zip(("Part","FreeCAD"),old):
        if value is None: sys.modules.pop(name,None)
        else: sys.modules[name]=value


def test_temporary_evaluation_builds_four_valid_bands():
    _payload,request,doc=_fixture()
    report=evaluate_full_side_master(doc,request,FakePart,FakeApp)
    assert report["strategy"]==STRATEGY and len(report["band_shapes"])==4
    assert report["coverage"]=="full_side_carrier_untrimmed"
    assert all(m["continuity_claim"]=="G0_only_pending_step_42D"
               for m in report["band_metrics"].values())


def test_plan_is_read_only_and_predicts_four_bands_plus_master():
    _payload,request,doc=_fixture(); before=set(doc.objects); old=_modules()
    try: plan=plan_full_side_master(doc,request,"FullSideMaster")
    finally: _restore(old)
    assert len(plan["would_create"])==5 and plan["would_modify"]==[]
    assert "G1_G2_compliance" in plan["excluded_claims"] and set(doc.objects)==before


def test_build_creates_auditable_linked_features():
    payload,request,doc=_fixture()
    old=_modules()
    try: objects=build_full_side_master(doc,request,payload,"FullSideMaster")
    finally: _restore(old)
    assert len(objects)==5
    master=doc.getObject("FullSideMaster_Complete")
    assert master.AutomotiveType=="FullSideMasterSurface" and len(master.Bands)==4
    assert master.IsTrimmed is False and master.ContinuityClaim=="G0_only_pending_step_42D"


def test_command_success_uses_one_transaction_and_one_recompute():
    payload,_request,doc=_fixture(); old=_modules(); FakePart.fail=False
    try: result=GenerateFullSideMasterCommand().run(doc,params={
        "contract_json":json.dumps(payload),"output_prefix":"FullSideMaster"})
    finally: _restore(old)
    assert result.ok and len(result.obj_names)==5
    assert doc.opened==["Générer peau maîtresse complète du flanc"]
    assert doc.committed==1 and doc.aborted==0 and doc.recomputed==1


def test_kernel_failure_rolls_back_every_output():
    payload,_request,doc=_fixture(); before=set(doc.objects); old=_modules(); FakePart.fail=True
    try: result=GenerateFullSideMasterCommand().run(doc,params={
        "contract_json":json.dumps(payload),"output_prefix":"FullSideMaster"})
    finally: FakePart.fail=False; _restore(old)
    assert not result.ok and set(doc.objects)==before
    assert doc.aborted==1 and doc.committed==0


def test_existing_output_is_blocked_before_transaction():
    payload,request,doc=_fixture(); doc.objects["FullSideMaster_Complete"]=Generated("x")
    old=_modules()
    try:
        try: plan_full_side_master(doc,request,"FullSideMaster")
        except ValueError as exc: assert "déjà présents" in str(exc)
        else: raise AssertionError("existing output accepted")
    finally: _restore(old)
    assert doc.opened==[]


class Report:
    def __init__(self,command,dry=False):
        self.ok=True; self.command=command; self.message="ok"; self.created_objects=[]
        self.modified_objects=[]; self.errors=[]; self.warnings=[]; self.dry_run=dry
        self.would_create=["FullSideMaster_Complete"] if dry else []; self.would_modify=[]


class Bridge:
    def __init__(self): self.plans=[]; self.dry=[]; self.executions=[]
    def plan(self,c,p=None,t=None): self.plans.append(c); return {"ok":True,"issues":[]}
    def dry_run(self,c,p=None,t=None): self.dry.append(c); return Report(c,True)
    def execute(self,c,p=None,t=None): self.executions.append(c); return Report(c)


def test_agent_requires_matching_human_approval():
    payload,_request,_doc=_fixture(); bridge=Bridge(); runtime=SafeAgentRuntime(bridge)
    plan=runtime.propose_full_side_master(payload)
    assert plan["status"]=="CONFIRMATION_REQUIRED" and bridge.executions==[]
    assert plan["metadata"]["continuity_claim"]=="G0_only_pending_step_42D"
    try: runtime.execute(plan["plan_id"])
    except AgentError as exc: assert "confirmation" in str(exc).lower()
    else: raise AssertionError("approval bypassed")
    runtime.confirm_and_execute(plan["plan_id"],plan["digest"])
    assert bridge.executions==["AUTO_GenerateFullSideMaster"]
