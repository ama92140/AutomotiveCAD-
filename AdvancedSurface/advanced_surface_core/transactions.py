from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PanelTransaction:
    doc: Any
    label: str
    active: bool = False
    cleanup_names: set[str] = field(default_factory=set)


_OBJECT_TRANSACTIONS: dict[tuple[int, str], PanelTransaction] = {}


def _object_name(obj_or_name: Any) -> str | None:
    if isinstance(obj_or_name, str):
        return obj_or_name or None
    return getattr(obj_or_name, "Name", None)


def _object_key(doc: Any, obj_or_name: Any) -> tuple[int, str] | None:
    name = _object_name(obj_or_name)
    if doc is None or not name:
        return None
    return (id(doc), name)


def _has_object(doc: Any, name: str) -> bool:
    if doc is None or not name:
        return False
    try:
        getter = getattr(doc, "getObject", None)
        if getter is not None:
            return getter(name) is not None
    except Exception:
        pass
    try:
        return any(getattr(obj, "Name", None) == name for obj in getattr(doc, "Objects", []) or [])
    except Exception:
        return False


def get_panel_transaction(doc: Any, obj_or_name: Any) -> PanelTransaction | None:
    key = _object_key(doc, obj_or_name)
    if key is None:
        return None
    return _OBJECT_TRANSACTIONS.get(key)


def begin_panel_transaction(doc: Any, label: str, obj_or_name: Any = None) -> PanelTransaction:
    existing = get_panel_transaction(doc, obj_or_name)
    if existing is not None:
        return existing

    session = PanelTransaction(doc=doc, label=label)
    if doc is None:
        return session
    try:
        doc.openTransaction(label)
        session.active = True
    except Exception:
        session.active = False

    if obj_or_name is not None:
        track_temporary_object(session, obj_or_name)
    return session


def track_temporary_object(session: PanelTransaction | None, obj_or_name: Any) -> None:
    if session is None:
        return
    name = _object_name(obj_or_name)
    if not name:
        return
    session.cleanup_names.add(name)
    key = _object_key(session.doc, name)
    if key is not None:
        _OBJECT_TRANSACTIONS[key] = session


def untrack_temporary_object(session: PanelTransaction | None, obj_or_name: Any) -> None:
    if session is None:
        return
    name = _object_name(obj_or_name)
    if not name:
        return
    session.cleanup_names.discard(name)
    key = _object_key(session.doc, name)
    if key is not None and _OBJECT_TRANSACTIONS.get(key) is session:
        _OBJECT_TRANSACTIONS.pop(key, None)


def _clear_session_bindings(session: PanelTransaction | None) -> None:
    if session is None or session.doc is None:
        return
    for key, value in list(_OBJECT_TRANSACTIONS.items()):
        if value is session:
            _OBJECT_TRANSACTIONS.pop(key, None)


def _cleanup_tracked_objects(session: PanelTransaction | None) -> None:
    if session is None or session.doc is None:
        return
    for name in list(session.cleanup_names):
        try:
            if _has_object(session.doc, name):
                session.doc.removeObject(name)
        except Exception:
            pass
    session.cleanup_names.clear()
    try:
        session.doc.recompute()
    except Exception:
        pass


def commit_panel_transaction(session: PanelTransaction | None) -> None:
    if session is None:
        return
    session.cleanup_names.clear()
    _clear_session_bindings(session)
    if session.doc is None or not session.active:
        return
    try:
        session.doc.commitTransaction()
    finally:
        session.active = False


def abort_panel_transaction(session: PanelTransaction | None) -> None:
    if session is None:
        return
    _clear_session_bindings(session)
    if session.doc is not None and session.active:
        try:
            session.doc.abortTransaction()
        finally:
            session.active = False
    else:
        session.active = False
    _cleanup_tracked_objects(session)
