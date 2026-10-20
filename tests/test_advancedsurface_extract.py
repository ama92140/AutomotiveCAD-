# -*- coding: utf-8 -*-
"""Extraction et Extraction multiple sous FreeCAD."""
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

import ExtractOps as EO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector
POINT, TANGENT, CURVATURE, NONE = EO.PROPAGATIONS


@pytest.fixture
def doc():
    doc = App.newDocument("ASExt_%s" % uuid.uuid4().hex[:8])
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


def _extract(doc, source, subs, factory=None, **kw):
    e = (factory or EO.make_extract_object)(doc)
    e.Elements = [(source, subs if isinstance(subs, list) else [subs])]
    for k, v in kw.items():
        setattr(e, k, v)
    doc.recompute()
    return e


def _rounded_rectangle():
    r = 2.0
    edges = [Part.makeLine(V(r, 0, 0), V(10 - r, 0, 0)),
             Part.Arc(V(10 - r, 0, 0), V(10 - r + r * math.sin(math.pi / 4), r - r * math.cos(math.pi / 4), 0), V(10, r, 0)).toShape(),
             Part.makeLine(V(10, r, 0), V(10, 6 - r, 0)),
             Part.Arc(V(10, 6 - r, 0), V(10 - r + r * math.cos(math.pi / 4), 6 - r + r * math.sin(math.pi / 4), 0), V(10 - r, 6, 0)).toShape(),
             Part.makeLine(V(10 - r, 6, 0), V(r, 6, 0)),
             Part.Arc(V(r, 6, 0), V(r - r * math.cos(math.pi / 4), 6 - r + r * math.sin(math.pi / 4), 0), V(0, 6 - r, 0)).toShape(),
             Part.makeLine(V(0, 6 - r, 0), V(0, r, 0)),
             Part.Arc(V(0, r, 0), V(r - r * math.cos(math.pi / 4), r - r * math.sin(math.pi / 4), 0), V(r, 0, 0)).toShape()]
    return Part.Wire(edges)


def _square():
    pts = [V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0)]
    return Part.makePolygon(pts + [pts[0]])


def test_tangent_propagation_follows_a_smooth_contour(doc):
    w = _feat(doc, "W", _rounded_rectangle())
    e = _extract(doc, w, "Edge1", Propagation=TANGENT)
    assert e.OperationSuccess, [d.message_fr for d in load_diagnostics(e).items]
    assert len(e.Shape.Edges) == 8 and e.Shape.isClosed()
    assert abs(e.Shape.Length - (6 + 2 + 6 + 2 + 2 * math.pi * 2.0)) < 1e-6
    assert "AS_EXTRACT_DONE" in _codes(e)


def test_point_continuity_crosses_corners_tangent_does_not(doc):
    sq = _feat(doc, "Sq", _square())
    point = _extract(doc, sq, "Edge1", Propagation=POINT)
    assert len(point.Shape.Edges) == 4 and point.Shape.isClosed()
    tangent = _extract(doc, sq, "Edge1", Propagation=TANGENT)
    assert len(tangent.Shape.Edges) == 1 and abs(tangent.Shape.Length - 10.0) < 1e-9


def test_angular_threshold_lets_slightly_broken_contours_through(doc):
    pts = [V(0, 0, 0), V(10, 0, 0), V(20, 0.4, 0)]                       # a 2.3 degree kink
    poly = _feat(doc, "P", Part.makePolygon(pts))
    narrow = _extract(doc, poly, "Edge1", Propagation=TANGENT, AngularThreshold=0.5)
    wide = _extract(doc, poly, "Edge1", Propagation=TANGENT, AngularThreshold=3.0)
    assert len(narrow.Shape.Edges) == 1 and len(wide.Shape.Edges) == 2


def test_propagation_stops_at_a_junction_with_more_than_two_elements(doc):
    tee = _feat(doc, "T", Part.Compound([Part.makeLine(V(0, 0, 0), V(10, 0, 0)), Part.makeLine(V(10, 0, 0), V(20, 0, 0)),
                                         Part.makeLine(V(10, 0, 0), V(10, 10, 0))]))
    e = _extract(doc, tee, "Edge1", Propagation=POINT)
    assert len(e.Shape.Edges) == 1


def test_curvature_continuity_distinguishes_a_line_from_an_arc(doc):
    line_arc = _feat(doc, "LA", Part.Wire([Part.makeLine(V(-10, 0, 0), V(0, 0, 0)),
                                           Part.Arc(V(0, 0, 0), V(5 * math.sin(math.pi / 4), 5 - 5 * math.cos(math.pi / 4), 0), V(5, 5, 0)).toShape()]))
    tangent = _extract(doc, line_arc, "Edge1", Propagation=TANGENT)
    curvature = _extract(doc, line_arc, "Edge1", Propagation=CURVATURE)
    assert len(tangent.Shape.Edges) == 2                                  # G1 line + arc
    assert len(curvature.Shape.Edges) == 1                                # but the curvature jumps from 0 to 1/5
    loose = _extract(doc, line_arc, "Edge1", Propagation=CURVATURE, CurvatureThreshold=0.1)
    assert len(loose.Shape.Edges) == 2                                    # r = 0.1 tolerates a huge discontinuity


def test_two_arcs_of_the_same_circle_are_curvature_continuous(doc):
    circle = Part.Wire([Part.Arc(V(10, 0, 0), V(0, 10, 0), V(-10, 0, 0)).toShape(), Part.Arc(V(-10, 0, 0), V(0, -10, 0), V(10, 0, 0)).toShape()])
    c = _feat(doc, "C", circle)
    e = _extract(doc, c, "Edge1", Propagation=CURVATURE)
    assert len(e.Shape.Edges) == 2 and e.Shape.isClosed()


def test_no_propagation_and_complementary_mode(doc):
    sq = _feat(doc, "Sq", _square())
    one = _extract(doc, sq, "Edge2", Propagation=NONE)
    assert len(one.Shape.Edges) == 1
    rest = _extract(doc, sq, "Edge2", Propagation=NONE, Complementary=True)
    assert len(rest.Shape.Edges) == 3 and abs(rest.Shape.Length - 30.0) < 1e-9


def test_federation_keeps_the_elements_separate(doc):
    sq = _feat(doc, "Sq", _square())
    joined = _extract(doc, sq, "Edge1", Propagation=POINT)
    federated = _extract(doc, sq, "Edge1", Propagation=POINT, Federation=True)
    assert joined.Shape.ShapeType == "Wire" and federated.Shape.ShapeType == "Compound" and len(federated.Shape.Edges) == 4


def test_faces_point_and_tangent_propagation(doc):
    box = _feat(doc, "Box", Part.makeBox(10, 10, 10))
    point = _extract(doc, box, "Face1", Propagation=POINT)
    assert len(point.Shape.Faces) == 6
    tangent = _extract(doc, box, "Face1", Propagation=TANGENT)
    assert len(tangent.Shape.Faces) == 1
    base = Part.makeBox(10, 10, 10)
    rounded = base.makeFillet(2.0, base.Edges)
    r = _feat(doc, "R", rounded)
    top = [i + 1 for i, f in enumerate(rounded.Faces) if type(f.Surface).__name__ == "Plane" and abs(f.CenterOfMass.z - 10.0) < 1e-6][0]
    smooth = _extract(doc, r, "Face%d" % top, Propagation=TANGENT)
    assert len(smooth.Shape.Faces) == len(rounded.Faces)                  # every face of a fully filleted box is tangent to its neighbours


def test_faces_complementary(doc):
    box = _feat(doc, "Box", Part.makeBox(10, 10, 10))
    e = _extract(doc, box, "Face1", Propagation=NONE, Complementary=True)
    assert len(e.Shape.Faces) == 5


def test_vertices_are_extracted_as_points(doc):
    box = _feat(doc, "Box", Part.makeBox(10, 10, 10))
    e = _extract(doc, box, "Vertex1", Propagation=NONE)
    assert e.OperationSuccess and len(e.Shape.Vertexes) == 1 and not e.Shape.Edges


def test_multiple_extract_requires_one_type_and_gives_one_feature(doc):
    sq = _feat(doc, "Sq", _square())
    ok = EO.make_multiple_extract_object(doc)
    ok.Elements = [(sq, ["Edge1", "Edge3"])]
    ok.Propagation = NONE
    doc.recompute()
    assert ok.OperationSuccess and len(ok.Shape.Edges) == 2
    box = _feat(doc, "Box", Part.makeBox(1, 1, 1))
    mixed = EO.make_multiple_extract_object(doc, "Mixed")
    mixed.Elements = [(box, ["Edge1", "Face1"])]
    doc.recompute()
    assert not mixed.OperationSuccess and "AS_EXTRACT_MIXED_TYPES" in _codes(mixed)
    plain = EO.make_extract_object(doc, "Plain")                          # the simple Extract accepts a mix
    plain.Elements = [(box, ["Edge1", "Face1"])]
    plain.Propagation = NONE
    doc.recompute()
    assert plain.OperationSuccess


def test_input_validation(doc):
    empty = EO.make_extract_object(doc)
    doc.recompute()
    assert not empty.OperationSuccess and "AS_INPUT_MISSING" in _codes(empty)
    sq = _feat(doc, "Sq", _square())
    for field, value in (("DistanceThreshold", 0.5), ("AngularThreshold", 10.0), ("CurvatureThreshold", 0.0)):
        bad = _extract(doc, sq, "Edge1", **{field: value})
        assert not bad.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad), field
    box = _feat(doc, "Box", Part.makeBox(1, 1, 1))
    face_curv = _extract(doc, box, "Face1", Propagation=CURVATURE)
    assert not face_curv.OperationSuccess and "AS_EXTRACT_FACE_CURVATURE" in _codes(face_curv)
    lost = EO.make_extract_object(doc, "Lost")
    lost.Elements = [(box, ["Edge99"])]
    doc.recompute()
    assert not lost.OperationSuccess and "AS_ELEMENT_LOST" in _codes(lost)
