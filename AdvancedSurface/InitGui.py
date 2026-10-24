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


def _norm_path(path):
    try:
        return os.path.normpath(os.path.abspath(path))
    except Exception:
        return path


def _candidate_mod_dirs(mod_name="AdvancedSurface"):
    candidates = []

    try:
        candidates.append(os.path.dirname(os.path.abspath(__file__)))  # noqa: F821
    except Exception:
        pass

    try:
        candidates.append(os.path.join(App.getResourceDir(), "Mod", mod_name))
    except Exception:
        pass

    try:
        for item in list(sys.path):
            if item and os.path.basename(os.path.normpath(item)) == mod_name:
                candidates.append(item)
    except Exception:
        pass

    seen = set()
    result = []
    for item in candidates:
        if not item:
            continue
        key = _norm_path(item).lower()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def _find_mod_dir(mod_name="AdvancedSurface"):
    for candidate in _candidate_mod_dirs(mod_name):
        if os.path.isdir(candidate):
            return candidate
    try:
        return os.path.join(App.getResourceDir(), "Mod", mod_name)
    except Exception:
        return mod_name


globals().update(locals())  # FreeCAD 1.1 peut séparer globals et locals dans exec().
ADVANCED_SURFACE_DIR = _find_mod_dir("AdvancedSurface")
if ADVANCED_SURFACE_DIR not in sys.path:
    sys.path.insert(0, ADVANCED_SURFACE_DIR)


globals().update(locals())  # ADVANCED_SURFACE_DIR doit être visible au corps de classe.
class AdvancedSurfaceWorkbench(Gui.Workbench):
    """AdvancedSurface workbench object."""

    Icon = os.path.join(
        ADVANCED_SURFACE_DIR,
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

            # Disposition calquée sur CATIA GSD : une barre par famille, menus déroulants (voir FeatureCatalog.LAYOUT)
            from FeatureCatalog import LAYOUT, MENU_LAYOUT, MENU_TITLE, layout_toolbar_items

            for title, items in LAYOUT:
                self.appendToolbar("Advanced Surface - " + title, layout_toolbar_items(items))
            for title, commands in MENU_LAYOUT:                 # menu « Insertion » comme dans CATIA
                self.appendMenu([MENU_TITLE, title], commands)
            from ToolbarLayout import TidyToolbarsCommand
            Gui.addCommand("AdvancedSurface_TidyToolbars", TidyToolbarsCommand())
            self.appendMenu("Advanced Surface", ["AdvancedSurface_TidyToolbars"])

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
        try:                                                    # une seule fois : barres standard sur la première rangée
            from ToolbarLayout import schedule_tidy_once
            schedule_tidy_once()
        except Exception:
            App.Console.PrintError(traceback.format_exc() + "\n")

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


globals().update(locals())  # Expose constantes/classes aux méthodes du workbench.
Gui.addWorkbench(AdvancedSurfaceWorkbench())
