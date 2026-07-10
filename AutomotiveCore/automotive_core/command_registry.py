# -*- coding: utf-8 -*-
"""Registre central des commandes : inventaire GUI + exécutables headless.

Deux familles d'entrées :
- headless : portent un BaseCommand (automotive_core.commands) exécutable
  par CommandAPI — transactions, validations et erreurs typées garanties ;
- gui_only : simple DÉCLARATION d'inventaire (les vraies commandes FreeCAD
  restent enregistrées via Gui.addCommand par les workbenches) ; CommandAPI
  les liste mais REFUSE de les exécuter.

Complète (sans le remplacer) le registre historique de
automotive_core.commands : CommandAPI consulte les deux.
Aucun import FreeCADGui.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from automotive_core import commands as _legacy_registry
from automotive_core import errors
from automotive_core.commands import BaseCommand

#: étiquettes autorisées (documentaire, non bloquant) :
#: surface / vehicle / architecture / debug / test
KNOWN_TAGS = ("surface", "vehicle", "architecture", "debug", "test")


@dataclass(frozen=True)
class CommandSpec:
    name: str
    label: str
    workbench: str
    description: str = ""
    gui_only: bool = False
    headless_supported: bool = False
    tags: Tuple[str, ...] = ()
    command: Optional[BaseCommand] = field(default=None, compare=False)
    #: description des cibles attendues, ex. {"spine": "edge ou wire", ...}
    targets_schema: dict = field(default_factory=dict)
    #: exemples d'appels prêts pour un mapping LLM tools/function-calling
    examples: Tuple[dict, ...] = ()
    #: risques connus à présenter à l'agent (texte court)
    risks: Tuple[str, ...] = ()
    #: pour une commande GUI : nom de l'équivalent headless s'il existe
    headless_equivalent: str = ""

    @property
    def params_schema(self) -> dict:
        return dict(self.command.params_schema) if self.command is not None else {}

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "label": self.label,
            "workbench": self.workbench,
            "description": self.description or self.label,
            "gui_only": self.gui_only,
            "headless_supported": self.headless_supported,
            "tags": list(self.tags),
            "params": self.params_schema,
            "params_schema": self.params_schema,
            "targets_schema": dict(self.targets_schema),
            "examples": [dict(e) for e in self.examples],
            "risks": list(self.risks),
            "headless_equivalent": self.headless_equivalent,
        }


_specs: Dict[str, CommandSpec] = {}


def is_registered(name: str) -> bool:
    return name in _specs


def register_spec(spec: CommandSpec) -> CommandSpec:
    if not spec.name:
        raise errors.InternalError("register_spec : commande sans nom")
    if spec.name in _specs:
        raise errors.InternalError("Commande '%s' déjà déclarée au registre" % spec.name)
    if spec.headless_supported and spec.command is None:
        raise errors.InternalError(
            "Commande '%s' : headless_supported sans exécutable" % spec.name
        )
    _specs[spec.name] = spec
    return spec


def register_headless(command: BaseCommand, workbench: str, label: str = "",
                      description: str = "", tags: Tuple[str, ...] = (),
                      targets_schema: Optional[dict] = None,
                      examples: Tuple[dict, ...] = (),
                      risks: Tuple[str, ...] = ()) -> CommandSpec:
    """Déclare ET rend exécutable une commande headless.

    Alimente aussi le registre historique (compat CommandAPI/tests).
    Idempotence à la charge de l'appelant (is_registered) — un doublon
    est un bug et lève InternalError.
    """
    spec = register_spec(CommandSpec(
        name=command.name,
        label=label or command.name,
        workbench=workbench,
        description=description or getattr(command, "description", ""),
        gui_only=False,
        headless_supported=True,
        tags=tuple(tags),
        command=command,
        targets_schema=dict(targets_schema or {}),
        examples=tuple(examples),
        risks=tuple(risks),
    ))
    if not _legacy_registry.is_registered(command.name):
        _legacy_registry.register(command)
    return spec


def register_gui_only(name: str, label: str, workbench: str,
                      description: str = "", tags: Tuple[str, ...] = (),
                      headless_equivalent: str = "") -> CommandSpec:
    """Déclare une commande GUI (inventaire seulement, jamais exécutée ici).

    headless_equivalent : nom de la commande API équivalente, proposée à
    l'agent quand il tente d'exécuter la version GUI."""
    return register_spec(CommandSpec(
        name=name,
        label=label,
        workbench=workbench,
        description=description,
        gui_only=True,
        headless_supported=False,
        tags=tuple(tags),
        command=None,
        headless_equivalent=headless_equivalent,
    ))


def get_spec(name: str) -> CommandSpec:
    """Spec par nom ; les commandes du registre historique sans déclaration
    sont présentées comme headless (workbench 'core')."""
    if name in _specs:
        return _specs[name]
    if _legacy_registry.is_registered(name):
        command = _legacy_registry.get(name)
        return CommandSpec(
            name=command.name,
            label=getattr(command, "description", "") or command.name,
            workbench="core",
            description=getattr(command, "description", ""),
            gui_only=False,
            headless_supported=True,
            tags=("test",),
            command=command,
        )
    raise errors.UserInputError(
        "Commande inconnue : '%s' (disponibles : %s)"
        % (name, ", ".join(sorted(all_specs())) or "aucune")
    )


def all_specs() -> Dict[str, CommandSpec]:
    """Fusion : déclarations explicites + registre historique non déclaré."""
    merged: Dict[str, CommandSpec] = {}
    for name in _legacy_registry.all_commands():
        if name not in _specs:
            merged[name] = get_spec(name)
    merged.update(_specs)
    return merged
