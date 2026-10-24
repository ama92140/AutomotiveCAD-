# -*- coding: utf-8 -*-
"""Surface par bords (Coons) et fusion de deux surfaces."""
from __future__ import annotations

import math
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _as_paths import prefer_repo_modules  # noqa: E402

prefer_repo_modules(REPO_ROOT)

import BorderSurfaces as BS  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASBord_%s" % uuid.uuid4().hex[:8])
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


def _report(obj):
    return next(d.data for d in load_diagnostics(obj).items if d.code == "AS_FIT_REPORT")


def _spline(points):
    c = Part.BSplineCurve()
    c.interpolate([V(*p) for p in points])
    return c.toShape()


def _four_sides(doc):
    """A saddle-like boundary: bottom and top bulge in z, left and right are straight."""
    xs = np.linspace(0, 40, 6)
    bottom = _spline([(x, 0, 4 * math.sin(x / 40 * math.pi)) for x in xs])
    top = _spline([(x, 30, -3 * math.sin(x / 40 * math.pi)) for x in xs])
    right = Part.makeLine(V(40, 0, 0), V(40, 30, 0))
    left = Part.makeLine(V(0, 0, 0), V(0, 30, 0))
    return [_feat(doc, n, s) for n, s in (("B", bottom), ("R", right), ("T", top), ("L", left))]


# ------------------------------------------------------------------------- core
def test_coons_grid_reproduces_the_four_sides_and_a_bilinear_patch():
    m = 11
    t = np.linspace(0, 1, m)
    c0 = np.stack([10 * t, 0 * t, 0 * t], 1)
    c1 = np.stack([10 * t, 0 * t + 5, 0 * t + 2], 1)
    d0 = np.stack([0 * t, 5 * t, 2 * t * 0], 1)
    d1 = np.stack([0 * t + 10, 5 * t, 2 * t], 1)
    d0 = np.stack([0 * t, 5 * t, 2 * t * 0], 1)
    d0[-1] = c1[0]
    d0 = np.stack([0 * t, 5 * t, 2 * t], 1)
    g = BS.coons_grid(c0, d1, c1, d0)
    assert np.allclose(g[:, 0], c0) and np.allclose(g[:, -1], c1) and np.allclose(g[0], d0) and np.allclose(g[-1], d1)
    assert g[5, 5] == pytest.approx([5.0, 2.5, 1.0])                                  # the bilinear patch is reproduced exactly


# ------------------------------------------------------------------------- edge surface
def test_edge_surface_through_four_curves_has_exact_boundaries(doc):
    sides = _four_sides(doc)
    s = BS.make_edge_surface_object(doc)
    s.Curves = [(o, ["Edge1"]) for o in sides]
    doc.recompute()
    assert s.OperationSuccess, _codes(s)
    r = _report(s)
    assert r["sides"] == 4 and r["boundary_deviation"] < 0.02 and len(s.Shape.Faces) == 1
    face = s.Shape.Faces[0]
    assert face.Area > 40 * 30 and face.isValid()
    assert max(Part.Vertex(V(x, 0, 4 * math.sin(x / 40 * math.pi))).distToShape(face)[0] for x in (5, 17.5, 33)) < 0.02
    assert "AS_TOLERANCE_EXCEEDED" not in _codes(s)
    s.PointsU = s.PointsV = 5                                                          # a coarse patch misses the bulging sides
    s.Tolerance = 1e-4
    doc.recompute()
    assert s.OperationSuccess and _report(s)["poles"] == [5, 5]


def test_edge_surface_from_three_curves_two_curves_and_validation(doc):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(30, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(30, 0, 0), V(0, 20, 5)))
    c = _feat(doc, "C", Part.makeLine(V(0, 20, 5), V(0, 0, 0)))
    s = BS.make_edge_surface_object(doc)
    s.Curves = [(a, ["Edge1"]), (b, ["Edge1"]), (c, ["Edge1"])]
    doc.recompute()
    assert s.OperationSuccess, _codes(s)
    assert _report(s)["sides"] == 3 and s.Shape.Faces[0].Area == pytest.approx(0.5 * np.linalg.norm(np.cross([30, 0, 0], [0, 20, 5])), rel=0.05)
    p = _feat(doc, "P", Part.makeLine(V(0, 0, 0), V(30, 0, 0)))
    q = _feat(doc, "Q", Part.makeLine(V(0, 10, 0), V(30, 10, 4)))
    r = BS.make_edge_surface_object(doc, "R")
    r.Curves = [(p, ["Edge1"]), (q, ["Edge1"])]
    doc.recompute()
    assert r.OperationSuccess and _report(r)["sides"] == 2 and r.Shape.Faces[0].Area == pytest.approx(30 * math.hypot(10, 2), rel=0.05)
    r.Curves = [(p, ["Edge1"])]
    doc.recompute()
    assert not r.OperationSuccess and "AS_INPUT_INVALID" in _codes(r)
    far = _feat(doc, "Far", Part.makeLine(V(100, 100, 0), V(130, 100, 0)))
    t = BS.make_edge_surface_object(doc, "T")
    t.Curves = [(a, ["Edge1"]), (far, ["Edge1"]), (b, ["Edge1"])]
    doc.recompute()
    assert not t.OperationSuccess and "AS_INPUT_INVALID" in _codes(t)


# ------------------------------------------------------------------------- merge
def _two_patches(doc, shift=0.0):
    """Two bicubic patches along x that meet at x = 20 (the second one is lowered by ``shift`` to open a gap)."""
    def patch(x0):
        pts = [[V(x0 + i * 5.0, j * 5.0, 2 * math.sin((x0 + i * 5.0) / 8.0) - (shift if x0 > 0 else 0.0)) for j in range(5)] for i in range(5)]
        s = Part.BSplineSurface()
        s.interpolate(pts)
        return s.toShape()
    return _feat(doc, "A", patch(0.0)), _feat(doc, "B", patch(20.0))


def test_merge_two_patches_into_one_smooth_surface(doc):
    a, b = _two_patches(doc)
    m = BS.make_merge_surfaces_object(doc)
    m.Faces = [(a, ["Face1"]), (b, ["Face1"])]
    doc.recompute()
    assert m.OperationSuccess, _codes(m)
    r = _report(m)
    assert r["gap"] < 1e-6 and r["max_deviation"] < 0.05 and len(m.Shape.Faces) == 1
    assert m.Shape.Faces[0].Area == pytest.approx(a.Shape.Area + b.Shape.Area, rel=0.01)
    assert m.Shape.Faces[0].isValid()


def test_merge_refuses_faces_that_do_not_touch_and_wrong_counts(doc):
    a, b = _two_patches(doc, shift=3.0)
    m = BS.make_merge_surfaces_object(doc)
    m.Faces = [(a, ["Face1"]), (b, ["Face1"])]
    doc.recompute()
    assert not m.OperationSuccess and "AS_NO_INTERSECTION" in _codes(m)
    m.Tolerance = 5.0                                                                  # the gap is now accepted
    m.FitTolerance = 0.5
    doc.recompute()
    assert m.OperationSuccess, _codes(m)
    m.Faces = [(a, ["Face1"])]
    doc.recompute()
    assert not m.OperationSuccess and "AS_INPUT_INVALID" in _codes(m)
