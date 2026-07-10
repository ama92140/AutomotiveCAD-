# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui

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


class _BaseCommand:
    NAME = ""
    MENU = ""
    TOOLTIP = ""
    ICON = "AdvancedSurface_Workbench.svg"

    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICON_DIR, self.ICON),
            "MenuText": self.MENU,
            "ToolTip": self.TOOLTIP,
        }

    def IsActive(self):
        return App.ActiveDocument is not None


def _report_command_failure(command_name, exc):
    """Migration pilote étape 2 : route l'échec via ErrorManager quand le
    socle automotive_core est présent (console + buffer d'événements,
    exploitable par le futur dock Erreurs), sinon comportement historique."""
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
        Gui.Control.showDialog(panel_cls(obj, transaction=session))
        return obj
    except Exception:
        abort_panel_transaction(session)
        raise


class CmdAdvancedLoft(_BaseCommand):
    NAME = "AdvancedSurface_Loft"
    MENU = "Advanced Loft"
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
        except Exception:
            App.Console.PrintError(
                "[AdvancedSurface] CmdAdvancedLoft:\n" + traceback.format_exc() + "\n"
            )


class CmdAdvancedSweep(_BaseCommand):
    NAME = "AdvancedSurface_Sweep"
    MENU = "Advanced Sweep"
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
        except Exception:
            App.Console.PrintError(
                "[AdvancedSurface] CmdAdvancedSweep:\n" + traceback.format_exc() + "\n"
            )


class CmdAdvancedFill(_BaseCommand):
    NAME = "AdvancedSurface_Fill"
    MENU = "Advanced Fill"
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
        except Exception:
            App.Console.PrintError(
                "[AdvancedSurface] CmdAdvancedFill:\n" + traceback.format_exc() + "\n"
            )


class CmdAdvancedThroughCurves(_BaseCommand):
    NAME = "AdvancedSurface_ThroughCurves"
    MENU = "Through Curves"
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
        except Exception:
            App.Console.PrintError(
                "[AdvancedSurface] CmdAdvancedThroughCurves:\n"
                + traceback.format_exc()
                + "\n"
            )


class CmdOffsetSurface(_BaseCommand):
    NAME = "AdvancedSurface_Offset"
    MENU = "Parallèle d'une surface"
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
        except Exception:
            App.Console.PrintError(
                "[AdvancedSurface] CmdBlendSurface:\n" + traceback.format_exc() + "\n"
            )


class CmdConstructionPoint(_BaseCommand):
    NAME = "AdvancedSurface_ConstructionPoint"
    MENU = "Point de construction"
    TOOLTIP = (
        "Point de construction CATIA-like :\n"
        "  • Coordonnées\n"
        "  • Sur courbe\n"
        "  • Sur surface\n"
        "  • Entre 2 points"
    )
    ICON = "construction_point.svg"

    def GetResources(self):
        icon = os.path.join(ICON_DIR, self.ICON)
        if not os.path.isfile(icon):
            icon = os.path.join(ICON_DIR, "AdvancedSurface_Workbench.svg")
        return {"Pixmap": icon, "MenuText": self.MENU, "ToolTip": self.TOOLTIP, "Accel": "C, P"}

    def Activated(self):
        try:
            from TaskPanelConstructionPoint import open_dialog
            open_dialog()
        except Exception:
            App.Console.PrintError(
                "[AdvancedSurface] CmdConstructionPoint:\n" + traceback.format_exc() + "\n"
            )


class CmdConstructionLine(_BaseCommand):
    NAME = "AdvancedSurface_ConstructionLine"
    MENU = "Ligne de construction"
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
        icon = os.path.join(ICON_DIR, self.ICON)
        if not os.path.isfile(icon):
            icon = os.path.join(ICON_DIR, "AdvancedSurface_Workbench.svg")
        return {"Pixmap": icon, "MenuText": self.MENU, "ToolTip": self.TOOLTIP, "Accel": "C, L"}

    def Activated(self):
        try:
            from TaskPanelConstructionLine import open_dialog
            open_dialog()
        except Exception:
            App.Console.PrintError(
                "[AdvancedSurface] CmdConstructionLine:\n" + traceback.format_exc() + "\n"
            )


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
    _REGISTERED = True
