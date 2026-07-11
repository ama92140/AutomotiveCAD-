#!/usr/bin/env python3
from __future__ import annotations
import sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for extra in (ROOT,ROOT/"Automotive",ROOT/"AutomotiveCore"):
    if str(extra) not in sys.path:sys.path.insert(0,str(extra))
import FreeCAD as App
import Part,automotive_api  # noqa
from automotive_core.command_api import CommandAPI
def main():
    doc=App.newDocument("GeometryRegressionSmoke")
    try:
        body=doc.addObject("Part::Feature","Body");body.Shape=Part.makeBox(10,20,30);api=CommandAPI(doc)
        if not api.run_command("AUTO_CreateGeometryReference",{"name":"GoldenBody","revision":"A"},targets=[body.Name]).ok:raise RuntimeError("reference")
        if not api.run_command("AUTO_EvaluateGeometryReference",{"reference":"GoldenBody"}).ok:raise RuntimeError("evaluation")
        if doc.getObject("GeometryRegressionReport").RegressionStatus!="PASS":raise RuntimeError("verdict")
        if not api.run_command("AUTO_CreateGeometryRegressionSuite",{"name":"BodySuite"}).ok:raise RuntimeError("suite")
        if not api.run_command("AUTO_AddGeometryReferenceToSuite",{"suite":"BodySuite","reference":"GoldenBody"}).ok:raise RuntimeError("add")
        if not api.run_command("AUTO_RunGeometryRegressionSuite",{"suite":"BodySuite"}).ok:raise RuntimeError("run")
        with tempfile.TemporaryDirectory(prefix="automotive-regression-") as folder:
            path=Path(folder)/"regression.FCStd";doc.saveCopy(str(path));reopened=App.openDocument(str(path))
            try:
                if reopened.getObject("BodySuite").SuiteStatus!="PASS":raise RuntimeError("persistence")
            finally:App.closeDocument(reopened.Name)
        print("GEOMETRY_REGRESSION_SMOKE_OK");return 0
    finally:App.closeDocument(doc.Name)
if __name__=="__main__" or any(str(a).endswith("geometry_regression_smoke.py") for a in sys.argv):raise SystemExit(main())
