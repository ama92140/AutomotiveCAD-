# -*- coding: utf-8 -*-
"""Commande FreeCAD : Balayage avancé (Advanced Sweep)."""
from __future__ import annotations

import FreeCAD
import FreeCADGui


class CmdAdvSweep:
    """Ouvre le panneau de balayage avancé type CATIA GSD."""

    def GetResources(self):
        import Automotive
        return {
            "Pixmap":   Automotive.getIcon("menu_voiture.svg"),
            "MenuText": "Balayage avancé…",
            "ToolTip":  (
                "Crée une surface de balayage avancée\n"
                "Profil explicite / Segment / Cercle\n"
                "avec guides, surfaces de référence, tangence, dépouille…"
            ),
            "Accel": "S, W",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        try:
            from ui.panels.adv_sweep_panel import open_dialog
            open_dialog()
        except Exception:
            import traceback
            FreeCAD.Console.PrintError(
                "[AdvSweep] Erreur ouverture panneau:\n"
                + traceback.format_exc() + "\n"
            )
