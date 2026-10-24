# -*- coding: utf-8 -*-
"""Step 45H: transactional 45C frame requalification."""
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for e in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive"),str(ROOT/"tests")):
 if e not in sys.path:sys.path.insert(0,e)
from automotive_core.spatial_ontology import validate_frame_requalification_payload,validate_topology_signature_payload
from core.geometry.topology_signatures import build_topology_signatures
from core.geometry.frame_requalification import evaluate_frame_requalification,plan_frame_requalification,build_frame_requalification
from test_topology_signatures import V,Doc as BaseTopoDoc,payload as sig_payload
def payload():return {"schema_version":"frame-requalification-vdl-1.0","request_id":"requal-test-001","zone":"frame_requalification","frame":"vehicle.VODM","targets":[{"id":"front_door_belt","topology_signature_object":"TopoSig_FrontDoorBelt","source_id":"TEST:approval"}],"validation":{"maximum_origin_shift_mm":.01,"maximum_tangent_change_deg":.1,"maximum_normal_change_deg":.1,"maximum_binormal_change_deg":.1,"orthogonality_tolerance":1e-6,"unit_tolerance":1e-6},"intent":{"update_edge_frames":True,"create_audit_records":True,"allow_ambiguous":False,"allow_best_effort":False,"mutate_source_bodies":False,"update_downstream_geometry":False},"provenance":{"source_id":"TEST:45H"}}
def fixture():
 d=BaseTopoDoc();f=d.getObject("EdgeFrame_FrontDoorBelt");f.EdgeId="beltline";f.Origin=V(40,0,0);f.Tangent=V(1,0,0);f.SkinNormal=V(0,0,1);f.OutwardBinormal=V(0,1,0);f.MaterialNormal=V(0,0,1);f.ContractJSON=json.dumps({"definitions":[{"edge_id":"beltline","parameter":.5}]})
 sp=sig_payload();sv=validate_topology_signature_payload(sp);build_topology_signatures(d,sv.request,sp,"TopoSig");d.getObject("SheetBody_FrontDoor").Shape.Edges.reverse();d.getObject("SheetBody_FrontDoor").Shape.Faces.reverse();p=payload();v=validate_frame_requalification_payload(p);assert v.ok,v.issues;return p,v.request,d
def test_contract_requires_audited_update_and_forbids_downstream_mutation():
 p=payload();before=copy.deepcopy(p);assert validate_frame_requalification_payload(p).ok and p==before;p["intent"]["allow_best_effort"]=True;p["intent"]["update_downstream_geometry"]=True
 assert {"UNSAFE_INTENT"}=={x.code for x in validate_frame_requalification_payload(p).issues}
def test_dry_run_reports_index_change_without_mutation():
 p,r,d=fixture();f=d.getObject("EdgeFrame_FrontDoorBelt");before=(f.EdgeIndex,f.FaceIndex);plan=plan_frame_requalification(d,r,"FrameAudit");change=plan["changes"]["front_door_belt"]
 assert before==(2,2) and (change["new"]["edge_index"],change["new"]["face_index"])==(1,1) and (f.EdgeIndex,f.FaceIndex)==before and plan["would_modify"]==[f.Name]
def test_build_updates_frame_and_creates_before_after_audit():
 p,r,d=fixture();created=build_frame_requalification(d,r,p,"FrameAudit");f=d.getObject("EdgeFrame_FrontDoorBelt");o=created[0]
 assert (f.EdgeIndex,f.FaceIndex)==(1,1) and o.AutomotiveType=="FrameRequalificationAudit" and json.loads(o.BeforeJSON)["edge_index"]==2 and json.loads(o.AfterJSON)["edge_index"]==1 and o.SourceBodyMutated is False
def test_non_unique_signature_and_excessive_axis_change_block():
 p,r,d=fixture();d.getObject("TopoSig_FrontDoorBelt").ResolutionStatus="AMBIGUOUS"
 try:evaluate_frame_requalification(d,r)
 except ValueError as exc:assert "non UNIQUE" in str(exc)
 else:raise AssertionError("ambiguous accepted")
 p,r,d=fixture();d.getObject("EdgeFrame_FrontDoorBelt").Tangent=V(0,1,0)
 try:evaluate_frame_requalification(d,r)
 except ValueError as exc:assert "tangent_change_deg" in str(exc) or "Chiralité" in str(exc)
 else:raise AssertionError("axis jump accepted")
def test_command_transaction_and_agent_confirmation():
 p,r,d=fixture();from section_comparison_api import RequalifySheetEdgeFramesCommand
 result=RequalifySheetEdgeFramesCommand().run(d,params={"contract_json":json.dumps(p),"output_prefix":"FrameAudit"});assert result.ok and d.committed==1 and d.getObject("EdgeFrame_FrontDoorBelt").EdgeIndex==1
 from ai.runtime import SafeAgentRuntime
 class Report:
  def __init__(self,c,d=False):self.ok=True;self.command=c;self.message="ok";self.created_objects=[];self.modified_objects=[];self.errors=[];self.warnings=[];self.dry_run=d;self.would_create=[];self.would_modify=[]
 class B:
  def __init__(self):self.e=[]
  def plan(self,c,p=None,t=None):return {"ok":True,"issues":[]}
  def dry_run(self,c,p=None,t=None):return Report(c,True)
  def execute(self,c,p=None,t=None):self.e.append(c);return Report(c)
 b=B();rt=SafeAgentRuntime(b);plan=rt.propose_frame_requalification(p);assert plan["status"]=="CONFIRMATION_REQUIRED";rt.confirm_and_execute(plan["plan_id"],plan["digest"]);assert b.e==["AUTO_RequalifySheetEdgeFrames"]
