# -*- coding: utf-8 -*-
r"""Smoke du runtime sécurisé — à lancer via FreeCADCmd :

  & "<FreeCAD>\bin\FreeCADCmd.exe" <repo>\scripts\agent_runtime_smoke.py
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _extra in (os.path.join(_ROOT, "AutomotiveCore"),
               os.path.join(_ROOT, "Automotive"), _ROOT):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import FreeCAD as App

import automotive_api  # noqa: F401 — enregistre AUTO_*
from automotive_core.agent_bridge import AgentBridge
from ai.runtime import RuntimeError, SafeAgentRuntime


def main():
    doc = App.newDocument("AgentRuntimeSmoke")
    runtime = SafeAgentRuntime(AgentBridge(doc, agent_name="runtime-smoke"))

    plan = runtime.propose("diagnostic", "audit des ressources ergonomiques")
    assert plan["status"] == "CONFIRMATION_REQUIRED"
    assert plan["dry_runs"] and plan["dry_runs"][0]["ok"]
    print("[1] plan=%s dry-run=OK action=%s" % (
        plan["plan_id"], plan["actions"][0]["command"]))

    # La barrière doit être effective avant la confirmation.
    try:
        runtime.execute(plan["plan_id"])
        raise AssertionError("exécution silencieuse acceptée")
    except RuntimeError:
        print("[2] exécution sans confirmation refusée")

    result = runtime.confirm_and_execute(plan["plan_id"], plan["digest"])
    assert result["status"] == "EXECUTED"
    assert result["executions"] and result["executions"][0]["ok"]
    print("[3] confirmation humaine simulée, exécution=OK")

    App.closeDocument(doc.Name)
    print("\nAGENT_RUNTIME_SMOKE_OK")


main()
