#!/usr/bin/env python3
from __future__ import annotations
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for extra in (ROOT,ROOT/"AdvancedSurface",ROOT/"Automotive",ROOT/"AutomotiveCore"):
    if str(extra) not in sys.path:sys.path.insert(0,str(extra))
import FreeCAD as App
import Part,advanced_surface_api,automotive_api  # noqa
from automotive_core.agent_bridge import AgentBridge
from ai.knowledge_base import LocalKnowledgeBase
from ai.multi_agent import MultiAgentOrchestrator,evaluate_package
from ai.runtime import SafeAgentRuntime
def request(command,params=None,targets=None,reason="smoke"):
    return json.dumps({"command":command,"params":params or {},"targets":targets or [],"reason":reason})
def main():
    doc=App.newDocument("MultiAgentSmoke")
    try:
        body=doc.addObject("Part::Feature","Body");body.Shape=Part.makeBox(10,20,30)
        runtime=SafeAgentRuntime(AgentBridge(doc,agent_name="multi-agent-smoke"))
        kb=LocalKnowledgeBase([{"doc_id":"Q1","title":"Qualité B-Rep","text":"Audit qualité surface et petites arêtes",
            "source":"Procédure interne Q1","version":"1"}])
        package=MultiAgentOrchestrator(runtime,kb).propose([
            {"domain":"architecture","request":request("AUTO_DescribeVehicleArchitecture",reason="décrire architecture")},
            {"domain":"surfaces","request":request("AS_AuditSurfaceQuality",{"small_edge_mm":.1,"tiny_face_mm2":.01},[body.Name],"auditer B-Rep")}],
            "qualité surface")
        if evaluate_package(package)["status"]!="PASS":raise RuntimeError("evaluation")
        for plan in package["plans"]:
            result=runtime.confirm_and_execute(plan["plan_id"],plan["digest"])
            if result["status"]!="EXECUTED":raise RuntimeError("execution")
        print("MULTI_AGENT_SMOKE_OK");return 0
    finally:App.closeDocument(doc.Name)
if __name__=="__main__" or any(str(a).endswith("multi_agent_smoke.py") for a in sys.argv):raise SystemExit(main())
