# -*- coding: utf-8 -*-
"""Features fil de fer (Point, Conic, Helix, Spiral, Polyline, Connect, Corner, Spine, Extremum) sous FreeCAD."""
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

import WireframeCurves as W  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASWireC_%s" % uuid.uuid4().hex[:8])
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


def _line(doc, name, a, b):
    return _feat(doc, name, Part.makeLine(V(*a), V(*b)))


# ------------------------------------------------------------------------- Point
def test_point_coordinates(doc):
    p = W.make_point_object(doc)
    p.Point1 = V(1, 2, 3)
    doc.recompute()
    assert p.OperationSuccess and p.Shape.ShapeType == "Vertex"
    assert (p.Shape.Point - V(1, 2, 3)).Length < 1e-12


def test_point_between_two(doc):
    p = W.make_point_object(doc)
    p.SubType = "Entre deux points"
    p.Point1, p.Point2, p.Ratio = V(0, 0, 0), V(10, 0, 0), 0.25
    doc.recompute()
    assert abs(p.Shape.Point.x - 2.5) < 1e-12


def test_point_on_curve_distance_and_ratio(doc):
    ln = _line(doc, "L", (0, 0, 0), (10, 0, 0))
    p = W.make_point_object(doc)
    p.SubType = "Sur courbe"
    p.Line1 = (ln, ["Edge1"])
    p.Distance = 3.0
    doc.recompute()
    assert abs(p.Shape.Point.x - 3.0) < 1e-9
    p.FromEnd = True
    doc.recompute()
    assert abs(p.Shape.Point.x - 7.0) < 1e-9
    p.UseRatio, p.Ratio, p.FromEnd = True, 0.4, False
    doc.recompute()
    assert abs(p.Shape.Point.x - 4.0) < 1e-9


def test_point_on_curve_out_of_range(doc):
    ln = _line(doc, "L", (0, 0, 0), (10, 0, 0))
    p = W.make_point_object(doc)
    p.SubType = "Sur courbe"
    p.Line1 = (ln, ["Edge1"])
    p.Distance = 50.0
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_INVALID" in _codes(p)


def test_point_centre_and_extremity(doc):
    c = _feat(doc, "C", Part.makeCircle(5.0, V(1, 1, 0)))
    p = W.make_point_object(doc)
    p.SubType = "Centre"
    p.Line1 = (c, ["Edge1"])
    doc.recompute()
    assert (p.Shape.Point - V(1, 1, 0)).Length < 1e-9
    ln = _line(doc, "L", (0, 0, 0), (10, 0, 0))
    q = W.make_point_object(doc, "Q")
    q.SubType = "Extrémité"
    q.Line1, q.FromEnd = (ln, ["Edge1"]), True
    doc.recompute()
    assert abs(q.Shape.Point.x - 10.0) < 1e-12


def test_point_on_plane_projection(doc):
    pl = _feat(doc, "P", Part.makePlane(10, 10, V(0, 0, 4)))
    p = W.make_point_object(doc)
    p.SubType = "Sur plan"
    p.Point1, p.RefPlane = V(3, 3, 9), (pl, ["Face1"])
    doc.recompute()
    assert (p.Shape.Point - V(3, 3, 4)).Length < 1e-9


def test_point_missing_reference(doc):
    p = W.make_point_object(doc)
    p.SubType = "Sur courbe"
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_MISSING" in _codes(p)


def test_point_tangent(doc):
    c = _feat(doc, "C", Part.makeCircle(5.0))
    p = W.make_point_object(doc)
    p.SubType = "Tangent"
    p.Line1, p.Direction = (c, ["Edge1"]), V(1, 0, 0)
    doc.recompute()
    assert p.OperationSuccess
    assert abs(abs(p.Shape.Point.y) - 5.0) < 1e-6 and abs(p.Shape.Point.x) < 1e-6


# ------------------------------------------------------------------------- Conic
def test_conic_parabola(doc):
    c = W.make_conic_object(doc)
    doc.recompute()
    assert c.OperationSuccess and c.Shape.Edges
    assert "AS_CONIC_KIND" in _codes(c)
    e = c.Shape.Edges[0]
    assert (e.valueAt(e.FirstParameter) - V(0, 0, 0)).Length < 1e-9
    assert (e.valueAt(e.LastParameter) - V(20, 0, 0)).Length < 1e-9


def test_conic_through_point(doc):
    c = W.make_conic_object(doc)
    c.UsePassPoint, c.Point3 = True, V(10, 4, 0)
    doc.recompute()
    assert c.OperationSuccess
    assert c.Shape.distToShape(Part.Vertex(V(10, 4, 0)))[0] < 1e-6


# ------------------------------------------------------------------------- Helix / Spiral
def test_helix_cylindrical(doc):
    h = W.make_helix_object(doc)
    h.Radius, h.Pitch, h.Height = 10.0, 5.0, 20.0
    doc.recompute()
    assert h.OperationSuccess
    bb = h.Shape.BoundBox
    assert abs(bb.ZMax - bb.ZMin - 20.0) < 1e-6 and abs(bb.XMax - 10.0) < 1e-6


def test_helix_placed_on_axis(doc):
    h = W.make_helix_object(doc)
    h.Point1, h.Direction = V(1, 2, 3), V(1, 0, 0)
    doc.recompute()
    assert h.OperationSuccess
    a, b = h.Shape.Vertexes[0].Point, h.Shape.Vertexes[-1].Point
    assert abs(b.x - a.x - 20.0) < 1e-6 and abs(a.x - 1.0) < 1e-6


def test_helix_tapered_end_radius(doc):
    h = W.make_helix_object(doc)
    h.Radius, h.Pitch, h.Height, h.Taper = 5.0, 5.0, 10.0, 10.0
    doc.recompute()
    assert h.OperationSuccess
    end = h.Shape.valueAt(h.Shape.LastParameter)
    assert abs(math.hypot(end.x, end.y) - (5.0 + 10.0 * math.tan(math.radians(10.0)))) < 1e-3


def test_helix_invalid_pitch(doc):
    h = W.make_helix_object(doc)
    h.Pitch = 0.0
    doc.recompute()
    assert not h.OperationSuccess and "AS_INPUT_INVALID" in _codes(h)


def test_spiral(doc):
    s = W.make_spiral_object(doc)
    s.Radius, s.EndRadius, s.Turns = 2.0, 20.0, 3.0
    doc.recompute()
    assert s.OperationSuccess
    start, end = s.Shape.valueAt(s.Shape.FirstParameter), s.Shape.valueAt(s.Shape.LastParameter)
    assert abs(math.hypot(start.x, start.y) - 2.0) < 1e-6 and abs(math.hypot(end.x, end.y) - 20.0) < 1e-6


# ------------------------------------------------------------------------- Polyline
def test_polyline_with_corner(doc):
    p = W.make_polyline_object(doc)
    p.Vertices = [V(0, 0, 0), V(10, 0, 0), V(10, 10, 0)]
    p.Radii = [0.0, 2.0, 0.0]
    doc.recompute()
    assert p.OperationSuccess and p.Shape.ShapeType == "Wire"
    assert len(p.Shape.Edges) == 3
    assert abs(p.Shape.Length - (8.0 + 8.0 + math.pi)) < 1e-6


def test_polyline_too_few_vertices(doc):
    p = W.make_polyline_object(doc)
    p.Vertices = [V(0, 0, 0)]
    doc.recompute()
    assert not p.OperationSuccess


# ------------------------------------------------------------------------- Connect
def test_connect_g1_between_lines(doc):
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (20, 10, 0), (30, 10, 0))
    c = W.make_connect_object(doc)
    c.Line1, c.Line2 = (a, ["Edge1"]), (b, ["Edge1"])
    c.End1, c.End2 = True, False
    doc.recompute()
    assert c.OperationSuccess
    e = c.Shape.Edges[0]
    p0, p1 = e.valueAt(e.FirstParameter), e.valueAt(e.LastParameter)
    assert (p0 - V(10, 0, 0)).Length < 1e-9 and (p1 - V(20, 10, 0)).Length < 1e-9
    assert e.tangentAt(e.FirstParameter).getAngle(V(1, 0, 0)) < 1e-6
    assert e.tangentAt(e.LastParameter).getAngle(V(1, 0, 0)) < 1e-6


def test_connect_g2_between_arcs(doc):
    arc1 = _feat(doc, "A1", Part.Arc(V(10, 0, 0), V(7.07, 7.07, 0) * 1.0, V(0, 10, 0)).toShape())
    b = _line(doc, "B", (-10, 20, 0), (-20, 20, 0))
    c = W.make_connect_object(doc)
    c.Line1, c.Line2, c.Continuity = (arc1, ["Edge1"]), (b, ["Edge1"]), "G2"
    c.End1, c.End2 = True, False
    doc.recompute()
    assert c.OperationSuccess and c.Shape.Edges


def test_connect_missing_curve(doc):
    c = W.make_connect_object(doc)
    doc.recompute()
    assert not c.OperationSuccess and "AS_INPUT_MISSING" in _codes(c)


# ------------------------------------------------------------------------- Corner
def test_corner_arc(doc):
    a = _line(doc, "A", (0, 0, 0), (20, 0, 0))
    b = _line(doc, "B", (0, 0, 0), (0, 20, 0))
    k = W.make_corner_object(doc)
    k.Line1, k.Line2, k.Radius = (a, ["Edge1"]), (b, ["Edge1"]), 5.0
    doc.recompute()
    assert k.OperationSuccess
    e = k.Shape.Edges[0]
    assert type(e.Curve).__name__ in ("Circle", "ArcOfCircle")
    assert abs(e.Curve.Radius - 5.0) < 1e-9


def test_corner_parallel_lines(doc):
    a = _line(doc, "A", (0, 0, 0), (20, 0, 0))
    b = _line(doc, "B", (0, 5, 0), (20, 5, 0))
    k = W.make_corner_object(doc)
    k.Line1, k.Line2 = (a, ["Edge1"]), (b, ["Edge1"])
    doc.recompute()
    assert not k.OperationSuccess


# ------------------------------------------------------------------------- Spine
def test_spine_through_centres(doc):
    cs = [_feat(doc, "S%d" % i, Part.makeCircle(3.0, V(0, 0, 10.0 * i))) for i in range(4)]
    s = W.make_spine_object(doc)
    s.Curves = cs
    doc.recompute()
    assert s.OperationSuccess
    for i in range(4):
        assert s.Shape.distToShape(Part.Vertex(V(0, 0, 10.0 * i)))[0] < 1e-6


def test_spine_needs_two_curves(doc):
    s = W.make_spine_object(doc)
    s.Curves = [_feat(doc, "S", Part.makeCircle(3.0))]
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_MISSING" in _codes(s)


# ------------------------------------------------------------------------- Extremum
def test_extremum_on_edge(doc):
    c = _feat(doc, "C", Part.makeCircle(5.0))
    x = W.make_extremum_object(doc)
    x.Line1, x.Direction = (c, ["Edge1"]), V(0, 1, 0)
    doc.recompute()
    assert x.OperationSuccess
    assert abs(x.Shape.Point.y - 5.0) < 1e-2


def test_extremum_minimum_on_face(doc):
    sph = _feat(doc, "Sph", Part.makeSphere(5.0))
    x = W.make_extremum_object(doc)
    x.Line1, x.Direction, x.Maximum = (sph, []), V(0, 0, 1), False
    doc.recompute()
    assert x.OperationSuccess
    assert abs(x.Shape.Point.z + 5.0) < 1e-2
