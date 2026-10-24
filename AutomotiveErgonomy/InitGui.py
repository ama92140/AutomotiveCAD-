# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-
"""Initialisation de l'interface du workbench Automotive Ergonomy.

Quatre sous-ensembles, chacun avec sa barre d'outils et son menu : Ergonomie PDC, Accessibilité, Mannequins RG1, Mannequins RG2. Ils sont
décrits dans ergonomy_core/catalog.py : ajouter une commande au catalogue suffit à la faire apparaître ici.
FreeCAD peut exécuter ce fichier sans définir ``__file__`` : le dossier du workbench est donc cherché comme dans l'atelier AdvancedSurface.
"""

import os
import sys
import traceback

import FreeCAD as App
import FreeCADGui as Gui

MOD_NAME = "AutomotiveErgonomy"


def _candidate_dirs():
    candidates = []
    try:
        candidates.append(os.path.dirname(os.path.abspath(__file__)))  # noqa: F821
    except Exception:
        pass
    try:
        candidates.append(os.path.join(App.getResourceDir(), "Mod", MOD_NAME))
        candidates.append(os.path.join(App.getUserAppDataDir(), "Mod", MOD_NAME))
    except Exception:
        pass
    for item in list(sys.path):
        if item and os.path.basename(os.path.normpath(item)) == MOD_NAME:
            candidates.append(item)
    return candidates


def _find_mod_dir():
    for candidate in _candidate_dirs():
        if os.path.isdir(os.path.join(candidate, "ergonomy_core")):
            return candidate
    return os.path.join(App.getUserAppDataDir(), "Mod", MOD_NAME)


globals().update(locals())  # FreeCAD 1.1 peut séparer globals et locals dans exec().
ERGONOMY_DIR = _find_mod_dir()
if ERGONOMY_DIR not in sys.path:
    sys.path.insert(0, ERGONOMY_DIR)


globals().update(locals())  # ERGONOMY_DIR doit être visible au corps de classe.
class AutomotiveErgonomyWorkbench(Gui.Workbench):
    """Workbench Automotive Ergonomy."""

    Icon = os.path.join(ERGONOMY_DIR, "Gui", "Resources", "icons", "ergo_workbench.svg")
    MenuText = "Automotive Ergonomy"
    ToolTip = "Ergonomie automobile : poste de conduite, accessibilité, mannequins RG1 et RG2"

    def Initialize(self):
        try:
            import ErgonomyCommands
            from ergonomy_core import catalog as C

            ErgonomyCommands.register_commands()
            for subset in C.SUBSETS:
                commands = [c.name for c in subset.commands]
                self.appendToolbar(C.toolbar_title(subset.key), commands)
                self.appendMenu([C.WORKBENCH_TITLE, subset.title], commands)
            App.Console.PrintMessage("[Automotive Ergonomy] Workbench initialisé\n")
        except Exception:
            App.Console.PrintError("[Automotive Ergonomy] Échec de l'initialisation\n")
            App.Console.PrintError(traceback.format_exc() + "\n")

    def Activated(self):
        App.Console.PrintMessage("[Automotive Ergonomy] Workbench activé\n")

    def Deactivated(self):
        pass

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(AutomotiveErgonomyWorkbench())
