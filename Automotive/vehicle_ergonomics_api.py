# -*- coding: utf-8 -*-
"""Commandes ergonomie headless (étapes 8 à 10), exposées à CommandAPI/AgentBridge.

Sources de vérité (docs/adr/ADR-ergonomics-source-of-truth.md) :
- point H : AutomotiveVehicle.HxX/HxY/HxZ prioritaire ;
- point talon : heuristique MARQUÉE (aucune donnée talon dans ergo_data) ;
- mannequins : ressources externes placées sur le point H (repère ISO 4130).

Importé par automotive_api.py — idempotent, aucun import FreeCADGui.
"""

from __future__ import annotations

import json

try:
    from automotive_core import command_registry, errors
    from automotive_core.commands import BaseCommand, Result
    _CORE_OK = True
except ImportError:
    _CORE_OK = False

WORKBENCH = "Automotive"


class _ReadOnlyCommand(BaseCommand):
    """Commande lecture seule : aucune transaction, résumé JSON dans message."""

    params_schema = {}

    def summary(self, doc, params=None):
        raise NotImplementedError

    def run(self, doc, sel=None, params=None) -> Result:
        try:
            params = self.validate_params(params)
        except errors.UserInputError as exc:
            return Result(False, [], errors.handle(exc).message)
        if doc is None:
            return Result(False, [], errors.handle(errors.UserInputError(
                "Aucun document actif pour %s" % self.name)).message)
        try:
            data = self.summary(doc, params)
        except errors.AutomotiveError as exc:
            return Result(False, [], errors.handle(exc).message)
        except Exception as exc:  # frontière lecture seule
            return Result(False, [], errors.handle(exc).message)
        return Result(True, [], json.dumps(data, ensure_ascii=False))


# ---------------------------------------------------------------------------
# Audit / catalogue (lecture seule)
# ---------------------------------------------------------------------------

class AuditErgoDataCommand(_ReadOnlyCommand):
    name = "AUTO_AuditErgoData"
    description = ("Inventaire des ressources ergo_data réellement présentes "
                   "(mannequins, points de référence, volumes) — lecture seule")

    def summary(self, doc, params=None):
        from ergonomics.mannequin_catalog import list_mannequins, scan_ergo_data

        scan = scan_ergo_data()
        return {
            "root": scan["root"],
            "exists": scan["exists"],
            "mannequins": list_mannequins(),
            "refs_profiles": sorted(scan["refs"].keys()),
            "counts": {cat: sum(len(v) for v in scan[cat].values())
                       for cat in ("mannequins", "refs", "volumes")},
        }


class ListMannequinsCommand(_ReadOnlyCommand):
    name = "AUTO_ListMannequins"
    description = ("Liste les mannequins plaçables (fichiers corps importables "
                   "réellement présents) — lecture seule")

    def summary(self, doc, params=None):
        from ergonomics.mannequin_catalog import list_mannequins

        return {"mannequins": list_mannequins()}


# ---------------------------------------------------------------------------
# DriverErgonomics
# ---------------------------------------------------------------------------

class CreateDriverErgonomicsCommand(BaseCommand):
    name = "AUTO_CreateDriverErgonomics"
    description = ("Crée le nœud DriverErgonomics (liant contexte, véhicule, "
                   "point H, point talon) — un par document")
    transaction_label = "Créer ergonomie conducteur"
    predicted_created = ("DriverErgonomics",)
    params_schema = {
        "percentile": {"type": "str", "default": "H50"},
        "row": {"type": "int", "default": 1},
        "side": {"type": "str", "default": "driver"},
    }

    def build(self, doc, sel, params):
        from features.obj_vehicle_context import get_vehicle_context
        from features.vehicle_context_sync import find_automotive_vehicle
        from features.vehicle_ergonomics import (
            get_driver_ergonomics,
            make_driver_ergonomics,
        )

        if get_driver_ergonomics(doc) is not None:
            raise errors.UserInputError("Un DriverErgonomics existe déjà")
        context = get_vehicle_context(doc)
        vehicle = find_automotive_vehicle(doc)
        if context is None and vehicle is None:
            raise errors.UserInputError(
                "Ni VehicleContext ni AutomotiveVehicle — créer l'un des deux d'abord"
            )
        obj = make_driver_ergonomics(doc, context=context, vehicle=vehicle)
        if params["percentile"] in ("F05", "H50", "H95"):
            obj.Percentile = params["percentile"]
        obj.Row = params["row"]
        if params["side"] in ("driver", "passenger"):
            obj.Side = params["side"]
        obj.DataSource = "ergo_data + AutomotiveVehicle" if vehicle else "VehicleContext"
        return obj


# ---------------------------------------------------------------------------
# Point H
# ---------------------------------------------------------------------------

class CompareErgonomicReferencesCommand(_ReadOnlyCommand):
    name = "AUTO_CompareErgonomicReferences"
    description = ("Compare le point H véhicule (HxX/HxY/HxZ) et le "
                   "DriverHPoint de référence — lecture seule")
    params_schema = {"tolerance_mm": {"type": "float", "default": 0.1, "min": 0.0}}

    def summary(self, doc, params=None):
        from ergonomics.hpoint_calibration import compare_hpoints, find_driver_hpoint
        from features.vehicle_context_sync import find_automotive_vehicle

        tol = params["tolerance_mm"]
        return compare_hpoints(find_automotive_vehicle(doc),
                               find_driver_hpoint(doc), tolerance_mm=tol)


class SyncDriverHPointCommand(BaseCommand):
    name = "AUTO_SyncDriverHPoint"
    description = ("Synchronise le point H entre AutomotiveVehicle et "
                   "DriverHPoint. direction: auto | vehicle_to_reference | "
                   "reference_to_vehicle (auto = le véhicule fait foi)")
    transaction_label = "Synchroniser point H"
    params_schema = {
        "direction": {"type": "str", "default": "auto"},
        "tolerance_mm": {"type": "float", "default": 0.1, "min": 0.0},
        "overwrite": {"type": "bool", "default": False},
    }
    _DIRECTIONS = ("auto", "vehicle_to_reference", "reference_to_vehicle")

    def validate_params(self, params):
        out = super().validate_params(params)
        if out["direction"] not in self._DIRECTIONS:
            raise errors.UserInputError(
                "direction invalide : '%s' (attendu %s)"
                % (out["direction"], ", ".join(self._DIRECTIONS)))
        return out

    def _actors(self, doc):
        from ergonomics.hpoint_calibration import find_driver_hpoint
        from features.vehicle_context_sync import find_automotive_vehicle

        return find_automotive_vehicle(doc), find_driver_hpoint(doc)

    def dry_run_report(self, doc, params, sel):
        from ergonomics.hpoint_calibration import plan_hpoint_sync

        vehicle, driver = self._actors(doc)
        plan = plan_hpoint_sync(doc, vehicle, driver, direction=params["direction"],
                                tolerance_mm=params["tolerance_mm"])
        return {"would_create": plan["would_create"], "would_modify": plan["would_modify"]}

    def build(self, doc, sel, params):
        from ergonomics.hpoint_calibration import (
            resolve_hpoint_direction,
            sync_hpoint_from_vehicle,
            sync_vehicle_hpoint_from_reference,
        )
        from features.obj_vehicle_context import get_vehicle_context

        vehicle, driver = self._actors(doc)
        resolved = resolve_hpoint_direction(params["direction"], vehicle, driver)
        if resolved.startswith("error"):
            raise errors.UserInputError("Sync point H impossible : %s" % resolved)
        if resolved == "noop":
            errors.info("[Automotive] Point H : rien à synchroniser")
            return []
        if resolved == "vehicle_to_reference":
            return sync_hpoint_from_vehicle(doc, vehicle, driver,
                                            context=get_vehicle_context(doc))
        return sync_vehicle_hpoint_from_reference(doc, vehicle, driver)


# ---------------------------------------------------------------------------
# Point talon
# ---------------------------------------------------------------------------

class ComputeDriverHeelPointCommand(_ReadOnlyCommand):
    name = "AUTO_ComputeDriverHeelPoint"
    description = ("Calcule le point talon depuis le point H (HEURISTIQUE "
                   "marquée : aucune donnée talon dans ergo_data) — lecture seule")

    def summary(self, doc, params=None):
        from ergonomics.heel_point import compute_driver_heel_point
        from ergonomics.hpoint_calibration import (
            find_driver_hpoint,
            find_legacy_hpoint,
            hpoint_of,
        )
        from features.vehicle_context_sync import find_automotive_vehicle

        vehicle = find_automotive_vehicle(doc)
        hpoint = find_legacy_hpoint(vehicle) or hpoint_of(find_driver_hpoint(doc))
        if hpoint is None:
            raise errors.UserInputError(
                "Aucun point H disponible (véhicule ou DriverHPoint requis)")
        return compute_driver_heel_point(hpoint, vehicle=vehicle)


class SyncDriverHeelPointCommand(BaseCommand):
    name = "AUTO_SyncDriverHeelPoint"
    description = ("Crée/met à jour le DriverHeelPoint depuis le point H "
                   "(heuristique marquée). x/y/z surchargent la valeur calculée")
    transaction_label = "Synchroniser point talon"
    predicted_modified = ("DriverHeelPoint",)
    # x/y/z sont OPTIONNELS (surchargent la valeur heuristique calculée) —
    # validation manuelle dans validate_params (pas de défaut imposé).
    params_schema = {
        "x": {"type": "float", "optional": True},
        "y": {"type": "float", "optional": True},
        "z": {"type": "float", "optional": True},
    }

    def validate_params(self, params):
        # x/y/z optionnels : on n'impose aucune valeur par défaut.
        params = dict(params or {})
        allowed = {"x", "y", "z"}
        unknown = set(params) - allowed
        if unknown:
            raise errors.UserInputError(
                "Paramètre(s) inconnu(s) : %s" % ", ".join(sorted(unknown)))
        out = {}
        for key in allowed:
            if key in params and params[key] is not None:
                try:
                    out[key] = float(params[key])
                except (TypeError, ValueError) as exc:
                    raise errors.UserInputError(
                        "Paramètre '%s' invalide" % key) from exc
        return out

    def _heel_values(self, doc, params):
        from ergonomics.heel_point import compute_driver_heel_point
        from ergonomics.hpoint_calibration import (
            find_driver_hpoint,
            find_legacy_hpoint,
            hpoint_of,
        )
        from features.vehicle_context_sync import find_automotive_vehicle

        vehicle = find_automotive_vehicle(doc)
        hpoint = find_legacy_hpoint(vehicle) or hpoint_of(find_driver_hpoint(doc))
        if hpoint is None:
            raise errors.UserInputError("Aucun point H disponible")
        computed = compute_driver_heel_point(hpoint, vehicle=vehicle)
        pt = list(computed["point"])
        for i, key in enumerate(("x", "y", "z")):
            if key in params:
                pt[i] = params[key]
        return pt, computed

    def dry_run_report(self, doc, params, sel):
        from features.obj_vehicle_references import find_references

        existing = [o for o in find_references(doc, ["HeelPoint"])]
        if existing:
            return {"would_create": [], "would_modify": [existing[0].Name]}
        return {"would_create": ["DriverHeelPoint"], "would_modify": []}

    def build(self, doc, sel, params):
        from features.obj_vehicle_context import get_vehicle_context
        from features.obj_vehicle_references import find_references, make_package_point

        pt, computed = self._heel_values(doc, params)
        heuristic = computed["is_heuristic"] and not params

        existing = find_references(doc, ["HeelPoint"])
        if existing:
            obj = existing[0]
            obj.X, obj.Y, obj.Z = pt
            return obj
        context = get_vehicle_context(doc)
        if context is None:
            raise errors.UserInputError(
                "DriverHeelPoint absent et aucun VehicleContext pour le créer")
        obj = make_package_point(doc, context, "HeelPoint", *pt)
        # traçabilité de la source sur DriverErgonomics si présent
        from features.vehicle_ergonomics import get_driver_ergonomics

        ergo = get_driver_ergonomics(doc)
        if ergo is not None:
            ergo.HeelPointSource = "USER" if params else "HEURISTIC"
            ergo.IsHeelPointHeuristic = bool(heuristic)
        return obj


# ---------------------------------------------------------------------------
# Mannequins
# ---------------------------------------------------------------------------

class PlaceMannequinCommand(BaseCommand):
    name = "AUTO_PlaceMannequin"
    description = ("Importe et place un mannequin STEP sur le point H "
                   "(repère ISO 4130). Le mannequin suit le point H au recompute")
    transaction_label = "Placer mannequin"
    params_schema = {
        "resource_id": {"type": "str", "default": ""},
        "row": {"type": "int", "default": 1},
        "side": {"type": "str", "default": "driver"},
        "use_hpoint": {"type": "bool", "default": True},
        "replace_existing": {"type": "bool", "default": False},
    }

    def predict_created(self, params, sel):
        return ["Mannequin"]

    def build(self, doc, sel, params):
        from ergonomics.hpoint_calibration import find_driver_hpoint
        from ergonomics.mannequin_catalog import (
            describe_mannequin,
            load_mannequin_shape,
        )
        from features.vehicle_ergonomics import (
            find_mannequin_instances,
            get_driver_ergonomics,
            make_mannequin_instance,
        )

        resource_id = params["resource_id"]
        if not resource_id:
            raise errors.UserInputError(
                "resource_id requis (voir AUTO_ListMannequins)")
        meta = describe_mannequin(resource_id)  # lève si inconnu

        existing = find_mannequin_instances(doc, resource_id)
        if existing and not params["replace_existing"]:
            raise errors.UserInputError(
                "Mannequin '%s' déjà placé (replace_existing=true pour remplacer)"
                % resource_id)

        reference = find_driver_hpoint(doc) if params["use_hpoint"] else None
        if params["use_hpoint"] and reference is None:
            raise errors.UserInputError(
                "use_hpoint=true mais aucun DriverHPoint (créer/synchroniser d'abord)")

        shape = load_mannequin_shape(resource_id)  # lève ImportExportError si KO

        for obj in existing:  # remplacement : retirer les anciens
            doc.removeObject(obj.Name)

        instance = make_mannequin_instance(
            doc, resource_id=resource_id, resource_path=meta["path"],
            shape=shape, reference_point=reference,
            percentile=meta["profile"], row=params["row"], side=params["side"],
            ergonomics=get_driver_ergonomics(doc),
        )
        return instance


# ---------------------------------------------------------------------------
# Géométrie de référence ergonomique (étape 9)
# ---------------------------------------------------------------------------

class DescribeErgoReferenceGeometryCommand(_ReadOnlyCommand):
    name = "AUTO_DescribeErgoReferenceGeometry"
    description = ("Inventorie la relation de confort Hx, les points œil/sommet "
                   "de tête RG1/RG2 et l'enveloppe tête H95 — lecture seule")

    def summary(self, doc, params=None):
        from ergonomics.comfort_relation import describe_comfort_relation
        from ergonomics.vision import available_eye_points, describe_head_curve

        warnings = []
        try:
            comfort = describe_comfort_relation()
        except errors.AutomotiveError as exc:
            comfort = None
            warnings.append(str(exc))
        try:
            head = describe_head_curve()
        except errors.AutomotiveError as exc:
            head = None
            warnings.append(str(exc))
        points = available_eye_points()
        return {
            "status": "COMPLETE" if comfort and head and points else "PARTIAL",
            "comfort_relation": comfort,
            "reference_points": points,
            "head_envelope_h95": head,
            "warnings": warnings,
            "disclaimer": ("géométries de référence locales ; aucune conformité "
                           "SAE/réglementaire affirmée"),
        }


class EvaluateHPointComfortCommand(_ReadOnlyCommand):
    name = "AUTO_EvaluateHPointComfort"
    description = ("Projette le point H sur la relation de confort Hx réelle — "
                   "diagnostic géométrique, repère talon hypothétique non certifié")
    params_schema = {
        "tolerance_mm": {"type": "float", "default": 5.0, "min": 0.0},
        "near_tolerance_mm": {"type": "float", "default": 25.0, "min": 0.0},
    }

    def validate_params(self, params):
        out = super().validate_params(params)
        if out["near_tolerance_mm"] < out["tolerance_mm"]:
            raise errors.UserInputError(
                "near_tolerance_mm doit être >= tolerance_mm")
        return out

    def summary(self, doc, params=None):
        from ergonomics.comfort_relation import (
            evaluate_hpoint_comfort,
            hpoint_relation_coords,
        )
        from ergonomics.hpoint_calibration import (
            find_driver_hpoint,
            find_legacy_hpoint,
            hpoint_of,
        )
        from features.obj_vehicle_references import find_references
        from features.vehicle_context_sync import find_automotive_vehicle
        from features.vehicle_ergonomics import get_driver_ergonomics

        vehicle = find_automotive_vehicle(doc)
        hpoint = find_legacy_hpoint(vehicle) or hpoint_of(find_driver_hpoint(doc))
        heels = find_references(doc, ["HeelPoint"])
        heel = ([heels[0].X.Value, heels[0].Y.Value, heels[0].Z.Value]
                if heels else None)
        if hpoint is None or heel is None:
            result = evaluate_hpoint_comfort(
                None, tolerance_mm=params["tolerance_mm"],
                near_tolerance_mm=params["near_tolerance_mm"])
            if hpoint is None:
                result["warnings"].append("point H absolu manquant")
            if heel is None:
                result["warnings"].append("point talon absolu manquant")
        else:
            rel = hpoint_relation_coords(hpoint, heel)
            result = evaluate_hpoint_comfort(
                rel, tolerance_mm=params["tolerance_mm"],
                near_tolerance_mm=params["near_tolerance_mm"])
            result["relation_coordinates"] = rel
        ergo = get_driver_ergonomics(doc)
        heuristic = bool(getattr(ergo, "IsHeelPointHeuristic", True)) if ergo else True
        if heuristic:
            result["warnings"].append(
                "point talon heuristique : le résultat ne vaut pas calibration")
        result["absolute_hpoint"] = hpoint
        result["absolute_heel_point"] = heel
        result["heel_is_heuristic"] = heuristic
        result["disclaimer"] = ("diagnostic géométrique sur une interprétation de repère "
                                "documentée mais non certifiée")
        return result


class CreateErgoReferencePointCommand(BaseCommand):
    name = "AUTO_CreateErgoReferencePoint"
    description = ("Crée un point œil ou sommet de tête depuis l'offset STEP réel "
                   "RG1/RG2 ; le point suit DriverHPoint")
    transaction_label = "Créer point ergonomique de référence"
    params_schema = {
        "profile": {"type": "str", "default": None},
        "rg": {"type": "int", "default": None},
        "kind": {"type": "str", "default": None},
        "replace_existing": {"type": "bool", "default": False},
    }

    def validate_params(self, params):
        out = super().validate_params(params)
        if out["profile"] not in ("F05", "H50", "H95"):
            raise errors.UserInputError("profile attendu : F05, H50 ou H95")
        if out["rg"] not in (1, 2):
            raise errors.UserInputError("rg attendu : 1 ou 2")
        if out["kind"] not in ("Oeil", "SommetTete"):
            raise errors.UserInputError("kind attendu : Oeil ou SommetTete")
        return out

    def predict_created(self, params, sel):
        token = "Eye" if params["kind"] == "Oeil" else "HeadTop"
        return ["Ergo%s_%s_RG%d" % (token, params["profile"], params["rg"])]

    def dry_run_report(self, doc, params, sel):
        from features.vehicle_ergonomics import find_ergo_offset_points

        existing = find_ergo_offset_points(
            doc, params["profile"], params["rg"], params["kind"])
        if existing and params["replace_existing"]:
            return {"would_create": self.predict_created(params, sel),
                    "would_modify": [o.Name for o in existing]}
        if existing:
            raise errors.UserInputError("Ce point ergonomique existe déjà")
        return {"would_create": self.predict_created(params, sel), "would_modify": []}

    def build(self, doc, sel, params):
        from ergonomics.hpoint_calibration import find_driver_hpoint
        from ergonomics.vision import eye_offset
        from features.vehicle_ergonomics import (
            find_ergo_offset_points,
            make_ergo_offset_point,
        )

        reference = find_driver_hpoint(doc)
        if reference is None:
            raise errors.UserInputError(
                "Aucun DriverHPoint — synchroniser le point H d'abord")
        existing = find_ergo_offset_points(
            doc, params["profile"], params["rg"], params["kind"])
        if existing and not params["replace_existing"]:
            raise errors.UserInputError("Ce point ergonomique existe déjà")
        for obj in existing:
            doc.removeObject(obj.Name)
        entry = eye_offset(params["profile"], params["rg"], params["kind"])
        return make_ergo_offset_point(doc, reference, entry)


class PlaceH95HeadEnvelopeCommand(BaseCommand):
    name = "AUTO_PlaceH95HeadEnvelope"
    description = ("Place le filaire tête H95 réel sur DriverHPoint ; "
                   "géométrie de référence, pas un volume réglementaire")
    transaction_label = "Placer enveloppe tête H95"
    predicted_created = ("H95HeadEnvelope",)
    params_schema = {
        "replace_existing": {"type": "bool", "default": False},
    }

    def dry_run_report(self, doc, params, sel):
        from features.vehicle_ergonomics import find_ergo_reference_shapes

        existing = find_ergo_reference_shapes(doc, "HeadEnvelope")
        if existing and not params["replace_existing"]:
            raise errors.UserInputError("L'enveloppe tête H95 existe déjà")
        return {"would_create": ["H95HeadEnvelope"],
                "would_modify": [o.Name for o in existing]}

    def build(self, doc, sel, params):
        from ergonomics.hpoint_calibration import find_driver_hpoint
        from ergonomics.vision import HEAD_CURVE_FILE, load_head_curve
        from features.vehicle_ergonomics import (
            find_ergo_reference_shapes,
            make_head_envelope,
        )

        reference = find_driver_hpoint(doc)
        if reference is None:
            raise errors.UserInputError(
                "Aucun DriverHPoint — synchroniser le point H d'abord")
        existing = find_ergo_reference_shapes(doc, "HeadEnvelope")
        if existing and not params["replace_existing"]:
            raise errors.UserInputError("L'enveloppe tête H95 existe déjà")
        for obj in existing:
            doc.removeObject(obj.Name)
        return make_head_envelope(
            doc, reference, load_head_curve(), HEAD_CURVE_FILE.replace("\\", "/"))


class CreateVisionLineCommand(BaseCommand):
    name = "AUTO_CreateVisionLine"
    description = ("Crée une ligne sagittale depuis un point œil sélectionné ; "
                   "angle utilisateur obligatoire, aucune valeur normative")
    transaction_label = "Créer ligne de vision"
    params_schema = {
        "angle_down_deg": {"type": "float", "default": None,
                           "min": -90.0, "max": 90.0},
        "length_mm": {"type": "float", "default": 5000.0, "min": 1.0},
        "replace_existing": {"type": "bool", "default": False},
    }

    def check_targets(self, sel):
        if not sel or len(sel) != 1:
            raise errors.SelectionError(
                "AUTO_CreateVisionLine requiert exactement un point œil cible")
        eye = sel[0][0]
        if (getattr(eye, "AutomotiveType", "") != "ErgoOffsetPoint"
                or getattr(eye, "PointKind", "") != "Oeil"):
            raise errors.SelectionError("La cible doit être un ErgoOffsetPoint de type Oeil")

    def predict_created(self, params, sel):
        if not sel:
            return ["VisionLine"]
        return ["VisionLine_%s" % sel[0][0].Name]

    def dry_run_report(self, doc, params, sel):
        from features.vehicle_ergonomics import find_vision_lines

        eye = sel[0][0]
        existing = [o for o in find_vision_lines(doc) if o.EyePoint == eye]
        if existing and not params["replace_existing"]:
            raise errors.UserInputError("Une ligne de vision existe déjà pour ce point œil")
        return {"would_create": self.predict_created(params, sel),
                "would_modify": [o.Name for o in existing]}

    def build(self, doc, sel, params):
        from features.vehicle_ergonomics import find_vision_lines, make_vision_line

        eye = sel[0][0]
        existing = [o for o in find_vision_lines(doc) if o.EyePoint == eye]
        if existing and not params["replace_existing"]:
            raise errors.UserInputError("Une ligne de vision existe déjà pour ce point œil")
        for obj in existing:
            doc.removeObject(obj.Name)
        return make_vision_line(
            doc, eye, params["angle_down_deg"], params["length_mm"])


# ---------------------------------------------------------------------------
# Bilan et export traçable (étape 10)
# ---------------------------------------------------------------------------

class BuildErgonomicsReportCommand(_ReadOnlyCommand):
    name = "AUTO_BuildErgonomicsReport"
    description = ("Construit le bilan ergonomique JSON complet sans modifier "
                   "le document — aucune conformité normative affirmée")

    def summary(self, doc, params=None):
        from ergonomics.reporting import build_ergonomics_report

        return build_ergonomics_report(doc)


class ExportErgonomicsReportCommand(_ReadOnlyCommand):
    name = "AUTO_ExportErgonomicsReport"
    description = ("Exporte le bilan ergonomique en JSON + HTML dans le dossier "
                   "demandé ; aucune transaction document")
    params_schema = {
        "folder": {"type": "str", "default": ""},
        "basename": {"type": "str", "default": ""},
    }

    def summary(self, doc, params=None):
        from ergonomics.reporting import build_ergonomics_report, write_report_bundle

        report = build_ergonomics_report(doc)
        paths = write_report_bundle(
            report, folder=params["folder"] or None,
            basename=params["basename"] or None)
        return {
            "status": "EXPORTED",
            "report_status": report["status"],
            "normative_status": report["normative_status"],
            "schema": report["schema"],
            "schema_version": report["schema_version"],
            "files": paths,
            "disclaimer": report["disclaimer"],
        }


# ---------------------------------------------------------------------------
# Description / validation (lecture seule)
# ---------------------------------------------------------------------------

class DescribeErgonomicsCommand(_ReadOnlyCommand):
    name = "AUTO_DescribeErgonomics"
    description = "Résumé JSON de l'ergonomie du document — lecture seule"

    def summary(self, doc, params=None):
        from ergonomics.hpoint_calibration import (
            find_driver_hpoint,
            find_legacy_hpoint,
            hpoint_of,
        )
        from features.vehicle_context_sync import find_automotive_vehicle
        from features.vehicle_ergonomics import (
            find_ergo_offset_points,
            find_ergo_reference_shapes,
            find_mannequin_instances,
            find_vision_lines,
            get_driver_ergonomics,
        )
        from features.obj_vehicle_references import find_references

        ergo = get_driver_ergonomics(doc)
        heel = find_references(doc, ["HeelPoint"])
        return {
            "document": doc.Name,
            "has_driver_ergonomics": ergo is not None,
            "percentile": getattr(ergo, "Percentile", None) if ergo else None,
            "legacy_hpoint": find_legacy_hpoint(find_automotive_vehicle(doc)),
            "reference_hpoint": hpoint_of(find_driver_hpoint(doc)),
            "heel_point": [heel[0].X.Value, heel[0].Y.Value, heel[0].Z.Value] if heel else None,
            "heel_is_heuristic": bool(getattr(ergo, "IsHeelPointHeuristic", True)) if ergo else None,
            "mannequins": [
                {"name": m.Name, "resource_id": m.ResourceId,
                 "placement": list(m.Placement.Base)}
                for m in find_mannequin_instances(doc)
            ],
            "reference_points": [
                {"name": p.Name, "kind": p.PointKind, "profile": p.Percentile,
                 "rg": p.RG, "source_file": p.DataFile}
                for p in find_ergo_offset_points(doc)
            ],
            "vision_lines": [
                {"name": line.Name, "eye_point": line.EyePoint.Name,
                 "angle_down_deg": line.AngleDownDeg,
                 "length_mm": line.Length.Value}
                for line in find_vision_lines(doc)
            ],
            "head_envelopes": [
                {"name": shape.Name, "profile": shape.Percentile,
                 "source_file": shape.DataFile}
                for shape in find_ergo_reference_shapes(doc, "HeadEnvelope")
            ],
        }


class ValidateErgonomicsCommand(_ReadOnlyCommand):
    name = "AUTO_ValidateErgonomics"
    description = ("Validation ergonomique MVP limitée aux données disponibles "
                   "— lecture seule (n'affirme aucune conformité normative)")

    def summary(self, doc, params=None):
        from ergonomics.hpoint_calibration import (
            find_driver_hpoint,
            find_legacy_hpoint,
            hpoint_of,
        )
        from features.vehicle_context_sync import find_automotive_vehicle
        from features.vehicle_ergonomics import (
            find_mannequin_instances,
            get_driver_ergonomics,
        )
        from features.obj_vehicle_references import find_references

        checks, missing, warnings = [], [], []
        ergo = get_driver_ergonomics(doc)
        vehicle = find_automotive_vehicle(doc)
        legacy = find_legacy_hpoint(vehicle)
        reference = hpoint_of(find_driver_hpoint(doc))
        heel = find_references(doc, ["HeelPoint"])
        mannequins = find_mannequin_instances(doc)

        if legacy is not None:
            checks.append({"check": "hpoint_source", "ok": True,
                           "detail": "point H véhicule présent (HxX/HxY/HxZ)"})
        elif reference is not None:
            checks.append({"check": "hpoint_source", "ok": True,
                           "detail": "point H de référence présent"})
        else:
            missing.append("aucun point H")
        if legacy is not None and reference is not None:
            dist = sum((a - b) ** 2 for a, b in zip(legacy, reference)) ** 0.5
            ok = dist <= 0.1
            checks.append({"check": "hpoint_consistency", "ok": ok,
                           "detail": "écart %.3f mm" % dist})
            if not ok:
                warnings.append("point H véhicule et référence divergents")
        if heel:
            checks.append({"check": "heel_present", "ok": True,
                           "detail": "point talon présent (heuristique : voir DriverErgonomics)"})
            warnings.append("point talon HEURISTIQUE (aucune donnée talon calibrée)")
        else:
            missing.append("point talon")
        if mannequins:
            checks.append({"check": "mannequin_placed", "ok": True,
                           "detail": "%d mannequin(s) placé(s)" % len(mannequins)})
        else:
            missing.append("aucun mannequin placé")

        if missing and not checks:
            status = "INCOMPLETE"
        elif any(not c["ok"] for c in checks):
            status = "INVALID"
        elif warnings or missing:
            status = "WARNING"
        else:
            status = "VALID"
        return {
            "status": status,
            "hpoint": {"legacy": legacy, "reference": reference},
            "heel_point": [heel[0].X.Value, heel[0].Y.Value, heel[0].Z.Value] if heel else None,
            "mannequin": [m.ResourceId for m in mannequins],
            "vehicle_context": bool(getattr(ergo, "VehicleContext", None)) if ergo else False,
            "checks": checks,
            "missing_data": missing,
            "warnings": warnings,
            "tolerances": {"hpoint_mm": 0.1},
            "disclaimer": ("validation MVP limitée aux données locales ; "
                           "aucune conformité SAE/réglementaire affirmée"),
        }


def register() -> None:
    if not _CORE_OK:
        return
    entries = [
        (AuditErgoDataCommand, ("ergonomics", "diagnostic"),
         ({"command": "AUTO_AuditErgoData"},),
         ("lecture seule : reflète les fichiers réellement présents",)),
        (ListMannequinsCommand, ("ergonomics", "mannequin", "diagnostic"),
         ({"command": "AUTO_ListMannequins"},), ()),
        (CreateDriverErgonomicsCommand, ("ergonomics", "vehicle"),
         ({"command": "AUTO_CreateDriverErgonomics",
           "params": {"percentile": "H50", "row": 1, "side": "driver"}},),
         ("requiert un VehicleContext ou un AutomotiveVehicle",)),
        (CompareErgonomicReferencesCommand,
         ("ergonomics", "hpoint", "diagnostic"),
         ({"command": "AUTO_CompareErgonomicReferences"},),
         ("lecture seule",)),
        (SyncDriverHPointCommand, ("ergonomics", "hpoint", "calibration"),
         ({"command": "AUTO_SyncDriverHPoint", "params": {"direction": "auto"}},),
         ("auto : le point H véhicule fait foi",)),
        (ComputeDriverHeelPointCommand, ("ergonomics", "heel", "diagnostic"),
         ({"command": "AUTO_ComputeDriverHeelPoint"},),
         ("HEURISTIQUE : aucune donnée talon calibrée dans ergo_data",)),
        (SyncDriverHeelPointCommand, ("ergonomics", "heel"),
         ({"command": "AUTO_SyncDriverHeelPoint"},
          {"command": "AUTO_SyncDriverHeelPoint", "params": {"z": 150.0}},),
         ("point talon heuristique sauf si x/y/z fournis (valeur utilisateur)",)),
        (PlaceMannequinCommand, ("ergonomics", "mannequin", "vehicle"),
         ({"command": "AUTO_PlaceMannequin",
           "params": {"resource_id": "H50/Mannequin_50_pct", "use_hpoint": True}},),
         ("nécessite un DriverHPoint si use_hpoint=true ; ressource doit exister",)),
        (DescribeErgoReferenceGeometryCommand,
         ("ergonomics", "diagnostic", "reference"),
         ({"command": "AUTO_DescribeErgoReferenceGeometry"},),
         ("lecture seule ; aucune conformité normative",)),
        (EvaluateHPointComfortCommand,
         ("ergonomics", "hpoint", "comfort", "diagnostic"),
         ({"command": "AUTO_EvaluateHPointComfort",
           "params": {"tolerance_mm": 5.0, "near_tolerance_mm": 25.0}},),
         ("repère relation interprété mais non certifié",
          "point talon potentiellement heuristique",)),
        (CreateErgoReferencePointCommand,
         ("ergonomics", "vision", "reference"),
         ({"command": "AUTO_CreateErgoReferencePoint",
           "params": {"profile": "H50", "rg": 2, "kind": "Oeil"}},),
         ("offset lu dans ergo_data ; DriverHPoint requis",)),
        (PlaceH95HeadEnvelopeCommand,
         ("ergonomics", "vision", "reference"),
         ({"command": "AUTO_PlaceH95HeadEnvelope"},),
         ("filaire H95 réel ; pas un volume réglementaire",)),
        (CreateVisionLineCommand,
         ("ergonomics", "vision"),
         ({"command": "AUTO_CreateVisionLine",
           "params": {"angle_down_deg": 0.0, "length_mm": 5000.0},
           "targets": ["ErgoEye_H50_RG2"]},),
         ("angle_down_deg est une entrée utilisateur, jamais une norme",)),
        (BuildErgonomicsReportCommand,
         ("ergonomics", "report", "diagnostic"),
         ({"command": "AUTO_BuildErgonomicsReport"},),
         ("lecture seule ; normative_status reste NOT_ASSESSED",)),
        (ExportErgonomicsReportCommand,
         ("ergonomics", "report", "export"),
         ({"command": "AUTO_ExportErgonomicsReport",
           "params": {"folder": "", "basename": ""}},),
         ("écrit deux fichiers externes JSON/HTML ; ne modifie pas le document",
          "aucun PDF sans moteur vérifié",)),
        (DescribeErgonomicsCommand, ("ergonomics", "diagnostic"),
         ({"command": "AUTO_DescribeErgonomics"},),
         ("lecture seule",)),
        (ValidateErgonomicsCommand, ("ergonomics", "calibration", "diagnostic"),
         ({"command": "AUTO_ValidateErgonomics"},),
         ("MVP : n'affirme aucune conformité normative",)),
    ]
    for command_cls, tags, examples, risks in entries:
        if not command_registry.is_registered(command_cls.name):
            targets_schema = ({"eye_point": "exactement un ErgoOffsetPoint de type Oeil"}
                              if command_cls is CreateVisionLineCommand else {})
            command_registry.register_headless(
                command_cls(), workbench=WORKBENCH, tags=tags,
                targets_schema=targets_schema, examples=examples, risks=risks)


register()
