# -*- coding: utf-8 -*-
from __future__ import annotations
import ast,json,sys,uuid
from pathlib import Path
import pytest
App=pytest.importorskip("FreeCAD");Part=pytest.importorskip("Part")
ROOT=Path(__file__).resolve().parents[1]
for extra in (ROOT,ROOT/"AdvancedSurface",ROOT/"Automotive",ROOT/"AutomotiveCore"):
    if str(extra) not in sys.path:sys.path.insert(0,str(extra))
import advanced_surface_api  # noqa
from automotive_core.command_api import CommandAPI
from advanced_surface_core.continuity import (analyze_face_continuity,audit_shape_quality,
    make_quality_report,result_from_report,write_reports)
from governance.digital_thread import evaluate_release_gate,make_baseline
pytestmark=pytest.mark.freecad

class FakeEdge:
    def __init__(self,points):self.points=points
    def discretize(self,Number=None):
        n=Number or len(self.points)
        if n==len(self.points):return list(self.points)
        a,b=self.points[0],self.points[-1]
        return [a+(b-a)*(i/(n-1)) for i in range(n)]
class FakeSurface:
    def parameter(self,p):return p.x,p.y
class FakeFace:
    Surface=FakeSurface()
    def __init__(self,points,normal,curvature=(0,0)):
        self.Edges=[FakeEdge(points)];self._normal=App.Vector(*normal);self._curvature=curvature
    def normalAt(self,u,v):return App.Vector(self._normal)
    def curvatureAt(self,u,v):return self._curvature
class NoCurvatureFace(FakeFace):
    def curvatureAt(self,u,v):raise RuntimeError("missing")

@pytest.fixture
def doc():
    d=App.newDocument("Quality_%s"%uuid.uuid4().hex[:8]);d.UndoMode=1;yield d
    try:App.closeDocument(d.Name)
    except Exception:pass
def pts(x=0,reverse=False):
    values=[App.Vector(x,0,0),App.Vector(x,5,0),App.Vector(x,10,0)]
    return list(reversed(values)) if reverse else values
def _planar_feature(doc,name,x0,x1):
    wire=Part.makePolygon([App.Vector(x0,0,0),App.Vector(x1,0,0),App.Vector(x1,10,0),App.Vector(x0,10,0),App.Vector(x0,0,0)])
    obj=doc.addObject("Part::Feature",name);obj.Shape=Part.Face(wire);return obj

def test_g2_for_coincident_equal_normals_and_curvature():
    r=analyze_face_continuity(FakeFace(pts(),(0,0,1),(.1,.2)),FakeFace(pts(reverse=True),(0,0,1),(.1,.2)),3)
    assert r["achieved"]=="G2" and r["status"]=="PASS" and r["gap_mm"]["max"]==0
def test_g1_when_curvature_differs():
    r=analyze_face_continuity(FakeFace(pts(),(0,0,1),(0,.1)),FakeFace(pts(),(0,0,1),(0,.5)),3,curvature_tolerance_inv_mm=.01)
    assert r["achieved"]=="G1" and r["curvature_delta_inv_mm"]["max"]==pytest.approx(.4)
def test_g0_when_normals_are_not_tangent():
    r=analyze_face_continuity(FakeFace(pts(),(0,0,1)),FakeFace(pts(),(1,0,0)),3)
    assert r["achieved"]=="G0" and r["normal_angle_deg"]["max"]==pytest.approx(90)
def test_none_when_position_gap_exceeds_tolerance():
    r=analyze_face_continuity(FakeFace(pts(),(0,0,1)),FakeFace(pts(.5),(0,0,1)),3,gap_tolerance_mm=.05)
    assert r["achieved"]=="NONE" and r["status"]=="FAIL"
def test_missing_curvature_limits_result_to_g1():
    r=analyze_face_continuity(NoCurvatureFace(pts(),(0,0,1)),NoCurvatureFace(pts(),(0,0,1)),3)
    assert r["achieved"]=="G1" and r["missing_data"]
def test_reversed_edge_orientation_is_aligned():
    r=analyze_face_continuity(FakeFace(pts(),(0,0,1)),FakeFace(pts(reverse=True),(0,0,1)),11)
    assert r["gap_mm"]["max"]==pytest.approx(0)
def test_closest_edge_pair_is_selected_automatically():
    a=FakeFace(pts(),(0,0,1));a.Edges.insert(0,FakeEdge(pts(100)))
    b=FakeFace(pts(),(0,0,1));r=analyze_face_continuity(a,b,3)
    assert r["edge_a"]==2 and r["edge_b"]==1
def test_shape_quality_passes_valid_box():
    r=audit_shape_quality(Part.makeBox(10,20,30));assert r["status"]=="PASS"
    assert r["metrics"]["faces"]==6 and r["metrics"]["volume_mm3"]==pytest.approx(6000)
def test_shape_quality_warns_about_small_topology():
    r=audit_shape_quality(Part.makeBox(.01,.01,.01),small_edge_mm=.1,tiny_face_mm2=.01)
    assert r["status"]=="WARN" and r["metrics"]["small_edges"] and r["metrics"]["tiny_faces"]
def test_shape_quality_rejects_null_shape():
    assert audit_shape_quality(Part.Shape())["status"]=="FAIL"
def test_persistent_report_links_sources_and_roundtrips(doc):
    a=_planar_feature(doc,"A",0,10);b=_planar_feature(doc,"B",10,20)
    result={"status":"PASS","achieved":"G1","evaluated_utc":"x"}
    report=make_quality_report(doc,a,"Face1",b,"Face1",result)
    assert report.ObjectA is a and report.ContinuityAchieved=="G1" and result_from_report(report)==result
def test_json_and_html_reports_are_exported(tmp_path):
    result={"status":"PASS","achieved":"G2","value":"<unsafe>"};paths=write_reports(result,str(tmp_path))
    assert json.loads(Path(paths["json"]).read_text(encoding="utf-8"))["achieved"]=="G2"
    content=Path(paths["html"]).read_text(encoding="utf-8");assert "&lt;unsafe&gt;" in content
def test_command_api_exposes_quality_tools(doc):
    names={t["name"] for t in CommandAPI(doc).list_tools()}
    assert {"AS_AnalyzeSurfaceContinuity","AS_AuditSurfaceQuality","AS_DescribeSurfaceQualityReport","AS_ExportSurfaceQualityReport"}.issubset(names)
def test_command_api_analyzes_adjacent_planar_faces(doc):
    a=_planar_feature(doc,"A",0,10);b=_planar_feature(doc,"B",10,20);api=CommandAPI(doc)
    result=api.run_command("AS_AnalyzeSurfaceContinuity",{"samples":11,"gap_tolerance_mm":.05,"angle_tolerance_deg":1,"curvature_tolerance_inv_mm":.01},targets=[(a.Name,"Face1"),(b.Name,"Face1")])
    assert result.ok
    report=next(o for o in doc.Objects if getattr(o,"AutomotiveType","")=="SurfaceQualityReport")
    assert report.QualityStatus=="PASS" and report.ContinuityAchieved in ("G1","G2")
def test_quality_audit_command_is_read_only(doc):
    obj=doc.addObject("Part::Feature","Box");obj.Shape=Part.makeBox(1,2,3);before=len(doc.Objects)
    report=CommandAPI(doc).run_command("AS_AuditSurfaceQuality",{"small_edge_mm":.1,"tiny_face_mm2":.01},targets=[obj.Name])
    assert report.ok and json.loads(report.message)["status"]=="PASS" and len(doc.Objects)==before
def test_continuity_dry_run_does_not_create_report(doc):
    a=_planar_feature(doc,"A",0,10);b=_planar_feature(doc,"B",10,20);before=len(doc.Objects)
    report=CommandAPI(doc).run_command("AS_AnalyzeSurfaceContinuity",{"samples":11,"gap_tolerance_mm":.05,"angle_tolerance_deg":1,"curvature_tolerance_inv_mm":.01},targets=[(a.Name,"Face1"),(b.Name,"Face1")],dry_run=True)
    assert report.ok and len(doc.Objects)==before
def test_continuity_rejects_whole_objects(doc):
    a=_planar_feature(doc,"A",0,10);b=_planar_feature(doc,"B",10,20)
    report=CommandAPI(doc).run_command("AS_AnalyzeSurfaceContinuity",targets=[a.Name,b.Name])
    assert not report.ok and not any(getattr(o,"AutomotiveType","")=="SurfaceQualityReport" for o in doc.Objects)
def test_failed_quality_report_blocks_digital_release(doc):
    _planar_feature(doc,"A",0,10);baseline=make_baseline(doc);report=doc.addObject("App::FeaturePython","Quality")
    report.addProperty("App::PropertyString","AutomotiveType");report.AutomotiveType="SurfaceQualityReport"
    report.addProperty("App::PropertyString","QualityStatus");report.QualityStatus="FAIL"
    gate=evaluate_release_gate(doc,baseline);assert gate["status"]=="BLOCKED" and any("surface" in x for x in gate["issues"])
def test_quality_report_command_is_undoable_and_reloads(doc,tmp_path):
    a=_planar_feature(doc,"A",0,10);b=_planar_feature(doc,"B",10,20);api=CommandAPI(doc)
    result=api.run_command("AS_AnalyzeSurfaceContinuity",{"samples":7,"gap_tolerance_mm":.05,"angle_tolerance_deg":1,"curvature_tolerance_inv_mm":.01},targets=[(a.Name,"Face1"),(b.Name,"Face1")]);assert result.ok
    name=next(o.Name for o in doc.Objects if getattr(o,"AutomotiveType","")=="SurfaceQualityReport")
    doc.undo();assert doc.getObject(name) is None;doc.redo();assert doc.getObject(name) is not None
    path=tmp_path/"quality.FCStd";doc.saveCopy(str(path));reopened=App.openDocument(str(path))
    try:assert reopened.getObject(name).QualityStatus=="PASS"
    finally:App.closeDocument(reopened.Name)
def test_quality_core_has_no_gui_network_or_solver_dependency():
    path=ROOT/"AdvancedSurface/advanced_surface_core/continuity.py";tree=ast.parse(path.read_text(encoding="utf-8"));imports=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):imports.extend(a.name for a in node.names)
        elif isinstance(node,ast.ImportFrom) and node.module:imports.append(node.module)
    assert not {"FreeCADGui","requests","urllib","socket","subprocess"}.intersection(imports)
