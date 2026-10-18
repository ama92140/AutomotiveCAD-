# -*- coding: utf-8 -*-
"""Replace an input reference of a feature (CATIA ``CATGmoReplace::Replace`` equivalent).

Walks every link attribute of an object and substitutes ``old`` by ``new``.
CATIA order is kept: first every concerned link is set to null
(``SetLinksToNul``), then the new reference is assigned; special attributes
(orientation flags, local invert) get a hook for recomputation. The operation
is atomic: if anything fails the previous values are restored.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

__all__ = ["LinkAccess", "ReplaceReport", "replace_input", "freecad_link_access"]


@dataclass
class ReplaceReport:
    changed: list[tuple[str, str]] = field(default_factory=list)   # (attribute, kind) where kind in single|list|sub
    skipped: list[str] = field(default_factory=list)
    rolled_back: bool = False
    restore_failed: list[str] = field(default_factory=list)   # attributes that could not be restored
    error: str = ""

    @property
    def count(self) -> int:
        return len(self.changed)


class LinkAccess:
    """Adapter exposing link attributes of an object: ``names()``, ``get(name)``, ``set(name, value)``.

    Values are: a reference ``x`` (single), a list of references (list), or a
    tuple ``(x, [sub, ...])`` (PropertyLinkSub). ``None`` means unset.
    """

    def names(self) -> Iterable[str]:  # pragma: no cover - interface
        raise NotImplementedError

    def get(self, name: str) -> Any:  # pragma: no cover
        raise NotImplementedError

    def set(self, name: str, value: Any) -> None:  # pragma: no cover
        raise NotImplementedError


def _same(a: Any, b: Any) -> bool:
    return a is b or (a == b if type(a) is type(b) else False)


def _replace_value(value: Any, old: Any, new: Any):
    """Return (new_value, kind) or (None, None) when ``old`` is not referenced."""
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], (list, tuple)):
        if _same(value[0], old):
            return (new, list(value[1])), "sub"
        return None, None
    if isinstance(value, list):
        if any(_same(v, old) or (isinstance(v, tuple) and v and _same(v[0], old)) for v in value):
            out = []
            for v in value:
                if _same(v, old):
                    out.append(new)
                elif isinstance(v, tuple) and v and _same(v[0], old):
                    out.append((new,) + tuple(v[1:]))
                else:
                    out.append(v)
            return out, "list"
        return None, None
    if value is not None and _same(value, old):
        return new, "single"
    return None, None


def _null_of(kind: str) -> Any:
    return [] if kind == "list" else None


def replace_input(access: LinkAccess, old: Any, new: Any, *,
                  orientation_hook: Callable[[str, Any], None] | None = None,
                  skip: Iterable[str] = ()) -> ReplaceReport:
    """Replace ``old`` by ``new`` in all link attributes. Atomic."""
    report = ReplaceReport()
    if new is None:
        report.error = "new reference is None"
        return report
    skipset = set(skip)
    plan: list[tuple[str, Any, Any, str]] = []        # (attr, previous, replacement, kind)
    for name in access.names():
        if name in skipset:
            report.skipped.append(name)
            continue
        prev = access.get(name)
        repl, kind = _replace_value(prev, old, new)
        if kind is not None:
            plan.append((name, prev, repl, kind))
    if not plan:
        return report
    done: list[tuple[str, Any]] = []
    try:
        for name, prev, _repl, kind in plan:          # 1) SetLinksToNul
            access.set(name, _null_of(kind))
            done.append((name, prev))
        for name, _prev, repl, kind in plan:          # 2) assign the new reference
            access.set(name, repl)
            report.changed.append((name, kind))
            if orientation_hook is not None and name.lower().endswith(("orientation", "inverse", "reversed")):
                orientation_hook(name, repl)
    except Exception as exc:                          # atomic: restore everything
        for name, prev in reversed(done):
            try:
                access.set(name, prev)
            except Exception:
                report.restore_failed.append(name)
        report.changed.clear()
        report.rolled_back = True
        report.error = str(exc)
    return report


class _FreeCADLinks(LinkAccess):
    _LINK_TYPES = ("App::PropertyLink", "App::PropertyLinkSub", "App::PropertyLinkList",
                   "App::PropertyLinkSubList")

    def __init__(self, obj: Any) -> None:
        self.obj = obj

    def names(self):
        for name in getattr(self.obj, "PropertiesList", []):
            try:
                tid = self.obj.getTypeIdOfProperty(name)
            except Exception:
                continue
            if tid in self._LINK_TYPES:
                yield name

    def get(self, name):
        return getattr(self.obj, name)

    def set(self, name, value):
        setattr(self.obj, name, value)


def freecad_link_access(obj: Any) -> LinkAccess:
    """Adapter for a FreeCAD document object (link properties only)."""
    return _FreeCADLinks(obj)
