# -*- coding: utf-8 -*-
"""Step 45B: sourced-only normal thickness generation."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for e in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive"),str(ROOT/"tests")):
 if e not in sys.path:sys.path.insert(0,e)
from ai.runtime import RuntimeError as AgentError,SafeAgentRuntime
from automotive_core.spatial_ontology import validate_sheet_construction_payload
from core.geometry.sheet_body_generation import evaluate_sheet_bodies,plan_sheet_bodies,build_sheet_bodies
from section_comparison_api import GenerateSheetBodiesCommand
from test_sheet_construction_vdl import payload as unresolved_payload,Doc,Obj
class Solid:
 Solids=[object()];Volume=100.0
 def isNull(self):return False
 def isValid(self):return True
class Surface:
 fail=False
 def isNull(self):return False
 def makeThickness(self,faces,value,tolerance):
  assert faces==[] and value>0 and tolerance>=0
  if self.fail:raise RuntimeError("kernel")
  return Solid()
def sourced_payload():
 p=unresolved_payload()
 for i,s in enumerate(p["specifications"]):
  s["maturity"]="sourced";s["material"]={"grade":"TEST_GRADE_%d"%i,"thickness_mm":0.7+i*0.1,"source_id":"TEST:SOURCED:MATERIAL"};s["draw"]={"direction":[1.0,0.0,0.0],"max_deviation_deg":1.0,"source_id":"TEST:SOURCED:DRAW"};s["edge_treatments"]=[{"id":"edge_%d"%i,"boundary_role":"outer","treatment":"trim_only","width_mm":None,"angle_deg":None,"inside_radius_mm":None,"interface_id":"none","target_gfe":"GFE11","source_id":"TEST:SOURCED:EDGE"}]
 return p
class GenDoc(Doc):
 def __init__(self,p):
  super().__init__(p)
  for s in p["specifications"]:
   specialized=self.getObject(s["source_specialized_zone"]["object_name"]);source=Obj("Source_"+s["zone_role"]);source.Shape=Surface();specialized.SourceZone=source
def fixture():
 p=sourced_payload();v=validate_sheet_construction_payload(p);assert v.ok,v.issues;return p,v.request,GenDoc(p)
def test_unresolved_contract_is_blocked_before_kernel():
 p=unresolved_payload();v=validate_sheet_construction_payload(p);d=GenDoc(p)
 try:plan_sheet_bodies(d,v.request,"Body")
 except ValueError as exc:assert "sourced" in str(exc)
 else:raise AssertionError("unresolved accepted")
def test_dry_run_builds_five_temporary_solids_without_mutation():
 p,r,d=fixture();before=set(d.objects);plan=plan_sheet_bodies(d,r,"Body")
 assert len(plan["would_create"])==5 and plan["would_modify"]==[] and set(d.objects)==before
 assert all(m["solid_count"]==1 for m in plan["metrics"].values())
def test_generation_uses_normal_make_thickness_and_creates_auditable_bodies():
 p,r,d=fixture();created=build_sheet_bodies(d,r,p,"Body")
 assert len(created)==5 and all(o.AutomotiveType=="SheetBody" for o in created)
 assert all(o.GenerationStrategy=="toposhape_make_thickness_v1" and o.SourceMutated is False for o in created)
def test_non_trim_edge_operations_are_explicitly_blocked():
 p=sourced_payload();p["specifications"][0]["edge_treatments"][0].update(treatment="hem",width_mm=10.0,angle_deg=180.0,inside_radius_mm=1.0)
 v=validate_sheet_construction_payload(p);assert v.ok;d=GenDoc(p)
 try:plan_sheet_bodies(d,v.request,"Body")
 except ValueError as exc:assert "non supportés" in str(exc)
 else:raise AssertionError("fake hem generated")
def test_kernel_failure_aborts_whole_command_transaction():
 p,r,d=fixture();before=set(d.objects);d.getObject("SideGFE_FrontFender").SourceZone.Shape.fail=True
 result=GenerateSheetBodiesCommand().run(d,params={"contract_json":json.dumps(p),"output_prefix":"Body"})
 assert not result.ok and set(d.objects)==before and d.aborted==1 and d.committed==0
def test_command_success_is_one_transaction():
 p,r,d=fixture();result=GenerateSheetBodiesCommand().run(d,params={"contract_json":json.dumps(p),"output_prefix":"Body"})
 assert result.ok and len(result.obj_names)==5 and d.committed==1 and d.recomputed==1
class Report:
 def __init__(self,c,d=False):
  self.ok=True;self.command=c;self.message="ok";self.created_objects=[];self.modified_objects=[];self.errors=[];self.warnings=[];self.dry_run=d;self.would_create=[];self.would_modify=[]
class Bridge:
 def __init__(self):self.p=[];self.d=[];self.e=[]
 def plan(self,c,p=None,t=None):self.p.append(c);return {"ok":True,"issues":[]}
 def dry_run(self,c,p=None,t=None):self.d.append(c);return Report(c,True)
 def execute(self,c,p=None,t=None):self.e.append(c);return Report(c)
def test_agent_rejects_unresolved_before_bridge_and_requires_approval_when_sourced():
 b=Bridge();runtime=SafeAgentRuntime(b)
 try:runtime.propose_sheet_body_generation(unresolved_payload())
 except AgentError:pass
 else:raise AssertionError("unresolved agent plan accepted")
 assert b.p==[]
 p=sourced_payload();plan=runtime.propose_sheet_body_generation(p)
 assert plan["status"]=="CONFIRMATION_REQUIRED" and b.p==["AUTO_GenerateSheetBodies"] and b.e==[]
 runtime.confirm_and_execute(plan["plan_id"],plan["digest"]);assert b.e==["AUTO_GenerateSheetBodies"]
