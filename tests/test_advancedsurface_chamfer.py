# -*- coding: utf-8 -*-
"""Chanfreins : de surfaces (deux distances, découpe des supports) et d'arêtes."""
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

import ChamferOps as CO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASCham_%s" % uuid.uuid4().hex[:8])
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


def _corner(doc):
    """Floor z = 0 (x in 0..20, y in 0..30, normal +z) and wall x = 0 (z in 0..20, y in 0..30, normal +x) meeting along the y axis."""
    floor = _feat(doc, "Floor", Part.makePlane(20, 30, V(0, 0, 0), V(0, 0, 1)))
    wall = _feat(doc, "Wall", Part.makePlane(30, 20, V(0, 0, 0), V(1, 0, 0), V(0, 1, 0)))
    return floor, wall


def _chamfer(doc, d1, d2, **kw):
    floor, wall = _corner(doc)
    c = CO.make_face_chamfer_object(doc)
    c.Face1, c.Face2 = (floor, ["Face1"]), (wall, ["Face1"])
    c.Distance1, c.Distance2 = d1, d2
    for k, v in kw.items():
        setattr(c, k, v)
    doc.recompute()
    return c, floor, wall


def test_face_chamfer_ribbon_has_the_two_distances(doc):
    c, floor, wall = _chamfer(doc, 3.0, 4.0, TrimSupport1=False, TrimSupport2=False)
    assert c.OperationSuccess, _codes(c)
    face = c.Shape.Faces[0]
    assert face.Area == pytest.approx(math.hypot(3.0, 4.0) * 30.0, rel=0.01)
    bb = face.BoundBox
    assert (bb.XMin, bb.XMax) == pytest.approx((0.0, 3.0), abs=1e-4) and (bb.ZMin, bb.ZMax) == pytest.approx((0.0, 4.0), abs=1e-4)
    assert (bb.YMin, bb.YMax) == pytest.approx((0.0, 30.0), abs=1e-4)
    assert Part.Vertex(V(3.0, 15.0, 0.0)).distToShape(face)[0] < 1e-6                    # contact on the floor at x = d1
    assert Part.Vertex(V(0.0, 15.0, 4.0)).distToShape(face)[0] < 1e-6                    # contact on the wall at z = d2


def test_face_chamfer_trims_and_assembles_the_supports(doc):
    c, floor, wall = _chamfer(doc, 3.0, 3.0)
    assert c.OperationSuccess, _codes(c)
    assert "AS_OPTION_NOT_APPLIED" not in _codes(c)
    shape = c.Shape
    assert shape.Area == pytest.approx(20 * 30 - 3 * 30 + 20 * 30 - 3 * 30 + math.hypot(3, 3) * 30, rel=0.01)
    assert Part.Vertex(V(1.0, 15.0, 0.0)).distToShape(shape)[0] > 0.5
    assert Part.Vertex(V(10.0, 15.0, 0.0)).distToShape(shape)[0] < 1e-6


def test_face_chamfer_flip_distance_and_validation_errors(doc):
    c, floor, wall = _chamfer(doc, 3.0, 3.0, TrimSupport1=False, TrimSupport2=False)
    c.Flip1 = True                                                                         # the wedge side of the floor is now below
    doc.recompute()
    assert not c.OperationSuccess or c.Shape.Faces[0].BoundBox.ZMax > -1e-6
    c.Flip1, c.Distance1 = False, 0.0
    doc.recompute()
    assert not c.OperationSuccess and "AS_INPUT_INVALID" in _codes(c)
    c.Distance1, c.Distance2 = 3.0, 50.0                                                   # larger than the wall
    doc.recompute()
    assert not c.OperationSuccess and "AS_RESULT_INVALID" in _codes(c)
    far = _feat(doc, "Far", Part.makePlane(10, 10, V(100, 100, 100), V(0, 0, 1)))
    d = CO.make_face_chamfer_object(doc, "D")
    d.Face1, d.Face2 = (floor, ["Face1"]), (far, ["Face1"])
    doc.recompute()
    assert not d.OperationSuccess and "AS_NO_INTERSECTION" in _codes(d)


def test_edge_chamfer_on_a_box_removes_the_expected_volume(doc):
    box = _feat(doc, "Box", Part.makeBox(10, 10, 10))
    edge = next(i for i, e in enumerate(box.Shape.Edges, 1) if abs(e.CenterOfMass.x) < 1e-9 and abs(e.CenterOfMass.z - 10) < 1e-9)
    c = CO.make_edge_chamfer_object(doc)
    c.Line1 = (box, ["Edge%d" % edge])
    c.Distance1 = 2.0
    c.SelectionMode = "Arêtes"
    doc.recompute()
    assert c.OperationSuccess, _codes(c)
    assert c.Shape.Volume == pytest.approx(1000 - 0.5 * 2 * 2 * 10, rel=1e-6)
    c.Distance2 = 3.0
    doc.recompute()
    assert c.OperationSuccess and c.Shape.Volume == pytest.approx(1000 - 0.5 * 2 * 3 * 10, rel=1e-6)
    c.Distance1, c.Distance2 = 30.0, 0.0
    doc.recompute()
    assert not c.OperationSuccess and "AS_RESULT_INVALID" in _codes(c)
    empty = CO.make_edge_chamfer_object(doc, "E")
    doc.recompute()
    assert not empty.OperationSuccess
