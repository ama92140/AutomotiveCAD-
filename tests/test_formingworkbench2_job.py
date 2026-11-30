"""Tests for FormingWorkbench2 project serialization and deck I/O."""
import json
import types

import pytest

from FormingWorkbench2.deckio import deck
from FormingWorkbench2.model import job, objects
from FormingWorkbench2.solver.base import SolverMode


def _stub_project(mode="Implicit"):
    ns = types.SimpleNamespace
    return ns(
        JobName="Door",
        Material=ns(MaterialName="DC04", FLD0=0.3, Thickness=1.0),
        Sheet=ns(Length=500.0, Width=400.0),
        Blank=ns(Diameter=300.0, Thickness=1.0),
        Tools=[],
        ProcessSteps=[ns(Operation="Draw", Depth=40.0,
                         BlankHolderForce=100.0, Friction=0.12,
                         DrawbeadForce=5.0, Enabled=True)],
        Drawbeads=[ns(Force=7.0)],
        Settings=ns(Mode=mode, RestartBudget=3, MaxIterations=15,
                    ForceTol=1e-2, DispTol=2e-2, EnergyTol=3e-3,
                    StopTime=2.0, StopStroke=40.0, CpuLimitS=60.0,
                    SensorThinningMax=25.0, DtSafety=0.8, MaxEvents=100),
    )


def test_to_dict_from_stub():
    data = job.to_dict(_stub_project())
    assert data["format"] == "FormingWorkbench2Job/1"
    assert data["jobName"] == "Door"
    assert data["steps"][0]["Operation"] == "Draw"
    assert data["settings"]["Mode"] == "Implicit"
    assert data["settings"]["MaxEvents"] == 100
    assert data["drawbeads"] == [{"Shape": "Round", "Force": 7.0,
                                  "Height": 0.0}]
    json.dumps(data)  # must be JSON-serializable


def test_export_deck_round_trips_controls(tmp_path):
    project = _stub_project()
    path = tmp_path / "job.deck"
    job.export_deck(project, str(path))
    back = deck.read_deck(path.read_text(encoding="utf-8"))
    assert back.controls.mode == SolverMode.IMPLICIT
    assert back.controls.force_tol == 1e-2
    assert back.controls.energy_tol == 3e-3
    ref = objects.to_input(project)
    assert back.controls == ref.controls


def test_from_dict_save_load_round_trip(tmp_path):
    App = pytest.importorskip("FreeCAD")
    doc = App.newDocument("T9")
    project = job.from_dict(doc, job.to_dict(_stub_project()))
    assert project.Settings.Mode == "Implicit"
    assert project.ProcessSteps[0].Depth == 40.0
    path = tmp_path / "job.json"
    job.save(project, str(path))
    doc2 = App.newDocument("T9b")
    again = job.load(doc2, str(path))
    assert job.to_dict(again) == job.to_dict(project)


def test_import_deck(tmp_path):
    App = pytest.importorskip("FreeCAD")
    path = tmp_path / "job.deck"
    job.export_deck(_stub_project(), str(path))
    project = job.import_deck(App.newDocument("T9c"), str(path))
    assert project.Settings.Mode == "Implicit"
    assert project.Settings.MaxEvents == 100
