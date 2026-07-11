#!/usr/bin/env python3
"""Smoke étape 23 : fédération descriptive, audit, manifeste, persistance."""
from __future__ import annotations
import json,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for extra in (ROOT,ROOT/"Automotive",ROOT/"AutomotiveCore"):
    if str(extra) not in sys.path:sys.path.insert(0,str(extra))
import FreeCAD as App
import automotive_api  # noqa
from automotive_core.command_api import CommandAPI

def var(name,unit):return {"name":name,"unit":unit}
def main():
    doc=App.newDocument("FederationSmoke")
    try:
        api=CommandAPI(doc)
        if not api.run_command("AUTO_CreateSimulationStudy",{"name":"VehicleFederation","label":"Vehicle Federation","start_time":0,"stop_time":2,"step_size":.01}).ok:raise RuntimeError("study")
        base={"study":"VehicleFederation","model_path":"","cad_reference":""}
        for data in ({**base,"name":"AeroCFD","domain":"CFD","backend":"OpenFOAM","inputs_json":"[]","outputs_json":json.dumps([var("drag","N")])},
                     {**base,"name":"VehicleMBD","domain":"MBD","backend":"Chrono","inputs_json":json.dumps([var("force","N")]),"outputs_json":"[]"}):
            report=api.run_command("AUTO_AddSimulationParticipant",data)
            if not report.ok:raise RuntimeError(report.message)
        link=api.run_command("AUTO_ConnectSimulationSignals",{"study":"VehicleFederation","source":"AeroCFD","source_variable":"drag","target":"VehicleMBD","target_variable":"force","scale":1,"offset":0,"sample_time":.01})
        if not link.ok:raise RuntimeError(link.message)
        audit=json.loads(api.run_command("AUTO_AuditSimulationFederation",{"study":"VehicleFederation"}).message)
        if audit["status"]!="READY" or audit["executes_solvers"]:raise RuntimeError("audit")
        with tempfile.TemporaryDirectory(prefix="automotive-federation-") as folder:
            exported=api.run_command("AUTO_ExportSimulationManifest",{"study":"VehicleFederation","directory":folder})
            if not exported.ok:raise RuntimeError(exported.message)
            path=Path(folder)/"federation.FCStd";doc.saveCopy(str(path));reopened=App.openDocument(str(path))
            try:
                if len(reopened.getObject("VehicleFederation").Participants)!=2:raise RuntimeError("persistence")
            finally:App.closeDocument(reopened.Name)
        print("SIMULATION_FEDERATION_SMOKE_OK");return 0
    finally:App.closeDocument(doc.Name)
if __name__=="__main__" or any(str(a).endswith("simulation_federation_smoke.py") for a in sys.argv):raise SystemExit(main())
