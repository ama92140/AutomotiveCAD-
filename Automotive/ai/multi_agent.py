# -*- coding: utf-8 -*-
"""Orchestration et évaluation de plans spécialistes indépendants."""
from __future__ import annotations
import hashlib,json,uuid
from ai.specialist_agents import DOMAIN_TOOLS
class MultiAgentOrchestrator:
    def __init__(self,runtime,knowledge_base=None,max_tasks=4):
        self.runtime=runtime;self.knowledge_base=knowledge_base;self.max_tasks=max(1,int(max_tasks))
    def propose(self,tasks,question=""):
        if not isinstance(tasks,list) or not tasks or len(tasks)>self.max_tasks:raise ValueError("Entre 1 et %d tâches requises"%self.max_tasks)
        domains=[];plans=[]
        for task in tasks:
            if not isinstance(task,dict) or set(task)!={"domain","request"}:raise ValueError("Tâche domain/request requise")
            domain=str(task["domain"]).lower()
            if domain not in DOMAIN_TOOLS:raise ValueError("Domaine inconnu : %s"%domain)
            if domain in domains:raise ValueError("Un seul plan par domaine")
            domains.append(domain);plans.append(self.runtime.propose(domain,task["request"]))
        citations=self.knowledge_base.answer_context(question) if self.knowledge_base and question else {"status":"NOT_REQUESTED","citations":[]}
        payload=[{"plan_id":p["plan_id"],"digest":p["digest"]} for p in plans]
        digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        return {"package_id":uuid.uuid4().hex[:12],"status":"CONFIRMATIONS_REQUIRED","domains":domains,"plans":plans,
            "citations":citations,"digest":digest,"confirmation_policy":"EACH_PLAN_INDIVIDUALLY"}
def evaluate_plan(plan,domain):
    issues=[]
    if domain not in DOMAIN_TOOLS:issues.append("Domaine inconnu")
    allowed=DOMAIN_TOOLS.get(domain,frozenset())
    actions=plan.get("actions",[])
    if not actions:issues.append("Aucune action")
    for action in actions:
        if action.get("command") not in allowed:issues.append("Outil hors domaine : %s"%action.get("command"))
        if not str(action.get("reason","")).strip():issues.append("Justification absente")
    dry=plan.get("dry_runs",[])
    if len(dry)!=len(actions) or any(not report.get("ok") for report in dry):issues.append("Dry-run incomplet ou en échec")
    if plan.get("status") not in ("CONFIRMATION_REQUIRED","EXECUTED"):issues.append("Statut de plan non acceptable")
    return {"status":"PASS" if not issues else "FAIL","issues":issues,"domain":domain,"actions":len(actions)}
def evaluate_package(package):
    results=[evaluate_plan(plan,domain) for domain,plan in zip(package.get("domains",[]),package.get("plans",[]))]
    issues=[issue for result in results for issue in result["issues"]]
    citations=package.get("citations",{});requested=citations.get("status")!="NOT_REQUESTED"
    if requested and citations.get("status")!="SOURCED":issues.append("Question documentaire sans source")
    return {"status":"PASS" if not issues else "FAIL","issues":issues,"results":results,
        "confirmation_policy_ok":package.get("confirmation_policy")=="EACH_PLAN_INDIVIDUALLY"}
