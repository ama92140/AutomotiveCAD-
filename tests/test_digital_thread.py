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
from governance.digital_thread import (compare_baseline,document_snapshot,evaluate_release_gate,
    make_baseline,make_change_request,release_baseline,transition_change)
pytestmark=pytest.mark.freecad

@pytest.fixture
def doc():
    d=App.newDocument("Thread_%s"%uuid.uuid4().hex[:8]);d.UndoMode=1;yield d
    try:App.closeDocument(d.Name)
    except Exception:pass
def _part(doc,name="Body"):
    o=doc.addObject("Part::Feature",name);o.Shape=Part.makeBox(10,20,30);return o

def test_snapshot_is_deterministic_and_records_geometry(doc):
    _part(doc);a,ha=document_snapshot(doc);b,hb=document_snapshot(doc)
    assert a==b and ha==hb and a[0]["properties"]["_geometry"]["volume"]==pytest.approx(6000)

def test_baseline_persists_revision_commit_and_hash(doc):
    _part(doc);b=make_baseline(doc,revision="B",description="Design freeze",source_commit="abc123")
    assert len(b.BaselineUUID)==32 and len(b.SnapshotSHA256)==64
    assert b.Revision=="B" and b.SourceCommit=="abc123" and b.MaturityStatus=="WORKING"

def test_fresh_baseline_is_clean(doc):
    _part(doc);b=make_baseline(doc);r=compare_baseline(doc,b)
    assert r["clean"] and not r["added"] and not r["modified"]

def test_compare_detects_added_object(doc):
    _part(doc);b=make_baseline(doc);_part(doc,"Wheel")
    assert compare_baseline(doc,b)["added"]==["Wheel"]

def test_compare_detects_deleted_object(doc):
    _part(doc);b=make_baseline(doc);doc.removeObject("Body")
    assert compare_baseline(doc,b)["deleted"]==["Body"]

def test_compare_detects_property_and_geometry_modification(doc):
    body=_part(doc);b=make_baseline(doc);body.Label="Changed";body.Shape=Part.makeBox(20,20,30)
    assert compare_baseline(doc,b)["modified"]==["Body"]

def test_governance_objects_do_not_create_false_drift(doc):
    body=_part(doc);b=make_baseline(doc);make_change_request(doc,"Change","Why",affected=[body])
    assert compare_baseline(doc,b)["clean"]

def test_change_request_links_affected_objects(doc):
    body=_part(doc);e=make_change_request(doc,"Wheelbase","Package update","HIGH",[body])
    assert len(e.ECRUUID)==32 and e.ChangeStatus=="DRAFT" and e.AffectedObjects==[body]

def test_change_request_rejects_unknown_severity(doc):
    with pytest.raises(ValueError,match="Sévérité"):make_change_request(doc,"x","y","MAGIC")

def test_change_request_happy_path_transitions(doc):
    e=make_change_request(doc,"x","y");transition_change(e,"SUBMITTED")
    transition_change(e,"APPROVED","Approved by test");transition_change(e,"IMPLEMENTED")
    assert e.ChangeStatus=="IMPLEMENTED" and e.Decision=="Approved by test"

def test_change_request_forbids_skip_and_requires_decision(doc):
    e=make_change_request(doc,"x","y")
    with pytest.raises(ValueError,match="interdite"):transition_change(e,"APPROVED","yes")
    transition_change(e,"SUBMITTED")
    with pytest.raises(ValueError,match="Décision"):transition_change(e,"REJECTED","")

def test_release_gate_ready_on_clean_local_baseline(doc):
    _part(doc);b=make_baseline(doc);r=evaluate_release_gate(doc,b)
    assert r["status"]=="READY" and r["techdraw_required"] is False and r["step22_deferred"]

def test_release_gate_blocks_drift(doc):
    _part(doc);b=make_baseline(doc);_part(doc,"Added")
    r=evaluate_release_gate(doc,b);assert r["status"]=="BLOCKED" and "Dérive" in r["issues"][0]

def test_release_gate_blocks_open_change(doc):
    body=_part(doc);b=make_baseline(doc);make_change_request(doc,"Open","why",affected=[body])
    r=evaluate_release_gate(doc,b);assert r["status"]=="BLOCKED" and "ECR" in r["issues"][0]

def test_release_gate_blocks_failed_section_validation(doc):
    _part(doc);b=make_baseline(doc);v=doc.addObject("App::FeaturePython","Validation")
    v.addProperty("App::PropertyString","AutomotiveType");v.AutomotiveType="SectionValidation"
    v.addProperty("App::PropertyString","ValidationStatus");v.ValidationStatus="FAIL"
    r=evaluate_release_gate(doc,b);assert r["status"]=="BLOCKED" and any("section" in x for x in r["issues"])

def test_release_marks_baseline_and_persists_report(doc):
    _part(doc);b=make_baseline(doc);released,report=release_baseline(doc,b)
    assert released.MaturityStatus=="RELEASED" and released.ReleasedUTC
    assert json.loads(released.ReleaseReportJSON)["status"]==report["status"]=="READY"

def test_release_refuses_blocked_or_second_release(doc):
    _part(doc);b=make_baseline(doc);_part(doc,"Drift")
    with pytest.raises(ValueError,match="bloquée"):release_baseline(doc,b)
    doc.removeObject("Drift");release_baseline(doc,b)
    with pytest.raises(ValueError,match="déjà"):release_baseline(doc,b)

def test_command_api_exposes_and_runs_digital_thread(doc):
    body=_part(doc);api=CommandAPI(doc);names={t["name"] for t in api.list_tools()}
    expected={"AUTO_CreateEngineeringBaseline","AUTO_CompareEngineeringBaseline","AUTO_CreateEngineeringChangeRequest","AUTO_TransitionEngineeringChange","AUTO_EvaluateReleaseGate","AUTO_ReleaseEngineeringBaseline"}
    assert expected.issubset(names)
    assert api.run_command("AUTO_CreateEngineeringBaseline",{"name":"BL","revision":"A","description":"","source_commit":"76fe49e"}).ok
    assert json.loads(api.run_command("AUTO_CompareEngineeringBaseline",{"baseline":"BL"}).message)["clean"]
    assert api.run_command("AUTO_CreateEngineeringChangeRequest",{"title":"E","rationale":"R","severity":"LOW"},targets=[body.Name]).ok

def test_release_command_is_undoable_and_baseline_reloads(doc,tmp_path):
    _part(doc);api=CommandAPI(doc);api.run_command("AUTO_CreateEngineeringBaseline",{"name":"BL","revision":"A","description":"","source_commit":""})
    result=api.run_command("AUTO_ReleaseEngineeringBaseline",{"baseline":"BL"});assert result.ok
    doc.undo();assert doc.getObject("BL").MaturityStatus=="WORKING"
    doc.redo();assert doc.getObject("BL").MaturityStatus=="RELEASED"
    path=tmp_path/"thread.FCStd";doc.saveCopy(str(path));reopened=App.openDocument(str(path))
    try:assert reopened.getObject("BL").MaturityStatus=="RELEASED"
    finally:App.closeDocument(reopened.Name)

def test_digital_thread_core_has_no_gui_network_plm_or_techdraw_dependency():
    path=ROOT/"Automotive/governance/digital_thread.py";tree=ast.parse(path.read_text(encoding="utf-8"));imports=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):imports.extend(a.name for a in node.names)
        elif isinstance(node,ast.ImportFrom) and node.module:imports.append(node.module)
    assert not {"FreeCADGui","requests","urllib","socket","TechDraw"}.intersection(imports)
