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
    App.Console.PrintWarning(
        "[AdvancedSurface] Ligne de construction : dépendance Automotive absente ou désactivée; "
        "panneau local minimal uniquement.\n"
    )
    if hasattr(Gui, "Control") and hasattr(Gui.Control, "showDialog"):
        Gui.Control.showDialog(TaskPanelConstructionLine())
