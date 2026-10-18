# -*- coding: utf-8 -*-
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core import gso as G  # noqa: E402


def _square():
    return np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]])


def test_smoothstep_is_c2_at_the_ends():
    h = 1e-4
    assert G.smoothstep5(0.0) == 0.0 and G.smoothstep5(1.0) == 1.0
    assert abs(G.smoothstep5(h)) < 1e-10 and abs(1 - G.smoothstep5(1 - h)) < 1e-10        # flat start/end
    assert G.smoothstep5(0.5) == pytest.approx(0.5)


def test_point_in_polygon_and_distance():
    pts = np.array([[5.0, 5.0], [11.0, 5.0], [0.5, 9.5], [-1.0, -1.0]])
    assert list(G.points_in_polygon(pts, _square())) == [True, False, True, False]
    d = G.distance_to_polygon(pts, _square())
    assert d[0] == pytest.approx(5.0) and d[1] == pytest.approx(1.0) and d[2] == pytest.approx(0.5)


def test_bump_peaks_in_the_middle_and_vanishes_outside():
    pts = np.array([[5.0, 5.0], [1.0, 5.0], [0.0, 5.0], [20.0, 5.0]])
    w = G.bump_weights(pts, _square())
    assert w[0] == pytest.approx(1.0, abs=1e-6) and 0.0 < w[1] < 1.0 and w[2] == 0.0 and w[3] == 0.0
    # monotone towards the centre
    line = np.stack([np.linspace(0, 5, 20), np.full(20, 5.0)], axis=1)
    assert np.all(np.diff(G.bump_weights(line, _square())) >= -1e-12)


def test_bump_has_zero_slope_at_the_boundary():
    eps = 1e-3
    near = G.bump_weights(np.array([[eps, 5.0]]), _square())[0]
    assert near < 1e-8                                    # quintic: starts as t^3


def test_degenerate_zone_is_rejected():
    with pytest.raises(ValueError):
        G.bump_weights(np.array([[0.0, 0.0]]), np.array([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]]))


def _cloud(n=12, seed=3):
    return np.random.default_rng(seed).uniform(-10, 10, (n, 3))


def test_rbf_interpolates_the_control_pairs():
    s = _cloud()
    t = s + np.random.default_rng(4).uniform(-1, 1, s.shape)
    d = G.RBFDeformation(s, t)
    assert np.allclose(d.apply(s), t, atol=1e-8)


def test_rbf_reproduces_affine_maps_everywhere():
    s = _cloud(10)
    a = np.array([[1.1, 0.2, 0.0], [0.0, 0.9, 0.1], [0.05, 0.0, 1.2]])
    t = s @ a.T + [1.0, -2.0, 0.5]
    d = G.RBFDeformation(s, t)
    probe = np.random.default_rng(9).uniform(-15, 15, (30, 3))
    assert np.allclose(d.apply(probe), probe @ a.T + [1.0, -2.0, 0.5], atol=1e-6)


def test_rbf_identity_when_nothing_moves():
    s = _cloud()
    d = G.RBFDeformation(s, s)
    probe = np.random.default_rng(1).uniform(-10, 10, (10, 3))
    assert np.allclose(d.apply(probe), probe, atol=1e-9)


def test_rbf_single_pull_is_smooth_and_decays_relative_to_the_pull():
    s = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10], [10, 10, 10.0]])
    t = s.copy()
    t[0] += [0, 0, 2.0]
    d = G.RBFDeformation(s, t)
    near = np.linalg.norm(d.displacement(np.array([[0.3, 0, 0]])))
    far = np.linalg.norm(d.displacement(np.array([[10.0, 10.0, 10.0]])))
    assert near > 1.5 and far < 1e-6 + 1e-9           # the pinned far corner stays where it is


def test_rbf_rejects_bad_input():
    with pytest.raises(ValueError):
        G.RBFDeformation(_cloud(3), _cloud(3))
    coplanar = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0], [2, 2, 0.0]])
    with pytest.raises(ValueError):
        G.RBFDeformation(coplanar, coplanar)
    dup = np.vstack([_cloud(5), _cloud(5)[:1]])
    with pytest.raises(ValueError):
        G.RBFDeformation(dup, dup)
    with pytest.raises(ValueError):
        G.RBFDeformation(_cloud(6), _cloud(5))


def test_uv_normalisation_round_trip():
    rng = (2.0, 6.0, -1.0, 3.0)
    a, b = G.normalise_uv(4.0, 1.0, rng)
    assert (a, b) == (0.5, 0.5) and G.denormalise_uv(a, b, rng) == (4.0, 1.0)


def test_coupling_map_aligns_the_pairs():
    m1, m2 = G.coupling_map([0.3], [0.6])
    s = 0.5 * (0.3 + 0.6)
    assert m1(s) == pytest.approx(0.3) and m2(s) == pytest.approx(0.6)
    assert m1(0.0) == 0.0 and m2(1.0) == 1.0
    with pytest.raises(ValueError):
        G.coupling_map([0.6, 0.3], [0.2, 0.8])
