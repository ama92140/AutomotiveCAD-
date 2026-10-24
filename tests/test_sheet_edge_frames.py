# -*- coding: utf-8 -*-
"""Step 45C: sourced local edge frames."""
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for e in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive"),str(ROOT/"tests")):
 if e not in sys.path:sys.path.insert(0,e)
from automotive_core.spatial_ontology import validate_sheet_edge_frame_payload
from core.geometry.sheet_edge_frames import evaluate_sheet_edge_frames,plan_sheet_edge_frames,build_sheet_edge_frames
from section_comparison_api import CreateSheetEdgeFramesCommand
from ai.runtime import SafeAgentRuntime
from test_sheet_construction_vdl import Obj,Doc as BaseDoc
class V:
 def __init__(self,x,y,z):self.x=x;self.y=y;self.z=z
class Edge:
 ParameterRange=(0.,10.)
 def valueAt(self,u):return V(u,0,0)
 def tangentAt(self,u):return V(1,0,0)
class Surf:
 def parameter(self,p):return (p.x,0.)
class Face:
 Surface=Surf()
 def normalAt(self,u,v):return V(0,0,1)
class Shape:Edges=[Edge()];Faces=[Face()]
def payload():
 return {"schema_version":"sheet-edge-frame-vdl-1.0","request_id":"edge-frame-test-001","sheet_request_id":"sheet-test-001","zone":"sheet_edge_frames","frame":"vehicle.VODM","side":"left","definitions":[{"id":"front_door_belt","zone_role":"front_door","source_body_object":"SheetBody_FrontDoor","edge_id":"beltline","edge_index":1,"face_index":1,"parameter":0.5,"material_side":"negative_normal","tangent_orientation":"edge_forward","outward_hint":[0,1,0],"source_id":"TEST:edge:survey"}],"validation":{"orthogonality_tolerance":1e-6,"outward_alignment_min":0.99,"unit_tolerance":1e-6},"intent":{"create_geometry":True,"allow_inference":False,"auto_flip_frames":False,"mutate_source_bodies":False},"provenance":{"source_id":"TEST:45C"}}
class Doc(BaseDoc):
 def __init__(self):
  self.Name="EdgeFrameTest";self.objects={};self.opened=[];self.committed=0;self.aborted=0;self.recomputed=0;self.snapshot=None
  o=Obj("SheetBody_FrontDoor");o.AutomotiveType="SheetBody";o.Shape=Shape();self.objects[o.Name]=o
def fixture():
 p=payload();v=validate_sheet_edge_frame_payload(p);assert v.ok,v.issues;return p,v.request,Doc()
def test_contract_roundtrip_and_no_mutation():
 p=payload();before=copy.deepcopy(p);v=validate_sheet_edge_frame_payload(p);assert v.ok and p==before
def test_selectors_and_orientations_must_be_explicit():
 p=payload();p["definitions"][0]["edge_index"]=0;p["definitions"][0]["outward_hint"]=[0,0,0];p["intent"]["auto_flip_frames"]=True
 codes={x.code for x in validate_sheet_edge_frame_payload(p).issues};assert {"INVALID_EDGE_INDEX","ZERO_VECTOR","UNSAFE_INTENT"}<=codes
def test_darboux_frame_is_right_handed_and_material_side_is_preserved():
 p,r,d=fixture();f=evaluate_sheet_edge_frames(d,r)["frames"]["front_door_belt"]
 assert f["origin"]==(5.,0.,0.) and f["tangent"]==(1.,0.,0.) and f["skin_normal"]==(0.,0.,1.)
 assert f["outward_binormal"]==(0.,1.,0.) and f["material_normal"]==(0.,0.,-1.)
def test_wrong_outward_hint_is_blocking_not_auto_flipped():
 p=payload();p["definitions"][0]["outward_hint"]=[0,-1,0];v=validate_sheet_edge_frame_payload(p);d=Doc()
 try:evaluate_sheet_edge_frames(d,v.request)
 except ValueError as exc:assert "outward_hint" in str(exc)
 else:raise AssertionError("frame auto-flipped")
def test_dry_run_is_non_mutating_and_build_is_auditable():
 p,r,d=fixture();before=set(d.objects);plan=plan_sheet_edge_frames(d,r,"EdgeFrame");assert len(plan["would_create"])==1 and set(d.objects)==before
 created=build_sheet_edge_frames(d,r,p,"EdgeFrame");o=created[0];assert o.AutomotiveType=="SheetEdgeFrame" and o.SourceBody.Name=="SheetBody_FrontDoor" and o.SourceMutated is False
def test_command_is_one_transaction():
 p,r,d=fixture();result=CreateSheetEdgeFramesCommand().run(d,params={"contract_json":json.dumps(p),"output_prefix":"EdgeFrame"})
 assert result.ok and len(result.obj_names)==1 and d.committed==1 and d.recomputed==1
class Report:
 def __init__(self,c,d=False):self.ok=True;self.command=c;self.message="ok";self.created_objects=[];self.modified_objects=[];self.errors=[];self.warnings=[];self.dry_run=d;self.would_create=[];self.would_modify=[]
class Bridge:
 def __init__(self):self.p=[];self.e=[]
 def plan(self,c,p=None,t=None):self.p.append(c);return {"ok":True,"issues":[]}
 def dry_run(self,c,p=None,t=None):return Report(c,True)
 def execute(self,c,p=None,t=None):self.e.append(c);return Report(c)
def test_agent_requires_human_confirmation():
 b=Bridge();runtime=SafeAgentRuntime(b);plan=runtime.propose_sheet_edge_frames(payload())
 assert plan["status"]=="CONFIRMATION_REQUIRED" and b.p==["AUTO_CreateSheetEdgeFrames"] and b.e==[]
 runtime.confirm_and_execute(plan["plan_id"],plan["digest"]);assert b.e==["AUTO_CreateSheetEdgeFrames"]
