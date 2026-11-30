"""Tests for FormingWorkbench2 stable timestep and stop reasons."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FormingWorkbench2.solver.base import SolverControls, SolverMode  # noqa: E402
from FormingWorkbench2.solver.kernel import KernelState  # noqa: E402
from FormingWorkbench2.solver import stepping  # noqa: E402


def _controls(**kw):
    return SolverControls(mode=SolverMode.EXPLICIT, **kw)


def test_stable_timestep_is_safety_times_min():
    c = _controls(dt_safety=0.5)
    contribs = {"element": 4.0, "contact": 2.0,
                "mass_scaling": 3.0, "thermal": 8.0}
    assert stepping.stable_timestep(contribs, c) == 1.0


def test_stop_reason_priority():
    c = _controls(stop_time=1.0, cpu_limit_s=10.0, sensor_thinning_max=30.0)
    done = KernelState(time=1.0, thinning_percent=50.0)
    assert stepping.stop_reason(done, c, 100.0, True) == "USER"
    assert stepping.stop_reason(done, c, 100.0, False) == "CPU"
    assert stepping.stop_reason(done, c, 1.0, False) == "END_TIME"
    mid = KernelState(time=0.5, thinning_percent=50.0)
    assert stepping.stop_reason(mid, c, 1.0, False) == "SENSOR"
    ok = KernelState(time=0.5, thinning_percent=5.0)
    assert stepping.stop_reason(ok, c, 1.0, False) is None


def test_stop_reason_stroke_and_inactive_controls():
    c = _controls(stop_stroke=10.0)
    s = KernelState(time=0.5)
    s.stroke = 12.0
    assert stepping.stop_reason(s, c, 0.0, False) == "STROKE"
    assert stepping.stop_reason(KernelState(time=0.5), _controls(),
                                1e9, False) is None


def test_end_time_inactive_when_stop_time_zero():
    c = _controls(stop_time=0.0)
    assert stepping.stop_reason(KernelState(time=5.0), c, 0.0, False) is None


def test_cpu_inactive_when_limit_zero():
    c = _controls(stop_time=10.0, cpu_limit_s=0.0)
    assert stepping.stop_reason(KernelState(time=0.1), c, 1e9, False) is None


def test_sensor_inactive_when_threshold_zero():
    c = _controls(stop_time=10.0, sensor_thinning_max=0.0)
    s = KernelState(time=0.1, thinning_percent=99.0)
    assert stepping.stop_reason(s, c, 0.0, False) is None
