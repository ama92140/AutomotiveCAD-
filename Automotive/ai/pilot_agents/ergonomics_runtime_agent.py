# -*- coding: utf-8 -*-
"""Planificateur ergonomie conservateur, sans accès à FreeCAD/OCCT."""

from __future__ import annotations

import re
import unicodedata

from ai.runtime_protocol import PlannedAction


def _normalise(text: str) -> str:
    value = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in value if not unicodedata.combining(c)).lower()


class ErgonomicsPilotAgent:
    name = "ergonomics"
    allowed_tools = frozenset({
        "AUTO_AuditErgoData", "AUTO_ListMannequins",
        "AUTO_CreateDriverErgonomics", "AUTO_CompareErgonomicReferences",
        "AUTO_SyncDriverHPoint", "AUTO_ComputeDriverHeelPoint",
        "AUTO_SyncDriverHeelPoint", "AUTO_DescribeErgoReferenceGeometry",
        "AUTO_EvaluateHPointComfort",
        "AUTO_PlaceMannequin", "AUTO_CreateErgoReferencePoint",
        "AUTO_PlaceH95HeadEnvelope", "AUTO_CreateVisionLine",
        "AUTO_BuildErgonomicsReport", "AUTO_ExportErgonomicsReport",
        "AUTO_DescribeErgonomics", "AUTO_ValidateErgonomics",
    })

    _RESOURCE = re.compile(r"\b(F05|H50|H95)/([A-Za-z0-9_.-]+)\b", re.I)
    _EYE = re.compile(r"\b(F05|H50|H95)\b.*?\bRG\s*([12])\b", re.I)
    _ANGLE = re.compile(r"(?:angle|vision)[^+\-0-9]*([+\-]?\d+(?:[.,]\d+)?)\s*(?:deg|°)?", re.I)
    _TARGET = re.compile(r"\b(ErgoEye_(?:F05|H50|H95)_RG[12])\b", re.I)

    def propose(self, prompt: str):
        raw = str(prompt or "").strip()
        text = _normalise(raw)
        if not raw:
            raise ValueError("Instruction ergonomique vide")

        if "mannequin" in text and any(v in text for v in ("place", "placer", "pose", "ajoute")):
            match = self._RESOURCE.search(raw)
            if not match:
                raise ValueError(
                    "Précisez l'identifiant réel du mannequin, par exemple "
                    "H50/Mannequin_50_pct. Utilisez d'abord « liste mannequins » si nécessaire."
                )
            actions = [PlannedAction(
                command="AUTO_PlaceMannequin",
                params={"resource_id": "%s/%s" % (match.group(1).upper(), match.group(2)),
                        "use_hpoint": True},
                reason="Placer la ressource explicitement demandée sur le DriverHPoint.",
            )]
            if any(v in text for v in ("verif", "valid", "controle", "angle")):
                actions.append(PlannedAction(
                    command="AUTO_ValidateErgonomics",
                    reason=("Contrôler les données disponibles après placement ; "
                            "aucune conformité angulaire ou normative n'est affirmée."),
                ))
            return actions

        if "liste" in text and "mannequin" in text:
            return [PlannedAction("AUTO_ListMannequins", reason="Lister les ressources réellement plaçables.")]

        if "talon" in text and any(v in text for v in ("calcule", "calculer", "evalue")):
            return [PlannedAction(
                "AUTO_ComputeDriverHeelPoint",
                reason="Calculer le point talon et conserver le marquage HEURISTIQUE.")]

        if "talon" in text and any(v in text for v in ("synchronise", "synchroniser")):
            if "heuristique" not in text:
                raise ValueError(
                    "Le point talon calculé est heuristique. Ajoutez explicitement « heuristique » "
                    "pour autoriser sa synchronisation.")
            return [PlannedAction(
                "AUTO_SyncDriverHeelPoint",
                reason="Synchroniser le point talon heuristique avec accord explicite.")]

        if "point h" in text and any(v in text for v in ("synchronise", "synchroniser")):
            return [PlannedAction(
                "AUTO_SyncDriverHPoint", {"direction": "auto"},
                reason="Synchroniser le point H selon la priorité documentée du véhicule.")]

        if "ergonomie conducteur" in text and any(v in text for v in ("cree", "ajoute")):
            return [PlannedAction(
                "AUTO_CreateDriverErgonomics",
                reason="Créer le nœud ergonomique conducteur avec les valeurs enregistrées.")]

        if any(v in text for v in ("point oeil", "point d'oeil", "oeil")) and "cree" in text:
            match = self._EYE.search(raw)
            if not match:
                raise ValueError("Précisez le profil F05/H50/H95 et le repère RG1/RG2.")
            return [PlannedAction(
                "AUTO_CreateErgoReferencePoint",
                {"profile": match.group(1).upper(), "rg": int(match.group(2)), "kind": "Oeil"},
                reason="Créer le point œil depuis l'offset ergonomique local demandé.",
            )]

        if "ligne" in text and "vision" in text:
            angle, target = self._ANGLE.search(raw), self._TARGET.search(raw)
            if not angle or not target:
                raise ValueError("Précisez un angle utilisateur et une cible ErgoEye_<profil>_RG<1|2>.")
            return [PlannedAction(
                "AUTO_CreateVisionLine",
                {"angle_down_deg": float(angle.group(1).replace(",", ".")), "length_mm": 5000.0},
                [target.group(1)],
                "Créer une ligne avec l'angle explicitement fourni (aucune valeur normative).",
            )]

        if "enveloppe" in text and "tete" in text:
            return [PlannedAction("AUTO_PlaceH95HeadEnvelope", reason="Placer le filaire tête H95 local.")]
        if "compare" in text and "reference" in text:
            return [PlannedAction("AUTO_CompareErgonomicReferences", reason="Comparer les références ergonomiques présentes.")]
        if "confort" in text:
            return [PlannedAction("AUTO_EvaluateHPointComfort", reason="Évaluer la relation de confort sans conclure à une conformité.")]
        if "reference" in text or "geometr" in text:
            return [PlannedAction("AUTO_DescribeErgoReferenceGeometry", reason="Décrire les géométries ergonomiques locales.")]
        if "export" in text and "rapport" in text:
            raise ValueError("L'export exige un dossier explicite ; utilisez la commande d'export structurée.")
        if "rapport" in text or "bilan" in text:
            return [PlannedAction("AUTO_BuildErgonomicsReport", reason="Construire le bilan traçable en lecture seule.")]
        if any(v in text for v in ("valid", "verif", "controle")):
            return [PlannedAction("AUTO_ValidateErgonomics", reason="Vérifier les données disponibles.")]
        if "audit" in text or "ressource" in text:
            return [PlannedAction("AUTO_AuditErgoData", reason="Auditer les ressources ergonomiques locales.")]
        return [PlannedAction("AUTO_DescribeErgonomics", reason="Décrire l'état ergonomique courant.")]
