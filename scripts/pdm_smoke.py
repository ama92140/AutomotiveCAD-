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
    doc=App.newDocument("PDMSmoke")
    try:
        body=doc.addObject("Part::Feature","VehicleBody");body.Shape=Part.makeBox(100,50,30);api=CommandAPI(doc)
        if not api.run_command("AUTO_CreatePDMRepository",{"name":"Repo","label":"PDM local"}).ok:raise RuntimeError("repo")
        made=api.run_command("AUTO_RegisterPDMItem",{"repository":"Repo","target":"VehicleBody","item_number":"VEH-BODY","revision":"A","description":"Body","actor":"smoke"})
        if not made.ok:raise RuntimeError(made.message)
        item=next(o for o in doc.Objects if getattr(o,"AutomotiveType","")=="PDMItem")
        for status in ("FROZEN","RELEASED"):
            report=api.run_command("AUTO_TransitionPDMItem",{"repository":"Repo","item":item.Name,"status":status,"actor":"smoke"})
            if not report.ok:raise RuntimeError(report.message)
        milestone=api.run_command("AUTO_CreatePDMMilestone",{"repository":"Repo","code":"G1","label":"Gate 1","items_json":json.dumps([item.Name]),"baseline":""})
        if not milestone.ok:raise RuntimeError(milestone.message)
        gate=next(o for o in doc.Objects if getattr(o,"AutomotiveType","")=="PDMMilestone")
        achieved=api.run_command("AUTO_AchievePDMMilestone",{"repository":"Repo","milestone":gate.Name,"actor":"smoke"})
        if not achieved.ok:raise RuntimeError(achieved.message)
        with tempfile.TemporaryDirectory(prefix="automotive-pdm-") as folder:
            path=Path(folder)/"pdm.FCStd";doc.saveCopy(str(path));reopened=App.openDocument(str(path))
            try:
                if reopened.getObject(gate.Name).MilestoneStatus!="ACHIEVED":raise RuntimeError("persistence")
            finally:App.closeDocument(reopened.Name)
        print("PDM_SMOKE_OK");return 0
    finally:App.closeDocument(doc.Name)
if __name__=="__main__" or any(str(a).endswith("pdm_smoke.py") for a in sys.argv):raise SystemExit(main())
