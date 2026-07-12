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
    doc=App.newDocument("ComplianceSmoke")
    try:
        body=doc.addObject("Part::Feature","VehicleBody");body.Shape=Part.makeBox(100,50,30);api=CommandAPI(doc)
        if not api.run_command("AUTO_CreateRequirementSet",{"name":"VehicleRules","label":"Règles véhicule","source":"UNECE R-test clause 1","version":"2026.1","scope":"Vehicle"}).ok:raise RuntimeError("set")
        if not api.run_command("AUTO_CreateRequirement",{"requirement_set":"VehicleRules","identifier":"REQ-001","title":"Envelope","text":"Respecter enveloppe","category":"REGULATORY","criticality":"HIGH","method":"ANALYSIS","criterion":"Rapport approuvé"}).ok:raise RuntimeError("requirement")
        for role in ("GEOMETRY","CALCULATION","EVIDENCE","REPORT"):
            if not api.run_command("AUTO_LinkRequirementArtifact",{"requirement":"Requirement","artifact":body.Name,"role":role,"rationale":"smoke"}).ok:raise RuntimeError(role)
        if not api.run_command("AUTO_TransitionRequirement",{"requirement":"Requirement","status":"APPROVED"}).ok:raise RuntimeError("approval")
        if json.loads(api.run_command("AUTO_DescribeTraceabilityMatrix",{"requirement_set":"VehicleRules"}).message)["status"]!="PASS":raise RuntimeError("matrix")
        if not api.run_command("AUTO_CreateHomologationCase",{"name":"EUCase","label":"Dossier UE","sets_json":"[\"VehicleRules\"]","market":"EU","programme":"P1"}).ok:raise RuntimeError("case")
        if not api.run_command("AUTO_EvaluateHomologationCase",{"case":"EUCase"}).ok or doc.getObject("EUCase").ComplianceStatus!="PASS":raise RuntimeError("evaluation")
        with tempfile.TemporaryDirectory(prefix="automotive-compliance-") as folder:
            path=Path(folder)/"compliance.FCStd";doc.saveCopy(str(path));reopened=App.openDocument(str(path))
            try:
                if reopened.getObject("EUCase").ComplianceStatus!="PASS":raise RuntimeError("persistence")
            finally:App.closeDocument(reopened.Name)
        print("COMPLIANCE_SMOKE_OK");return 0
    finally:App.closeDocument(doc.Name)
if __name__=="__main__" or any(str(a).endswith("compliance_smoke.py") for a in sys.argv):raise SystemExit(main())
