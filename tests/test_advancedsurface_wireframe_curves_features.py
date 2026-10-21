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
    p.CurveMode, p.Ratio, p.FromEnd = "Fraction de longueur de courbe", 0.4, False
    doc.recompute()
    assert abs(p.Shape.Point.x - 4.0) < 1e-9
    p.FromEnd = True                                                         # reversed: the ratio is measured from the end
    doc.recompute()
    assert abs(p.Shape.Point.x - 6.0) < 1e-9


def test_point_on_curve_from_a_reference_point(doc):
    ln = _line(doc, "L", (0, 0, 0), (10, 0, 0))
    ref = _feat(doc, "R", Part.Vertex(V(4, 0, 0)))
    p = W.make_point_object(doc)
    p.SubType = "Sur courbe"
    p.Line1, p.RefPoint, p.Distance = (ln, ["Edge1"]), (ref, ["Vertex1"]), 3.0
    doc.recompute()
    assert abs(p.Shape.Point.x - 7.0) < 1e-9
    p.FromEnd = True                                                         # reversed: towards the start of the curve
    doc.recompute()
    assert abs(p.Shape.Point.x - 1.0) < 1e-9


def test_point_on_curve_euclidean_and_along_direction(doc):
    arc = _feat(doc, "A", Part.makeCircle(10.0, V(0, 0, 0), V(0, 0, 1), 0.0, 180.0))
    p = W.make_point_object(doc)
    p.SubType = "Sur courbe"
    p.Line1, p.Distance, p.Euclidean = (arc, ["Edge1"]), 10.0, True
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    chord = (p.Shape.Point - V(10, 0, 0)).Length
    assert abs(chord - 10.0) < 1e-5 and abs(math.degrees(math.atan2(p.Shape.Point.y, p.Shape.Point.x)) - 60.0) < 1e-3
    geo = W.make_point_object(doc, "G")
    geo.SubType = "Sur courbe"
    geo.Line1, geo.Distance = (arc, ["Edge1"]), 10.0
    doc.recompute()
    assert abs(math.degrees(math.atan2(geo.Shape.Point.y, geo.Shape.Point.x)) - math.degrees(1.0)) < 1e-3      # arc length 10 on r = 10
    d = W.make_point_object(doc, "D")
    d.SubType, d.CurveMode = "Sur courbe", "Distance selon direction"
    d.Line1, d.Distance, d.Direction = (arc, ["Edge1"]), -10.0, V(1, 0, 0)
    doc.recompute()
    assert d.OperationSuccess and abs(d.Shape.Point.x) < 1e-6 and abs(d.Shape.Point.y - 10.0) < 1e-6
    far = W.make_point_object(doc, "F")
    far.SubType, far.Line1, far.Distance, far.Euclidean = "Sur courbe", (arc, ["Edge1"]), 50.0, True
    doc.recompute()
    assert not far.OperationSuccess and "AS_INPUT_INVALID" in _codes(far)


def test_point_on_curve_out_of_range(doc):
    ln = _line(doc, "L", (0, 0, 0), (10, 0, 0))
    p = W.make_point_object(doc)
    p.SubType = "Sur courbe"
    p.Line1 = (ln, ["Edge1"])
    p.Distance = 50.0
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_INVALID" in _codes(p)


def test_point_centre_of_circle_ellipse_and_sphere(doc):
    c = _feat(doc, "C", Part.makeCircle(5.0, V(1, 1, 0)))
    p = W.make_point_object(doc)
    p.SubType = W.POINT_CENTER
    p.Line1 = (c, ["Edge1"])
    doc.recompute()
    assert (p.Shape.Point - V(1, 1, 0)).Length < 1e-9
    el = _feat(doc, "E", Part.Ellipse(V(0, 0, 0), 6.0, 3.0).toShape())
    q = W.make_point_object(doc, "Q")
    q.SubType, q.Line1 = W.POINT_CENTER, (el, ["Edge1"])
    doc.recompute()
    assert q.OperationSuccess and q.Shape.Point.Length < 1e-9
    sph = _feat(doc, "S", Part.makeSphere(4.0, V(2, 3, 4)))
    r = W.make_point_object(doc, "R")
    r.SubType, r.Line1 = W.POINT_CENTER, (sph, ["Face1"])
    doc.recompute()
    assert r.OperationSuccess and (r.Shape.Point - V(2, 3, 4)).Length < 1e-9
    ln = _line(doc, "L", (0, 0, 0), (10, 0, 0))
    bad = W.make_point_object(doc, "Bad")
    bad.SubType, bad.Line1 = W.POINT_CENTER, (ln, ["Edge1"])
    doc.recompute()
    assert not bad.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad)


def test_point_on_plane_h_v_and_projection(doc):
    pl = _feat(doc, "P", Part.makePlane(10, 10, V(0, 0, 4)))
    p = W.make_point_object(doc)
    p.SubType = "Sur plan"
    p.RefPlane, p.PlaneH, p.PlaneV = (pl, ["Face1"]), 3.0, 2.0
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    assert (p.Shape.Point - V(3, 2, 4)).Length < 1e-9                       # H, V from the origin projected on the plane
    ref = _feat(doc, "R", Part.Vertex(V(5, 5, 9)))
    p.RefPoint = (ref, ["Vertex1"])
    doc.recompute()
    assert (p.Shape.Point - V(8, 7, 4)).Length < 1e-9                       # H, V from the reference point projected on it
    wall = _feat(doc, "W", Part.makePlane(40, 40, V(-5, -5, 12), V(0, 0, 1)))
    p.ProjSurface = (wall, ["Face1"])
    doc.recompute()
    assert (p.Shape.Point - V(8, 7, 12)).Length < 1e-9                      # projected along the plane normal onto the surface


def test_point_on_surface_walks_the_given_distance(doc):
    face = _feat(doc, "F", Part.makePlane(20, 20, V(0, 0, 0), V(0, 0, 1)))
    p = W.make_point_object(doc)
    p.SubType = "Sur surface"
    p.RefSurface, p.Direction, p.Distance = (face, ["Face1"]), V(1, 0, 0), 4.0
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    assert (p.Shape.Point - V(14, 10, 0)).Length < 1e-3                     # from the middle of the face
    cyl = [f for f in Part.makeCylinder(5, 20).Faces if type(f.Surface).__name__ == "Cylinder"][0]
    c = _feat(doc, "C", cyl)
    q = W.make_point_object(doc, "Q")
    ref = _feat(doc, "R", Part.Vertex(V(5, 0, 10)))
    q.SubType, q.RefSurface, q.RefPoint = "Sur surface", (c, ["Face1"]), (ref, ["Vertex1"])
    q.Direction, q.Distance = V(0, 1, 0), 5.0 * math.pi / 2.0               # a quarter of the circumference, around the axis
    doc.recompute()
    assert q.OperationSuccess, [d.message_fr for d in load_diagnostics(q).items]
    assert (q.Shape.Point - V(0, 5, 10)).Length < 2e-2
    q.Distance = 500.0
    doc.recompute()
    assert not q.OperationSuccess and "AS_INPUT_INVALID" in _codes(q)


def test_point_between_two_points_reversed_and_on_support(doc):
    p = W.make_point_object(doc)
    p.SubType = "Entre deux points"
    p.Point1, p.Point2, p.Ratio, p.FromEnd = V(0, 0, 0), V(10, 0, 0), 0.25, True
    doc.recompute()
    assert abs(p.Shape.Point.x - 7.5) < 1e-12                               # reversed: 25 % counted from point 2
    floor = _feat(doc, "Floor", Part.makePlane(40, 40, V(-5, -5, -3), V(0, 0, 1)))
    p.Support, p.FromEnd = (floor, ["Face1"]), False
    doc.recompute()
    assert (p.Shape.Point - V(2.5, 0, -3)).Length < 1e-9                    # projected on the support


def test_point_missing_reference(doc):
    p = W.make_point_object(doc)
    p.SubType = "Sur courbe"
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_MISSING" in _codes(p)


def test_point_tangent(doc):
    c = _feat(doc, "C", Part.makeCircle(5.0))
    p = W.make_point_object(doc)
    p.SubType = "Tangent sur courbe"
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


def test_conic_tangent_point_support_and_unapplied_constraints(doc):
    c = W.make_conic_object(doc)
    c.UseTangentPoint, c.TangentPoint = True, V(10, 10, 0)
    c.Direction, c.Direction2 = V(1, 0, 0), V(0, 0, 1)                              # ignored: the tangents come from the point
    doc.recompute()
    assert c.OperationSuccess, [d.message_fr for d in load_diagnostics(c).items]
    assert c.Shape.distToShape(Part.Vertex(V(10, 5, 0)))[0] < 1e-6                  # the parabola passes through the middle
    floor = _feat(doc, "Floor", Part.makePlane(40, 40, V(-5, -5, 0)))
    f = W.make_conic_object(doc, "F")
    f.Point1, f.Point2, f.Support = V(0, 0, 3), V(20, 0, 4), (floor, ["Face1"])
    doc.recompute()
    assert f.OperationSuccess and abs(f.Shape.BoundBox.ZMax) < 1e-9                 # drawn in the support plane
    other = _feat(doc, "Other", Part.Vertex(V(5, 1, 0)))
    c.PassPoint2 = (other, ["Vertex1"])
    doc.recompute()
    assert c.OperationSuccess and "AS_OPTION_NOT_APPLIED" in _codes(c)


def test_conic_unchecked_parameter_means_a_passing_point(doc):
    c = W.make_conic_object(doc)
    c.UseParameter, c.Point3 = False, V(10, 4, 0)
    doc.recompute()
    assert c.OperationSuccess and c.Shape.distToShape(Part.Vertex(V(10, 4, 0)))[0] < 1e-6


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
    h.Radius, h.Pitch, h.Height, h.Taper, h.TaperSense = 5.0, 5.0, 10.0, 10.0, "Augmentation"
    doc.recompute()
    assert h.OperationSuccess
    end = h.Shape.valueAt(h.Shape.LastParameter)
    assert abs(math.hypot(end.x, end.y) - (5.0 + 10.0 * math.tan(math.radians(10.0)))) < 1e-3
    h.TaperSense = "Diminution"                                                  # the CATIA default : the radius shrinks
    doc.recompute()
    end = h.Shape.valueAt(h.Shape.LastParameter)
    assert abs(math.hypot(end.x, end.y) - (5.0 - 10.0 * math.tan(math.radians(10.0)))) < 1e-3


def _edge0(obj):
    return obj.Shape.Edges[0]


def _axis(doc):
    return _feat(doc, "Axis", Part.makeLine(V(0, 0, 0), V(0, 0, 1)))


def test_helix_start_point_and_axis_give_the_radius_and_the_origin(doc):
    h = W.make_helix_object(doc)
    h.Point1, h.AxisRef, h.Pitch, h.Height = V(3, 0, 2), (_axis(doc), ["Edge1"]), 5.0, 10.0
    doc.recompute()
    assert h.OperationSuccess, [d.message_fr for d in load_diagnostics(h).items]
    e = _edge0(h)
    start = e.valueAt(e.FirstParameter)
    assert (start - V(3, 0, 2)).Length < 1e-6                                       # starts at the chosen point
    assert abs(h.Shape.BoundBox.ZMin - 2.0) < 1e-6 and abs(h.Shape.BoundBox.ZMax - 12.0) < 1e-6
    assert abs(h.Shape.BoundBox.XMax - 3.0) < 1e-6
    h.StartAngle = 90.0                                                              # « Angle de départ »
    doc.recompute()
    assert (_edge0(h).valueAt(_edge0(h).FirstParameter) - V(0, 3, 2)).Length < 1e-6


def test_helix_orientation_reverse_and_types(doc):
    h = W.make_helix_object(doc)
    h.Point1, h.AxisRef, h.Pitch, h.Height = V(3, 0, 0), (_axis(doc), ["Edge1"]), 5.0, 10.0
    doc.recompute()
    eighth = _edge0(h).valueAt(_edge0(h).FirstParameter + (_edge0(h).LastParameter - _edge0(h).FirstParameter) / 8.0)
    assert eighth.y > 1.0                                                            # counter-clockwise : towards +y
    h.Orientation = "Sens des aiguilles"
    doc.recompute()
    eighth = _edge0(h).valueAt(_edge0(h).FirstParameter + (_edge0(h).LastParameter - _edge0(h).FirstParameter) / 8.0)
    assert eighth.y < -1.0
    h.Orientation, h.Reverse = "Sens inverse des aiguilles", True                    # « Inverser la direction »
    doc.recompute()
    assert abs(h.Shape.BoundBox.ZMin + 10.0) < 1e-6 and abs(h.Shape.BoundBox.ZMax) < 1e-6
    h.Reverse, h.HelixType, h.Pitch, h.Revolutions = False, "Pas & Révolutions", 2.0, 3.0
    doc.recompute()
    assert abs(h.Shape.BoundBox.ZLength - 6.0) < 1e-6                                # height = pitch x revolutions
    h.HelixType, h.Revolutions, h.Height = "Révolutions & Hauteur", 4.0, 8.0
    doc.recompute()
    assert abs(h.Shape.BoundBox.ZLength - 8.0) < 1e-6
    assert abs(h.Shape.Length - 4.0 * math.sqrt((2 * math.pi * 3.0) ** 2 + 2.0 ** 2)) < 1e-3     # four turns of pitch 2
    h.Revolutions = 0.0
    doc.recompute()
    assert not h.OperationSuccess and "AS_INPUT_INVALID" in _codes(h)


def test_helix_radius_follows_a_profile(doc):
    profile = _feat(doc, "Profile", Part.makeLine(V(5, 0, 0), V(2, 0, 10)))
    h = W.make_helix_object(doc)
    h.Pitch, h.Height, h.VariationMode = 5.0, 10.0, "Profil"
    doc.recompute()
    assert not h.OperationSuccess and "AS_INPUT_MISSING" in _codes(h)
    h.ProfileRef = (profile, ["Edge1"])
    doc.recompute()
    assert h.OperationSuccess, [d.message_fr for d in load_diagnostics(h).items]
    e = _edge0(h)
    start, end = e.valueAt(e.FirstParameter), e.valueAt(e.LastParameter)
    assert abs(math.hypot(start.x, start.y) - 5.0) < 1e-3 and abs(math.hypot(end.x, end.y) - 2.0) < 1e-3


def test_helix_invalid_pitch(doc):
    h = W.make_helix_object(doc)
    h.Pitch = 0.0
    doc.recompute()
    assert not h.OperationSuccess and "AS_INPUT_INVALID" in _codes(h)


def test_spiral_support_reference_direction_and_orientation(doc):
    floor = _feat(doc, "Floor", Part.makePlane(30, 30, V(-15, -15, 4)))
    ref = _feat(doc, "Ref", Part.makeLine(V(0, 0, 0), V(0, 1, 0)))
    s = W.make_spiral_object(doc)
    s.Support, s.Point1, s.Radius, s.EndRadius, s.Turns = (floor, ["Face1"]), V(1, 2, 9), 2.0, 8.0, 2.0
    doc.recompute()                                                                  # the centre is projected on the support plane
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    assert abs(s.Shape.BoundBox.ZMin - 4.0) < 1e-6 and abs(s.Shape.BoundBox.ZMax - 4.0) < 1e-6
    assert abs((s.Shape.valueAt(s.Shape.FirstParameter) - V(1, 2, 4)).Length - 2.0) < 1e-6
    s.RefDirection = (ref, ["Edge1"])                                                # the angle origin
    doc.recompute()
    assert (s.Shape.valueAt(s.Shape.FirstParameter) - V(1, 4, 4)).Length < 1e-6
    t0 = s.Shape.FirstParameter
    ccw = s.Shape.valueAt(t0 + (s.Shape.LastParameter - t0) / 16.0)                  # a quarter turn later (two turns in all)
    assert ccw.x < 1.0                                                               # counter-clockwise from +y goes towards -x
    s.Orientation = "Sens des aiguilles"
    doc.recompute()
    cw = s.Shape.valueAt(t0 + (s.Shape.LastParameter - t0) / 16.0)
    assert cw.x > 1.0


def test_spiral_types_angle_and_pitch(doc):
    s = W.make_spiral_object(doc)
    s.SpiralType, s.Radius, s.Turns, s.EndAngle, s.Pitch = "Angle & Pas", 1.0, 2.0, 180.0, 2.0
    doc.recompute()                                                                  # 2.5 turns of pitch 2 : the end radius is 6
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    end = s.Shape.valueAt(s.Shape.LastParameter)
    assert abs(math.hypot(end.x, end.y) - 6.0) < 1e-3 and end.x < 0.0               # half a turn past the start direction
    s.SpiralType, s.EndRadius = "Rayon & Pas", 7.0
    doc.recompute()                                                                  # (7 - 1) / 2 = 3 turns : back on the start direction
    end = s.Shape.valueAt(s.Shape.LastParameter)
    assert abs(end.x - 7.0) < 1e-3 and abs(end.y) < 1e-3
    s.Pitch = 0.0
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_INVALID" in _codes(s)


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
    c.Line1, c.Line2, c.Continuity, c.Continuity2 = (arc1, ["Edge1"]), (b, ["Edge1"]), "Courbure", "Courbure"
    c.End1, c.End2 = True, False
    doc.recompute()
    assert c.OperationSuccess and c.Shape.Edges


def test_connect_point_selects_the_end_and_reverse_flips_the_tangent(doc):
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (20, 10, 0), (30, 10, 0))
    start = _feat(doc, "Start", Part.Vertex(V(0.5, 0, 0)))                      # nearer to the start of A
    c = W.make_connect_object(doc)
    c.Line1, c.Line2, c.ConnPoint1 = (a, ["Edge1"]), (b, ["Edge1"]), (start, ["Vertex1"])
    doc.recompute()
    assert c.OperationSuccess, [d.message_fr for d in load_diagnostics(c).items]
    e = c.Shape.Edges[0]
    assert (e.valueAt(e.FirstParameter) - V(0, 0, 0)).Length < 1e-9                # leaves from the start of A, going backwards
    c.ConnPoint1 = None
    c.ReverseDir1 = True                                                          # from the end of A, but with the opposite tangent
    doc.recompute()
    e = c.Shape.Edges[0]
    assert (e.valueAt(e.FirstParameter) - V(10, 0, 0)).Length < 1e-9
    assert e.tangentAt(e.FirstParameter).getAngle(V(-1, 0, 0)) < 1e-6


def test_connect_continuity_per_side_and_point_continuity(doc):
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (20, 10, 0), (30, 10, 0))
    c = W.make_connect_object(doc)
    c.Line1, c.Line2, c.Continuity, c.Continuity2 = (a, ["Edge1"]), (b, ["Edge1"]), "Point", "Point"
    doc.recompute()
    e = c.Shape.Edges[0]                                                          # point continuity: a straight connection
    assert c.OperationSuccess and abs(e.Length - V(10, 10, 0).Length) < 1e-6
    c.Continuity, c.Continuity2 = "Tangence", "Point"                             # the highest one sets the curve degree
    doc.recompute()
    assert c.OperationSuccess and c.Shape.Edges[0].Length > V(10, 10, 0).Length + 1e-3


def test_connect_on_a_reference_curve_and_unapplied_options(doc):
    ring = _feat(doc, "Ring", Part.makeCircle(10.0))
    p1 = _feat(doc, "P1", Part.Vertex(V(10, 0, 0)))
    p2 = _feat(doc, "P2", Part.Vertex(V(0, 10, 0)))
    c = W.make_connect_object(doc)
    c.SubType = "Courbe de référence"
    c.RefCurve, c.ConnPoint1, c.ConnPoint2 = (ring, ["Edge1"]), (p1, ["Vertex1"]), (p2, ["Vertex1"])
    doc.recompute()
    assert c.OperationSuccess, [d.message_fr for d in load_diagnostics(c).items]
    assert abs(c.Shape.Length - 10.0 * math.pi / 2.0) < 1e-6                       # the quarter of circle between the points
    c.TrimSupports = True
    doc.recompute()
    assert c.OperationSuccess and "AS_OPTION_NOT_APPLIED" in _codes(c)
    d = W.make_connect_object(doc, "D")
    d.SubType = "Courbe de référence"
    doc.recompute()
    assert not d.OperationSuccess and "AS_INPUT_MISSING" in _codes(d)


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


def test_corner_trims_and_assembles_the_elements(doc):
    a = _line(doc, "A", (0, 0, 0), (20, 0, 0))
    b = _line(doc, "B", (0, 0, 0), (0, 20, 0))
    k = W.make_corner_object(doc)
    k.Line1, k.Line2, k.Radius = (a, ["Edge1"]), (b, ["Edge1"]), 5.0
    k.Trim1 = k.Trim2 = True
    inner = []
    for solution in range(4):
        k.Solution = solution
        doc.recompute()
        assert k.OperationSuccess, [d.message_fr for d in load_diagnostics(k).items]
        if abs(k.Shape.Length - (30.0 + 5.0 * math.pi / 2.0)) < 1e-6:
            inner.append(solution)
    assert inner and k.Shape.ShapeType == "Wire" and len(k.Shape.Edges) == 3        # the corner in the angle : both lines cut to 15 mm
    k.Trim1 = k.Trim2 = False
    doc.recompute()
    assert k.Shape.ShapeType == "Edge"
    k.OnVertex = True
    doc.recompute()
    assert k.OperationSuccess and "AS_OPTION_NOT_APPLIED" in _codes(k)


def test_corner_in_a_support_plane_or_along_a_direction(doc):
    a = _line(doc, "A", (0, 0, 0), (20, 0, 0))
    b = _line(doc, "B", (0, 0, 5), (0, 20, 5))                                      # not coplanar with A
    k = W.make_corner_object(doc)
    k.Line1, k.Line2, k.Radius = (a, ["Edge1"]), (b, ["Edge1"]), 5.0
    doc.recompute()
    assert not k.OperationSuccess and "AS_INPUT_INVALID" in _codes(k)               # skew lines without a plane
    floor = _feat(doc, "Floor", Part.makePlane(40, 40, V(-10, -10, 0)))
    k.Support = (floor, ["Face1"])
    doc.recompute()                                                                 # « Coin sur support » : drawn in the support plane
    assert k.OperationSuccess, [d.message_fr for d in load_diagnostics(k).items]
    assert abs(k.Shape.BoundBox.ZMin) < 1e-9 and abs(k.Shape.BoundBox.ZMax) < 1e-9
    z = _line(doc, "Z", (0, 0, 0), (0, 0, 10))
    d = W.make_corner_object(doc, "D")
    d.SubType = "Coin en 3D"
    d.Line1, d.Line2, d.Radius, d.DirRef = (a, ["Edge1"]), (b, ["Edge1"]), 5.0, (z, ["Edge1"])
    doc.recompute()                                                                 # « Coin en 3D » along the Z direction
    assert d.OperationSuccess and abs(d.Shape.BoundBox.ZMax) < 1e-9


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
