# -*- coding: utf-8 -*-
"""Planificateur diagnostic, sans accès à FreeCAD ni à AgentBridge."""

from __future__ import annotations

import unicodedata

from ai.runtime_protocol import PlannedAction


def _normalise(text: str) -> str:
    value = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in value if not unicodedata.combining(c)).lower()


class DiagnosticPilotAgent:
    name = "diagnostic"
    allowed_tools = frozenset({
        "AUTO_AuditErgoData",
        "AUTO_CompareErgonomicReferences",
        "AUTO_ComputeDriverHeelPoint",
        "AUTO_DescribeErgoReferenceGeometry",
        "AUTO_EvaluateHPointComfort",
        "AUTO_BuildErgonomicsReport",
        "AUTO_DescribeErgonomics",
        "AUTO_ValidateErgonomics",
        "AUTO_ListMannequins",
    })

    def propose(self, prompt: str):
        text = _normalise(prompt)
        if any(word in text for word in ("ressource", "catalogue", "mannequin disponible")):
            command, reason = "AUTO_AuditErgoData", "Inventorier les données ergonomiques locales."
        elif "talon" in text:
            command, reason = "AUTO_ComputeDriverHeelPoint", "Calculer le point talon en signalant son caractère heuristique."
        elif "confort" in text or "point h" in text:
            command, reason = "AUTO_EvaluateHPointComfort", "Évaluer géométriquement le point H."
        elif "reference" in text or "geometr" in text:
            command, reason = "AUTO_DescribeErgoReferenceGeometry", "Décrire les références réellement disponibles."
        elif "rapport" in text or "bilan" in text:
            command, reason = "AUTO_BuildErgonomicsReport", "Construire le bilan ergonomique traçable."
        elif any(word in text for word in ("valid", "verif", "diagnostic", "controle")):
            command, reason = "AUTO_ValidateErgonomics", "Contrôler les données disponibles sans conclure à une conformité."
        else:
            command, reason = "AUTO_DescribeErgonomics", "Décrire l'état ergonomique courant."
        return [PlannedAction(command=command, reason=reason)]
