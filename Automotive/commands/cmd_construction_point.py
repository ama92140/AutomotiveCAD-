# -*- coding: utf-8 -*-
"""Commande FreeCAD : Point de construction CATIA-like."""
import os
import sys
import FreeCAD
import FreeCADGui

# Chemin calculé une seule fois au chargement du module — indépendant d'Automotive
_MOD_DIR  = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ICON     = os.path.join(_MOD_DIR, "ui", "resources", "icons", "construction_point.svg")
_ICON_FB  = os.path.join(_MOD_DIR, "ui", "resources", "icons", "menu_voiture.svg")


def _icon():
    if os.path.isfile(_ICON):
        return _ICON
    if os.path.isfile(_ICON_FB):
        return _ICON_FB
    return ":/icons/Part_3D_object.svg"


class CmdConstructionPoint:
    """Crée un point de construction (Coordonnées / Sur courbe / Sur surface / Entre 2 points)."""

    def GetResources(self):
        return {
            "Pixmap":   _icon(),
            "MenuText": "Point de construction",
            "ToolTip":  (
                "Point de construction CATIA-like :\n"
                "  • Coordonnées\n"
                "  • Sur courbe\n"
                "  • Sur surface\n"
                "  • Entre 2 points"
            ),
            "Accel": "C, P",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        try:
            if _MOD_DIR not in sys.path:
                sys.path.insert(0, _MOD_DIR)
            from ui.panels.construction_point_panel import open_dialog
            open_dialog()
        except Exception:
            import traceback
            FreeCAD.Console.PrintError(
                "[Automotive] CmdConstructionPoint.Activated:\n"
                + traceback.format_exc() + "\n"
            )
