# -*- coding: utf-8 -*-
"""Topological journal and process report (CATIA CATCGMJournalList / CATIMfProcReport equivalent).

Each operator reports what it did to sub-elements (created / modified / deleted /
kept). The journal is the raw record; ``ProcReport`` is the query view used by
downstream features to follow an element through the construction history.

Design choice A (see CAHIER_DES_CHARGES 3.4): explicit journal with stable ids,
independent from the FreeCAD ElementMap.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Iterable

__all__ = ["Kind", "JournalEntry", "Journal", "ProcReport", "ElementIds"]


class Kind(str, Enum):
    CREATED = "created"
    MODIFIED = "modified"
    DELETED = "deleted"
    KEPT = "kept"


@dataclass(frozen=True)
class JournalEntry:
    op: str                       # operator name, e.g. "TrimShell"
    op_index: int                 # position of the operator in the build
    kind: Kind
    inputs: tuple[str, ...] = ()  # element ids consumed / modified
    outputs: tuple[str, ...] = () # element ids produced
    role: str = ""                # free-form role label ("cut_edge", "skin", ...)

    def to_dict(self) -> dict:
        return {"op": self.op, "op_index": self.op_index, "kind": self.kind.value,
                "inputs": list(self.inputs), "outputs": list(self.outputs), "role": self.role}

    @classmethod
    def from_dict(cls, d: dict) -> "JournalEntry":
        return cls(d["op"], int(d["op_index"]), Kind(d["kind"]), tuple(d.get("inputs", ())),
                   tuple(d.get("outputs", ())), d.get("role", ""))


class ElementIds:
    """Deterministic stable ids: ``<feature_uid>:<op_index>:<role>:<ordinal>``.

    Same inputs + same topology => same ids after a recompute; that is what
    keeps downstream references valid.
    """

    def __init__(self, feature_uid: str) -> None:
        if ":" in feature_uid:
            raise ValueError("feature_uid must not contain ':'")
        self.feature_uid = feature_uid
        self._counters: dict[tuple[int, str], int] = {}

    def next(self, op_index: int, role: str) -> str:
        if ":" in role:
            raise ValueError("role must not contain ':'")
        key = (op_index, role)
        n = self._counters.get(key, 0)
        self._counters[key] = n + 1
        return "%s:%d:%s:%d" % (self.feature_uid, op_index, role, n)

    def many(self, op_index: int, role: str, count: int) -> list[str]:
        return [self.next(op_index, role) for _ in range(count)]


class Journal:
    """Append-only record of operator actions during one build."""

    def __init__(self, feature_uid: str = "") -> None:
        self.feature_uid = feature_uid
        self.ids = ElementIds(feature_uid) if feature_uid else None
        self._entries: list[JournalEntry] = []
        self._op_names: list[str] = []

    # -- operators ----------------------------------------------------------
    def begin_op(self, name: str) -> int:
        self._op_names.append(name)
        return len(self._op_names) - 1

    def _op(self, op: int | str) -> tuple[str, int]:
        if isinstance(op, int):
            if not 0 <= op < len(self._op_names):
                raise IndexError("unknown operator index %d" % op)
            return self._op_names[op], op
        # by name: use the last operator with that name, or open one
        for i in range(len(self._op_names) - 1, -1, -1):
            if self._op_names[i] == op:
                return op, i
        return op, self.begin_op(op)

    # -- reports ------------------------------------------------------------
    def report_creation(self, op: int | str, outputs: Iterable[str], inputs: Iterable[str] = (), role: str = "") -> None:
        name, idx = self._op(op)
        self._entries.append(JournalEntry(name, idx, Kind.CREATED, tuple(inputs), tuple(outputs), role))

    def report_modification(self, op: int | str, inputs: Iterable[str], outputs: Iterable[str], role: str = "") -> None:
        """``inputs`` were replaced by ``outputs`` (1->1 modification, 1->n split, n->1 merge)."""
        name, idx = self._op(op)
        ins, outs = tuple(inputs), tuple(outputs)
        if not ins or not outs:
            raise ValueError("a modification needs inputs and outputs")
        self._entries.append(JournalEntry(name, idx, Kind.MODIFIED, ins, outs, role))

    def report_deletion(self, op: int | str, inputs: Iterable[str], role: str = "") -> None:
        name, idx = self._op(op)
        self._entries.append(JournalEntry(name, idx, Kind.DELETED, tuple(inputs), (), role))

    def report_keeping(self, op: int | str, ids: Iterable[str], role: str = "") -> None:
        name, idx = self._op(op)
        ids = tuple(ids)
        self._entries.append(JournalEntry(name, idx, Kind.KEPT, ids, ids, role))

    @property
    def entries(self) -> list[JournalEntry]:
        return list(self._entries)

    # -- (de)serialisation ----------------------------------------------------
    def to_json(self) -> str:
        return json.dumps({"feature_uid": self.feature_uid, "ops": self._op_names,
                           "entries": [e.to_dict() for e in self._entries]}, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> "Journal":
        data = json.loads(text) if text else {}
        j = cls(data.get("feature_uid", ""))
        j._op_names = list(data.get("ops", []))
        j._entries = [JournalEntry.from_dict(d) for d in data.get("entries", [])]
        return j

    def report(self) -> "ProcReport":
        return ProcReport(self._entries)


class ProcReport:
    """Query view over journal entries (who became what)."""

    def __init__(self, entries: Iterable[JournalEntry]) -> None:
        self._succ: dict[str, list[str]] = {}
        self._pred: dict[str, list[str]] = {}
        self._deleted: set[str] = set()
        self._created: set[str] = set()
        self._kept: set[str] = set()
        for e in entries:
            if e.kind is Kind.CREATED:
                self._created.update(e.outputs)
            elif e.kind is Kind.MODIFIED:
                for i in e.inputs:
                    self._succ.setdefault(i, []).extend(o for o in e.outputs if o not in self._succ.get(i, []))
                for o in e.outputs:
                    self._pred.setdefault(o, []).extend(i for i in e.inputs if i not in self._pred.get(o, []))
            elif e.kind is Kind.DELETED:
                self._deleted.update(e.inputs)
            elif e.kind is Kind.KEPT:
                self._kept.update(e.inputs)

    def is_deleted(self, element_id: str) -> bool:
        return element_id in self._deleted and element_id not in self._succ

    def successors(self, element_id: str) -> list[str]:
        """Direct successors (the element was modified into these)."""
        return list(self._succ.get(element_id, ()))

    def predecessors(self, element_id: str) -> list[str]:
        return list(self._pred.get(element_id, ()))

    def descendants(self, element_id: str) -> list[str]:
        """Terminal successors reachable by following modifications (leaf ids, in first-seen order)."""
        out: list[str] = []
        seen: set[str] = set()
        stack = [element_id]
        while stack:
            cur = stack.pop(0)
            if cur in seen:
                continue
            seen.add(cur)
            nxt = self._succ.get(cur)
            if nxt:
                stack.extend(nxt)
            elif cur != element_id and cur not in self._deleted:
                out.append(cur)
        return out

    @property
    def created(self) -> set[str]:
        return set(self._created)

    @property
    def deleted(self) -> set[str]:
        return set(self._deleted)

    @property
    def kept(self) -> set[str]:
        return set(self._kept)
