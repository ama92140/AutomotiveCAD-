# -*- coding: utf-8 -*-
"""Contour (assemblage de courbes sur une surface), armature avec guides et cellules permutées sous FreeCAD."""
from __future__ import annotations

import math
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

import ContourOps as CO  # noqa: E402
import CurveOps as CU  # noqa: E402
import WireframeCurves as W  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASContour_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _square(doc):
    sides = [((0, 0, 0), (10, 0, 0)), ((10, 0, 0), (10, 10, 0)), ((10, 10, 0), (0, 10, 0)), ((0, 10, 0), (0, 0, 0))]
    return [_feat(doc, "E%d" % i, Part.makeLine(V(*a), V(*b))) for i, (a, b) in enumerate(sides)]


def _path(doc, gap):
    """Three sides of a square, with ``gap`` between the end of the first and the start of the second."""
    sides = [((0, 0, 0), (10, 0, 0)), ((10 + gap, 0, 0), (10, 10, 0)), ((10, 10, 0), (0, 10, 0))]
    return [_feat(doc, "P%d" % i, Part.makeLine(V(*a), V(*b))) for i, (a, b) in enumerate(sides)]


def test_contour_joins_curves_into_a_closed_wire(doc):
    face = _feat(doc, "F", Part.makePlane(30, 30, V(-5, -5, 0)))
    c = CO.make_contour_object(doc)
    c.Surface, c.Curves = (face, ["Face1"]), _square(doc)
    doc.recompute()
    assert c.OperationSuccess, [d.message_fr for d in load_diagnostics(c).items]
    assert c.Shape.ShapeType == "Wire" and c.Shape.isClosed() and abs(c.Shape.Length - 40.0) < 1e-6
    assert "AS_CONTOUR_BUILT" in _codes(c)


def test_contour_bridges_gaps_below_the_extrapolation_distance(doc):
    face = _feat(doc, "F", Part.makePlane(30, 30, V(-5, -5, 0)))
    c = CO.make_contour_object(doc)
    c.Surface, c.Curves = (face, ["Face1"]), _path(doc, 0.002)
    doc.recompute()                                                           # 0.003 mm by default : the gap is filled
    assert c.OperationSuccess and len(c.Shape.Edges) == 4 and abs(c.Shape.Length - 30.0) < 0.01
    c.ExtrapolDistance = 0.0005
    doc.recompute()                                                           # too small: the curves stay separate
    assert not c.OperationSuccess and "AS_INPUT_INVALID" in _codes(c)
    assert load_diagnostics(c).items[0].data["chains"] >= 2


def test_contour_validation_and_off_surface_warning(doc):
    empty = CO.make_contour_object(doc)
    doc.recompute()
    assert not empty.OperationSuccess and "AS_INPUT_MISSING" in _codes(empty)
    raised = _feat(doc, "Raised", Part.makePlane(30, 30, V(-5, -5, 7)))
    c = CO.make_contour_object(doc, "C")
    c.Surface, c.Curves = (raised, ["Face1"]), _square(doc)
    doc.recompute()
    assert c.OperationSuccess and "AS_CONTOUR_OFF_SURFACE" in _codes(c)         # the curves lie 7 mm under the surface
    c.ExtrapolDistance = -1.0
    doc.recompute()
    assert not c.OperationSuccess and "AS_INPUT_INVALID" in _codes(c)


def test_spine_sections_follow_the_guides_start_point_and_direction(doc):
    s0 = _feat(doc, "S0", Part.makeCircle(2.0, V(5, 0, 0), V(0, 0, 1)))
    s1 = _feat(doc, "S1", Part.makeCircle(2.0, V(5, 0, 10), V(0, 0, 1)))
    g1 = _feat(doc, "G1", Part.makeLine(V(1, 0, -5), V(1, 0, 15)))
    g2 = _feat(doc, "G2", Part.makeLine(V(-1, 0, -5), V(-1, 0, 15)))
    spine = W.make_spine_object(doc)
    spine.Curves = [s0, s1]
    doc.recompute()
    assert spine.Shape.distToShape(Part.Vertex(V(5, 0, 0)))[0] < 1e-6                 # centres of the circles without guides
    spine.Guides = [g1, g2]
    doc.recompute()
    assert spine.OperationSuccess, [d.message_fr for d in load_diagnostics(spine).items]
    assert spine.Shape.distToShape(Part.Vertex(V(0, 0, 0)))[0] < 1e-6                 # centred between the guides (x = 0)
    assert spine.Shape.distToShape(Part.Vertex(V(0, 0, 10)))[0] < 1e-6
    start = _feat(doc, "Start", Part.Vertex(V(0, 0, -3)))
    spine.StartComputed, spine.StartPoint = False, (start, ["Vertex1"])
    doc.recompute()
    assert spine.Shape.distToShape(Part.Vertex(V(0, 0, -3)))[0] < 1e-6 and spine.Shape.BoundBox.ZMin < -2.9
    first = spine.Shape.valueAt(spine.Shape.FirstParameter)
    spine.Reverse = True
    doc.recompute()
    assert (spine.Shape.valueAt(spine.Shape.FirstParameter) - first).Length > 1.0     # walked the other way round


def test_isoparametric_swapped_cells_exchange_u_and_v(doc):
    face = _feat(doc, "F", Part.makePlane(10, 20))
    a = CU.make_isoparametric_object(doc)
    a.Support = (face, ["Face1"])
    doc.recompute()
    b = CU.make_isoparametric_object(doc, "B")
    b.Support, b.SwapCells = (face, ["Face1"]), (face, ["Face1"])
    doc.recompute()
    assert a.OperationSuccess and b.OperationSuccess
    assert abs(a.Shape.BoundBox.XLength - 10.0) < 1e-6 and a.Shape.BoundBox.YLength < 1e-6     # u runs along the 10 mm side
    assert abs(b.Shape.BoundBox.YLength - 20.0) < 1e-6 and b.Shape.BoundBox.XLength < 1e-6     # swapped : along the 20 mm side
