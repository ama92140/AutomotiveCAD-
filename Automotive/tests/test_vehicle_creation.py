# -*- coding: utf-8 -*-
"""Test de création minimale d'un véhicule paramétrique.

Vérifie que ``features.obj_vehicle.makeVehicle`` produit un objet
FreeCAD avec son schéma complet, sans dépendance à l'UI.
"""

from __future__ import annotations


def test_make_vehicle_minimal(fresh_doc):
    """makeVehicle crée un DocumentObject Vehicle dans le document actif."""
    import FreeCAD
    from features.obj_vehicle import makeVehicle, ensure_vehicle_schema

    FreeCAD.setActiveDocument(fresh_doc.Name)

    obj = makeVehicle("TestVehicle")
    assert obj is not None, "makeVehicle doit retourner l'objet créé"
    assert obj.Document is fresh_doc

    # L'objet doit être marqué comme Vehicle (cf. Automotive.getActiveVehicle)
    assert getattr(obj, "AutomotiveType", None) == "Vehicle"

    # Le schéma doit être complet après ensure_vehicle_schema.
    ensure_vehicle_schema(obj)
    props = set(obj.PropertiesList)

    # Sous-ensemble représentatif du schéma ADR-003 (features/obj_vehicle.py
    # reste la source de vérité — on vérifie juste la présence de piliers).
    expected = {
        "AutomotiveType",
        "VehicleSegment",
    }
    missing = expected - props
    assert not missing, f"Propriétés manquantes sur Vehicle: {missing}"

    # Recompute headless ne doit pas lever.
    fresh_doc.recompute()


def test_make_vehicle_is_retrievable_as_active(fresh_doc):
    """Automotive.getActiveVehicle retrouve le véhicule créé."""
    import FreeCAD
    import Automotive
    from features.obj_vehicle import makeVehicle

    FreeCAD.setActiveDocument(fresh_doc.Name)
    created = makeVehicle("RetrievableVehicle")

    active = Automotive.getActiveVehicle()
    assert active is not None
    assert active.Name == created.Name
