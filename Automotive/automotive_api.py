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

#: inventaire GUI-only (dialogues/panneaux/sélection interactive) :
#: (nom, label, tags, équivalent headless éventuel).
_GUI_COMMANDS = [
    ("Automotive_NewVehicle", "Nouveau véhicule", ("vehicle",), "AUTO_NewVehicle"),
    ("Automotive_SuspensionXZ", "Suspension XZ", ("vehicle",), ""),
    ("Automotive_PlaceErgonomics", "Placement ergonomie", ("vehicle",), ""),
    ("Automotive_CompareSections", "Comparaison de sections", ("vehicle",),
     "AUTO_CompareSections"),
    ("Automotive_ConstructionPoint", "Point de construction", ("vehicle",),
     "AUTO_CreateConstructionPoint"),
    ("Automotive_ConstructionLine", "Ligne de construction", ("vehicle",), ""),
    ("Automotive_AIAssistant_Toggle", "Assistant IA (dock)", ("vehicle", "debug"), ""),
    ("Automotive_AIQuery", "Requête IA", ("vehicle", "debug"), ""),
    ("Automotive_DebugPlaceH50", "Debug placement H50", ("debug",), ""),
]

_ARCHLAT_GUI_COMMANDS = [
    "Automotive_ArchLat_Bavolet", "Automotive_ArchLat_PiedA_P1",
    "Automotive_ArchLat_PiedB_P1", "Automotive_ArchLat_Vitre",
    "Automotive_ArchLat_Devers", "Automotive_ArchLat_ZoneHaute",
    "Automotive_ArchLat_PiedA_P2", "Automotive_ArchLat_PiedB_P2",
    "Automotive_ArchLat_Piedc", "Automotive_ArchLat_PorteAvant",
    "Automotive_ArchLat_PorteArriere",
]


def _ensure_context_after_vehicle(doc, vehicle):
    """Post-création AUTO_NewVehicle : garantit un VehicleContext cohérent.

    Protégé et minimal (étape 7) : si un contexte existe déjà, on ne
    l'écrase PAS (on aligne seulement ses champs communs) ; sinon on en crée
    un depuis le véhicule. Dans sa PROPRE transaction (makeVehicle a déjà
    commité la sienne — SelfTransactionalCommand). Toute erreur ici est
    signalée mais ne fait pas échouer la création du véhicule.
    """
    try:
        from automotive_core.transactions import TransactionGuard
        from features.vehicle_context_sync import (
            create_context_from_automotive_vehicle,
            find_vehicle_context,
            update_context_from_automotive_vehicle,
        )

        with TransactionGuard(doc, "Synchroniser contexte véhicule") as guard:
            context = find_vehicle_context(doc)
            if context is None:
                create_context_from_automotive_vehicle(doc, vehicle)
            else:
                update_context_from_automotive_vehicle(doc, vehicle, context)
        if guard.failed:  # l'événement est déjà émis par le guard
            FreeCAD.Console.PrintWarning(
                "[Automotive] VehicleContext non synchronisé (voir le log)\n"
            )
    except Exception as exc:  # jamais bloquer la création du véhicule
        FreeCAD.Console.PrintWarning(
            "[Automotive] Sync VehicleContext ignorée : %s\n" % exc
        )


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

    def predict_created(self, params, sel):
        return [params.get("name", "Vehicle")]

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
        _ensure_context_after_vehicle(doc, vehicle)
        return vehicle


class CreateConstructionPointCommand(BaseCommand):
    """Builder pur sous TransactionGuard (migration pilote de l'étape 2)."""

    name = "AUTO_CreateConstructionPoint"
    description = "Point de construction en coordonnées (X, Y, Z mm)"
    transaction_label = "Créer point de construction"
    predicted_created = ("ConstructionPoint",)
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
    entries = [
        (NewVehicleCommand,
         {},
         ({"command": "AUTO_NewVehicle",
           "params": {"name": "Berline1", "wheelbase_mm": 2800.0}},),
         ("crée véhicule + schéma CDC ; transaction gérée par makeVehicle",)),
        (CreateConstructionPointCommand,
         {},
         ({"command": "AUTO_CreateConstructionPoint",
           "params": {"x": 100.0, "y": 0.0, "z": 250.0}},),
         ()),
    ]
    for command_cls, targets_schema, examples, risks in entries:
        if not command_registry.is_registered(command_cls.name):
            command_registry.register_headless(
                command_cls(), workbench=WORKBENCH, tags=("vehicle",),
                targets_schema=targets_schema, examples=examples, risks=risks,
            )
    for name, label, tags, equivalent in _GUI_COMMANDS:
        if not command_registry.is_registered(name):
            command_registry.register_gui_only(
                name, label, WORKBENCH, tags=tags,
                headless_equivalent=equivalent,
            )
    for name in _ARCHLAT_GUI_COMMANDS:
        if not command_registry.is_registered(name):
            command_registry.register_gui_only(
                name, name.replace("Automotive_ArchLat_", "Architecture latérale : "),
                "ArchLaterale", tags=("architecture",),
            )


register()

# Vehicle Architecture Tools MVP (étape 6) — enregistrement à l'import.
if _CORE_OK:
    import vehicle_architecture_api  # noqa: F401, E402
    # Ergonomie calibrée (étape 8).
    import vehicle_ergonomics_api  # noqa: F401, E402
    # Audit, récupération et migrations de documents (étape 17).
    import document_lifecycle_api  # noqa: F401, E402
    # Assemblages industriels, variantes, BOM et masse (étape 18).
    import assembly_api  # noqa: F401, E402
    # Extraction, benchmark et rapports de sections (étape 19).
    import section_comparison_api  # noqa: F401, E402
    # Zones, règles sourcées et verdicts de sections (étape 20).
    import section_validation_api  # noqa: F401, E402
    # Détection, import neutre et audit des fichiers CAO (étape 21).
    import cad_interoperability_api  # noqa: F401, E402
    # Fédération MBD/FEM/CFD/système et inspection FMI (étape 23).
    import simulation_federation_api  # noqa: F401, E402
    # Baselines, changements et porte de diffusion (étape 24).
    import digital_thread_api  # noqa: F401, E402
    # Articles, révisions, verrous et jalons PDM locaux (étape 25).
    import pdm_api  # noqa: F401, E402
    # Golden masters et non-régression géométrique (étape 27).
    import geometry_regression_api  # noqa: F401, E402
    # Exigences, traçabilité et homologation interne (étape 29).
    import compliance_api  # noqa: F401, E402
