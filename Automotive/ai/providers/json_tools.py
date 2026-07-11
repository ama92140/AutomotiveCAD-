# -*- coding: utf-8 -*-
"""Décodage défensif des sorties JSON des modèles."""

from __future__ import annotations

import json
import re

from .protocol import ProviderError

_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.I | re.S)


def parse_json_object(text: str) -> dict:
    raw = str(text or "").strip()
    match = _FENCE.match(raw)
    if match:
        raw = match.group(1).strip()
    if not raw:
        raise ProviderError("Le fournisseur a renvoyé un contenu vide")
    try:
        value = json.loads(raw)
    except Exception as exc:
        raise ProviderError("Plan IA non JSON : %s" % exc)
    if not isinstance(value, dict):
        raise ProviderError("Le plan IA doit être un objet JSON")
    return value
