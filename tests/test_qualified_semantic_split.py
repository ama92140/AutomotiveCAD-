# -*- coding: utf-8 -*-
"""Step 43: mandatory 42D gate before semantic zone creation."""
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for extra in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive"),str(ROOT/"tests")):
    if extra not in sys.path:sys.path.insert(0,extra)
from ai.runtime import RuntimeError as AgentError,SafeAgentRuntime
from automotive_core.spatial_ontology import validate_semantic_split_payload,validate_full_side_quality_payload
from core.geometry.qualified_semantic_split import plan_qualified_semantic_split,build_qualified_semantic_split
from test_automotive_core_semantic_split_vdl import valid_semantic_split_payload
from test_full_side_quality import valid_quality_payload
import section_comparison_api

def contracts():
    sp=valid_semantic_split_payload(); qp=valid_quality_payload()
    sp["frame"]=qp["frame"];sp["side"]=qp["side"]
    sp["master_surface"]={"object_name":qp["master_object"],"subelement":"",
      "expected_type":"FullSideMasterSurface","source_request_id":qp["source_request_id"]}
    sr=validate_semantic_split_payload(sp);qr=validate_full_side_quality_payload(qp)
    assert sr.ok and qr.ok
    return sp,sr.request,qp,qr.request
def qualified(doc,request):return {"verdict":"QUALIFIED","checks":[{}]*25,"failed_checks":[],"unavailable_checks":[]}
def rejected(doc,request):return {"verdict":"REJECTED","checks":[],"failed_checks":["G1"],"unavailable_checks":[]}
def planner(doc,request,prefix):return {"status":"READY","would_create":[prefix+"_FrontFender"],"would_modify":[],"mutated":False}
class Obj:
    def __init__(self,name):self.Name=name
    def addProperty(self,kind,name,group):setattr(self,name,None)
def builder(doc,request,payload,prefix):return [Obj(prefix+"_"+z.role) for z in request.zones]

def test_plan_requires_and_records_qualified_gate():
    sp,sr,qp,qr=contracts();report=plan_qualified_semantic_split(None,sr,qr,"Zone",qualified,planner)
    assert report["qualification_gate"]=="PASSED" and report["quality_check_count"]==25
def test_rejected_quality_blocks_before_split_planner():
    sp,sr,qp,qr=contracts();called=[]
    try:plan_qualified_semantic_split(None,sr,qr,"Zone",rejected,lambda *a:called.append(1))
    except ValueError as exc:assert "non qualifié" in str(exc)
    else:raise AssertionError("rejected carrier accepted")
    assert called==[]
def test_mismatched_master_request_frame_or_side_is_blocked():
    sp,sr,qp,qr=contracts()
    for field,value in (("master_object","Other"),("source_request_id","Other"),("frame","Other")):
        bad=copy.deepcopy(qp);bad[field]=value;q=validate_full_side_quality_payload(bad)
        assert q.ok
        try:plan_qualified_semantic_split(None,sr,q.request,"Zone",qualified,planner)
        except ValueError:pass
        else:raise AssertionError("mismatched contracts accepted")
def test_build_persists_quality_evidence_on_all_five_zones():
    sp,sr,qp,qr=contracts();created=build_qualified_semantic_split(None,sr,sp,qr,qp,"Zone",qualified,builder)
    assert len(created)==5
    assert all(o.QualityVerdict=="QUALIFIED" and o.QualityRequestId==qr.request_id for o in created)
    assert all(json.loads(o.QualityReportJSON)["verdict"]=="QUALIFIED" for o in created)
def test_build_never_calls_zone_builder_after_quality_failure():
    sp,sr,qp,qr=contracts();called=[]
    try:build_qualified_semantic_split(None,sr,sp,qr,qp,"Zone",rejected,lambda *a:called.append(1))
    except ValueError:pass
    else:raise AssertionError("builder called")
    assert called==[]

class Report:
    def __init__(self,c,d=False):
        self.ok=True;self.command=c;self.message="ok";self.created_objects=[];self.modified_objects=[]
        self.errors=[];self.warnings=[];self.dry_run=d;self.would_create=["QualifiedZone_FrontFender"] if d else [];self.would_modify=[]
class Bridge:
    def __init__(self):self.plans=[];self.dry=[];self.executions=[]
    def plan(self,c,p=None,t=None):self.plans.append(c);return {"ok":True,"issues":[]}
    def dry_run(self,c,p=None,t=None):self.dry.append(c);return Report(c,True)
    def execute(self,c,p=None,t=None):self.executions.append(c);return Report(c)
def test_agent_uses_only_gated_command_and_requires_approval():
    sp,sr,qp,qr=contracts();b=Bridge();runtime=SafeAgentRuntime(b)
    plan=runtime.propose_qualified_semantic_split(sp,qp)
    assert plan["status"]=="CONFIRMATION_REQUIRED" and b.plans==["AUTO_CreateQualifiedSemanticZones"]
    assert plan["metadata"]["quality_gate"]=="mandatory_recheck" and b.executions==[]
    try:runtime.execute(plan["plan_id"])
    except AgentError:pass
    else:raise AssertionError("approval bypassed")
    runtime.confirm_and_execute(plan["plan_id"],plan["digest"]);assert b.executions==["AUTO_CreateQualifiedSemanticZones"]
def test_command_registered_and_predicts_exactly_five_zones():
    from automotive_core import command_registry
    command=command_registry.get_spec("AUTO_CreateQualifiedSemanticZones").command
    sp,sr,qp,qr=contracts();params=command.validate_params({"split_contract_json":json.dumps(sp),
      "quality_contract_json":json.dumps(qp),"output_prefix":"Q"})
    assert command.predict_created(params,None)==["Q_FrontFender","Q_FrontDoor","Q_RearDoor","Q_QuarterPanel","Q_RockerShared"]
