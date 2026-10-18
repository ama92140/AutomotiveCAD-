# -*- coding: utf-8 -*-
"""Operator base class (CATIA CATTopOperator / CATTopData equivalent).

``Operator.run()`` returns a CGM-style code: 0 OK, 200 invalid input, 300 internal
error (codes read from CATFrFTopologicalLoftCx2::Run). Subclasses implement
``_run`` and fill ``self._result``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from advanced_surface_core.diagnostic import (
    AsInputError, AsInternalError, Diagnostic, DiagnosticCollector, Severity,
)
from advanced_surface_core.journal import Journal
from advanced_surface_core.tolerance import Tolerance, default_tolerance

__all__ = ["RC_OK", "RC_INVALID_INPUT", "RC_ERROR", "TopData", "Operator"]

RC_OK = 0
RC_INVALID_INPUT = 200
RC_ERROR = 300


@dataclass
class TopData:
    """Per-build context handed to every operator (CATTopData + progress bar)."""
    tolerance: Tolerance = field(default_factory=default_tolerance)
    journal: Journal = field(default_factory=Journal)
    algo_level: int = 1
    diagnostics: DiagnosticCollector = field(default_factory=DiagnosticCollector)
    progress: Callable[[float, str], None] | None = None   # (fraction 0..1, label)
    interrupt: Callable[[], bool] | None = None            # True => abort requested
    _temporaries: list[Callable[[], None]] = field(default_factory=list, repr=False)

    def report_progress(self, fraction: float, label: str = "") -> None:
        if self.progress is not None:
            self.progress(max(0.0, min(1.0, fraction)), label)

    def check_interrupt(self) -> None:
        if self.interrupt is not None and self.interrupt():
            raise AsInternalError("AS_INTERRUPTED", "Calcul interrompu par l'utilisateur.")

    def register_temporary(self, remover: Callable[[], None]) -> None:
        """Register a cleanup for a temporary body (CATTopologicalOperator::RemoveBody)."""
        self._temporaries.append(remover)

    def discard_temporaries(self) -> None:
        while self._temporaries:
            remover = self._temporaries.pop()
            try:
                remover()
            except Exception:  # cleanup must never mask the original failure
                pass


class Operator:
    """Base class. One build => one run (a second run raises, like TopOpIntHybOpInvalidRunManagement_ERR_7551)."""

    name = "Operator"

    def __init__(self, topdata: TopData) -> None:
        self.topdata = topdata
        self._result: Any = None
        self._run_done = False
        self._rc: int | None = None
        self._op_index = topdata.journal.begin_op(self.name)

    # -- implementation hook ---------------------------------------------------
    def _run(self) -> None:  # pragma: no cover - abstract
        raise NotImplementedError

    # -- public API -----------------------------------------------------------
    def run(self) -> int:
        if self._run_done:
            self.topdata.diagnostics.add(Diagnostic(
                "TopOpIntHybOpInvalidRunManagement_ERR_7551", Severity.ERROR, location=self.name))
            return RC_ERROR
        self._run_done = True
        try:
            self._run()
            self._rc = RC_OK
        except AsInputError as exc:
            self.topdata.diagnostics.add(exc.diagnostic)
            self._rc = RC_INVALID_INPUT
        except AsInternalError as exc:
            self.topdata.diagnostics.add(exc.diagnostic)
            self._rc = RC_ERROR
        except Exception as exc:  # unexpected: never leak, convert to internal diagnostic
            self.topdata.diagnostics.add(Diagnostic(
                "GSMMODELINTERNAL_ERR_900", Severity.ERROR,
                "Erreur interne dans %s : %s" % (self.name, exc), location=self.name,
                data={"exception": type(exc).__name__}))
            self._rc = RC_ERROR
        if self._rc != RC_OK:
            self._result = None
        return self._rc

    def result(self) -> Any:
        if not self._run_done:
            raise RuntimeError("%s.result() before run()" % self.name)
        return self._result

    @property
    def return_code(self) -> int | None:
        return self._rc

    def release(self) -> None:
        self._result = None
