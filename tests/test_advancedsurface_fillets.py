# -*- coding: utf-8 -*-
"""Filets P4 : ruban face-face (bille roulante) et filet d'arêtes."""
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

import RibbonFillet as RF  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASFillet_%s" % uuid.uuid4().hex[:8])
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


def _poly_face(points):
    return Part.Face(Part.makePolygon([V(*p) for p in points] + [V(*points[0])]))


def _wedge(doc):
    """Floor z = 0 (normal +z) and wall x = 0 (normal +x), 20 x 20 each, meeting along the y axis."""
    floor = _feat(doc, "Floor", _poly_face([(0, 0, 0), (20, 0, 0), (20, 20, 0), (0, 20, 0)]))
    wall = _feat(doc, "Wall", _poly_face([(0, 0, 0), (0, 20, 0), (0, 20, 20), (0, 0, 20)]))
    return floor, wall


def _fillet(doc, floor, wall, **kw):
    f = RF.make_face_fillet_object(doc)
    f.Face1, f.Face2 = (floor, ["Face1"]), (wall, ["Face1"])
    for k, v in kw.items():
        setattr(f, k, v)
    doc.recompute()
    return f


def test_ribbon_in_a_right_angle_is_a_quarter_cylinder(doc):
    floor, wall = _wedge(doc)
    f = _fillet(doc, floor, wall, Radius=3.0)
    assert f.OperationSuccess, [d.message_fr for d in load_diagnostics(f).items]
    face = f.Shape.Faces[0]
    assert "AS_RIBBON_BUILT" in _codes(f)
    # quarter cylinder of radius 3 along the common edge (length ~20)
    assert abs(face.Area - (math.pi / 2.0) * 3.0 * 20.0) / (math.pi / 2.0 * 3.0 * 20.0) < 0.02
    # every point of the ribbon sits on the cylinder axis (x = 3, z = 3) at distance 3
    u0, u1, v0, v1 = face.ParameterRange
    for a in (0.1, 0.5, 0.9):
        for b in (0.1, 0.5, 0.9):
            p = face.valueAt(u0 + (u1 - u0) * a, v0 + (v1 - v0) * b)
            assert abs(math.hypot(p.x - 3.0, p.z - 3.0) - 3.0) < 1e-4


def test_ribbon_is_tangent_to_both_supports(doc):
    floor, wall = _wedge(doc)
    f = _fillet(doc, floor, wall, Radius=3.0)
    face = f.Shape.Faces[0]
    # contact lines: on the floor at x = 3, on the wall at z = 3
    contacts = [v.Point for e in face.Edges for v in e.Vertexes]
    assert any(abs(p.z) < 1e-4 and abs(p.x - 3.0) < 1e-4 for p in contacts)
    assert any(abs(p.x) < 1e-4 and abs(p.z - 3.0) < 1e-4 for p in contacts)


def test_flipping_a_side_with_no_contact_is_a_typed_error(doc):
    floor, wall = _wedge(doc)
    f = _fillet(doc, floor, wall, Radius=3.0, Flip1=True)
    assert not f.OperationSuccess and "AS_RIBBON_NO_SOLUTION" in _codes(f)


def test_bad_radius_and_missing_face(doc):
    floor, wall = _wedge(doc)
    bad = _fillet(doc, floor, wall, Radius=0.0)
    assert not bad.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad)
    f = RF.make_face_fillet_object(doc, "Empty")
    doc.recompute()
    assert not f.OperationSuccess and "AS_INPUT_MISSING" in _codes(f)


def test_ribbon_between_a_plane_and_a_cylinder(doc):
    # floor and a vertical cylinder standing on it (radius 8): the ball rolls round the foot of the cylinder
    floor = _feat(doc, "Floor", Part.Face(Part.makePlane(40, 40, V(-20, -20, 0), V(0, 0, 1))))
    cyl = _feat(doc, "Cyl", Part.makeCylinder(8.0, 20.0, V(0, 0, 0), V(0, 0, 1)).Faces[0])
    f = RF.make_face_fillet_object(doc)
    f.Face1, f.Face2, f.Radius = (floor, ["Face1"]), (cyl, ["Face1"]), 2.0
    # the cylinder normal points outwards: the ball sits outside, above the floor
    doc.recompute()
    assert f.OperationSuccess, [d.message_fr for d in load_diagnostics(f).items]
    face = f.Shape.Faces[0]
    # torus-like foot: points at distance 8 + 2 - 2cos.. from the axis; check the contact on the floor at radius 10
    r_floor = [math.hypot(v.Point.x, v.Point.y) for e in face.Edges for v in e.Vertexes if abs(v.Point.z) < 1e-4]
    assert r_floor and all(abs(r - 10.0) < 1e-3 for r in r_floor)
    # (8 + 2) around the foot: the ribbon area is that of a quarter torus, 2*pi*(8+2*(1-2/pi)) * (pi/2*2)
    expected = (math.pi / 2.0) * 2.0 * 2.0 * math.pi * (8.0 + 2.0 - 2.0 * 2.0 / math.pi)
    assert abs(face.Area - expected) / expected < 0.03


# ------------------------------------------------------------------------- edge fillet
def test_edge_fillet_constant_radius_removes_the_expected_volume(doc):
    box = _feat(doc, "Box", Part.makeBox(10, 10, 10))
    edge = [i + 1 for i, e in enumerate(box.Shape.Edges) if abs(e.Length - 10.0) < 1e-9
            and abs(e.CenterOfMass.x - 0) < 1e-9 and abs(e.CenterOfMass.y - 0) < 1e-9][0]
    fl = RF.make_edge_fillet_object(doc)
    fl.Line1, fl.Radius = (box, ["Edge%d" % edge]), 2.0
    doc.recompute()
    assert fl.OperationSuccess and fl.Shape.isValid()
    assert abs((1000.0 - fl.Shape.Volume) - (4.0 - math.pi) * 10.0) < 1e-6


def test_edge_fillet_variable_radius(doc):
    box = _feat(doc, "Box", Part.makeBox(10, 10, 10))
    edge = [i + 1 for i, e in enumerate(box.Shape.Edges) if abs(e.Length - 10.0) < 1e-9
            and abs(e.CenterOfMass.x - 0) < 1e-9 and abs(e.CenterOfMass.y - 0) < 1e-9][0]
    fl = RF.make_edge_fillet_object(doc)
    fl.Line1, fl.Radius, fl.EndRadius = (box, ["Edge%d" % edge]), 1.0, 3.0
    doc.recompute()
    assert fl.OperationSuccess
    constant1 = (4.0 - math.pi) * 1.0 * 10.0 / 4.0
    constant3 = (4.0 - math.pi) * 9.0 * 10.0 / 4.0
    removed = 1000.0 - fl.Shape.Volume
    assert constant1 < removed < constant3


def test_edge_fillet_radius_too_large_is_typed(doc):
    box = _feat(doc, "Box", Part.makeBox(10, 10, 10))
    fl = RF.make_edge_fillet_object(doc)
    fl.Line1, fl.Radius = (box, []), 8.0
    doc.recompute()
    assert not fl.OperationSuccess and "AS_RESULT_INVALID" in _codes(fl)


def test_edge_fillet_needs_a_solid(doc):
    face = _feat(doc, "F", Part.makePlane(5, 5))
    fl = RF.make_edge_fillet_object(doc)
    fl.Line1 = (face, [])
    doc.recompute()
    assert not fl.OperationSuccess and "AS_INPUT_INVALID" in _codes(fl)


def test_shape_fillet_by_chord_gives_the_matching_radius(doc):
    floor, wall = _wedge(doc)
    f = RF.make_shape_fillet_object(doc)
    f.Face1, f.Face2 = (floor, ["Face1"]), (wall, ["Face1"])
    f.RadiusMode, f.Chord = "Corde", 2.0 * 3.0 * math.sin(math.pi / 4.0)                     # right angle: chord of a radius-3 ball
    f.TrimSupport1 = f.TrimSupport2 = False
    doc.recompute()
    assert f.OperationSuccess, [d.message_fr for d in load_diagnostics(f).items]
    expect = math.pi / 2.0 * 3.0 * 20.0
    assert abs(f.Shape.Faces[0].Area - expect) / expect < 0.02


def test_shape_fillet_trims_and_assembles_the_supports(doc):
    floor, wall = _wedge(doc)
    f = RF.make_shape_fillet_object(doc)
    f.Face1, f.Face2, f.Radius = (floor, ["Face1"]), (wall, ["Face1"]), 3.0
    doc.recompute()
    assert f.OperationSuccess, [d.message_fr for d in load_diagnostics(f).items]
    assert "AS_OPTION_NOT_APPLIED" not in _codes(f)
    shape = f.Shape
    assert len(shape.Faces) == 3 and shape.ShapeType == "Shell"
    expect = 2 * 17.0 * 20.0 + math.pi / 2.0 * 3.0 * 20.0                                       # two trimmed planes + the quarter cylinder
    assert abs(shape.Area - expect) / expect < 0.02
    f.TrimSupport2 = False                                                                      # only the floor is trimmed
    doc.recompute()
    assert f.OperationSuccess and len(f.Shape.Faces) >= 2 and f.Shape.Area < 2 * 400.0


def _box(doc):
    return _feat(doc, "Box", Part.makeBox(10, 10, 10))


def _top_edges(box):
    return [i + 1 for i, e in enumerate(box.Shape.Edges) if abs(e.BoundBox.ZMin - 10) < 1e-9 and abs(e.BoundBox.ZMax - 10) < 1e-9]


def test_chord_fillet_on_a_right_angle_edge(doc):
    box = _box(doc)
    f = RF.make_chord_fillet_object(doc)
    f.Line1, f.Radius, f.SelectionMode = (box, ["Edge%d" % _top_edges(box)[0]]), 2.0 * 2.0 * math.sin(math.pi / 4.0), "Arêtes"
    doc.recompute()
    assert f.OperationSuccess, [d.message_fr for d in load_diagnostics(f).items]
    removed = 1000.0 - f.Shape.Volume
    assert abs(removed - (1.0 - math.pi / 4.0) * 4.0 * 10.0) < 0.05                          # radius-2 fillet along a 10 mm edge


def test_variable_fillet_uses_the_imposed_radii(doc):
    box = _box(doc)
    edge = box.Shape.Edges[_top_edges(box)[0] - 1]
    ends = [edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)]
    corners = [_feat(doc, "V%d" % i, Part.Vertex(p)) for i, p in enumerate(ends)]
    f = RF.make_variable_fillet_object(doc)
    f.Line1, f.SelectionMode = (box, ["Edge%d" % _top_edges(box)[0]]), "Arêtes"
    f.Points, f.Values = [(c, ["Vertex1"]) for c in corners], [1.0, 3.0]
    doc.recompute()
    assert f.OperationSuccess, [d.message_fr for d in load_diagnostics(f).items]
    constant_small = 1000.0 - (1.0 - math.pi / 4.0) * 1.0 * 10.0
    constant_large = 1000.0 - (1.0 - math.pi / 4.0) * 9.0 * 10.0
    assert constant_large < f.Shape.Volume < constant_small
    assert "AS_OPTION_NOT_APPLIED" in _codes(f)                                              # cubic variation is rendered linear


def test_tritangent_fillet_radius_comes_from_the_removed_face(doc):
    left = _feat(doc, "L", _poly_face([(0, 0, 0), (0, 20, 0), (0, 20, 20), (0, 0, 20)]))
    right = _feat(doc, "R", _poly_face([(6, 0, 0), (6, 20, 0), (6, 20, 20), (6, 0, 20)]))
    floor = _feat(doc, "F", _poly_face([(0, 0, 0), (6, 0, 0), (6, 20, 0), (0, 20, 0)]))
    f = RF.make_tritangent_fillet_object(doc)
    f.Face1, f.Face2, f.RemoveFace = (left, ["Face1"]), (right, ["Face1"]), (floor, ["Face1"])
    doc.recompute()
    assert f.OperationSuccess, [d.message_fr for d in load_diagnostics(f).items]
    expect = math.pi * 3.0 * 20.0                                                           # half cylinder of radius 3
    assert abs(f.Shape.Faces[0].Area - expect) / expect < 0.03


def test_shape_fillet_trims_around_a_cylindrical_boss(doc):
    floor = _feat(doc, "Floor", Part.makePlane(60, 60, V(-30, -30, 0)))
    boss = _feat(doc, "Boss", Part.makeCylinder(10, 20))
    f = RF.make_shape_fillet_object(doc)
    f.Face1, f.Face2, f.Radius = (floor, ["Face1"]), (boss, ["Face1"]), 2.0
    doc.recompute()
    assert f.OperationSuccess, [d.message_fr for d in load_diagnostics(f).items]
    assert "AS_OPTION_NOT_APPLIED" not in _codes(f)
    shape = f.Shape
    assert shape.ShapeType == "Shell" and len(shape.Faces) == 3 and shape.isValid()          # floor ring + ribbon + cylinder above it


def test_shape_fillet_trims_a_support_wider_than_the_other(doc):
    """The floor is much wider than the wavy wall: the contact curve stops inside the floor, which is cut round the strip."""
    pts = [V(x, 6 * math.sin(x / 9.0), 0) for x in range(0, 61, 6)]
    curve = Part.BSplineCurve()
    curve.interpolate(pts)
    wall = _feat(doc, "Wall", curve.toShape().extrude(V(0, 0, 30)))
    floor = _feat(doc, "Floor", Part.makePlane(80, 60, V(-10, -30, 10)))
    f = RF.make_shape_fillet_object(doc)
    f.Face1, f.Face2, f.Radius = (floor, ["Face1"]), (wall, ["Face1"]), 3.0
    doc.recompute()
    assert f.OperationSuccess, [d.message_fr for d in load_diagnostics(f).items]
    assert "AS_OPTION_NOT_APPLIED" not in _codes(f)
    assert f.Shape.ShapeType == "Shell" and len(f.Shape.Faces) == 3 and f.Shape.isValid()
