"""Tests for FormingWorkbench2 convergence criteria."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FormingWorkbench2.solver.base import SolverControls, SolverMode  # noqa: E402
from FormingWorkbench2.solver.convergence import Status, evaluate  # noqa: E402


def test_convergence_transitions():
    c = SolverControls(mode=SolverMode.IMPLICIT, force_tol=1e-3,
                       max_iterations=5)
    assert evaluate(1e-4, None, 1, c) is Status.CONVERGED
    assert evaluate(0.5, 0.2, 2, c) is Status.DIVERGED
    assert evaluate(0.1, 0.2, 5, c) is Status.BAD_CONVERGENCE
    assert evaluate(0.1, 0.2, 2, c) is Status.ITERATING
    assert evaluate(0.1, None, 1, c) is Status.ITERATING
