# -*- coding: utf-8 -*-
"""Surface réglée, plan limité et tube (menu « Plus » de NX)."""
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

import BasicSurfaces as BSF  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASBasic_%s" % uuid.uuid4().hex[:8])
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


def test_ruled_surface_between_two_lines_reverses_the_second_curve_if_needed(doc):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(10, 5, 5), V(0, 5, 5)))                          # runs against A
    r = BSF.make_ruled_object(doc)
    r.Curve1, r.Curve2 = (a, ["Edge1"]), (b, ["Edge1"])
    doc.recompute()
    assert r.OperationSuccess, [d.message_fr for d in load_diagnostics(r).items]
    assert abs(r.Shape.Area - 10.0 * math.hypot(5.0, 5.0)) < 1e-6                         # a flat strip, not a bow tie
    r.Alignment = "Longueur d'arc"
    doc.recompute()
    assert r.OperationSuccess and abs(r.Shape.Area - 10.0 * math.hypot(5.0, 5.0)) < 1e-3


def test_bounded_plane_with_a_hole(doc):
    outer = _feat(doc, "O", Part.makePolygon([V(0, 0, 3), V(20, 0, 3), V(20, 20, 3), V(0, 20, 3), V(0, 0, 3)]))
    hole = _feat(doc, "H", Part.makeCircle(4.0, V(10, 10, 3)))
    p = BSF.make_bounded_plane_object(doc)
    p.Boundary = [(outer, [""]), (hole, [""])]
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    assert abs(p.Shape.Area - (400.0 - math.pi * 16.0)) < 1e-6
    bent = _feat(doc, "B", Part.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 5), V(0, 10, 0), V(0, 0, 0)]))
    p.Boundary = [(bent, [""])]
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_INVALID" in _codes(p)
    open_curve = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(5, 0, 0)))
    p.Boundary = [(open_curve, [""])]
    doc.recompute()
    assert not p.OperationSuccess


def test_tube_along_a_curved_path(doc):
    path = _feat(doc, "P", Part.makePolygon([V(0, 0, 0), V(0, 0, 30)]))
    t = BSF.make_tube_object(doc)
    t.Path, t.OuterDiameter = (path, ["Edge1"]), 10.0
    doc.recompute()
    assert t.OperationSuccess, [d.message_fr for d in load_diagnostics(t).items]
    assert abs(t.Shape.Volume - math.pi * 25.0 * 30.0) < 1e-3
    t.InnerDiameter = 6.0
    doc.recompute()
    assert abs(t.Shape.Volume - math.pi * (25.0 - 9.0) * 30.0) < 1e-2
    t.Output = "Surface"
    doc.recompute()
    assert t.OperationSuccess and t.Shape.ShapeType != "Solid" and abs(t.Shape.Area - 2 * math.pi * 5.0 * 30.0) < 1.0
    t.InnerDiameter = 12.0
    doc.recompute()
    assert not t.OperationSuccess and "AS_INPUT_INVALID" in _codes(t)
    arc = _feat(doc, "Arc", Part.Arc(V(0, 0, 0), V(10, 10, 0), V(20, 0, 0)).toShape())
    t2 = BSF.make_tube_object(doc)
    t2.Path, t2.OuterDiameter = (arc, ["Edge1"]), 4.0
    doc.recompute()
    assert t2.OperationSuccess and t2.Shape.Volume > 0


def test_thicken_a_plane_on_one_and_both_sides(doc):
    f = _feat(doc, "F", Part.makePlane(10, 10))
    t = BSF.make_thicken_object(doc)
    t.Elements = [(f, ["Face1"])]
    t.Offset1, t.Offset2 = 2.0, 0.0
    doc.recompute()
    assert t.OperationSuccess, [d.message_fr for d in load_diagnostics(t).items]
    bb = t.Shape.optimalBoundingBox()
    assert abs(t.Shape.Volume - 200.0) < 1e-6 and abs(bb.ZMax - bb.ZMin - 2.0) < 1e-6
    side = bb.ZMax
    t.Reverse = True
    doc.recompute()
    assert t.Shape.optimalBoundingBox().ZMax != side                                       # the other side
    t.Reverse, t.Offset2 = False, 1.0
    doc.recompute()
    bb = t.Shape.optimalBoundingBox()
    assert abs(t.Shape.Volume - 300.0) < 1e-6 and abs(bb.ZMax - bb.ZMin - 3.0) < 1e-6
    t.Offset1 = t.Offset2 = 0.0
    doc.recompute()
    assert not t.OperationSuccess and "AS_INPUT_INVALID" in _codes(t)


def test_patch_openings_closes_a_box_missing_one_face(doc):
    box = Part.makeBox(10, 10, 10)
    faces = [f for f in box.Faces if abs(f.CenterOfMass.z - 10.0) > 1e-6]                  # the top face removed
    comp = _feat(doc, "Open", Part.Compound(faces))
    p = BSF.make_patch_openings_object(doc)
    p.Elements = [(comp, [""])]
    p.MakeSolid = True
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    assert p.Shape.ShapeType == "Solid" and abs(p.Shape.Volume - 1000.0) < 1e-6
    p.Assemble, p.MakeSolid = False, False
    doc.recompute()
    assert p.OperationSuccess and len(p.Shape.Faces) == 1 and abs(p.Shape.Area - 100.0) < 1e-6          # the patch alone
    closed = _feat(doc, "Closed", box)
    q = BSF.make_patch_openings_object(doc)
    q.Elements = [(closed, [""])]
    doc.recompute()
    assert not q.OperationSuccess and "AS_NO_INTERSECTION" in _codes(q)


def test_patch_openings_fills_a_curved_opening(doc):
    cyl = Part.makeCylinder(5.0, 10.0).Faces
    side = [f for f in cyl if type(f.Surface).__name__ == "Cylinder"]
    o = _feat(doc, "Side", Part.Compound(side))
    p = BSF.make_patch_openings_object(doc)
    p.Elements = [(o, [""])]
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    report = next(d.data for d in load_diagnostics(p).items if d.code == "AS_PATCH_REPORT")
    assert report["patches"] == 2                                                         # two circular openings, both patched
