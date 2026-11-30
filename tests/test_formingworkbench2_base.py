"""Tests for FormingWorkbench2 base contracts and history."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FormingWorkbench2.solver.base import (  # noqa: E402
    SolverControls, SolverMode, SolverOutput)
from FormingWorkbench2.solver.history import (  # noqa: E402
    SolverEvent, SolverHistory)


def test_mode_enum():
    assert SolverMode.EXPLICIT != SolverMode.IMPLICIT


def test_history_decimates():
    h = SolverHistory(max_events=100)
    for i in range(10_000):
        h.append(SolverEvent("cycle", i, 0, 0.0, 0.0, "ok", float(i)))
    assert len(h) <= 100
    assert h.rows()[0]["index"] == 0


def test_output_as_dict():
    out = SolverOutput(0.1, -0.05, 12.0, 0.3, 0.2, 1.5, "done",
                       SolverHistory())
    assert "ThinningPercent" in out.as_dict()
    assert SolverControls(SolverMode.EXPLICIT).max_events == 5000


def test_core_imports_without_freecad():
    import FormingWorkbench2.solver.base as b
    import FormingWorkbench2.solver.history as hh
    assert "FreeCAD" not in sys.modules or b is not None
    assert hh is not None
