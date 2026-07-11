# -*- coding: utf-8 -*-
"""Contrat JSON du runtime sécurisé des agents pilotes.

Ce module est volontairement pur Python : aucun import FreeCAD, OCCT ou GUI.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List


class PlanStatus(str, Enum):
    PLANNED = "PLANNED"
    DRY_RUN_FAILED = "DRY_RUN_FAILED"
    CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    CONFIRMED = "CONFIRMED"
    EXECUTED = "EXECUTED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True)
class PlannedAction:
    command: str
    params: Dict[str, Any] = field(default_factory=dict)
    targets: List[Any] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ExecutionPlan:
    agent: str
    prompt: str
    actions: List[PlannedAction]
    summary: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    plan_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: float = field(default_factory=time.time)
    status: PlanStatus = PlanStatus.PLANNED
    dry_runs: List[dict] = field(default_factory=list)
    executions: List[dict] = field(default_factory=list)
    error: str = ""

    def action_digest(self) -> str:
        payload = [action.to_dict() for action in self.actions]
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict:
        return {
            "plan_id": self.plan_id,
            "agent": self.agent,
            "prompt": self.prompt,
            "summary": self.summary,
            "metadata": dict(self.metadata),
            "status": self.status.value,
            "created_at": self.created_at,
            "digest": self.action_digest(),
            "actions": [action.to_dict() for action in self.actions],
            "dry_runs": list(self.dry_runs),
            "executions": list(self.executions),
            "error": self.error,
        }


def report_to_dict(report) -> dict:
    """Convertit un RunReport (ou un faux rapport de test) en JSON sûr."""
    keys = (
        "ok", "command", "message", "created_objects", "modified_objects",
        "errors", "warnings", "dry_run", "would_create", "would_modify",
    )
    out = {}
    for key in keys:
        value = getattr(report, key, None)
        if value is not None:
            out[key] = value
    return out
