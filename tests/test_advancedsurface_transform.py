# -*- coding: utf-8 -*-
"""Transformations (Translation, Rotation, Symétrie, Homothétie, Affinité, Axe à axe) sous FreeCAD."""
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

import TransformOps as TO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASTr_%s" % uuid.uuid4().hex[:8])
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


def _make(doc, factory, source, **kw):
    t = factory(doc)
    t.Elements = [(source, [""])]
    for k, v in kw.items():
        setattr(t, k, v)
    doc.recompute()
    return t


def _com(shape):
    return shape.CenterOfMass


def _axes(doc, name, base, axis=V(0, 0, 1), angle=0.0):
    a = doc.addObject("App::Placement", name)
    a.Placement = App.Placement(base, App.Rotation(axis, angle))
    return a


# ------------------------------------------------------------------------- translate
def test_translate_direction_and_distance_leaves_the_original_alone(doc):
    box = _feat(doc, "Box", Part.makeBox(2, 2, 2))
    t = _make(doc, TO.make_translate_object, box, Direction=V(0, 3, 4), Distance=10.0)
    assert t.OperationSuccess, [d.message_fr for d in load_diagnostics(t).items]
    assert (_com(t.Shape) - (_com(box.Shape) + V(0, 6, 8))).Length < 1e-9
    assert _com(box.Shape) == V(1, 1, 1)
    assert "AS_TRANSFORM_DONE" in _codes(t)


def test_translate_with_a_line_or_a_plane_as_direction(doc):
    box = _feat(doc, "Box", Part.makeBox(2, 2, 2))
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(0, 0, 5)))
    t = _make(doc, TO.make_translate_object, box, Distance=7.0)
    t.DirectionRef = (line, ["Edge1"])
    doc.recompute()
    assert (_com(t.Shape) - V(1, 1, 8)).Length < 1e-9
    plane = _feat(doc, "P", Part.makePlane(5, 5, V(0, 0, 0), V(1, 0, 0)))
    u = _make(doc, TO.make_translate_object, box, Distance=3.0)
    u.DirectionRef = (plane, ["Face1"])
    doc.recompute()
    assert abs(abs(_com(u.Shape).x - 1.0) - 3.0) < 1e-9                    # along the plane normal


def test_translate_point_to_point_and_coordinates_in_axes(doc):
    box = _feat(doc, "Box", Part.makeBox(2, 2, 2))
    a, b = _feat(doc, "A", Part.Vertex(V(1, 1, 1))), _feat(doc, "B", Part.Vertex(V(4, 5, 1)))
    t = _make(doc, TO.make_translate_object, box, VectorMode="Point à point")
    t.StartPoint, t.EndPoint = (a, [""]), (b, [""])
    doc.recompute()
    assert (_com(t.Shape) - V(4, 5, 1)).Length < 1e-9
    c = _make(doc, TO.make_translate_object, box, VectorMode="Coordonnées", Coordinates=V(1, 0, 0))
    doc.recompute()
    assert (_com(c.Shape) - V(2, 1, 1)).Length < 1e-9
    ax = _axes(doc, "Ax", V(0, 0, 0), V(0, 0, 1), 90.0)
    c.RefAxes = (ax, [""])
    doc.recompute()
    assert (_com(c.Shape) - V(1, 2, 1)).Length < 1e-9                       # the local X axis points along global Y


def test_translate_instances_and_volume_surface_switch(doc):
    box = _feat(doc, "Box", Part.makeBox(1, 1, 1))
    t = _make(doc, TO.make_translate_object, box, Direction=V(1, 0, 0), Distance=5.0, Instances=3, Result="Volume")
    assert t.OperationSuccess and len(t.Shape.Solids) == 3
    xs = sorted(round(s.CenterOfMass.x, 6) for s in t.Shape.Solids)
    assert xs == [5.5, 10.5, 15.5]
    surf = _make(doc, TO.make_translate_object, box, Direction=V(1, 0, 0), Distance=5.0, Result="Surface")
    assert not surf.Shape.Solids and len(surf.Shape.Faces) == 6


def test_rigid_transformations_keep_analytic_surfaces(doc):
    cyl = _feat(doc, "Cyl", Part.makeCylinder(3, 10))
    t = _make(doc, TO.make_translate_object, cyl, Direction=V(1, 2, 3), Distance=5.0, Result="Volume")
    assert {type(f.Surface).__name__ for f in t.Shape.Faces} == {"Cylinder", "Plane"}


# ------------------------------------------------------------------------- rotate
def test_rotate_about_an_axis_line(doc):
    box = _feat(doc, "Box", Part.makeBox(2, 2, 2))
    axis = _feat(doc, "Axis", Part.makeLine(V(5, 0, 0), V(5, 0, 10)))
    r = _make(doc, TO.make_rotate_object, box, Angle=90.0)
    r.Axis = (axis, ["Edge1"])
    doc.recompute()
    assert r.OperationSuccess, [d.message_fr for d in load_diagnostics(r).items]
    rel = V(1 - 5, 1, 0)
    rot = V(-rel.y, rel.x, 0)
    assert (_com(r.Shape) - (V(5, 0, 1) + rot)).Length < 1e-9


def test_rotate_instances_make_multiples_of_the_angle(doc):
    p = _feat(doc, "P", Part.Vertex(V(1, 0, 0)))
    axis = _feat(doc, "Axis", Part.makeLine(V(0, 0, 0), V(0, 0, 1)))
    r = _make(doc, TO.make_rotate_object, p, Angle=90.0, Instances=3)
    r.Axis = (axis, ["Edge1"])
    doc.recompute()
    pts = sorted((round(v.Point.x, 6), round(v.Point.y, 6)) for v in r.Shape.Vertexes)
    assert pts == [(-1.0, 0.0), (0.0, -1.0), (0.0, 1.0)]


def test_rotate_two_elements_and_three_points(doc):
    p = _feat(doc, "P", Part.Vertex(V(1, 0, 0)))
    axis = _feat(doc, "Axis", Part.makeLine(V(0, 0, 0), V(0, 0, 1)))
    a, b = _feat(doc, "A", Part.Vertex(V(2, 0, 0))), _feat(doc, "B", Part.Vertex(V(0, 3, 0)))
    r = _make(doc, TO.make_rotate_object, p, RotateMode="Axe-Deux éléments")
    r.Axis, r.Element1, r.Element2 = (axis, ["Edge1"]), (a, [""]), (b, [""])
    doc.recompute()
    assert r.OperationSuccess and (r.Shape.Point - V(0, 1, 0)).Length < 1e-9                # 90 degrees from A to B
    p1, p2, p3 = (_feat(doc, n, Part.Vertex(V(*c))) for n, c in (("P1", (1, 0, 0)), ("P2", (0, 0, 0)), ("P3", (0, 1, 0))))
    t = _make(doc, TO.make_rotate_object, p, RotateMode="Trois points")
    t.Point1, t.Point2, t.Point3 = (p1, [""]), (p2, [""]), (p3, [""])
    doc.recompute()
    assert t.OperationSuccess and (t.Shape.Point - V(0, 1, 0)).Length < 1e-9


# ------------------------------------------------------------------------- symmetry
def test_symmetry_about_a_point_a_line_and_a_plane(doc):
    p = _feat(doc, "P", Part.Vertex(V(1, 2, 3)))
    centre = _feat(doc, "C", Part.Vertex(V(0, 0, 0)))
    s = _make(doc, TO.make_symmetry_object, p)
    s.Reference = (centre, [""])
    doc.recompute()
    assert (s.Shape.Point - V(-1, -2, -3)).Length < 1e-9
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(0, 0, 1)))
    s.Reference = (line, ["Edge1"])
    doc.recompute()
    assert (s.Shape.Point - V(-1, -2, 3)).Length < 1e-9
    plane = _feat(doc, "Pl", Part.makePlane(5, 5, V(0, 0, 1), V(0, 0, 1)))
    s.Reference = (plane, ["Face1"])
    doc.recompute()
    assert (s.Shape.Point - V(1, 2, -1)).Length < 1e-9


def test_symmetry_mirrors_a_solid_and_keeps_it_valid(doc):
    box = _feat(doc, "Box", Part.makeBox(2, 3, 4))
    plane = _feat(doc, "Pl", Part.makePlane(9, 9, V(0, 0, 0), V(1, 0, 0)))
    s = _make(doc, TO.make_symmetry_object, box, Result="Volume")
    s.Reference = (plane, ["Face1"])
    doc.recompute()
    assert s.OperationSuccess and s.Shape.isValid() and abs(s.Shape.Volume - 24.0) < 1e-9
    assert (_com(s.Shape) - V(-1, 1.5, 2)).Length < 1e-9


# ------------------------------------------------------------------------- scaling
def test_scaling_about_a_point_and_a_plane_and_instances(doc):
    box = _feat(doc, "Box", Part.makeBox(2, 2, 2))
    c = _feat(doc, "C", Part.Vertex(V(0, 0, 0)))
    s = _make(doc, TO.make_scaling_object, box, Ratio=2.0, Result="Volume")
    s.Reference = (c, [""])
    doc.recompute()
    assert s.OperationSuccess and abs(s.Shape.Volume - 64.0) < 1e-9 and (_com(s.Shape) - V(2, 2, 2)).Length < 1e-9
    plane = _feat(doc, "Pl", Part.makePlane(20, 20, V(-10, -10, -5), V(0, 0, 1)))
    t = _make(doc, TO.make_scaling_object, box, Ratio=2.0, Result="Volume")
    t.Reference = (plane, ["Face1"])
    doc.recompute()
    assert t.OperationSuccess and abs(t.Shape.Volume - 64.0) < 1e-9
    assert abs(_com(t.Shape).z - (-5 + 2 * (1 + 5))) < 1e-9                  # the centre keeps its position relative to the plane point
    u = _make(doc, TO.make_scaling_object, box, Ratio=2.0, Instances=2, Result="Volume")
    u.Reference = (c, [""])
    doc.recompute()
    assert sorted(round(sol.Volume) for sol in u.Shape.Solids) == [64, 512]    # ratios 2 and 4


# ------------------------------------------------------------------------- affinity
def test_affinity_scales_along_the_axes_and_makes_bsplines(doc):
    box = _feat(doc, "Box", Part.makeBox(1, 1, 1))
    a = _make(doc, TO.make_affinity_object, box, RatioX=2.0, RatioY=3.0, RatioZ=1.0, Result="Volume")
    assert a.OperationSuccess and abs(a.Shape.Volume - 6.0) < 1e-9
    bb = a.Shape.BoundBox
    assert abs(bb.XLength - 2.0) < 1e-9 and abs(bb.YLength - 3.0) < 1e-9 and abs(bb.ZLength - 1.0) < 1e-9
    cyl = _feat(doc, "Cyl", Part.makeCylinder(2, 5))
    b = _make(doc, TO.make_affinity_object, cyl, RatioX=2.0, RatioY=1.0, RatioZ=1.0, Result="Volume")
    assert "BSplineSurface" in {type(f.Surface).__name__ for f in b.Shape.Faces}        # a non-similarity cannot stay analytic


def test_affinity_with_an_x_axis_line(doc):
    box = _feat(doc, "Box", Part.makeBox(1, 1, 1))
    x_axis = _feat(doc, "X", Part.makeLine(V(0, 0, 0), V(0, 1, 0)))                      # local X along global Y
    a = _make(doc, TO.make_affinity_object, box, RatioX=4.0, RatioY=1.0, RatioZ=1.0, Result="Volume")
    a.XAxis = (x_axis, ["Edge1"])
    doc.recompute()
    bb = a.Shape.BoundBox
    assert abs(bb.YLength - 4.0) < 1e-9 and abs(bb.XLength - 1.0) < 1e-9


# ------------------------------------------------------------------------- axis to axis
def test_axis_to_axis_moves_the_geometry_between_axis_systems(doc):
    box = _feat(doc, "Box", Part.makeBox(1, 1, 1, V(1, 0, 0)))
    ref = _axes(doc, "Ref", V(1, 0, 0))
    target = _axes(doc, "Target", V(0, 5, 0), V(0, 0, 1), 90.0)
    t = _make(doc, TO.make_axis_to_axis_object, box, Result="Volume")
    t.ReferenceAxes, t.TargetAxes = (ref, [""]), (target, [""])
    doc.recompute()
    assert t.OperationSuccess and abs(t.Shape.Volume - 1.0) < 1e-9
    # the box corner at the reference origin lands on the target origin; its local X (global X) points along the target X (global Y)
    assert abs(t.Shape.BoundBox.XMin + 1.0) < 1e-9 and abs(t.Shape.BoundBox.YMin - 5.0) < 1e-9
    same = _make(doc, TO.make_axis_to_axis_object, box, Result="Volume")                  # absolute to absolute: identity
    assert (_com(same.Shape) - _com(box.Shape)).Length < 1e-9


# ------------------------------------------------------------------------- validation
def test_input_validation(doc):
    empty = TO.make_translate_object(doc)
    doc.recompute()
    assert not empty.OperationSuccess and "AS_INPUT_MISSING" in _codes(empty)
    box = _feat(doc, "Box", Part.makeBox(1, 1, 1))
    zero = _make(doc, TO.make_translate_object, box, Direction=V(0, 0, 0))
    assert not zero.OperationSuccess and "AS_INPUT_INVALID" in _codes(zero)
    no_axis = _make(doc, TO.make_rotate_object, box)
    assert not no_axis.OperationSuccess and "AS_INPUT_MISSING" in _codes(no_axis)
    c = _feat(doc, "C", Part.Vertex(V(0, 0, 0)))
    bad_ratio = _make(doc, TO.make_scaling_object, box, Ratio=0.0)
    bad_ratio.Reference = (c, [""])
    doc.recompute()
    assert not bad_ratio.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad_ratio)
    flat = _make(doc, TO.make_affinity_object, box, RatioX=0.0)
    assert not flat.OperationSuccess and "AS_INPUT_INVALID" in _codes(flat)
    a, b, d = (_feat(doc, n, Part.Vertex(V(i, 0, 0))) for i, n in enumerate("ABD"))
    aligned = _make(doc, TO.make_rotate_object, box, RotateMode="Trois points")
    aligned.Point1, aligned.Point2, aligned.Point3 = (a, [""]), (b, [""]), (d, [""])
    doc.recompute()
    assert not aligned.OperationSuccess and "AS_INPUT_INVALID" in _codes(aligned)
    zero_inst = _make(doc, TO.make_translate_object, box, Instances=0)
    assert not zero_inst.OperationSuccess and "AS_INPUT_INVALID" in _codes(zero_inst)
