# -*- coding: utf-8 -*-
"""Adaptateur natif Claude Messages API."""

from __future__ import annotations

from .http_transport import UrllibJsonTransport
from .json_tools import parse_json_object
from .protocol import ProviderError, ProviderResult


class AnthropicProvider:
    name = "anthropic"
    endpoint = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-6",
                 transport=None, timeout: float = 45.0):
        self._api_key = api_key
        self.model = model
        self._transport = transport or UrllibJsonTransport()
        self._timeout = timeout

    def generate_json(self, system_prompt: str, user_prompt: str) -> ProviderResult:
        response = self._transport.post_json(
            self.endpoint,
            {
                "content-type": "application/json",
                "x-api-key": self._api_key,
                "anthropic-version": "2023-06-01",
            },
            {
                "model": self.model,
                "max_tokens": 1800,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            },
            timeout=self._timeout,
        )
        blocks = response.get("content")
        if not isinstance(blocks, list):
            raise ProviderError("Réponse Claude sans contenu exploitable")
        text = "".join(
            str(block.get("text", "")) for block in blocks
            if isinstance(block, dict) and block.get("type") == "text")
        return ProviderResult(
            data=parse_json_object(text), provider=self.name, model=self.model,
            request_id=str(response.get("id", "")),
            usage=response.get("usage", {}) if isinstance(response.get("usage"), dict) else {},
        )
