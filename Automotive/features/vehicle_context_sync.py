# -*- coding: utf-8 -*-
"""Synchronisation AutomotiveVehicle (GUI riche) ↔ VehicleContext (léger agent).

Voir docs/adr/ADR-vehicle-context-convergence.md et
docs/VEHICLE_MODEL_CONVERGENCE.md.

Court terme (cette étape) :
- AutomotiveVehicle reste le modèle historique du GUI (AUTO_NewVehicle) ;
- VehicleContext est le modèle des agents (CommandAPI / AgentBridge) ;
- cette couche garde les CHAMPS COMMUNS cohérents, dans les deux sens,
  explicitement (jamais de sync magique cachée).

Champs synchronisés : uniquement ceux présents ET compatibles dans les deux
modèles. Les champs propres à un modèle (GroundClearance, VehicleCode côté
contexte ; ergonomie détaillée, pneus côté véhicule) ne sont pas touchés.

Builders purs : les fonctions qui modifient le document sont appelées SOUS
TransactionGuard par les commandes API. Aucun import FreeCADGui.
Aucune référence Python d'objet conservée (résolution par le document).
"""

from __future__ import annotations

from features.obj_vehicle_context import (
    get_vehicle_context,
    make_vehicle_context,
)

#: champ VehicleContext (API key) ↔ propriété AutomotiveVehicle.
#: Les deux côtés sont des App::PropertyLength (valeur en mm via .Value),
#: sauf le nom (String).
_LENGTH_FIELDS = {
    # context_prop : vehicle_prop
    "Wheelbase": "Wheelbase",
    "TrackFront": "TrackFront",
    "TrackRear": "TrackRear",
    "FrontOverhang": "FrontOverhang",
    "RearOverhang": "RearOverhang",
}
_NAME_FIELD = ("ProjectName", "VehicleName")  # (context, vehicle), String

#: tolérance de comparaison des longueurs (mm)
_TOL_MM = 1e-6


def find_automotive_vehicle(doc):
    """Premier AutomotiveVehicle du document (AutomotiveType='Vehicle'), ou None."""
    if doc is None:
        return None
    for obj in doc.Objects:
        if getattr(obj, "AutomotiveType", "") == "Vehicle":
            return obj
    return None


def find_vehicle_context(doc):
    """VehicleContext du document, ou None (délègue à obj_vehicle_context)."""
    return get_vehicle_context(doc)


def _length(obj, prop):
    value = getattr(obj, prop, None)
    return float(getattr(value, "Value", value)) if value is not None else None


def _context_values_from_vehicle(vehicle) -> dict:
    """Valeurs (clés API DEFAULTS) extraites d'un AutomotiveVehicle."""
    values = {}
    name = getattr(vehicle, _NAME_FIELD[1], None)
    if name:
        values["project_name"] = str(name)
    # mapping prop contexte → clé API (DEFAULTS) : minuscules_snake
    api_keys = {
        "Wheelbase": "wheelbase", "TrackFront": "track_front",
        "TrackRear": "track_rear", "FrontOverhang": "front_overhang",
        "RearOverhang": "rear_overhang",
    }
    for ctx_prop, veh_prop in _LENGTH_FIELDS.items():
        val = _length(vehicle, veh_prop)
        if val is not None:
            values[api_keys[ctx_prop]] = val
    return values


def compare_vehicle_models(doc) -> dict:
    """Diagnostic LECTURE SEULE — ne modifie rien, ne crée aucune transaction.

    Retourne has_automotive_vehicle / has_vehicle_context / fields_equal /
    differences / recommendation.
    """
    vehicle = find_automotive_vehicle(doc)
    context = find_vehicle_context(doc)
    report = {
        "has_automotive_vehicle": vehicle is not None,
        "has_vehicle_context": context is not None,
        "fields_equal": True,
        "differences": [],
        "recommendation": "",
    }

    if vehicle is None and context is None:
        report["fields_equal"] = False
        report["recommendation"] = "aucun modèle véhicule ; créer un VehicleContext"
        return report
    if vehicle is not None and context is None:
        report["fields_equal"] = False
        report["recommendation"] = (
            "AutomotiveVehicle seul → AUTO_CreateVehicleContextFromLegacyVehicle"
        )
        return report
    if vehicle is None and context is not None:
        report["recommendation"] = "VehicleContext seul (usage agent) — rien à synchroniser"
        return report

    # Les deux existent : comparer les champs communs.
    if str(getattr(vehicle, _NAME_FIELD[1], "")) != str(getattr(context, _NAME_FIELD[0], "")):
        report["fields_equal"] = False
        report["differences"].append({
            "field": "name",
            "automotive_vehicle": str(getattr(vehicle, _NAME_FIELD[1], "")),
            "vehicle_context": str(getattr(context, _NAME_FIELD[0], "")),
        })
    for ctx_prop, veh_prop in _LENGTH_FIELDS.items():
        cv = _length(context, ctx_prop)
        vv = _length(vehicle, veh_prop)
        if cv is None or vv is None or abs(cv - vv) > _TOL_MM:
            report["fields_equal"] = False
            report["differences"].append({
                "field": ctx_prop,
                "automotive_vehicle": vv,
                "vehicle_context": cv,
            })
    report["recommendation"] = (
        "modèles cohérents" if report["fields_equal"]
        else "divergence détectée → AUTO_SyncVehicleContext (direction=auto)"
    )
    return report


def create_context_from_automotive_vehicle(doc, vehicle):
    """Crée un VehicleContext depuis un AutomotiveVehicle (builder pur).

    L'appelant garantit qu'aucun contexte n'existe encore.
    """
    return make_vehicle_context(doc, _context_values_from_vehicle(vehicle))


def update_context_from_automotive_vehicle(doc, vehicle, context) -> list:
    """legacy → context : aligne les champs communs. Retourne les champs
    modifiés (vide si rien ne change). Builder pur."""
    from features.obj_vehicle_context import apply_context_values

    target = _context_values_from_vehicle(vehicle)
    current = {
        "project_name": str(getattr(context, _NAME_FIELD[0], "")),
        "wheelbase": _length(context, "Wheelbase"),
        "track_front": _length(context, "TrackFront"),
        "track_rear": _length(context, "TrackRear"),
        "front_overhang": _length(context, "FrontOverhang"),
        "rear_overhang": _length(context, "RearOverhang"),
    }
    changed_keys = _diff_keys(current, target)
    if not changed_keys:
        return []
    apply_context_values(context, {k: target[k] for k in changed_keys})
    return changed_keys


def update_automotive_vehicle_from_context(doc, context, vehicle) -> list:
    """context → legacy : aligne les champs communs de l'AutomotiveVehicle.
    Retourne les propriétés véhicule modifiées. Builder pur."""
    changed = []
    ctx_name = str(getattr(context, _NAME_FIELD[0], ""))
    if ctx_name and str(getattr(vehicle, _NAME_FIELD[1], "")) != ctx_name:
        setattr(vehicle, _NAME_FIELD[1], ctx_name)
        changed.append(_NAME_FIELD[1])
    for ctx_prop, veh_prop in _LENGTH_FIELDS.items():
        cv = _length(context, ctx_prop)
        vv = _length(vehicle, veh_prop)
        if cv is not None and (vv is None or abs(cv - vv) > _TOL_MM):
            setattr(vehicle, veh_prop, cv)
            changed.append(veh_prop)
    return changed


def _diff_keys(current: dict, target: dict) -> list:
    changed = []
    for key, tvalue in target.items():
        cvalue = current.get(key)
        if isinstance(tvalue, (int, float)) and isinstance(cvalue, (int, float)):
            if abs(tvalue - cvalue) > _TOL_MM:
                changed.append(key)
        elif tvalue != cvalue:
            changed.append(key)
    return changed


def plan_sync(doc, direction="auto") -> dict:
    """Ce qu'une sync ferait, SANS rien modifier (support du dry-run).

    Retourne {resolved_direction, would_create, would_modify, changed_fields,
    issue}. `issue` non vide = sync impossible en l'état.
    """
    vehicle = find_automotive_vehicle(doc)
    context = find_vehicle_context(doc)
    out = {"resolved_direction": None, "would_create": [], "would_modify": [],
           "changed_fields": [], "issue": ""}

    resolved = _resolve_direction(direction, vehicle, context)
    out["resolved_direction"] = resolved
    if resolved == "error_no_models":
        out["issue"] = "aucun modèle véhicule dans le document"
        return out
    if resolved == "create_context":
        out["would_create"] = ["VehicleContext"]
        out["changed_fields"] = sorted(_context_values_from_vehicle(vehicle))
        return out
    if resolved == "legacy_to_context":
        cur = {
            "project_name": str(getattr(context, _NAME_FIELD[0], "")),
            "wheelbase": _length(context, "Wheelbase"),
            "track_front": _length(context, "TrackFront"),
            "track_rear": _length(context, "TrackRear"),
            "front_overhang": _length(context, "FrontOverhang"),
            "rear_overhang": _length(context, "RearOverhang"),
        }
        changed = _diff_keys(cur, _context_values_from_vehicle(vehicle))
        out["changed_fields"] = changed
        out["would_modify"] = [context.Name] if changed else []
        return out
    if resolved == "context_to_legacy":
        changed = []
        if str(getattr(vehicle, _NAME_FIELD[1], "")) != str(getattr(context, _NAME_FIELD[0], "")):
            changed.append(_NAME_FIELD[1])
        for ctx_prop, veh_prop in _LENGTH_FIELDS.items():
            cv, vv = _length(context, ctx_prop), _length(vehicle, veh_prop)
            if cv is not None and (vv is None or abs(cv - vv) > _TOL_MM):
                changed.append(veh_prop)
        out["changed_fields"] = changed
        out["would_modify"] = [vehicle.Name] if changed else []
        return out
    out["issue"] = "rien à synchroniser"
    return out


def _resolve_direction(direction, vehicle, context) -> str:
    """Direction effective de la sync selon l'état du document."""
    if vehicle is None and context is None:
        return "error_no_models"
    if direction == "legacy_to_context":
        return "create_context" if context is None else "legacy_to_context"
    if direction == "context_to_legacy":
        # sans véhicule legacy, on ne crée pas d'AutomotiveVehicle (objet GUI riche)
        return "noop" if vehicle is None else "context_to_legacy"
    # auto
    if vehicle is not None and context is None:
        return "create_context"
    if vehicle is None and context is not None:
        return "noop"
    return "legacy_to_context"  # défaut : le GUI riche fait foi


def sync_vehicle_context(doc, direction="auto") -> dict:
    """Exécute la synchronisation (builder pur, SOUS TransactionGuard).

    Retourne {resolved_direction, created, modified, changed_fields, issue}.
    Ne crée jamais d'AutomotiveVehicle (objet GUI riche réservé au dialogue).
    """
    vehicle = find_automotive_vehicle(doc)
    context = find_vehicle_context(doc)
    result = {"resolved_direction": None, "created": [], "modified": [],
              "changed_fields": [], "issue": ""}

    resolved = _resolve_direction(direction, vehicle, context)
    result["resolved_direction"] = resolved
    if resolved == "error_no_models":
        result["issue"] = "aucun modèle véhicule dans le document"
        return result
    if resolved == "noop":
        result["issue"] = "rien à synchroniser dans cette direction"
        return result
    if resolved == "create_context":
        ctx = create_context_from_automotive_vehicle(doc, vehicle)
        result["created"] = [ctx.Name]
        result["changed_fields"] = sorted(_context_values_from_vehicle(vehicle))
        return result
    if resolved == "legacy_to_context":
        changed = update_context_from_automotive_vehicle(doc, vehicle, context)
        result["changed_fields"] = changed
        result["modified"] = [context.Name] if changed else []
        return result
    if resolved == "context_to_legacy":
        changed = update_automotive_vehicle_from_context(doc, context, vehicle)
        result["changed_fields"] = changed
        result["modified"] = [vehicle.Name] if changed else []
        return result
    return result
