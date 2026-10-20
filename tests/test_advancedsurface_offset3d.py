# -*- coding: utf-8 -*-
"""Décalage de courbe 3D sous FreeCAD."""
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

import CurveOps as CO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASOff3_%s" % uuid.uuid4().hex[:8])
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


def _offset(doc, curve, **kw):
    o = CO.make_offset3d_object(doc)
    o.Curve = (curve, ["Edge1"] if len(curve.Shape.Edges) == 1 and curve.Shape.ShapeType == "Edge" else [""])
    for k, v in kw.items():
        setattr(o, k, v)
    doc.recompute()
    return o


def test_line_is_shifted_perpendicular_to_both_the_line_and_the_pull(doc):
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    o = _offset(doc, line, Pull=V(0, 0, 1), Offset=3.0)
    assert o.OperationSuccess, [d.message_fr for d in load_diagnostics(o).items]
    bb = o.Shape.BoundBox
    assert abs(bb.YMin - 3.0) < 1e-6 and abs(bb.YMax - 3.0) < 1e-6 and abs(bb.XMax - 10.0) < 1e-6   # z x x = y
    flipped = _offset(doc, line, Pull=V(0, 0, 1), Offset=-3.0)
    assert abs(flipped.Shape.BoundBox.YMin + 3.0) < 1e-6


def test_planar_closed_curve_gets_an_exact_offset(doc):
    circle = _feat(doc, "C", Part.Wire([Part.makeCircle(10.0)]))
    inner = CO.make_offset3d_object(doc)
    inner.Curve, inner.Offset = (circle, [""]), 3.0
    doc.recompute()
    assert inner.OperationSuccess and "AS_OFFSET3D_BUILT" in _codes(inner)
    assert abs(inner.Shape.Length - 2 * math.pi * 7.0) < 1e-6                 # counter-clockwise circle: z x t points to the centre
    outer = CO.make_offset3d_object(doc, "O")
    outer.Curve, outer.Offset = (circle, [""]), -3.0
    doc.recompute()
    assert abs(outer.Shape.Length - 2 * math.pi * 13.0) < 1e-6


def test_planar_polyline_offset_with_a_wire_input_is_refused_when_not_tangent_continuous(doc):
    square = _feat(doc, "Sq", Part.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0), V(0, 0, 0)]))
    o = CO.make_offset3d_object(doc)
    o.Curve, o.Offset = (square, [""]), 1.0
    doc.recompute()
    assert not o.OperationSuccess and "AS_INPUT_INVALID" in _codes(o)


def test_three_dimensional_curve_is_offset_horizontally_by_the_requested_distance(doc):
    pts = [V(0, 0, 0), V(5, 2, 1), V(10, 0, 3), V(15, -2, 4), V(20, 0, 6)]
    bs = Part.BSplineCurve()
    bs.interpolate(pts)
    curve = _feat(doc, "S", bs.toShape())
    o = _offset(doc, curve, Pull=V(0, 0, 1), Offset=1.5)
    assert o.OperationSuccess
    assert "AS_OFFSET3D_BUILT" in _codes(o)
    # every offset point lies 1.5 mm away from the original, at the same height
    for u in (o.Shape.FirstParameter, 0.5 * (o.Shape.FirstParameter + o.Shape.LastParameter), o.Shape.LastParameter):
        q = o.Shape.valueAt(u)
        d = curve.Shape.distToShape(Part.Vertex(q))[0]
        assert abs(d - 1.5) < 0.05


def test_a_tight_turn_folds_the_offset_and_the_loop_is_removed(doc):
    pts = [V(-20, 0, 0), V(-10, 0, 0.5), V(-3, 0, 1), V(0, 0.2, 1.5), V(1.2, 1.2, 2.0), V(2.0, 3.5, 2.5), V(2.2, 8, 3), V(2.2, 20, 4)]
    bs = Part.BSplineCurve()
    bs.interpolate(pts)
    curve = _feat(doc, "S", bs.toShape())
    o = _offset(doc, curve, Pull=V(0, 0, 1), Offset=5.0)
    assert "AS_OFFSET3D_FOLD" in _codes(o)


def test_total_fold_and_collinear_pull_are_typed_errors(doc):
    helix = _feat(doc, "H", Part.makeHelix(5.0, 20.0, 2.0))
    o = _offset(doc, helix, Pull=V(0, 0, 1), Offset=6.0)                     # inward offset larger than the radius
    assert not o.OperationSuccess and "AS_OFFSET3D_FOLD" in _codes(o)
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(0, 0, 10)))
    c = _offset(doc, line, Pull=V(0, 0, 1), Offset=1.0)
    assert not c.OperationSuccess and "AS_INPUT_INVALID" in _codes(c)


def test_input_validation(doc):
    empty = CO.make_offset3d_object(doc)
    doc.recompute()
    assert not empty.OperationSuccess and "AS_INPUT_MISSING" in _codes(empty)
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    zero = _offset(doc, line, Offset=0.0)
    assert not zero.OperationSuccess and "AS_INPUT_INVALID" in _codes(zero)
    no_pull = _offset(doc, line, Pull=V(0, 0, 0))
    assert not no_pull.OperationSuccess and "AS_INPUT_INVALID" in _codes(no_pull)


def test_pull_direction_from_a_plane_normal(doc):
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    plane = _feat(doc, "P", Part.makePlane(10, 10, V(0, 0, 0), V(0, 0, 1)))
    o = CO.make_offset3d_object(doc)
    o.Curve, o.PullRef, o.Offset = (line, ["Edge1"]), (plane, ["Face1"]), 2.0
    doc.recompute()
    assert o.OperationSuccess and abs(o.Shape.BoundBox.YMin - 2.0) < 1e-6
