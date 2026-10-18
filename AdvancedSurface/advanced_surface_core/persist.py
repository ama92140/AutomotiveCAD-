# -*- coding: utf-8 -*-
"""Persist a ``BuildOutcome`` on a FreeCAD object (JSON string properties).

Safe on any object: missing ``addProperty`` or read-only attributes are ignored,
so the same call works on test doubles.
"""
from __future__ import annotations

from typing import Any

from advanced_surface_core.build import BuildOutcome
from advanced_surface_core.diagnostic import DiagnosticCollector
from advanced_surface_core.journal import Journal

__all__ = ["ensure_build_properties", "persist_outcome", "load_diagnostics", "load_journal"]

_PROPS = (
    ("App::PropertyInteger", "AsAlgoLevel", "Algorithm level used for the last build"),
    ("App::PropertyString", "AsDiagnosticsJson", "Typed diagnostics of the last build"),
    ("App::PropertyString", "AsJournalJson", "Topological journal of the last build"),
)


def ensure_build_properties(obj: Any) -> None:
    for ptype, name, doc in _PROPS:
        if hasattr(obj, name):
            continue
        try:
            obj.addProperty(ptype, name, "AdvancedSurface", doc)
        except Exception:
            pass


def persist_outcome(obj: Any, outcome: BuildOutcome) -> BuildOutcome:
    ensure_build_properties(obj)
    for name, value in (("AsAlgoLevel", int(outcome.algo_level)),
                        ("AsDiagnosticsJson", outcome.diagnostics.to_json()),
                        ("AsJournalJson", outcome.journal.to_json())):
        try:
            setattr(obj, name, value)
        except Exception:
            pass
    return outcome


def load_diagnostics(obj: Any) -> DiagnosticCollector:
    return DiagnosticCollector.from_json(str(getattr(obj, "AsDiagnosticsJson", "") or ""))


def load_journal(obj: Any) -> Journal:
    return Journal.from_json(str(getattr(obj, "AsJournalJson", "") or ""))
