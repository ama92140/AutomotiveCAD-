from __future__ import annotations

from typing import Any, Callable

import FreeCAD as App
import Part

from advanced_surface_core.build import run_build
from advanced_surface_core.diagnostic import Severity
from advanced_surface_core.persist import persist_outcome
from advanced_surface_core.results import persist_result
from advanced_surface_core.validation import finalize_result


def style_result_view(obj: Any) -> None:
    """Affichage lisible d'un résultat de courbe ou de point (sans effet hors interface graphique).

    Dans la vue Part, un sommet isolé n'est dessiné qu'en mode d'affichage « Points » (comme le faisait l'ancien point de
    construction) ; les points sont agrandis et colorés, les courbes épaissies. La visibilité n'est pas modifiée."""
    try:                                             # l'accès lève une FreeCADError (pas un AttributeError) si la vue n'existe pas
        view = obj.ViewObject
    except Exception:
        return
    if view is None:
        return
    try:
        shape = obj.Shape
        if shape.isNull():
            return
        vertices_only = bool(shape.Vertexes) and not shape.Edges
        curves_only = bool(shape.Edges) and not shape.Faces
    except Exception:
        return
    settings = []
    if vertices_only:
        settings = [("DisplayMode", "Points"), ("PointSize", 8.0), ("PointColor", (1.0, 0.8, 0.0))]
    elif curves_only:
        settings = [("LineWidth", max(float(getattr(view, "LineWidth", 2.0) or 2.0), 2.0)),
                    ("PointSize", 2.0)]                      # extrémités discrètes : de gros points cacheraient une courbe courte
    for prop, value in settings:
        try:                                           # une propriété refusée n'empêche pas les autres
            setattr(view, prop, value)
        except Exception:
            pass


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
    style_result_view(obj)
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
