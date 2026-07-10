# -*- coding: utf-8 -*-
"""Tests headless du service ai_service — boucle IA complète.

Exécuter avec freecadcmd / pytest :
    freecadcmd -c "import pytest; pytest.main(['-xvs', 'tests/test_ai_service.py'])"

Tous les tests utilisent monkeypatch / faux objets pour éviter une
dépendance forte à un vrai véhicule FreeCAD.
"""

from __future__ import annotations

import types

import pytest


# ---------------------------------------------------------------------------
# Helpers : faux véhicule et faux orchestrateur
# ---------------------------------------------------------------------------


class FakeVehicle:
    """Objet minimal imitant un DocumentObject FreeCAD avec propriétés CDC."""

    def __init__(self, name: str = "TestVehicle"):
        self.Name = name
        self.Label = name
        self.AutomotiveType = "Vehicle"
        self._props = {}

    def addProperty(self, prop_type, name, group="", doc=""):
        if name not in self._props:
            self._props[name] = 0.0 if "Length" in prop_type or "Float" in prop_type else ""
            setattr(self, name, self._props[name])

    def __getattr__(self, name):
        # Retourne 0.0 pour les propriétés non encore créées (mimique FreeCAD)
        if name.startswith("_"):
            raise AttributeError(name)
        return 0.0

    def __setattr__(self, name, value):
        if name in ("Name", "Label", "AutomotiveType", "_props"):
            super().__setattr__(name, value)
        else:
            super().__setattr__(name, value)


class FakeDocument:
    """Mimique minimale de FreeCAD.ActiveDocument."""

    def __init__(self):
        self.Name = "TestDoc"
        self.Objects = []

    def recompute(self):
        pass


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def fake_vehicle():
    return FakeVehicle()


@pytest.fixture()
def patched_service(monkeypatch, fake_vehicle):
    """Patche les dépendances de ai_service pour fonctionner sans FreeCAD GUI.

    - cdc_store.get_active_vehicle() → retourne fake_vehicle
    - cdc_store.ensure_vehicle_cdc_properties() → no-op
    - orchestrator.route_prompt() → retourne un dict réaliste
    """
    from ai import cdc_store
    from ai import orchestrator as orch_mod
    from services import ai_service

    monkeypatch.setattr(
        cdc_store, "get_active_vehicle", lambda: fake_vehicle
    )
    monkeypatch.setattr(
        cdc_store, "ensure_vehicle_cdc_properties", lambda v=None: None
    )

    def fake_route_prompt(domain_name, prompt, vehicle=None):
        return {
            "message": f"Traité: {domain_name} — {prompt[:30]}",
            "refresh_architecture": domain_name == "Architecture",
            "refresh_ergonomie": domain_name == "Ergonomie",
        }

    monkeypatch.setattr(
        ai_service._orchestrator, "route_prompt", fake_route_prompt
    )

    return ai_service


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRunAiLoop:
    """Tests de services.ai_service.run_ai_loop()."""

    def test_returns_agent_response(self, patched_service):
        from ai.protocol import AgentResponse

        resp = patched_service.run_ai_loop("Architecture", "test prompt")

        assert isinstance(resp, AgentResponse)
        # Les 7 champs normalisés sont toujours présents et typés
        assert isinstance(resp.ok, bool)
        assert isinstance(resp.message, str)
        assert isinstance(resp.data, dict)
        assert isinstance(resp.errors, list)
        assert isinstance(resp.error, str)
        assert isinstance(resp.domain, str)
        assert resp.request_id is not None

    def test_ok_response_has_message(self, patched_service):
        resp = patched_service.run_ai_loop("Architecture", "segment B")

        assert resp.ok is True
        assert "Architecture" in resp.message
        assert resp.domain == "Architecture"
        assert resp.error == ""
        assert resp.errors == []

    def test_no_vehicle_returns_error(self, monkeypatch):
        from ai import cdc_store
        from services import ai_service

        monkeypatch.setattr(cdc_store, "get_active_vehicle", lambda: None)

        resp = ai_service.run_ai_loop("Architecture", "test")

        assert resp.ok is False
        assert "hicule" in resp.error.lower()  # "véhicule" (avec ou sans accent)
        assert len(resp.errors) >= 1

    def test_empty_prompt_returns_error(self, patched_service):
        resp = patched_service.run_ai_loop("Architecture", "")

        assert resp.ok is False
        assert "prompt" in resp.error.lower() or "vide" in resp.error.lower()

    def test_empty_domain_returns_error(self, patched_service):
        resp = patched_service.run_ai_loop("", "un prompt valide")

        assert resp.ok is False
        assert "domaine" in resp.error.lower()

    def test_request_id_is_traced(self, patched_service):
        resp = patched_service.run_ai_loop("Ergonomie", "test trace")

        assert resp.request_id is not None
        assert len(resp.request_id) == 8  # UUID4 tronqué

    def test_refresh_flags_in_data(self, patched_service):
        resp = patched_service.run_ai_loop("Architecture", "L0 4500")

        assert resp.data.get("refresh_architecture") is True

        resp2 = patched_service.run_ai_loop("Ergonomie", "Hx 500 300 200")

        assert resp2.data.get("refresh_ergonomie") is True

    def test_orchestrator_exception_returns_error(self, monkeypatch, fake_vehicle):
        from ai import cdc_store
        from services import ai_service

        monkeypatch.setattr(cdc_store, "get_active_vehicle", lambda: fake_vehicle)
        monkeypatch.setattr(
            cdc_store, "ensure_vehicle_cdc_properties", lambda v=None: None
        )
        monkeypatch.setattr(
            ai_service._orchestrator,
            "route_prompt",
            lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("boom")),
        )

        resp = ai_service.run_ai_loop("Architecture", "test crash")

        assert resp.ok is False
        assert "orchestrateur" in resp.error.lower()


class TestProtocolFactories:
    """Tests des factories make_request / response_from_dict."""

    def test_make_request_generates_id(self):
        from ai.protocol import make_request

        req = make_request("Architecture", "test", "Vehicle")
        assert req.request_id is not None
        assert len(req.request_id) == 8
        assert req.agent == "orchestrator"
        assert req.payload["domain"] == "Architecture"
        assert req.payload["prompt"] == "test"

    def test_response_from_dict_none_input(self):
        from ai.protocol import response_from_dict

        resp = response_from_dict("test_agent", None, "abc123", "Archi")

        assert resp.ok is True  # Pas d'erreur explicite → ok par défaut
        assert isinstance(resp.data, dict)
        assert isinstance(resp.message, str)
        assert isinstance(resp.errors, list)
        assert resp.error == ""
        assert resp.domain == "Archi"

    def test_response_from_dict_with_error(self):
        from ai.protocol import response_from_dict

        raw = {"error": "something went wrong", "message": "échec"}
        resp = response_from_dict("agent", raw, "x1", "D")

        assert resp.ok is False
        assert resp.error == "something went wrong"
        assert "something went wrong" in resp.errors
        assert resp.message == "échec"

    def test_response_from_dict_defensive_types(self):
        from ai.protocol import response_from_dict

        # Entrée volontairement mal typée
        raw = {"ok": "yes", "message": 42, "data": "not_a_dict", "errors": "oops"}
        resp = response_from_dict("agent", raw, "z9")

        assert isinstance(resp.ok, bool)
        assert isinstance(resp.message, str)
        assert isinstance(resp.data, dict)
        assert isinstance(resp.errors, list)
        assert isinstance(resp.error, str)
