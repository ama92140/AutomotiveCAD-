"""Tests for the FormingWorkbench2 incremental implicit solver."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FormingWorkbench2.solver.base import (  # noqa: E402
    SolverControls, SolverInput, SolverMode)
from FormingWorkbench2.solver.history import SolverHistory  # noqa: E402
from FormingWorkbench2.solver import kernel  # noqa: E402
from FormingWorkbench2.solver.explicit import (  # noqa: E402
    ExplicitDynamicSolver)
from FormingWorkbench2.solver.implicit import (  # noqa: E402
    IncrementalImplicitSolver)


def _input(**controls):
    return SolverInput(
        material={"FLD0": 0.28, "Thickness": 1.0},
        sheet={"Length": 500.0, "Width": 350.0},
        blank={"Diameter": 400.0},
        tools=[],
        steps=[{"Operation": "Draw", "Depth": 63.0,
                "BlankHolderForce": 100.0, "Friction": 0.1}],
        drawbeads=[{"Force": 50.0}],
        controls=SolverControls(mode=SolverMode.IMPLICIT, **controls),
    )


def _rollbacks(out):
    return [r for r in out.history.rows() if r["decision"] == "rollback"]


def test_implicit_converges_to_target():
    data = _input()
    out = IncrementalImplicitSolver().solve(data)
    expected = kernel.target_indicators(data)
    assert out.thinning_percent == pytest.approx(
        expected["thinning_percent"], rel=1e-6)
    assert out.stop_reason == "CONVERGED"


def test_implicit_history_has_iterations():
    out = IncrementalImplicitSolver().solve(_input())
    rows = [r for r in out.history.rows() if r["phase"] == "iteration"]
    assert rows
    first = [r for r in rows if r["index"] == 0]
    res = [r["residual"] for r in first]
    assert len(res) >= 2
    assert all(b < a for a, b in zip(res, res[1:]))
    assert first[-1]["decision"] == "converged"


def test_implicit_rollback_on_fault():
    state = {"done": False}

    def fault(increment, iteration, restarts):
        if increment == 1 and iteration == 2 and not state["done"]:
            state["done"] = True
            return True
        return False

    out = IncrementalImplicitSolver().solve(_input(), fault=fault)
    assert len(_rollbacks(out)) == 1
    assert out.stop_reason == "CONVERGED"
    rows = out.history.rows()
    dts = [r["dt"] for r in rows if r["phase"] == "iteration"]
    assert min(dts) < max(dts)  # step was reduced after rollback


def test_implicit_budget_exhaustion():
    out = IncrementalImplicitSolver().solve(
        _input(restart_budget=3), fault=lambda i, it, r: True)
    assert out.stop_reason == "NO_CONVERGENCE"
    assert len(_rollbacks(out)) == 3


def test_implicit_deterministic():
    a = IncrementalImplicitSolver().solve(_input())
    b = IncrementalImplicitSolver().solve(_input())
    assert a.as_dict() == b.as_dict()
    assert a.history.rows() == b.history.rows()


def test_implicit_honors_empty_caller_history():
    hist = SolverHistory(max_events=7)
    out = IncrementalImplicitSolver().solve(_input(), history=hist)
    assert out.history is hist
    assert len(hist) >= 1


def test_implicit_cancel():
    out = IncrementalImplicitSolver().solve(
        _input(), should_cancel=lambda: True)
    assert out.stop_reason == "USER"


def test_cross_engine_agreement():
    data = _input()
    exp = ExplicitDynamicSolver().solve(data)
    imp = IncrementalImplicitSolver().solve(data)
    assert imp.thinning_percent == pytest.approx(exp.thinning_percent,
                                                 rel=1e-3)
    assert imp.major_strain == pytest.approx(exp.major_strain, rel=1e-3)
