"""Simplified pseudo-dynamical kernel of the headless forming solver.

The kernel is a deterministic numerical stand-in: its internal state is
relaxed toward a closed-form empirical target. The fidelity of the forming
simulation lives in the solver loops (explicit / implicit), not here.

Pure Python: must import with FreeCAD absent.
"""
import math
from dataclasses import dataclass

from .base import SolverControls, SolverInput

INDICATOR_KEYS = ("major_strain", "minor_strain", "thinning_percent",
                  "fld0", "safety_margin", "draw_ratio")

_DRAW_OPERATIONS = ("Draw", "Redraw", "Flange")


@dataclass
class KernelState:
    """Current indicators and elapsed pseudo-time."""
    major_strain: float = 0.0
    minor_strain: float = 0.0
    thinning_percent: float = 0.0
    fld0: float = 0.0
    safety_margin: float = 0.0
    draw_ratio: float = 0.0
    time: float = 0.0


def target_indicators(data: SolverInput) -> dict:
    """Closed-form empirical target (same formulas as the v1 empirical model).

    Mathematics copied from FormingWorkbench/solver/adapter.py
    (PythonFormingSolver.solve); friction comes straight from the step, no
    plugin modifiers (those belong to the solver loop).
    """
    fld0 = float(data.material.get("FLD0") or 0.28)
    blank_d = float(data.blank.get("Diameter") or 400.0)
    sheet_l = float(data.sheet.get("Length") or 500.0)
    sheet_w = float(data.sheet.get("Width") or 350.0)
    die_d = max(20.0, min(sheet_l, sheet_w) * 0.6)
    bead = sum(float(b.get("Force") or 0.0) for b in data.drawbeads)

    major = 0.0
    thinning = 0.0
    for step in (s for s in data.steps if s.get("Enabled", True)):
        depth = float(step.get("Depth") or 0.0)
        bhf = float(step.get("BlankHolderForce") or 0.0)
        mu = float(step.get("Friction") or 0.12)
        step_ratio = 1.0 + depth / max(die_d, 1.0)
        if step.get("Operation") in _DRAW_OPERATIONS:
            major += math.log(max(step_ratio, 1.0)) * 0.55
        step_thinning = (step_ratio - 1.0) * 7.0 * (1.0 + 2.0 * mu)
        step_thinning += (bhf / 1000.0) * 1.5 + (bead / 100.0) * 0.8
        thinning += max(0.0, step_thinning)

    major = max(0.0, major)
    minor = -0.5 * major
    fld0 = max(0.02, fld0 + 0.12 * minor)
    return {
        "major_strain": major,
        "minor_strain": minor,
        "thinning_percent": min(80.0, thinning),
        "fld0": fld0,
        "safety_margin": fld0 - major,
        "draw_ratio": blank_d / die_d,
    }


def initial_state(data: SolverInput) -> KernelState:
    """State with all indicators at zero."""
    return KernelState()


def residual(state: KernelState, target: dict) -> float:
    """Euclidean norm of the gap to the target indicators (>= 0)."""
    return math.sqrt(sum((getattr(state, k) - target[k]) ** 2
                         for k in INDICATOR_KEYS))


def advance(state: KernelState, target: dict, dt: float,
            relax: float = 1.0) -> KernelState:
    """Relax indicators toward the target: new = cur + relax*dt*(target-cur).

    The factor is clamped to [0, 1] so the state never overshoots.
    """
    factor = min(1.0, max(0.0, relax * dt))
    values = {k: getattr(state, k) + factor * (target[k] - getattr(state, k))
              for k in INDICATOR_KEYS}
    return KernelState(time=state.time + max(0.0, dt), **values)


def dt_contributions(state: KernelState, controls: SolverControls) -> dict:
    """Stable time-step contributions, all strictly positive.

    [SOURCE_ID] wiki/pamstamp/30_solver_pipeline.md: the stable time step is
    the minimum of the element, contact, mass-scaling and thermal
    contributions (established). The concrete values below are invented /
    presumed: simple smooth functions of the state and controls.
    """
    safety = max(controls.dt_safety, 1e-6)
    strain = abs(state.major_strain)
    thinning = max(0.0, state.thinning_percent)
    return {
        "element": safety * 1e-3 / (1.0 + strain),
        "contact": safety * 2e-3 / (1.0 + 0.5 * max(0.0, state.draw_ratio)),
        "mass_scaling": safety * 5e-4 * (1.0 + 0.1 * thinning),
        "thermal": safety * 1e-2 / (1.0 + 0.01 * thinning),
    }


__all__ = ["KernelState", "target_indicators", "initial_state", "residual",
           "advance", "dt_contributions", "INDICATOR_KEYS"]
