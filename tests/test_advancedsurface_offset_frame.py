# -*- coding: utf-8 -*-
"""Offset dans le cadre de build GSD."""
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

from OffsetSurfaceFeature import make_offset_surface_object  # noqa: E402
from advanced_surface_core.config import CURRENT_ALGO_LEVEL  # noqa: E402
from advanced_surface_core.persist import load_diagnostics, load_journal  # noqa: E402

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    doc = App.newDocument("ASOff_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _plane(doc):
    obj = doc.addObject("Part::Feature", "Plane")
    obj.Shape = Part.makePlane(10, 10)
    return obj


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def test_offset_moves_the_face_along_the_normal_and_records_the_frame(doc):
    src = _plane(doc)
    off = make_offset_surface_object(doc)
    off.SourceSurface = (src, "")
    off.Distance = 5.0
    doc.recompute()
    assert off.OperationSuccess and off.Shape.isValid()
    assert abs(off.Shape.BoundBox.ZMin - 5.0) < 1e-6 and abs(off.Shape.BoundBox.ZMax - 5.0) < 1e-6
    assert _codes(off) == []
    assert off.AsAlgoLevel == CURRENT_ALGO_LEVEL
    entries = load_journal(off).entries
    assert sum(len(e.outputs) for e in entries if e.role == "face") == len(off.Shape.Faces)


def test_negative_distance_goes_the_other_way(doc):
    src = _plane(doc)
    off = make_offset_surface_object(doc)
    off.SourceSurface = (src, "")
    off.Distance = -3.0
    doc.recompute()
    assert off.OperationSuccess and abs(off.Shape.BoundBox.ZMin + 3.0) < 1e-6


def test_both_sides_gives_two_faces(doc):
    src = _plane(doc)
    off = make_offset_surface_object(doc)
    off.SourceSurface = (src, "")
    off.Distance = 2.0
    off.BothSides = True
    doc.recompute()
    assert off.OperationSuccess and len(off.Shape.Faces) == 2
    zs = sorted(round(f.BoundBox.ZMin, 6) for f in off.Shape.Faces)
    assert zs == [-2.0, 2.0]


def test_missing_source_is_a_typed_error(doc):
    off = make_offset_surface_object(doc)
    doc.recompute()
    assert off.OperationSuccess is False
    assert _codes(off) == ["AS_INPUT_MISSING"]
    assert load_diagnostics(off).items[0].data == {"field": "SourceSurface"}


def test_zero_distance_is_a_typed_error(doc):
    src = _plane(doc)
    off = make_offset_surface_object(doc)
    off.SourceSurface = (src, "")
    off.Distance = 0.0
    doc.recompute()
    assert off.OperationSuccess is False
    assert _codes(off) == ["AS_INPUT_INVALID"]


def test_distance_below_cgm_resolution_is_rejected(doc):
    src = _plane(doc)
    off = make_offset_surface_object(doc)
    off.SourceSurface = (src, "")
    off.Distance = 0.0005                                  # < resolution_length (1e-3 mm)
    doc.recompute()
    assert _codes(off) == ["AS_INPUT_INVALID"]
