# -*- coding: utf-8 -*-
"""Step 42D: blocking, read-only full side quality qualification."""
import ast,copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for extra in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive")):
    if extra not in sys.path: sys.path.insert(0,extra)
from automotive_core.spatial_ontology import (FULL_SIDE_BAND_ROLES,
    full_side_quality_json_schema,validate_full_side_quality_payload)
from core.geometry.full_side_quality import qualify_full_side_master
import section_comparison_api

def _prov(): return {"status":"user_confirmed","source_id":"TEST:quality","confidence":1.0,"method":"fixture","version":"1"}
def valid_quality_payload():
    return {"schema_version":"full-side-quality-vdl-1.0","request_id":"quality-test-001",
      "zone":"full_side_quality","frame":"vehicle.VODM","side":"left",
      "source_request_id":"side-guides-test-001","master_object":"FullSideMaster_Complete",
      "bands":[{"role":r,"object_name":"Band%d"%i} for i,r in enumerate(FULL_SIDE_BAND_ROLES)],
      "thresholds":{"g0_max_mm":0.01,"g1_max_deg":0.1,"g2_max_per_mm":0.005,
        "normal_jump_max_deg":5.0,"curvature_gradient_max_per_mm2":0.01,
        "self_intersection_max_count":0},
      "sampling":{"interface_samples":20,"surface_samples_u":10,"surface_samples_v":10},
      "policy":{"require_valid_shape":True,"require_bopcheck":True,"unavailable_metric":"fail"},
      "intent":{"create_geometry":False,"auto_heal":False,"auto_smooth":False,"promote_on_pass":False},
      "provenance":_prov()}

class Shape:
    Faces=[object()]
    def __init__(self,iq=None,sq=None):
        self.iq=iq or {"g0_mm":0.001,"g1_deg":0.05,"g2_per_mm":0.002}
        self.sq=sq or {"valid":True,"self_intersection_count":0,
          "normal_jump_max_deg":2.0,"curvature_gradient_max_per_mm2":0.004}
    def isNull(self): return False
    def interfaceQuality(self,other,samples): assert samples==20; return self.iq
    def qualityMetrics(self,su,sv,bop): assert (su,sv,bop)==(10,10,True); return self.sq
class Obj:
    def __init__(self,name,kind,request,shape,role=""):
        self.Name=name; self.Shape=shape; self.AutomotiveType=kind; self.RequestId=request; self.BandRole=role
class Doc:
    def __init__(self,payload):
        request=payload["source_request_id"]; self.objects={}
        self.objects[payload["master_object"]]=Obj(payload["master_object"],"FullSideMasterSurface",request,Shape())
        for b in payload["bands"]: self.objects[b["object_name"]]=Obj(b["object_name"],"SideMasterBand",request,Shape(),b["role"])
    def getObject(self,name): return self.objects.get(name)

def _fixture():
    p=valid_quality_payload(); v=validate_full_side_quality_payload(p); assert v.ok,v.issues
    return p,v.request,Doc(p)
def test_contract_round_trip():
    p,r,d=_fixture(); assert r.to_dict()==p
def test_four_bands_fixed_order():
    p=valid_quality_payload(); p["bands"][0],p["bands"][1]=p["bands"][1],p["bands"][0]
    assert any(i.code=="INVALID_BAND_ORDER" for i in validate_full_side_quality_payload(p).issues)
def test_thresholds_and_sampling_have_no_defaults():
    p=valid_quality_payload(); del p["thresholds"]["g1_max_deg"]; p["sampling"]["interface_samples"]=2
    codes={i.code for i in validate_full_side_quality_payload(p).issues}; assert {"INVALID_NUMBER","INVALID_INTEGER"}<=codes
def test_healing_smoothing_and_promotion_forbidden():
    p=valid_quality_payload(); p["intent"].update(auto_heal=True,auto_smooth=True,promote_on_pass=True)
    assert sum(i.code=="UNSAFE_INTENT" for i in validate_full_side_quality_payload(p).issues)==3
def test_unavailable_policy_must_fail():
    p=valid_quality_payload(); p["policy"]["unavailable_metric"]="warn"
    assert any(i.code=="INVALID_POLICY" for i in validate_full_side_quality_payload(p).issues)
def test_qualified_report_measures_all_criteria_without_mutation():
    p,r,d=_fixture(); before=dict(d.objects); report=qualify_full_side_master(d,r)
    assert report["verdict"]=="QUALIFIED" and len(report["interfaces"])==3
    assert len(report["surfaces"])==4 and len(report["checks"])==25
    assert report["promotion_allowed"] is False and report["mutated"] is False and d.objects==before
def test_g1_failure_rejects_entire_carrier():
    p,r,d=_fixture(); d.objects["Band0"].Shape.iq["g1_deg"]=0.2
    report=qualify_full_side_master(d,r); assert report["verdict"]=="REJECTED"
    assert "interface_0_G1" in report["failed_checks"]
def test_self_intersection_is_blocking():
    p,r,d=_fixture(); d.objects["Band2"].Shape.sq["self_intersection_count"]=1
    report=qualify_full_side_master(d,r); assert "band_2_self_intersections" in report["failed_checks"]
def test_unavailable_metric_is_blocking_not_assumed_pass():
    p,r,d=_fixture(); d.objects["Band1"].Shape.sq["normal_jump_max_deg"]=None
    report=qualify_full_side_master(d,r); assert report["verdict"]=="REJECTED"
    assert "band_1_normal_jump" in report["unavailable_checks"]
def test_wrong_type_request_or_band_role_is_rejected():
    p,r,d=_fixture(); d.objects["Band0"].BandRole="wrong"
    try: qualify_full_side_master(d,r)
    except ValueError as exc: assert "BandRole" in str(exc)
    else: raise AssertionError("wrong role accepted")
def test_command_reports_qualified_without_document_mutation():
    p,r,d=_fixture(); command=section_comparison_api.QualifyFullSideMasterCommand()
    result=command.run(d,params={"contract_json":json.dumps(p)})
    assert result.ok and json.loads(result.message)["verdict"]=="QUALIFIED"
def test_unknown_fields_input_immutability_and_closed_schema():
    p=valid_quality_payload(); before=copy.deepcopy(p); validate_full_side_quality_payload(p); assert p==before
    p["thresholds"]["auto_fix"]=True; assert any(i.code=="UNKNOWN_FIELD" for i in validate_full_side_quality_payload(p).issues)
    schema=full_side_quality_json_schema(); assert schema["additionalProperties"] is False
    assert "default" not in schema["properties"]["thresholds"]["properties"]["g0_max_mm"]
def test_contract_module_has_no_cad_gui_network_imports():
    path=ROOT/"AutomotiveCore"/"automotive_core"/"spatial_ontology"/"full_side_quality_vdl.py"
    tree=ast.parse(path.read_text(encoding="utf-8")); imported=set()
    for node in ast.walk(tree):
        if isinstance(node,ast.Import): imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node,ast.ImportFrom) and node.module: imported.add(node.module.split(".")[0])
    assert not ({"FreeCAD","FreeCADGui","Part","PySide","requests","httpx"}&imported)
