# -*- coding: utf-8 -*-
"""Vehicle Architecture Tools MVP — commandes headless (étape 6).

Expose le modèle d'architecture véhicule (VehicleContext + références) à
CommandAPI/AgentBridge. Toutes les commandes de création/modification
passent par TransactionGuard (via BaseCommand.run) ; la description est
en lecture seule (aucune transaction).

Importé par automotive_api.py — idempotent, aucun import FreeCADGui.
"""

from __future__ import annotations

import json

import FreeCAD

try:
    from automotive_core import command_registry, errors
    from automotive_core.commands import BaseCommand, Result
    _CORE_OK = True
except ImportError:  # socle absent : pas d'API
    _CORE_OK = False

WORKBENCH = "Automotive"

_CONTEXT_PARAMS_SCHEMA = {
    "project_name": {"type": "str", "default": "Nouveau projet"},
    "vehicle_code": {"type": "str", "default": ""},
    "wheelbase": {"type": "float", "default": 2700.0, "min": 1200.0, "max": 6000.0},
    "track_front": {"type": "float", "default": 1540.0, "min": 800.0, "max": 2500.0},
    "track_rear": {"type": "float", "default": 1520.0, "min": 800.0, "max": 2500.0},
    "front_overhang": {"type": "float", "default": 900.0, "min": 300.0, "max": 2000.0},
    "rear_overhang": {"type": "float", "default": 950.0, "min": 300.0, "max": 2500.0},
    "ground_clearance": {"type": "float", "default": 150.0, "min": 50.0, "max": 500.0},
    "wheel_radius": {"type": "float", "default": 340.0, "min": 200.0, "max": 600.0},
    "wheel_width": {"type": "float", "default": 225.0, "min": 100.0, "max": 500.0},
}

_POINT_PARAMS_SCHEMA = {
    "x": {"type": "float", "default": 0.0},
    "y": {"type": "float", "default": 0.0},
    "z": {"type": "float", "default": 0.0},
}


class _PartialParamsMixin:
    """validate_params ne retourne QUE les clés fournies (validées) :
    pour les commandes de mise à jour / de surcharge de défauts."""

    allow_empty_params = False

    def validate_params(self, params):
        params = dict(params or {})
        unknown = set(params) - set(self.params_schema)
        if unknown:
            raise errors.UserInputError(
                "Paramètre(s) inconnu(s) pour %s : %s"
                % (self.name, ", ".join(sorted(unknown)))
            )
        if not params and not self.allow_empty_params:
            raise errors.UserInputError(
                "%s : aucun paramètre fourni" % self.name
            )
        casts = {"float": float, "int": int, "str": str, "bool": bool}
        out = {}
        for key, value in params.items():
            spec = self.params_schema[key]
            kind = spec.get("type", "float")
            try:
                value = casts[kind](value)
            except (TypeError, ValueError) as exc:
                raise errors.UserInputError(
                    "Paramètre '%s' : valeur '%s' invalide (type %s attendu)"
                    % (key, value, kind)
                ) from exc
            if "min" in spec and value < spec["min"]:
                raise errors.UserInputError(
                    "Paramètre '%s' : %s < minimum %s" % (key, value, spec["min"]))
            if "max" in spec and value > spec["max"]:
                raise errors.UserInputError(
                    "Paramètre '%s' : %s > maximum %s" % (key, value, spec["max"]))
            out[key] = value
        return out


def _require_context(doc):
    from features.obj_vehicle_context import get_vehicle_context

    context = get_vehicle_context(doc)
    if context is None:
        raise errors.UserInputError(
            "Aucun VehicleContext dans le document — exécuter "
            "AUTO_CreateVehicleContext d'abord"
        )
    return context


class CreateVehicleContextCommand(BaseCommand):
    name = "AUTO_CreateVehicleContext"
    description = ("Crée l'objet central des paramètres d'architecture "
                   "(empattement, voies, porte-à-faux…) — un par document")
    transaction_label = "Créer contexte véhicule"
    params_schema = _CONTEXT_PARAMS_SCHEMA
    predicted_created = ("VehicleContext",)

    def build(self, doc, sel, params):
        from features.obj_vehicle_context import get_vehicle_context, make_vehicle_context

        if get_vehicle_context(doc) is not None:
            raise errors.UserInputError(
                "Un VehicleContext existe déjà — utiliser AUTO_UpdateVehicleContext"
            )
        return make_vehicle_context(doc, params)


class UpdateVehicleContextCommand(_PartialParamsMixin, BaseCommand):
    name = "AUTO_UpdateVehicleContext"
    description = ("Met à jour les paramètres du VehicleContext existant "
                   "(seules les clés fournies changent) ; les références "
                   "liées se repositionnent au recompute")
    transaction_label = "Mettre à jour contexte véhicule"
    params_schema = _CONTEXT_PARAMS_SCHEMA
    predicted_modified = ("VehicleContext",)

    def build(self, doc, sel, params):
        from features.obj_vehicle_context import apply_context_values

        context = _require_context(doc)
        apply_context_values(context, params)
        return context


class CreateVehicleReferencesCommand(BaseCommand):
    name = "AUTO_CreateVehicleReferences"
    description = ("Crée axes X/Y/Z et plans de référence (Y0, sol, essieux) "
                   "liés au VehicleContext — idempotent (existants conservés)")
    transaction_label = "Créer références véhicule"
    params_schema = {}
    predicted_created = ("VehicleAxisX", "VehicleAxisY", "VehicleAxisZ",
                         "PlaneY0", "PlaneGround", "PlaneFrontAxle", "PlaneRearAxle")

    def build(self, doc, sel, params):
        from features.obj_vehicle_references import REFERENCE_TYPES, make_vehicle_reference

        context = _require_context(doc)
        created = []
        for ref_type, name in REFERENCE_TYPES.items():
            if doc.getObject(name) is None:
                created.append(make_vehicle_reference(doc, context, ref_type))
        if not created:
            raise errors.UserInputError(
                "Toutes les références existent déjà (rien à créer)"
            )
        return created


class CreateWheelReferencesCommand(BaseCommand):
    name = "AUTO_CreateWheelReferences"
    description = ("Crée les 4 roues de référence (cylindres) positionnées "
                   "depuis le VehicleContext (empattement, voies, rayon)")
    transaction_label = "Créer roues de référence"
    params_schema = {}
    predicted_created = ("WheelFL", "WheelFR", "WheelRL", "WheelRR")

    def build(self, doc, sel, params):
        from features.obj_vehicle_references import WHEEL_TYPES, make_vehicle_reference

        context = _require_context(doc)
        created = []
        for (axle, side), name in WHEEL_TYPES.items():
            if doc.getObject(name) is None:
                created.append(
                    make_vehicle_reference(doc, context, "Wheel", axle=axle, side=side)
                )
        if not created:
            raise errors.UserInputError("Les 4 roues existent déjà (rien à créer)")
        return created


class _CreatePackagePointCommand(_PartialParamsMixin, BaseCommand):
    """Base commune point H / point talon : x/y/z optionnels (défauts
    dérivés du VehicleContext, heuristiques MVP documentées)."""

    allow_empty_params = True
    params_schema = _POINT_PARAMS_SCHEMA
    POINT_KIND = ""

    def _defaults(self, context) -> dict:
        raise NotImplementedError

    def build(self, doc, sel, params):
        from features.obj_vehicle_references import make_package_point

        context = _require_context(doc)
        name = "Driver%s" % self.POINT_KIND
        if doc.getObject(name) is not None:
            raise errors.UserInputError(
                "%s existe déjà — modifier ses propriétés X/Y/Z directement" % name
            )
        values = self._defaults(context)
        values.update(params)
        return make_package_point(doc, context, self.POINT_KIND,
                                  values["x"], values["y"], values["z"])


class CreateDriverHPointCommand(_CreatePackagePointCommand):
    name = "AUTO_CreateDriverHPoint"
    description = ("Point H conducteur MVP (défaut : 48 % de l'empattement "
                   "devant l'essieu arrière, Y=+370, Z=550 — x/y/z surchargeables)")
    transaction_label = "Créer point H conducteur"
    POINT_KIND = "HPoint"
    predicted_created = ("DriverHPoint",)

    def _defaults(self, context):
        from features.obj_vehicle_references import default_hpoint

        return default_hpoint(context)


class CreateDriverHeelPointCommand(_CreatePackagePointCommand):
    name = "AUTO_CreateDriverHeelPoint"
    description = ("Point talon conducteur MVP (défaut : 350 mm devant le "
                   "point H, au plancher — x/y/z surchargeables)")
    transaction_label = "Créer point talon conducteur"
    POINT_KIND = "HeelPoint"
    predicted_created = ("DriverHeelPoint",)

    def _defaults(self, context):
        from features.obj_vehicle_references import default_heel_point

        return default_heel_point(context)


class CompareVehicleModelsCommand(BaseCommand):
    """LECTURE SEULE : compare AutomotiveVehicle et VehicleContext.
    Aucun TransactionGuard, aucune modification. Résumé JSON dans message."""

    name = "AUTO_CompareVehicleModels"
    description = ("Compare le modèle GUI (AutomotiveVehicle) et le modèle "
                   "agent (VehicleContext) : différences + recommandation "
                   "(lecture seule)")
    transaction_label = ""
    params_schema = {}

    def run(self, doc, sel=None, params=None) -> Result:
        try:
            params = self.validate_params(params)
        except errors.UserInputError as exc:
            event = errors.handle(exc)
            return Result(False, [], event.message)
        if doc is None:
            event = errors.handle(errors.UserInputError(
                "Aucun document actif pour %s" % self.name))
            return Result(False, [], event.message)
        try:
            from features.vehicle_context_sync import compare_vehicle_models

            summary = compare_vehicle_models(doc)
        except Exception as exc:  # frontière lecture seule
            event = errors.handle(exc)
            return Result(False, [], event.message)
        return Result(True, [], json.dumps(summary, ensure_ascii=False))


class CreateVehicleContextFromLegacyCommand(BaseCommand):
    name = "AUTO_CreateVehicleContextFromLegacyVehicle"
    description = ("Crée un VehicleContext en copiant les champs communs "
                   "d'un AutomotiveVehicle existant")
    transaction_label = "Créer contexte depuis véhicule legacy"
    predicted_created = ("VehicleContext",)
    params_schema = {
        "overwrite_existing": {"type": "bool", "default": False},
    }

    def build(self, doc, sel, params):
        from features.vehicle_context_sync import (
            create_context_from_automotive_vehicle,
            find_automotive_vehicle,
            find_vehicle_context,
            update_context_from_automotive_vehicle,
        )

        vehicle = find_automotive_vehicle(doc)
        if vehicle is None:
            raise errors.UserInputError(
                "Aucun AutomotiveVehicle dans le document (créer via AUTO_NewVehicle)"
            )
        context = find_vehicle_context(doc)
        if context is not None:
            if not params["overwrite_existing"]:
                raise errors.UserInputError(
                    "Un VehicleContext existe déjà — passer overwrite_existing=true "
                    "pour aligner ses champs sur le véhicule, ou utiliser "
                    "AUTO_SyncVehicleContext"
                )
            update_context_from_automotive_vehicle(doc, vehicle, context)
            return context
        return create_context_from_automotive_vehicle(doc, vehicle)


class SyncVehicleContextCommand(BaseCommand):
    name = "AUTO_SyncVehicleContext"
    description = ("Synchronise les champs communs entre AutomotiveVehicle et "
                   "VehicleContext. direction: auto | legacy_to_context | "
                   "context_to_legacy")
    transaction_label = "Synchroniser contexte véhicule"
    params_schema = {
        "direction": {"type": "str", "default": "auto"},
        "overwrite": {"type": "bool", "default": False},
    }

    _DIRECTIONS = ("auto", "legacy_to_context", "context_to_legacy")

    def validate_params(self, params):
        out = super().validate_params(params)
        if out["direction"] not in self._DIRECTIONS:
            raise errors.UserInputError(
                "direction invalide : '%s' (attendu %s)"
                % (out["direction"], ", ".join(self._DIRECTIONS))
            )
        return out

    def dry_run_report(self, doc, params, sel):
        """Prédiction FINE : la cible réelle dépend de l'état du document.
        Ne modifie rien (plan_sync est pur)."""
        from features.vehicle_context_sync import plan_sync

        plan = plan_sync(doc, direction=params["direction"])
        return {"would_create": plan["would_create"],
                "would_modify": plan["would_modify"]}

    def build(self, doc, sel, params):
        from features.vehicle_context_sync import sync_vehicle_context

        result = sync_vehicle_context(doc, direction=params["direction"])
        if result["issue"]:
            raise errors.UserInputError("Sync impossible : %s" % result["issue"])
        # Retourne les objets créés/modifiés pour le RunReport (diff par le doc).
        created = [doc.getObject(n) for n in result["created"]]
        modified = [doc.getObject(n) for n in result["modified"]]
        objs = [o for o in created + modified if o is not None]
        if not objs:
            # rien n'a changé : pas d'erreur, mais signalé
            errors.info("[Automotive] Sync : modèles déjà cohérents (aucun changement)")
        return objs


class DescribeVehicleArchitectureCommand(BaseCommand):
    """LECTURE SEULE : aucun TransactionGuard, aucun objet créé/modifié.
    Le résumé JSON est retourné dans Result.message."""

    name = "AUTO_DescribeVehicleArchitecture"
    description = ("Résumé JSON de l'architecture : contexte, références, "
                   "roues (positions), points de package — lecture seule")
    transaction_label = ""
    params_schema = {}

    def run(self, doc, sel=None, params=None) -> Result:
        try:
            params = self.validate_params(params)
        except errors.UserInputError as exc:
            event = errors.handle(exc)
            return Result(False, [], event.message)
        if doc is None:
            event = errors.handle(errors.UserInputError(
                "Aucun document actif pour %s" % self.name))
            return Result(False, [], event.message)
        try:
            summary = self.describe(doc)
        except Exception as exc:  # frontière lecture seule
            event = errors.handle(exc)
            return Result(False, [], event.message)
        return Result(True, [], json.dumps(summary, ensure_ascii=False))

    @staticmethod
    def describe(doc) -> dict:
        from features.obj_vehicle_context import context_snapshot, get_vehicle_context
        from features.obj_vehicle_references import find_references

        context = get_vehicle_context(doc)
        summary = {
            "document": doc.Name,
            "context": context_snapshot(context) if context is not None else None,
            "references": [],
            "wheels": [],
            "package_points": [],
        }
        for obj in find_references(doc):
            kind = getattr(obj, "AutomotiveType", "")
            if kind == "PackagePoint":
                summary["package_points"].append({
                    "name": obj.Name, "kind": obj.PointKind,
                    "x": obj.X.Value, "y": obj.Y.Value, "z": obj.Z.Value,
                })
            elif getattr(obj, "RefType", "") == "Wheel":
                center = obj.Shape.BoundBox.Center if not obj.Shape.isNull() else None
                summary["wheels"].append({
                    "name": obj.Name, "axle": obj.Axle, "side": obj.Side,
                    "center": [center.x, center.y, center.z] if center else None,
                })
            else:
                summary["references"].append({"name": obj.Name, "type": obj.RefType})
        return summary


def register() -> None:
    """Enregistre les outils d'architecture véhicule (idempotent)."""
    if not _CORE_OK:
        return
    entries = [
        (CreateVehicleContextCommand, ("vehicle", "architecture"),
         ({"command": "AUTO_CreateVehicleContext",
           "params": {"project_name": "Berline X", "wheelbase": 2800.0}},),
         ("un seul contexte par document",)),
        (UpdateVehicleContextCommand, ("vehicle", "architecture"),
         ({"command": "AUTO_UpdateVehicleContext", "params": {"wheelbase": 2900.0}},),
         ("repositionne les références liées au recompute",)),
        (CreateVehicleReferencesCommand, ("vehicle", "architecture", "reference"),
         ({"command": "AUTO_CreateVehicleReferences"},),
         ("requiert un VehicleContext existant",)),
        (CreateWheelReferencesCommand, ("vehicle", "architecture", "reference"),
         ({"command": "AUTO_CreateWheelReferences"},),
         ("géométrie simplifiée (cylindres), pas un design de roue",)),
        (CreateDriverHPointCommand, ("vehicle", "architecture", "ergonomics_mvp"),
         ({"command": "AUTO_CreateDriverHPoint"},
          {"command": "AUTO_CreateDriverHPoint", "params": {"x": 1350.0, "z": 560.0}},),
         ("position par défaut heuristique MVP, pas une valeur SAE validée",)),
        (CreateDriverHeelPointCommand, ("vehicle", "architecture", "ergonomics_mvp"),
         ({"command": "AUTO_CreateDriverHeelPoint"},),
         ("position par défaut heuristique MVP",)),
        (DescribeVehicleArchitectureCommand, ("vehicle", "architecture"),
         ({"command": "AUTO_DescribeVehicleArchitecture"},),
         ("lecture seule : le résumé JSON est dans RunReport.message",)),
        (CompareVehicleModelsCommand, ("vehicle", "architecture", "sync", "diagnostic"),
         ({"command": "AUTO_CompareVehicleModels"},),
         ("lecture seule : diagnostic JSON dans RunReport.message",)),
        (CreateVehicleContextFromLegacyCommand,
         ("vehicle", "architecture", "sync"),
         ({"command": "AUTO_CreateVehicleContextFromLegacyVehicle"},),
         ("requiert un AutomotiveVehicle ; refuse si un contexte existe "
          "(sauf overwrite_existing)",)),
        (SyncVehicleContextCommand, ("vehicle", "architecture", "sync"),
         ({"command": "AUTO_SyncVehicleContext", "params": {"direction": "auto"}},
          {"command": "AUTO_SyncVehicleContext",
           "params": {"direction": "context_to_legacy"}},),
         ("ne crée jamais d'AutomotiveVehicle ; direction=auto privilégie "
          "le modèle GUI comme source de vérité",)),
    ]
    for command_cls, tags, examples, risks in entries:
        if not command_registry.is_registered(command_cls.name):
            command_registry.register_headless(
                command_cls(), workbench=WORKBENCH, tags=tags,
                examples=examples, risks=risks,
            )


register()
