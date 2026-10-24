# -*- coding: utf-8 -*-
"""Structure NURBS : reconstruire, ajuster à la tolérance, changer le degré, insérer / supprimer des nœuds."""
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

import NurbsStructureOps as NO  # noqa: E402
from advanced_surface_core import nurbs_fit as NF  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASNurbs_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _report(obj):
    return next(d.data for d in load_diagnostics(obj).items if d.code == "AS_NURBS_REPORT")


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def _wavy_face(doc):
    pts = [[V(x * 30, y * 30, math.sin(x / 2.5) * 15) for y in range(5)] for x in range(10)]
    bs = Part.BSplineSurface()
    bs.interpolate(pts)
    return _feat(doc, "F", bs.toShape()), bs


def _arc_points(n=300):
    t = np.linspace(0, math.pi, n)
    return np.stack([10 * np.cos(t), 10 * np.sin(t), 0 * t], 1)


# ------------------------------------------------------------------------- core
def test_basis_functions_form_a_partition_of_unity_and_the_ends_are_interpolated():
    for n, p in ((4, 3), (9, 3), (12, 5), (6, 1)):
        b = NF.basis_matrix(np.linspace(0, 1, 40), n, p)
        assert np.allclose(b.sum(axis=1), 1.0) and (b >= -1e-12).all()
        assert b[0, 0] == pytest.approx(1.0) and b[-1, -1] == pytest.approx(1.0)
    with pytest.raises(ValueError):
        NF.uniform_knots(3, 3)


def test_more_poles_fit_an_arc_better_and_the_ends_are_exact():
    pts = _arc_points()
    devs = [NF.fit_curve(pts, n, 3)[2] for n in (5, 8, 12)]
    assert devs[0] > devs[1] > devs[2] and devs[2] < 1e-3
    poles = NF.fit_curve(pts, 8, 3)[0]
    assert np.allclose(poles[0], pts[0]) and np.allclose(poles[-1], pts[-1])


def test_smallest_curve_fit_is_the_minimum_within_the_tolerance():
    pts = _arc_points()
    poles, _t, dev, n = NF.smallest_curve_fit(pts, 3, 0.01, 60)
    assert dev <= 0.01 and len(poles) == n
    assert NF.fit_curve(pts, n - 1, 3)[2] > 0.01 or n == 4                           # one pole fewer would break the tolerance
    assert NF.smallest_curve_fit(pts, 3, 1e-12, 8)[2] > 1e-12                         # unreachable tolerance: best effort at the cap


def test_surface_fit_reproduces_a_bilinear_patch_exactly():
    u, v = np.meshgrid(np.linspace(0, 1, 12), np.linspace(0, 1, 9), indexing="ij")
    grid = np.stack([10 * u, 6 * v, 2 * u * v], axis=2)
    poles, _p, dev = NF.fit_surface(grid, 4, 4, 3, 3)
    assert dev < 1e-9 and np.allclose(poles[0, 0], grid[0, 0]) and np.allclose(poles[-1, -1], grid[-1, -1])
    *_rest, nu, nv = NF.smallest_surface_fit(grid, 2, 2, 1e-6, 10)
    assert (nu, nv) == (3, 3)                                                          # a bilinear patch needs no more than the minimum


# ------------------------------------------------------------------------- features
def test_rebuild_a_surface_with_fewer_points(doc):
    face, bs = _wavy_face(doc)
    r = NO.make_rebuild_object(doc)
    r.Elements = [(face, ["Face1"])]
    r.PointsU, r.PointsV = 8, 5
    doc.recompute()
    assert r.OperationSuccess, _codes(r)
    d = _report(r)["items"][0]
    assert d["before"]["poles"] == [bs.NbUPoles, bs.NbVPoles] and d["after"]["poles"] == [8, 5]
    assert d["after"]["degree"] == [3, 3] and d["deviation"] < 0.5
    assert r.Shape.Faces and len(r.Shape.Faces[0].Surface.getPoles()) == 8


def test_rebuild_a_curve_and_validate_the_degree(doc):
    c = _feat(doc, "C", Part.makeCircle(10))
    r = NO.make_rebuild_object(doc)
    r.Elements = [(c, ["Edge1"])]
    r.PointsU, r.DegreeU = 12, 3
    doc.recompute()
    d = _report(r)["items"][0]
    assert r.OperationSuccess and d["kind"] == "Edge" and d["after"]["poles"] == [12] and d["deviation"] < 0.01
    r.DegreeU = 0
    doc.recompute()
    assert not r.OperationSuccess and "AS_INPUT_INVALID" in _codes(r)
    r.DegreeU, r.PointsU = 3, 0                                                         # 0 : same count as the original
    doc.recompute()
    assert r.OperationSuccess and _report(r)["items"][0]["after"]["poles"] == _report(r)["items"][0]["before"]["poles"]


def test_fit_reduces_the_poles_within_the_tolerance(doc):
    face, bs = _wavy_face(doc)
    f = NO.make_fit_object(doc)
    f.Elements = [(face, ["Face1"])]
    f.Tolerance = 0.05
    doc.recompute()
    assert f.OperationSuccess, _codes(f)
    d = _report(f)["items"][0]
    assert d["deviation"] <= 0.05 and d["after"]["poles"][0] < bs.NbUPoles
    f.Tolerance, f.MaxPoints = 1e-9, 6
    doc.recompute()
    assert f.OperationSuccess and "AS_TOLERANCE_EXCEEDED" in _codes(f)                 # best effort with a warning
    f.Tolerance = 0.0
    doc.recompute()
    assert not f.OperationSuccess and "AS_INPUT_INVALID" in _codes(f)


def test_change_degree_is_exact_when_raising_and_approximate_when_lowering(doc):
    face, bs = _wavy_face(doc)
    g = NO.make_change_degree_object(doc)
    g.Elements = [(face, ["Face1"])]
    g.DegreeU, g.DegreeV = 5, 4
    doc.recompute()
    d = _report(g)["items"][0]
    assert g.OperationSuccess and d["after"]["degree"] == [5, 4] and d["deviation"] < 1e-6
    g.DegreeU, g.DegreeV = 2, 2
    doc.recompute()
    d = _report(g)["items"][0]
    assert g.OperationSuccess and d["after"]["degree"] == [2, 2] and 0.0 < d["deviation"] < 20.0
    c = _feat(doc, "C", Part.makeCircle(10))
    h = NO.make_change_degree_object(doc, "H")
    h.Elements = [(c, ["Edge1"])]
    h.DegreeU = 5
    doc.recompute()
    assert h.OperationSuccess and _report(h)["items"][0]["after"]["degree"] == [5]


def test_insert_knots_keeps_the_shape_and_remove_knots_gets_it_back(doc):
    c = _feat(doc, "C", Part.makeCircle(10))
    k = NO.make_knots_object(doc)
    k.Elements = [(c, ["Edge1"])]
    doc.recompute()
    d = _report(k)["items"][0]
    assert k.OperationSuccess and d["after"]["poles"][0] > d["before"]["poles"][0] and d["deviation"] < 1e-6
    k.Automatic, k.Parameter = False, 0.3
    doc.recompute()
    assert k.OperationSuccess and _report(k)["items"][0]["after"]["poles"][0] == d["before"]["poles"][0] + 1
    k.Parameter = 1.5
    doc.recompute()
    assert not k.OperationSuccess and "AS_INPUT_INVALID" in _codes(k)
    k.Parameter = 0.5
    k.Automatic = True
    doc.recompute()
    r = NO.make_knots_object(doc, "R")
    r.Elements = [(k, ["Edge1"])]
    r.Mode, r.Tolerance = "Supprimer", 1e-6
    doc.recompute()
    assert r.OperationSuccess, _codes(r)
    back = _report(r)["items"][0]
    assert back["after"]["poles"][0] < back["before"]["poles"][0] and back["deviation"] < 1e-5


def test_knots_of_a_surface_by_direction(doc):
    face, bs = _wavy_face(doc)
    k = NO.make_knots_object(doc)
    k.Elements = [(face, ["Face1"])]
    k.Direction = "U"
    doc.recompute()
    d = _report(k)["items"][0]
    assert k.OperationSuccess and d["after"]["poles"][1] == d["before"]["poles"][1] and d["after"]["poles"][0] > d["before"]["poles"][0]
    k.Direction = "V"
    doc.recompute()
    d = _report(k)["items"][0]
    assert d["after"]["poles"][0] == d["before"]["poles"][0] and d["after"]["poles"][1] > d["before"]["poles"][1]
    assert d["deviation"] < 1e-6
