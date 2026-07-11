# -*- coding: utf-8 -*-
r"""Smoke hors ligne des adaptateurs Claude + DeepSeek via FreeCADCmd."""

import json
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _extra in (os.path.join(_ROOT, "AutomotiveCore"),
               os.path.join(_ROOT, "Automotive"), _ROOT):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import FreeCAD as App

import automotive_api  # noqa: F401
from automotive_core.agent_bridge import AgentBridge
from ai.pilot_agents import DiagnosticPilotAgent
from ai.provider_agent import ProviderBackedAgent
from ai.providers.anthropic import AnthropicProvider
from ai.providers.deepseek import DeepSeekProvider
from ai.runtime import RuntimeError, SafeAgentRuntime

_PLAN = {
    "summary": "Audit ergonomique proposé par le fournisseur simulé.",
    "actions": [{"command": "AUTO_AuditErgoData", "params": {},
                 "targets": [], "reason": "Inventaire local demandé."}],
}


class OfflineTransport:
    def __init__(self, kind):
        self.kind = kind

    def post_json(self, url, headers, payload, timeout=45.0):
        text = json.dumps(_PLAN, ensure_ascii=False)
        if self.kind == "anthropic":
            return {"id": "offline-anthropic", "content": [{"type": "text", "text": text}]}
        return {"id": "offline-deepseek", "choices": [{"message": {"content": text}}]}


def main():
    for name, provider in (
        ("anthropic", AnthropicProvider("offline", transport=OfflineTransport("anthropic"))),
        ("deepseek", DeepSeekProvider("offline", transport=OfflineTransport("deepseek"))),
    ):
        doc = App.newDocument("ProviderSmoke_%s" % name)
        bridge = AgentBridge(doc, agent_name="provider-smoke-%s" % name)
        agent = ProviderBackedAgent(
            "diagnostic", provider, DiagnosticPilotAgent.allowed_tools,
            bridge.list_tools())
        runtime = SafeAgentRuntime(bridge, agents=[agent])
        plan = runtime.propose("diagnostic", "audit des ressources ergonomiques")
        assert plan["status"] == "CONFIRMATION_REQUIRED"
        try:
            runtime.execute(plan["plan_id"])
            raise AssertionError("barrière de confirmation contournée")
        except RuntimeError:
            pass
        result = runtime.confirm_and_execute(plan["plan_id"], plan["digest"])
        assert result["status"] == "EXECUTED"
        assert result["metadata"]["provider"] == name
        print("[%s] JSON -> plan -> dry-run -> confirmation -> execution : OK" % name)
        App.closeDocument(doc.Name)
    print("\nPROVIDER_RUNTIME_SMOKE_OK")


main()
