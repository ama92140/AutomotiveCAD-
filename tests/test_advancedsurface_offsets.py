# -*- coding: utf-8 -*-
"""Décalage, décalage variable et décalage flou sous FreeCAD."""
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

import OffsetOps as OO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASOff_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def test_offset_reverse_and_both_sides(doc):
    plane = _feat(doc, "P", Part.makePlane(10, 10))
    o = OO.make_offset_object(doc)
    o.SourceSurface, o.Distance = (plane, ["Face1"]), 3.0
    doc.recompute()
    assert o.OperationSuccess and abs(abs(o.Shape.BoundBox.ZMin) - 3.0) < 1e-6
    z = o.Shape.BoundBox.ZMin
    o.Reverse = True
    doc.recompute()
    assert abs(o.Shape.BoundBox.ZMin + z) < 1e-6
    o.Reverse, o.BothSides = False, True
    doc.recompute()
    assert len(o.Shape.Faces) == 2 or o.Shape.ShapeType == "Compound"


def test_variable_offset_takes_the_values_at_the_vertices(doc):
    plane = _feat(doc, "P", Part.makePlane(10, 10))
    corner0 = _feat(doc, "C0", Part.Vertex(V(0, 0, 0)))
    corner1 = _feat(doc, "C1", Part.Vertex(V(10, 10, 0)))
    o = OO.make_variable_offset_object(doc)
    o.SourceSurface, o.Distance = (plane, ["Face1"]), 2.0
    o.Points, o.Values = [(corner0, ["Vertex1"]), (corner1, ["Vertex1"])], [1.0, 6.0]
    doc.recompute()
    assert o.OperationSuccess, [d.message_fr for d in load_diagnostics(o).items]
    s = o.Shape
    z0 = s.distToShape(Part.Vertex(V(0, 0, 1.0)))[0]
    z1 = s.distToShape(Part.Vertex(V(10, 10, 6.0)))[0]
    assert z0 < 0.05 and z1 < 0.05                                       # the surface passes through both imposed values
    mid = s.distToShape(Part.Vertex(V(10, 0, 2.0)))[0]
    assert mid < 1.0                                                      # elsewhere close to the base distance
    o.Reverse = True
    doc.recompute()
    assert s.BoundBox.ZMin > -1e-6 and o.Shape.BoundBox.ZMax < 1e-6


def test_variable_offset_validation(doc):
    o = OO.make_variable_offset_object(doc)
    doc.recompute()
    assert not o.OperationSuccess and "AS_INPUT_MISSING" in _codes(o)


def test_rough_offset_distance_and_validation(doc):
    sph = _feat(doc, "S", Part.makeSphere(10.0))
    o = OO.make_rough_offset_object(doc)
    o.SourceSurface, o.Distance = (sph, [""]), 2.0
    doc.recompute()
    assert o.OperationSuccess, [d.message_fr for d in load_diagnostics(o).items]
    assert abs(o.Shape.BoundBox.XMax - 12.0) < 0.2
    o.Deviation = 0.0
    doc.recompute()
    assert not o.OperationSuccess and "AS_INPUT_INVALID" in _codes(o)
