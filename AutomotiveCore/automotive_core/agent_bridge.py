# -*- coding: utf-8 -*-
"""AgentBridge : LA façade unique des futurs agents IA (MVP, sans LLM).

Contrat :
- un agent = un utilisateur scripté : il ne manipule JAMAIS FreeCAD,
  le document ou OpenCascade directement ;
- toute action passe par CommandAPI (validations, TransactionGuard,
  ErrorManager) — chaque exécution est annulable par l'humain ;
- toute action (dry-run, exécution, erreur) est journalisée.

Aucun LLM, LangGraph, FastAPI ni agent n'est branché ici : cette classe
est le point d'ancrage qu'ils utiliseront à l'étape suivante.
Aucun import FreeCADGui.
"""

from __future__ import annotations

from typing import List, Optional

from automotive_core import command_registry, errors
from automotive_core.agent_journal import AgentJournal
from automotive_core.command_api import CommandAPI, RunReport


class AgentBridge:
    def __init__(self, doc=None, agent_name: str = "agent",
                 api: Optional[CommandAPI] = None,
                 journal: Optional[AgentJournal] = None,
                 metadata: Optional[dict] = None):
        self._api = api or CommandAPI(doc)
        self._journal = journal or AgentJournal()
        self._journal.start_session(agent_name, metadata=metadata)

    # -- découverte -------------------------------------------------------------

    def list_tools(self, include_gui: bool = False) -> List[dict]:
        return self._api.list_tools(include_gui=include_gui)

    def describe_tool(self, name: str) -> dict:
        return self._api.describe_tool(name)

    # -- plan / dry-run / exécution ------------------------------------------------

    def plan(self, command_name: str, params: Optional[dict] = None,
             targets: Optional[list] = None) -> dict:
        """Plan d'exécution SANS accès au document : la commande existe-t-elle,
        est-elle headless, les paramètres sont-ils valides ? Les cibles ne
        sont PAS résolues ici (pas de document requis) — c'est le rôle du
        dry-run. Ne lève pas."""
        plan = {
            "command": command_name,
            "params": dict(params or {}),
            "targets": [list(t) if isinstance(t, (tuple, list)) else [t, ""]
                        for t in (targets or [])],
            "ok": False,
            "issues": [],
            "would_create": [],
        }
        try:
            spec = command_registry.get_spec(command_name)
        except errors.UserInputError as exc:
            plan["issues"].append(str(exc))
            return plan
        if spec.gui_only or not spec.headless_supported:
            issue = "commande GUI uniquement — non exécutable par un agent"
            if spec.headless_equivalent:
                issue += " ; équivalent headless : '%s'" % spec.headless_equivalent
            plan["issues"].append(issue)
            return plan
        try:
            validated = spec.command.validate_params(params)
        except errors.UserInputError as exc:
            plan["issues"].append(str(exc))
            return plan
        plan["params"] = validated
        plan["would_create"] = [str(n) for n in
                                spec.command.predict_created(validated, None)]
        plan["ok"] = True
        return plan

    def dry_run(self, command_name: str, params: Optional[dict] = None,
                targets: Optional[list] = None) -> RunReport:
        report = self._api.run_command(command_name, params=params,
                                       targets=targets, dry_run=True)
        self._journal.record_dry_run(report, command_name, params, targets,
                                     undo_stack=self._undo_stack())
        return report

    def execute(self, command_name: str, params: Optional[dict] = None,
                targets: Optional[list] = None) -> RunReport:
        report = self._api.run_command(command_name, params=params, targets=targets)
        self._journal.record_execution(report, command_name, params, targets,
                                       undo_stack=self._undo_stack())
        if not report.ok:
            self._journal.record_error(report.message, command_name, params, targets)
        return report

    # -- observation ---------------------------------------------------------------

    def get_errors(self, since: float = 0.0) -> List[dict]:
        return self._api.get_errors(since)

    def get_journal(self) -> List[dict]:
        return self._journal.get_events()

    def export_journal(self, path: str) -> str:
        return self._journal.export_jsonl(path)

    def end_session(self, summary: str = "") -> None:
        self._journal.end_session(summary)

    # -- interne -----------------------------------------------------------------

    def _undo_stack(self) -> list:
        doc = self._api.doc
        try:
            return list(doc.UndoNames) if doc is not None else []
        except Exception:
            return []
