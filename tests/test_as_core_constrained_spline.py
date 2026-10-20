# -*- coding: utf-8 -*-
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core import constrained_spline as CS  # noqa: E402


def _arc_points(n=6, r=10.0, span=math.pi):
    a = np.linspace(0, span, n)
    return np.stack([r * np.cos(a), r * np.sin(a), 0 * a], axis=1)


def test_unconstrained_nodes_match_a_cubic_spline_through_the_points():
    pts = _arc_points()
    nodes = CS.cubic_nodes(pts)
    dense = CS.sample(CS.constrained_nodes(pts), 30)
    assert np.allclose(dense[::30][:len(pts)], pts, atol=1e-12)                        # passes through every point
    # on a circular arc the cubic spline stays within a hair of the circle
    assert np.max(np.abs(np.linalg.norm(dense, axis=1) - 10.0)) < 0.05
    assert nodes.t[0] == 0.0 and np.all(np.diff(nodes.t) > 0)


def test_tangent_constraint_sets_direction_and_scales_the_speed_with_tension():
    pts = _arc_points()
    base = CS.cubic_nodes(pts)
    cn = CS.constrained_nodes(pts, tangents=[None, None, (0, 1, 0), None, None, None], tensions=[1, 1, 2.0, 1, 1, 1])
    assert np.allclose(cn.v[2] / np.linalg.norm(cn.v[2]), [0, 1, 0])
    assert np.linalg.norm(cn.v[2]) == pytest.approx(2.0 * np.linalg.norm(base.v[2]))
    assert np.allclose(cn.v[0], base.v[0])                                                # other nodes untouched


def test_curvature_constraint_is_met_exactly():
    pts = _arc_points()
    cn = CS.constrained_nodes(pts, tangents=[None, (0, 1, 0), None, None, None, None], curvature_dirs=[None, (-1, 0, 0), None, None, None, None],
                              radii=[None, 5.0, None, None, None, None])
    assert CS.curvature_at_node(cn, 1) == pytest.approx(1.0 / 5.0, rel=1e-9)
    u = cn.v[1] / np.linalg.norm(cn.v[1])
    normal = cn.a[1] - np.dot(cn.a[1], u) * u
    assert np.allclose(normal / np.linalg.norm(normal), [-1, 0, 0], atol=1e-9)             # towards the requested side


def test_curvature_direction_is_projected_perpendicular_to_the_tangent():
    pts = _arc_points()
    cn = CS.constrained_nodes(pts, tangents=[None, (0, 1, 0), None, None, None, None], curvature_dirs=[None, (-1, 3, 0), None, None, None, None],
                              radii=[None, 8.0, None, None, None, None])
    u = cn.v[1] / np.linalg.norm(cn.v[1])
    normal = cn.a[1] - np.dot(cn.a[1], u) * u
    assert np.allclose(normal / np.linalg.norm(normal), [-1, 0, 0], atol=1e-9)


def test_curve_is_c2_across_a_constrained_node_and_honours_it_on_both_sides():
    pts = _arc_points()
    cn = CS.constrained_nodes(pts, tangents=[None, None, (0, 1, 0), None, None, None], tensions=[1, 1, 1.5, 1, 1, 1])
    for side in (1, -1):                                                                  # last point of the left span / first of the right span
        i = 2
        span = i - 1 if side == 1 else i
        h = cn.t[span + 1] - cn.t[span]
        s = np.array([1.0 if side == 1 else 0.0])
        _p, d1, d2 = CS.hermite5(cn.p[span], cn.v[span], cn.a[span], cn.p[span + 1], cn.v[span + 1], cn.a[span + 1], h, s)
        assert np.allclose(d1[0], cn.v[i]) and np.allclose(d2[0], cn.a[i])


def test_closed_spline_is_periodic():
    t = np.linspace(0, 2 * math.pi, 7)[:-1]
    pts = np.stack([10 * np.cos(t), 10 * np.sin(t), 0 * t], axis=1)
    nodes = CS.constrained_nodes(pts, closed=True)
    dense = CS.sample(nodes, 20)
    assert np.allclose(dense[0], dense[-1], atol=1e-12)
    assert np.allclose(nodes.v[0], nodes.v[-1]) and np.allclose(nodes.a[0], nodes.a[-1])
    assert np.max(np.abs(np.linalg.norm(dense, axis=1) - 10.0)) < 0.05


def test_end_directions_become_tangents_of_the_end_points():
    pts = _arc_points()
    cn = CS.constrained_nodes(pts, start_direction=(1, 0, 0), end_direction=(0, 1, 0))
    assert np.allclose(cn.v[0] / np.linalg.norm(cn.v[0]), [1, 0, 0]) and np.allclose(cn.v[-1] / np.linalg.norm(cn.v[-1]), [0, 1, 0])


@pytest.mark.parametrize("kwargs,message", [
    (dict(radii=[None, 5.0, None, None, None, None]), "needs a tangent"),
    (dict(tangents=[None, (0, 0, 0), None, None, None, None]), "null tangent"),
    (dict(tangents=[None, (0, 1, 0), None, None, None, None], tensions=[1, -1, 1, 1, 1, 1]), "tension must be positive"),
    (dict(tangents=[None, (0, 1, 0), None, None, None, None], radii=[None, -2.0, None, None, None, None]), "radius must be positive"),
    (dict(tangents=[None, None]), "entries"),
])
def test_invalid_constraints_are_reported(kwargs, message):
    with pytest.raises(CS.SplineError, match=message):
        CS.constrained_nodes(_arc_points(), **kwargs)


def test_curvature_direction_parallel_to_the_tangent_falls_back_to_the_natural_normal():
    pts = _arc_points()
    cn = CS.constrained_nodes(pts, tangents=[None, (0, 1, 0), None, None, None, None], curvature_dirs=[None, (0, 5, 0), None, None, None, None],
                              radii=[None, 8.0, None, None, None, None])
    assert CS.curvature_at_node(cn, 1) == pytest.approx(1 / 8.0, rel=1e-9)


def test_curvature_on_straight_points_has_no_direction_and_is_refused():
    line = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0.0]])
    with pytest.raises(CS.SplineError, match="parallel to the tangent"):
        CS.constrained_nodes(line, tangents=[None, (1, 0, 0), None, None], radii=[None, 5.0, None, None])


def test_degenerate_point_sets_are_rejected():
    with pytest.raises(CS.SplineError):
        CS.cubic_nodes([[0, 0, 0]])
    with pytest.raises(CS.SplineError):
        CS.cubic_nodes([[0, 0, 0], [1, 0, 0], [1, 0, 0]])
    with pytest.raises(CS.SplineError):
        CS.cubic_nodes([[0, 0, 0], [1, 0, 0]], closed=True)
