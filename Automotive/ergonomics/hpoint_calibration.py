# -*- coding: utf-8 -*-
"""Réconciliation du point H : AutomotiveVehicle (HxX/HxY/HxZ) ↔ référence.

Source de vérité (ADR-ergonomics-source-of-truth) : quand un
AutomotiveVehicle fournit HxX/HxY/HxZ, ce sont ces valeurs (données métier
véhicule) qui font foi. Le DriverHPoint devient une représentation
géométrique synchronisée, jamais une valeur divergente silencieuse.

Fonctions PURES (pas de FreeCADGui, pas de transaction). Les commandes API
les enveloppent dans TransactionGuard.
"""

from __future__ import annotations


def _length(obj, prop):
    value = getattr(obj, prop, None)
    return float(getattr(value, "Value", value)) if value is not None else None


def find_legacy_hpoint(vehicle):
    """[HxX, HxY, HxZ] d'un AutomotiveVehicle, ou None si absent."""
    if vehicle is None:
        return None
    coords = [_length(vehicle, p) for p in ("HxX", "HxY", "HxZ")]
    return coords if all(c is not None for c in coords) else None


def find_driver_hpoint(doc):
    """Objet DriverHPoint (PackagePoint kind=HPoint) du document, ou None."""
    if doc is None:
        return None
    for obj in doc.Objects:
        if (getattr(obj, "AutomotiveType", "") == "PackagePoint"
                and getattr(obj, "PointKind", "") == "HPoint"):
            return obj
    return None


def hpoint_of(driver_hpoint):
    """[X, Y, Z] d'un DriverHPoint, ou None."""
    if driver_hpoint is None:
        return None
    return [_length(driver_hpoint, "X"), _length(driver_hpoint, "Y"),
            _length(driver_hpoint, "Z")]


def _distance(a, b):
    return sum((ai - bi) ** 2 for ai, bi in zip(a, b)) ** 0.5


def compare_hpoints(vehicle, driver_hpoint, tolerance_mm=0.1) -> dict:
    """Diagnostic LECTURE SEULE des deux points H."""
    legacy = find_legacy_hpoint(vehicle)
    reference = hpoint_of(driver_hpoint)
    report = {
        "has_legacy_vehicle": vehicle is not None,
        "has_driver_hpoint": driver_hpoint is not None,
        "legacy_hpoint": legacy,
        "reference_hpoint": reference,
        "distance_mm": None,
        "equal_within_tolerance": False,
        "tolerance_mm": tolerance_mm,
        "sources": {
            "legacy": "AutomotiveVehicle.HxX/HxY/HxZ" if legacy else None,
            "reference": ("DriverHPoint.%s" % getattr(driver_hpoint, "HPointSource", "?"))
            if reference else None,
        },
        "recommendation": "",
    }
    if legacy is None and reference is None:
        report["recommendation"] = "aucun point H disponible"
        return report
    if legacy is not None and reference is None:
        report["recommendation"] = (
            "point H véhicule seul → AUTO_SyncDriverHPoint (vehicle_to_reference)"
        )
        return report
    if legacy is None and reference is not None:
        report["recommendation"] = "point H de référence seul (aucun véhicule legacy)"
        return report
    dist = _distance(legacy, reference)
    report["distance_mm"] = round(dist, 4)
    report["equal_within_tolerance"] = dist <= tolerance_mm
    report["recommendation"] = (
        "points H cohérents" if report["equal_within_tolerance"]
        else "divergence %.3f mm → AUTO_SyncDriverHPoint (direction=auto)" % dist
    )
    return report


def resolve_hpoint_direction(direction, vehicle, driver_hpoint) -> str:
    """Direction effective (auto = le véhicule fait foi s'il existe)."""
    if direction == "vehicle_to_reference":
        return "vehicle_to_reference" if vehicle is not None else "error_no_vehicle"
    if direction == "reference_to_vehicle":
        return "reference_to_vehicle" if driver_hpoint is not None else "error_no_reference"
    # auto
    if vehicle is not None and driver_hpoint is not None:
        return "vehicle_to_reference"  # véhicule prioritaire
    if vehicle is not None:
        return "vehicle_to_reference"  # créera/mettra à jour la référence
    if driver_hpoint is not None:
        return "noop"
    return "error_no_models"


def plan_hpoint_sync(doc, vehicle, driver_hpoint, direction="auto",
                     tolerance_mm=0.1) -> dict:
    """Ce qu'une sync ferait, SANS rien modifier (support dry-run)."""
    resolved = resolve_hpoint_direction(direction, vehicle, driver_hpoint)
    out = {"resolved_direction": resolved, "would_create": [],
           "would_modify": [], "issue": ""}
    if resolved.startswith("error"):
        out["issue"] = resolved
        return out
    if resolved == "noop":
        out["issue"] = "rien à synchroniser dans cette direction"
        return out
    if resolved == "vehicle_to_reference":
        legacy = find_legacy_hpoint(vehicle)
        if driver_hpoint is None:
            out["would_create"] = ["DriverHPoint"]
            return out
        current = hpoint_of(driver_hpoint)
        if _distance(legacy, current) > tolerance_mm:
            out["would_modify"] = [driver_hpoint.Name]
        return out
    if resolved == "reference_to_vehicle":
        reference = hpoint_of(driver_hpoint)
        legacy = find_legacy_hpoint(vehicle)
        if legacy is None or _distance(reference, legacy) > tolerance_mm:
            out["would_modify"] = [vehicle.Name]
        return out
    return out


def sync_hpoint_from_vehicle(doc, vehicle, driver_hpoint, context=None) -> list:
    """vehicle → reference : aligne le DriverHPoint sur HxX/HxY/HxZ.

    Crée le DriverHPoint s'il manque (nécessite un VehicleContext). Builder
    pur (SOUS transaction). Retourne les objets créés/modifiés."""
    from features.obj_vehicle_references import make_package_point

    legacy = find_legacy_hpoint(vehicle)
    if legacy is None:
        from automotive_core import errors

        raise errors.UserInputError(
            "AutomotiveVehicle sans HxX/HxY/HxZ complet — rien à synchroniser"
        )
    if driver_hpoint is None:
        if context is None:
            from automotive_core import errors

            raise errors.UserInputError(
                "DriverHPoint absent et aucun VehicleContext pour le créer"
            )
        obj = make_package_point(doc, context, "HPoint", *legacy)
        _mark_source(obj, "VEHICLE", heuristic=False)
        return [obj]
    driver_hpoint.X, driver_hpoint.Y, driver_hpoint.Z = legacy
    _mark_source(driver_hpoint, "VEHICLE", heuristic=False)
    return [driver_hpoint]


def sync_vehicle_hpoint_from_reference(doc, vehicle, driver_hpoint) -> list:
    """reference → vehicle : écrit HxX/HxY/HxZ depuis le DriverHPoint."""
    reference = hpoint_of(driver_hpoint)
    if reference is None:
        from automotive_core import errors

        raise errors.UserInputError("DriverHPoint absent — rien à synchroniser")
    vehicle.HxX, vehicle.HxY, vehicle.HxZ = reference
    return [vehicle]


def _mark_source(driver_hpoint, source, heuristic):
    """Trace la source du point H sur l'objet (propriétés optionnelles)."""
    for prop, value in (("HPointSource", source), ("IsHPointHeuristic", heuristic)):
        if hasattr(driver_hpoint, prop):
            setattr(driver_hpoint, prop, value)
