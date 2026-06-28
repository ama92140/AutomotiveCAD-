from __future__ import annotations

from typing import Any, Callable

import FreeCAD as App
import Part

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
