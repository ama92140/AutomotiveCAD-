# -*- coding: utf-8 -*-
"""Commande FreeCAD : comparer deux sections véhicule/concurrent."""
import os
import sys
import traceback

import FreeCAD
import FreeCADGui

_MOD_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ICON = os.path.join(_MOD_DIR, "ui", "resources", "icons", "menu_voiture.svg")


def _icon():
    if os.path.isfile(_ICON):
        return _ICON
    return ":/icons/Part_3D_object.svg"


class CmdCompareSections:
    """Ouvre le panneau de comparaison de sections."""

    def GetResources(self):
        return {
            "Pixmap": _icon(),
            "MenuText": "Comparer sections…",
            "ToolTip": (
                "Comparer deux sections Automotive :\n"
                "  • choisir deux objets source\n"
                "  • choisir un axe X/Y/Z et une position\n"
                "  • extraire les coupes\n"
                "  • afficher les métriques et générer un rapport HTML"
            ),
            "Accel": "C, S",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        try:
            if _MOD_DIR not in sys.path:
                sys.path.insert(0, _MOD_DIR)
            from ui.panels.section_compare_panel import open_dialog
            open_dialog()
        except Exception:
            FreeCAD.Console.PrintError(
                "[Automotive] CmdCompareSections.Activated:\n"
                + traceback.format_exc() + "\n"
            )
