# -*- coding: utf-8 -*-
"""Service de boucle IA Automotive.

Point d'entrée unique pour exécuter un prompt IA sur un véhicule.
Sans Qt, sans FreeCADGui — testable en headless.

Usage typique::

    from services.ai_service import run_ai_loop
    response = run_ai_loop("Architecture", "véhicule segment B")
    print(response.ok, response.message)
"""

from __future__ import annotations

import traceback

import FreeCAD

from ai import cdc_store
from ai import orchestrator as _orchestrator_module
from ai.protocol import AgentResponse, make_request, response_from_dict


# --- Singleton orchestrateur ------------------------------------------------

_orchestrator = _orchestrator_module.OrchestratorAgent()


# --- API publique -----------------------------------------------------------


def run_ai_loop(
    domain: str,
    prompt: str,
    vehicle=None,
) -> AgentResponse:
    """Exécute la boucle IA complète sur un véhicule.

    1. Valide les entrées (domain, prompt non vides).
    2. Résout le véhicule (paramètre ou véhicule actif).
       **Ne crée jamais de véhicule implicitement.**
    3. S'assure que les propriétés CDC existent.
    4. Construit un ``AgentRequest`` structuré.
    5. Appelle l'orchestrateur.
    6. Normalise la réponse en ``AgentResponse``.
    7. Trace dans la console FreeCAD.

    Parameters
    ----------
    domain : str
        Domaine métier (``"Architecture"``, ``"Ergonomie"``, …).
    prompt : str
        Texte libre de l'utilisateur.
    vehicle : FreeCAD DocumentObject or None
        Véhicule cible.  Si ``None``, on cherche le véhicule actif via
        ``cdc_store.get_active_vehicle()``.  Si aucun véhicule n'est
        trouvé, la fonction retourne une erreur — elle ne crée **jamais**
        de véhicule.

    Returns
    -------
    AgentResponse
        Toujours renvoyé, jamais ``None``.  Vérifier ``response.ok``.
    """
    # --- Validation entrées --------------------------------------------------
    domain = (domain or "").strip()
    prompt = (prompt or "").strip()

    if not domain:
        return _error_response("Le domaine est requis.", domain=domain)

    if not prompt:
        return _error_response("Le prompt est vide.", domain=domain)

    # --- Résolution véhicule -------------------------------------------------
    if vehicle is None:
        vehicle = cdc_store.get_active_vehicle()
    if vehicle is None:
        return _error_response(
            "Aucun véhicule actif. Créez d'abord un véhicule.",
            domain=domain,
        )

    # --- Préparation CDC -----------------------------------------------------
    try:
        cdc_store.ensure_vehicle_cdc_properties(vehicle)
    except Exception as exc:
        return _error_response(
            f"Échec préparation CDC : {exc}",
            domain=domain,
        )

    # --- Construction requête ------------------------------------------------
    vehicle_name = getattr(vehicle, "Name", str(vehicle))
    req = make_request(domain, prompt, vehicle_name)

    # --- Appel orchestrateur -------------------------------------------------
    try:
        raw = _orchestrator.route_prompt(domain, prompt, vehicle)
    except Exception:
        tb = traceback.format_exc()
        FreeCAD.Console.PrintError(f"[AI] {req.request_id} EXCEPTION\n{tb}\n")
        return _error_response(
            f"Erreur orchestrateur : voir console.",
            request_id=req.request_id,
            domain=domain,
        )

    # --- Normalisation réponse -----------------------------------------------
    resp = response_from_dict(
        agent="orchestrator",
        raw=raw,
        request_id=req.request_id,
        domain=domain,
    )

    # --- Trace console -------------------------------------------------------
    status = "OK" if resp.ok else "ERREUR"
    summary = resp.message[:80] if resp.message else "(pas de message)"
    FreeCAD.Console.PrintMessage(
        f"[AI] {req.request_id} {domain} → {status} — {summary}\n"
    )

    return resp


# --- Helpers internes --------------------------------------------------------


def _error_response(
    message: str,
    request_id: str | None = None,
    domain: str = "",
) -> AgentResponse:
    """Construit un ``AgentResponse(ok=False)`` normalisé."""
    return AgentResponse(
        agent="ai_service",
        ok=False,
        data={},
        error=message,
        request_id=request_id,
        domain=domain,
        message=message,
        errors=[message],
    )
