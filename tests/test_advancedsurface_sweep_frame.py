# -*- coding: utf-8 -*-
"""Sweep dans le cadre de build GSD : validation typée par mode, journal, persistance."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _as_paths import prefer_repo_modules  # noqa: E402

prefer_repo_modules(REPO_ROOT)

from SweepFeature import SWEEP_MODES, _REQUIRED_LINKS, make_sweep_object  # noqa: E402
from advanced_surface_core.config import CURRENT_ALGO_LEVEL  # noqa: E402
from advanced_surface_core.persist import load_diagnostics, load_journal  # noqa: E402

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    doc = App.newDocument("ASSweep_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feat(doc, name, shape):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    return obj


def _spine(doc):
    return _feat(doc, "Spine", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 0, 30)))


def _profile(doc):
    return _feat(doc, "Prof", Part.Wire([Part.makeCircle(3.0, App.Vector(0, 0, 0))]))


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def _diag(obj):
    return load_diagnostics(obj).items[0]


def test_every_mode_has_a_requirement_entry():
    assert set(_REQUIRED_LINKS) == set(SWEEP_MODES)


def test_explicit_standard_sweeps_a_circle_along_a_line(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Explicite — Standard"
    sw.Guide1 = (_spine(doc), "")
    sw.Profile = (_profile(doc), "")
    doc.recompute()
    assert sw.OperationSuccess and sw.Shape.isValid()
    assert abs(sw.Shape.BoundBox.ZMax - 30.0) < 1e-6
    assert _codes(sw) == [] and sw.AsAlgoLevel == CURRENT_ALGO_LEVEL
    entries = load_journal(sw).entries
    assert sum(len(e.outputs) for e in entries if e.role == "face") == len(sw.Shape.Faces) >= 1


def test_missing_profile_names_the_field_and_mode(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Explicite — Standard"
    sw.Guide1 = (_spine(doc), "")
    doc.recompute()
    assert sw.OperationSuccess is False
    d = _diag(sw)
    assert d.code == "AS_INPUT_MISSING" and d.data == {"field": "Profile", "mode": "Explicite — Standard"}


def test_missing_guide_is_reported_before_anything_runs(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Circulaire — Rayon"
    doc.recompute()
    assert _codes(sw) == ["AS_INPUT_MISSING"] and _diag(sw).data["field"] == "Guide1"


def test_circular_radius_builds_a_tube(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Circulaire — Rayon"
    sw.Guide1 = (_spine(doc), "")
    sw.Radius = 4.0
    doc.recompute()
    assert sw.OperationSuccess and sw.Shape.isValid()
    bb = sw.Shape.BoundBox
    assert abs(bb.XMax - 4.0) < 1e-3 and abs(bb.ZMax - 30.0) < 1e-6


def test_radius_below_resolution_is_rejected(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Circulaire — Rayon"
    sw.Guide1 = (_spine(doc), "")
    sw.Radius = 0.0
    doc.recompute()
    assert _codes(sw) == ["AS_INPUT_INVALID"] and _diag(sw).data["field"] == "Radius"


def test_ruled_two_guides_makes_a_ruled_surface(doc):
    g1 = _feat(doc, "G1", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 20, 0)))
    g2 = _feat(doc, "G2", Part.makeLine(App.Vector(10, 0, 0), App.Vector(10, 20, 0)))
    sw = make_sweep_object(doc)
    sw.SweepMode = "Réglé — Deux limites"
    sw.Guide1 = (g1, "")
    sw.Guide2 = (g2, "")
    doc.recompute()
    assert sw.OperationSuccess and abs(sw.Shape.Area - 200.0) < 1e-3


def test_ruled_without_second_guide_needs_a_nonzero_profile_length(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Réglé — Deux limites"
    sw.Guide1 = (_spine(doc), "")
    sw.Length1 = 0.0
    sw.Length2 = 0.0
    doc.recompute()
    assert _codes(sw) == ["AS_INPUT_INVALID"] and _diag(sw).data["field"] == "Length1"


def test_draft_direction_zero_vector_is_rejected(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Réglé — Direction de dépouille"
    sw.Guide1 = (_spine(doc), "")
    sw.DraftDirection = App.Vector(0, 0, 0)
    doc.recompute()
    assert _codes(sw) == ["AS_INPUT_INVALID"] and _diag(sw).data["field"] == "DraftDirection"


def test_numeric_failure_inside_a_mode_becomes_an_internal_diagnostic(doc):
    """Valid inputs but a degenerate spine: the legacy mode yields no shape, the frame reports it."""
    degenerate = _feat(doc, "Pt", Part.Vertex(App.Vector(0, 0, 0)))
    sw = make_sweep_object(doc)
    sw.SweepMode = "Explicite — Standard"
    sw.Guide1 = (degenerate, "")
    sw.Profile = (_profile(doc), "")
    doc.recompute()
    assert sw.OperationSuccess is False
    d = _diag(sw)
    assert d.severity.value == "error" and d.code == "GSMMODELINTERNAL_ERR_2800"
    assert d.data == {"mode": "Explicite — Standard"}
