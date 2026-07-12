# -*- coding: utf-8 -*-
"""Façade applicative du runtime sécurisé pour le dock et les scripts."""

from __future__ import annotations

from automotive_core.agent_bridge import AgentBridge
from ai.pilot_agents import DiagnosticPilotAgent, ErgonomicsPilotAgent
from ai.provider_agent import ProviderBackedAgent
from ai.providers import create_provider, provider_status as _provider_status
from ai.runtime import RuntimeError, SafeAgentRuntime
from ai.specialist_agents import DOMAIN_TOOLS

_runtimes = {}
_plan_runtimes = {}


def _get_runtime(doc=None, provider_name="local", transport=None):
    if doc is None:
        import FreeCAD as App
        doc = App.ActiveDocument
    if doc is None:
        raise RuntimeError("Aucun document actif")
    name = str(provider_name or "local").strip().lower()
    cache_key = (id(doc), name, id(transport) if transport is not None else 0)
    if cache_key not in _runtimes:
        bridge = AgentBridge(
            doc, agent_name="automotive-pilot-runtime",
            metadata={"safety_flow": "plan-dry-run-confirm-execute",
                      "provider": name})
        agents = None
        if name != "local":
            provider = create_provider(name, transport=transport)
            tools = bridge.list_tools()
            agents = [
                ProviderBackedAgent(
                    "diagnostic", provider,
                    DiagnosticPilotAgent.allowed_tools, tools),
                ProviderBackedAgent(
                    "ergonomics", provider,
                    ErgonomicsPilotAgent.allowed_tools, tools),
            ]
            agents.extend(ProviderBackedAgent(domain,provider,allowed,tools)
                          for domain,allowed in DOMAIN_TOOLS.items())
        _runtimes[cache_key] = SafeAgentRuntime(bridge, agents=agents)
    return _runtimes[cache_key]


def propose(domain: str, prompt: str, doc=None, provider_name="local",
            transport=None) -> dict:
    requested=str(domain).lower().strip()
    if requested.startswith("diagn"):agent="diagnostic"
    elif requested.startswith("ergo"):agent="ergonomics"
    elif requested in DOMAIN_TOOLS:agent=requested
    else:return {"ok":False,"error":"Domaine agent inconnu : %s"%domain}
    try:
        if doc is None:
            import FreeCAD as App
            doc = App.ActiveDocument
        runtime = _get_runtime(doc, provider_name, transport=transport)
        plan = runtime.propose(agent, prompt)
        _plan_runtimes[plan["plan_id"]] = (runtime, doc)
        return {"ok": True, "plan": plan}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def confirm_and_execute(plan_id: str, digest: str, doc=None) -> dict:
    try:
        runtime = _runtime_for_plan(plan_id, doc)
        result = runtime.confirm_and_execute(plan_id, digest)
        _plan_runtimes.pop(plan_id, None)
        return {"ok": True, "plan": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def reject(plan_id: str, doc=None) -> dict:
    try:
        runtime = _runtime_for_plan(plan_id, doc)
        result = runtime.reject(plan_id)
        _plan_runtimes.pop(plan_id, None)
        return {"ok": True, "plan": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def provider_status() -> dict:
    return _provider_status()


def _runtime_for_plan(plan_id: str, doc=None):
    entry = _plan_runtimes.get(plan_id)
    if entry is None:
        raise RuntimeError("Plan inconnu ou session FreeCAD redémarrée")
    runtime, planned_doc = entry
    if doc is None:
        import FreeCAD as App
        doc = App.ActiveDocument
    if doc is not planned_doc:
        raise RuntimeError(
            "Le document actif a changé depuis le dry-run ; créez un nouveau plan")
    return runtime


def reset_for_tests():
    _runtimes.clear()
    _plan_runtimes.clear()
