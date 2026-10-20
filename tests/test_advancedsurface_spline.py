# -*- coding: utf-8 -*-
"""Courbe (Spline) avec contraintes, sous FreeCAD."""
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

import CurveOps as CO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASSpl_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def _vertices(doc, pts):
    out = []
    for i, p in enumerate(pts):
        o = doc.addObject("Part::Feature", "P%d" % i)
        o.Shape = Part.Vertex(V(*p))
        out.append((o, [""]))
    return out


def _spline(doc, pts, **kw):
    s = CO.make_spline_object(doc)
    s.Points = _vertices(doc, pts)
    for k, v in kw.items():
        setattr(s, k, v)
    doc.recompute()
    return s


ARC = [(10 * math.cos(a), 10 * math.sin(a), 0.0) for a in [i * math.pi / 5 for i in range(6)]]


def _dist(shape, p):
    return shape.distToShape(Part.Vertex(V(*p)))[0]


def test_spline_passes_through_every_point(doc):
    s = _spline(doc, ARC)
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    assert all(_dist(s.Shape, p) < 1e-4 for p in ARC)
    assert "AS_SPLINE_BUILT" in _codes(s)
    e = s.Shape.Edges[0]
    assert type(e.Curve).__name__ == "BSplineCurve"


def test_tangent_direction_and_tension_at_a_point(doc):
    s = _spline(doc, ARC, TangentDirs=[V(0, 0, 0), V(0, 0, 0), V(0, 1, 0)] + [V(0, 0, 0)] * 3)
    assert s.OperationSuccess
    e = s.Shape.Edges[0]
    u = e.Curve.parameter(V(*ARC[2]))
    t = e.tangentAt(u)
    assert t.getAngle(V(0, 1, 0)) < 1e-3 or t.getAngle(V(0, -1, 0)) < 1e-3
    assert _dist(s.Shape, ARC[2]) < 1e-4


def test_curvature_constraint_gives_the_requested_radius(doc):
    s = _spline(doc, ARC, TangentDirs=[V(0, 0, 0), V(0, 0, 0), V(-0.3, 1, 0)] + [V(0, 0, 0)] * 3,
                CurvatureDirs=[V(0, 0, 0)] * 2 + [V(-1, 0, 0)] + [V(0, 0, 0)] * 3, CurvatureRadii=[0, 0, 4.0, 0, 0, 0])
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    e = s.Shape.Edges[0]
    u = e.Curve.parameter(V(*ARC[2]))
    assert abs(e.curvatureAt(u) - 0.25) / 0.25 < 0.05                         # the B-spline fit keeps the node curvature within 5 %


def test_end_directions_are_the_end_tangents(doc):
    s = _spline(doc, ARC, StartDirection=V(0, 1, 0), EndDirection=V(1, 0, 0))
    assert s.OperationSuccess
    e = s.Shape.Edges[0]
    assert e.tangentAt(e.FirstParameter).getAngle(V(0, 1, 0)) < 1e-3
    assert e.tangentAt(e.LastParameter).getAngle(V(1, 0, 0)) < 1e-3


def test_closed_spline_is_a_closed_periodic_curve(doc):
    pts = [(10 * math.cos(a), 10 * math.sin(a), 0.0) for a in [i * 2 * math.pi / 6 for i in range(6)]]
    s = _spline(doc, pts, Closed=True)
    assert s.OperationSuccess and s.Shape.isClosed()
    assert all(_dist(s.Shape, p) < 1e-4 for p in pts)


def test_wilson_fowler_type_and_its_warning(doc):
    s = _spline(doc, ARC, WilsonFowler=True)
    assert s.OperationSuccess and all(_dist(s.Shape, p) < 1e-4 for p in ARC)
    t = _spline(doc, ARC, WilsonFowler=True, TangentDirs=[V(0, 0, 0), V(0, 1, 0)] + [V(0, 0, 0)] * 4)
    assert "AS_SPLINE_WF_IGNORED" in _codes(t)


def test_geometry_on_support_projects_the_curve(doc):
    plane = doc.addObject("Part::Feature", "Pl")
    plane.Shape = Part.makePlane(100, 100, V(-50, -50, 0))
    pts = [(0, 0, 5), (10, 5, 8), (20, 0, 3), (30, 10, 6)]
    s = _spline(doc, pts, UseSupport=True)
    s.Support = (plane, ["Face1"])
    doc.recompute()
    assert s.OperationSuccess
    assert abs(s.Shape.BoundBox.ZMax) < 1e-4 and abs(s.Shape.BoundBox.ZMin) < 1e-4


def test_input_validation(doc):
    empty = CO.make_spline_object(doc)
    doc.recompute()
    assert not empty.OperationSuccess and "AS_INPUT_MISSING" in _codes(empty)
    close = _spline(doc, [(0, 0, 0), (0.0001, 0, 0), (5, 5, 0)])
    assert not close.OperationSuccess and "AS_INPUT_INVALID" in _codes(close)
    two_closed = _spline(doc, [(0, 0, 0), (5, 5, 0)], Closed=True)
    assert not two_closed.OperationSuccess and "AS_INPUT_INVALID" in _codes(two_closed)
    needs_tangent = _spline(doc, ARC, CurvatureRadii=[0, 0, 4.0, 0, 0, 0])
    assert not needs_tangent.OperationSuccess and "AS_INPUT_INVALID" in _codes(needs_tangent)
    too_long = _spline(doc, ARC[:3], Tensions=[1, 1, 1, 1])
    assert not too_long.OperationSuccess and "AS_INPUT_INVALID" in _codes(too_long)
    not_a_point = doc.addObject("Part::Feature", "Line")
    not_a_point.Shape = Part.makeLine(V(0, 0, 0), V(1, 0, 0))
    bad = CO.make_spline_object(doc)
    bad.Points = [(not_a_point, [""]), (not_a_point, [""])]
    doc.recompute()
    assert not bad.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad)
