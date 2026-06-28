from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
import json


@dataclass
class OperationResult:
    success: bool
    shape: Any = None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    validation_status: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def ensure_result_properties(obj: Any) -> None:
    props = [
        ("App::PropertyBool", "OperationSuccess", "AdvancedSurface", "Structured operation status"),
        ("App::PropertyStringList", "OperationWarnings", "AdvancedSurface", "Structured operation warnings"),
        ("App::PropertyStringList", "OperationErrors", "AdvancedSurface", "Structured operation errors"),
        ("App::PropertyString", "OperationMetricsJson", "AdvancedSurface", "Structured operation metrics"),
        ("App::PropertyString", "ValidationStatusJson", "AdvancedSurface", "Structured validation status"),
    ]
    for prop_type, name, group, doc in props:
        if hasattr(obj, name):
            continue
        try:
            obj.addProperty(prop_type, name, group, doc)
        except Exception:
            pass


def persist_result(obj: Any, result: OperationResult) -> OperationResult:
    ensure_result_properties(obj)
    try:
        obj.OperationSuccess = bool(result.success)
    except Exception:
        pass
    try:
        obj.OperationWarnings = list(result.warnings)
    except Exception:
        pass
    try:
        obj.OperationErrors = list(result.errors)
    except Exception:
        pass
    try:
        obj.OperationMetricsJson = json.dumps(result.metrics, sort_keys=True)
    except Exception:
        pass
    try:
        obj.ValidationStatusJson = json.dumps(result.validation_status, sort_keys=True)
    except Exception:
        pass
    return result
