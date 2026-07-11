#!/usr/bin/env python3
from __future__ import annotations
import json,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for extra in (ROOT,ROOT/"AdvancedSurface",ROOT/"AutomotiveCore"):
    if str(extra) not in sys.path:sys.path.insert(0,str(extra))
import FreeCAD as App
import Part,advanced_surface_api  # noqa
from automotive_core.command_api import CommandAPI
def face(doc,name,x0,x1):
    wire=Part.makePolygon([App.Vector(x0,0,0),App.Vector(x1,0,0),App.Vector(x1,10,0),App.Vector(x0,10,0),App.Vector(x0,0,0)])
    obj=doc.addObject("Part::Feature",name);obj.Shape=Part.Face(wire);return obj
def main():
    doc=App.newDocument("SurfaceQualitySmoke")
    try:
        a,b=face(doc,"PanelA",0,10),face(doc,"PanelB",10,20);api=CommandAPI(doc)
        run=api.run_command("AS_AnalyzeSurfaceContinuity",{"samples":11,"gap_tolerance_mm":.05,"angle_tolerance_deg":1,"curvature_tolerance_inv_mm":.01},targets=[(a.Name,"Face1"),(b.Name,"Face1")])
        if not run.ok:raise RuntimeError(run.message)
        report=next(o for o in doc.Objects if getattr(o,"AutomotiveType","")=="SurfaceQualityReport")
        if report.QualityStatus!="PASS":raise RuntimeError("quality")
        audit=json.loads(api.run_command("AS_AuditSurfaceQuality",{"small_edge_mm":.1,"tiny_face_mm2":.01},targets=[a.Name]).message)
        if audit["status"]!="PASS":raise RuntimeError("audit")
        with tempfile.TemporaryDirectory(prefix="automotive-quality-") as folder:
            exported=api.run_command("AS_ExportSurfaceQualityReport",{"directory":folder},targets=[report.Name])
            if not exported.ok or len(list(Path(folder).iterdir()))!=2:raise RuntimeError("export")
            path=Path(folder)/"quality.FCStd";doc.saveCopy(str(path));reopened=App.openDocument(str(path))
            try:
                if reopened.getObject(report.Name).QualityStatus!="PASS":raise RuntimeError("persistence")
            finally:App.closeDocument(reopened.Name)
        print("SURFACE_QUALITY_SMOKE_OK");return 0
    finally:App.closeDocument(doc.Name)
if __name__=="__main__" or any(str(a).endswith("surface_quality_smoke.py") for a in sys.argv):raise SystemExit(main())
