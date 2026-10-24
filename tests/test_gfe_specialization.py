# -*- coding: utf-8 -*-
"""Step 44: five zones crossed with nine user-defined GFE domains."""
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for extra in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive"),str(ROOT/"tests")):
    if extra not in sys.path:sys.path.insert(0,extra)
from ai.runtime import RuntimeError as AgentError,SafeAgentRuntime
from automotive_core.spatial_ontology import GFE_DOMAINS,GFE_ZONE_ROLES,PART_TYPES,gfe_specialization_json_schema,validate_gfe_specialization_payload
from core.geometry.gfe_specialization import plan_gfe_specialization,build_gfe_specialization
from section_comparison_api import CreateGFESpecializationCommand

def _prov(source):return {"status":"user_confirmed","source_id":source,"confidence":1.0,"method":"fixture","version":"1"}
def valid_gfe_payload():
 zones=[]
 for zi,(role,part) in enumerate(zip(GFE_ZONE_ROLES,PART_TYPES)):
  mandatory="GFE13" if role in ("front_door","rear_door") else "GFE11";matrix=[]
  for code,label in GFE_DOMAINS:
   applicable=code==mandatory
   matrix.append({"code":code,"label":label,"applicability":"applicable" if applicable else "pending_decision",
    "responsibility":"owner" if applicable else "pending",
    "component_refs":["Comp_%s_%s"%(role,code)] if applicable else [],"interface_ids":[],
    "rationale":"Sourced mandatory owner" if applicable else "Architecture decision pending",
    "provenance":_prov("TEST:%s:%s"%(role,code))})
  zones.append({"id":"specialized_%02d"%zi,"role":role,
    "source_zone":{"object_name":"QualifiedZone_"+"".join(x.capitalize() for x in role.split("_")),
                   "expected_type":"SemanticSideZone","quality_request_id":"quality-test-001"},
    "part_type":part,"design_parameters":{"thickness_mm":None,"draw_direction":None,
      "construction_strategy":"unresolved","maturity":"unresolved","source_id":"TEST:unresolved:%s"%role},
    "gfe_matrix":matrix,"provenance":_prov("TEST:zone:%s"%role)})
 return {"schema_version":"gfe-side-specialization-vdl-1.0","request_id":"gfe-test-001",
  "zone":"gfe_side_specialization","frame":"vehicle.VODM","side":"left","zones":zones,
  "intent":{"create_geometry":False,"allow_inference":False,"invent_components":False,"mutate_source_zones":False},
  "provenance":_prov("TEST:gfe")}
class Obj:
 def __init__(self,name):self.Name=self.Label=name
 def addProperty(self,kind,name,group):setattr(self,name,None);return self
class Doc:
 def __init__(self,payload):
  self.Name="GFETest";self.objects={};self.opened=[];self.committed=0;self.aborted=0;self.recomputed=0;self.snapshot=None
  for zone in payload["zones"]:
   src=Obj(zone["source_zone"]["object_name"]);src.AutomotiveType="SemanticSideZone";src.ZoneRole=zone["role"];src.QualityRequestId="quality-test-001";self.objects[src.Name]=src
   for cell in zone["gfe_matrix"]:
    for name in cell["component_refs"]:self.objects[name]=Obj(name)
 def getObject(self,name):return self.objects.get(name)
 def addObject(self,kind,name):obj=Obj(name);self.objects[name]=obj;return obj
 @property
 def Objects(self):return list(self.objects.values())
 def openTransaction(self,label):self.opened.append(label);self.snapshot=set(self.objects)
 def commitTransaction(self):self.committed+=1;self.snapshot=None
 def abortTransaction(self):
  self.aborted+=1
  for n in list(self.objects):
   if n not in self.snapshot:del self.objects[n]
  self.snapshot=None
 def recompute(self):self.recomputed+=1
def fixture():
 p=valid_gfe_payload();v=validate_gfe_specialization_payload(p);assert v.ok,v.issues;return p,v.request,Doc(p)
def test_contract_round_trip_and_exact_taxonomy():
 p,r,d=fixture();assert r.to_dict()==p
 assert [x[0] for x in GFE_DOMAINS]==["GFE11","GFE13","GFE31","GFE32","GFE43","GFE14","GFE62","GFE61","GFE41"]
def test_matrix_has_45_explicit_decisions():
 p,r,d=fixture();assert sum(len(z.gfe_matrix) for z in r.zones)==45
def test_wrong_gfe_or_zone_order_is_blocked():
 p=valid_gfe_payload();p["zones"][0]["gfe_matrix"][0],p["zones"][0]["gfe_matrix"][1]=p["zones"][0]["gfe_matrix"][1],p["zones"][0]["gfe_matrix"][0]
 assert any(i.code=="INVALID_GFE_ORDER" for i in validate_gfe_specialization_payload(p).issues)
def test_applicable_gfe_requires_real_component_reference():
 p=valid_gfe_payload();p["zones"][0]["gfe_matrix"][0]["component_refs"]=[]
 assert any(i.code=="UNSOURCED_APPLICABLE_GFE" for i in validate_gfe_specialization_payload(p).issues)
def test_pending_and_not_applicable_semantics_are_strict():
 p=valid_gfe_payload();cell=p["zones"][0]["gfe_matrix"][2];cell["component_refs"]=["invented"]
 assert any(i.code=="INCONSISTENT_PENDING" for i in validate_gfe_specialization_payload(p).issues)
def test_core_tolerie_and_ouvrant_assignments_cannot_be_na():
 p=valid_gfe_payload();p["zones"][0]["gfe_matrix"][0].update(applicability="not_applicable",responsibility="none",component_refs=[])
 p["zones"][1]["gfe_matrix"][1].update(applicability="not_applicable",responsibility="none",component_refs=[])
 assert sum(i.code=="MANDATORY_GFE_UNRESOLVED" for i in validate_gfe_specialization_payload(p).issues)==2
def test_unsourced_design_values_must_remain_null():
 p=valid_gfe_payload();p["zones"][0]["design_parameters"]["thickness_mm"]=0.7
 assert any(i.code=="UNSOURCED_DESIGN_VALUE" for i in validate_gfe_specialization_payload(p).issues)
def test_geometry_inference_component_invention_and_source_mutation_forbidden():
 p=valid_gfe_payload();p["intent"]={k:True for k in p["intent"]}
 assert sum(i.code=="UNSAFE_INTENT" for i in validate_gfe_specialization_payload(p).issues)==4
def test_document_plan_resolves_components_and_predicts_14_objects_read_only():
 p,r,d=fixture();before=set(d.objects);plan=plan_gfe_specialization(d,r,"SideGFE")
 assert plan["matrix_decision_count"]==45 and len(plan["would_create"])==14
 assert plan["resolved_component_count"]==5 and set(d.objects)==before
def test_missing_component_or_wrong_quality_proof_is_blocking():
 p,r,d=fixture();del d.objects["Comp_front_fender_GFE11"]
 try:plan_gfe_specialization(d,r,"SideGFE")
 except ValueError as exc:assert "introuvable" in str(exc)
 else:raise AssertionError("missing component accepted")
def test_build_creates_five_zone_and_nine_gfe_descriptors_without_shapes():
 p,r,d=fixture();created=build_gfe_specialization(d,r,p,"SideGFE")
 assert len(created)==14 and sum(o.AutomotiveType=="GFESpecializedZone" for o in created)==5
 assert sum(o.AutomotiveType=="GFEFunctionalDomain" for o in created)==9
 assert all(o.CreatesGeometry is False for o in created)
def test_command_uses_one_transaction_and_preserves_source_zones():
 p,r,d=fixture();sources={z.source_zone["object_name"]:d.getObject(z.source_zone["object_name"]) for z in r.zones}
 result=CreateGFESpecializationCommand().run(d,params={"contract_json":json.dumps(p),"output_prefix":"SideGFE"})
 assert result.ok and len(result.obj_names)==14 and d.committed==1 and d.recomputed==1
 assert all(d.getObject(n) is obj for n,obj in sources.items())
class Report:
 def __init__(self,c,d=False):
  self.ok=True;self.command=c;self.message="ok";self.created_objects=[];self.modified_objects=[];self.errors=[];self.warnings=[];self.dry_run=d;self.would_create=[];self.would_modify=[]
class Bridge:
 def __init__(self):self.p=[];self.d=[];self.e=[]
 def plan(self,c,p=None,t=None):self.p.append(c);return {"ok":True,"issues":[]}
 def dry_run(self,c,p=None,t=None):self.d.append(c);return Report(c,True)
 def execute(self,c,p=None,t=None):self.e.append(c);return Report(c)
def test_agent_uses_only_gfe_command_and_requires_approval():
 p,r,d=fixture();b=Bridge();runtime=SafeAgentRuntime(b);plan=runtime.propose_gfe_specialization(p)
 assert plan["status"]=="CONFIRMATION_REQUIRED" and b.p==["AUTO_CreateGFESpecialization"] and b.e==[]
 try:runtime.execute(plan["plan_id"])
 except AgentError:pass
 else:raise AssertionError("approval bypassed")
 runtime.confirm_and_execute(plan["plan_id"],plan["digest"]);assert b.e==["AUTO_CreateGFESpecialization"]
def test_payload_never_mutated_and_unknown_fields_rejected():
 p=valid_gfe_payload();before=copy.deepcopy(p);validate_gfe_specialization_payload(p);assert p==before
 p["zones"][0]["gfe_matrix"][0]["magic_component"]=True
 assert any(i.code=="UNKNOWN_FIELD" for i in validate_gfe_specialization_payload(p).issues)
def test_json_schema_is_closed_and_contains_all_gfe_codes():
 schema=gfe_specialization_json_schema();assert schema["additionalProperties"] is False
 cell=schema["properties"]["zones"]["items"]["properties"]["gfe_matrix"]["items"]
 assert cell["properties"]["code"]["enum"]==[x[0] for x in GFE_DOMAINS]
 assert "default" not in schema["properties"]["zones"]["items"]["properties"]["design_parameters"]["properties"]["thickness_mm"]
