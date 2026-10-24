# -*- coding: utf-8 -*-
"""Step 45A: sourced-only GFE11/GFE13 construction specifications."""
import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for e in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive"),str(ROOT/"tests")):
 if e not in sys.path:sys.path.insert(0,e)
from automotive_core.spatial_ontology import SHEET_EXPECTED_GFE,validate_sheet_construction_payload
from core.geometry.sheet_construction_specs import plan_sheet_specs,build_sheet_specs
from test_gfe_specialization import Obj,Doc as BaseDoc
from section_comparison_api import CreateSheetConstructionSpecsCommand
def prov(s):return {"status":"user_confirmed","source_id":s,"confidence":1.0,"method":"fixture","version":"1"}
roles=("front_fender","front_door","rear_door","quarter_panel","rocker_shared")
def payload():
 specs=[]
 for i,(r,g) in enumerate(zip(roles,SHEET_EXPECTED_GFE)):
  specs.append({"id":"sheet_%d"%i,"zone_role":r,"source_specialized_zone":{"object_name":"SideGFE_"+"".join(x.capitalize() for x in r.split("_")),"expected_type":"GFESpecializedZone","gfe_request_id":"gfe-test-001"},"gfe_code":g,"maturity":"unresolved","material":{"grade":"unresolved","thickness_mm":None,"source_id":"TEST:material:pending"},"draw":{"direction":None,"max_deviation_deg":None,"source_id":"TEST:draw:pending"},"edge_treatments":[],"interfaces":[],"provenance":prov("TEST:%s"%r)})
 return {"schema_version":"sheet-construction-vdl-1.0","request_id":"sheet-test-001","zone":"sheet_construction","frame":"vehicle.VODM","side":"left","specifications":specs,"validation":{"thickness_tolerance_mm":0.01,"edge_position_tolerance_mm":0.1,"angle_tolerance_deg":0.1,"samples":20},"intent":{"create_geometry":False,"allow_inference":False,"auto_complete_edges":False,"mutate_source_zones":False},"provenance":prov("TEST:sheet")}
class Doc(BaseDoc):
 def __init__(self,p):
  self.Name="SheetTest";self.objects={};self.opened=[];self.committed=0;self.aborted=0;self.recomputed=0;self.snapshot=None
  for s in p["specifications"]:
   o=Obj(s["source_specialized_zone"]["object_name"]);o.AutomotiveType="GFESpecializedZone";o.ZoneRole=s["zone_role"];o.RequestId="gfe-test-001";self.objects[o.Name]=o
def fixture():
 p=payload();v=validate_sheet_construction_payload(p);assert v.ok,v.issues;return p,v.request,Doc(p)
def test_unresolved_contract_round_trip():p,r,d=fixture();assert r.to_dict()==p
def test_fixed_gfe11_gfe13_assignments():
 p=payload();p["specifications"][1]["gfe_code"]="GFE11"
 assert any(i.code=="INVALID_GFE_ASSIGNMENT" for i in validate_sheet_construction_payload(p).issues)
def test_unresolved_values_cannot_hide_thickness_or_edges():
 p=payload();p["specifications"][0]["material"]["thickness_mm"]=0.7;p["specifications"][1]["edge_treatments"]=[{}]
 codes={i.code for i in validate_sheet_construction_payload(p).issues};assert {"UNSOURCED_MATERIAL","UNSOURCED_CONSTRUCTION_DATA"}<=codes
def test_sourced_spec_requires_material_draw_and_edges():
 p=payload();p["specifications"][0]["maturity"]="sourced"
 codes={i.code for i in validate_sheet_construction_payload(p).issues};assert {"INVALID_SOURCED_MATERIAL","INVALID_SOURCED_DRAW","MISSING_EDGE_DEFINITION"}<=codes
def test_trim_only_rejects_invented_dimensions():
 p=payload();s=p["specifications"][0];s["maturity"]="sourced";s["material"]={"grade":"DX","thickness_mm":0.7,"source_id":"SRC"};s["draw"]={"direction":[1,0,0],"max_deviation_deg":1,"source_id":"SRC"};s["edge_treatments"]=[{"id":"e","boundary_role":"beltline","treatment":"trim_only","width_mm":1,"angle_deg":None,"inside_radius_mm":None,"interface_id":"i","target_gfe":"GFE41","source_id":"SRC"}]
 assert any(i.code=="INAPPLICABLE_EDGE_VALUE" for i in validate_sheet_construction_payload(p).issues)
def test_plan_keeps_geometry_locked_until_all_five_sourced():
 p,r,d=fixture();plan=plan_sheet_specs(d,r,"SheetSpec")
 assert plan["unresolved_count"]==5 and plan["geometry_generation_allowed"] is False and len(plan["would_create"])==5
def test_build_creates_specs_without_shapes_or_source_mutation():
 p,r,d=fixture();before={n:o for n,o in d.objects.items()};created=build_sheet_specs(d,r,p,"SheetSpec")
 assert len(created)==5 and all(o.AutomotiveType=="SheetConstructionSpec" and o.GeometryGenerationAllowed is False for o in created)
 assert all(d.getObject(n) is o for n,o in before.items())
def test_command_one_transaction():
 p,r,d=fixture();result=CreateSheetConstructionSpecsCommand().run(d,params={"contract_json":json.dumps(p),"output_prefix":"SheetSpec"})
 assert result.ok and len(result.obj_names)==5 and d.committed==1 and d.recomputed==1
def test_unsafe_intent_and_unknown_fields_rejected_without_mutation():
 p=payload();before=copy.deepcopy(p);validate_sheet_construction_payload(p);assert p==before
 p["intent"]["create_geometry"]=True;p["specifications"][0]["auto_hem"]=True
 codes={i.code for i in validate_sheet_construction_payload(p).issues};assert {"UNSAFE_INTENT","UNKNOWN_FIELD"}<=codes
