# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-
"""GUI initialization for Automotive and Architecture Latérale workbenches.

Version V7: robuste pour FreeCAD quand ``__file__`` n'est pas defini.
- Pas de dependance a __file__ pendant l'initialisation FreeCAD.
- Helpers _safe_command_list / _safe_register_commands / _find_icon toujours definis.
- Menus Construction, Benchmark, Domaines et Architecture Laterale crees sans dependre
  du workbench AdvancedSurface.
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


def _candidate_mod_dirs(mod_name="Automotive"):
    """Retourne des chemins possibles vers Mod/Automotive sans supposer __file__."""
    candidates = []

    # 1) Cas normal quand __file__ existe.
    try:
        candidates.append(os.path.dirname(os.path.abspath(__file__)))  # noqa: F821
    except Exception:
        pass

    # 2) Cas FreeCAD installe : App.getResourceDir()/Mod/Automotive.
    try:
        candidates.append(os.path.join(App.getResourceDir(), "Mod", mod_name))
    except Exception:
        pass

    # 3) Tout chemin sys.path finissant par Automotive.
    try:
        for item in list(sys.path):
            if item and os.path.basename(os.path.normpath(item)) == mod_name:
                candidates.append(item)
    except Exception:
        pass

    # Dédupliquer en gardant l'ordre.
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


def _find_mod_dir(mod_name="Automotive"):
    """Trouve le dossier du module. Ne leve jamais d'exception."""
    for path in _candidate_mod_dirs(mod_name):
        if os.path.isdir(path):
            return path
    try:
        return os.path.join(App.getResourceDir(), "Mod", mod_name)
    except Exception:
        return mod_name


# FreeCAD 1.1 exécute parfois InitGui avec dictionnaires globals/locals
# distincts. Les fonctions Python résolvent leurs dépendances dans globals :
# synchroniser explicitement avant le premier appel entre helpers.
globals().update(locals())
AUTOMOTIVE_DIR = _find_mod_dir("Automotive")
if AUTOMOTIVE_DIR and AUTOMOTIVE_DIR not in sys.path:
    sys.path.insert(0, AUTOMOTIVE_DIR)

# Catalogues Qt .qm futurs + catalogues JSON de repli (Automotive/i18n.py).
try:
    _translations_dir = os.path.join(AUTOMOTIVE_DIR, "translations")
    if os.path.isdir(_translations_dir) and hasattr(Gui, "addLanguagePath"):
        Gui.addLanguagePath(_translations_dir)
except Exception:
    pass


def _find_icon(*relative_parts):
    """Retourne un chemin d'icone si disponible, sinon chaine vide."""
    try:
        icon_path = os.path.join(AUTOMOTIVE_DIR, *relative_parts)
        if os.path.isfile(icon_path):
            return icon_path
    except Exception:
        pass
    return ""


def _safe_command_list(module, function_name, default=None):
    """Retourne une liste de commandes depuis un module, sans bloquer FreeCAD."""
    if default is None:
        default = []
    if module is None:
        return list(default)
    try:
        member = getattr(module, function_name, None)
        if callable(member):
            result = member()
        else:
            result = member

        if result is None:
            return list(default)
        if isinstance(result, (list, tuple)):
            return list(result)
        return list(result)
    except Exception:
        try:
            App.Console.PrintWarning(
                "[Automotive] Impossible de lire %s.%s\n%s\n"
                % (getattr(module, "__name__", str(module)), function_name, traceback.format_exc())
            )
        except Exception:
            pass
        return list(default)


def _safe_pdc_group(module, group):
    """Commandes d'un groupe de l'Architecture PDC (liste vide si le module manque)."""
    if module is None:
        return []
    try:
        return list(module.pdc_group_commands(group))
    except Exception:
        return []


def _safe_register_commands(module, label="module"):
    """Appelle module.register_commands() si disponible, sans bloquer FreeCAD."""
    if module is None:
        return False
    try:
        register = getattr(module, "register_commands", None)
        if callable(register):
            register()
            return True
    except Exception:
        try:
            App.Console.PrintWarning(
                "[Automotive] Enregistrement commandes impossible pour %s\n%s\n"
                % (label, traceback.format_exc())
            )
        except Exception:
            pass
    return False


def _safe_import(module_name, label=None):
    """Importe un module sans bloquer InitGui."""
    try:
        if AUTOMOTIVE_DIR and AUTOMOTIVE_DIR not in sys.path:
            sys.path.insert(0, AUTOMOTIVE_DIR)
        return __import__(module_name)
    except Exception:
        try:
            App.Console.PrintWarning(
                "[Automotive] Import impossible pour %s\n%s\n"
                % (label or module_name, traceback.format_exc())
            )
        except Exception:
            pass
        return None


def _append_menu_safe(workbench, menu_path, commands):
    if not commands:
        return
    try:
        workbench.appendMenu(menu_path, commands)
    except Exception:
        App.Console.PrintWarning(
            "[Automotive] appendMenu impossible pour %s\n%s\n" % (menu_path, traceback.format_exc())
        )


def _append_toolbar_safe(workbench, name, commands):
    if not commands:
        return
    try:
        workbench.appendToolbar(name, commands)
    except Exception:
        App.Console.PrintWarning(
            "[Automotive] appendToolbar impossible pour %s\n%s\n" % (name, traceback.format_exc())
        )


def _append_context_safe(workbench, title, commands):
    if not commands:
        return
    try:
        workbench.appendContextMenu(title, commands)
    except Exception:
        App.Console.PrintWarning(
            "[Automotive] appendContextMenu impossible pour %s\n%s\n" % (title, traceback.format_exc())
        )


# Les expressions du corps de classe (Icon notamment) résolvent également les
# noms dans globals sous le chargeur FreeCAD 1.1.
globals().update(locals())
class AutomotiveWorkbench(Gui.Workbench):
    """Automotive workbench object."""

    Icon = _find_icon("ui", "resources", "icons", "AutomotiveWorkbench.svg")
    MenuText = "Automotive"
    ToolTip = "Workbench dédié à la conception automobile paramétrique"

    def Initialize(self):
        """Register commands and menus when the workbench is first loaded."""
        try:
            AutomotiveCommands = _safe_import("AutomotiveCommands", "AutomotiveCommands")
            _safe_register_commands(AutomotiveCommands, "AutomotiveCommands")

            ArchLateraleCommands = _safe_import("ArchLateraleCommands", "ArchLateraleCommands")
            _safe_register_commands(ArchLateraleCommands, "ArchLateraleCommands")
            ArchPDCCommands = _safe_import("ArchPDCCommands", "ArchPDCCommands")
            _safe_register_commands(ArchPDCCommands, "ArchPDCCommands")

            general_cmds = _safe_command_list(AutomotiveCommands, "general_commands")
            construction_cmds = _safe_command_list(AutomotiveCommands, "construction_commands")
            benchmark_cmds = _safe_command_list(AutomotiveCommands, "benchmark_commands")
            domain_cmds = _safe_command_list(AutomotiveCommands, "domain_commands")
            zone_cmds = _safe_command_list(ArchLateraleCommands, "zone_commands")

            # Menus principaux Automotive.
            _append_menu_safe(self, "Automotive", general_cmds)
            _append_menu_safe(self, ["Automotive", "Construction"], construction_cmds)
            _append_menu_safe(self, ["Automotive", "Benchmark"], benchmark_cmds)
            _append_menu_safe(self, ["Automotive", "Domaines"], domain_cmds)

            # Acces direct aux zones ArchLat depuis Automotive, pratique pour ton workflow.
            _append_menu_safe(self, ["Automotive", "Architecture Latérale"], zone_cmds)
            for _group in ("Projet", "Pédalier", "Colonnes", "Volant"):
                _append_menu_safe(self, ["Automotive", "Architecture PDC", _group], _safe_pdc_group(ArchPDCCommands, _group))

            # Toolbars separees pour rendre les commandes visibles.
            _append_toolbar_safe(self, "Automotive - Général", general_cmds)
            _append_toolbar_safe(self, "Automotive - Construction", construction_cmds)
            _append_toolbar_safe(self, "Automotive - Benchmark", benchmark_cmds)
            _append_toolbar_safe(self, "Automotive - Architecture Latérale", zone_cmds)
            _append_toolbar_safe(self, "Automotive - Architecture PDC", _safe_command_list(ArchPDCCommands, "pdc_commands"))

            try:
                Gui.updateLocale()
            except Exception:
                pass

            App.Console.PrintMessage("[Automotive] Workbench initialized\n")
        except Exception:
            App.Console.PrintError("[Automotive] Initialize failed\n")
            App.Console.PrintError(traceback.format_exc() + "\n")

    def Activated(self):
        App.Console.PrintMessage("[Automotive] Workbench activated\n")

    def Deactivated(self):
        App.Console.PrintMessage("[Automotive] Workbench deactivated\n")

    def ContextMenu(self, recipient):
        AutomotiveCommands = _safe_import("AutomotiveCommands", "AutomotiveCommands")
        ArchLateraleCommands = _safe_import("ArchLateraleCommands", "ArchLateraleCommands")
        _append_context_safe(self, "Automotive", _safe_command_list(AutomotiveCommands, "general_commands"))
        _append_context_safe(self, "Construction", _safe_command_list(AutomotiveCommands, "construction_commands"))
        _append_context_safe(self, "Benchmark", _safe_command_list(AutomotiveCommands, "benchmark_commands"))
        _append_context_safe(self, "Domaines", _safe_command_list(AutomotiveCommands, "domain_commands"))
        _append_context_safe(self, "Architecture Latérale", _safe_command_list(ArchLateraleCommands, "zone_commands"))

    def GetClassName(self):
        return "Gui::PythonWorkbench"


class ArchLateraleWorkbench(Gui.Workbench):
    """Architecture Laterale workbench object."""

    Icon = _find_icon("ui", "resources", "icons", "AutomotiveWorkbench.svg")
    MenuText = "Architecture Latérale"
    ToolTip = "Architecture Latérale — zones de caisse automobile"

    def Initialize(self):
        try:
            ArchLateraleCommands = _safe_import("ArchLateraleCommands", "ArchLateraleCommands")
            _safe_register_commands(ArchLateraleCommands, "ArchLateraleCommands")

            zone_cmds = _safe_command_list(ArchLateraleCommands, "zone_commands")
            _append_menu_safe(self, "Architecture Latérale", zone_cmds)
            _append_toolbar_safe(self, "Architecture Latérale", zone_cmds)

            try:
                Gui.updateLocale()
            except Exception:
                pass

            App.Console.PrintMessage("[ArchLat] Workbench initialized\n")
        except Exception:
            App.Console.PrintError("[ArchLat] Initialize failed\n")
            App.Console.PrintError(traceback.format_exc() + "\n")

    def Activated(self):
        App.Console.PrintMessage("[ArchLat] Workbench activated\n")

    def Deactivated(self):
        App.Console.PrintMessage("[ArchLat] Workbench deactivated\n")

    def ContextMenu(self, recipient):
        ArchLateraleCommands = _safe_import("ArchLateraleCommands", "ArchLateraleCommands")
        _append_context_safe(self, "Architecture Latérale", _safe_command_list(ArchLateraleCommands, "zone_commands"))

    def GetClassName(self):
        return "Gui::PythonWorkbench"


class ArchPDCWorkbench(Gui.Workbench):
    """Architecture PDC workbench object : pédalier, colonnes de direction, volant."""

    Icon = _find_icon("ui", "resources", "icons", "AutomotiveWorkbench.svg")
    MenuText = "Architecture PDC"
    ToolTip = "Architecture PDC — pédalier, colonnes de direction et volant"

    def Initialize(self):
        try:
            ArchPDCCommands = _safe_import("ArchPDCCommands", "ArchPDCCommands")
            _safe_register_commands(ArchPDCCommands, "ArchPDCCommands")

            for _group in ("Projet", "Pédalier", "Colonnes", "Volant"):
                cmds = _safe_pdc_group(ArchPDCCommands, _group)
                _append_menu_safe(self, ["Architecture PDC", _group], cmds)
                _append_toolbar_safe(self, "Architecture PDC - " + _group, cmds)

            try:
                Gui.updateLocale()
            except Exception:
                pass

            App.Console.PrintMessage("[ArchPDC] Workbench initialized\n")
        except Exception:
            App.Console.PrintError("[ArchPDC] Initialize failed\n")
            App.Console.PrintError(traceback.format_exc() + "\n")

    def Activated(self):
        App.Console.PrintMessage("[ArchPDC] Workbench activated\n")

    def Deactivated(self):
        App.Console.PrintMessage("[ArchPDC] Workbench deactivated\n")

    def ContextMenu(self, recipient):
        ArchPDCCommands = _safe_import("ArchPDCCommands", "ArchPDCCommands")
        _append_context_safe(self, "Architecture PDC", _safe_command_list(ArchPDCCommands, "pdc_commands"))

    def GetClassName(self):
        return "Gui::PythonWorkbench"


# Rend helpers, constantes et classes visibles aux méthodes lorsque FreeCAD a
# utilisé des espaces globals/locals séparés pour exec().
globals().update(locals())
def _already_registered(name):
    try:
        return name in Gui.listWorkbenches()
    except Exception:
        return False


if not _already_registered("AutomotiveWorkbench"):
    try:
        Gui.addWorkbench(AutomotiveWorkbench())
    except Exception:
        App.Console.PrintError("[Automotive] addWorkbench failed\n")
        App.Console.PrintError(traceback.format_exc() + "\n")

if not _already_registered("ArchPDCWorkbench"):
    try:
        Gui.addWorkbench(ArchPDCWorkbench())
    except Exception:
        App.Console.PrintError("[ArchPDC] addWorkbench failed\n")
        App.Console.PrintError(traceback.format_exc() + "\n")

if not _already_registered("ArchLateraleWorkbench"):
    try:
        Gui.addWorkbench(ArchLateraleWorkbench())
    except Exception:
        App.Console.PrintError("[ArchLat] addWorkbench failed\n")
        App.Console.PrintError(traceback.format_exc() + "\n")
