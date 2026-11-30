"""Convergence criteria of the headless forming solver.

Pure Python: must import with FreeCAD absent. The NO_CONVERGENCE stop
string is not produced here: the implicit solver sets it when the restart
budget is exhausted.
"""
from enum import Enum
from typing import Optional


class Status(Enum):
    CONVERGED = "converged"
    ITERATING = "iterating"
    DIVERGED = "diverged"
    BAD_CONVERGENCE = "bad_convergence"


def evaluate(residual: float, prev_residual: Optional[float],
             iteration: int,
             controls) -> Status:
    """Classify one equilibrium iteration from its force residual."""
    if residual < controls.force_tol:
        return Status.CONVERGED
    if prev_residual is not None and residual > prev_residual:
        return Status.DIVERGED
    if iteration >= controls.max_iterations:
        return Status.BAD_CONVERGENCE
    return Status.ITERATING
