# -*- coding: utf-8 -*-
"""CommandAPI de la passerelle d'interopérabilité CAO (étape 21)."""
from __future__ import annotations
import json

try:
    from automotive_core import command_registry, errors
    from automotive_core.commands import BaseCommand, Result
    _CORE_OK = True
except ImportError:
    _CORE_OK = False

WORKBENCH = "Automotive"


class ListCADFormatsCommand(BaseCommand):
    name = "AUTO_ListCADFormats"
    description = "Matrice honnête des formats lisibles, optionnels et propriétaires"
    params_schema = {}
    def run(self, doc, sel=None, params=None):
        try:
            self.validate_params(params)
            from core.io.cad_import import format_catalog
            return Result(True, [], json.dumps({"formats": format_catalog()}, ensure_ascii=False))
        except Exception as exc: return Result(False, [], errors.handle(exc).message)


class ProbeCADFileCommand(BaseCommand):
    name = "AUTO_ProbeCADFile"
    description = "Détecte format, taille, empreinte et capacité sans importer"
    params_schema = {"path": {"type": "str", "default": ""},
                     "max_size_mb": {"type": "float", "default": 2048.0, "min": 0.001}}
    def run(self, doc, sel=None, params=None):
        try:
            values = self.validate_params(params)
            from core.io.cad_import import probe_cad_file
            return Result(True, [], json.dumps(probe_cad_file(
                values["path"], values["max_size_mb"]), ensure_ascii=False))
        except Exception as exc: return Result(False, [], errors.handle(exc).message)


class ImportCADFileCommand(BaseCommand):
    name = "AUTO_ImportCADFile"
    description = "Importe localement STEP/IGES/BREP/STL/OBJ/PLY avec provenance"
    transaction_label = "Importer fichier CAO"
    params_schema = {"path": {"type": "str", "default": ""},
                     "name": {"type": "str", "default": "ImportedCAD"},
                     "max_size_mb": {"type": "float", "default": 2048.0, "min": 0.001}}
    def validate_params(self, params):
        values = super().validate_params(params)
        from core.io.cad_import import probe_cad_file
        probe = probe_cad_file(values["path"], values["max_size_mb"])
        if not probe["importable"]:
            raise errors.UserInputError(
                "Format non importable : %s (%s)" % (probe["format"], probe["status"]))
        values["probe"] = probe
        return values
    def predict_created(self, params, sel): return [params["name"]]
    def dry_run_report(self, doc, params, sel):
        return {"would_create": [params["name"]], "would_modify": []}
    def build(self, doc, sel, params):
        from core.io.cad_import import import_cad_file
        return import_cad_file(doc, params["path"], params["name"], params["max_size_mb"])


class AuditImportedGeometryCommand(BaseCommand):
    name = "AUTO_AuditImportedGeometry"
    description = "Contrôle validité B-Rep/maillage et métriques — lecture seule"
    params_schema = {}
    def run(self, doc, sel=None, params=None):
        try:
            self.validate_params(params)
            if not sel or len(sel) != 1: raise errors.SelectionError("Un objet importé est requis")
            from core.io.cad_import import audit_imported_object
            return Result(True, [], json.dumps(audit_imported_object(sel[0][0]), ensure_ascii=False))
        except Exception as exc: return Result(False, [], errors.handle(exc).message)


def register():
    if not _CORE_OK: return
    for command, risks in (
        (ListCADFormatsCommand(), ("lecture seule",)),
        (ProbeCADFileCommand(), ("lit et hache un fichier local",)),
        (ImportCADFileCommand(), ("les formats propriétaires exigent un traducteur externe",
                                  "STEP/IGES peuvent perdre des métadonnées selon le traducteur")),
        (AuditImportedGeometryCommand(), ("lecture seule",)),
    ):
        if not command_registry.is_registered(command.name):
            command_registry.register_headless(command, workbench=WORKBENCH,
                tags=("io", "import", "interoperability"), risks=risks)
register()
