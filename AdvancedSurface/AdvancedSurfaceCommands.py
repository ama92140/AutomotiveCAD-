# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui

try:                                                     # dialogue flottant (voir FloatingDialog) ; repli : panneau Tâches
    from FloatingDialog import show as show_dialog
except Exception:                                        # pragma: no cover - Qt indisponible
    def show_dialog(panel):
        return Gui.Control.showDialog(panel)

from advanced_surface_core.transactions import (
    abort_panel_transaction,
    begin_panel_transaction,
    track_temporary_object,
)

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(_THIS_DIR, "Gui", "Resources", "icons")

COMMAND_NAMES = [
    "AdvancedSurface_Loft",
    "AdvancedSurface_Sweep",
    "AdvancedSurface_Fill",
    "AdvancedSurface_ThroughCurves",
    "AdvancedSurface_Offset",
    "AdvancedSurface_Blend",
]

CONSTRUCTION_COMMAND_NAMES = [
    "AdvancedSurface_ConstructionPoint",
    "AdvancedSurface_ConstructionLine",
]

# Features du catalogue déclaratif (fil de fer, hybride, filets, analyse, GSO) : un panneau générique pour toutes.
from FeatureCatalog import (CATALOG, GROUPS, LAYOUT, by_group, icon_for_command, icon_name, nx_icon_for_command,  # noqa: E402
                            layout_groups, rhino_icon_for_command)

FEATURE_COMMAND_NAMES = [entry.command for entry in CATALOG]
FEATURE_GROUPS = GROUPS
GROUP_COMMAND_NAMES = [g.command for g in layout_groups()]       # menus déroulants de la disposition CATIA


def _command_icon(command, fallback):
    """Icône CATIA importée de la commande si elle existe, sinon ``fallback`` (fichier du dossier d'icônes)."""
    name = icon_for_command(command)
    path = os.path.join(ICON_DIR, "catia", name + ".png") if name else ""
    if path and os.path.isfile(path):
        return path
    nx_name = nx_icon_for_command(command)                                    # à défaut, l'icône NX éventuelle
    nx_path = os.path.join(ICON_DIR, "nx", nx_name + ".png") if nx_name else ""
    if nx_path and os.path.isfile(nx_path):
        return nx_path
    rh_name = rhino_icon_for_command(command)                                 # puis l'icône Rhino éventuelle
    rh_path = os.path.join(ICON_DIR, "rhino", rh_name + ".png") if rh_name else ""
    return rh_path if rh_path and os.path.isfile(rh_path) else os.path.join(ICON_DIR, fallback)


class _BaseCommand:
    NAME = ""
    MENU = ""
    TOOLTIP = ""
    ICON = "AdvancedSurface_Workbench.svg"

    def GetResources(self):
        return {
            "Pixmap": _command_icon(self.NAME, self.ICON),
            "MenuText": self.MENU,
            "ToolTip": self.TOOLTIP,
        }

    def IsActive(self):
        return App.ActiveDocument is not None


def _report_command_failure(command_name, exc):
    """Chemin d'erreur unique des commandes AdvancedSurface (étape 3) :
    route l'échec via ErrorManager quand le socle automotive_core est
    présent (console + buffer d'événements, exploitable par le futur dock
    Erreurs), sinon comportement historique (traceback console)."""
    try:
        from automotive_core import errors as core_errors
    except ImportError:
        App.Console.PrintError(
            "[AdvancedSurface] %s:\n%s\n" % (command_name, traceback.format_exc())
        )
        return
    core_errors.handle(exc)


def _create_with_panel(doc, label, factory, panel_cls):
    session = begin_panel_transaction(doc, label)
    try:
        obj = factory(doc)
        if obj is None:
            abort_panel_transaction(session)
            return None
        track_temporary_object(session, obj)
        show_dialog(panel_cls(obj, transaction=session))
        return obj
    except Exception:
        abort_panel_transaction(session)
        raise


class CmdAdvancedLoft(_BaseCommand):
    NAME = "AdvancedSurface_Loft"
    MENU = "Surface multi-sections"
    TOOLTIP = "Create and edit an advanced loft"

    def Activated(self):
        from AdvancedSurfaceFeatures import make_loft_object
        from TaskPanelLoft import TaskPanelLoft

        doc = App.ActiveDocument
        if doc is None:
            App.Console.PrintError("[AdvancedSurface] Aucun document actif.\n")
            return

        try:
            _create_with_panel(doc, "AdvancedSurface Loft", make_loft_object, TaskPanelLoft)
        except Exception as exc:
            _report_command_failure("CmdAdvancedLoft", exc)


class CmdAdvancedSweep(_BaseCommand):
    NAME = "AdvancedSurface_Sweep"
    MENU = "Balayage"
    TOOLTIP = "Create and edit an advanced sweep surface (spine + profiles)"

    def Activated(self):
        from SweepFeature import make_sweep_object
        from TaskPanelSweep import TaskPanelSweep

        doc = App.ActiveDocument
        if doc is None:
            App.Console.PrintError("[AdvancedSurface] Aucun document actif.\n")
            return

        try:
            _create_with_panel(doc, "AdvancedSurface Sweep", make_sweep_object, TaskPanelSweep)
        except Exception as exc:
            _report_command_failure("CmdAdvancedSweep", exc)


class CmdAdvancedFill(_BaseCommand):
    NAME = "AdvancedSurface_Fill"
    MENU = "Remplissage"
    TOOLTIP = "Create a fill surface from a closed boundary of edges/wires"

    def Activated(self):
        from FillFeature import make_fill_object
        from TaskPanelFill import TaskPanelFill

        doc = App.ActiveDocument
        if doc is None:
            App.Console.PrintError("[AdvancedSurface] Aucun document actif.\n")
            return

        try:
            _create_with_panel(doc, "AdvancedSurface Fill", make_fill_object, TaskPanelFill)
        except Exception as exc:
            _report_command_failure("CmdAdvancedFill", exc)


class CmdAdvancedThroughCurves(_BaseCommand):
    NAME = "AdvancedSurface_ThroughCurves"
    MENU = "Surface par courbes"
    TOOLTIP = (
        "Create a B-Spline surface through section curves (GeomFill_NSections). "
        "NX Through Curves / CATIA Multi-sections Surface."
    )

    def Activated(self):
        from ThroughCurvesFeature import make_through_curves_object
        from TaskPanelThroughCurves import TaskPanelThroughCurves

        doc = App.ActiveDocument
        if doc is None:
            App.Console.PrintError("[AdvancedSurface] Aucun document actif.\n")
            return

        try:
            _create_with_panel(
                doc,
                "AdvancedSurface Through Curves",
                make_through_curves_object,
                TaskPanelThroughCurves,
            )
        except Exception as exc:
            _report_command_failure("CmdAdvancedThroughCurves", exc)


class CmdOffsetSurface(_BaseCommand):
    NAME = "AdvancedSurface_Offset"
    MENU = "Décalage"
    TOOLTIP = "Crée une surface parallèle (offset) à distance constante"

    def Activated(self):
        from OffsetSurfaceFeature import make_offset_surface_object
        from TaskPanelOffsetSurface import TaskPanelOffsetSurface

        doc = App.ActiveDocument
        if doc is None:
            App.Console.PrintError("[AdvancedSurface] Aucun document actif.\n")
            return

        try:
            _create_with_panel(
                doc,
                "AdvancedSurface Offset",
                make_offset_surface_object,
                TaskPanelOffsetSurface,
            )
        except Exception as exc:
            _report_command_failure("CmdOffsetSurface", exc)


class CmdBlendSurface(_BaseCommand):
    NAME = "AdvancedSurface_Blend"
    MENU = "Surface de raccord"
    TOOLTIP = (
        "Crée une surface de raccord G0/G1 entre deux courbes limites. "
        "Équivalent CATIA Blend Surface."
    )

    def Activated(self):
        from BlendSurfaceFeature import make_blend_surface_object
        from TaskPanelBlendSurface import TaskPanelBlendSurface

        doc = App.ActiveDocument
        if doc is None:
            App.Console.PrintError("[AdvancedSurface] Aucun document actif.\n")
            return

        try:
            _create_with_panel(
                doc,
                "AdvancedSurface Blend",
                make_blend_surface_object,
                TaskPanelBlendSurface,
            )
        except Exception as exc:
            _report_command_failure("CmdBlendSurface", exc)


class CmdConstructionPoint(_BaseCommand):
    NAME = "AdvancedSurface_ConstructionPoint"
    MENU = "Point (ancien panneau)"
    TOOLTIP = (
        "Point de construction CATIA-like :\n"
        "  • Coordonnées\n"
        "  • Sur courbe\n"
        "  • Sur surface\n"
        "  • Entre 2 points"
    )
    ICON = "construction_point.svg"

    def GetResources(self):
        own = self.ICON if os.path.isfile(os.path.join(ICON_DIR, self.ICON)) else "AdvancedSurface_Workbench.svg"
        return {"Pixmap": _command_icon(self.NAME, own), "MenuText": self.MENU, "ToolTip": self.TOOLTIP, "Accel": "C, P"}

    def Activated(self):
        try:
            from TaskPanelConstructionPoint import open_dialog
            open_dialog()
        except Exception as exc:
            _report_command_failure("CmdConstructionPoint", exc)


class CmdConstructionLine(_BaseCommand):
    NAME = "AdvancedSurface_ConstructionLine"
    MENU = "Droite (ancien panneau)"
    TOOLTIP = (
        "Ligne de construction CATIA-like :\n"
        "  • Par 2 points\n"
        "  • Point et direction\n"
        "  • Normale à une surface\n"
        "  • Normale à un plan\n"
        "  • Extrémum d'une courbe\n"
        "  • Extrémum d'une surface"
    )
    ICON = "construction_line.svg"

    def GetResources(self):
        own = self.ICON if os.path.isfile(os.path.join(ICON_DIR, self.ICON)) else "AdvancedSurface_Workbench.svg"
        return {"Pixmap": _command_icon(self.NAME, own), "MenuText": self.MENU, "ToolTip": self.TOOLTIP, "Accel": "C, L"}

    def Activated(self):
        try:
            from TaskPanelConstructionLine import open_dialog
            open_dialog()
        except Exception as exc:
            _report_command_failure("CmdConstructionLine", exc)


def _pinned_groups_of(command):
    """Menus déroulants contenant ``command`` et dont l'icône est fixée par le catalogue (elle ne suit pas la dernière commande)."""
    return [g.command for g in layout_groups() if command in g.commands and (icon_for_command(g.command) or nx_icon_for_command(g.command) or rhino_icon_for_command(g.command))]


def _restore_group_icon(group_command):
    """FreeCAD remplace l'icône d'un menu déroulant par celle de la dernière commande choisie : on remet celle du catalogue."""
    try:
        from PySide import QtGui
    except ImportError:                                  # pragma: no cover
        from PySide6 import QtGui
    icon = QtGui.QIcon(_command_icon(group_command, "AdvancedSurface_Workbench.svg"))
    for action in Gui.getMainWindow().findChildren(QtGui.QAction, group_command):
        action.setIcon(icon)


def _pin_group_icons(command):
    groups = _pinned_groups_of(command)
    if not groups:
        return
    try:
        try:
            from PySide import QtCore
        except ImportError:                              # pragma: no cover
            from PySide6 import QtCore
        for delay in (0, 150):                           # après la mise à jour de l'icône faite par FreeCAD
            for group in groups:
                QtCore.QTimer.singleShot(delay, lambda g=group: _restore_group_icon(g))
    except Exception:
        pass


class _FeatureCommand(_BaseCommand):
    """Commande d'une feature du catalogue : crée l'objet, préremplit depuis la sélection, ouvre le panneau générique."""

    def __init__(self, entry):
        self.entry = entry
        self.NAME, self.MENU, self.TOOLTIP = entry.command, entry.label, entry.tooltip

    def GetResources(self):
        return {"Pixmap": _command_icon(self.NAME, self.ICON), "MenuText": self.entry.label, "ToolTip": self.entry.tooltip}

    def Activated(self):
        import importlib

        _pin_group_icons(self.NAME)

        doc = App.ActiveDocument
        if doc is None:
            App.Console.PrintError("[AdvancedSurface] Aucun document actif.\n")
            return
        try:
            from GenericPanel import FeaturePanel

            factory = getattr(importlib.import_module(self.entry.module), self.entry.factory)
            selection = [(s.Object, list(getattr(s, "SubElementNames", []) or []))
                         for s in Gui.Selection.getSelectionEx()]
            session = begin_panel_transaction(doc, "AdvancedSurface " + self.entry.label)
            try:
                obj = factory(doc)
                if obj is None:
                    abort_panel_transaction(session)
                    return
                track_temporary_object(session, obj)
                panel = FeaturePanel(obj, self.entry, transaction=session, selection=selection)
                panel.recompute()                      # affiche le résultat initial (et applique le style de la vue)
                show_dialog(panel)
            except Exception:
                abort_panel_transaction(session)
                raise
        except Exception as exc:
            _report_command_failure("Cmd" + self.entry.command, exc)


class _GroupCommand:
    """Menu déroulant (flyout) de la barre : FreeCAD affiche la dernière commande choisie, la première au départ."""

    def __init__(self, group):
        self.group = group

    def GetCommands(self):
        return tuple(self.group.commands)

    def GetResources(self):
        fallback = _command_icon(self.group.commands[0], "AdvancedSurface_Workbench.svg")
        return {"Pixmap": _command_icon(self.group.command, fallback), "MenuText": self.group.label,
                "ToolTip": self.group.tooltip}

    def IsActive(self):
        return App.ActiveDocument is not None


_REGISTERED = False


def register_commands():
    global _REGISTERED
    if _REGISTERED:
        return

    Gui.addCommand("AdvancedSurface_Loft", CmdAdvancedLoft())
    Gui.addCommand("AdvancedSurface_Sweep", CmdAdvancedSweep())
    Gui.addCommand("AdvancedSurface_Fill", CmdAdvancedFill())
    Gui.addCommand("AdvancedSurface_ThroughCurves", CmdAdvancedThroughCurves())
    Gui.addCommand("AdvancedSurface_Offset", CmdOffsetSurface())
    Gui.addCommand("AdvancedSurface_Blend", CmdBlendSurface())
    Gui.addCommand("AdvancedSurface_ConstructionPoint", CmdConstructionPoint())
    Gui.addCommand("AdvancedSurface_ConstructionLine", CmdConstructionLine())
    for entry in CATALOG:
        Gui.addCommand(entry.command, _FeatureCommand(entry))
    for group in layout_groups():                       # après toutes les commandes qu'ils contiennent
        Gui.addCommand(group.command, _GroupCommand(group))
    _REGISTERED = True
