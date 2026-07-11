# -*- coding: utf-8 -*-
"""Façade applicative du runtime sécurisé pour le dock et les scripts."""

from __future__ import annotations

from automotive_core.agent_bridge import AgentBridge
from ai.runtime import RuntimeError, SafeAgentRuntime

_runtime = None
_document = None


def _get_runtime(doc=None):
    global _runtime, _document
    if doc is None:
        import FreeCAD as App
        doc = App.ActiveDocument
    if doc is None:
        raise RuntimeError("Aucun document actif")
    if _runtime is None or _document is not doc:
        _document = doc
        _runtime = SafeAgentRuntime(
            AgentBridge(doc, agent_name="automotive-pilot-runtime",
                        metadata={"safety_flow": "plan-dry-run-confirm-execute"})
        )
    return _runtime


def propose(domain: str, prompt: str, doc=None) -> dict:
    agent = "diagnostic" if str(domain).lower().startswith("diagn") else "ergonomics"
    try:
        return {"ok": True, "plan": _get_runtime(doc).propose(agent, prompt)}
    except RuntimeError as exc:
        return {"ok": False, "error": str(exc)}


def confirm_and_execute(plan_id: str, digest: str, doc=None) -> dict:
    try:
        return {"ok": True, "plan": _get_runtime(doc).confirm_and_execute(plan_id, digest)}
    except RuntimeError as exc:
        return {"ok": False, "error": str(exc)}


def reject(plan_id: str, doc=None) -> dict:
    try:
        return {"ok": True, "plan": _get_runtime(doc).reject(plan_id)}
    except RuntimeError as exc:
        return {"ok": False, "error": str(exc)}


def reset_for_tests():
    global _runtime, _document
    _runtime = None
    _document = None
