# -*- coding: utf-8 -*-
"""BaseCommand minimal + Result + registre headless.

Adoption PROGRESSIVE : les commandes FreeCAD existantes (Automotive,
AdvancedSurface) ne sont PAS obligées d'hériter de BaseCommand. Le registre
accepte aussi des adaptateurs legacy (register_function) pour exposer
l'existant à CommandAPI sans le réécrire.

Aucun import FreeCADGui : l'enregistrement Gui.addCommand reste dans les
workbenches (comme aujourd'hui). Ce registre sert CommandAPI, les tests
headless et, demain, les agents IA.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from automotive_core import errors
from automotive_core.transactions import TransactionGuard


@dataclass
class Result:
    ok: bool
    obj_names: List[str] = field(default_factory=list)
    message: str = ""


class BaseCommand:
    """Commande nouvelle génération (adoption progressive).

    À définir en héritant : name, transaction_label, build().
    `params_schema` (optionnel) : {nom: {"type": "float|int|bool|str",
    "default": ..., "min": ..., "max": ...}} — validation légère AVANT
    toute transaction.
    """

    name = ""
    description = ""
    transaction_label = ""
    params_schema: dict = {}
    #: noms probables des objets créés (utilisé par le dry-run) ;
    #: surcharger predict_created() pour un calcul dépendant des paramètres.
    predicted_created: tuple = ()
    #: noms probables des objets modifiés (dry-run des commandes de mise à jour).
    predicted_modified: tuple = ()

    # -- paramètres -----------------------------------------------------------

    def default_params(self) -> dict:
        return {k: v.get("default") for k, v in self.params_schema.items()}

    def validate_params(self, params: Optional[dict]) -> dict:
        """Fusionne avec les défauts, contrôle types et bornes.

        Lève UserInputError — appelée AVANT toute transaction.
        """
        params = dict(params or {})
        unknown = set(params) - set(self.params_schema)
        if unknown:
            raise errors.UserInputError(
                "Paramètre(s) inconnu(s) pour %s : %s"
                % (self.name, ", ".join(sorted(unknown)))
            )
        casts = {"float": float, "int": int, "str": str, "bool": bool}
        out = {}
        for key, spec in self.params_schema.items():
            value = params.get(key, spec.get("default"))
            if value is None:
                raise errors.UserInputError("Paramètre requis manquant : '%s'" % key)
            kind = spec.get("type", "float")
            if kind == "bool" and not isinstance(value, (bool, int)):
                raise errors.UserInputError("Paramètre '%s' : booléen attendu" % key)
            try:
                value = casts[kind](value)
            except (TypeError, ValueError) as exc:
                raise errors.UserInputError(
                    "Paramètre '%s' : valeur '%s' invalide (type %s attendu)"
                    % (key, value, kind)
                ) from exc
            if "min" in spec and value < spec["min"]:
                raise errors.UserInputError(
                    "Paramètre '%s' : %s < minimum %s" % (key, value, spec["min"])
                )
            if "max" in spec and value > spec["max"]:
                raise errors.UserInputError(
                    "Paramètre '%s' : %s > maximum %s" % (key, value, spec["max"])
                )
            out[key] = value
        return out

    # -- validation des cibles / prédiction (dry-run) --------------------------

    def check_targets(self, sel) -> None:
        """Validation LÉGÈRE des cibles résolues (comptes, types) — lever
        SelectionError. Appelée avant transaction ET par le dry-run :
        ne doit RIEN modifier ni recomputer. Surcharger si besoin."""

    def predict_created(self, params, sel) -> list:
        """Noms probables des objets que build() créerait (dry-run)."""
        return list(self.predicted_created)

    def predict_modified(self, params, sel) -> list:
        """Noms probables des objets que build() modifierait (dry-run)."""
        return list(self.predicted_modified)

    def dry_run_report(self, doc, params, sel):
        """Prédiction FINE optionnelle utilisant le document (sans le modifier).

        Retourne None pour laisser CommandAPI utiliser predict_created/
        predict_modified, ou un dict {"would_create": [...],
        "would_modify": [...]} pour une prédiction exacte (ex. la sync, dont
        la cible dépend de l'état réel du document). NE DOIT RIEN MODIFIER."""
        return None

    # -- exécution ---------------------------------------------------------------

    def run(self, doc, sel=None, params: Optional[dict] = None) -> Result:
        """Point d'entrée unique (tests, CommandAPI, futurs agents IA).

        Ne lève pas : tout échec devient Result(ok=False) + événement
        ErrorManager. `sel` : liste [(obj, sub), …] déjà résolue, ou None.
        """
        try:
            params = self.validate_params(params)
        except errors.UserInputError as exc:
            event = errors.handle(exc)
            return Result(False, [], event.message)
        try:
            self.check_targets(sel)
        except errors.SelectionError as exc:
            event = errors.handle(exc)
            return Result(False, [], event.message)

        if doc is None:
            event = errors.handle(
                errors.UserInputError("Aucun document actif pour la commande %s" % self.name)
            )
            return Result(False, [], event.message)

        with TransactionGuard(doc, self.transaction_label or self.name) as guard:
            built = self.build(doc, sel, params)
        if guard.failed:
            message = guard.event.message if guard.event else "échec de la commande"
            return Result(False, [], message)

        objs = built if isinstance(built, (list, tuple)) else [built]
        names = [o.Name for o in objs if o is not None]
        return Result(True, names, "%s : OK (%s)" % (self.name, ", ".join(names) or "aucun objet"))

    def build(self, doc, sel, params):
        """Crée/modifie les objets (surcharger). Déjà sous TransactionGuard :
        lever des exceptions typées, ne rien attraper."""
        raise NotImplementedError("%s.build() non implémentée" % type(self).__name__)


class SelfTransactionalCommand(BaseCommand):
    """Commande dont build() appelle une factory legacy qui gère ELLE-MÊME
    sa transaction (openTransaction/commit/abort internes, ex. makeVehicle) :
    run() n'ouvre donc PAS de TransactionGuard — sinon imbrication interdite.
    À réserver aux adaptations legacy ; le contrat Result reste identique.
    """

    def run(self, doc, sel=None, params: Optional[dict] = None) -> Result:
        try:
            params = self.validate_params(params)
        except errors.UserInputError as exc:
            event = errors.handle(exc)
            return Result(False, [], event.message)
        try:
            self.check_targets(sel)
        except errors.SelectionError as exc:
            event = errors.handle(exc)
            return Result(False, [], event.message)
        if doc is None:
            event = errors.handle(
                errors.UserInputError("Aucun document actif pour la commande %s" % self.name)
            )
            return Result(False, [], event.message)
        try:
            built = self.build(doc, sel, params)
        except Exception as exc:  # frontière : classé et signalé, jamais relancé
            event = errors.handle(exc)
            return Result(False, [], event.message)
        objs = built if isinstance(built, (list, tuple)) else [built]
        names = [o.Name for o in objs if o is not None]
        if not names:
            return Result(False, [], "%s : la factory n'a rien créé" % self.name)
        return Result(True, names, "%s : OK (%s)" % (self.name, ", ".join(names)))


class FunctionCommand(BaseCommand):
    """Adaptateur legacy : expose une factory existante comme commande.

    La fonction reçoit (doc, sel, params) et retourne un objet (ou liste,
    ou None). Permet de brancher les make_*() existants sur CommandAPI
    sans réécrire les commandes GUI.
    """

    def __init__(self, name: str, func: Callable, description: str = "",
                 transaction_label: str = "", params_schema: Optional[dict] = None):
        self.name = name
        self.description = description
        self.transaction_label = transaction_label or name
        self.params_schema = dict(params_schema or {})
        self._func = func

    def build(self, doc, sel, params):
        return self._func(doc, sel, params)


# ---------------------------------------------------------------------------
# Registre headless
# ---------------------------------------------------------------------------

_commands: Dict[str, BaseCommand] = {}


def register(command: BaseCommand) -> BaseCommand:
    """Enregistre une commande (instance). Doublon → InternalError."""
    name = getattr(command, "name", "")
    if not name:
        raise errors.InternalError("register : commande sans nom")
    if name in _commands:
        raise errors.InternalError("Commande '%s' déjà enregistrée" % name)
    _commands[name] = command
    return command


def register_function(name: str, func: Callable, description: str = "",
                      transaction_label: str = "",
                      params_schema: Optional[dict] = None) -> BaseCommand:
    """Raccourci : enregistre une fonction legacy comme commande."""
    return register(FunctionCommand(name, func, description, transaction_label, params_schema))


def get(name: str) -> BaseCommand:
    if name not in _commands:
        raise errors.UserInputError(
            "Commande inconnue : '%s' (disponibles : %s)"
            % (name, ", ".join(sorted(_commands)) or "aucune")
        )
    return _commands[name]


def all_commands() -> Dict[str, BaseCommand]:
    return dict(_commands)


def is_registered(name: str) -> bool:
    return name in _commands
