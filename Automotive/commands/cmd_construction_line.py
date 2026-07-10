# -*- coding: utf-8 -*-
"""Commande FreeCAD : Ligne de construction CATIA-like."""
import os
import sys
import FreeCAD
import FreeCADGui

_MOD_DIR  = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ICON     = os.path.join(_MOD_DIR, "ui", "resources", "icons", "construction_line.svg")
_ICON_FB  = os.path.join(_MOD_DIR, "ui", "resources", "icons", "menu_voiture.svg")


def _icon():
    if os.path.isfile(_ICON):
        return _ICON
    if os.path.isfile(_ICON_FB):
        return _ICON_FB
    return ":/icons/Part_3D_object.svg"


class CmdConstructionLine:
    """Crée une ligne de construction (6 modes CATIA-like)."""

    def GetResources(self):
        return {
            "Pixmap":   _icon(),
            "MenuText": "Ligne de construction",
            "ToolTip":  (
                "Ligne de construction CATIA-like :\n"
                "  • Par 2 points\n"
                "  • Point et direction\n"
                "  • Normale à une surface\n"
                "  • Normale à un plan\n"
                "  • Extrémum d'une courbe\n"
                "  • Extrémum d'une surface"
            ),
            "Accel": "C, L",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        try:
            if _MOD_DIR not in sys.path:
                sys.path.insert(0, _MOD_DIR)
            from ui.panels.construction_line_panel import open_dialog
            open_dialog()
        except Exception:
            import traceback
            FreeCAD.Console.PrintError(
                "[Automotive] CmdConstructionLine.Activated:\n"
                + traceback.format_exc() + "\n"
            )
