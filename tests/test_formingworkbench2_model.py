"""Tests for FormingWorkbench2 document objects and the to_input bridge."""
import types

import pytest

from FormingWorkbench2.model import objects
from FormingWorkbench2.solver.base import SolverInput, SolverMode


def _stub_project(mode="Explicit"):
    ns = types.SimpleNamespace
    steps = [ns(Operation="Draw", Depth=40.0, BlankHolderForce=100.0,
                Friction=0.12, DrawbeadForce=5.0, Enabled=True)]
    return ns(
        Material=ns(MaterialName="DC04", FLD0=0.3, Thickness=1.0),
        Sheet=ns(Length=500.0, Width=400.0),
        Blank=ns(Diameter=300.0, Thickness=1.0),
        Tools=[],
        ProcessSteps=steps,
        Drawbeads=[ns(Force=7.0)],
        Settings=ns(Mode=mode, RestartBudget=3, MaxIterations=15,
                    ForceTol=1e-2, DispTol=2e-2, EnergyTol=3e-3,
                    StopTime=2.0, StopStroke=40.0, CpuLimitS=60.0,
                    SensorThinningMax=25.0, DtSafety=0.8, MaxEvents=100),
    )


def test_to_input_from_stub():
    data = objects.to_input(_stub_project())
    assert isinstance(data, SolverInput)
    assert data.controls.mode == SolverMode.EXPLICIT
    assert data.controls.restart_budget == 3
    assert data.controls.max_events == 100
    assert data.material["FLD0"] == 0.3
    assert data.sheet == {"Length": 500.0, "Width": 400.0}
    assert data.blank["Diameter"] == 300.0
    assert data.steps[0]["Operation"] == "Draw"
    assert data.steps[0]["Depth"] == 40.0
    assert data.drawbeads == [{"Force": 7.0}]


def test_to_input_implicit():
    data = objects.to_input(_stub_project("Implicit"))
    assert data.controls.mode == SolverMode.IMPLICIT


def test_type_names_are_v2_prefixed():
    assert objects.FORMING_TYPES
    for value in objects.FORMING_TYPES.values():
        assert value.startswith("Forming2")
    assert set(objects.FORMING_TYPES) == set(objects._FACTORIES)


def test_object_creation():
    App = pytest.importorskip("FreeCAD")
    doc = App.newDocument("T8")
    project = objects.ensure_project(doc)
    assert project.FormingType == "Forming2Project"
    assert project.Settings.Mode == "Explicit"
    assert project.Settings.MaxEvents == 5000
