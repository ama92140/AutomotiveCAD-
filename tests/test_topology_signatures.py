# -*- coding: utf-8 -*-
"""Step 45G: persistent unique topology signatures."""
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for e in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive"),str(ROOT/"tests")):
 if e not in sys.path:sys.path.insert(0,e)
from automotive_core.spatial_ontology import validate_topology_signature_payload
from core.geometry.topology_signatures import capture,resolve,plan_topology_signatures,build_topology_signatures
from test_sheet_construction_vdl import Obj,Doc as BaseDoc
class V:
 def __init__(self,x,y,z):self.x=x;self.y=y;self.z=z
class BB:
 def __init__(self,x0,x1):self.XMin=x0;self.YMin=0;self.ZMin=0;self.XMax=x1;self.YMax=0;self.ZMax=0
class Edge:
 def __init__(self,x0,x1):self.x0=x0;self.x1=x1;self.ParameterRange=(0.,1.);self.Length=x1-x0;self.CenterOfMass=V((x0+x1)/2,0,0);self.BoundBox=BB(x0,x1)
 def valueAt(self,u):return V(self.x0+(self.x1-self.x0)*u,0,0)
 def tangentAt(self,u):return V(1,0,0)
class Surface:
 def parameter(self,p):return (p.x,0.)
class Face:
 Surface=Surface()
 def __init__(self,x0,x1):self.Area=(x1-x0)*10;self.CenterOfMass=V((x0+x1)/2,0,1);self.BoundBox=BB(x0,x1)
 def normalAt(self,u,v):return V(0,0,1)
class Shape:
 def __init__(self):self.Edges=[Edge(0,10),Edge(30,50)];self.Faces=[Face(0,10),Face(30,50)]
def payload():return {"schema_version":"topology-signature-vdl-1.0","request_id":"toposig-test-001","zone":"topology_signatures","frame":"vehicle.VODM","targets":[{"id":"front_door_belt","edge_frame_object":"EdgeFrame_FrontDoorBelt","sample_count":5,"source_id":"TEST:capture"}],"validation":{"length_tolerance_mm":.01,"area_tolerance_mm2":.1,"position_tolerance_mm":.01,"bbox_tolerance_mm":.01,"tangent_tolerance_deg":.1,"normal_tolerance_deg":.1,"uniqueness_margin":.2},"intent":{"create_descriptors":True,"update_edge_frames":False,"allow_best_effort":False,"allow_ambiguous":False,"mutate_source_bodies":False},"provenance":{"source_id":"TEST:45G"}}
class Doc(BaseDoc):
 def __init__(self):
  self.Name="TopoSigTest";self.objects={};self.opened=[];self.committed=0;self.aborted=0;self.recomputed=0;self.snapshot=None
  b=Obj("SheetBody_FrontDoor");b.Shape=Shape();self.objects[b.Name]=b
  f=Obj("EdgeFrame_FrontDoorBelt");f.AutomotiveType="SheetEdgeFrame";f.SourceBody=b;f.EdgeIndex=2;f.FaceIndex=2;self.objects[f.Name]=f
def fixture():p=payload();v=validate_topology_signature_payload(p);assert v.ok,v.issues;return p,v.request,Doc()
def test_contract_forbids_best_effort_and_silent_rebinding():
 p=payload();before=copy.deepcopy(p);assert validate_topology_signature_payload(p).ok and p==before;p["intent"]["allow_best_effort"]=True;p["intent"]["update_edge_frames"]=True
 assert {"UNSAFE_INTENT"}=={x.code for x in validate_topology_signature_payload(p).issues}
def test_signature_survives_edge_and_face_reordering():
 p,r,d=fixture();body,e,f=capture(d.getObject("EdgeFrame_FrontDoorBelt"),5);body.Shape.Edges.reverse();body.Shape.Faces.reverse();x=resolve(body,e,f,5,r.validation);assert x["edge_index"]==1 and x["face_index"]==1 and x["status"]=="UNIQUE"
def test_ambiguous_and_missing_candidates_block():
 p,r,d=fixture();body,e,f=capture(d.getObject("EdgeFrame_FrontDoorBelt"),5);body.Shape.Edges=[Edge(30,50),Edge(30,50)]
 try:resolve(body,e,f,5,r.validation)
 except ValueError as exc:assert "ambiguë" in str(exc)
 else:raise AssertionError("ambiguous accepted")
 body.Shape.Edges=[Edge(100,110)]
 try:resolve(body,e,f,5,r.validation)
 except ValueError as exc:assert "introuvable" in str(exc)
 else:raise AssertionError("missing accepted")
def test_dry_run_and_build_do_not_update_edge_frame():
 p,r,d=fixture();frame=d.getObject("EdgeFrame_FrontDoorBelt");before=(frame.EdgeIndex,frame.FaceIndex,set(d.objects));plan=plan_topology_signatures(d,r,"TopoSig");assert plan["resolutions"]["front_door_belt"]["status"]=="UNIQUE" and (frame.EdgeIndex,frame.FaceIndex,set(d.objects))==before
 o=build_topology_signatures(d,r,p,"TopoSig")[0];assert o.AutomotiveType=="TopologySignature" and o.ResolutionStatus=="UNIQUE" and o.SourcesMutated is False
def test_command_and_agent_require_controlled_path():
 p,r,d=fixture();from section_comparison_api import CreateTopologySignaturesCommand
 result=CreateTopologySignaturesCommand().run(d,params={"contract_json":json.dumps(p),"output_prefix":"TopoSig"});assert result.ok and d.committed==1
 from ai.runtime import SafeAgentRuntime
 class Report:
  def __init__(self,c,d=False):self.ok=True;self.command=c;self.message="ok";self.created_objects=[];self.modified_objects=[];self.errors=[];self.warnings=[];self.dry_run=d;self.would_create=[];self.would_modify=[]
 class B:
  def __init__(self):self.e=[]
  def plan(self,c,p=None,t=None):return {"ok":True,"issues":[]}
  def dry_run(self,c,p=None,t=None):return Report(c,True)
  def execute(self,c,p=None,t=None):self.e.append(c);return Report(c)
 b=B();rt=SafeAgentRuntime(b);plan=rt.propose_topology_signatures(p);assert plan["status"]=="CONFIRMATION_REQUIRED";rt.confirm_and_execute(plan["plan_id"],plan["digest"]);assert b.e==["AUTO_CreateTopologySignatures"]
