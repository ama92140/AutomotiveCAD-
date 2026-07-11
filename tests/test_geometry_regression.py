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
from governance.digital_thread import evaluate_release_gate,make_baseline
from quality.geometry_regression import (add_reference_to_suite,compare_signatures,evaluate_reference,
    make_geometry_reference,make_regression_report,make_regression_suite,result_from_report,run_suite,shape_signature)
pytestmark=pytest.mark.freecad

@pytest.fixture
def doc():
    d=App.newDocument("GeomRegression_%s"%uuid.uuid4().hex[:8]);d.UndoMode=1;yield d
    try:App.closeDocument(d.Name)
    except Exception:pass
def box(doc,name="Body",x=10,y=20,z=30):
    obj=doc.addObject("Part::Feature",name);obj.Shape=Part.makeBox(x,y,z);return obj

def test_signature_is_deterministic(doc):
    obj=box(doc);assert shape_signature(obj.Shape)==shape_signature(obj.Shape)
def test_signature_records_topology_and_metrics(doc):
    s=shape_signature(box(doc).Shape);assert s["topology"]["faces"]==6
    assert s["volume_mm3"]==pytest.approx(6000) and s["bbox_mm"]["z"]==30
def test_signature_rejects_null_shape():
    with pytest.raises(ValueError,match="nulle"):shape_signature(Part.Shape())
def test_identical_signature_passes(doc):
    s=shape_signature(box(doc).Shape);assert compare_signatures(s,s)["status"]=="PASS"
def test_metric_within_tolerance_passes(doc):
    s=shape_signature(box(doc).Shape);c=json.loads(json.dumps(s));c["bbox_mm"]["x"]+=.005
    assert compare_signatures(s,c,linear_tolerance_mm=.01)["status"]=="PASS"
def test_topology_change_fails(doc):
    s=shape_signature(box(doc).Shape);c=json.loads(json.dumps(s));c["topology"]["faces"]+=1
    assert compare_signatures(s,c)["status"]=="FAIL"
def test_volume_change_fails(doc):
    s=shape_signature(box(doc).Shape);c=json.loads(json.dumps(s));c["volume_mm3"]*=1.1
    assert compare_signatures(s,c)["status"]=="FAIL"
def test_translation_fails_center_and_bounds(doc):
    obj=box(doc);s=shape_signature(obj.Shape);obj.Placement.Base=App.Vector(1,0,0)
    r=compare_signatures(s,shape_signature(obj.Shape));assert r["status"]=="FAIL"
def test_reference_persists_source_and_hash(doc):
    obj=box(doc);ref=make_geometry_reference(doc,obj,revision="B")
    assert ref.SourceObject is obj and ref.ReferenceRevision=="B" and len(ref.SignatureSHA256)==64
def test_clean_reference_evaluation_passes(doc):
    ref=make_geometry_reference(doc,box(doc));assert evaluate_reference(ref)["status"]=="PASS"
def test_modified_geometry_fails_reference(doc):
    obj=box(doc);ref=make_geometry_reference(doc,obj);obj.Shape=Part.makeBox(11,20,30)
    assert evaluate_reference(ref)["status"]=="FAIL"
def test_report_roundtrips_result(doc):
    ref=make_geometry_reference(doc,box(doc));result=evaluate_reference(ref);report=make_regression_report(doc,ref,result)
    assert report.RegressionStatus=="PASS" and result_from_report(report)["status"]=="PASS"
def test_empty_suite_is_incomplete(doc):
    suite=make_regression_suite(doc);assert run_suite(suite)["status"]=="INCOMPLETE"
def test_suite_passes_clean_references(doc):
    suite=make_regression_suite(doc);add_reference_to_suite(suite,make_geometry_reference(doc,box(doc)))
    assert run_suite(suite)["status"]=="PASS" and suite.SuiteStatus=="PASS"
def test_suite_fails_when_one_part_drifts(doc):
    a=box(doc,"A");b=box(doc,"B");ra=make_geometry_reference(doc,a,"RefA");rb=make_geometry_reference(doc,b,"RefB")
    suite=make_regression_suite(doc);add_reference_to_suite(suite,ra);add_reference_to_suite(suite,rb);b.Shape=Part.makeBox(9,20,30)
    assert run_suite(suite)["status"]=="FAIL"
def test_duplicate_suite_reference_is_idempotent(doc):
    ref=make_geometry_reference(doc,box(doc));suite=make_regression_suite(doc)
    add_reference_to_suite(suite,ref);add_reference_to_suite(suite,ref);assert len(suite.References)==1
def test_command_api_exposes_and_runs_workflow(doc):
    obj=box(doc);api=CommandAPI(doc);names={x["name"] for x in api.list_tools()}
    assert {"AUTO_CreateGeometryReference","AUTO_EvaluateGeometryReference","AUTO_CreateGeometryRegressionSuite"}.issubset(names)
    created=api.run_command("AUTO_CreateGeometryReference",{"name":"Golden"},targets=[obj.Name]);assert created.ok
    evaluated=api.run_command("AUTO_EvaluateGeometryReference",{"reference":"Golden"});assert evaluated.ok
    assert doc.getObject("GeometryRegressionReport").RegressionStatus=="PASS"
def test_command_dry_run_and_undo(doc):
    obj=box(doc);api=CommandAPI(doc);before=len(doc.Objects)
    dry=api.run_command("AUTO_CreateGeometryReference",{"name":"Golden"},targets=[obj.Name],dry_run=True)
    assert dry.ok and len(doc.Objects)==before
    assert api.run_command("AUTO_CreateGeometryReference",{"name":"Golden"},targets=[obj.Name]).ok
    doc.undo();assert doc.getObject("Golden") is None
def test_failed_regression_blocks_release(doc):
    obj=box(doc);ref=make_geometry_reference(doc,obj);obj.Shape=Part.makeBox(11,20,30)
    make_regression_report(doc,ref,evaluate_reference(ref));baseline=make_baseline(doc)
    gate=evaluate_release_gate(doc,baseline);assert gate["status"]=="BLOCKED"
    assert any("Régression géométrique" in issue for issue in gate["issues"])
def test_core_has_no_gui_network_or_process_dependency():
    path=ROOT/"Automotive/quality/geometry_regression.py";tree=ast.parse(path.read_text(encoding="utf-8"));imports=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):imports.extend(a.name for a in node.names)
        elif isinstance(node,ast.ImportFrom) and node.module:imports.append(node.module)
    assert not {"FreeCADGui","requests","urllib","socket","subprocess"}.intersection(imports)
