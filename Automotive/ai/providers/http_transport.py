# -*- coding: utf-8 -*-
"""Transport JSON minimal basé sur urllib, injectable dans les tests."""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request

from .protocol import ProviderError


class UrllibJsonTransport:
    def post_json(self, url: str, headers: dict, payload: dict,
                  timeout: float = 45.0) -> dict:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url, data=body, headers=dict(headers), method="POST")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = _safe_http_detail(exc)
            raise ProviderError("API HTTP %s : %s" % (exc.code, detail))
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            reason = getattr(exc, "reason", exc)
            raise ProviderError("Connexion au fournisseur impossible : %s" % reason)
        except Exception as exc:
            raise ProviderError("Transport fournisseur en échec : %s" % type(exc).__name__)
        try:
            value = json.loads(raw)
        except Exception:
            raise ProviderError("Le fournisseur a renvoyé une réponse non JSON")
        if not isinstance(value, dict):
            raise ProviderError("Réponse fournisseur JSON invalide")
        return value


def _safe_http_detail(exc) -> str:
    """Extrait un message court ; aucun header/objet request (donc aucune clé)."""
    try:
        raw = exc.read(4096).decode("utf-8", errors="replace")
        value = json.loads(raw)
        if isinstance(value, dict):
            error = value.get("error", value)
            if isinstance(error, dict):
                return str(error.get("message") or error.get("type") or "requête refusée")[:500]
            return str(error)[:500]
    except Exception:
        pass
    return str(getattr(exc, "reason", "requête refusée"))[:500]
