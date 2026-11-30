"""Solver defaults must have a single source of truth: SolverControls."""
from FormingWorkbench2.model import job, objects
from FormingWorkbench2.solver.base import SolverControls, SolverMode

_MAP = {"RestartBudget": "restart_budget", "MaxIterations": "max_iterations",
        "MaxEvents": "max_events", "ForceTol": "force_tol",
        "DispTol": "disp_tol", "EnergyTol": "energy_tol",
        "StopTime": "stop_time", "StopStroke": "stop_stroke",
        "CpuLimitS": "cpu_limit_s",
        "SensorThinningMax": "sensor_thinning_max", "DtSafety": "dt_safety"}


def test_job_settings_defaults_match_controls():
    c = SolverControls(mode=SolverMode.EXPLICIT)
    table = dict(job._SETTINGS)
    assert table["Mode"] == "Explicit"
    for prop, attr in _MAP.items():
        assert table[prop] == getattr(c, attr), prop
    assert set(table) == set(_MAP) | {"Mode"}


def test_solver_settings_property_defaults_match_controls():
    c = SolverControls(mode=SolverMode.EXPLICIT)
    table = dict(objects.SETTINGS_INT_DEFAULTS
                 + objects.SETTINGS_FLOAT_DEFAULTS)
    assert set(table) == set(_MAP)
    for prop, attr in _MAP.items():
        assert table[prop] == getattr(c, attr), prop
