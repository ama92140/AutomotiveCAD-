from __future__ import annotations

from typing import Any

from advanced_surface_core.results import OperationResult


def _round(value: Any) -> Any:
    try:
        return round(float(value), 6)
    except Exception:
        return value


def validate_shape(shape: Any, expected_types: tuple[str, ...] = (), require_volume: bool = False) -> dict[str, Any]:
    status: dict[str, Any] = {
        "non_null_shape": False,
        "expected_type": False if expected_types else True,
        "valid_brep": False,
        "counts": {"faces": 0, "edges": 0, "wires": 0},
        "bounding_box": None,
        "area": 0.0,
        "volume": None,
    }
    if shape is None:
        return status
    try:
        if hasattr(shape, "isNull") and shape.isNull():
            return status
    except Exception:
        return status

    status["non_null_shape"] = True
    shape_type = getattr(shape, "ShapeType", None)
    status["shape_type"] = shape_type
    if expected_types:
        status["expected_type"] = shape_type in expected_types

    try:
        status["valid_brep"] = bool(shape.isValid())
    except Exception:
        status["valid_brep"] = False

    status["counts"] = {
        "faces": len(getattr(shape, "Faces", []) or []),
        "edges": len(getattr(shape, "Edges", []) or []),
        "wires": len(getattr(shape, "Wires", []) or []),
    }

    bbox = getattr(shape, "BoundBox", None)
    if bbox is not None:
        status["bounding_box"] = {
            "xmin": _round(getattr(bbox, "XMin", None)),
            "ymin": _round(getattr(bbox, "YMin", None)),
            "zmin": _round(getattr(bbox, "ZMin", None)),
            "xmax": _round(getattr(bbox, "XMax", None)),
            "ymax": _round(getattr(bbox, "YMax", None)),
            "zmax": _round(getattr(bbox, "ZMax", None)),
        }

    status["area"] = _round(getattr(shape, "Area", 0.0))
    if require_volume or hasattr(shape, "Volume"):
        status["volume"] = _round(getattr(shape, "Volume", 0.0))
    return status


def collect_validation_metrics(shape: Any, expected_types: tuple[str, ...] = (), require_volume: bool = False) -> dict[str, Any]:
    """Métriques de validation avec drapeau global ``is_valid``.

    API attendue par tests/test_advancedsurface_freecadcmd.py (CAO-AS-0001) —
    restaurée après une dérive : c'est validate_shape() plus le booléen agrégé.
    """
    status = validate_shape(shape, expected_types=expected_types, require_volume=require_volume)
    status["is_valid"] = bool(
        status["non_null_shape"] and status["expected_type"] and status["valid_brep"]
    )
    return status


def finalize_result(shape: Any, expected_types: tuple[str, ...], warnings: list[str] | None = None, errors: list[str] | None = None, require_volume: bool = False) -> OperationResult:
    warnings = list(warnings or [])
    errors = list(errors or [])
    validation_status = validate_shape(shape, expected_types=expected_types, require_volume=require_volume)
    success = (
        not errors
        and validation_status["non_null_shape"]
        and validation_status["expected_type"]
        and validation_status["valid_brep"]
    )
    return OperationResult(
        success=success,
        shape=shape,
        warnings=warnings,
        errors=errors,
        metrics=validation_status.get("counts", {}),
        validation_status=validation_status,
    )
