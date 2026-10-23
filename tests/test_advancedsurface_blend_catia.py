# -*- coding: utf-8 -*-
"""Surface de raccord de la boîte CATIA : sens de départ, inversion, tensions par côté, découpe et assemblage."""
from __future__ import annotations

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

import BlendSurfaceFeature as BS  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASBlendC_%s" % uuid.uuid4().hex[:8])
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


def _poly_face(points):
    return Part.Face(Part.makePolygon([V(*p) for p in points] + [V(*points[0])]))


def _setup(doc, wall_from=None):
    """A floor (z = 0, x 0..10) whose edge x = 10 is the first curve ; a wall (x = 20) holding a line at z = 5."""
    floor = _feat(doc, "Floor", _poly_face([(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)]))
    wall = _feat(doc, "Wall", _poly_face([(20, 0, -10), (20, 10, -10), (20, 10, 10), (20, 0, 10)]))
    if wall_from is not None:
        wall.Shape = _poly_face([(20, 0, wall_from), (20, 10, wall_from), (20, 10, 10), (20, 0, 10)])
    edge = [i + 1 for i, e in enumerate(floor.Shape.Edges) if abs(e.BoundBox.XMin - 10) < 1e-9 and abs(e.BoundBox.XMax - 10) < 1e-9][0]
    line = _feat(doc, "Line", Part.makeLine(V(20, 0, 5), V(20, 10, 5)))
    b = BS.make_catia_blend_object(doc)
    b.Curve1, b.Support1 = (floor, ["Edge%d" % edge]), (floor, ["Face1"])
    b.Curve2, b.Support2 = (line, ["Edge1"]), (wall, ["Face1"])
    doc.recompute()
    return b, floor, wall


def test_blend_leaves_the_support_away_from_its_boundary_and_the_arrow_flips(doc):
    b, floor, wall = _setup(doc)
    assert b.OperationSuccess, [d.message_fr for d in load_diagnostics(b).items]
    point, direction, length = BS.departure_arrow(b, 1)
    assert direction.x > 0.99 and abs(point.x - 10.0) < 1e-6                            # continues the floor, outwards
    b.Reverse1 = True
    point, flipped, _ = BS.departure_arrow(b, 1)
    assert flipped.x < -0.99
    _, d2, _ = BS.departure_arrow(b, 2)
    assert abs(d2.z) > 0.99                                                            # tangent to the wall


def test_blend_tensions_and_assembly(doc):
    b, floor, wall = _setup(doc, wall_from=5)                                          # the line is the lower edge of the wall
    shape_plain = b.Shape
    b.Tension1, b.Tension2 = 0.3, 1.5
    doc.recompute()
    assert b.OperationSuccess and abs(b.Shape.Area - shape_plain.Area) > 1e-6          # tensions change the blend
    b.TrimSupport1 = b.TrimSupport2 = True
    doc.recompute()
    assert b.OperationSuccess, [d.message_fr for d in load_diagnostics(b).items]
    assert len(b.Shape.Faces) == 3 and b.Shape.ShapeType == "Shell"                    # blend + both supports sewn
    b.AngularCorrection = True
    doc.recompute()
    assert "AS_OPTION_NOT_APPLIED" in _codes(b)


def test_assembly_warns_when_the_curve_is_not_on_the_support_boundary(doc):
    b, floor, wall = _setup(doc)                                                       # the line is in the middle of the wall
    b.TrimSupport1 = b.TrimSupport2 = True
    doc.recompute()
    assert b.OperationSuccess and "AS_OPTION_NOT_APPLIED" in _codes(b)
