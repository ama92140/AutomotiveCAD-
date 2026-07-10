# -*- coding: utf-8 -*-
"""CommandAPI MVP : façade d'exécution programmatique.

Contrat : un agent IA = un utilisateur scripté. Il ne touche ni OpenCascade
ni le document — il appelle run_command() sur des commandes enregistrées ;
chaque action est une transaction annulable, chaque erreur un événement.

Cette étape prépare UNIQUEMENT le point de branchement : aucun LLM,
aucun LangGraph, aucun agent n'est connecté ici.
"""

from __future__ import annotations

import math
from typing import List, Optional

import FreeCAD as App

from automotive_core import commands as command_registry
from automotive_core import errors, selection
from automotive_core.commands import Result

#: propriétés jamais sérialisées (lourdes ou non pertinentes pour un agent)
_SKIPPED_PROPS = {"Shape", "Proxy"}


def _jsonable(value):
    """Convertit une valeur de propriété FreeCAD en type JSON-safe."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if hasattr(value, "Value") and isinstance(getattr(value, "Value"), (int, float)):
        return value.Value  # App.Quantity
    if hasattr(value, "x") and hasattr(value, "y") and hasattr(value, "z"):
        return [value.x, value.y, value.z]  # App.Vector
    if hasattr(value, "Base") and hasattr(value, "Rotation"):  # App.Placement
        rot = value.Rotation
        return {
            "base": [value.Base.x, value.Base.y, value.Base.z],
            "axis": [rot.Axis.x, rot.Axis.y, rot.Axis.z],
            "angle_deg": math.degrees(rot.Angle),
        }
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if hasattr(value, "Name") and hasattr(value, "Document"):  # DocumentObject
        return value.Name
    return str(value)


class CommandAPI:
    """Quatre méthodes, pas une de plus (MVP) :
    list_commands / run_command / describe_document / get_errors."""

    def __init__(self, doc=None):
        self._doc = doc

    @property
    def doc(self):
        return self._doc if self._doc is not None else App.ActiveDocument

    # ------------------------------------------------------------------ #

    def list_commands(self) -> List[dict]:
        specs = []
        for name in sorted(command_registry.all_commands()):
            cmd = command_registry.get(name)
            specs.append({
                "name": cmd.name,
                "description": getattr(cmd, "description", "") or cmd.name,
                "transaction_label": cmd.transaction_label,
                "params": dict(cmd.params_schema),
            })
        return specs

    def run_command(self, name: str, params: Optional[dict] = None,
                    targets: Optional[list] = None) -> Result:
        """Exécute une commande enregistrée. Ne lève pas : tout échec de
        résolution devient un Result(ok=False) + événement ErrorManager.

        targets : [(nom_objet, sub), …] ou ["nom", …] — résolus par Name
        dans le document (jamais de références Python d'agent)."""
        try:
            cmd = command_registry.get(name)
        except errors.UserInputError as exc:
            event = errors.handle(exc)
            return Result(False, [], event.message)
        doc = self.doc
        sel = None
        if targets:
            try:
                sel = selection.resolve_targets(doc, targets)
            except errors.SelectionError as exc:
                event = errors.handle(exc)
                return Result(False, [], event.message)
        return cmd.run(doc, sel, params)

    def describe_document(self) -> dict:
        doc = self.doc
        if doc is None:
            raise errors.UserInputError("Aucun document actif à décrire")
        objects = []
        for obj in doc.Objects:
            props = {}
            for prop in obj.PropertiesList:
                if prop in _SKIPPED_PROPS:
                    continue
                try:
                    props[prop] = _jsonable(getattr(obj, prop))
                except Exception as exc:  # propriété exotique : valeur dégradée
                    props[prop] = "<non sérialisable : %s>" % type(exc).__name__
            proxy = getattr(obj, "Proxy", None)
            objects.append({
                "name": obj.Name,
                "label": obj.Label,
                "type": type(proxy).__name__ if proxy is not None else obj.TypeId,
                "error": "Invalid" in obj.State or "Error" in obj.State,
                "properties": props,
            })
        return {"name": doc.Name, "label": doc.Label, "objects": objects}

    def get_errors(self, since: float = 0.0) -> List[dict]:
        return [
            {
                "level": e.level.name,
                "message": e.message,
                "obj": e.obj_name,
                "ts": e.timestamp,
                "type": e.error_type or None,
            }
            for e in errors.get_error_manager().get_events(since)
        ]
