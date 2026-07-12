# -*- coding: utf-8 -*-
"""Local fallback dialog for AdvancedSurface construction points."""

from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui


class TaskPanelConstructionPoint:
    def getStandardButtons(self):
        return 0

    def accept(self):
        return True

    def reject(self):
        return True


def open_dialog():
    try:
        from automotive_panel_bridge import open_automotive_panel
        path=open_automotive_panel("construction_point_panel")
        App.Console.PrintMessage("[AdvancedSurface] Panneau point Automotive chargé : %s\n"%path)
        return
    except Exception as exc:
        App.Console.PrintWarning("[AdvancedSurface] Point de construction : dépendance Automotive absente ou panneau indisponible (%s); panneau local minimal.\n"%exc)
    if hasattr(Gui, "Control") and hasattr(Gui.Control, "showDialog"):
        Gui.Control.showDialog(TaskPanelConstructionPoint())
