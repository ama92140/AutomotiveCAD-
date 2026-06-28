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
    App.Console.PrintWarning(
        "[AdvancedSurface] Point de construction : dépendance Automotive absente ou désactivée; "
        "panneau local minimal uniquement.\n"
    )
    if hasattr(Gui, "Control") and hasattr(Gui.Control, "showDialog"):
        Gui.Control.showDialog(TaskPanelConstructionPoint())
