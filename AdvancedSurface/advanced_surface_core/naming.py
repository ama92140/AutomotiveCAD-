# -*- coding: utf-8 -*-
"""Persistent references to sub-elements and their resolution after a rebuild.

Resolution order (CAHIER_DES_CHARGES 3.4):
  1. exact id still alive;
  2. forwarded through the process report (modification chain);
  3. disambiguation by kind and proximity to the stored reference point;
  4. proximity fallback among same-kind alive elements (bounded distance);
  5. lost.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Sequence

from advanced_surface_core.diagnostic import Diagnostic, Severity
from advanced_surface_core.journal import ProcReport
from advanced_surface_core.tolerance import Tolerance, default_tolerance

__all__ = ["Reference", "ElementInfo", "Status", "Resolution", "resolve"]


@dataclass(frozen=True)
class Reference:
    """What a downstream feature stores to point to an upstream sub-element."""
    as_id: str
    kind: str = ""                       # "face" | "edge" | "vertex" | ""
    ref_point: tuple[float, float, float] | None = None  # a point on the element when the ref was made

    def to_dict(self) -> dict:
        return {"as_id": self.as_id, "kind": self.kind,
                "ref_point": list(self.ref_point) if self.ref_point else None}

    @classmethod
    def from_dict(cls, d: dict) -> "Reference":
        rp = d.get("ref_point")
        return cls(d["as_id"], d.get("kind", ""), tuple(rp) if rp else None)


@dataclass(frozen=True)
class ElementInfo:
    """An alive element of the rebuilt upstream feature."""
    as_id: str
    kind: str = ""
    ref_point: tuple[float, float, float] | None = None


class Status(str, Enum):
    EXACT = "exact"
    FORWARDED = "forwarded"
    DISAMBIGUATED = "disambiguated"
    PROXIMITY = "proximity"
    AMBIGUOUS = "ambiguous"
    LOST = "lost"


@dataclass
class Resolution:
    status: Status
    as_id: str | None = None
    candidates: list[str] = field(default_factory=list)
    diagnostic: Diagnostic | None = None

    @property
    def ok(self) -> bool:
        return self.as_id is not None and self.status not in (Status.AMBIGUOUS, Status.LOST)


def _dist(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def _nearest(ref: Reference, cands: Iterable[ElementInfo], tol: Tolerance):
    """Return (best, ambiguous) among candidates by distance to ref.ref_point."""
    scored = []
    for c in cands:
        if ref.ref_point is None or c.ref_point is None:
            continue
        scored.append((_dist(ref.ref_point, c.ref_point), c))
    scored.sort(key=lambda t: t[0])
    if not scored:
        return None, False, None
    best_d, best = scored[0]
    ambiguous = len(scored) > 1 and (scored[1][0] - best_d) < tol.resolution_length
    return best, ambiguous, best_d


def resolve(ref: Reference, alive: Sequence[ElementInfo], report: ProcReport | None = None,
            tol: Tolerance | None = None, max_distance: float | None = None) -> Resolution:
    tol = tol or default_tolerance()
    max_distance = tol.large_resolution_length if max_distance is None else max_distance
    by_id = {e.as_id: e for e in alive}

    if ref.as_id in by_id:
        return Resolution(Status.EXACT, ref.as_id)

    if report is not None:
        if report.is_deleted(ref.as_id):
            return _lost(ref, "supprimé par l'historique")
        leaves = [i for i in report.descendants(ref.as_id) if i in by_id]
        if len(leaves) == 1:
            return Resolution(Status.FORWARDED, leaves[0], leaves)
        if len(leaves) > 1:
            cands = [by_id[i] for i in leaves if not ref.kind or by_id[i].kind in ("", ref.kind)]
            best, ambiguous, _d = _nearest(ref, cands, tol)
            if best is not None and not ambiguous:
                return Resolution(Status.DISAMBIGUATED, best.as_id, [c.as_id for c in cands])
            return _ambiguous(ref, [c.as_id for c in cands] or leaves)

    same_kind = [e for e in alive if not ref.kind or e.kind in ("", ref.kind)]
    best, ambiguous, d = _nearest(ref, same_kind, tol)
    if best is not None and d is not None and d <= max_distance:
        if ambiguous:
            return _ambiguous(ref, [best.as_id])
        return Resolution(Status.PROXIMITY, best.as_id, [best.as_id])
    return _lost(ref, "aucun candidat à proximité")


def _lost(ref: Reference, why: str) -> Resolution:
    return Resolution(Status.LOST, None, [], Diagnostic(
        "AS_ELEMENT_LOST", Severity.ERROR, "Élément référencé introuvable (%s)." % why,
        elements=[ref.as_id]))


def _ambiguous(ref: Reference, cands: list[str]) -> Resolution:
    return Resolution(Status.AMBIGUOUS, None, cands, Diagnostic(
        "AS_ELEMENT_AMBIGUOUS", Severity.WARNING, elements=[ref.as_id] + cands))
