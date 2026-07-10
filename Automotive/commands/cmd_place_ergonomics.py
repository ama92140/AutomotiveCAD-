# -*- coding: utf-8 -*-
"""Commande FreeCAD — Placer mannequin H50 + tête H95.

Lit les propriétés ergonomiques (Hx) du véhicule actif, charge les STEP
depuis ergo_data/ et place les objets H50_Body + H95_HeadRef dans le
document.

Enregistrement dans AutomotiveCommands via :
    FreeCADGui.addCommand("Automotive_PlaceErgonomics", CmdPlaceErgonomics())
"""

from __future__ import annotations

import FreeCAD
import FreeCADGui

try:
    import Automotive
except ImportError:
    Automotive = None  # type: ignore[assignment]


class CmdPlaceErgonomics:
    """Commande FreeCAD : Placer mannequin ergo."""

    def GetResources(self):
        icon = Automotive.getIcon("menu_voiture.svg") if Automotive else ""
        return {
            "MenuText": "Placer mannequin ergo",
            "ToolTip": (
                "Place le mannequin H50 et la t\u00eate H95 "
                "sur le point Hx du v\u00e9hicule actif"
            ),
            "Pixmap": icon,
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from services.ergo_service import place_all

        result = place_all()

        if result["ok"]:
            parts = []
            if result.get("hx_point"):
                parts.append(result["hx_point"])
            if result["h50"]:
                parts.append(result["h50"])
            if result["h95"]:
                parts.append(result["h95"])
            hx = result.get("hx")
            hx_str = (
                f"Hx=({hx[0]:.0f}, {hx[1]:.0f}, {hx[2]:.0f})"
                if hx else "Hx=?"
            )
            FreeCAD.Console.PrintMessage(
                f"[Ergo] Placement termin\u00e9 : {', '.join(parts)} — {hx_str}\n"
            )
            FreeCADGui.SendMsgToActiveView("ViewFit")
        else:
            for err in result.get("errors", []):
                FreeCAD.Console.PrintError(f"[Ergo] {err}\n")

        if result.get("errors") and result["ok"]:
            FreeCAD.Console.PrintWarning(
                "[Ergo] Placement partiel — voir erreurs ci-dessus.\n"
            )
