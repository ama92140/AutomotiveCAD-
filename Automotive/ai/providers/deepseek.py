# -*- coding: utf-8 -*-
"""Adaptateur DeepSeek Chat Completions avec JSON Output."""

from __future__ import annotations

from .http_transport import UrllibJsonTransport
from .json_tools import parse_json_object
from .protocol import ProviderError, ProviderResult


class DeepSeekProvider:
    name = "deepseek"
    endpoint = "https://api.deepseek.com/chat/completions"

    def __init__(self, api_key: str, model: str = "deepseek-v4-flash",
                 transport=None, timeout: float = 45.0):
        self._api_key = api_key
        self.model = model
        self._transport = transport or UrllibJsonTransport()
        self._timeout = timeout

    def generate_json(self, system_prompt: str, user_prompt: str) -> ProviderResult:
        response = self._transport.post_json(
            self.endpoint,
            {"content-type": "application/json",
             "authorization": "Bearer %s" % self._api_key},
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "response_format": {"type": "json_object"},
                "thinking": {"type": "disabled"},
                "max_tokens": 1800,
                "stream": False,
            },
            timeout=self._timeout,
        )
        choices = response.get("choices")
        try:
            text = choices[0]["message"]["content"]
        except Exception:
            raise ProviderError("Réponse DeepSeek sans contenu exploitable")
        return ProviderResult(
            data=parse_json_object(text), provider=self.name, model=self.model,
            request_id=str(response.get("id", "")),
            usage=response.get("usage", {}) if isinstance(response.get("usage"), dict) else {},
        )
