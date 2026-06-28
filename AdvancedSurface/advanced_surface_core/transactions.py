from __future__ import annotations

from typing import Any

_SESSION_ATTR = "_advanced_surface_transaction"


def begin_panel_transaction(doc: Any, obj: Any, label: str) -> None:
    if doc is None or obj is None:
        return
    if getattr(obj, _SESSION_ATTR, False):
        return
    try:
        doc.openTransaction(label)
        setattr(obj, _SESSION_ATTR, True)
    except Exception:
        setattr(obj, _SESSION_ATTR, False)


def commit_panel_transaction(doc: Any, obj: Any) -> None:
    if doc is None or obj is None or not getattr(obj, _SESSION_ATTR, False):
        return
    try:
        doc.commitTransaction()
    finally:
        setattr(obj, _SESSION_ATTR, False)


def abort_panel_transaction(doc: Any, obj: Any) -> None:
    if doc is None or obj is None or not getattr(obj, _SESSION_ATTR, False):
        return
    try:
        doc.abortTransaction()
    finally:
        setattr(obj, _SESSION_ATTR, False)
