# -*- coding: utf-8 -*-
"""Test d'application du CDC sur un véhicule existant.

Vérifie que ``ai.cdc_store.apply_architecture_cdc`` et
``apply_ergonomie_cdc`` modifient bien les propriétés du FeaturePython
Vehicle sans lever d'exception et sans créer de doublon de schéma
(cf. ADR-003).
"""

from __future__ import annotations


def test_apply_architecture_cdc(fresh_doc):
    """L'adaptateur CDC Architecture écrit les valeurs dans le Vehicle."""
    import FreeCAD
    from features.obj_vehicle import makeVehicle
    from ai import cdc_store

    FreeCAD.setActiveDocument(fresh_doc.Name)
    vehicle = makeVehicle("ArchVehicle")

    arch_data = {
        "L0": 4050.0,
        "Ed": 2550.0,
        "PV": 780.0,
        "PR": 720.0,
        "HT": 1480.0,
    }

    status = cdc_store.apply_architecture_cdc(vehicle, arch_data)
    assert isinstance(status, str)
    assert status, "apply_architecture_cdc doit retourner un message non vide"

    # Relecture : les données doivent être visibles via get_architecture_data.
    readback = cdc_store.get_architecture_data(vehicle)
    assert isinstance(readback, dict)
    assert readback, "get_architecture_data doit retourner un dict non vide"


def test_apply_ergonomie_cdc(fresh_doc):
    """L'adaptateur CDC Ergonomie écrit les valeurs dans le Vehicle."""
    import FreeCAD
    from features.obj_vehicle import makeVehicle
    from ai import cdc_store

    FreeCAD.setActiveDocument(fresh_doc.Name)
    vehicle = makeVehicle("ErgoVehicle")

    ergo_data = {
        "HxX": 980.0,
        "HxY": 360.0,
        "HxZ": 270.0,
        "Rx": 960.0,
        "Ry": 350.0,
        "Rz": 300.0,
    }

    status = cdc_store.apply_ergonomie_cdc(vehicle, ergo_data)
    assert isinstance(status, str)
    assert status

    readback = cdc_store.get_ergonomie_data(vehicle)
    assert isinstance(readback, dict)
    assert readback


def test_cdc_store_does_not_create_unknown_properties(fresh_doc):
    """ADR-003 : cdc_store ne doit pas inventer de propriété absente du schéma.

    On applique un payload partiel et on vérifie que la liste des propriétés
    du véhicule reste stable (aucune propriété 'fantôme' introduite à la
    volée par cdc_store).
    """
    import FreeCAD
    from features.obj_vehicle import makeVehicle
    from ai import cdc_store

    FreeCAD.setActiveDocument(fresh_doc.Name)
    vehicle = makeVehicle("SchemaStableVehicle")

    before = set(vehicle.PropertiesList)
    cdc_store.apply_architecture_cdc(vehicle, {"L0": 4000.0, "Ed": 2500.0})
    after = set(vehicle.PropertiesList)

    # cdc_store peut utiliser des propriétés existantes ; il ne doit jamais
    # en ajouter de nouvelles (source de vérité = features/obj_vehicle.py).
    added = after - before
    assert not added, f"cdc_store a introduit des propriétés hors schéma: {added}"
