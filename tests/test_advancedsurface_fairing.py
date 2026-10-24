# -*- coding: utf-8 -*-
"""Lissage (fairing) de courbes et de surfaces par minimisation d'énergie."""
from __future__ import annotations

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

import FairingOps as FO  # noqa: E402
from advanced_surface_core import fairing as FA  # noqa: E402
from advanced_surface_core import nurbs_fit as NF  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASFair_%s" % uuid.uuid4().hex[:8])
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
    return next(d.data for d in load_diagnostics(obj).items if d.code == "AS_FAIRING_REPORT")


def _knots(n, p):
    d, m = NF.uniform_knots(n, p)
    return np.repeat(d, m)


def _noisy_curve_poles(n=20, noise=0.4, seed=3):
    rng = np.random.default_rng(seed)
    base = np.stack([np.linspace(0, 100, n), 10 * np.sin(np.linspace(0, 3, n)), np.zeros(n)], 1)
    return base, base + rng.normal(0, noise, base.shape)


# ------------------------------------------------------------------------- core
def test_divided_differences_of_a_line_vanish_and_greville_abscissae_are_ordered():
    g = FA.greville(_knots(8, 3), 3)
    assert len(g) == 8 and (np.diff(g) > 0).all() and g[0] == 0.0 and g[-1] == 1.0
    for order in (1, 2, 3):
        d, w = FA.divided_difference(g, order)
        assert d.shape == (8 - order, 8) and (w > 0).all()
        if order >= 2:
            assert np.allclose(d @ (3.0 * g + 1.0), 0.0, atol=1e-9)
    assert np.allclose(FA.divided_difference(g, 1)[0] @ (3.0 * g + 1.0), 3.0)


def test_curve_fairing_lowers_the_energy_within_the_tolerance_and_keeps_the_ends():
    _base, noisy = _noisy_curve_poles()
    kn = _knots(len(noisy), 3)
    previous = None
    for tol in (0.1, 0.4, 1.5):
        new, info = FA.fair_curve(noisy, kn, 3, tol, 2, 1)
        assert info["max_displacement"] <= tol + 1e-9 and info["energy_after"] < info["energy_before"]
        assert np.allclose(new[0], noisy[0]) and np.allclose(new[-1], noisy[-1])
        if previous is not None:
            assert info["energy_after"] <= previous                                  # a bigger budget smooths at least as much
        previous = info["energy_after"]
    new, _info = FA.fair_curve(noisy, kn, 3, 0.4, 3, 2)                              # tangency kept: two poles at each end
    assert np.allclose(new[:2], noisy[:2]) and np.allclose(new[-2:], noisy[-2:])


def test_a_smooth_curve_is_left_alone_and_too_few_poles_are_refused():
    n = 12
    g = FA.greville(_knots(n, 3), 3)                                                 # a line traversed at constant speed
    line = np.stack([10.0 * g, np.zeros(n), np.zeros(n)], 1)
    new, info = FA.fair_curve(line, _knots(n, 3), 3, 0.5, 2, 1)
    assert np.allclose(new, line, atol=1e-9) and info["energy_before"] < 1e-9
    with pytest.raises(ValueError):
        FA.fair_curve(line[:3], _knots(3, 2), 2, 0.5, 3, 1)


def test_surface_fairing_lowers_the_energy_and_keeps_the_boundary_rings():
    rng = np.random.default_rng(5)
    nu, nv = 12, 10
    X, Y = np.meshgrid(np.linspace(0, 100, nu), np.linspace(0, 80, nv), indexing="ij")
    grid = np.stack([X, Y, 5 * np.sin(X / 30)], 2)
    noisy = grid + rng.normal(0, 0.3, grid.shape)
    ku, kv = _knots(nu, 3), _knots(nv, 3)
    for order in (2, 3):
        new, info = FA.fair_surface(noisy, ku, kv, 3, 3, 0.4, order, 1)
        assert info["max_displacement"] <= 0.4 + 1e-6 and info["energy_after"] < info["energy_before"]
        assert np.allclose(new[0], noisy[0]) and np.allclose(new[-1], noisy[-1])
        assert np.allclose(new[:, 0], noisy[:, 0]) and np.allclose(new[:, -1], noisy[:, -1])
    new, _ = FA.fair_surface(noisy, ku, kv, 3, 3, 0.4, 2, 2)
    assert np.allclose(new[1], noisy[1]) and np.allclose(new[:, -2], noisy[:, -2])   # tangency: two rings fixed
    new, info = FA.fair_surface(noisy, ku, kv, 3, 3, 0.4, 2, 0)
    assert not np.allclose(new[0], noisy[0])                                         # free edges move too
    with pytest.raises(ValueError):
        FA.fair_surface(noisy[:4, :4], _knots(4, 3), _knots(4, 3), 3, 3, 0.4, 2, 2)


# ------------------------------------------------------------------------- features
def _noisy_bspline_curve(doc):
    rng = np.random.default_rng(11)
    pts = [V(x, 8 * np.sin(x / 15.0) + rng.normal(0, 0.15), 0) for x in np.linspace(0, 100, 40)]
    curve = Part.BSplineCurve()
    curve.interpolate(pts)
    return _feat(doc, "C", curve.toShape())


def test_fairing_a_noisy_curve_lowers_the_curvature_variation_within_the_tolerance(doc):
    c = _noisy_bspline_curve(doc)
    f = FO.make_fair_object(doc)
    f.Elements = [(c, ["Edge1"])]
    f.Tolerance = 0.3
    doc.recompute()
    assert f.OperationSuccess, _codes(f)
    d = _report(f)
    item = d["items"][0]
    assert item["kind"] == "Edge" and item["deviation"] <= 0.3 + 1e-3 and item["energy_after"] < item["energy_before"]
    assert item["variation_after"] < item["variation_before"]
    assert f.Shape.Edges and f.Shape.Edges[0].Length == pytest.approx(c.Shape.Edges[0].Length, rel=0.02)
    f.Energy = "Variation de courbure"
    f.Edges = "Position et tangence"
    doc.recompute()
    assert f.OperationSuccess and _report(f)["items"][0]["energy_after"] < _report(f)["items"][0]["energy_before"]


def test_fairing_a_noisy_surface_and_validating_the_inputs(doc):
    rng = np.random.default_rng(2)
    pts = [[V(x * 10, y * 10, 4 * np.sin(x / 3.0) + rng.normal(0, 0.1)) for y in range(9)] for x in range(14)]
    bs = Part.BSplineSurface()
    bs.interpolate(pts)
    face = _feat(doc, "F", bs.toShape())
    f = FO.make_fair_object(doc)
    f.Elements = [(face, ["Face1"])]
    f.Tolerance = 0.2
    doc.recompute()
    assert f.OperationSuccess, _codes(f)
    item = _report(f)["items"][0]
    assert item["kind"] == "Face" and item["deviation"] <= 0.2 + 1e-2 and item["energy_after"] < item["energy_before"]
    assert len(f.Shape.Faces) == 1
    f.Tolerance = 0.0
    doc.recompute()
    assert not f.OperationSuccess and "AS_INPUT_INVALID" in _codes(f)
    g = FO.make_fair_object(doc, "G")
    doc.recompute()
    assert not g.OperationSuccess and "AS_INPUT_MISSING" in _codes(g)


def test_fair_has_a_rhino_icon_and_sits_in_the_nurbs_group():
    import FeatureCatalog as FC
    assert FC.rhino_icon_for_command("AdvancedSurface_Fair") == "fair"
    assert "AdvancedSurface_Fair" in {c for g in FC.layout_groups() if g.label == "Structure NURBS" for c in g.commands}
