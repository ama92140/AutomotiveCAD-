# -*- coding: utf-8 -*-
"""Commandes Automotive — shell métier + dock IA contextuel."""

import importlib
import os
import sys
import traceback

import FreeCAD
import FreeCADGui

_BDIR = os.path.dirname(__file__)
_ICON = os.path.join(_BDIR, "ui", "resources", "icons", "menu_voiture.svg")
_REGISTERED = False
_ACTIVE_DOMAIN = "Ergonomie"

DOMAIN_DEFS = [
    ("Ergonomie", "Ergonomie"),
    ("Architecture", "Architecture"),
    ("Design", "Design"),
    ("Simulation", "Simulation"),
    ("BIW", "BIW"),
    ("Ouvrants", "Ouvrants"),
]


def _ensure_root_on_syspath():
    if _BDIR not in sys.path:
        sys.path.insert(0, _BDIR)


def _load_domain_dock_module():
    _ensure_root_on_syspath()
    errors = []
    for mod_name in ("ui.docks.ai_domain_dock", "Automotive.ui.docks.ai_domain_dock"):
        try:
            return importlib.import_module(mod_name)
        except Exception as exc:
            errors.append(f"import {mod_name}: {exc}")
    raise RuntimeError("Dock IA introuvable\n - " + "\n - ".join(errors))


class _BaseCommand:
    def __init__(self, name, text, tooltip, pixmap=None):
        self._name = name
        self._text = text
        self._tooltip = tooltip
        self._pixmap = pixmap if pixmap is not None else _ICON

    def GetResources(self):
        return {
            "MenuText": self._text,
            "ToolTip": self._tooltip,
            "Pixmap": self._pixmap,
        }

    def IsActive(self):
        return True


class _TextDomainCommand(_BaseCommand):
    def __init__(self, domain_key, domain_label):
        super().__init__(
            f"Automotive_Domain_{domain_key}",
            domain_label,
            f"Activer le domaine {domain_label}",
            pixmap="",
        )
        self._domain_key = domain_key

    def Activated(self):
        activate_domain(self._domain_key)


class _ToggleDockCommand(_BaseCommand):
    def __init__(self):
        super().__init__(
            "Automotive_AIAssistant_Toggle",
            "Assistant IA",
            "Afficher / masquer le panneau IA métier",
        )

    def Activated(self):
        toggle_ai_assistant()


class _NewVehicleCommand(_BaseCommand):
    def __init__(self):
        super().__init__(
            "Automotive_NewVehicle",
            "Nouveau véhicule",
            "Créer un nouveau véhicule paramétrique",
        )

    def Activated(self):
        try:
            _ensure_root_on_syspath()
            from commands.cmd_new_vehicle import CmdNewVehicle
            CmdNewVehicle().Activated()
        except Exception:
            try:
                if FreeCAD.ActiveDocument is None:
                    FreeCAD.newDocument("Vehicle")
                from features.obj_vehicle import makeVehicle
                makeVehicle("Vehicle")
                if FreeCAD.ActiveDocument:
                    FreeCAD.ActiveDocument.recompute()
                FreeCADGui.SendMsgToActiveView("ViewFit")
            except Exception:
                FreeCAD.Console.PrintError(traceback.format_exc() + "\n")


class _SuspensionXZCommand(_BaseCommand):
    def __init__(self):
        super().__init__(
            "Automotive_SuspensionXZ",
            "Tracer suspension XZ…",
            "Saisie / chargement Excel TDS et tracé suspension XZ",
        )

    def Activated(self):
        try:
            _ensure_root_on_syspath()
            from commands.cmd_suspension_xz import CmdSuspensionXZ
            CmdSuspensionXZ().Activated()
        except Exception:
            FreeCAD.Console.PrintError(traceback.format_exc() + "\n")


def general_commands():
    return [
        "Automotive_NewVehicle",
        "Automotive_SuspensionXZ",
        "Automotive_AIQuery",
        "Automotive_PlaceErgonomics",
        "Automotive_DebugPlaceH50",
        "Automotive_AIAssistant_Toggle",
    ]


def general_toolbar_commands():
    return general_commands()


def construction_commands():
    """Commandes des éléments de construction (Points, Lignes)."""
    return [
        "Automotive_ConstructionPoint",
        "Automotive_ConstructionLine",
    ]


def benchmark_commands():
    """Commandes de benchmark géométrique / sections concurrentes."""
    return [
        "Automotive_CompareSections",
    ]

def domain_commands():
    return [f"Automotive_Domain_{key}" for key, _ in DOMAIN_DEFS]


def register_commands():
    global _REGISTERED
    if _REGISTERED:
        return

    FreeCADGui.addCommand("Automotive_NewVehicle", _NewVehicleCommand())
    FreeCADGui.addCommand("Automotive_SuspensionXZ", _SuspensionXZCommand())
    FreeCADGui.addCommand("Automotive_AIAssistant_Toggle", _ToggleDockCommand())

    _ensure_root_on_syspath()
    try:
        from commands.cmd_ai_query import CmdAIQuery
        FreeCADGui.addCommand("Automotive_AIQuery", CmdAIQuery())
    except Exception:
        FreeCAD.Console.PrintError("[Automotive] ECHEC Automotive_AIQuery:\n" + traceback.format_exc())

    try:
        from commands.cmd_place_ergonomics import CmdPlaceErgonomics
        FreeCADGui.addCommand("Automotive_PlaceErgonomics", CmdPlaceErgonomics())
    except Exception:
        FreeCAD.Console.PrintError("[Automotive] ECHEC Automotive_PlaceErgonomics:\n" + traceback.format_exc())

    try:
        from commands.cmd_debug_place_h50 import CmdDebugPlaceH50
        FreeCADGui.addCommand("Automotive_DebugPlaceH50", CmdDebugPlaceH50())
    except Exception:
        FreeCAD.Console.PrintError("[Automotive] ECHEC Automotive_DebugPlaceH50:\n" + traceback.format_exc())

    # Éléments de construction
    _ensure_root_on_syspath()
    try:
        from commands.cmd_construction_point import CmdConstructionPoint
        FreeCADGui.addCommand("Automotive_ConstructionPoint", CmdConstructionPoint())
        FreeCAD.Console.PrintLog("[Automotive] Automotive_ConstructionPoint enregistré\n")
    except Exception:
        FreeCAD.Console.PrintError(
            "[Automotive] ECHEC Automotive_ConstructionPoint:\n" + traceback.format_exc()
        )

    try:
        from commands.cmd_construction_line import CmdConstructionLine
        FreeCADGui.addCommand("Automotive_ConstructionLine", CmdConstructionLine())
        FreeCAD.Console.PrintLog("[Automotive] Automotive_ConstructionLine enregistré\n")
    except Exception:
        FreeCAD.Console.PrintError(
            "[Automotive] ECHEC Automotive_ConstructionLine:\n" + traceback.format_exc()
        )

    # Benchmark / comparaison de sections
    try:
        from commands.cmd_compare_sections import CmdCompareSections
        FreeCADGui.addCommand("Automotive_CompareSections", CmdCompareSections())
        FreeCAD.Console.PrintLog("[Automotive] Automotive_CompareSections enregistré\n")
    except Exception:
        FreeCAD.Console.PrintError(
            "[Automotive] ECHEC Automotive_CompareSections:\n" + traceback.format_exc()
        )

    for key, label in DOMAIN_DEFS:
        FreeCADGui.addCommand(f"Automotive_Domain_{key}", _TextDomainCommand(key, label))

    _REGISTERED = True


def get_active_domain():
    return _ACTIVE_DOMAIN


def activate_domain(domain_key):
    global _ACTIVE_DOMAIN
    _ACTIVE_DOMAIN = domain_key
    try:
        dock = ensure_domain_dock(show=True)
        if hasattr(dock, "set_domain"):
            dock.set_domain(domain_key)
        FreeCAD.Console.PrintMessage(f"[Automotive] Domaine actif: {domain_key}\n")
    except Exception:
        FreeCAD.Console.PrintError("[Automotive] Activation domaine échouée\n")
        FreeCAD.Console.PrintError(traceback.format_exc() + "\n")


def ensure_domain_shell_ready():
    return True


def ensure_ai_assistant_visible():
    return ensure_domain_dock(show=True)


def ensure_domain_dock(show=True):
    mod = _load_domain_dock_module()
    if hasattr(mod, "ensure_domain_dock"):
        return mod.ensure_domain_dock(domain=get_active_domain(), show=show)
    raise RuntimeError("Le module du dock IA ne fournit pas ensure_domain_dock()")


def toggle_ai_assistant():
    try:
        mod = _load_domain_dock_module()
        if hasattr(mod, "toggle_domain_dock"):
            return mod.toggle_domain_dock(domain=get_active_domain())
        dock = ensure_domain_dock(show=False)
        visible = dock.isVisible()
        dock.setVisible(not visible)
        if not visible and hasattr(dock, "set_domain"):
            dock.set_domain(get_active_domain())
        return dock
    except Exception:
        FreeCAD.Console.PrintError("[Automotive] Echec ouverture dock IA\n")
        FreeCAD.Console.PrintError(traceback.format_exc() + "\n")
        raise
