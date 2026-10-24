# -*- coding: utf-8 -*-
"""Outils de courbes : courbe moyenne, courbe par pôles de surface, chanfrein de courbes, congé de sommets."""
from __future__ import annotations

import math
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _as_paths import prefer_repo_modules  # noqa: E402

prefer_repo_modules(REPO_ROOT)

import CurveTools as CT  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASCurve_%s" % uuid.uuid4().hex[:8])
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


def _spline(points):
    c = Part.BSplineCurve()
    c.interpolate([V(*p) for p in points])
    return c.toShape()


# ------------------------------------------------------------------------- core
def test_align_samples_reverses_open_curves_and_shifts_closed_ones():
    a = np.array([[x, 0.0, 0.0] for x in range(6)], float)
    assert np.allclose(CT.align_samples(a, a[::-1] + [0, 1, 0], False), a + [0, 1, 0])
    ring = np.array([[math.cos(t), math.sin(t), 0.0] for t in np.linspace(0, 2 * math.pi, 13)])
    shifted = np.vstack([np.roll(ring[:-1], 4, axis=0), np.roll(ring[:-1], 4, axis=0)[:1]])
    assert np.allclose(CT.align_samples(ring, shifted, True), ring, atol=1e-9)
    assert np.allclose(CT.align_samples(ring, shifted[::-1], True), ring, atol=1e-9)


def test_round_polyline_geometry_of_a_right_angle_and_the_radius_reduction():
    pts = [(0, 0, 0), (10, 0, 0), (10, 10, 0)]
    edges, scale = CT.round_polyline(pts, 2.0)
    assert scale == 1.0 and len(edges) == 3
    arc = [e for e in edges if type(e.Curve).__name__ != "Line"][0]
    assert arc.Length == pytest.approx(math.pi, rel=1e-6)                                # quarter circle of radius 2
    assert arc.valueAt(0.5 * (arc.FirstParameter + arc.LastParameter)).distanceToPoint(V(8, 2, 0)) == pytest.approx(2.0, abs=1e-6)                      # on the circle centred at (8, 2)
    chamfer, _ = CT.round_polyline(pts, 3.0, chamfer=True)
    assert sorted(round(e.Length, 6) for e in chamfer) == pytest.approx(sorted([7.0, 3 * math.sqrt(2), 7.0]))
    _e, scale = CT.round_polyline([(0, 0, 0), (10, 0, 0), (10, 4, 0), (0, 4, 0)], 3.0)           # 4 mm segment cannot take two 3 mm setbacks
    assert scale == pytest.approx(4.0 / 6.0)


# ------------------------------------------------------------------------- features
def test_mean_curve_between_two_arches_is_midway_and_weights_move_it(doc):
    c1 = _feat(doc, "C1", _spline([(x, 0, 4 * math.sin(x / 40 * math.pi)) for x in np.linspace(0, 40, 8)]))
    c2 = _feat(doc, "C2", _spline([(x, 10, 8 * math.sin(x / 40 * math.pi)) for x in np.linspace(40, 0, 8)]))        # the other way round
    m = CT.make_mean_curve_object(doc)
    m.Curve1, m.Curve2 = (c1, ["Edge1"]), (c2, ["Edge1"])
    doc.recompute()
    assert m.OperationSuccess, _codes(m)
    edge = m.Shape.Edges[0]
    mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
    assert mid.x == pytest.approx(20.0, abs=0.3) and mid.y == pytest.approx(5.0, abs=0.05) and mid.z == pytest.approx(6.0, abs=0.05)
    m.Weight = 0.0
    doc.recompute()
    mid = m.Shape.Edges[0].valueAt(0.5 * (m.Shape.Edges[0].FirstParameter + m.Shape.Edges[0].LastParameter))
    assert mid.y == pytest.approx(0.0, abs=0.05) and mid.z == pytest.approx(4.0, abs=0.05)
    m.Weight = 1.5
    doc.recompute()
    assert not m.OperationSuccess and "AS_INPUT_INVALID" in _codes(m)


def test_mean_of_two_circles_is_a_circle_of_the_mean_radius(doc):
    a = _feat(doc, "A", Part.makeCircle(10.0))
    b = _feat(doc, "B", Part.makeCircle(20.0, V(0, 0, 0), V(0, 0, 1), 90.0, 450.0))                  # seam elsewhere
    m = CT.make_mean_curve_object(doc)
    m.Curve1, m.Curve2 = (a, ["Edge1"]), (b, ["Edge1"])
    doc.recompute()
    assert m.OperationSuccess, _codes(m)
    edge = m.Shape.Edges[0]
    radii = [edge.valueAt(t).Length for t in np.linspace(edge.FirstParameter, edge.LastParameter, 25)]
    assert max(radii) - min(radii) < 0.1 and np.mean(radii) == pytest.approx(15.0, abs=0.1)
    open_curve = _feat(doc, "O", Part.makeLine(V(0, 0, 0), V(5, 0, 0)))
    n = CT.make_mean_curve_object(doc, "N")
    n.Curve1, n.Curve2 = (a, ["Edge1"]), (open_curve, ["Edge1"])
    doc.recompute()
    assert not n.OperationSuccess and "AS_INPUT_INVALID" in _codes(n)


def test_curve_through_the_poles_of_a_surface(doc):
    pts = [[V(i * 10.0, j * 10.0, math.sin(i + j)) for j in range(5)] for i in range(6)]
    bs = Part.BSplineSurface()
    bs.interpolate(pts)
    face = _feat(doc, "F", bs.toShape())
    c = CT.make_poles_curve_object(doc)
    c.Face1 = (face, ["Face1"])
    c.Direction, c.Index = "U", 2
    doc.recompute()
    assert c.OperationSuccess, _codes(c)
    poles = bs.getPoles()
    expected = [poles[i][1] for i in range(len(poles))]
    edge = c.Shape.Edges[0]
    for p in expected:
        assert Part.Vertex(p).distToShape(edge)[0] < 1e-6                                          # interpolated through every pole of the row
    c.CurveType = "Points de contrôle"
    doc.recompute()
    assert c.OperationSuccess and [round(v.x, 6) for v in c.Shape.Edges[0].Curve.getPoles()] == [round(p.x, 6) for p in expected]
    c.Index = 0
    doc.recompute()
    assert c.OperationSuccess and len(c.Shape.Edges) == len(poles[0])                                # all the rows
    c.Index = 99
    doc.recompute()
    assert not c.OperationSuccess and "AS_INPUT_INVALID" in _codes(c)


def test_chamfer_of_two_lines_meeting_at_a_corner(doc):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(20, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(20, 0, 0), V(20, 30, 0)))
    c = CT.make_chamfer_curve_object(doc)
    c.Curve1, c.Curve2 = (a, ["Edge1"]), (b, ["Edge1"])
    c.Distance1, c.Distance2 = 3.0, 4.0
    doc.recompute()
    assert c.OperationSuccess, _codes(c)
    wire = c.Shape
    assert wire.ShapeType == "Wire" and len(wire.Edges) == 3 and wire.Length == pytest.approx(17.0 + 5.0 + 26.0, abs=1e-6)
    assert Part.Vertex(V(17, 0, 0)).distToShape(wire)[0] < 1e-9 and Part.Vertex(V(20, 4, 0)).distToShape(wire)[0] < 1e-9
    c.Join = False
    doc.recompute()
    assert c.OperationSuccess and c.Shape.ShapeType == "Compound"
    c.Distance1 = 50.0                                                                              # longer than the kept line
    doc.recompute()
    assert not c.OperationSuccess and "AS_INPUT_INVALID" in _codes(c)


def test_chamfer_extends_straight_lines_that_do_not_touch_and_refuses_parallel_ones(doc):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(15, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(20, 5, 0), V(20, 30, 0)))                                    # virtual intersection at (20, 0)
    c = CT.make_chamfer_curve_object(doc)
    c.Curve1, c.Curve2 = (a, ["Edge1"]), (b, ["Edge1"])
    c.Distance1, c.Distance2, c.Flip1 = 3.0, 6.0, False
    doc.recompute()
    assert c.OperationSuccess, _codes(c)
    seg = [e for e in c.Shape.Edges if e.Length == pytest.approx(math.hypot(3, 6), abs=1e-6)]
    assert seg
    p = _feat(doc, "P", Part.makeLine(V(0, 5, 0), V(15, 5, 0)))
    d = CT.make_chamfer_curve_object(doc, "D")
    d.Curve1, d.Curve2 = (a, ["Edge1"]), (p, ["Edge1"])
    doc.recompute()
    assert not d.OperationSuccess and "AS_NO_INTERSECTION" in _codes(d)


def test_vertex_round_of_a_polyline_and_a_closed_rectangle(doc):
    poly = _feat(doc, "Poly", Part.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0)]))
    r = CT.make_vertex_round_object(doc)
    r.Curve1, r.Radius = (poly, ["Edge1"]), 2.0
    doc.recompute()
    assert r.OperationSuccess, _codes(r)
    # the Edge1 pick designates one segment of the polyline: the whole chain is taken from its connected edges
    assert r.Shape.ShapeType == "Wire"
    rect = _feat(doc, "Rect", Part.makePolygon([V(0, 0, 0), V(20, 0, 0), V(20, 10, 0), V(0, 10, 0), V(0, 0, 0)]))
    q = CT.make_vertex_round_object(doc, "Q")
    q.Curve1, q.Radius = (rect, [""]), 2.0
    doc.recompute()
    assert q.OperationSuccess, _codes(q)
    wire = q.Shape
    assert wire.isClosed() and len(wire.Edges) == 8
    assert wire.Length == pytest.approx(60.0 - 4 * 4.0 + 4 * math.pi, abs=1e-6)                    # four right-angle arcs of radius 2
    q.Mode, q.Radius = "Chanfrein", 3.0
    doc.recompute()
    assert q.OperationSuccess and wire.isClosed() and q.Shape.Length == pytest.approx(60.0 - 4 * 6.0 + 4 * 3 * math.sqrt(2), abs=1e-6)
    q.Radius = 50.0                                                                                  # reduced to fit, with a warning
    doc.recompute()
    assert q.OperationSuccess and "AS_OPTION_NOT_APPLIED" in _codes(q)
    q.Radius = 0.0
    doc.recompute()
    assert not q.OperationSuccess and "AS_INPUT_INVALID" in _codes(q)
    curved = _feat(doc, "Curved", Part.makeCircle(5.0))
    k = CT.make_vertex_round_object(doc, "K")
    k.Curve1 = (curved, ["Edge1"])
    doc.recompute()
    assert not k.OperationSuccess and "AS_UNSUPPORTED_SUPPORT" in _codes(k)
