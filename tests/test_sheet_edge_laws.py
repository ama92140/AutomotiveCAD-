# -*- coding: utf-8 -*-
"""Step 45D: sourced variable edge laws."""
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for e in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive"),str(ROOT/"tests")):
 if e not in sys.path:sys.path.insert(0,e)
from automotive_core.spatial_ontology import validate_sheet_edge_law_payload
from core.geometry.sheet_edge_laws import evaluate_sheet_edge_laws,plan_sheet_edge_laws,build_sheet_edge_laws
from section_comparison_api import CreateSheetEdgeLawsCommand
from ai.runtime import SafeAgentRuntime
from test_sheet_construction_vdl import Obj,Doc as BaseDoc
def payload():
 st=lambda s,w,a,r,c:{"s":s,"width_mm":w,"angle_deg":a,"inside_radius_mm":r,"relief_mm":1.0,"clearance_mm":c,"source_id":"TEST:scan"}
 return {"schema_version":"sheet-edge-law-vdl-1.0","request_id":"edge-law-test-001","edge_frame_request_id":"edge-frame-test-001","zone":"sheet_edge_laws","frame":"vehicle.VODM","side":"left","laws":[{"id":"front_door_seal","zone_role":"front_door","edge_frame_object":"EdgeFrame_FrontDoorBelt","edge_id":"beltline","treatment":"seal_flange","interpolation":"linear","stations":[st(0,12,90,2,4),st(.5,14,92,2.5,5),st(1,16,94,3,6)],"interface":{"id":"seal","type":"joint_support","counterpart_object":"Joint_FrontDoor","counterpart_gfe":"GFE32","source_id":"TEST:interface"},"source_id":"TEST:law"}],"validation":{"samples_per_law":5,"max_width_slope_mm_per_s":10,"max_angle_slope_deg_per_s":10,"max_radius_slope_mm_per_s":4,"minimum_clearance_mm":3},"intent":{"create_geometry":False,"allow_inference":False,"auto_smooth":False,"auto_complete_stations":False,"mutate_edge_frames":False},"provenance":{"source_id":"TEST:45D"}}
class Doc(BaseDoc):
 def __init__(self):
  self.Name="EdgeLawTest";self.objects={};self.opened=[];self.committed=0;self.aborted=0;self.recomputed=0;self.snapshot=None
  f=Obj("EdgeFrame_FrontDoorBelt");f.AutomotiveType="SheetEdgeFrame";f.EdgeId="beltline";self.objects[f.Name]=f
  j=Obj("Joint_FrontDoor");j.GFECode="GFE32";self.objects[j.Name]=j
def fixture():
 p=payload();v=validate_sheet_edge_law_payload(p);assert v.ok,v.issues;return p,v.request,Doc()
def test_contract_is_non_mutating_and_complete():
 p=payload();before=copy.deepcopy(p);v=validate_sheet_edge_law_payload(p);assert v.ok and p==before
def test_domain_and_no_auto_completion_are_enforced():
 p=payload();p["laws"][0]["stations"]=p["laws"][0]["stations"][1:];p["intent"]["auto_complete_stations"]=True
 codes={x.code for x in validate_sheet_edge_law_payload(p).issues};assert {"INCOMPLETE_DOMAIN","UNSAFE_INTENT"}<=codes
def test_linear_sampling_is_deterministic():
 p,r,d=fixture();x=evaluate_sheet_edge_laws(d,r)["laws"]["front_door_seal"]["samples"]
 assert len(x)==5 and x[0]["width_mm"]==12 and x[2]["width_mm"]==14 and x[-1]["width_mm"]==16
def test_excessive_transition_and_clearance_are_blocking():
 p=payload();p["laws"][0]["stations"][1]["width_mm"]=30;v=validate_sheet_edge_law_payload(p)
 try:evaluate_sheet_edge_laws(Doc(),v.request)
 except ValueError as exc:assert "Transition" in str(exc)
 else:raise AssertionError("slope accepted")
 p=payload();p["laws"][0]["stations"][1]["clearance_mm"]=2;v=validate_sheet_edge_law_payload(p)
 try:evaluate_sheet_edge_laws(Doc(),v.request)
 except ValueError as exc:assert "Jeu interface" in str(exc)
 else:raise AssertionError("clearance accepted")
def test_counterpart_gfe_is_verified_against_document():
 p,r,d=fixture();d.getObject("Joint_FrontDoor").GFECode="GFE31"
 try:evaluate_sheet_edge_laws(d,r)
 except ValueError as exc:assert "GFE interface" in str(exc)
 else:raise AssertionError("wrong GFE accepted")
def test_dry_run_and_build_create_descriptors_not_geometry():
 p,r,d=fixture();before=set(d.objects);plan=plan_sheet_edge_laws(d,r,"EdgeLaw");assert plan["creates_geometry"] is False and set(d.objects)==before
 o=build_sheet_edge_laws(d,r,p,"EdgeLaw")[0];assert o.AutomotiveType=="SheetEdgeLaw" and o.CreatesGeometry is False and o.SourceMutated is False
def test_command_one_transaction():
 p,r,d=fixture();result=CreateSheetEdgeLawsCommand().run(d,params={"contract_json":json.dumps(p),"output_prefix":"EdgeLaw"});assert result.ok and len(result.obj_names)==1 and d.committed==1
class Report:
 def __init__(self,c,d=False):self.ok=True;self.command=c;self.message="ok";self.created_objects=[];self.modified_objects=[];self.errors=[];self.warnings=[];self.dry_run=d;self.would_create=[];self.would_modify=[]
class Bridge:
 def __init__(self):self.p=[];self.e=[]
 def plan(self,c,p=None,t=None):self.p.append(c);return {"ok":True,"issues":[]}
 def dry_run(self,c,p=None,t=None):return Report(c,True)
 def execute(self,c,p=None,t=None):self.e.append(c);return Report(c)
def test_agent_requires_human_confirmation():
 b=Bridge();runtime=SafeAgentRuntime(b);plan=runtime.propose_sheet_edge_laws(payload());assert plan["status"]=="CONFIRMATION_REQUIRED" and b.e==[]
 runtime.confirm_and_execute(plan["plan_id"],plan["digest"]);assert b.e==["AUTO_CreateSheetEdgeLaws"]
