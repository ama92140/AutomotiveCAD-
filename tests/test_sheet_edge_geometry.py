# -*- coding: utf-8 -*-
"""Step 45E: separate validated edge geometry."""
import copy,json,sys,types
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for e in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive"),str(ROOT/"tests")):
 if e not in sys.path:sys.path.insert(0,e)
from automotive_core.spatial_ontology import validate_sheet_edge_geometry_payload
from core.geometry.sheet_edge_geometry import evaluate_sheet_edge_geometry,plan_sheet_edge_geometry,build_sheet_edge_geometry
from test_sheet_construction_vdl import Obj,Doc as BaseDoc
class V:
 def __init__(self,x,y,z):self.x=x;self.y=y;self.z=z
class Edge:
 ParameterRange=(0.,10.)
 def valueAt(self,u):return V(u,0,0)
 def tangentAt(self,u):return V(1,0,0)
class SurfParam:
 def parameter(self,p):return (p.x,0.)
class Face:
 Surface=SurfParam()
 def normalAt(self,u,v):return V(0,0,1)
class SourceShape:Edges=[Edge()];Faces=[Face()]
class Collision:
 Volume=0.
class Solid:
 Solids=[object()]
 def __init__(self,volume=100.):self.Volume=volume;self.fail_check=False;self.collision=0.
 def isNull(self):return False
 def isValid(self):return True
 def check(self,bop):return ["self"] if self.fail_check else []
 def common(self,other):x=Collision();x.Volume=self.collision;return x
class Surface:
 def makeThickness(self,faces,t,tol):return Solid()
class FakePart:
 Vector=V
 @staticmethod
 def makePolygon(points):return points
 @staticmethod
 def makeRuledSurface(a,b):return Surface()
def payload():
 return {"schema_version":"sheet-edge-geometry-vdl-1.0","request_id":"edge-geom-test-001","edge_law_request_id":"edge-law-test-001","zone":"sheet_edge_geometry","frame":"vehicle.VODM","side":"left","items":[{"id":"front_door_seal_geom","edge_law_object":"EdgeLaw_FrontDoorSeal","strategy":"ruled_thickened_flange_v1","collision_objects":["MechanismEnvelope"],"source_id":"TEST:45E:item"}],"validation":{"geometry_tolerance_mm":0.01,"minimum_volume_mm3":1,"maximum_collision_volume_mm3":0,"maximum_attachment_gap_mm":0.01,"run_bop_check":True},"intent":{"create_geometry":True,"fuse_source_body":False,"mutate_source_body":False,"auto_repair":False,"allow_inference":False},"provenance":{"source_id":"TEST:45E"}}
class Doc(BaseDoc):
 def __init__(self,treatment="seal_flange"):
  self.Name="EdgeGeometryTest";self.objects={};self.opened=[];self.committed=0;self.aborted=0;self.recomputed=0;self.snapshot=None
  b=Obj("SheetBody_FrontDoor");b.AutomotiveType="SheetBody";b.Shape=SourceShape();b.ThicknessMM=.7;self.objects[b.Name]=b
  f=Obj("EdgeFrame_FrontDoorBelt");f.AutomotiveType="SheetEdgeFrame";f.SourceBody=b;f.EdgeIndex=1;f.FaceIndex=1;f.OutwardBinormal=V(0,1,0);f.MaterialNormal=V(0,0,1);self.objects[f.Name]=f
  l=Obj("EdgeLaw_FrontDoorSeal");l.AutomotiveType="SheetEdgeLaw";l.Treatment=treatment;l.EdgeFrame=f;l.SamplesJSON=json.dumps([{"s":0,"width_mm":10,"angle_deg":0},{"s":.5,"width_mm":12,"angle_deg":10},{"s":1,"width_mm":14,"angle_deg":20}]);self.objects[l.Name]=l
  o=Obj("MechanismEnvelope");o.Shape=object();self.objects[o.Name]=o
def fixture():
 p=payload();v=validate_sheet_edge_geometry_payload(p);assert v.ok,v.issues;return p,v.request,Doc()
def test_contract_is_strict_and_non_mutating():
 p=payload();before=copy.deepcopy(p);v=validate_sheet_edge_geometry_payload(p);assert v.ok and p==before
 p["intent"]["fuse_source_body"]=True;p["validation"]["run_bop_check"]=False
 codes={x.code for x in validate_sheet_edge_geometry_payload(p).issues};assert {"UNSAFE_INTENT","UNSAFE_VALIDATION"}<=codes
def test_generates_separate_valid_solid_with_metrics():
 p,r,d=fixture();x=evaluate_sheet_edge_geometry(d,r,FakePart)["items"]["front_door_seal_geom"]
 assert x["metrics"]["sample_count"]==3 and x["metrics"]["volume_mm3"]==100 and x["metrics"]["attachment_gap_mm"]==0
def test_dry_run_is_non_mutating_and_build_is_auditable():
 p,r,d=fixture();before=set(d.objects);plan=plan_sheet_edge_geometry(d,r,"EdgeGeometry",FakePart);assert plan["fused"] is False and set(d.objects)==before
 o=build_sheet_edge_geometry(d,r,p,"EdgeGeometry",FakePart)[0];assert o.AutomotiveType=="SheetEdgeGeometry" and o.SourceFused is False and o.SourceMutated is False
def test_hem_is_explicitly_blocked():
 p=payload();v=validate_sheet_edge_geometry_payload(p)
 try:evaluate_sheet_edge_geometry(Doc("hem"),v.request,FakePart)
 except ValueError as exc:assert "Ourlet bloqué" in str(exc)
 else:raise AssertionError("hem generated without roll profile")
def test_collision_and_bop_findings_abort():
 p,r,d=fixture();old=Surface.makeThickness
 try:
  def collision(self,faces,t,tol):x=Solid();x.collision=2;return x
  Surface.makeThickness=collision
  try:evaluate_sheet_edge_geometry(d,r,FakePart)
  except RuntimeError as exc:assert "Collision excessive" in str(exc)
  else:raise AssertionError("collision accepted")
  def bad(self,faces,t,tol):x=Solid();x.fail_check=True;return x
  Surface.makeThickness=bad
  try:evaluate_sheet_edge_geometry(d,r,FakePart)
  except RuntimeError as exc:assert "self-intersection" in str(exc)
  else:raise AssertionError("BOP finding accepted")
 finally:Surface.makeThickness=old
def test_command_one_transaction_and_agent_confirmation():
 sys.modules["Part"]=FakePart;p,r,d=fixture()
 from section_comparison_api import GenerateSheetEdgeGeometryCommand
 result=GenerateSheetEdgeGeometryCommand().run(d,params={"contract_json":json.dumps(p),"output_prefix":"EdgeGeometry"});assert result.ok and d.committed==1
 from ai.runtime import SafeAgentRuntime
 class Report:
  def __init__(self,c,d=False):self.ok=True;self.command=c;self.message="ok";self.created_objects=[];self.modified_objects=[];self.errors=[];self.warnings=[];self.dry_run=d;self.would_create=[];self.would_modify=[]
 class Bridge:
  def __init__(self):self.e=[]
  def plan(self,c,p=None,t=None):return {"ok":True,"issues":[]}
  def dry_run(self,c,p=None,t=None):return Report(c,True)
  def execute(self,c,p=None,t=None):self.e.append(c);return Report(c)
 b=Bridge();runtime=SafeAgentRuntime(b);plan=runtime.propose_sheet_edge_geometry(p);assert plan["status"]=="CONFIRMATION_REQUIRED" and b.e==[]
 runtime.confirm_and_execute(plan["plan_id"],plan["digest"]);assert b.e==["AUTO_GenerateSheetEdgeGeometry"]
