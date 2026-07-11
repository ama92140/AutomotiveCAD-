# -*- coding: utf-8 -*-
"""CommandAPI de validation métier des sections (étape 20)."""
from __future__ import annotations
import json, os

import FreeCAD as App

try:
    from automotive_core import command_registry, errors
    from automotive_core.commands import BaseCommand, Result
    _CORE_OK = True
except ImportError:
    _CORE_OK = False

WORKBENCH = "Automotive"


class ListSectionZonesCommand(BaseCommand):
    name = "AUTO_ListSectionZones"
    description = "Liste les zones métier d'architecture latérale — lecture seule"
    params_schema = {}
    def run(self, doc, sel=None, params=None):
        try:
            self.validate_params(params)
            from core.geometry.section_validation import ZONES, ZONE_LABELS
            return Result(True, [], json.dumps(
                {"zones": [{"id": z, "label": ZONE_LABELS[z]} for z in ZONES]},
                ensure_ascii=False))
        except Exception as exc: return Result(False, [], errors.handle(exc).message)


class CreateSectionRuleSetCommand(BaseCommand):
    name = "AUTO_CreateSectionRuleSet"
    description = "Crée un jeu de règles de sections versionné et sourcé"
    transaction_label = "Créer règles métier de sections"
    params_schema = {
        "name": {"type": "str", "default": "SectionRuleSet"},
        "label": {"type": "str", "default": "Règles sections"},
        "source": {"type": "str", "default": ""},
        "version": {"type": "str", "default": "1"},
        "rules_json": {"type": "str", "default": ""},
    }
    def validate_params(self, params):
        values = super().validate_params(params)
        if not values["source"].strip(): raise errors.UserInputError("source requise")
        try:
            from core.geometry.section_validation import parse_rules
            values["rules"] = parse_rules(values["rules_json"])
        except ValueError as exc: raise errors.UserInputError(str(exc)) from exc
        return values
    def predict_created(self, params, sel): return [params["name"]]
    def build(self, doc, sel, params):
        from core.geometry.section_validation import make_section_rule_set
        return make_section_rule_set(doc, params["name"], params["label"],
            params["source"], params["version"], params["rules"])


class ValidateSectionAgainstRulesCommand(BaseCommand):
    name = "AUTO_ValidateSectionAgainstRules"
    description = "Évalue une comparaison avec un jeu de règles et persiste le verdict"
    transaction_label = "Valider section Automotive"
    params_schema = {"zone": {"type": "str", "default": "Bavolet"}}
    predicted_created = ("SectionValidation",)
    def validate_params(self, params):
        values = super().validate_params(params)
        from core.geometry.section_validation import ZONES
        if values["zone"] not in ZONES: raise errors.UserInputError("zone inconnue")
        return values
    def check_targets(self, sel):
        if not sel or len(sel) != 2:
            raise errors.SelectionError("Comparaison puis jeu de règles requis")
        if str(getattr(sel[0][0], "AutomotiveType", "")) != "SectionComparison":
            raise errors.SelectionError("Première cible : SectionComparison requis")
        if str(getattr(sel[1][0], "AutomotiveType", "")) != "SectionRuleSet":
            raise errors.SelectionError("Seconde cible : SectionRuleSet requis")
    def build(self, doc, sel, params):
        from core.geometry.section_validation import build_section_validation
        obj, _result = build_section_validation(doc, sel[0][0], sel[1][0], params["zone"])
        return obj


class DescribeSectionValidationCommand(BaseCommand):
    name = "AUTO_DescribeSectionValidation"
    description = "Retourne le verdict métier persistant — lecture seule"
    params_schema = {}
    def run(self, doc, sel=None, params=None):
        try:
            self.validate_params(params)
            if not sel or len(sel) != 1: raise errors.SelectionError("Une validation est requise")
            from core.geometry.section_validation import result_from_validation_object
            return Result(True, [], json.dumps(
                result_from_validation_object(sel[0][0]), ensure_ascii=False))
        except Exception as exc: return Result(False, [], errors.handle(exc).message)


class ExportSectionValidationReportCommand(BaseCommand):
    name = "AUTO_ExportSectionValidationReport"
    description = "Exporte un verdict de section en JSON, HTML ou les deux"
    params_schema = {"format": {"type": "str", "default": "both"},
                     "directory": {"type": "str", "default": ""}}
    def validate_params(self, params):
        values = super().validate_params(params); values["format"] = values["format"].lower()
        if values["format"] not in ("json", "html", "both"):
            raise errors.UserInputError("format doit être json, html ou both")
        return values
    def run(self, doc, sel=None, params=None):
        try:
            values = self.validate_params(params)
            if not sel or len(sel) != 1: raise errors.SelectionError("Une validation est requise")
            from core.geometry.section_validation import (
                result_from_validation_object, write_validation_html, write_validation_json)
            result = result_from_validation_object(sel[0][0])
            folder = values["directory"] or os.path.join(App.getUserAppDataDir(), "Automotive", "Reports")
            paths = {}
            if values["format"] in ("json", "both"): paths["json"] = write_validation_json(result, folder)
            if values["format"] in ("html", "both"): paths["html"] = write_validation_html(result, folder)
            return Result(True, [], json.dumps(paths, ensure_ascii=False))
        except Exception as exc: return Result(False, [], errors.handle(exc).message)


def register():
    if not _CORE_OK: return
    for command, tags, risks in (
        (ListSectionZonesCommand(), ("section", "diagnostic"), ("lecture seule",)),
        (CreateSectionRuleSetCommand(), ("section", "rules"), ("seuils internes non normatifs",)),
        (ValidateSectionAgainstRulesCommand(), ("section", "validation"), ("verdict dépend de la source déclarée",)),
        (DescribeSectionValidationCommand(), ("section", "diagnostic"), ("lecture seule",)),
        (ExportSectionValidationReportCommand(), ("section", "report"), ("écrit des fichiers locaux",)),
    ):
        if not command_registry.is_registered(command.name):
            command_registry.register_headless(command, workbench=WORKBENCH, tags=tags, risks=risks)
register()
