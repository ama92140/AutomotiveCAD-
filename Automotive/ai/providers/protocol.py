# -*- coding: utf-8 -*-
"""Contrats purs Python des fournisseurs IA."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict


class ProviderError(Exception):
    """Erreur fournisseur présentable à l'utilisateur, sans secret."""


class ProviderConfigError(ProviderError):
    """Configuration absente ou invalide."""


@dataclass(frozen=True)
class ProviderResult:
    data: Dict[str, Any]
    provider: str
    model: str
    request_id: str = ""
    usage: Dict[str, Any] = field(default_factory=dict)
