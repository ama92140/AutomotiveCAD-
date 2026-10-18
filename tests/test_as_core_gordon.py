# -*- coding: utf-8 -*-
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core import gordon as G  # noqa: E402


def test_weights_are_cardinal_and_partition_unity():
    k = [0.0, 0.3, 0.5, 1.0]
    w = G.natural_spline_weights(k, k)
    assert np.allclose(w, np.eye(4), atol=1e-12)
    x = np.linspace(-0.2, 1.3, 31)
    assert np.allclose(G.natural_spline_weights(k, x).sum(axis=1), 1.0, atol=1e-12)


def test_weights_reproduce_linear_functions_even_outside():
    k = np.array([0.0, 0.2, 0.7, 1.0])
    x = np.linspace(-0.3, 1.4, 25)
    w = G.natural_spline_weights(k, x)
    assert np.allclose(w @ k, x, atol=1e-12)


def test_one_and_two_knots():
    assert np.allclose(G.natural_spline_weights([0.4], [0.0, 1.0]), 1.0)
    assert np.allclose(G.natural_spline_weights([0.0, 1.0], [0.25]), [[0.75, 0.25]])


def test_non_increasing_knots_rejected():
    with pytest.raises(G.NetError):
        G.natural_spline_weights([0.0, 0.0, 1.0], [0.5])


def test_build_net_rejects_crossing_order_mismatch():
    sh = np.array([[0.2, 0.8], [0.8, 0.2]])           # section 1 meets the guides in the opposite order
    gh = np.array([[0.0, 1.0], [0.0, 1.0]])
    with pytest.raises(G.NetError):
        G.build_net(sh, gh)


def _surface(u, v):
    return np.stack([u, v, 0.4 * np.sin(2.0 * u) * np.cos(1.5 * v) + 0.3 * u * v], axis=-1)


def _net(ui, vj):
    def sec(i, f):
        return _surface(np.full_like(f, ui[i]), f)

    def gui(j, f):
        return _surface(f, np.full_like(f, vj[j]))
    return sec, gui


def test_gordon_contains_every_section_and_guide():
    ui, vj = np.array([0.0, 0.35, 1.0]), np.array([0.0, 0.5, 0.8, 1.0])
    sec, gui = _net(ui, vj)
    sh = np.tile(vj, (3, 1))
    gh = np.tile(ui, (4, 1))
    uk, vk, sn, gn = G.build_net(sh, gh)
    us, vs = G.refine(uk, 5), G.refine(vk, 5)
    grid = G.gordon_grid(sec, gui, uk, vk, sn, gn, us, vs)
    assert grid.shape == (len(vs), len(us), 3)
    for i, u in enumerate(ui):                                  # section curves are on the surface
        col = np.argmin(abs(us - u))
        assert np.allclose(grid[:, col, :], _surface(np.full(len(vs), u), vs), atol=1e-12)
    for j, v in enumerate(vj):                                  # guide curves are on the surface
        row = np.argmin(abs(vs - v))
        assert np.allclose(grid[row, :, :], _surface(us, np.full(len(us), v)), atol=1e-12)


def test_gordon_reproduces_bilinear_surfaces_exactly():
    f = lambda u, v: np.stack([u, v, 2 * u * v - u + 3 * v], axis=-1)           # noqa: E731
    ui, vj = np.array([0.0, 0.4, 1.0]), np.array([0.0, 0.6, 1.0])
    sec = lambda i, t: f(np.full_like(t, ui[i]), t)                              # noqa: E731
    gui = lambda j, t: f(t, np.full_like(t, vj[j]))                              # noqa: E731
    uk, vk, sn, gn = G.build_net(np.tile(vj, (3, 1)), np.tile(ui, (3, 1)))
    us, vs = np.linspace(0, 1, 13), np.linspace(0, 1, 11)
    grid = G.gordon_grid(sec, gui, uk, vk, sn, gn, us, vs)
    uu, vv = np.meshgrid(us, vs)
    assert np.allclose(grid, f(uu, vv), atol=1e-12)


def test_single_guide_translates_the_loft():
    # one guide: S = loft(sections) + (guide - loft restricted to the guide's crossings)
    ui = np.array([0.0, 1.0])
    sec = lambda i, t: np.stack([t, np.full_like(t, 0.0), np.full_like(t, ui[i])], axis=-1)           # noqa: E731
    gui = lambda j, t: np.stack([np.full_like(t, 0.5), 5.0 * t, t], axis=-1)                           # noqa: E731
    uk, vk, sn, gn = G.build_net(np.array([[0.5], [0.5]]), np.array([[0.0, 1.0]]))
    us, vs = np.linspace(0, 1, 6), np.linspace(0, 1, 9)
    grid = G.gordon_grid(sec, gui, uk, vk, sn, gn, us, vs)
    # at the guide parameter v = 0.5 the surface passes through the guide
    row = np.argmin(abs(vs - 0.5))
    assert np.allclose(grid[row], gui(0, us), atol=1e-12)
