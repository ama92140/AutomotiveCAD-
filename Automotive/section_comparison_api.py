# -*- coding: utf-8 -*-
"""CommandAPI du benchmark de sections automobiles (étape 19)."""
from __future__ import annotations

import json

try:
    from automotive_core import command_registry, errors
    from automotive_core.commands import BaseCommand, Result
    _CORE_OK = True
except ImportError:
    _CORE_OK = False

WORKBENCH = "Automotive"
_CUT_PARAMS = {
    "axis": {"type": "str", "default": "X"},
    "position": {"type": "float", "default": 0.0},
    "plane_size": {"type": "float", "default": 10000.0, "min": 1.0},
    "samples": {"type": "int", "default": 600, "min": 20, "max": 5000},
}


class _CutCommand(BaseCommand):
    params_schema = _CUT_PARAMS
    target_count = 1

    def validate_params(self, params):
        values = super().validate_params(params)
        values["axis"] = values["axis"].upper().strip()
        if values["axis"] not in ("X", "Y", "Z"):
            raise errors.UserInputError("axis doit être X, Y ou Z")
        return values

    def check_targets(self, sel):
        if not sel or len(sel) != self.target_count:
            raise errors.SelectionError(
                "%s exige exactement %d objet(s) source" % (self.name, self.target_count))
        for obj, sub in sel:
            if sub:
                raise errors.SelectionError("Sélectionner les objets entiers, sans sous-élément")
            shape = getattr(obj, "Shape", None)
            if shape is None or getattr(shape, "isNull", lambda: True)():
                raise errors.SelectionError("L'objet %s ne porte pas de Shape valide" % obj.Name)


class ExtractSectionCommand(_CutCommand):
    name = "AUTO_ExtractSection"
    description = "Extrait une section persistante par un plan X/Y/Z"
    transaction_label = "Extraire section Automotive"
    target_count = 1
    predicted_created = ("AutomotiveSection",)

    def build(self, doc, sel, params):
        from core.geometry.section_extractor import SectionPlaneSpec, make_section_feature
        source = sel[0][0]
        spec = SectionPlaneSpec(params["axis"], params["position"], params["plane_size"])
        return make_section_feature("AutomotiveSection", source, spec, doc=doc)


class CompareSectionsCommand(_CutCommand):
    name = "AUTO_CompareSections"
    description = ("Coupe deux objets au même plan et persiste métriques, deltas "
                   "et distances symétriques")
    transaction_label = "Comparer sections Automotive"
    target_count = 2
    predicted_created = ("SectionComparison", "Section_Internal", "Section_Reference")

    def check_targets(self, sel):
        super().check_targets(sel)
        if sel[0][0] is sel[1][0]:
            raise errors.SelectionError("Les deux objets source doivent être différents")

    def build(self, doc, sel, params):
        from core.geometry.section_compare import build_section_comparison
        comparison, section_a, section_b, _result = build_section_comparison(
            doc, sel[0][0], sel[1][0], axis=params["axis"],
            position=params["position"], plane_size=params["plane_size"],
            samples=params["samples"])
        return [comparison, section_a, section_b]


class DescribeSectionComparisonCommand(BaseCommand):
    name = "AUTO_DescribeSectionComparison"
    description = "Retourne le résultat JSON persistant d'une comparaison — lecture seule"
    params_schema = {}

    def check_targets(self, sel):
        if not sel or len(sel) != 1:
            raise errors.SelectionError("Une comparaison de sections est requise")
        if str(getattr(sel[0][0], "AutomotiveType", "")) != "SectionComparison":
            raise errors.SelectionError("La cible n'est pas une comparaison de sections")

    def run(self, doc, sel=None, params=None):
        try:
            self.validate_params(params); self.check_targets(sel)
            from core.geometry.section_compare import result_from_comparison_object
            data = result_from_comparison_object(sel[0][0]).to_dict()
            return Result(True, [], json.dumps(data, ensure_ascii=False))
        except (errors.UserInputError, errors.SelectionError) as exc:
            return Result(False, [], errors.handle(exc).message)
        except Exception as exc:
            return Result(False, [], errors.handle(exc).message)


class ExportSectionComparisonReportCommand(BaseCommand):
    name = "AUTO_ExportSectionComparisonReport"
    description = "Exporte une comparaison persistante en JSON, HTML ou les deux"
    params_schema = {
        "format": {"type": "str", "default": "both"},
        "directory": {"type": "str", "default": ""},
    }

    def validate_params(self, params):
        values = super().validate_params(params)
        values["format"] = values["format"].lower().strip()
        if values["format"] not in ("json", "html", "both"):
            raise errors.UserInputError("format doit être json, html ou both")
        return values

    def check_targets(self, sel):
        if not sel or len(sel) != 1:
            raise errors.SelectionError("Une comparaison de sections est requise")
        if str(getattr(sel[0][0], "AutomotiveType", "")) != "SectionComparison":
            raise errors.SelectionError("La cible n'est pas une comparaison de sections")

    def run(self, doc, sel=None, params=None):
        try:
            values = self.validate_params(params); self.check_targets(sel)
            from core.geometry.section_compare import (
                result_from_comparison_object, write_html_report, write_json_report)
            result = result_from_comparison_object(sel[0][0])
            folder = values["directory"] or None
            paths = {}
            if values["format"] in ("json", "both"):
                paths["json"] = write_json_report(result, folder)
            if values["format"] in ("html", "both"):
                paths["html"] = write_html_report(result, folder)
            return Result(True, [], json.dumps(paths, ensure_ascii=False))
        except Exception as exc:
            return Result(False, [], errors.handle(exc).message)


def register():
    if not _CORE_OK: return
    entries = (
        (ExtractSectionCommand(), ("geometry", "section"),
         ("crée une géométrie de section persistante",)),
        (CompareSectionsCommand(), ("geometry", "section", "benchmark"),
         ("échantillonnage approximatif pour les distances",)),
        (DescribeSectionComparisonCommand(), ("section", "diagnostic"), ("lecture seule",)),
        (ExportSectionComparisonReportCommand(), ("section", "report"),
         ("écrit des fichiers locaux hors du document",)),
    )
    for command, tags, risks in entries:
        if not command_registry.is_registered(command.name):
            command_registry.register_headless(command, workbench=WORKBENCH,
                tags=tags, risks=risks)

register()
