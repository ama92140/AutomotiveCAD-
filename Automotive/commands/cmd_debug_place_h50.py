# -*- coding: utf-8 -*-
"""Commande FreeCAD — Diagnostic visuel H50 (origine + Hx).

Place le mannequin H50 deux fois :
- H50_AtOrigin : STEP brut à (0,0,0), orange.
- H50_AtHx     : STEP translaté vers le point Hx du véhicule actif, vert.

Enregistrement via :
    FreeCADGui.addCommand("Automotive_DebugPlaceH50", CmdDebugPlaceH50())
"""

from __future__ import annotations

import FreeCAD
import FreeCADGui

try:
    import Automotive
except ImportError:
    Automotive = None  # type: ignore[assignment]


class CmdDebugPlaceH50:
    """Commande FreeCAD : Diagnostic placement H50."""

    def GetResources(self):
        icon = Automotive.getIcon("menu_voiture.svg") if Automotive else ""
        return {
            "MenuText": "Debug H50 (origine + Hx)",
            "ToolTip": (
                "Diagnostic visuel : affiche le mannequin H50 "
                "\u00e0 l\u2019origine (0,0,0) et au point Hx du v\u00e9hicule actif"
            ),
            "Pixmap": icon,
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from services.ergo_service import debug_place_h50

        result = debug_place_h50()

        if result["ok"]:
            parts = []
            if result.get("h50_origin"):
                parts.append(result["h50_origin"])
            if result.get("h50_hx"):
                parts.append(result["h50_hx"])
            hx = result.get("hx")
            hx_str = (
                f"Hx=({hx[0]:.0f}, {hx[1]:.0f}, {hx[2]:.0f})"
                if hx else "Hx=?"
            )
            FreeCAD.Console.PrintMessage(
                f"[DebugH50] Termin\u00e9 : {', '.join(parts)} \u2014 {hx_str}\n"
            )
            FreeCADGui.SendMsgToActiveView("ViewFit")
        else:
            for err in result.get("errors", []):
                FreeCAD.Console.PrintError(f"[DebugH50] {err}\n")
