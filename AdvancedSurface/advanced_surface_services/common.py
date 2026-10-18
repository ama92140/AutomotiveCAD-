from __future__ import annotations

from typing import Any, Callable

import FreeCAD as App
import Part

from advanced_surface_core.build import run_build
from advanced_surface_core.diagnostic import Severity
from advanced_surface_core.persist import persist_outcome
from advanced_surface_core.results import persist_result
from advanced_surface_core.validation import finalize_result


def execute_and_validate(obj: Any, label: str, expected_types: tuple[str, ...], algorithm: Callable[[], Any], require_volume: bool = False):
    warnings: list[str] = []
    errors: list[str] = []
    shape = None
    try:
        shape = algorithm()
        if shape is None:
            shape = Part.Shape()
    except Exception as exc:
        errors.append(str(exc))
        App.Console.PrintError(f"[AdvancedSurface] {label} error: {exc}\n")
        shape = Part.Shape()
    obj.Shape = shape
    result = finalize_result(shape, expected_types=expected_types, warnings=warnings, errors=errors, require_volume=require_volume)
    persist_result(obj, result)
    return result


def update_validation_only(obj: Any, expected_types: tuple[str, ...], require_volume: bool = False):
    result = finalize_result(getattr(obj, "Shape", None), expected_types=expected_types, require_volume=require_volume)
    persist_result(obj, result)
    return result


def execute_with_build(obj: Any, label: str, expected_types: tuple[str, ...],
                       read_inputs: Callable[[Any], Any], compute: Callable[[Any, Any], Any],
                       require_volume: bool = False):
    """GSD-style build (tolerance, journal, typed diagnostics, algo level) on a FreeCAD object.

    ``read_inputs(obj)`` validates and returns the spec (raise ``AsInputError``);
    ``compute(spec, topdata)`` returns the shape. Behaviour towards the document is
    the same as ``execute_and_validate`` (empty shape on failure, structured
    result persisted) plus the new journal/diagnostic/algo-level properties.
    """
    outcome = run_build(obj, read_inputs, compute, feature_uid=str(getattr(obj, "Name", label)))
    shape = outcome.shape if outcome.shape is not None else Part.Shape()
    obj.Shape = shape
    errors = [d.message_fr or d.code for d in outcome.diagnostics if d.severity is Severity.ERROR]
    warnings = [d.message_fr or d.code for d in outcome.diagnostics if d.severity is Severity.WARNING]
    for message in errors:
        App.Console.PrintError(f"[AdvancedSurface] {label} error: {message}\n")
    for message in warnings:
        App.Console.PrintWarning(f"[AdvancedSurface] {label}: {message}\n")
    result = finalize_result(shape, expected_types=expected_types, warnings=warnings,
                             errors=errors, require_volume=require_volume)
    persist_result(obj, result)
    persist_outcome(obj, outcome)
    return result
