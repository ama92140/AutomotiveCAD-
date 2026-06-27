# -*- coding: utf-8 -*-
"""InitGui.py — Workbench AdvancedSurface.
Patch v3 robuste pour FreeCAD.
"""

import os
import sys
import traceback

import FreeCAD
import FreeCADGui


def resolve_mod_dir(mod_name):
    candidates = []
    file_name = globals().get("__file__")
    if file_name:
        try:
            candidates.append(os.path.dirname(os.path.abspath(file_name)))
        except Exception:
            pass
    try:
        candidates.append(os.path.join(FreeCAD.getUserAppDataDir(), "Mod", mod_name))
    except Exception:
        pass
    try:
        candidates.append(os.path.join(FreeCAD.getResourceDir(), "Mod", mod_name))
    except Exception:
        pass
    try:
        candidates.append(os.path.join(os.getcwd(), "Mod", mod_name))
    except Exception:
        pass
    for base in list(sys.path):
        try:
            if not base:
                continue
            norm = os.path.normpath(base)
            if os.path.basename(norm).lower() == mod_name.lower() and os.path.isdir(norm):
                candidates.append(norm)
            else:
                p = os.path.join(norm, mod_name)
                if os.path.isdir(p):
                    candidates.append(p)
        except Exception:
            pass
    for path in candidates:
        try:
            if path and os.path.isdir(path):
                return os.path.normpath(path)
        except Exception:
            pass
    if candidates:
        try:
            return os.path.normpath(candidates[0])
        except Exception:
            pass
    try:
        return os.getcwd()
    except Exception:
        pass
    return ""


try:
    ADVANCED_SURFACE_DIR = resolve_mod_dir("AdvancedSurface")
except Exception:
    ADVANCED_SURFACE_DIR = ""
if ADVANCED_SURFACE_DIR and ADVANCED_SURFACE_DIR not in sys.path:
    sys.path.insert(0, ADVANCED_SURFACE_DIR)


class AdvancedSurfaceWorkbench(FreeCADGui.Workbench):
    MenuText = "AdvancedSurface"
    ToolTip = "Workbench de surfaces avancées Catia-like"
    # Patch v3 : pas de _find_icon ici. L'icône vide est volontaire pour stabiliser l'initialisation.
    Icon = ""

    def __init__(self):
        self.mod_dir = ADVANCED_SURFACE_DIR
        self.initialized = False

    def Initialize(self):
        if self.initialized:
            return
        try:
            import AdvancedSurfaceCommands
            register = getattr(AdvancedSurfaceCommands, "register_commands", None)
            if callable(register):
                register()

            command_names = getattr(AdvancedSurfaceCommands, "COMMAND_NAMES", []) or []
            construction_names = getattr(AdvancedSurfaceCommands, "CONSTRUCTION_COMMAND_NAMES", []) or []

            if command_names:
                self.appendToolbar("Advanced Surface", command_names)
                self.appendMenu("Advanced Surface", command_names)
            if construction_names:
                self.appendToolbar("Advanced Surface - Construction", construction_names)
                self.appendMenu(["Advanced Surface", "Elements de construction"], construction_names)

            self.initialized = True
            try:
                FreeCADGui.updateLocale()
            except Exception:
                pass
            FreeCAD.Console.PrintMessage("[AdvancedSurface] Workbench initialized\n")
        except Exception:
            FreeCAD.Console.PrintError("[AdvancedSurface] Initialize failed\n")
            FreeCAD.Console.PrintError(traceback.format_exc() + "\n")

    def Activated(self):
        FreeCAD.Console.PrintMessage("[AdvancedSurface] Workbench activated\n")

    def Deactivated(self):
        FreeCAD.Console.PrintMessage("[AdvancedSurface] Workbench deactivated\n")

    def ContextMenu(self, recipient):
        try:
            import AdvancedSurfaceCommands
            command_names = getattr(AdvancedSurfaceCommands, "COMMAND_NAMES", []) or []
            if command_names:
                self.appendContextMenu("Advanced Surface", command_names)
        except Exception:
            FreeCAD.Console.PrintError("[AdvancedSurface] ContextMenu failed\n")
            FreeCAD.Console.PrintError(traceback.format_exc() + "\n")

    def GetClassName(self):
        return "Gui::PythonWorkbench"


try:
    FreeCADGui.addWorkbench(AdvancedSurfaceWorkbench())
except Exception:
    FreeCAD.Console.PrintError("[AdvancedSurface] addWorkbench failed\n")
    FreeCAD.Console.PrintError(traceback.format_exc() + "\n")
