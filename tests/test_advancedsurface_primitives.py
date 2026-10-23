# -*- coding: utf-8 -*-
"""Extrusion, révolution, sphère et cylindre (surfaces élémentaires)."""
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

import PrimitiveOps as PO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASPrim_%s" % uuid.uuid4().hex[:8])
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


def _square(doc):
    return _feat(doc, "Sq", Part.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0), V(0, 0, 0)]))


def test_extrude_defaults_to_the_profile_normal_and_uses_both_limits(doc):
    sq = _square(doc)
    e = PO.make_extrude_object(doc)
    e.Profile, e.Limit1, e.Limit2 = (sq, [""]), 20.0, 5.0
    doc.recompute()
    assert e.OperationSuccess, [d.message_fr for d in load_diagnostics(e).items]
    bb = e.Shape.BoundBox
    assert abs(bb.ZMin + 5.0) < 1e-6 and abs(bb.ZMax - 20.0) < 1e-6 and abs(e.Shape.Area - 4 * 10 * 25) < 1e-6
    e.Reverse = True
    doc.recompute()
    assert abs(e.Shape.BoundBox.ZMin + 20.0) < 1e-6 and abs(e.Shape.BoundBox.ZMax - 5.0) < 1e-6
    e.Reverse, e.Symmetric = False, True
    doc.recompute()
    assert abs(e.Shape.BoundBox.ZMin + 20.0) < 1e-6 and abs(e.Shape.BoundBox.ZMax - 20.0) < 1e-6


def test_extrude_along_a_chosen_line_and_validation(doc):
    sq = _square(doc)
    axis = _feat(doc, "Ax", Part.makeLine(V(0, 0, 0), V(1, 0, 0)))
    e = PO.make_extrude_object(doc)
    e.Profile, e.DirectionRef, e.Limit1, e.Limit2 = (sq, [""]), (axis, ["Edge1"]), 7.0, 0.0
    doc.recompute()
    assert e.OperationSuccess and abs(e.Shape.BoundBox.XMax - 17.0) < 1e-6
    e.Limit1 = 0.0
    doc.recompute()
    assert not e.OperationSuccess and "AS_INPUT_INVALID" in _codes(e)
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(5, 0, 0)))
    e2 = PO.make_extrude_object(doc)
    e2.Profile = (line, [""])
    doc.recompute()
    assert not e2.OperationSuccess and "AS_INPUT_MISSING" in _codes(e2)


def test_revolve_angles_on_both_sides(doc):
    profile = _feat(doc, "P", Part.makeLine(V(10, 0, 0), V(10, 0, 20)))
    axis = _feat(doc, "Ax", Part.makeLine(V(0, 0, 0), V(0, 0, 1)))
    r = PO.make_revolve_object(doc)
    r.Profile, r.Axis, r.Angle1, r.Angle2 = (profile, [""]), (axis, ["Edge1"]), 90.0, 90.0
    doc.recompute()
    assert r.OperationSuccess, [d.message_fr for d in load_diagnostics(r).items]
    assert abs(r.Shape.Area - math.pi * 10.0 * 20.0) < 1e-6                              # half a cylinder of radius 10 and height 20
    r.Angle1, r.Angle2 = 0.0, 0.0
    doc.recompute()
    assert not r.OperationSuccess and "AS_INPUT_INVALID" in _codes(r)
    r.Axis = None
    r.Angle1 = 90.0
    doc.recompute()
    assert "AS_INPUT_MISSING" in _codes(r)


def test_sphere_full_partial_and_placed(doc):
    s = PO.make_sphere_object(doc)
    s.Radius, s.LimitMode = 10.0, "Sphère complète"
    doc.recompute()
    assert s.OperationSuccess and abs(s.Shape.Area - 4 * math.pi * 100.0) < 1e-6
    s.LimitMode = "Limitée par des angles"                                                 # default -45..45 parallels, 0..180 meridians
    doc.recompute()
    expect = 100.0 * math.pi * (math.sin(math.pi / 4) - math.sin(-math.pi / 4))           # r² · Δlong · Δsin(lat)
    assert s.OperationSuccess and abs(s.Shape.Area - expect) < 1e-6
    centre = _feat(doc, "C", Part.Vertex(V(5, 6, 7)))
    s.Centre = (centre, ["Vertex1"])
    doc.recompute()
    assert abs(s.Shape.CenterOfMass.x - 5.0) < 20.0 and s.Shape.BoundBox.ZMin > 7 - 10.01
    s.ParallelStart = 50.0
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_INVALID" in _codes(s)


def test_cylinder_lateral_surface_limits_and_symmetry(doc):
    c = PO.make_cylinder_object(doc)
    c.Radius, c.Limit1, c.Limit2 = 3.0, 10.0, 2.0
    doc.recompute()
    assert c.OperationSuccess, [d.message_fr for d in load_diagnostics(c).items]
    assert abs(c.Shape.Area - 2 * math.pi * 3.0 * 12.0) < 1e-6
    bb = c.Shape.BoundBox
    assert abs(bb.ZMax - 10.0) < 1e-6 and abs(bb.ZMin + 2.0) < 1e-6
    c.Reverse = True
    doc.recompute()
    assert abs(c.Shape.BoundBox.ZMax - 2.0) < 1e-6 and abs(c.Shape.BoundBox.ZMin + 10.0) < 1e-6
    c.Reverse, c.Symmetric = False, True
    doc.recompute()
    assert abs(c.Shape.Area - 2 * math.pi * 3.0 * 20.0) < 1e-6
    c.Radius = 0.0
    doc.recompute()
    assert not c.OperationSuccess and "AS_INPUT_INVALID" in _codes(c)
