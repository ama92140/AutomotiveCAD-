# -*- coding: utf-8 -*-
"""AgentJournal : journal d'actions des agents (mémoire + export JSONL).

Chaque dry-run, exécution ou erreur d'un agent est enregistré avec son
contexte complet (commande, params, cibles, résultat, pile d'undo).
Objectifs : traçabilité (qui a fait quoi), rejouabilité, audit humain.

Pas de réseau, pas de base de données — mémoire process + export fichier.
Aucun import FreeCADGui.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import List, Optional


def _jsonable_targets(targets) -> list:
    """Cibles sous forme sérialisable [(nom, sub), …] quel que soit l'input."""
    out = []
    for target in targets or []:
        if isinstance(target, (tuple, list)):
            name = target[0]
            sub = (target[1] if len(target) > 1 else "") or ""
        else:
            name, sub = target, ""
        name = getattr(name, "Name", name)  # DocumentObject toléré
        out.append([str(name), str(sub)])
    return out


class AgentJournal:
    """Journal en mémoire, événements JSON-safe dès l'enregistrement."""

    def __init__(self) -> None:
        self._events: List[dict] = []
        self._session_id: str = ""
        self._agent_name: str = ""

    # -- sessions ---------------------------------------------------------------

    def start_session(self, agent_name: str, metadata: Optional[dict] = None) -> str:
        self._session_id = uuid.uuid4().hex[:12]
        self._agent_name = str(agent_name)
        self._append("session_start", metadata=dict(metadata or {}))
        return self._session_id

    def end_session(self, summary: str = "") -> None:
        self._append("session_end", message=summary)
        self._session_id = ""

    # -- enregistrements ----------------------------------------------------------

    def record_dry_run(self, report, command: str, params: Optional[dict] = None,
                       targets: Optional[list] = None,
                       undo_stack: Optional[list] = None) -> dict:
        return self._record_report("dry_run", report, command, params, targets,
                                   undo_stack, dry_run=True)

    def record_execution(self, report, command: str, params: Optional[dict] = None,
                         targets: Optional[list] = None,
                         undo_stack: Optional[list] = None) -> dict:
        return self._record_report("execution", report, command, params, targets,
                                   undo_stack, dry_run=False)

    def record_error(self, message: str, command: str = "",
                     params: Optional[dict] = None,
                     targets: Optional[list] = None) -> dict:
        return self._append(
            "error", command=command, params=dict(params or {}),
            targets=_jsonable_targets(targets), ok=False, message=str(message),
        )

    # -- consultation / export ------------------------------------------------------

    def get_events(self) -> List[dict]:
        return [dict(e) for e in self._events]

    def export_jsonl(self, path: str) -> str:
        """Écrit un événement JSON par ligne (UTF-8). Retourne le chemin."""
        with open(path, "w", encoding="utf-8") as handle:
            for event in self._events:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        return path

    # -- interne ---------------------------------------------------------------------

    def _record_report(self, kind: str, report, command, params, targets,
                       undo_stack, dry_run: bool) -> dict:
        return self._append(
            kind,
            command=command,
            params=dict(params or {}),
            targets=_jsonable_targets(targets),
            dry_run=dry_run,
            ok=bool(getattr(report, "ok", False)),
            message=str(getattr(report, "message", "")),
            created_objects=list(getattr(report, "created_objects", [])),
            modified_objects=list(getattr(report, "modified_objects", [])),
            would_create=list(getattr(report, "would_create", [])),
            errors=list(getattr(report, "errors", [])),
            warnings=list(getattr(report, "warnings", [])),
            undo_stack=list(undo_stack or []),
        )

    def _append(self, kind: str, **payload) -> dict:
        event = {
            "ts": time.time(),
            "session": self._session_id,
            "agent": self._agent_name,
            "kind": kind,
        }
        event.update(payload)
        self._events.append(event)
        return event
