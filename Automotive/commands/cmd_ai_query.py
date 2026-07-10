# -*- coding: utf-8 -*-
"""Commande FreeCAD — Requête IA sur le véhicule actif.

Ouvre un QInputDialog minimal, envoie le prompt au service IA,
affiche le résultat dans la console FreeCAD.

Enregistrement dans AutomotiveCommands via :
    FreeCADGui.addCommand("Automotive_AIQuery", CmdAIQuery())
"""

from __future__ import annotations

import FreeCAD
import FreeCADGui

try:
    import Automotive
except ImportError:
    Automotive = None  # type: ignore[assignment]


class CmdAIQuery:
    """Commande FreeCAD : Requête IA…"""

    def GetResources(self):
        icon = Automotive.getIcon("menu_voiture.svg") if Automotive else ""
        return {
            "MenuText": "Requ\u00eate IA\u2026",
            "ToolTip": "Envoyer un prompt IA sur le v\u00e9hicule actif",
            "Pixmap": icon,
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        try:
            from PySide6.QtWidgets import QInputDialog  # type: ignore
        except Exception:
            from PySide2.QtWidgets import QInputDialog  # type: ignore

        # --- Domaine actif ---------------------------------------------------
        try:
            import AutomotiveCommands
            domain = AutomotiveCommands.get_active_domain()
        except Exception:
            domain = "Architecture"

        # --- Saisie utilisateur ----------------------------------------------
        text, accepted = QInputDialog.getText(
            FreeCADGui.getMainWindow(),
            f"Requ\u00eate IA — {domain}",
            "Prompt :",
        )
        if not accepted or not text or not text.strip():
            return

        # --- Appel service ---------------------------------------------------
        from services.ai_service import run_ai_loop

        response = run_ai_loop(domain, text.strip())

        # --- Affichage console -----------------------------------------------
        if response.ok:
            FreeCAD.Console.PrintMessage(
                f"[AI] {response.message}\n"
            )
        else:
            FreeCAD.Console.PrintError(
                f"[AI] Erreur : {response.error}\n"
            )
