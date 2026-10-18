# -*- coding: utf-8 -*-
"""Cadre de build GSD (tolérance, journal, diagnostics typés, niveau d'algo) sur Blend.

Exécuté avec le runtime FreeCAD (marqueur ``freecad``).
"""
from __future__ import annotations

import json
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

from BlendSurfaceFeature import make_blend_surface_object  # noqa: E402
from advanced_surface_core.config import CURRENT_ALGO_LEVEL  # noqa: E402
from advanced_surface_core.journal import Journal, Kind  # noqa: E402
from advanced_surface_core.persist import load_diagnostics, load_journal  # noqa: E402

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    doc = App.newDocument("ASBuild_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feature(doc, name, shape):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    return obj


def _two_lines(doc):
    l1 = _feature(doc, "L1", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 30, 0)))
    l2 = _feature(doc, "L2", Part.makeLine(App.Vector(20, 0, 0), App.Vector(20, 30, 0)))
    return l1, l2


def _blend(doc):
    l1, l2 = _two_lines(doc)
    blend = make_blend_surface_object(doc)
    blend.Curve1 = (l1, "")
    blend.Curve2 = (l2, "")
    blend.Continuity1 = "G0"
    blend.Continuity2 = "G0"
    return blend


def test_successful_build_persists_level_diagnostics_and_journal(doc):
    blend = _blend(doc)
    doc.recompute()
    assert blend.Shape.isValid() and blend.OperationSuccess
    assert blend.AsAlgoLevel == CURRENT_ALGO_LEVEL
    assert len(load_diagnostics(blend)) == 0
    entries = load_journal(blend).entries
    faces = [i for e in entries if e.role == "face" and e.kind is Kind.CREATED for i in e.outputs]
    edges = [i for e in entries if e.role == "edge" and e.kind is Kind.CREATED for i in e.outputs]
    assert len(faces) == len(blend.Shape.Faces) >= 1
    assert len(edges) == len(blend.Shape.Edges)
    assert all(i.startswith(blend.Name + ":") for i in faces + edges)


def test_journal_ids_are_stable_across_recomputes(doc):
    blend = _blend(doc)
    doc.recompute()
    first = json.loads(blend.AsJournalJson)
    blend.Tension = 0.7                       # geometry changes, topology does not
    doc.recompute()
    second = json.loads(blend.AsJournalJson)
    assert first["entries"] == second["entries"]


def test_missing_curve_gives_typed_error_and_empty_shape(doc):
    l1, _l2 = _two_lines(doc)
    blend = make_blend_surface_object(doc)
    blend.Curve1 = (l1, "")
    doc.recompute()
    assert blend.Shape.isNull() or len(blend.Shape.Faces) == 0
    assert blend.OperationSuccess is False
    diags = load_diagnostics(blend).items
    assert [d.code for d in diags] == ["AS_INPUT_MISSING"]
    assert diags[0].data == {"field": "Curve2"}
    assert any("Curve2" in e for e in blend.OperationErrors)


def test_unreadable_support_is_a_warning_not_silent_and_not_fatal(doc):
    blend = _blend(doc)
    blend.Continuity1 = "G1"
    broken = doc.addObject("App::DocumentObjectGroup", "NotAShape")   # has no geometry
    blend.Support1 = (broken, "")
    doc.recompute()
    diags = load_diagnostics(blend).items
    assert [d.code for d in diags] == ["AS_SUPPORT_UNREADABLE"]
    assert diags[0].severity.value == "warning" and diags[0].data == {"field": "Support1"}
    assert any("Support1" in w for w in blend.OperationWarnings)
    # degraded to G0 but still produced
    assert blend.OperationSuccess
    assert blend.Shape.isValid() and len(blend.Shape.Faces) >= 1


def test_coincident_curves_are_reported_not_crashing(doc):
    l1 = _feature(doc, "C1", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 30, 0)))
    l2 = _feature(doc, "C2", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 30, 0)))   # same line
    blend = make_blend_surface_object(doc)
    blend.Curve1 = (l1, "")
    blend.Curve2 = (l2, "")
    blend.Continuity1 = blend.Continuity2 = "G0"
    doc.recompute()
    assert blend.OperationSuccess is False
    codes = [d.code for d in load_diagnostics(blend).items]
    assert codes == ["AS_SECTIONS_INSUFFICIENT"]       # all sections have 0 length < resolution


def test_existing_journal_json_roundtrips():
    j = Journal("X")
    j.report_creation("op", ["X:0:face:0"], role="face")
    assert Journal.from_json(j.to_json()).entries[0].outputs == ("X:0:face:0",)
