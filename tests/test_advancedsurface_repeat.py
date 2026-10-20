# -*- coding: utf-8 -*-
"""Répétitions (points et plans, plans entre deux autres, objets) sous FreeCAD."""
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

import RepeatOps as RO  # noqa: E402
import WireframeOps as WO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASRep_%s" % uuid.uuid4().hex[:8])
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


def _line(doc, length=100.0):
    return _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(length, 0, 0)))


def _pp(doc, curve, **kw):
    o = RO.make_points_planes_object(doc)
    o.Curve = (curve, ["Edge1"])
    for k, v in kw.items():
        setattr(o, k, v)
    doc.recompute()
    return o


def _xs(obj):
    return sorted(round(v.Point.x, 6) for v in obj.Shape.Vertexes)


def test_points_are_regularly_spaced_with_and_without_end_points(doc):
    line = _line(doc)
    with_ends = _pp(doc, line, Instances=5)
    assert with_ends.OperationSuccess, [d.message_fr for d in load_diagnostics(with_ends).items]
    assert _xs(with_ends) == [0.0, 25.0, 50.0, 75.0, 100.0]
    inside = _pp(doc, line, Instances=4, WithEndPoints=False)
    assert _xs(inside) == [20.0, 40.0, 60.0, 80.0]


def test_first_second_points_and_reverse(doc):
    line = _line(doc)
    a = _feat(doc, "A", Part.Vertex(V(20, 0, 0)))
    b = _feat(doc, "B", Part.Vertex(V(80, 0, 0)))
    seg = _pp(doc, line, Instances=4)
    seg.FirstPoint, seg.SecondPoint = (a, [""]), (b, [""])
    doc.recompute()
    assert _xs(seg) == [20.0, 40.0, 60.0, 80.0]
    open_end = _pp(doc, line, Instances=3, Mode="Instances et espacement")
    open_end.FirstPoint, open_end.Spacing = (a, [""]), 30.0
    doc.recompute()
    assert _xs(open_end) == [20.0, 50.0, 80.0]
    rev = _pp(doc, line, Instances=3, Mode="Instances et espacement", Spacing=10.0, Reverse=True)
    rev.FirstPoint = (a, [""])
    doc.recompute()
    assert _xs(rev) == [0.0, 10.0, 20.0]                                       # walks towards the start of the curve


def test_spacing_beyond_the_curve_is_truncated_with_a_warning(doc):
    line = _line(doc, 50.0)
    o = _pp(doc, line, Instances=10, Mode="Instances et espacement", Spacing=20.0)
    assert o.OperationSuccess and _xs(o) == [0.0, 20.0, 40.0] and "AS_REPEAT_TRUNCATED" in _codes(o)


def test_points_follow_an_arc_by_arc_length_and_planes_are_normal(doc):
    arc = _feat(doc, "Arc", Part.makeCircle(10.0, V(0, 0, 0), V(0, 0, 1), 0.0, 90.0))
    o = RO.make_points_planes_object(doc)
    o.Curve, o.Instances, o.NormalPlanes = (arc, ["Edge1"]), 4, True
    doc.recompute()
    assert o.OperationSuccess
    pts = [v.Point for v in o.Shape.Vertexes if len(o.Shape.Faces) and v.Point.z == 0.0]
    mids = [p for p in pts if abs(math.hypot(p.x, p.y) - 10.0) < 1e-6]
    assert any(abs(math.degrees(math.atan2(p.y, p.x)) - 30.0) < 1e-4 for p in mids)
    faces = o.Shape.Faces
    assert len(faces) == 4
    for f in faces:                                                               # normal plane contains the radial direction... and is vertical
        assert abs(f.normalAt(0, 0).z) < 1e-9


def test_planes_between_parallel_planes_are_equidistant(doc):
    p1 = _feat(doc, "P1", Part.makePlane(20, 20, V(0, 0, 0), V(0, 0, 1)))
    p2 = _feat(doc, "P2", Part.makePlane(20, 20, V(0, 0, 12), V(0, 0, 1)))
    o = RO.make_planes_between_object(doc)
    o.Plane1, o.Plane2, o.Instances = (p1, ["Face1"]), (p2, ["Face1"]), 3
    doc.recompute()
    assert o.OperationSuccess, [d.message_fr for d in load_diagnostics(o).items]
    zs = sorted(round(f.CenterOfMass.z, 6) for f in o.Shape.Faces)
    assert zs == [3.0, 6.0, 9.0]


def test_planes_between_secant_planes_split_the_dihedral_angle(doc):
    p1 = _feat(doc, "P1", Part.makePlane(20, 20, V(-10, -10, 0), V(0, 0, 1)))
    tilted = Part.makePlane(20, 20, V(-10, -10, 0), V(0, 0, 1))
    tilted.rotate(V(0, 0, 0), V(1, 0, 0), 60.0)
    p2 = _feat(doc, "P2", tilted)
    o = RO.make_planes_between_object(doc)
    o.Plane1, o.Plane2, o.Instances = (p1, ["Face1"]), (p2, ["Face1"]), 1
    doc.recompute()
    assert o.OperationSuccess
    n = o.Shape.Faces[0].normalAt(0, 0)
    assert abs(abs(math.degrees(math.atan2(n.y, n.z))) - 30.0) < 1e-6 or abs(abs(math.degrees(math.atan2(-n.y, n.z))) - 30.0) < 1e-6
    other = RO.make_planes_between_object(doc, "Other")
    other.Plane1, other.Plane2, other.Instances, other.Reverse = (p1, ["Face1"]), (p2, ["Face1"]), 1, True
    doc.recompute()
    m = other.Shape.Faces[0].normalAt(0, 0)
    assert abs(abs(math.degrees(math.atan2(m.y, m.z))) - 120.0) < 1e-6 or abs(abs(math.degrees(math.atan2(m.y, m.z))) - 60.0) < 1e-6


def test_planes_between_rejects_non_planar_and_coincident_planes(doc):
    p1 = _feat(doc, "P1", Part.makePlane(10, 10))
    cyl = _feat(doc, "C", [f for f in Part.makeCylinder(2, 5).Faces if type(f.Surface).__name__ == "Cylinder"][0])
    bad = RO.make_planes_between_object(doc)
    bad.Plane1, bad.Plane2 = (p1, ["Face1"]), (cyl, ["Face1"])
    doc.recompute()
    assert not bad.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad)
    same = RO.make_planes_between_object(doc, "Same")
    same.Plane1, same.Plane2 = (p1, ["Face1"]), (p1, ["Face1"])
    doc.recompute()
    assert not same.OperationSuccess and "AS_INPUT_INVALID" in _codes(same)


def test_object_repetition_reruns_the_source_with_a_varying_parameter(doc):
    base = _feat(doc, "Arc", Part.makeCircle(30.0, V(0, 0, 0), V(0, 0, 1), 0.0, 90.0))
    par = WO.make_parallel_object(doc)
    par.Line1, par.Distance = (base, ["Edge1"]), 5.0
    doc.recompute()
    assert par.OperationSuccess
    rep = RO.make_object_repetition_object(doc)
    rep.Source, rep.Parameter, rep.Instances = par, "Distance", 3
    doc.recompute()
    assert rep.OperationSuccess, [d.message_fr for d in load_diagnostics(rep).items]
    assert len(rep.Shape.Edges) == 3
    radii = sorted(round(e.valueAt(e.FirstParameter).Length, 6) for e in rep.Shape.Edges)
    assert sorted(abs(r - 30.0) for r in radii) == [10.0, 15.0, 20.0]
    rep.Step = 2.0
    doc.recompute()
    radii = sorted(round(e.valueAt(e.FirstParameter).Length, 6) for e in rep.Shape.Edges)
    assert sorted(abs(r - 30.0) for r in radii) == [7.0, 9.0, 11.0]


def test_object_repetition_validation(doc):
    empty = RO.make_object_repetition_object(doc)
    doc.recompute()
    assert not empty.OperationSuccess and "AS_INPUT_MISSING" in _codes(empty)
    base = _feat(doc, "Arc", Part.makeCircle(30.0, V(0, 0, 0), V(0, 0, 1), 0.0, 90.0))
    par = WO.make_parallel_object(doc)
    par.Line1 = (base, ["Edge1"])
    doc.recompute()
    bad = RO.make_object_repetition_object(doc, "Bad")
    bad.Source, bad.Parameter = par, "Nothing"
    doc.recompute()
    assert not bad.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad)
    text = RO.make_object_repetition_object(doc, "Text")
    text.Source, text.Parameter = par, "Corner"
    doc.recompute()
    assert not text.OperationSuccess and "AS_INPUT_INVALID" in _codes(text)
