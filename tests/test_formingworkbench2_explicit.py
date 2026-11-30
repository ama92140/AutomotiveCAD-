"""Tests for the FormingWorkbench2 explicit dynamic solver."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FormingWorkbench2.solver.base import (  # noqa: E402
    SolverControls, SolverInput, SolverMode)
from FormingWorkbench2.solver.history import SolverHistory  # noqa: E402
from FormingWorkbench2.solver import explicit  # noqa: E402
from FormingWorkbench2.solver import kernel  # noqa: E402
from FormingWorkbench2.solver.explicit import (  # noqa: E402
    ExplicitDynamicSolver)


def _input():
    return SolverInput(
        material={"FLD0": 0.28, "Thickness": 1.0},
        sheet={"Length": 500.0, "Width": 350.0},
        blank={"Diameter": 400.0},
        tools=[],
        steps=[{"Operation": "Draw", "Depth": 63.0,
                "BlankHolderForce": 100.0, "Friction": 0.1}],
        drawbeads=[{"Force": 50.0}],
        controls=SolverControls(mode=SolverMode.EXPLICIT),
    )


def test_explicit_converges_to_target():
    data = _input()
    out = ExplicitDynamicSolver().solve(data)
    expected = kernel.target_indicators(data)["thinning_percent"]
    assert out.thinning_percent == pytest.approx(expected, rel=1e-6)


def test_explicit_history_has_cycles():
    out = ExplicitDynamicSolver().solve(_input())
    rows = out.history.rows()
    assert len(out.history) >= 1
    assert all(r["dt"] > 0 for r in rows)
    res = [r["residual"] for r in rows]
    assert all(b <= a for a, b in zip(res, res[1:]))
    assert res[-1] < res[0]


def test_explicit_stop_reason_end_time():
    out = ExplicitDynamicSolver().solve(_input())
    assert out.stop_reason == "END_TIME"


def test_explicit_cancel():
    out = ExplicitDynamicSolver().solve(_input(), should_cancel=lambda: True)
    assert out.stop_reason == "USER"
    assert len(out.history) >= 1


def test_explicit_progress_called():
    calls = []
    ExplicitDynamicSolver().solve(
        _input(), progress=lambda pct, msg: calls.append(pct))
    assert calls and calls[-1] == 100


def test_explicit_deterministic():
    a = ExplicitDynamicSolver().solve(_input())
    b = ExplicitDynamicSolver().solve(_input())
    assert a.as_dict() == b.as_dict()
    assert a.history.rows() == b.history.rows()


def test_explicit_uses_caller_empty_history():
    h = SolverHistory()
    out = ExplicitDynamicSolver().solve(_input(), history=h)
    assert out.history is h
    assert len(h) > 0


def test_explicit_max_cycles_cap(monkeypatch):
    monkeypatch.setattr(explicit, "MAX_CYCLES", 5)
    data = _input()
    data.controls.stop_time = 0.0
    out = ExplicitDynamicSolver().solve(data)
    assert out.stop_reason == "MAX_CYCLES"
    assert len(out.history) == 5
