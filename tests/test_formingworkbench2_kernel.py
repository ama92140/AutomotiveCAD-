"""Tests for the FormingWorkbench2 simplified pseudo-dynamical kernel."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FormingWorkbench2.solver.base import (  # noqa: E402
    SolverControls, SolverInput, SolverMode)
from FormingWorkbench2.solver import kernel  # noqa: E402


def _input():
    return SolverInput(
        material={"FLD0": 0.28, "Thickness": 1.0},
        sheet={"Length": 500.0, "Width": 350.0},
        blank={"Diameter": 400.0},
        tools=[],
        steps=[
            {"Operation": "Draw", "Depth": 63.0, "BlankHolderForce": 100.0,
             "Friction": 0.1},
            {"Operation": "Trim", "Depth": 10.0, "BlankHolderForce": 0.0,
             "Friction": 0.1},
            {"Operation": "Redraw", "Depth": 21.0, "BlankHolderForce": 50.0,
             "Friction": 0.1},
            {"Operation": "Draw", "Depth": 99.0, "Enabled": False},
        ],
        drawbeads=[{"Force": 50.0}],
        controls=SolverControls(mode=SolverMode.EXPLICIT),
    )


def test_target_matches_empirical():
    die_d = max(20.0, min(500.0, 350.0) * 0.6)
    assert die_d == 210.0
    r1, r2 = 1.0 + 63.0 / die_d, 1.0 + 21.0 / die_d
    major = (math.log(r1) + math.log(r2)) * 0.55
    t1 = (r1 - 1) * 7 * 1.2 + 0.1 * 1.5 + 0.5 * 0.8
    t_trim = (1 + 10.0 / die_d - 1) * 7 * 1.2 + 0.5 * 0.8
    t2 = (r2 - 1) * 7 * 1.2 + 0.05 * 1.5 + 0.5 * 0.8
    thinning = min(80.0, t1 + t_trim + t2)
    minor = -0.5 * major
    fld0 = max(0.02, 0.28 + 0.12 * minor)
    tgt = kernel.target_indicators(_input())
    assert set(tgt) == {"major_strain", "minor_strain", "thinning_percent",
                        "fld0", "safety_margin", "draw_ratio"}
    assert abs(tgt["draw_ratio"] - 400.0 / die_d) < 1e-9
    assert abs(tgt["major_strain"] - major) < 1e-9
    assert abs(tgt["minor_strain"] - minor) < 1e-9
    assert abs(tgt["thinning_percent"] - thinning) < 1e-9
    assert abs(tgt["fld0"] - fld0) < 1e-9
    assert abs(tgt["safety_margin"] - (fld0 - major)) < 1e-9


def test_residual_monotone_decrease():
    data = _input()
    tgt = kernel.target_indicators(data)
    st = kernel.initial_state(data)
    prev = kernel.residual(st, tgt)
    assert prev > 0.0
    for _ in range(60):
        st = kernel.advance(st, tgt, 0.2, relax=1.0)
        cur = kernel.residual(st, tgt)
        assert cur < prev
        prev = cur
    assert prev < 1e-4
    assert st.time > 0.0


def test_advance_never_overshoots():
    data = _input()
    tgt = kernel.target_indicators(data)
    st = kernel.advance(kernel.initial_state(data), tgt, 50.0, relax=5.0)
    for key in tgt:
        assert abs(getattr(st, key) - tgt[key]) < 1e-9


def test_dt_contributions_positive():
    data = _input()
    st = kernel.advance(kernel.initial_state(data),
                        kernel.target_indicators(data), 0.1)
    dts = kernel.dt_contributions(st, data.controls)
    assert set(dts) == {"element", "contact", "mass_scaling", "thermal"}
    assert all(v > 0.0 for v in dts.values())


def test_kernel_deterministic():
    def run():
        data = _input()
        tgt = kernel.target_indicators(data)
        st = kernel.initial_state(data)
        for _ in range(10):
            st = kernel.advance(st, tgt, 0.1)
        return tgt, st, kernel.dt_contributions(st, data.controls)

    assert run() == run()
