# -*- coding: utf-8 -*-
"""Step 45F: sourced multi-stage rolled hems."""
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for e in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive"),str(ROOT/"tests")):
 if e not in sys.path:sys.path.insert(0,e)
from automotive_core.spatial_ontology import validate_sheet_hem_payload
from core.geometry.sheet_hem_generation import evaluate_sheet_hems,plan_sheet_hems,build_sheet_hems
from test_sheet_edge_geometry import V,Edge,Face,SourceShape,Solid
from test_sheet_construction_vdl import Obj,Doc as BaseDoc
class Shell:
 def makeThickness(self,faces,t,tol):return Solid(100)
class Surface:Faces=[]
class FakePart:
 Vector=V
 @staticmethod
 def makePolygon(points):return points
 @staticmethod
 def makeRuledSurface(a,b):return Surface()
 @staticmethod
 def makeShell(faces):return Shell()
def payload():
 stage=lambda i,k,a,r,g,n:{"id":i,"kind":k,"angle_deg":a,"bend_radius_mm":r,"interskin_gap_mm":g,"roll_segments":n,"source_id":"TEST:process"}
 return {"schema_version":"sheet-hem-vdl-1.0","request_id":"hem-test-001","edge_law_request_id":"edge-law-test-hem","zone":"sheet_hems","frame":"vehicle.VODM","side":"left","items":[{"id":"front_door_outer_hem","edge_law_object":"EdgeLaw_FrontDoorHem","strategy":"rolled_profile_shell_thickness_v1","width_definition":"developed_length","stages":[stage("pre","pre_hem",90,2.35,4,4),stage("close","final_hem",180,1.85,3,8)],"collision_objects":["MechanismEnvelope"],"interface_objects":["Joint_FrontDoor"],"source_id":"TEST:item"}],"validation":{"geometry_tolerance_mm":.01,"minimum_volume_mm3":1,"maximum_collision_volume_mm3":0,"minimum_interskin_gap_mm":2.5,"maximum_interskin_gap_mm":4.5,"maximum_gap_change_mm":.01,"run_bop_check":True},"intent":{"create_geometry":True,"fuse_source_body":False,"mutate_source_body":False,"auto_repair":False,"allow_inference":False,"auto_complete_stages":False},"provenance":{"source_id":"TEST:45F"}}
class Doc(BaseDoc):
 def __init__(self):
  self.Name="HemTest";self.objects={};self.opened=[];self.committed=0;self.aborted=0;self.recomputed=0;self.snapshot=None
  b=Obj("SheetBody_FrontDoor");b.AutomotiveType="SheetBody";b.Shape=SourceShape();b.ThicknessMM=.7;self.objects[b.Name]=b
  f=Obj("EdgeFrame_FrontDoorHem");f.AutomotiveType="SheetEdgeFrame";f.SourceBody=b;f.EdgeIndex=1;f.FaceIndex=1;f.OutwardBinormal=V(0,1,0);f.MaterialNormal=V(0,0,1);self.objects[f.Name]=f
  l=Obj("EdgeLaw_FrontDoorHem");l.AutomotiveType="SheetEdgeLaw";l.Treatment="hem";l.EdgeFrame=f;l.SamplesJSON=json.dumps([{"s":0,"width_mm":20},{"s":.5,"width_mm":21},{"s":1,"width_mm":22}]);self.objects[l.Name]=l
  c=Obj("MechanismEnvelope");c.Shape=object();self.objects[c.Name]=c
  j=Obj("Joint_FrontDoor");j.GFECode="GFE32";self.objects[j.Name]=j
def fixture():
 p=payload();v=validate_sheet_hem_payload(p);assert v.ok,v.issues;return p,v.request,Doc()
def test_contract_requires_ordered_complete_sourced_process():
 p=payload();before=copy.deepcopy(p);assert validate_sheet_hem_payload(p).ok and p==before
 p["items"][0]["stages"].reverse();p["intent"]["auto_complete_stages"]=True
 codes={x.code for x in validate_sheet_hem_payload(p).issues};assert {"INVALID_STAGE_SEQUENCE","INCOMPLETE_HEM_SEQUENCE","UNSAFE_INTENT"}<=codes
def test_two_rolled_stage_solids_and_profile_metrics():
 p,r,d=fixture();stages=evaluate_sheet_hems(d,r,FakePart)["items"]["front_door_outer_hem"]
 assert len(stages)==2 and stages[0]["metrics"]["profile_rail_count"]==6 and stages[1]["metrics"]["profile_rail_count"]==10
 assert stages[1]["metrics"]["predicted_gap_mm"]==3.0
def test_gap_radius_thickness_incoherence_is_blocking():
 p=payload();p["items"][0]["stages"][1]["interskin_gap_mm"]=3.5;v=validate_sheet_hem_payload(p)
 try:evaluate_sheet_hems(Doc(),v.request,FakePart)
 except RuntimeError as exc:assert "incohérent" in str(exc)
 else:raise AssertionError("incoherent gap accepted")
def test_non_hem_law_and_invalid_interface_are_blocked():
 p,r,d=fixture();d.getObject("EdgeLaw_FrontDoorHem").Treatment="flange"
 try:evaluate_sheet_hems(d,r,FakePart)
 except ValueError as exc:assert "treatment=hem" in str(exc)
 else:raise AssertionError("non hem accepted")
 p,r,d=fixture();d.getObject("Joint_FrontDoor").GFECode="GFE43"
 try:evaluate_sheet_hems(d,r,FakePart)
 except ValueError as exc:assert "hors GFE13/GFE32/GFE14" in str(exc)
 else:raise AssertionError("invalid interface accepted")
def test_dry_run_and_build_keep_every_stage_separate():
 p,r,d=fixture();before=set(d.objects);plan=plan_sheet_hems(d,r,"Hem",FakePart);assert len(plan["would_create"])==2 and set(d.objects)==before and plan["fused"] is False
 created=build_sheet_hems(d,r,p,"Hem",FakePart);assert len(created)==2 and all(x.AutomotiveType=="SheetHemStage" and x.SourceFused is False for x in created)
def test_command_transaction_and_agent_confirmation():
 sys.modules["Part"]=FakePart;p,r,d=fixture();from section_comparison_api import GenerateSheetHemsCommand
 result=GenerateSheetHemsCommand().run(d,params={"contract_json":json.dumps(p),"output_prefix":"Hem"});assert result.ok and len(result.obj_names)==2 and d.committed==1
 from ai.runtime import SafeAgentRuntime
 class Report:
  def __init__(self,c,d=False):self.ok=True;self.command=c;self.message="ok";self.created_objects=[];self.modified_objects=[];self.errors=[];self.warnings=[];self.dry_run=d;self.would_create=[];self.would_modify=[]
 class Bridge:
  def __init__(self):self.e=[]
  def plan(self,c,p=None,t=None):return {"ok":True,"issues":[]}
  def dry_run(self,c,p=None,t=None):return Report(c,True)
  def execute(self,c,p=None,t=None):self.e.append(c);return Report(c)
 b=Bridge();runtime=SafeAgentRuntime(b);plan=runtime.propose_sheet_hems(p);assert plan["status"]=="CONFIRMATION_REQUIRED" and b.e==[]
 runtime.confirm_and_execute(plan["plan_id"],plan["digest"]);assert b.e==["AUTO_GenerateSheetHems"]
