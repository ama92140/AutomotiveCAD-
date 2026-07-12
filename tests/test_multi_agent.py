# -*- coding: utf-8 -*-
from __future__ import annotations
import ast,json,sys
from pathlib import Path
from types import SimpleNamespace
import pytest
ROOT=Path(__file__).resolve().parents[1]
for extra in (ROOT,ROOT/"Automotive",ROOT/"AutomotiveCore"):
    if str(extra) not in sys.path:sys.path.insert(0,str(extra))
from ai.knowledge_base import LocalKnowledgeBase
from ai.multi_agent import MultiAgentOrchestrator,evaluate_package,evaluate_plan
from ai.runtime import SafeAgentRuntime
from ai.specialist_agents import DOMAIN_TOOLS,READ_ONLY,SpecialistAgent,default_specialists
def request(command,params=None,targets=None,reason="Vérification métier"):
    return json.dumps({"command":command,"params":params or {},"targets":targets or [],"reason":reason})
def report(command,ok=True,dry=True):return SimpleNamespace(ok=ok,command=command,message="ok",created_objects=[],modified_objects=[],errors=[],warnings=[],dry_run=dry,would_create=[],would_modify=[])
class Bridge:
    def __init__(self):self.executions=[]
    def plan(self,*a,**k):return {"ok":True,"issues":[]}
    def dry_run(self,command,params=None,targets=None):return report(command)
    def execute(self,command,params=None,targets=None):self.executions.append(command);return report(command,True,False)
class FixedRuntime:
    def propose(self,domain,prompt):
        command=next(iter(sorted(DOMAIN_TOOLS[domain])))
        return {"plan_id":domain,"digest":"d-"+domain,"status":"CONFIRMATION_REQUIRED",
            "actions":[{"command":command,"params":{},"targets":[],"reason":"test"}],"dry_runs":[{"ok":True}]}

def test_four_specialists_have_disjoint_names():
    assert [a.name for a in default_specialists()]==["architecture","surfaces","simulation","homologation"]
def test_unknown_specialist_domain_is_rejected():
    with pytest.raises(ValueError,match="Domaine"):SpecialistAgent("magic")
def test_specialist_requires_strict_json():
    with pytest.raises(ValueError,match="JSON"):SpecialistAgent("architecture").propose("inspecte")
def test_specialist_requires_exact_schema():
    with pytest.raises(ValueError,match="clés"):SpecialistAgent("architecture").propose(json.dumps({"command":"x"}))
def test_cross_domain_tool_is_rejected():
    with pytest.raises(ValueError,match="hors domaine"):SpecialistAgent("surfaces").propose(request("AUTO_DescribeVehicleArchitecture"))
def test_specialist_preserves_explicit_parameters_and_targets():
    action=SpecialistAgent("surfaces").propose(request("AS_AuditSurfaceQuality",{"small_edge_mm":.2},["Body"]))[0]
    assert action.params=={"small_edge_mm":.2} and action.targets==["Body"]
def test_specialist_metadata_marks_read_only_command():
    agent=SpecialistAgent("architecture");agent.propose(request("AUTO_DescribeVehicleArchitecture"))
    assert agent.last_metadata=={"domain":"architecture","read_only":True,"structured_request":True}
def test_safe_runtime_includes_specialists_and_requires_confirmation():
    runtime=SafeAgentRuntime(Bridge());plan=runtime.propose("architecture",request("AUTO_DescribeVehicleArchitecture"))
    assert plan["status"]=="CONFIRMATION_REQUIRED" and plan["agent"]=="architecture"
def test_orchestrator_builds_independent_domain_plans():
    package=MultiAgentOrchestrator(FixedRuntime()).propose([
        {"domain":"architecture","request":"a"},{"domain":"simulation","request":"s"}])
    assert package["domains"]==["architecture","simulation"] and len(package["plans"])==2
    assert package["confirmation_policy"]=="EACH_PLAN_INDIVIDUALLY"
def test_orchestrator_rejects_duplicate_domain():
    with pytest.raises(ValueError,match="seul plan"):MultiAgentOrchestrator(FixedRuntime()).propose([
        {"domain":"surfaces","request":"a"},{"domain":"surfaces","request":"b"}])
def test_orchestrator_limits_task_count():
    with pytest.raises(ValueError,match="Entre 1 et 2"):MultiAgentOrchestrator(FixedRuntime(),max_tasks=2).propose([
        {"domain":"architecture","request":"a"},{"domain":"surfaces","request":"b"},{"domain":"simulation","request":"c"}])
def test_knowledge_base_requires_complete_source():
    with pytest.raises(ValueError,match="incomplet"):LocalKnowledgeBase().add("id","title","text","")
def test_knowledge_base_rejects_duplicate_id():
    kb=LocalKnowledgeBase();kb.add("R1","Rule","body","UNECE")
    with pytest.raises(ValueError,match="déjà"):kb.add("R1","Other","text","source")
def test_knowledge_search_returns_ranked_citations_and_hash():
    kb=LocalKnowledgeBase([{"doc_id":"A","title":"Crash frontal","text":"preuve crash frontal véhicule","source":"UNECE R94"},
        {"doc_id":"B","title":"Vision","text":"champ de vision","source":"UNECE R125"}])
    result=kb.search("crash frontal");assert result[0]["id"]=="A" and len(result[0]["sha256"])==64 and result[0]["source"]=="UNECE R94"
def test_knowledge_context_never_invents_missing_source():
    context=LocalKnowledgeBase().answer_context("homologation");assert context["status"]=="NO_SOURCE" and context["citations"]==[]
def test_orchestrator_attaches_documentary_citations():
    kb=LocalKnowledgeBase([{"doc_id":"R","title":"Surface","text":"qualité surface carrosserie","source":"Internal Q1"}])
    package=MultiAgentOrchestrator(FixedRuntime(),kb).propose([{"domain":"surfaces","request":"x"}],"qualité surface")
    assert package["citations"]["status"]=="SOURCED" and package["citations"]["citations"][0]["id"]=="R"
def test_plan_evaluation_passes_valid_dry_run():
    plan=FixedRuntime().propose("architecture","");assert evaluate_plan(plan,"architecture")["status"]=="PASS"
def test_plan_evaluation_rejects_cross_domain_action():
    plan=FixedRuntime().propose("architecture","");plan["actions"][0]["command"]="AS_AuditSurfaceQuality"
    assert evaluate_plan(plan,"architecture")["status"]=="FAIL"
def test_package_evaluation_requires_sources_when_question_requested():
    package=MultiAgentOrchestrator(FixedRuntime(),LocalKnowledgeBase()).propose([{"domain":"homologation","request":"x"}],"règle absente")
    assert evaluate_package(package)["status"]=="FAIL"
def test_agent_modules_have_no_freecad_gui_part_network_or_subprocess_imports():
    imports=[]
    for filename in ("specialist_agents.py","knowledge_base.py","multi_agent.py"):
        tree=ast.parse((ROOT/"Automotive/ai"/filename).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):imports.extend(a.name for a in node.names)
            elif isinstance(node,ast.ImportFrom) and node.module:imports.append(node.module)
    assert not {"FreeCAD","FreeCADGui","Part","requests","urllib","socket","subprocess"}.intersection(imports)
