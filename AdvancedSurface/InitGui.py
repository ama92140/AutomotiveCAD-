# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-
"""GUI initialization for the AdvancedSurface workbench.

This intentionally follows the native FreeCAD Surface/PartDesign style:
no dependency on ``__file__`` in InitGui.py. FreeCAD may execute InitGui.py
without defining that variable.
"""

import os
import sys
import traceback

import FreeCAD as App
import FreeCADGui as Gui


ADVANCED_SURFACE_DIR = os.path.join(App.getResourceDir(), "Mod", "AdvancedSurface")
if ADVANCED_SURFACE_DIR not in sys.path:
    sys.path.insert(0, ADVANCED_SURFACE_DIR)


class AdvancedSurfaceWorkbench(Gui.Workbench):
    """AdvancedSurface workbench object."""

    Icon = os.path.join(
        App.getResourceDir(),
        "Mod",
        "AdvancedSurface",
        "Gui",
        "Resources",
        "icons",
        "AdvancedSurface_Workbench.svg",
    )
    MenuText = "AdvancedSurface"
    ToolTip = "Workbench de surfaces avancées Catia-like"

    def Initialize(self):
        """Register AdvancedSurface commands and menus."""
        try:
            import AdvancedSurfaceCommands

            register = getattr(AdvancedSurfaceCommands, "register_commands", None)
            if callable(register):
                register()

            command_names = getattr(AdvancedSurfaceCommands, "COMMAND_NAMES", []) or []
            construction_names = getattr(
                AdvancedSurfaceCommands, "CONSTRUCTION_COMMAND_NAMES", []
            ) or []

            if command_names:
                self.appendToolbar("Advanced Surface", command_names)
                self.appendMenu("Advanced Surface", command_names)
            if construction_names:
                self.appendToolbar("Advanced Surface - Construction", construction_names)
                self.appendMenu(
                    ["Advanced Surface", "Éléments de construction"], construction_names
                )

            try:
                Gui.updateLocale()
            except Exception:
                pass

            App.Console.PrintMessage("[AdvancedSurface] Workbench initialized\n")
        except Exception:
            App.Console.PrintError("[AdvancedSurface] Initialize failed\n")
            App.Console.PrintError(traceback.format_exc() + "\n")

    def Activated(self):
        App.Console.PrintMessage("[AdvancedSurface] Workbench activated\n")

    def Deactivated(self):
        App.Console.PrintMessage("[AdvancedSurface] Workbench deactivated\n")

    def ContextMenu(self, recipient):
        try:
            import AdvancedSurfaceCommands

            command_names = getattr(AdvancedSurfaceCommands, "COMMAND_NAMES", []) or []
            if command_names:
                self.appendContextMenu("Advanced Surface", command_names)
        except Exception:
            App.Console.PrintError("[AdvancedSurface] ContextMenu failed\n")
            App.Console.PrintError(traceback.format_exc() + "\n")

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(AdvancedSurfaceWorkbench())
