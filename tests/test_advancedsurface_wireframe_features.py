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
    p.Point1, p.Point2, p.Point3 = V(0, 0, 0), V(1, 0, 0), V(2, 0, 0)
    doc.recompute()
    assert p.OperationSuccess is False and _codes(p) == ["AS_INPUT_INVALID"]


def test_plane_equation_and_point_normal(doc):
    p = make_plane_object(doc)
    p.SubType = "Équation"
    p.Equation = [0.0, 0.0, 1.0, -7.0]          # z = 7
    doc.recompute()
    assert p.OperationSuccess and abs(p.Shape.BoundBox.ZMax - 7.0) < 1e-9
    q = make_plane_object(doc, "P2")
    q.SubType = "Point et normale"
    q.Point1, q.Normal = V(0, 0, 2), V(0, 1, 0)
    doc.recompute()
    assert q.OperationSuccess and abs(q.Shape.BoundBox.YMin - 0.0) < 1e-9 and q.Shape.BoundBox.ZLength > 1


def test_plane_from_two_lines_requires_links(doc):
    p = make_plane_object(doc)
    p.SubType = "2 droites"
    doc.recompute()
    d = load_diagnostics(p).items[0]
    assert d.code == "AS_INPUT_MISSING" and d.data == {"field": "Line1", "subtype": "2 droites"}
    p.Line1 = (_edge_obj(doc, "X", (0, 0, 0), (10, 0, 0)), ["Edge1"])
    p.Line2 = (_edge_obj(doc, "Y", (0, 0, 0), (0, 10, 0)), ["Edge1"])
    doc.recompute()
    assert p.OperationSuccess and abs(abs(p.Shape.normalAt(0, 0).z) - 1.0) < 1e-9


def test_plane_offset_from_a_planar_face_and_rejection_of_curved_face(doc):
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = Part.makePlane(10, 10)
    p = make_plane_object(doc)
    p.SubType = "Décalage"
    p.RefPlane = (base, ["Face1"])
    p.Distance = 3.0
    doc.recompute()
    assert p.OperationSuccess and abs(p.Shape.BoundBox.ZMin - 3.0) < 1e-9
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
    ln.SubType = "Angle"
    ln.Line1 = (_edge_obj(doc, "Ref", (0, 0, 0), (10, 0, 0)), ["Edge1"])
    ln.Point1, ln.Angle = V(0, 5, 0), 90.0
    ln.Length1, ln.Length2 = 4.0, 0.0
    doc.recompute()
    assert ln.OperationSuccess
    bb = ln.Shape.BoundBox
    assert abs(bb.YMin - 5.0) < 1e-9 and abs(bb.YMax - 9.0) < 1e-9


def test_line_bisector_solution_index(doc):
    ln = make_line_object(doc)
    ln.SubType = "Bissectrice"
    ln.Line1 = (_edge_obj(doc, "A", (0, 0, 0), (10, 0, 0)), ["Edge1"])
    ln.Line2 = (_edge_obj(doc, "B", (0, 0, 0), (0, 10, 0)), ["Edge1"])
    ln.Solution = 0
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
    ln.SubType = "Normale à un plan"
    ln.RefPlane = (base, ["Face1"])
    ln.Point1 = V(3, 4, 0)
    ln.Length1 = 6.0
    doc.recompute()
    assert ln.OperationSuccess and abs(abs(ln.Shape.tangentAt(0).z) - 1.0) < 1e-9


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
    c.StartAngle, c.EndAngle = 0.0, 90.0
    doc.recompute()
    assert c.OperationSuccess and abs(c.Shape.Length - 2 * math.pi * 4.0 / 4) < 1e-9
    bb = c.Shape.BoundBox
    assert abs(bb.XMax - 4.0) < 1e-6 and abs(bb.YMax - 4.0) < 1e-6 and bb.XMin > -1e-6


def test_circle_arc_wrapping_through_360(doc):
    c = make_circle_object(doc)
    c.Radius = 2.0
    c.StartAngle, c.EndAngle = 270.0, 90.0                 # 180 deg through angle 0
    doc.recompute()
    assert c.OperationSuccess and abs(c.Shape.Length - math.pi * 2.0) < 1e-9


def test_circle_three_points(doc):
    c = make_circle_object(doc)
    c.SubType = "3 points"
    c.Point1, c.Point2, c.Point3 = V(2, 0, 0), V(0, 2, 0), V(-2, 0, 0)
    doc.recompute()
    assert c.OperationSuccess and abs(c.Shape.Length - 2 * math.pi * 2.0) < 1e-9


def test_circle_two_points_radius_sides(doc):
    c = make_circle_object(doc)
    c.SubType = "2 points-Rayon"
    c.Point1, c.Point2, c.Radius = V(-3, 0, 0), V(3, 0, 0), 5.0
    c.Side = 1
    doc.recompute()
    up = c.Shape.BoundBox.Center.y
    c.Side = -1
    doc.recompute()
    assert c.OperationSuccess and abs(up + c.Shape.BoundBox.Center.y) < 1e-9 and abs(up) > 1.0


def test_circle_radius_too_small_for_two_points(doc):
    c = make_circle_object(doc)
    c.SubType = "2 points-Rayon"
    c.Point1, c.Point2, c.Radius = V(-3, 0, 0), V(3, 0, 0), 2.0
    doc.recompute()
    assert _codes(c) == ["AS_INPUT_INVALID"] and load_diagnostics(c).items[0].data["minimum"] == pytest.approx(3.0)


def test_circle_bitangent_has_four_solutions_and_index_is_checked(doc):
    c = make_circle_object(doc)
    c.SubType = "Bitangent-Rayon"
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
    c.SubType = "Centre-Axe"
    c.Line1 = (_edge_obj(doc, "Axis", (0, 0, 0), (0, 0, 10)), ["Edge1"])
    c.Point1 = V(3, 4, 6)
    doc.recompute()
    assert c.OperationSuccess and abs(c.Shape.Length - 2 * math.pi * 5.0) < 1e-9
    assert abs(c.Shape.BoundBox.ZMin - 6.0) < 1e-9


def test_missing_link_for_a_subtype_is_reported_before_computing(doc):
    c = make_circle_object(doc)
    c.SubType = "Tritangent"
    doc.recompute()
    d = load_diagnostics(c).items[0]
    assert d.code == "AS_INPUT_MISSING" and d.data == {"field": "Line1", "subtype": "Tritangent"}
