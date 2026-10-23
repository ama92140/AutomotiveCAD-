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
    b.Line1, b.Propagation = (f, ["Edge%d" % line_idx]), "Continuité en tangence"
    doc.recompute()
    assert b.OperationSuccess
    assert len(b.Shape.Edges) == 3                       # bottom line + arc + top line
    b.Propagation = "Pas de propagation"
    doc.recompute()
    assert len(b.Shape.Edges) == 1
    b.Propagation = "Continuité en point"                    # any angle: the whole connected boundary
    doc.recompute()
    assert len(b.Shape.Edges) == 4
    b.Propagation = "Toutes les courbes frontières"
    doc.recompute()
    assert len(b.Shape.Edges) == 4 and b.Shape.isClosed()


def test_boundary_limits_cut_the_chain(doc):
    f = _feat(doc, "F", Part.makePlane(10, 10))
    edge = [i + 1 for i, e in enumerate(f.Shape.Edges) if e.BoundBox.YMax < 1e-9][0]            # bottom edge y = 0
    corner = _feat(doc, "C", Part.Vertex(V(10, 0, 0)))
    top = _feat(doc, "T", Part.Vertex(V(10, 10, 0)))
    b = W.make_boundary_object(doc)
    b.Line1, b.Propagation = (f, ["Edge%d" % edge]), "Continuité en point"
    b.Limit1, b.Limit2 = (corner, ["Vertex1"]), (top, ["Vertex1"])
    doc.recompute()
    assert b.OperationSuccess, _codes(b)
    assert abs(b.Shape.Length - 30.0) < 1e-9                                  # the long way round, through the picked edge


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


def test_intersection_extends_linear_supports_and_segments(doc):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(1, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(5, -1, 0), V(5, 1, 0)))
    x = W.make_intersection_object(doc)
    x.Line1, x.Line2 = (a, ["Edge1"]), (b, ["Edge1"])
    doc.recompute()
    assert not x.OperationSuccess and "AS_NO_INTERSECTION" in _codes(x)              # the segments do not meet
    x.ExtendLinear1 = True
    doc.recompute()
    assert x.OperationSuccess and (x.Shape.Vertexes[0].Point - V(5, 0, 0)).Length < 1e-6
    x.ExtendLinear1, x.NonIntersecting = False, True                                  # both lines extended
    doc.recompute()
    assert x.OperationSuccess and (x.Shape.Vertexes[0].Point - V(5, 0, 0)).Length < 1e-6


def test_intersection_curve_or_points_result_and_extrapolation(doc):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(5, 0, 0), V(15, 0, 0)))
    x = W.make_intersection_object(doc)
    x.Line1, x.Line2 = (a, ["Edge1"]), (b, ["Edge1"])
    doc.recompute()
    assert x.OperationSuccess and abs(x.Shape.Length - 5.0) < 1e-6                    # overlapping part, as a curve
    x.CurveResult = "Points"
    doc.recompute()
    xs = sorted(round(v.Point.x, 6) for v in x.Shape.Vertexes)
    assert x.OperationSuccess and xs == [5.0, 10.0]
    arc = _feat(doc, "Arc", Part.makeCircle(5.0, V(0, 0, 0), V(0, 0, 1), 0.0, 90.0))
    cut = _feat(doc, "Cut", Part.makeLine(V(-10, 0, 0), V(10, 0, 0)))
    y = W.make_intersection_object(doc, "Y")
    y.Line1, y.Line2, y.CurveResult = (arc, ["Edge1"]), (cut, ["Edge1"]), "Points"
    doc.recompute()
    assert y.OperationSuccess and len(y.Shape.Vertexes) == 1                          # the quarter arc meets the axis once
    y.ExtrapolateFirst = True                                                         # the arc becomes the full circle
    doc.recompute()
    assert y.OperationSuccess and sorted(round(v.Point.x, 6) for v in y.Shape.Vertexes) == [-5.0, 5.0]


def test_intersection_solid_with_surface_gives_contour_or_surface(doc):
    box = _feat(doc, "Box", Part.makeBox(10, 10, 10))
    plane = _feat(doc, "P", Part.makePlane(40, 40, V(-5, -5, 5)))
    x = W.make_intersection_object(doc)
    x.Line1, x.Line2 = box, plane
    doc.recompute()
    assert x.OperationSuccess and abs(x.Shape.Length - 40.0) < 1e-6                   # contour of the section
    x.SolidResult = "Surface"
    doc.recompute()
    assert x.OperationSuccess and abs(x.Shape.Area - 100.0) < 1e-6                    # the part of the plane inside the box


def test_parallel_support_reverse_point_both_sides_and_smoothing(doc):
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    floor = _feat(doc, "Floor", Part.makePlane(20, 20, V(-5, -5, 0)))
    p = W.make_parallel_object(doc)
    p.Line1, p.Support, p.Distance = (line, ["Edge1"]), (floor, ["Face1"]), 3.0
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    assert abs(abs(p.Shape.BoundBox.YMin) - 3.0) < 1e-9 and abs(p.Shape.BoundBox.YLength) < 1e-9   # a straight line, offset in the plane
    y_plus = p.Shape.BoundBox.YMin
    p.Reverse = True
    doc.recompute()
    assert abs(p.Shape.BoundBox.YMin + y_plus) < 1e-9
    p.Reverse = False
    point = _feat(doc, "Pt", Part.Vertex(V(5, -2, 0)))
    p.RefPoint = (point, ["Vertex1"])
    doc.recompute()
    assert abs(p.Shape.BoundBox.YMin + 3.0) < 1e-9                                    # on the side of the chosen point
    p.RefPoint, p.BothSides = None, True
    doc.recompute()
    assert p.OperationSuccess and len(p.Shape.Edges) == 2
    circle = _feat(doc, "C", Part.makeCircle(10.0))
    q = W.make_parallel_object(doc, "Q")
    q.Line1, q.Distance, q.Corner, q.Smoothing = (circle, ["Edge1"]), 2.0, "Pointu", "Tangence"
    doc.recompute()
    assert q.OperationSuccess and len(q.Shape.Edges) == 1
    assert abs(q.Shape.Length - 2 * math.pi * 12.0) < 0.1 or abs(q.Shape.Length - 2 * math.pi * 8.0) < 0.1


def test_projection_normal_and_direction(doc):
    f = _feat(doc, "F", Part.makePlane(20, 20, V(-10, -10, 0)))
    c = _feat(doc, "C", Part.makeCircle(3, V(0, 0, 10)))
    p = W.make_projection_object(doc)
    p.Line1, p.Line2 = (c, ["Edge1"]), (f, ["Face1"])
    doc.recompute()
    assert p.OperationSuccess and abs(p.Shape.BoundBox.ZMax) < 1e-6
    assert abs(p.Shape.Length - 2 * math.pi * 3) < 1e-6
    p.SubType, p.Direction = "Selon une direction", V(1, 0, -1)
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
    k.SubType, k.Direction, k.Direction2 = "Selon des directions", V(0, 0, 1), V(0, 1, 0)
    doc.recompute()
    assert k.OperationSuccess
    bb = k.Shape.BoundBox
    assert abs(bb.XMax - 10.0) < 1e-6 and abs(bb.YMax - 10.0) < 1e-6 and abs(bb.ZMax - 5.0) < 1e-6


def test_combine_normals_uses_the_plane_normal_of_each_curve(doc):
    # a planar curve in z = 0 and one in y = 0 : the normals are Z and Y, as in the explicit-directions test
    c1 = _feat(doc, "C1", Part.makePolygon([V(0, 0, 0), V(10, 10, 0), V(20, 0, 0)]))
    c2 = _feat(doc, "C2", Part.makePolygon([V(0, 0, 0), V(10, 0, 5), V(20, 0, 0)]))
    k = W.make_combine_object(doc)
    k.Line1, k.Line2 = (c1, ["Edge1"]), (c2, ["Edge1"])
    doc.recompute()                                                                  # default type: Normales
    assert k.SubType == "Normales"
    straight = _feat(doc, "S", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    bad = W.make_combine_object(doc, "Bad")
    bad.Line1, bad.Line2 = (straight, ["Edge1"]), (c2, ["Edge1"])
    doc.recompute()
    assert not bad.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad)
    wire1 = _feat(doc, "W1", Part.Wire(c1.Shape.Edges))
    wire2 = _feat(doc, "W2", Part.Wire(c2.Shape.Edges))
    both = W.make_combine_object(doc, "Both")
    both.Line1, both.Line2 = wire1, wire2
    doc.recompute()
    assert both.OperationSuccess, [d.message_fr for d in load_diagnostics(both).items]
    bb = both.Shape.BoundBox
    assert abs(bb.XMax - 20.0) < 1e-6 and abs(bb.YMax - 10.0) < 1e-6 and abs(bb.ZMax - 5.0) < 1e-6


def test_projection_nearest_solution_and_smoothing(doc):
    # the circle projects along Z on two stacked planes ; only the one closest to the curve is kept
    low = _feat(doc, "Low", Part.makePlane(20, 20, V(-10, -10, 0)))
    high = _feat(doc, "High", Part.makePlane(20, 20, V(-10, -10, 8)))
    c = _feat(doc, "C", Part.makeCircle(3, V(0, 0, 10)))
    both = _feat(doc, "Both", Part.Compound([low.Shape.Faces[0], high.Shape.Faces[0]]))
    p = W.make_projection_object(doc)
    p.Line1, p.Line2 = (c, ["Edge1"]), (both, [""])
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    assert abs(p.Shape.BoundBox.ZMax - 8.0) < 1e-6 and abs(p.Shape.BoundBox.ZMin - 8.0) < 1e-6      # the high plane (2 mm away)
    p.NearestSolution = False
    doc.recompute()
    assert abs(p.Shape.BoundBox.ZMin) < 1e-6 and abs(p.Shape.BoundBox.ZMax - 8.0) < 1e-6
    p.NearestSolution, p.Smoothing = True, "Courbure"
    doc.recompute()
    assert p.OperationSuccess and len(p.Shape.Edges) == 1
    assert abs(p.Shape.Length - 2 * math.pi * 3) < 0.05                                              # approximation of the circle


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


def test_split_by_a_curve_that_stops_inside_explains_why(doc):
    f = _feat(doc, "F", Part.makePlane(20, 20))
    c = _feat(doc, "C", Part.makeLine(V(5, 10, 0), V(15, 10, 0)))
    import HybridOps as H
    s = H.make_split_object(doc)
    s.Line1, s.Line2 = (f, ["Face1"]), (c, ["Edge1"])
    doc.recompute()
    assert not s.OperationSuccess
    from advanced_surface_core.persist import load_diagnostics
    assert any("bord à bord" in d.message_fr for d in load_diagnostics(s).items)
    c.Shape = Part.makeLine(V(-5, 10, 0), V(25, 10, 0))
    doc.recompute()
    assert s.OperationSuccess and len(s.Shape.Faces) == 1 and s.Shape.Area == pytest.approx(200.0)


def test_split_by_a_curve_that_stops_a_hair_short_of_the_boundary(doc):
    f = _feat(doc, "F", Part.makePlane(20, 20))
    c = _feat(doc, "C", Part.makeLine(V(10, 0.0005, 0), V(10, 19.9995, 0)))              # 0.5 µm short of both edges
    import HybridOps as H
    s = H.make_split_object(doc)
    s.Line1, s.Line2, s.Point1 = (f, ["Face1"]), (c, ["Edge1"]), V(2, 10, 0)
    doc.recompute()
    from advanced_surface_core.persist import load_diagnostics
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    assert s.Shape.Area == pytest.approx(200.0, rel=1e-3)


def test_split_refuses_a_cutter_identical_to_the_target(doc):
    f = _feat(doc, "F", Part.makePlane(20, 20))
    import HybridOps as H
    s = H.make_split_object(doc)
    s.Line1, s.Line2 = (f, ["Face1"]), (f, ["Face1"])
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_INVALID" in _codes(s)


def test_split_swaps_roles_when_a_curve_is_cut_by_its_own_surface(doc):
    f = _feat(doc, "F", Part.makePlane(20, 20))
    c = _feat(doc, "C", Part.makeLine(V(10, 0, 0), V(10, 20, 0)))
    import HybridOps as H
    s = H.make_split_object(doc)
    s.Line1, s.Line2, s.Point1 = (c, ["Edge1"]), (f, ["Face1"]), V(2, 10, 0)
    doc.recompute()
    from advanced_surface_core.persist import load_diagnostics
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    assert "AS_SPLIT_ROLES_SWAPPED" in _codes(s) and s.Shape.Area == pytest.approx(200.0, rel=1e-3)


def test_split_by_a_plane_smaller_than_the_surface_treats_the_plane_as_infinite(doc):
    surface = _feat(doc, "S", Part.makePlane(40, 40, V(-20, -20, 0)))
    small = _feat(doc, "P", Part.makePlane(4, 4, V(0, 0, -2), V(1, 0, 0)))               # plane x = 0, only 4 x 4
    import HybridOps as H
    s = H.make_split_object(doc)
    s.Line1, s.Line2, s.Point1 = (surface, ["Face1"]), (small, ["Face1"]), V(-10, 0, 0)
    doc.recompute()
    from advanced_surface_core.persist import load_diagnostics
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    assert s.Shape.Area == pytest.approx(800.0, rel=1e-3)


def test_parallel_on_a_cylindrical_support_projects_the_curve_and_offsets_along_the_surface(doc):
    cyl = _feat(doc, "Cyl", Part.makeCylinder(10, 40))
    face_index = [i + 1 for i, f in enumerate(cyl.Shape.Faces) if type(f.Surface).__name__ == "Cylinder"][0]
    line = _feat(doc, "L", Part.makeLine(V(13, 0, 5), V(13, 0, 30)))                      # floats 3 mm in front of the cylinder
    p = W.make_parallel_object(doc)
    p.Line1, p.Support, p.Distance = (line, ["Edge1"]), (cyl, ["Face%d" % face_index]), 4.0
    doc.recompute()
    assert p.OperationSuccess, _codes(p)
    assert "AS_PARALLEL_PROJECTED" in _codes(p)
    box = p.Shape.BoundBox
    assert abs(box.ZMin - 5.0) < 0.2 and abs(box.ZMax - 30.0) < 0.2
    e = p.Shape.Edges[0]
    for t in (0.1, 0.5, 0.9):
        q = e.valueAt(e.FirstParameter + t * (e.LastParameter - e.FirstParameter))
        assert abs(math.hypot(q.x, q.y) - 10.0) < 1e-3                                       # stays on the cylinder
    p.ParallelMode = "Géodésique"
    doc.recompute()
    q = p.Shape.Edges[0].valueAt(p.Shape.Edges[0].FirstParameter)
    assert abs(math.atan2(abs(q.y), q.x) - 4.0 / 10.0) < 0.01                                # arc length 4 on a radius-10 cylinder


def test_parallel_with_a_plane_support_projects_a_curve_that_does_not_lie_on_it(doc):
    plane = _feat(doc, "P", Part.makePlane(40, 40, V(-20, -20, 0)))
    line = _feat(doc, "L", Part.makeLine(V(-10, 0, 5), V(10, 0, 5)))                       # 5 mm above the plane
    p = W.make_parallel_object(doc)
    p.Line1, p.Support, p.Distance = (line, ["Edge1"]), (plane, ["Face1"]), 3.0
    doc.recompute()
    assert p.OperationSuccess, _codes(p)
    assert "AS_PARALLEL_PROJECTED" in _codes(p)
    bb = p.Shape.BoundBox
    assert abs(bb.ZMin) < 1e-6 and abs(bb.ZMax) < 1e-6 and abs(abs(bb.YMin) - 3.0) < 1e-3 and abs(bb.XMin + 10.0) < 1e-3
