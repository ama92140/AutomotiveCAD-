# -*- coding: utf-8 -*-
"""Configuration des fournisseurs par variables d'environnement."""

from __future__ import annotations

import os

from .anthropic import AnthropicProvider
from .deepseek import DeepSeekProvider
from .protocol import ProviderConfigError

_CONFIG = {
    "anthropic": ("ANTHROPIC_API_KEY", "AUTOMOTIVE_ANTHROPIC_MODEL", "claude-sonnet-4-6"),
    "deepseek": ("DEEPSEEK_API_KEY", "AUTOMOTIVE_DEEPSEEK_MODEL", "deepseek-v4-flash"),
}


def provider_status(environ=None) -> dict:
    env = environ if environ is not None else os.environ
    return {
        name: {
            "configured": bool(str(env.get(key_name, "")).strip()),
            "key_variable": key_name,
            "model": str(env.get(model_var, default_model)).strip() or default_model,
        }
        for name, (key_name, model_var, default_model) in _CONFIG.items()
    }


def create_provider(name: str, environ=None, transport=None):
    provider_name = str(name or "").strip().lower()
    if provider_name not in _CONFIG:
        raise ProviderConfigError("Fournisseur inconnu : %s" % name)
    env = environ if environ is not None else os.environ
    key_name, model_var, default_model = _CONFIG[provider_name]
    api_key = str(env.get(key_name, "")).strip()
    if not api_key:
        raise ProviderConfigError(
            "%s absent. Configurez cette variable d'environnement puis redémarrez FreeCAD."
            % key_name)
    model = str(env.get(model_var, default_model)).strip() or default_model
    cls = AnthropicProvider if provider_name == "anthropic" else DeepSeekProvider
    return cls(api_key=api_key, model=model, transport=transport)
