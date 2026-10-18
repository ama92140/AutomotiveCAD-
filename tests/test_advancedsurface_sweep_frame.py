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


# ------------------------------------------------------------------------- parallel transport / canonical (P3)
def _s_curve(doc):
    bs = Part.BSplineCurve()
    bs.interpolate([App.Vector(0, 0, 0), App.Vector(10, 0, 5), App.Vector(20, 0, 0), App.Vector(30, 0, -5)])
    return _feat(doc, "S", bs.toShape())


def _flat_profile(doc):
    return _feat(doc, "Flat", Part.Wire([Part.makeLine(App.Vector(0, -2, 0), App.Vector(0, 2, 0))]))


def test_parallel_transport_keeps_a_flat_profile_flat_through_inflections(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Explicite — Transport parallèle"
    sw.Guide1, sw.Profile = (_s_curve(doc), ""), (_flat_profile(doc), "")
    sw.NSamples = 40
    doc.recompute()
    assert sw.OperationSuccess and sw.Shape.isValid()
    bb = sw.Shape.BoundBox
    assert abs(bb.YMin + 2.0) < 1e-3 and abs(bb.YMax - 2.0) < 1e-3                 # never rolled about the tangent
    assert bb.XMax > 29.0                                                          # reaches the end of the spine


def test_twist_angle_rolls_the_profile_progressively(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Explicite — Transport parallèle"
    sw.Guide1 = (_spine(doc), "")
    sw.Profile = (_feat(doc, "Flat", Part.Wire([Part.makeLine(App.Vector(-2, 0, 0), App.Vector(2, 0, 0))])), "")
    sw.TwistAngle = 90.0
    doc.recompute()
    assert sw.OperationSuccess
    top = [v.Point for v in sw.Shape.Vertexes if abs(v.Point.z - 30.0) < 1e-6]
    assert top and all(abs(p.x) < 1e-6 and abs(abs(p.y) - 2.0) < 1e-6 for p in top)    # x-wide profile ends y-wide
    bottom = [v.Point for v in sw.Shape.Vertexes if abs(v.Point.z) < 1e-6]
    assert all(abs(p.y) < 1e-6 and abs(abs(p.x) - 2.0) < 1e-6 for p in bottom)


def test_parallel_mode_requires_its_links(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Explicite — Transport parallèle"
    sw.Guide1 = (_spine(doc), "")
    doc.recompute()
    assert not sw.OperationSuccess and "AS_INPUT_MISSING" in _codes(sw)


def test_canonical_cylinder_is_recognised_in_a_free_form_sweep(doc):
    sw = make_sweep_object(doc)
    sw.SweepMode = "Explicite — Transport parallèle"
    sw.Guide1, sw.Profile = (_spine(doc), ""), (_profile(doc), "")
    doc.recompute()
    assert sw.OperationSuccess
    found = [d for d in load_diagnostics(sw).items if d.code == "AS_CANONICAL_DETECTED"]
    assert found and found[0].data["kind"] == "cylinder"
