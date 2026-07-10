# -*- coding: utf-8 -*-
"""Protocole JSON échangé entre l'orchestrateur et les agents IA.

Définit les schémas de messages : Request, Response, Error, et les
constantes / enums partagés entre agents.

Fournit aussi deux factories :
- ``make_request``  : construit un ``AgentRequest`` normalisé.
- ``response_from_dict`` : convertit un dict brut (retour orchestrateur)
  en ``AgentResponse`` défensif (tous les champs toujours typés).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


# --- Identifiants d'agents -------------------------------------------------

ARCHITECTURE_AGENT_NAME = "architecture"
ERGONOMICS_AGENT_NAME = "ergonomics"
DESIGN_AGENT_NAME = "design"
SIMULATION_AGENT_NAME = "simulation"
BIW_AGENT_NAME = "biw"
OPENINGS_AGENT_NAME = "openings"


# --- Actions par agent -----------------------------------------------------


class ErgoAction(str, Enum):
    """Actions supportées par l'ErgonomicsAgent."""

    LOAD_DEFAULTS = "load_defaults"
    GENERATE_CDC = "generate_cdc"
    COMPUTE_DERIVED = "compute_derived"
    VALIDATE = "validate"
    PLACE_MANNEQUIN = "place_mannequin"


# --- Messages --------------------------------------------------------------


@dataclass
class AgentRequest:
    """Requête envoyée à un agent."""

    agent: str
    action: str
    payload: Dict[str, Any] = field(default_factory=dict)
    request_id: Optional[str] = None


@dataclass
class AgentResponse:
    """Réponse retournée par un agent.

    Tous les champs sont **toujours présents et typés** grâce à
    ``response_from_dict`` qui normalise défensivement.
    """

    agent: str
    ok: bool
    data: Dict[str, Any] = field(default_factory=dict)
    error: str = ""
    request_id: Optional[str] = None
    domain: str = ""
    message: str = ""
    errors: List[str] = field(default_factory=list)


# --- Validation -------------------------------------------------------------


def validate_request(req: AgentRequest) -> None:
    """Valide une requête. Lève ``ValueError`` si invalide."""
    if not req.agent or not isinstance(req.agent, str):
        raise ValueError("AgentRequest.agent must be a non-empty string")
    if not req.action or not isinstance(req.action, str):
        raise ValueError("AgentRequest.action must be a non-empty string")
    if not isinstance(req.payload, dict):
        raise ValueError("AgentRequest.payload must be a dict")


# --- Factories --------------------------------------------------------------


def make_request(
    domain: str,
    prompt: str,
    vehicle_name: str | None = None,
) -> AgentRequest:
    """Construit un ``AgentRequest`` normalisé avec un *request_id* unique."""
    return AgentRequest(
        agent="orchestrator",
        action="route_prompt",
        payload={
            "domain": str(domain) if domain else "",
            "prompt": str(prompt) if prompt else "",
            "vehicle_name": str(vehicle_name) if vehicle_name else "",
        },
        request_id=uuid.uuid4().hex[:8],
    )


def response_from_dict(
    agent: str,
    raw: dict | None,
    request_id: str | None = None,
    domain: str = "",
) -> AgentResponse:
    """Convertit un dict brut (retour orchestrateur) en ``AgentResponse``.

    Défensif : chaque champ est **toujours** du bon type, même si *raw*
    est ``None``, incomplet ou mal typé.

    Normalisation systématique :
    - ``ok``      → ``bool``  (défaut ``True`` si pas d'erreur)
    - ``message`` → ``str``
    - ``data``    → ``dict``
    - ``errors``  → ``list[str]``
    - ``error``   → première erreur ou ``""``
    - ``domain``  → ``str``
    - ``request_id`` → ``str | None``
    """
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raw = {"message": str(raw)}

    # --- ok ---
    ok_raw = raw.get("ok")
    if isinstance(ok_raw, bool):
        ok = ok_raw
    else:
        # Pas de clé "ok" → on déduit : ok sauf si erreur explicite
        ok = not bool(raw.get("error") or raw.get("errors"))

    # --- message ---
    message_raw = raw.get("message")
    message = str(message_raw) if message_raw is not None else ""

    # --- data ---
    data_raw = raw.get("data")
    if isinstance(data_raw, dict):
        data = data_raw
    else:
        # Le dict brut entier sert de data (cas orchestrateur actuel)
        data = {k: v for k, v in raw.items()}

    # --- errors ---
    errors_raw = raw.get("errors")
    if isinstance(errors_raw, list):
        errors = [str(e) for e in errors_raw]
    else:
        errors = []
    error_raw = raw.get("error")
    if error_raw and str(error_raw) not in errors:
        errors.insert(0, str(error_raw))

    # --- error (singulier) = première erreur ou "" ---
    error = errors[0] if errors else ""

    # --- domain ---
    domain_val = raw.get("domain", domain)
    domain_str = str(domain_val) if domain_val else ""

    return AgentResponse(
        agent=str(agent) if agent else "unknown",
        ok=ok,
        data=data,
        error=error,
        request_id=str(request_id) if request_id else None,
        domain=domain_str,
        message=message,
        errors=errors,
    )
