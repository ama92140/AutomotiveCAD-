# -*- coding: utf-8 -*-
"""Exposition des commandes Automotive à CommandAPI (étape 4).

Seules les commandes STABLES et non destructives sont exécutables :
- AUTO_NewVehicle          (makeVehicle — factory testée, self-transactional)
- AUTO_CreateConstructionPoint (builder migré TransactionGuard à l'étape 2)

Les commandes GUI et expérimentales (dialogues, IA, ergonomie, debug)
sont déclarées en inventaire gui_only — jamais exécutées par l'API.

Importé par Init.py (silencieux si automotive_core absent) — idempotent.
Aucun import FreeCADGui.
"""

from __future__ import annotations

import FreeCAD

try:
    from automotive_core import command_registry, errors
    from automotive_core.commands import BaseCommand, SelfTransactionalCommand
    _CORE_OK = True
except ImportError:  # socle absent (workbench installé seul) : pas d'API
    _CORE_OK = False

WORKBENCH = "Automotive"

#: inventaire GUI-only (dialogues/panneaux/sélection interactive).
_GUI_COMMANDS = [
    ("Automotive_NewVehicle", "Nouveau véhicule", ("vehicle",)),
    ("Automotive_SuspensionXZ", "Suspension XZ", ("vehicle",)),
    ("Automotive_PlaceErgonomics", "Placement ergonomie", ("vehicle",)),
    ("Automotive_CompareSections", "Comparaison de sections", ("vehicle",)),
    ("Automotive_ConstructionPoint", "Point de construction", ("vehicle",)),
    ("Automotive_ConstructionLine", "Ligne de construction", ("vehicle",)),
    ("Automotive_AIAssistant_Toggle", "Assistant IA (dock)", ("vehicle", "debug")),
    ("Automotive_AIQuery", "Requête IA", ("vehicle", "debug")),
    ("Automotive_DebugPlaceH50", "Debug placement H50", ("debug",)),
]

_ARCHLAT_GUI_COMMANDS = [
    "Automotive_ArchLat_Bavolet", "Automotive_ArchLat_PiedA_P1",
    "Automotive_ArchLat_PiedB_P1", "Automotive_ArchLat_Vitre",
    "Automotive_ArchLat_Devers", "Automotive_ArchLat_ZoneHaute",
    "Automotive_ArchLat_PiedA_P2", "Automotive_ArchLat_PiedB_P2",
    "Automotive_ArchLat_Piedc", "Automotive_ArchLat_PorteAvant",
    "Automotive_ArchLat_PorteArriere",
]


class NewVehicleCommand(SelfTransactionalCommand):
    """makeVehicle gère sa PROPRE transaction (openTransaction interne) :
    SelfTransactionalCommand n'ouvre pas de guard — pas d'imbrication."""

    name = "AUTO_NewVehicle"
    description = "Crée un véhicule paramétrique (voies, empattement, roues)"
    transaction_label = "Créer véhicule"
    params_schema = {
        "name": {"type": "str", "default": "Vehicle"},
        "wheelbase_mm": {"type": "float", "default": 2700.0, "min": 1200.0, "max": 6000.0},
        "track_front_mm": {"type": "float", "default": 1540.0, "min": 800.0, "max": 2500.0},
        "track_rear_mm": {"type": "float", "default": 1520.0, "min": 800.0, "max": 2500.0},
    }

    def build(self, doc, sel, params):
        from features.obj_vehicle import makeVehicle

        # makeVehicle travaille sur le document ACTIF.
        FreeCAD.setActiveDocument(doc.Name)
        vehicle = makeVehicle(params["name"], params={
            "name": params["name"],
            "label": params["name"],
            "wheelbase_mm": params["wheelbase_mm"],
            "track_front_mm": params["track_front_mm"],
            "track_rear_mm": params["track_rear_mm"],
        })
        if vehicle is None:
            raise errors.GeometryError(
                "makeVehicle a échoué (voir la console pour le détail)"
            )
        return vehicle


class CreateConstructionPointCommand(BaseCommand):
    """Builder pur sous TransactionGuard (migration pilote de l'étape 2)."""

    name = "AUTO_CreateConstructionPoint"
    description = "Point de construction en coordonnées (X, Y, Z mm)"
    transaction_label = "Créer point de construction"
    params_schema = {
        "x": {"type": "float", "default": 0.0},
        "y": {"type": "float", "default": 0.0},
        "z": {"type": "float", "default": 0.0},
    }

    def build(self, doc, sel, params):
        from features.obj_construction_point import _build_construction_point

        return _build_construction_point(
            doc, "ConstructionPoint",
            {"X": params["x"], "Y": params["y"], "Z": params["z"]},
        )


def register() -> None:
    """Enregistre l'exposition Automotive (idempotent)."""
    if not _CORE_OK:
        return
    for command_cls in (NewVehicleCommand, CreateConstructionPointCommand):
        if not command_registry.is_registered(command_cls.name):
            command_registry.register_headless(
                command_cls(), workbench=WORKBENCH, tags=("vehicle",),
            )
    for name, label, tags in _GUI_COMMANDS:
        if not command_registry.is_registered(name):
            command_registry.register_gui_only(name, label, WORKBENCH, tags=tags)
    for name in _ARCHLAT_GUI_COMMANDS:
        if not command_registry.is_registered(name):
            command_registry.register_gui_only(
                name, name.replace("Automotive_ArchLat_", "Architecture latérale : "),
                "ArchLaterale", tags=("architecture",),
            )


register()
