# -*- coding: utf-8 -*-
"""CommandAPI : façade d'exécution programmatique.

Contrat : un agent IA = un utilisateur scripté. Il ne touche ni OpenCascade
ni le document — il exécute des commandes ENREGISTRÉES ; chaque action est
une transaction annulable, chaque erreur un événement ErrorManager.

Garanties :
- jamais de manipulation OpenCascade directe ;
- jamais de contournement des validations ni des transactions ;
- aucune dépendance FreeCADGui ;
- une commande GUI-only n'est JAMAIS exécutée ici (refus explicite).

Cette couche prépare le branchement des futurs agents : aucun LLM,
aucun LangGraph, aucun serveur n'est connecté ici.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import List, Optional

import FreeCAD as App

from automotive_core import command_registry, errors, selection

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


def _event_dict(event) -> dict:
    return {
        "level": event.level.name,
        "message": event.message,
        "obj": event.obj_name,
        "ts": event.timestamp,
        "type": event.error_type or None,
    }


@dataclass
class RunReport:
    """Résultat structuré de run_command."""

    ok: bool
    command: str = ""
    message: str = ""
    created_objects: List[str] = field(default_factory=list)
    modified_objects: List[str] = field(default_factory=list)
    errors: List[dict] = field(default_factory=list)
    warnings: List[dict] = field(default_factory=list)

    @property
    def obj_names(self) -> List[str]:
        """Alias de compatibilité (ancien Result.obj_names)."""
        return self.created_objects


class CommandAPI:
    """list_commands / describe_command / describe_document /
    run_command / get_errors."""

    def __init__(self, doc=None):
        self._doc = doc

    @property
    def doc(self):
        return self._doc if self._doc is not None else App.ActiveDocument

    # ------------------------------------------------------------------ #

    def list_commands(self) -> List[dict]:
        return [
            spec.to_dict()
            for _name, spec in sorted(command_registry.all_specs().items())
        ]

    def describe_command(self, name: str) -> dict:
        """Description complète d'une commande. Lève UserInputError si
        inconnue (les appels programmatiques utilisent run_command, qui
        ne lève pas)."""
        return command_registry.get_spec(name).to_dict()

    def run_command(self, name: str, params: Optional[dict] = None,
                    targets: Optional[list] = None) -> RunReport:
        """Exécute une commande headless enregistrée. Ne lève pas : tout
        échec devient un RunReport(ok=False) + événement ErrorManager.

        targets : [(nom_objet, sub), …] ou ["nom", …] — résolus par Name
        dans le document (jamais de références Python)."""
        since = time.time()

        def _fail(message: str) -> RunReport:
            events = errors.get_error_manager().get_events(since)
            return RunReport(
                ok=False, command=name, message=message,
                errors=[_event_dict(e) for e in events if e.level >= errors.Level.ERROR],
                warnings=[_event_dict(e) for e in events
                          if e.level == errors.Level.WARNING],
            )

        try:
            spec = command_registry.get_spec(name)
        except errors.UserInputError as exc:
            event = errors.handle(exc)
            return _fail(event.message)

        if spec.gui_only or not spec.headless_supported:
            event = errors.handle(errors.UserInputError(
                "Commande '%s' : GUI uniquement (panneaux/sélection interactive) — "
                "non exécutable via CommandAPI. Utiliser l'interface FreeCAD." % name
            ))
            return _fail(event.message)

        doc = self.doc
        sel = None
        if targets:
            try:
                sel = selection.resolve_targets(doc, targets)
            except errors.SelectionError as exc:
                event = errors.handle(exc)
                return _fail(event.message)

        names_before = {o.Name for o in doc.Objects} if doc is not None else set()
        result = spec.command.run(doc, sel, params)
        names_after = {o.Name for o in doc.Objects} if doc is not None else set()

        created = sorted(names_after - names_before)
        modified = [n for n in result.obj_names if n in names_before]
        events = errors.get_error_manager().get_events(since)
        return RunReport(
            ok=result.ok,
            command=name,
            message=result.message,
            created_objects=created if result.ok else [],
            modified_objects=modified if result.ok else [],
            errors=[_event_dict(e) for e in events if e.level >= errors.Level.ERROR],
            warnings=[_event_dict(e) for e in events if e.level == errors.Level.WARNING],
        )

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
            _event_dict(e)
            for e in errors.get_error_manager().get_events(since)
        ]
