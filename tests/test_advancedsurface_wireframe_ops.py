# -*- coding: utf-8 -*-
"""Features fil de fer sur supports (Boundary, Intersection, Projection, Combine, Parallel) sous FreeCAD."""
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

import WireframeOps as W  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASWireO_%s" % uuid.uuid4().hex[:8])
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


def test_boundary_full_face(doc):
    f = _feat(doc, "F", Part.makePlane(10, 20))
    b = W.make_boundary_object(doc)
    b.Line1 = (f, ["Face1"])
    doc.recompute()
    assert b.OperationSuccess and abs(b.Shape.Length - 60.0) < 1e-9 and b.Shape.isClosed()


def test_boundary_edge_propagation(doc):
    # rounded slot: line - arc - line are G1 so one picked line propagates through; the sharp corner stops it
    w = Part.Wire([Part.makeLine(V(0, 0, 0), V(10, 0, 0)),
                   Part.Arc(V(10, 0, 0), V(12, 2, 0), V(10, 4, 0)).toShape(),
                   Part.makeLine(V(10, 4, 0), V(0, 4, 0)),
                   Part.makeLine(V(0, 4, 0), V(0, 0, 0))])
    f = _feat(doc, "F", Part.Face(w))
    names = {i + 1: e for i, e in enumerate(f.Shape.Edges)}
    line_idx = [i for i, e in names.items() if e.Length == pytest.approx(10.0) and e.valueAt(0).y == pytest.approx(0.0)][0]
    b = W.make_boundary_object(doc)
    b.Line1, b.Propagate = (f, ["Edge%d" % line_idx]), True
    doc.recompute()
    assert b.OperationSuccess
    assert len(b.Shape.Edges) == 3                       # bottom line + arc + top line
    b.Propagate = False
    doc.recompute()
    assert len(b.Shape.Edges) == 1


def test_boundary_missing(doc):
    b = W.make_boundary_object(doc)
    doc.recompute()
    assert not b.OperationSuccess and "AS_INPUT_MISSING" in _codes(b)


def test_intersection_plane_sphere(doc):
    p = _feat(doc, "P", Part.makePlane(40, 40, V(-20, -20, 0)))
    s = _feat(doc, "S", Part.makeSphere(10.0))
    x = W.make_intersection_object(doc)
    x.Line1, x.Line2 = (p, ["Face1"]), (s, ["Face1"])
    doc.recompute()
    assert x.OperationSuccess
    assert abs(x.Shape.Length - 2 * math.pi * 10.0) < 1e-3


def test_intersection_empty(doc):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(1, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(0, 5, 0), V(1, 5, 0)))
    x = W.make_intersection_object(doc)
    x.Line1, x.Line2 = (a, ["Edge1"]), (b, ["Edge1"])
    doc.recompute()
    assert not x.OperationSuccess and "AS_NO_INTERSECTION" in _codes(x)


def test_projection_normal_and_direction(doc):
    f = _feat(doc, "F", Part.makePlane(20, 20, V(-10, -10, 0)))
    c = _feat(doc, "C", Part.makeCircle(3, V(0, 0, 10)))
    p = W.make_projection_object(doc)
    p.Line1, p.Line2 = (c, ["Edge1"]), (f, ["Face1"])
    doc.recompute()
    assert p.OperationSuccess and abs(p.Shape.BoundBox.ZMax) < 1e-6
    assert abs(p.Shape.Length - 2 * math.pi * 3) < 1e-6
    p.UseDirection, p.Direction = True, V(1, 0, -1)
    doc.recompute()
    assert p.OperationSuccess and abs(p.Shape.BoundBox.XMin - 7.0) < 1e-2          # shifted by 10 along x (BoundBox of curves is loose)


def test_projection_needs_face(doc):
    ln = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(1, 0, 0)))
    c = _feat(doc, "C", Part.makeCircle(3))
    p = W.make_projection_object(doc)
    p.Line1, p.Line2 = (c, ["Edge1"]), (ln, ["Edge1"])
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_INVALID" in _codes(p)


def test_combine_two_views(doc):
    # curve 1 in plane z=0 (x-y), curve 2 in plane y=0 (x-z): combine along z and y gives a 3D curve
    c1 = _feat(doc, "C1", Part.makeLine(V(0, 0, 0), V(10, 10, 0)))
    c2 = _feat(doc, "C2", Part.makeLine(V(0, 0, 0), V(10, 0, 5)))
    k = W.make_combine_object(doc)
    k.Line1, k.Line2 = (c1, ["Edge1"]), (c2, ["Edge1"])
    k.Direction, k.Direction2 = V(0, 0, 1), V(0, 1, 0)
    doc.recompute()
    assert k.OperationSuccess
    bb = k.Shape.BoundBox
    assert abs(bb.XMax - 10.0) < 1e-6 and abs(bb.YMax - 10.0) < 1e-6 and abs(bb.ZMax - 5.0) < 1e-6


def test_parallel_planar_curve(doc):
    c = _feat(doc, "C", Part.makeCircle(10.0))
    p = W.make_parallel_object(doc)
    p.Line1, p.Distance = (c, ["Edge1"]), 3.0
    doc.recompute()
    assert p.OperationSuccess
    assert abs(p.Shape.Length - 2 * math.pi * 13.0) < 1e-6 or abs(p.Shape.Length - 2 * math.pi * 7.0) < 1e-6


def test_parallel_nonplanar_rejected(doc):
    h = _feat(doc, "H", Part.makeHelix(5.0, 20.0, 10.0))
    p = W.make_parallel_object(doc)
    p.Line1 = (h, ["Edge1"])
    doc.recompute()
    assert not p.OperationSuccess and "AS_UNSUPPORTED_SUPPORT" in _codes(p)
