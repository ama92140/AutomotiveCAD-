# -*- coding: utf-8 -*-
from __future__ import annotations
import ast,json,sys,uuid
from pathlib import Path
import pytest
App=pytest.importorskip("FreeCAD");Part=pytest.importorskip("Part")
ROOT=Path(__file__).resolve().parents[1]
for extra in (ROOT,ROOT/"Automotive",ROOT/"AutomotiveCore"):
    if str(extra) not in sys.path:sys.path.insert(0,str(extra))
import automotive_api  # noqa
from automotive_core.command_api import CommandAPI
from governance.compliance import (DISCLAIMER,evaluate_homologation_case,link_requirement_artifact,
    make_homologation_case,make_requirement,make_requirement_set,traceability_matrix,transition_requirement)
from governance.digital_thread import compare_baseline,evaluate_release_gate,make_baseline
pytestmark=pytest.mark.freecad
@pytest.fixture
def doc():
    d=App.newDocument("Compliance_%s"%uuid.uuid4().hex[:8]);d.UndoMode=1;yield d
    try:App.closeDocument(d.Name)
    except Exception:pass
def artifact(doc,name="Body"):
    obj=doc.addObject("Part::Feature",name);obj.Shape=Part.makeBox(10,20,30);return obj
def reqset(doc):return make_requirement_set(doc,source="UNECE R-test clause 1",version="2026.1",scope="Vehicle")
def requirement(doc,rs=None,identifier="REQ-001"):
    return make_requirement(doc,rs or reqset(doc),identifier,"Envelope","Respecter l'enveloppe",criterion="Rapport approuvé")
def complete(doc,req):
    obj=artifact(doc)
    for role in ("GEOMETRY","CALCULATION","EVIDENCE","REPORT"):link_requirement_artifact(doc,req,obj,role)
    transition_requirement(req,"APPROVED");return obj

def test_requirement_set_requires_explicit_source(doc):
    with pytest.raises(ValueError,match="Source"):make_requirement_set(doc,source="")
def test_requirement_set_persists_version_scope_and_disclaimer(doc):
    rs=reqset(doc);assert rs.RuleVersion=="2026.1" and rs.Scope=="Vehicle" and rs.Disclaimer==DISCLAIMER
def test_requirement_requires_identity_and_text(doc):
    rs=reqset(doc)
    with pytest.raises(ValueError,match="requis"):make_requirement(doc,rs,"","Title","Text",criterion="x")
def test_requirement_rejects_unknown_verification_method(doc):
    with pytest.raises(ValueError,match="Méthode"):make_requirement(doc,reqset(doc),"R","T","X",method="MAGIC")
def test_requirement_ids_are_unique_per_set(doc):
    rs=reqset(doc);requirement(doc,rs)
    with pytest.raises(ValueError,match="déjà"):requirement(doc,rs)
def test_requirement_is_linked_to_set(doc):
    rs=reqset(doc);req=requirement(doc,rs);assert req.RequirementSet is rs and rs.Requirements==[req.Name]
    assert rs.getTypeIdOfProperty("Requirements")=="App::PropertyStringList"
def test_approval_requires_acceptance_criterion(doc):
    req=make_requirement(doc,reqset(doc),"R","T","Text")
    with pytest.raises(ValueError,match="Critère"):transition_requirement(req,"APPROVED")
def test_requirement_lifecycle_is_controlled(doc):
    req=requirement(doc);transition_requirement(req,"APPROVED");transition_requirement(req,"RETIRED")
    assert req.RequirementStatus=="RETIRED"
    with pytest.raises(ValueError,match="interdite"):transition_requirement(req,"APPROVED")
def test_trace_link_records_role_artifact_and_hash(doc):
    req=requirement(doc);obj=artifact(doc);link=link_requirement_artifact(doc,req,obj,"geometry","design master")
    assert link.TraceRole=="GEOMETRY" and link.Artifact is obj and len(link.ArtifactSHA256)==64
    assert req.TraceLinks==[link.Name] and req.getTypeIdOfProperty("TraceLinks")=="App::PropertyStringList"
    obj.Label="Changed";assert traceability_matrix(req.RequirementSet)["rows"][0]["stale_roles"]==["GEOMETRY"]
def test_trace_role_is_validated(doc):
    with pytest.raises(ValueError,match="Rôle"):link_requirement_artifact(doc,requirement(doc),artifact(doc),"UNKNOWN")
def test_duplicate_trace_link_is_idempotent(doc):
    req=requirement(doc);obj=artifact(doc);a=link_requirement_artifact(doc,req,obj,"REPORT");b=link_requirement_artifact(doc,req,obj,"REPORT")
    assert a is b and len(req.TraceLinks)==1
def test_matrix_reports_all_missing_roles(doc):
    matrix=traceability_matrix(reqset(doc));assert matrix["status"]=="INCOMPLETE" and "Aucune exigence" in matrix["issues"]
def test_matrix_is_incomplete_for_draft_requirement(doc):
    rs=reqset(doc);requirement(doc,rs);matrix=traceability_matrix(rs)
    assert matrix["status"]=="INCOMPLETE" and matrix["rows"][0]["missing_roles"]
def test_matrix_passes_complete_approved_requirement(doc):
    rs=reqset(doc);req=requirement(doc,rs);complete(doc,req);matrix=traceability_matrix(rs)
    assert matrix["status"]=="PASS" and matrix["rows"][0]["complete"]
def test_empty_homologation_case_is_blocked(doc):
    case=make_homologation_case(doc);assert evaluate_homologation_case(case)["status"]=="BLOCKED"
def test_complete_homologation_case_passes(doc):
    rs=reqset(doc);complete(doc,requirement(doc,rs));case=make_homologation_case(doc,sets=[rs],market="EU",programme="P1")
    result=evaluate_homologation_case(case);assert result["status"]==case.ComplianceStatus=="PASS"
def test_incomplete_case_blocks_digital_release(doc):
    artifact(doc);case=make_homologation_case(doc,sets=[reqset(doc)]);evaluate_homologation_case(case);baseline=make_baseline(doc)
    gate=evaluate_release_gate(doc,baseline);assert gate["status"]=="BLOCKED" and any("homologation" in x for x in gate["issues"])
def test_compliance_objects_do_not_create_baseline_drift(doc):
    body=artifact(doc);baseline=make_baseline(doc);rs=reqset(doc);req=requirement(doc,rs);link_requirement_artifact(doc,req,body,"GEOMETRY")
    assert compare_baseline(doc,baseline)["clean"]
def test_command_api_exposes_and_runs_compliance_workflow(doc):
    body=artifact(doc);api=CommandAPI(doc);names={t["name"] for t in api.list_tools()}
    expected={"AUTO_CreateRequirementSet","AUTO_CreateRequirement","AUTO_TransitionRequirement","AUTO_LinkRequirementArtifact",
        "AUTO_DescribeTraceabilityMatrix","AUTO_CreateHomologationCase","AUTO_EvaluateHomologationCase"}
    assert expected.issubset(names)
    assert api.run_command("AUTO_CreateRequirementSet",{"name":"RS","label":"Rules","source":"UNECE test","version":"1","scope":"vehicle"}).ok
    assert api.run_command("AUTO_CreateRequirement",{"requirement_set":"RS","identifier":"R1","title":"Req","text":"Text","category":"REGULATORY","criticality":"HIGH","method":"ANALYSIS","criterion":"Pass"}).ok
    for role in ("GEOMETRY","CALCULATION","EVIDENCE","REPORT"):
        assert api.run_command("AUTO_LinkRequirementArtifact",{"requirement":"Requirement","artifact":body.Name,"role":role,"rationale":"test"}).ok
    assert api.run_command("AUTO_TransitionRequirement",{"requirement":"Requirement","status":"APPROVED"}).ok
    matrix=json.loads(api.run_command("AUTO_DescribeTraceabilityMatrix",{"requirement_set":"RS"}).message);assert matrix["status"]=="PASS"
def test_compliance_core_has_no_gui_network_or_external_plm_dependency():
    path=ROOT/"Automotive/governance/compliance.py";tree=ast.parse(path.read_text(encoding="utf-8"));imports=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):imports.extend(a.name for a in node.names)
        elif isinstance(node,ast.ImportFrom) and node.module:imports.append(node.module)
    assert not {"FreeCADGui","requests","urllib","socket","subprocess"}.intersection(imports)
