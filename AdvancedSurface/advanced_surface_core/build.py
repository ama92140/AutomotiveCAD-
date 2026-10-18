# -*- coding: utf-8 -*-
"""Common ``Build`` frame of a feature (CATIA CATGmoBaseBuild equivalent).

Order, as read from CATGSMNear::Build / SurfaceSimplificationBuild:
  transaction begin -> read inputs (validate) -> inactive shortcut ->
  TopData (tolerance, journal, algo level) -> compute (operators) ->
  store algo level -> process report -> diagnostics -> transaction end.
On any failure: temporaries are removed and no partial result is kept.

Pure Python: the feature object is accessed through plain attributes so the
frame works with FreeCAD objects and with test doubles alike.
"""
from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from typing import Any, Callable, ContextManager

from advanced_surface_core.config import CURRENT_ALGO_LEVEL, resolve_algo_level
from advanced_surface_core.diagnostic import (
    AsInputError, AsInternalError, Diagnostic, DiagnosticCollector, Severity,
)
from advanced_surface_core.journal import Journal, ProcReport
from advanced_surface_core.op_base import TopData
from advanced_surface_core.tolerance import Tolerance, default_tolerance

__all__ = ["BuildOutcome", "run_build"]


@dataclass
class BuildOutcome:
    success: bool
    shape: Any = None
    inactive: bool = False
    algo_level: int = CURRENT_ALGO_LEVEL
    diagnostics: DiagnosticCollector = field(default_factory=DiagnosticCollector)
    journal: Journal = field(default_factory=Journal)
    proc_report: ProcReport | None = None

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity is Severity.ERROR]


def run_build(feature: Any, read_inputs: Callable[[Any], Any],
              compute: Callable[[Any, TopData], Any], *,
              feature_uid: str | None = None, tolerance: Tolerance | None = None,
              transaction: Callable[[], ContextManager] | None = None,
              progress: Callable[[float, str], None] | None = None,
              interrupt: Callable[[], bool] | None = None,
              is_valid_result: Callable[[Any], bool] | None = None) -> BuildOutcome:
    """Execute one build following the GSD frame.

    ``feature`` attributes used (all optional): ``Active`` (default True),
    ``AlgoLevel``. ``read_inputs(feature)`` returns the validated spec and raises
    ``AsInputError``; ``compute(spec, topdata)`` returns the resulting shape and
    may raise ``AsInputError``/``AsInternalError``. This function never raises.
    """
    uid = feature_uid or str(getattr(feature, "Name", "") or getattr(feature, "uid", "") or "feature")
    level = resolve_algo_level(getattr(feature, "AlgoLevel", None))
    topdata = TopData(tolerance=tolerance or default_tolerance(), journal=Journal(uid.replace(":", "_")),
                      algo_level=level, progress=progress, interrupt=interrupt)
    outcome = BuildOutcome(success=False, algo_level=level, diagnostics=topdata.diagnostics,
                           journal=topdata.journal)
    try:
        ctx = transaction() if transaction is not None else contextlib.nullcontext()
        with ctx:
            try:
                spec = read_inputs(feature)
                if getattr(feature, "Active", True) is False:
                    outcome.inactive = True
                    outcome.success = True            # an inactive feature is not an error
                    outcome.shape = None
                    return outcome
                shape = compute(spec, topdata)
                if shape is None:
                    raise AsInternalError("GSMMODELINTERNAL_ERR_2800")
                if is_valid_result is not None and not is_valid_result(shape):
                    topdata.diagnostics.add(Diagnostic("AS_RESULT_INVALID", Severity.ERROR,
                                                       location=uid))
                    raise _Invalid()
                outcome.shape = shape
                outcome.success = not topdata.diagnostics.has_errors
                outcome.algo_level = topdata.algo_level
                outcome.proc_report = topdata.journal.report()
            except AsInputError as exc:
                topdata.diagnostics.add(exc.diagnostic)
                outcome.success = False
            except AsInternalError as exc:
                topdata.diagnostics.add(exc.diagnostic)
                outcome.success = False
            except _Invalid:
                outcome.success = False
            except Exception as exc:                  # unexpected: convert, never leak
                topdata.diagnostics.add(Diagnostic(
                    "GSMMODELINTERNAL_ERR_900", Severity.ERROR,
                    "Erreur interne : %s" % exc, location=uid,
                    data={"exception": type(exc).__name__}))
                outcome.success = False
            if not outcome.success:
                outcome.shape = None
                outcome.proc_report = None
                topdata.discard_temporaries()
                raise _Abort()                      # make the transaction abort (no partial state)
    except _Abort:
        pass
    except Exception as exc:                          # the transaction itself failed
        topdata.diagnostics.add(Diagnostic("GSMMODELINTERNAL_ERR_900", Severity.ERROR,
                                           "Transaction échouée : %s" % exc, location=uid))
        outcome.success = False
        outcome.shape = None
        topdata.discard_temporaries()
    return outcome


class _Invalid(Exception):
    pass


class _Abort(Exception):
    pass
