# -*- coding: utf-8 -*-
"""Loft dans le cadre de build GSD."""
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

from AdvancedSurfaceFeatures import make_loft_object  # noqa: E402
from advanced_surface_core.config import CURRENT_ALGO_LEVEL  # noqa: E402
from advanced_surface_core.persist import load_diagnostics, load_journal  # noqa: E402

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    doc = App.newDocument("ASLoft_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _circle(doc, name, z, radius=5.0):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = Part.Wire([Part.makeCircle(radius, App.Vector(0, 0, z))])
    return obj


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def test_two_circles_make_a_valid_ruled_skin_with_journal(doc):
    loft = make_loft_object(doc)
    loft.Sections = [(_circle(doc, "C0", 0.0), ("",)), (_circle(doc, "C1", 10.0, 3.0), ("",))]
    doc.recompute()
    assert loft.OperationSuccess and loft.Shape.isValid()
    assert abs(loft.Shape.BoundBox.ZMax - 10.0) < 1e-6
    assert _codes(loft) == [] and loft.AsAlgoLevel == CURRENT_ALGO_LEVEL
    entries = load_journal(loft).entries
    assert sum(len(e.outputs) for e in entries if e.role == "face") == len(loft.Shape.Faces) >= 1


def test_solid_option_requires_and_gets_a_volume(doc):
    loft = make_loft_object(doc)
    loft.Sections = [(_circle(doc, "C0", 0.0), ("",)), (_circle(doc, "C1", 10.0), ("",))]
    loft.Solid = True
    doc.recompute()
    assert loft.OperationSuccess and loft.Shape.Volume > 0


def test_fewer_than_two_sections_is_a_typed_error(doc):
    loft = make_loft_object(doc)
    loft.Sections = [(_circle(doc, "C0", 0.0), ("",))]
    doc.recompute()
    assert loft.OperationSuccess is False
    assert _codes(loft) == ["AS_INPUT_MISSING"]
    d = load_diagnostics(loft).items[0]
    assert d.data == {"field": "Sections", "count": 1}


def test_invalid_section_reports_its_index(doc):
    bad = doc.addObject("Part::Feature", "Empty")        # no geometry at all
    loft = make_loft_object(doc)
    loft.Sections = [(_circle(doc, "C0", 0.0), ("",)), (bad, ("",))]
    doc.recompute()
    assert loft.OperationSuccess is False
    d = load_diagnostics(loft).items[0]
    assert d.code == "AS_INPUT_INVALID" and d.data == {"field": "Sections", "index": 1}


# ------------------------------------------------------------------------- ruled / closed (P3)
def _square(doc, name, z, start=0, reverse=False):
    pts = [App.Vector(0, 0, z), App.Vector(10, 0, z), App.Vector(10, 10, z), App.Vector(0, 10, z)]
    pts = pts[start:] + pts[:start]
    if reverse:
        pts = [pts[0]] + list(reversed(pts[1:]))
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = Part.makePolygon(pts + [pts[0]])
    return obj


def test_closed_loft_option(doc):
    loft = make_loft_object(doc)
    loft.ClosedLoft, loft.Ruled = True, True
    loft.Sections = [(_square(doc, "A", 0.0), ("",)), (_square(doc, "B", 10.0), ("",)), (_square(doc, "C", 20.0), ("",))]
    doc.recompute()
    assert loft.OperationSuccess
    assert loft.Shape.BoundBox.ZMax >= 20.0 - 1e-6


def test_ruled_option_gives_straight_rulings(doc):
    loft = make_loft_object(doc)
    loft.Ruled = True
    loft.Sections = [(_square(doc, "A", 0.0), ("",)), (_square(doc, "B", 10.0, start=2, reverse=True), ("",))]
    doc.recompute()
    assert loft.OperationSuccess
    # OpenCASCADE already couples the sections itself: no twist even with shifted/reversed squares
    assert abs(loft.Shape.Area - 400.0) < 1e-6
