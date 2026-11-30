"""Tests for FormingWorkbench2 deck and results I/O."""
import builtins
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FormingWorkbench2.deckio.deck import DeckError, read_deck, write_deck  # noqa: E402
from FormingWorkbench2.deckio.results import read_results, write_results  # noqa: E402
from FormingWorkbench2.solver.base import (  # noqa: E402
    SolverControls, SolverInput, SolverMode, SolverOutput)
from FormingWorkbench2.solver.history import (  # noqa: E402
    SolverEvent, SolverHistory)


def _input(mode=SolverMode.EXPLICIT):
    return SolverInput(
        material={"name": "DC04", "E": 2.1e11, "nu": 0.3, "n": 0.21},
        sheet={"thickness": 0.8, "mesh": [10, 20]},
        blank={"length": 400.0, "width": 300.5},
        tools=[{"name": "punch", "speed": 1.0 / 3.0}],
        steps=[{"name": "draw", "stroke": 60.0}, {"name": "trim", "n": 2}],
        drawbeads=[{"id": 1, "force": 12.5}, {"id": 2, "force": 0.1}],
        controls=SolverControls(mode=mode, restart_budget=7, force_tol=2e-3,
                                stop_stroke=55.5, max_events=123),
    )


def _output():
    h = SolverHistory()
    for i in range(3):
        h.append(SolverEvent("cycle", i, 0, 0.5 / (i + 1), 1e-6, "ok", i * 0.1))
    return SolverOutput(0.2, -0.05, 12.5, 0.3, 0.1, 1.8, "completed", h)


def test_deck_round_trip():
    for mode in SolverMode:
        data = _input(mode)
        text = write_deck(data)
        assert read_deck(text) == data
        assert write_deck(read_deck(text)) == text


def test_deck_version_required():
    with pytest.raises(DeckError):
        read_deck("NODE 1 0 0 0")
    with pytest.raises(DeckError):
        read_deck("FORMINGDECK 9\nANALYSIS EXPLICIT")


def test_deck_analysis_mode():
    text = write_deck(_input(SolverMode.IMPLICIT))
    assert text.startswith("FORMINGDECK 2\n")
    assert "ANALYSIS IMPLICIT" in text


def test_results_json_fallback(monkeypatch, tmp_path):
    real_import = builtins.__import__

    def fake(name, *a, **k):
        if name == "h5py":
            raise ImportError("blocked")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake)
    path = str(tmp_path / "res.json")
    assert write_results(path, _output()) == "json"
    res = read_results(path)
    assert res["indicators"]["MajorStrain"] == 0.2
    assert res["stop_reason"] == "completed"
    assert res["history"] == _output().history.rows()


def test_results_hdf5_if_available(tmp_path):
    pytest.importorskip("h5py")
    path = str(tmp_path / "res.h5")
    assert write_results(path, _output()) == "hdf5"
    res = read_results(path)
    assert res["indicators"]["DrawRatio"] == 1.8
    assert res["stop_reason"] == "completed"
    assert res["history"] == _output().history.rows()


def test_deck_unknown_keyword():
    text = write_deck(_input()) + "BOGUS 1\n"
    with pytest.raises(DeckError):
        read_deck(text)


def test_deck_unknown_control():
    text = write_deck(_input()) + "CONTROL nope 1\n"
    with pytest.raises(DeckError):
        read_deck(text)
