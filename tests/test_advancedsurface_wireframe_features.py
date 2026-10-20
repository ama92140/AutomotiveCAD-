# -*- coding: utf-8 -*-
"""Features fil de fer (Plane / Line / Circle) dans le cadre de build GSD, sous FreeCAD."""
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

from WireframeFeatures import make_circle_object, make_line_object, make_plane_object  # noqa: E402
from advanced_surface_core.config import CURRENT_ALGO_LEVEL  # noqa: E402
from advanced_surface_core.persist import load_diagnostics, load_journal  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASWire_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _edge_obj(doc, name, a, b):
    o = doc.addObject("Part::Feature", name)
    o.Shape = Part.makeLine(V(*a), V(*b))
    return o


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


# ------------------------------------------------------------------------- planes
def test_plane_three_points(doc):
    p = make_plane_object(doc)
    p.SubType = "Par trois points"
    p.Point1, p.Point2, p.Point3 = V(0, 0, 5), V(1, 0, 5), V(0, 1, 5)
    p.Size = 40.0
    doc.recompute()
    assert p.OperationSuccess and p.Shape.ShapeType == "Face"
    assert abs(p.Shape.Area - 1600.0) < 1e-6 and abs(p.Shape.BoundBox.ZMin - 5.0) < 1e-9
    assert p.AsAlgoLevel == CURRENT_ALGO_LEVEL and _codes(p) == []
    faces = [i for e in load_journal(p).entries if e.role == "face" for i in e.outputs]
    assert len(faces) == 1


def test_plane_collinear_points_is_a_typed_error(doc):
    p = make_plane_object(doc)
    p.SubType = "Par trois points"
    p.Point1, p.Point2, p.Point3 = V(0, 0, 0), V(1, 0, 0), V(2, 0, 0)
    doc.recompute()
    assert p.OperationSuccess is False and _codes(p) == ["AS_INPUT_INVALID"]


def test_plane_equation_with_point_and_axes(doc):
    p = make_plane_object(doc)
    p.SubType = "Equation"
    p.EqA, p.EqB, p.EqC, p.EqD = 0.0, 0.0, 1.0, 7.0          # z = 7
    doc.recompute()
    assert p.OperationSuccess and abs(p.Shape.BoundBox.ZMax - 7.0) < 1e-9
    p.EqC, p.EqD = 2.0, 14.0                                 # same plane, any scale of (A, B, C, D)
    doc.recompute()
    assert abs(p.Shape.BoundBox.ZMax - 7.0) < 1e-9
    pt = doc.addObject("Part::Feature", "Pt")
    pt.Shape = Part.Vertex(V(0, 0, 2))
    q = make_plane_object(doc, "P2")
    q.SubType = "Equation"
    q.EqA, q.EqB, q.EqC, q.RefPoint = 0.0, 1.0, 0.0, (pt, ["Vertex1"])
    doc.recompute()                                          # normal Y through the point
    assert q.OperationSuccess and abs(q.Shape.BoundBox.YMin) < 1e-9 and q.Shape.BoundBox.ZLength > 1
    ax = doc.addObject("App::Placement", "Ax")
    ax.Placement = App.Placement(V(0, 0, 10), App.Rotation(V(1, 0, 0), 90))   # local Z becomes -Y ... local Y becomes +Z
    r = make_plane_object(doc, "P3")
    r.SubType = "Equation"
    r.EqA, r.EqB, r.EqC, r.EqD, r.RefAxes = 0.0, 1.0, 0.0, 3.0, (ax, [""])   # local y = 3 -> global z = 13
    doc.recompute()
    assert r.OperationSuccess, [d.message_fr for d in load_diagnostics(r).items]
    assert abs(r.Shape.BoundBox.ZMin - 13.0) < 1e-9 and abs(r.Shape.BoundBox.ZMax - 13.0) < 1e-9


def test_plane_parallel_through_a_point(doc):
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = Part.makePlane(10, 10)
    p = make_plane_object(doc)
    p.SubType, p.RefPlane, p.Point1 = "Parallèle par un point", (base, ["Face1"]), V(1, 2, 9)
    doc.recompute()
    assert p.OperationSuccess and abs(p.Shape.BoundBox.ZMin - 9.0) < 1e-9 and abs(p.Shape.BoundBox.ZMax - 9.0) < 1e-9


def test_plane_angle_normal_and_projected_axis(doc):
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = Part.makePlane(10, 10)
    axis = _edge_obj(doc, "Axis", (0, 0, 0), (10, 0, 0))
    p = make_plane_object(doc)
    p.SubType, p.RefPlane, p.AxisLine, p.Angle = "Angle/Normal à un plan", (base, ["Face1"]), (axis, ["Edge1"]), 90.0
    doc.recompute()
    assert p.OperationSuccess and abs(abs(p.Shape.normalAt(0, 0).y) - 1.0) < 1e-9
    high = _edge_obj(doc, "High", (0, 0, 4), (10, 0, 4))                 # parallel to the plane, 4 mm above it
    p.AxisLine = (high, ["Edge1"])
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_INVALID" in _codes(p)
    p.ProjectAxis = True                                                 # projected on the reference plane first
    doc.recompute()
    assert p.OperationSuccess and abs(abs(p.Shape.normalAt(0, 0).y) - 1.0) < 1e-9


def test_plane_by_two_skew_lines_unless_forbidden(doc):
    p = make_plane_object(doc)
    p.SubType = "Par deux droites"
    p.Line1 = (_edge_obj(doc, "A", (0, 0, 0), (10, 0, 0)), ["Edge1"])
    p.Line2 = (_edge_obj(doc, "B", (0, 0, 5), (0, 10, 5)), ["Edge1"])
    doc.recompute()                                                      # skew: through the first, parallel to the second
    assert p.OperationSuccess and abs(abs(p.Shape.normalAt(0, 0).z) - 1.0) < 1e-9 and abs(p.Shape.BoundBox.ZMin) < 1e-9
    p.ForbidNonCoplanar = True
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_INVALID" in _codes(p)


def test_plane_by_a_planar_curve_and_normal_to_a_curve(doc):
    circle = doc.addObject("Part::Feature", "C")
    circle.Shape = Part.makeCircle(5.0, V(1, 2, 3), V(0, 1, 0))
    p = make_plane_object(doc)
    p.SubType, p.Line1 = "Par une courbe plane", (circle, ["Edge1"])
    doc.recompute()
    assert p.OperationSuccess and abs(abs(p.Shape.normalAt(0, 0).y) - 1.0) < 1e-9 and abs(p.Shape.BoundBox.YMin - 2.0) < 1e-9
    bent = doc.addObject("Part::Feature", "Bent")
    bent.Shape = Part.makeHelix(2.0, 6.0, 3.0)
    p.Line1 = (bent, ["Edge1"])
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_INVALID" in _codes(p)
    line = _edge_obj(doc, "L", (0, 0, 0), (10, 0, 0))
    n = make_plane_object(doc, "N")
    n.SubType, n.Line1 = "Normale à une courbe", (line, ["Edge1"])
    doc.recompute()                                                      # default point: the middle of the curve
    assert n.OperationSuccess and abs(n.Shape.BoundBox.XMin - 5.0) < 1e-9 and abs(n.Shape.BoundBox.XMax - 5.0) < 1e-9
    pt = doc.addObject("Part::Feature", "Pt")
    pt.Shape = Part.Vertex(V(2, 0, 0))
    n.RefPoint = (pt, ["Vertex1"])
    doc.recompute()
    assert abs(n.Shape.BoundBox.XMin - 2.0) < 1e-9


def test_plane_tangent_to_a_surface(doc):
    cyl = doc.addObject("Part::Feature", "Cyl")
    cyl.Shape = [f for f in Part.makeCylinder(5, 10).Faces if type(f.Surface).__name__ == "Cylinder"][0]
    pt = doc.addObject("Part::Feature", "Pt")
    pt.Shape = Part.Vertex(V(0, 5, 4))
    p = make_plane_object(doc)
    p.SubType, p.RefSurface, p.RefPoint = "Tangent à une surface", (cyl, ["Face1"]), (pt, ["Vertex1"])
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    assert abs(abs(p.Shape.normalAt(0, 0).y) - 1.0) < 1e-6 and abs(p.Shape.BoundBox.YMin - 5.0) < 1e-6


def test_plane_from_two_lines_requires_links(doc):
    p = make_plane_object(doc)
    p.SubType = "Par deux droites"
    doc.recompute()
    d = load_diagnostics(p).items[0]
    assert d.code == "AS_INPUT_MISSING" and d.data == {"field": "Line1", "subtype": "Par deux droites"}
    p.Line1 = (_edge_obj(doc, "X", (0, 0, 0), (10, 0, 0)), ["Edge1"])
    p.Line2 = (_edge_obj(doc, "Y", (0, 0, 0), (0, 10, 0)), ["Edge1"])
    doc.recompute()
    assert p.OperationSuccess and abs(abs(p.Shape.normalAt(0, 0).z) - 1.0) < 1e-9


def test_plane_offset_from_a_planar_face_and_rejection_of_curved_face(doc):
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = Part.makePlane(10, 10)
    p = make_plane_object(doc)
    p.SubType = "Décalé"
    p.RefPlane = (base, ["Face1"])
    p.Distance = 3.0
    doc.recompute()
    assert p.OperationSuccess and abs(p.Shape.BoundBox.ZMin - 3.0) < 1e-9
    p.Reverse = True                                                      # « Inverser la Direction »
    doc.recompute()
    assert abs(p.Shape.BoundBox.ZMin + 3.0) < 1e-9
    p.Reverse = False
    cyl = doc.addObject("Part::Feature", "Cyl")
    cyl.Shape = Part.makeCylinder(5, 10)
    p.RefPlane = (cyl, ["Face1"])
    doc.recompute()
    d = load_diagnostics(p).items[0]
    assert d.code == "AS_INPUT_INVALID" and d.data == {"field": "RefPlane"}


def test_plane_mean_reports_its_rms_as_info(doc):
    p = make_plane_object(doc)
    p.SubType = "Moyen"
    p.Points = [V(0, 0, 0), V(10, 0, 0.01), V(0, 10, -0.01), V(10, 10, 0.0), V(5, 5, 0.0)]
    doc.recompute()
    assert p.OperationSuccess
    infos = [d for d in load_diagnostics(p).items if d.severity.value == "info"]
    assert [d.code for d in infos] == ["AS_PLANE_MEAN_RMS"] and infos[0].data["rms"] < 0.02


# -------------------------------------------------------------------------- lines
def test_line_point_point_has_the_distance_as_length(doc):
    ln = make_line_object(doc)
    ln.Point1, ln.Point2 = V(0, 0, 0), V(3, 4, 0)
    doc.recompute()
    assert ln.OperationSuccess and abs(ln.Shape.Length - 5.0) < 1e-9 and _codes(ln) == []


def test_line_point_point_coincident_is_rejected(doc):
    ln = make_line_object(doc)
    ln.Point1, ln.Point2 = V(1, 1, 1), V(1, 1, 1.0004)
    doc.recompute()
    assert ln.OperationSuccess is False and _codes(ln) == ["AS_INPUT_INVALID"]


def test_line_point_direction_uses_extents(doc):
    ln = make_line_object(doc)
    ln.SubType = "Point-Direction"
    ln.Point1, ln.Direction = V(0, 0, 0), V(0, 0, 3)
    ln.Length1, ln.Length2 = 10.0, 5.0
    doc.recompute()
    assert ln.OperationSuccess and abs(ln.Shape.Length - 15.0) < 1e-9
    assert abs(ln.Shape.BoundBox.ZMin + 5.0) < 1e-9 and abs(ln.Shape.BoundBox.ZMax - 10.0) < 1e-9


def test_line_zero_extent_is_rejected(doc):
    ln = make_line_object(doc)
    ln.SubType = "Point-Direction"
    ln.Direction = V(1, 0, 0)
    ln.Length1 = ln.Length2 = 0.0
    doc.recompute()
    assert _codes(ln) == ["AS_INPUT_INVALID"] and load_diagnostics(ln).items[0].data == {"field": "Length1"}


def test_line_angle_to_a_reference_edge(doc):
    ln = make_line_object(doc)
    ln.SubType = "Angle/Normale à une courbe"
    ln.Line1 = (_edge_obj(doc, "Ref", (0, 0, 0), (10, 0, 0)), ["Edge1"])
    ln.Angle = 90.0
    ln.Length1, ln.Length2 = 4.0, 0.0
    doc.recompute()
    assert ln.OperationSuccess
    bb = ln.Shape.BoundBox                                                  # from the start of the curve (default point)
    assert abs(bb.YMin) < 1e-9 and abs(bb.YMax - 4.0) < 1e-9 and abs(bb.XMax) < 1e-9
    pt = doc.addObject("Part::Feature", "Pt")
    pt.Shape = Part.Vertex(V(6, 0, 0))
    ln.RefPoint, ln.Angle = (pt, ["Vertex1"]), 45.0                          # through the chosen point of the curve
    doc.recompute()
    d = ln.Shape.tangentAt(ln.Shape.FirstParameter)
    assert abs(ln.Shape.BoundBox.XMin - 6.0) < 1e-9 or abs(ln.Shape.BoundBox.XMax - 6.0) < 1e-9
    assert abs(abs(d.x) - abs(d.y)) < 1e-9


def test_line_bisector_solution_index(doc):
    ln = make_line_object(doc)
    ln.SubType = "Bissectrice"
    ln.Line1 = (_edge_obj(doc, "A", (0, 0, 0), (10, 0, 0)), ["Edge1"])
    ln.Line2 = (_edge_obj(doc, "B", (0, 0, 0), (0, 10, 0)), ["Edge1"])
    ln.Solution, ln.Length1 = 0, 10.0
    doc.recompute()
    t0 = ln.Shape.tangentAt(ln.Shape.FirstParameter)
    assert abs(abs(t0.x) - abs(t0.y)) < 1e-9 and abs(t0.x * t0.y - 0.5) < 1e-9       # along (1,1)
    ln.Solution = 1
    doc.recompute()
    t1 = ln.Shape.tangentAt(ln.Shape.FirstParameter)
    assert abs(t1.x * t1.y + 0.5) < 1e-9                                               # along (1,-1)


def test_line_normal_to_plane(doc):
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = Part.makePlane(10, 10)
    ln = make_line_object(doc)
    ln.SubType = "Normale à une surface"
    pt = doc.addObject("Part::Feature", "Pt")
    pt.Shape = Part.Vertex(V(3, 4, 0))
    ln.RefSurface, ln.RefPoint = (base, ["Face1"]), (pt, ["Vertex1"])
    ln.Length1 = 6.0
    doc.recompute()
    assert ln.OperationSuccess and abs(abs(ln.Shape.tangentAt(0).z) - 1.0) < 1e-9
    assert abs(ln.Shape.BoundBox.XMin - 3.0) < 1e-9 and abs(ln.Shape.BoundBox.ZMax - 6.0) < 1e-9


def test_line_normal_to_a_curved_surface_defaults_to_the_middle(doc):
    cyl = doc.addObject("Part::Feature", "Cyl")
    cyl.Shape = [f for f in Part.makeCylinder(5, 10).Faces if type(f.Surface).__name__ == "Cylinder"][0]
    ln = make_line_object(doc)
    ln.SubType, ln.RefSurface, ln.Length1 = "Normale à une surface", (cyl, ["Face1"]), 3.0
    doc.recompute()
    assert ln.OperationSuccess, [d.message_fr for d in load_diagnostics(ln).items]
    d = ln.Shape.tangentAt(ln.Shape.FirstParameter)
    assert abs(d.z) < 1e-9 and abs(ln.Shape.BoundBox.ZMin - 5.0) < 1e-6            # radial, at mid height


def _line_obj(doc, sub="Point-Direction", **kw):
    ln = make_line_object(doc)
    ln.SubType = sub
    for k, v in kw.items():
        setattr(ln, k, v)
    doc.recompute()
    return ln


def test_line_extension_types_symmetric_and_reverse(doc):
    ln = _line_obj(doc, Point1=V(0, 0, 0), Direction=V(1, 0, 0), Length1=10.0, Length2=0.0)
    assert abs(ln.Shape.BoundBox.XMin) < 1e-9 and abs(ln.Shape.BoundBox.XMax - 10.0) < 1e-9
    ln.Symmetric = True
    doc.recompute()
    assert abs(ln.Shape.BoundBox.XMin + 10.0) < 1e-9 and abs(ln.Shape.BoundBox.XMax - 10.0) < 1e-9
    ln.Symmetric, ln.Reverse, ln.Length2 = False, True, 2.0
    doc.recompute()                                                         # walked the other way round: end on -X, start on +X
    assert abs(ln.Shape.BoundBox.XMin + 10.0) < 1e-9 and abs(ln.Shape.BoundBox.XMax - 2.0) < 1e-9
    ln.Reverse, ln.LengthType = False, "Infinie"
    doc.recompute()
    assert ln.Shape.Length > 1e4
    ln.LengthType = "Point Fin Infini"
    doc.recompute()
    assert ln.Shape.BoundBox.XMax > 1e3 and abs(ln.Shape.BoundBox.XMin + 2.0) < 1e-9
    ln.LengthType = "Point Début Infini"
    doc.recompute()
    assert ln.Shape.BoundBox.XMin < -1e3 and abs(ln.Shape.BoundBox.XMax - 10.0) < 1e-9


def test_point_point_extends_before_and_after_the_points(doc):
    ln = _line_obj(doc, "Point-Point", Point1=V(0, 0, 0), Point2=V(10, 0, 0), Length1=3.0, Length2=2.0)
    assert abs(ln.Shape.BoundBox.XMin + 2.0) < 1e-9 and abs(ln.Shape.BoundBox.XMax - 13.0) < 1e-9


def test_line_extends_until_a_point_a_surface_or_a_curve(doc):
    wall = doc.addObject("Part::Feature", "Wall")
    wall.Shape = Part.makePlane(20, 20, V(7, -5, -5), V(1, 0, 0))
    pt = doc.addObject("Part::Feature", "Pt")
    pt.Shape = Part.Vertex(V(-4, 0, 0))
    cut = _edge_obj(doc, "Cut", (12, -3, 0), (12, 3, 0))
    ln = _line_obj(doc, Point1=V(0, 0, 0), Direction=V(1, 0, 0), Length1=1.0, EndUntil=(wall, ["Face1"]), StartUntil=(pt, ["Vertex1"]))
    assert ln.OperationSuccess, [d.message_fr for d in load_diagnostics(ln).items]
    assert abs(ln.Shape.BoundBox.XMax - 7.0) < 1e-6 and abs(ln.Shape.BoundBox.XMin + 4.0) < 1e-6
    ln.EndUntil = (cut, ["Edge1"])
    doc.recompute()
    assert ln.OperationSuccess and abs(ln.Shape.BoundBox.XMax - 12.0) < 1e-6
    miss = _line_obj(doc, Point1=V(0, 0, 0), Direction=V(1, 0, 0), EndUntil=(wall, ["Face1"]))
    miss.Direction = V(0, 1, 0)
    doc.recompute()
    assert not miss.OperationSuccess and "AS_INPUT_INVALID" in _codes(miss)


def test_line_tangent_from_a_point_to_a_circle(doc):
    circle = doc.addObject("Part::Feature", "C")
    circle.Shape = Part.makeCircle(5.0)
    pt = doc.addObject("Part::Feature", "P")
    pt.Shape = Part.Vertex(V(13, 0, 0))
    ln = _line_obj(doc, "Tangente", Line1=(circle, ["Edge1"]), Line2=(pt, ["Vertex1"]))
    assert ln.OperationSuccess, [d.message_fr for d in load_diagnostics(ln).items]
    a, b = ln.Shape.Vertexes[0].Point, ln.Shape.Vertexes[1].Point
    start, end = (a, b) if abs(a.x - 13) < 1e-6 else (b, a)
    assert abs(end.Length - 5.0) < 1e-6 and abs((end - start).dot(end)) < 1e-6          # tangent: perpendicular to the radius
    first = end.y
    ln.Solution = 1                                                                      # next solution: the other tangent
    doc.recompute()
    other = [v.Point for v in ln.Shape.Vertexes if abs(v.Point.x - 13) > 1e-6][0]
    assert abs(other.y + first) < 1e-6
    ln.Solution = 2                                                                      # wraps around
    doc.recompute()
    assert abs([v.Point for v in ln.Shape.Vertexes if abs(v.Point.x - 13) > 1e-6][0].y - first) < 1e-6


def test_line_bitangent_to_two_circles(doc):
    c1, c2 = doc.addObject("Part::Feature", "C1"), doc.addObject("Part::Feature", "C2")
    c1.Shape, c2.Shape = Part.makeCircle(2.0), Part.makeCircle(2.0, V(10, 0, 0))
    ln = _line_obj(doc, "Tangente", TangentMode="Bi-Tangente", Line1=(c1, ["Edge1"]), Line2=(c2, ["Edge1"]))
    assert ln.OperationSuccess, [d.message_fr for d in load_diagnostics(ln).items]
    assert ln.Shape.Length > 9.0                                                          # an outer (10) or an inner (9.17) tangent
    seen = set()
    for k in range(8):
        ln.Solution = k
        doc.recompute()
        seen.add((round(ln.Shape.Vertexes[0].Point.x, 4), round(ln.Shape.Vertexes[0].Point.y, 4),
                  round(ln.Shape.Vertexes[1].Point.x, 4), round(ln.Shape.Vertexes[1].Point.y, 4)))
    assert len(seen) == 4                                                                 # 2 outer + 2 inner common tangents
    far = doc.addObject("Part::Feature", "Far")
    far.Shape = Part.makeCircle(1.0, V(0, 0, 5))                                          # not coplanar
    bad = _line_obj(doc, "Tangente", TangentMode="Bi-Tangente", Line1=(c1, ["Edge1"]), Line2=(far, ["Edge1"]))
    assert not bad.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad)


def test_line_bisector_through_a_chosen_point_and_support_warning(doc):
    pt = doc.addObject("Part::Feature", "P")
    pt.Shape = Part.Vertex(V(5, 0, 0))
    ln = _line_obj(doc, "Bissectrice", Line1=(_edge_obj(doc, "A", (0, 0, 0), (10, 0, 0)), ["Edge1"]),
                   Line2=(_edge_obj(doc, "B", (0, 0, 0), (0, 10, 0)), ["Edge1"]), BisectorPoint=(pt, ["Vertex1"]), Length1=4.0)
    assert ln.OperationSuccess and abs(ln.Shape.BoundBox.XMin - 5.0) < 1e-9
    floor = doc.addObject("Part::Feature", "F")
    floor.Shape = Part.makePlane(10, 10)
    ln.Support = (floor, ["Face1"])
    doc.recompute()
    assert ln.OperationSuccess and "AS_LINE_SUPPORT_IGNORED" in _codes(ln)


# ------------------------------------------------------------------------ circles
def test_circle_center_radius_full(doc):
    c = make_circle_object(doc)
    c.Center, c.Radius = V(1, 2, 3), 5.0
    doc.recompute()
    assert c.OperationSuccess and abs(c.Shape.Length - 2 * math.pi * 5.0) < 1e-9
    assert c.Shape.BoundBox.Center.distanceToPoint(V(1, 2, 3)) < 1e-9 and _codes(c) == []


def test_circle_arc_between_angles(doc):
    c = make_circle_object(doc)
    c.Center, c.Radius = V(0, 0, 0), 4.0
    c.LimitMode, c.StartAngle, c.EndAngle = "Arc", 0.0, 90.0
    doc.recompute()
    assert c.OperationSuccess and abs(c.Shape.Length - 2 * math.pi * 4.0 / 4) < 1e-9
    bb = c.Shape.BoundBox
    assert abs(bb.XMax - 4.0) < 1e-6 and abs(bb.YMax - 4.0) < 1e-6 and bb.XMin > -1e-6


def test_circle_arc_wrapping_through_360(doc):
    c = make_circle_object(doc)
    c.Radius = 2.0
    c.LimitMode, c.StartAngle, c.EndAngle = "Arc", 270.0, 90.0                 # 180 deg through angle 0
    doc.recompute()
    assert c.OperationSuccess and abs(c.Shape.Length - math.pi * 2.0) < 1e-9


def test_circle_three_points(doc):
    c = make_circle_object(doc)
    c.SubType = "3 Points"
    c.Point1, c.Point2, c.Point3 = V(2, 0, 0), V(0, 2, 0), V(-2, 0, 0)
    doc.recompute()
    assert c.OperationSuccess and abs(c.Shape.Length - 2 * math.pi * 2.0) < 1e-9


def test_circle_two_points_radius_sides(doc):
    c = make_circle_object(doc)
    c.SubType = "2 Points - Rayon"
    c.Point1, c.Point2, c.Radius = V(-3, 0, 0), V(3, 0, 0), 5.0
    c.Side = 1
    doc.recompute()
    up = c.Shape.BoundBox.Center.y
    c.Side = -1
    doc.recompute()
    assert c.OperationSuccess and abs(up + c.Shape.BoundBox.Center.y) < 1e-9 and abs(up) > 1.0


def test_circle_radius_too_small_for_two_points(doc):
    c = make_circle_object(doc)
    c.SubType = "2 Points - Rayon"
    c.Point1, c.Point2, c.Radius = V(-3, 0, 0), V(3, 0, 0), 2.0
    doc.recompute()
    assert _codes(c) == ["AS_INPUT_INVALID"] and load_diagnostics(c).items[0].data["minimum"] == pytest.approx(3.0)


def test_circle_bitangent_has_four_solutions_and_index_is_checked(doc):
    c = make_circle_object(doc)
    c.SubType = "Bitangent - Rayon"
    c.Line1 = (_edge_obj(doc, "X", (0, 0, 0), (10, 0, 0)), ["Edge1"])
    c.Line2 = (_edge_obj(doc, "Y", (0, 0, 0), (0, 10, 0)), ["Edge1"])
    c.Radius = 2.0
    centers = set()
    for k in range(4):
        c.Solution = k
        doc.recompute()
        assert c.OperationSuccess
        centers.add((round(c.Shape.BoundBox.Center.x), round(c.Shape.BoundBox.Center.y)))
    assert centers == {(2, 2), (2, -2), (-2, 2), (-2, -2)}
    c.Solution = 4
    doc.recompute()
    d = load_diagnostics(c).items[0]
    assert d.code == "AS_INPUT_INVALID" and d.data == {"field": "Solution", "count": 4}


def test_circle_tritangent_incircle(doc):
    c = make_circle_object(doc)
    c.SubType = "Tritangent"
    c.Line1 = (_edge_obj(doc, "X", (0, 0, 0), (3, 0, 0)), ["Edge1"])
    c.Line2 = (_edge_obj(doc, "Y", (0, 0, 0), (0, 4, 0)), ["Edge1"])
    c.Line3 = (_edge_obj(doc, "H", (3, 0, 0), (0, 4, 0)), ["Edge1"])
    c.Solution = 0                                          # incircle first
    doc.recompute()
    assert c.OperationSuccess and abs(c.Shape.Length - 2 * math.pi * 1.0) < 1e-9
    assert c.Shape.BoundBox.Center.distanceToPoint(V(1, 1, 0)) < 1e-9


def test_circle_center_axis(doc):
    c = make_circle_object(doc)
    c.SubType = "Center - Axe"
    c.Line1 = (_edge_obj(doc, "Axis", (0, 0, 0), (0, 0, 10)), ["Edge1"])
    c.Point1, c.Radius = V(3, 4, 6), 5.0
    doc.recompute()                                                       # the point is projected on the axis: it gives the height
    assert c.OperationSuccess and abs(c.Shape.Length - 2 * math.pi * 5.0) < 1e-9
    assert abs(c.Shape.BoundBox.ZMin - 6.0) < 1e-9 and c.Shape.BoundBox.Center.distanceToPoint(V(0, 0, 6)) < 1e-9
    c.ProjectPoint = False                                                # not projected: the point itself is the centre
    doc.recompute()
    assert c.Shape.BoundBox.Center.distanceToPoint(V(3, 4, 6)) < 1e-9


def _pt(doc, name, xyz):
    o = doc.addObject("Part::Feature", name)
    o.Shape = Part.Vertex(V(*xyz))
    return o


def test_circle_limit_modes_between_points_and_complement(doc):
    c = make_circle_object(doc)
    c.SubType = "3 Points"
    c.Point1, c.Point2, c.Point3 = V(2, 0, 0), V(0, 2, 0), V(-2, 0, 0)
    c.LimitMode = "Entre points"                                          # the arc from the first to the last point through the second
    doc.recompute()
    assert c.OperationSuccess and abs(c.Shape.Length - math.pi * 2.0) < 1e-9 and c.Shape.BoundBox.YMax > 1.99
    c.Point2 = V(0, -2, 0)                                                # through the lower point : the other half
    doc.recompute()
    assert c.Shape.BoundBox.YMin < -1.99 and c.Shape.BoundBox.YMax < 1e-6
    c.LimitMode = "Complémentaire"
    doc.recompute()
    assert c.Shape.BoundBox.YMax > 1.99 and c.Shape.BoundBox.YMin > -1e-6
    c.LimitMode = "Complet"
    doc.recompute()
    assert abs(c.Shape.Length - 2 * math.pi * 2.0) < 1e-9
    two = make_circle_object(doc, "Two")
    two.SubType = "2 Points - Rayon"
    two.Point1, two.Point2, two.Radius, two.LimitMode = V(-3, 0, 0), V(3, 0, 0), 5.0, "Entre points"
    doc.recompute()                                                       # the short arc (centre below : the arc bulges upwards)
    assert two.OperationSuccess and two.Shape.Length < math.pi * 5.0


def test_circle_next_solution_flips_the_two_points_radius_side(doc):
    c = make_circle_object(doc)
    c.SubType = "2 Points - Rayon"
    c.Point1, c.Point2, c.Radius = V(-3, 0, 0), V(3, 0, 0), 5.0
    doc.recompute()
    first = c.Shape.BoundBox.Center.y
    c.Solution = 1
    doc.recompute()
    assert abs(c.Shape.BoundBox.Center.y + first) < 1e-9 and abs(first) > 1.0


def test_circle_support_axis_and_on_support(doc):
    floor = doc.addObject("Part::Feature", "Floor")
    floor.Shape = Part.makePlane(20, 20, V(-5, -5, 5))
    c = make_circle_object(doc)
    c.Center, c.Radius, c.Support = V(1, 2, 9), 3.0, (floor, ["Face1"])
    doc.recompute()                                                       # axis from the support plane, centre kept
    assert c.OperationSuccess and abs(c.Shape.BoundBox.Center.z - 9.0) < 1e-9
    c.OnSupport = True                                                    # centre projected on the support
    doc.recompute()
    assert abs(c.Shape.BoundBox.Center.z - 5.0) < 1e-9
    d = make_circle_object(doc, "D")
    d.Center, d.Radius, d.Normal, d.AxisManual = V(0, 0, 0), 2.0, V(1, 0, 0), True
    doc.recompute()
    assert d.OperationSuccess and d.Shape.BoundBox.XLength < 1e-9 and abs(d.Shape.BoundBox.YLength - 4.0) < 1e-9


def test_circle_bitangent_through_a_point(doc):
    c = make_circle_object(doc)
    c.SubType = "Bitangent - Point"
    c.Line1 = (_edge_obj(doc, "X", (0, 0, 0), (10, 0, 0)), ["Edge1"])
    c.Line2 = (_edge_obj(doc, "Y", (0, 0, 0), (0, 10, 0)), ["Edge1"])
    c.Point1 = V(2, 1, 0)
    radii = set()
    for k in range(2):
        c.Solution = k
        doc.recompute()
        assert c.OperationSuccess, [d.message_fr for d in load_diagnostics(c).items]
        centre = c.Shape.BoundBox.Center
        r = c.Shape.Length / (2 * math.pi)
        assert abs(centre.x - r) < 1e-4 and abs(centre.y - r) < 1e-4                    # tangent to both axes
        assert abs((centre - V(2, 1, 0)).Length - r) < 1e-4                              # through the point
        radii.add(round(r, 3))
    assert radii == {1.0, 5.0}
    c.Trim1 = True
    doc.recompute()
    assert c.OperationSuccess and "AS_OPTION_NOT_APPLIED" in _codes(c)


def test_circle_centre_tangent_to_a_curve(doc):
    ring = doc.addObject("Part::Feature", "Ring")
    ring.Shape = Part.makeCircle(5.0, V(8, 0, 0))
    centre = _pt(doc, "Centre", (0, 0, 0))
    c = make_circle_object(doc)
    c.SubType = "Centre - Tangente"
    c.CenterElement, c.Line1 = (centre, ["Vertex1"]), (ring, ["Edge1"])
    doc.recompute()
    assert c.OperationSuccess, [d.message_fr for d in load_diagnostics(c).items]
    assert abs(c.Shape.Length / (2 * math.pi) - 3.0) < 1e-6                              # nearest point of the ring
    c.Solution = 1
    doc.recompute()
    assert abs(c.Shape.Length / (2 * math.pi) - 13.0) < 1e-6                             # then the farthest one
    c.Solution = 2
    doc.recompute()                                                                      # « Solution suivante » wraps around
    assert c.OperationSuccess and abs(c.Shape.Length / (2 * math.pi) - 3.0) < 1e-6


def test_missing_link_for_a_subtype_is_reported_before_computing(doc):
    c = make_circle_object(doc)
    c.SubType = "Tritangent"
    doc.recompute()
    d = load_diagnostics(c).items[0]
    assert d.code == "AS_INPUT_MISSING" and d.data == {"field": "Line1", "subtype": "Tritangent"}
