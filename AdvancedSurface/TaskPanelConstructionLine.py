# -*- coding: utf-8 -*-
"""Local fallback dialog for AdvancedSurface construction lines."""

from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui


class TaskPanelConstructionLine:
    def getStandardButtons(self):
        return 0

    def accept(self):
        return True

    def reject(self):
        return True


def open_dialog():
    try:
        from automotive_panel_bridge import open_automotive_panel
        path=open_automotive_panel("construction_line_panel")
        App.Console.PrintMessage("[AdvancedSurface] Panneau ligne Automotive chargé : %s\n"%path)
        return
    except Exception as exc:
        App.Console.PrintWarning("[AdvancedSurface] Ligne de construction : dépendance Automotive absente ou panneau indisponible (%s); panneau local minimal.\n"%exc)
    if hasattr(Gui, "Control") and hasattr(Gui.Control, "showDialog"):
        Gui.Control.showDialog(TaskPanelConstructionLine())
