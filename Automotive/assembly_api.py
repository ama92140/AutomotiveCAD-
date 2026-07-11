# -*- coding: utf-8 -*-
"""CommandAPI des assemblages industriels (étape 18)."""
from __future__ import annotations

import json

try:
    from automotive_core import command_registry, errors
    from automotive_core.commands import BaseCommand, Result
    _CORE_OK = True
except ImportError:
    _CORE_OK = False

WORKBENCH = "Automotive"


def _object(doc, name, label):
    obj = doc.getObject(name)
    if obj is None:
        raise errors.UserInputError("%s introuvable : %s" % (label, name))
    return obj


class CreateAssemblyCommand(BaseCommand):
    name = "AUTO_CreateAssembly"
    description = "Crée un assemblage ou sous-assemblage App::Part"
    transaction_label = "Créer assemblage"
    params_schema = {
        "name": {"type": "str", "default": "Assembly"},
        "label": {"type": "str", "default": "Assembly"},
        "part_number": {"type": "str", "default": ""},
        "revision": {"type": "str", "default": "A"},
        "parent": {"type": "str", "default": ""},
    }
    def predict_created(self, params, sel): return [params["name"]]
    def build(self, doc, sel, params):
        from features.assembly import make_assembly
        obj = make_assembly(doc, params["name"], params["label"],
                            params["part_number"], params["revision"])
        if params["parent"]:
            _object(doc, params["parent"], "Assemblage parent").addObject(obj)
        return obj


class CreateAssemblyInstanceCommand(BaseCommand):
    name = "AUTO_CreateAssemblyInstance"
    description = "Crée une occurrence légère App::Link dans un assemblage"
    transaction_label = "Créer occurrence assemblage"
    params_schema = {
        "source": {"type": "str", "default": ""},
        "parent": {"type": "str", "default": ""},
        "name": {"type": "str", "default": "Instance"},
        "quantity": {"type": "int", "default": 1, "min": 1},
        "mass_kg": {"type": "float", "default": 0.0, "min": 0.0},
        "x": {"type": "float", "default": 0.0}, "y": {"type": "float", "default": 0.0},
        "z": {"type": "float", "default": 0.0},
    }
    def predict_created(self, params, sel): return [params["name"]]
    def build(self, doc, sel, params):
        from features.assembly import make_instance
        return make_instance(doc, _object(doc, params["source"], "Source"),
            _object(doc, params["parent"], "Assemblage parent"), params["name"],
            params["quantity"], params["mass_kg"], params["x"], params["y"], params["z"])


class CreateAssemblyConstraintCommand(BaseCommand):
    name = "AUTO_CreateAssemblyConstraint"
    description = "Crée une contrainte d'assemblage persistante et déclarative"
    transaction_label = "Créer contrainte assemblage"
    params_schema = {
        "first": {"type": "str", "default": ""}, "second": {"type": "str", "default": ""},
        "parent": {"type": "str", "default": ""}, "kind": {"type": "str", "default": "Fixed"},
        "offset_mm": {"type": "float", "default": 0.0},
        "angle_deg": {"type": "float", "default": 0.0},
        "name": {"type": "str", "default": "AssemblyConstraint"},
    }
    def predict_created(self, params, sel): return [params["name"]]
    def build(self, doc, sel, params):
        from features.assembly import make_constraint
        second = _object(doc, params["second"], "Seconde occurrence") if params["second"] else None
        parent = _object(doc, params["parent"], "Assemblage parent") if params["parent"] else None
        return make_constraint(doc, _object(doc, params["first"], "Première occurrence"),
            second, params["kind"], parent, params["offset_mm"], params["angle_deg"], params["name"])


class SetAssemblyConfigurationCommand(BaseCommand):
    name = "AUTO_SetAssemblyConfiguration"
    description = "Active une configuration et applique ses suppressions d'occurrences"
    transaction_label = "Changer configuration assemblage"
    params_schema = {"assembly": {"type": "str", "default": ""},
                     "configuration": {"type": "str", "default": "Default"}}
    def build(self, doc, sel, params):
        from features.assembly import apply_configuration
        assembly = _object(doc, params["assembly"], "Assemblage")
        apply_configuration(assembly, params["configuration"])
        return assembly


class DescribeAssemblyCommand(BaseCommand):
    name = "AUTO_DescribeAssembly"
    description = "BOM récursive, masse/CdG/inertie et audit structurel en lecture seule"
    params_schema = {"assembly": {"type": "str", "default": ""}}
    def run(self, doc, sel=None, params=None):
        try:
            values = self.validate_params(params)
            from features.assembly import describe_assembly
            data = describe_assembly(_object(doc, values["assembly"], "Assemblage"))
            return Result(True, [], json.dumps(data, ensure_ascii=False))
        except Exception as exc:
            return Result(False, [], errors.handle(exc).message)


def register():
    if not _CORE_OK: return
    entries = (CreateAssemblyCommand(), CreateAssemblyInstanceCommand(),
               CreateAssemblyConstraintCommand(), SetAssemblyConfigurationCommand(),
               DescribeAssemblyCommand())
    for command in entries:
        if not command_registry.is_registered(command.name):
            command_registry.register_headless(command, workbench=WORKBENCH,
                tags=("vehicle", "assembly"), risks=("structure assemblage persistante",))

register()
