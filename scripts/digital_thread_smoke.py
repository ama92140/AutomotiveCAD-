#!/usr/bin/env python3
from __future__ import annotations
import json,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for extra in (ROOT,ROOT/"Automotive",ROOT/"AutomotiveCore"):
    if str(extra) not in sys.path:sys.path.insert(0,str(extra))
import FreeCAD as App
import Part,automotive_api  # noqa
from automotive_core.command_api import CommandAPI
def main():
    doc=App.newDocument("DigitalThreadSmoke")
    try:
        body=doc.addObject("Part::Feature","VehicleBody");body.Shape=Part.makeBox(100,50,30);api=CommandAPI(doc)
        made=api.run_command("AUTO_CreateEngineeringBaseline",{"name":"ReleaseBaseline","revision":"A","description":"Smoke release","source_commit":"local"})
        if not made.ok:raise RuntimeError(made.message)
        gate=json.loads(api.run_command("AUTO_EvaluateReleaseGate",{"baseline":"ReleaseBaseline"}).message)
        if gate["status"]!="READY" or gate["techdraw_required"]:raise RuntimeError("gate")
        released=api.run_command("AUTO_ReleaseEngineeringBaseline",{"baseline":"ReleaseBaseline"})
        if not released.ok:raise RuntimeError(released.message)
        with tempfile.TemporaryDirectory(prefix="automotive-thread-") as folder:
            path=Path(folder)/"released.FCStd";doc.saveCopy(str(path));reopened=App.openDocument(str(path))
            try:
                if reopened.getObject("ReleaseBaseline").MaturityStatus!="RELEASED":raise RuntimeError("persistence")
            finally:App.closeDocument(reopened.Name)
        print("DIGITAL_THREAD_SMOKE_OK");return 0
    finally:App.closeDocument(doc.Name)
if __name__=="__main__" or any(str(a).endswith("digital_thread_smoke.py") for a in sys.argv):raise SystemExit(main())
