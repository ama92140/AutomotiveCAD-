# -*- coding: utf-8 -*-
"""Taxonomie d'exceptions et ErrorManager centralisé.

- la logique métier LÈVE des exceptions typées (sous-classes de
  AutomotiveError) ;
- seules les frontières (TransactionGuard, commandes, hooks de recompute)
  les ATTRAPENT, via ErrorManager.handle() ;
- les sorties (console, futur dock, fichier log) sont des « sinks »
  enregistrés dynamiquement — ce module n'importe jamais de GUI.
"""

from __future__ import annotations

import sys
import time
import traceback as _tb
from collections import deque
from dataclasses import dataclass
from enum import IntEnum
from typing import Callable, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Niveaux
# ---------------------------------------------------------------------------


class Level(IntEnum):
    """Niveaux d'événement, alignés sur le module logging."""

    INFO = 20
    WARNING = 30
    ERROR = 40
    CRITICAL = 50


# ---------------------------------------------------------------------------
# Taxonomie d'exceptions
# ---------------------------------------------------------------------------


class AutomotiveError(Exception):
    """Base de toutes les erreurs applicatives.

    `obj_name` : nom interne (obj.Name) de l'objet FreeCAD concerné, si
    pertinent — exploitable par un futur dock Erreurs (« aller à l'objet »).
    """

    level: Level = Level.ERROR

    def __init__(self, message: str, obj_name: Optional[str] = None):
        super().__init__(message)
        self.obj_name = obj_name


class UserInputError(AutomotiveError):
    """Paramètre ou saisie utilisateur invalide."""

    level = Level.WARNING


class SelectionError(AutomotiveError):
    """Sélection absente, incomplète ou du mauvais type."""

    level = Level.WARNING


class GeometryError(AutomotiveError):
    """Échec géométrique OpenCascade (shape invalide, opération impossible)."""

    level = Level.ERROR


class ImportExportError(AutomotiveError):
    """Échec d'import ou d'export de fichier (STEP/IGES/STL/OBJ/DXF)."""

    level = Level.ERROR


class RecomputeError(AutomotiveError):
    """Échec de l'execute() d'un feature pendant un recompute."""

    level = Level.ERROR


class InternalError(AutomotiveError):
    """Bug interne (Python aujourd'hui, C++ traduit demain)."""

    level = Level.CRITICAL


# ---------------------------------------------------------------------------
# Événement
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ErrorEvent:
    level: Level
    message: str
    obj_name: Optional[str]
    timestamp: float
    traceback: Optional[str]
    error_type: str  # nom de la classe d'exception d'origine, "" si aucun


Sink = Callable[[ErrorEvent], None]


# ---------------------------------------------------------------------------
# Classification des exceptions externes
# ---------------------------------------------------------------------------

_OCC_TYPES: Optional[Tuple[type, ...]] = None


def _occ_exception_types() -> Tuple[type, ...]:
    """Types d'exceptions OpenCascade, résolus paresseusement.

    L'import de Part charge OCCT : on ne le fait qu'au premier besoin,
    et on tolère son absence (exécution hors FreeCAD).
    """
    global _OCC_TYPES
    if _OCC_TYPES is None:
        types = []
        try:
            import Part

            types.append(Part.OCCError)
        except Exception:
            pass
        _OCC_TYPES = tuple(types)
    return _OCC_TYPES


def classify(exc: BaseException) -> Tuple[Level, str]:
    """Retourne (niveau, message utilisateur) pour une exception quelconque."""
    if isinstance(exc, AutomotiveError):
        return exc.level, str(exc)
    occ_types = _occ_exception_types()
    if occ_types and isinstance(exc, occ_types):
        return Level.ERROR, "Erreur géométrique OpenCascade : %s" % exc
    return Level.CRITICAL, "Erreur interne (%s) : %s" % (type(exc).__name__, exc)


# ---------------------------------------------------------------------------
# Sink console (par défaut)
# ---------------------------------------------------------------------------


def _console_sink(event: ErrorEvent) -> None:
    """Route l'événement vers la console FreeCAD (ou stderr hors FreeCAD)."""
    prefix = {
        Level.INFO: "",
        Level.WARNING: "[AVERTISSEMENT] ",
        Level.ERROR: "[ERREUR] ",
        Level.CRITICAL: "[CRITIQUE] ",
    }[event.level]
    obj = " (objet : %s)" % event.obj_name if event.obj_name else ""
    text = "[automotive_core] %s%s%s\n" % (prefix, event.message, obj)
    try:
        import FreeCAD as App
    except ImportError:
        sys.stderr.write(text)
        return
    if event.level >= Level.ERROR:
        App.Console.PrintError(text)
    elif event.level >= Level.WARNING:
        App.Console.PrintWarning(text)
    else:
        App.Console.PrintMessage(text)


# ---------------------------------------------------------------------------
# ErrorManager
# ---------------------------------------------------------------------------


class ErrorManager:
    """Service central : buffer circulaire + diffusion vers les sinks.

    Non thread-safe : à n'utiliser que depuis le thread principal FreeCAD.
    """

    BUFFER_SIZE = 500

    def __init__(self) -> None:
        self._events: deque = deque(maxlen=self.BUFFER_SIZE)
        self._sinks: List[Sink] = []
        self.add_sink(_console_sink)

    # -- sinks --------------------------------------------------------------

    def add_sink(self, sink: Sink) -> None:
        """Enregistre un sink (idempotent). Appelés dans l'ordre
        d'enregistrement ; un sink défaillant n'empêche pas les suivants."""
        if sink not in self._sinks:
            self._sinks.append(sink)

    def remove_sink(self, sink: Sink) -> None:
        if sink in self._sinks:
            self._sinks.remove(sink)

    # -- émission -------------------------------------------------------------

    def emit(
        self,
        level: Level,
        message: str,
        obj_name: Optional[str] = None,
        exc: Optional[BaseException] = None,
    ) -> ErrorEvent:
        tb = None
        if exc is not None and exc.__traceback__ is not None:
            tb = "".join(_tb.format_exception(type(exc), exc, exc.__traceback__))
        event = ErrorEvent(
            level=Level(level),
            message=str(message),
            obj_name=obj_name,
            timestamp=time.time(),
            traceback=tb,
            error_type=type(exc).__name__ if exc is not None else "",
        )
        self._events.append(event)
        for sink in list(self._sinks):
            try:
                sink(event)
            except Exception:
                sys.stderr.write(
                    "[automotive_core] sink d'erreur défaillant (%r) :\n%s"
                    % (sink, _tb.format_exc())
                )
        return event

    def info(self, message, obj_name=None, exc=None) -> ErrorEvent:
        return self.emit(Level.INFO, message, obj_name, exc)

    def warning(self, message, obj_name=None, exc=None) -> ErrorEvent:
        return self.emit(Level.WARNING, message, obj_name, exc)

    def error(self, message, obj_name=None, exc=None) -> ErrorEvent:
        return self.emit(Level.ERROR, message, obj_name, exc)

    def critical(self, message, obj_name=None, exc=None) -> ErrorEvent:
        return self.emit(Level.CRITICAL, message, obj_name, exc)

    def handle(self, exc: BaseException, obj_name: Optional[str] = None) -> ErrorEvent:
        """Classifie une exception attrapée et émet l'événement correspondant.

        À appeler uniquement depuis les frontières (TransactionGuard,
        commandes, hooks de recompute) — jamais dans la logique métier.
        """
        level, message = classify(exc)
        obj = obj_name or getattr(exc, "obj_name", None)
        return self.emit(level, message, obj, exc)

    # -- consultation -----------------------------------------------------------

    def get_events(self, since: float = 0.0) -> List[ErrorEvent]:
        """Événements dont le timestamp est >= `since` (0.0 = tous)."""
        return [e for e in self._events if e.timestamp >= since]

    def reset(self) -> None:
        """Vide le buffer et réinitialise les sinks (console seule).

        Réservé aux tests et au rechargement du module.
        """
        self._events.clear()
        self._sinks = []
        self.add_sink(_console_sink)


# ---------------------------------------------------------------------------
# Singleton et raccourcis module
# ---------------------------------------------------------------------------

_manager: Optional[ErrorManager] = None


def get_error_manager() -> ErrorManager:
    global _manager
    if _manager is None:
        _manager = ErrorManager()
    return _manager


def info(message, obj_name=None, exc=None) -> ErrorEvent:
    return get_error_manager().info(message, obj_name, exc)


def warning(message, obj_name=None, exc=None) -> ErrorEvent:
    return get_error_manager().warning(message, obj_name, exc)


def error(message, obj_name=None, exc=None) -> ErrorEvent:
    return get_error_manager().error(message, obj_name, exc)


def critical(message, obj_name=None, exc=None) -> ErrorEvent:
    return get_error_manager().critical(message, obj_name, exc)


def handle(exc, obj_name=None) -> ErrorEvent:
    return get_error_manager().handle(exc, obj_name)
