# -*- coding: utf-8 -*-
"""AdvancedSurface mathkit: DIRECT global minimisation and circle-tangent (Wilson-Fowler style) spline."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core.mathkit import direct, spline  # noqa: E402


# ----------------------------------------------------------------------- DIRECT
def branin(p):
    x, y = p
    a, b, c, r, s, t = 1.0, 5.1 / (4 * math.pi ** 2), 5.0 / math.pi, 6.0, 10.0, 1.0 / (8 * math.pi)
    return a * (y - b * x * x + c * x - r) ** 2 + s * (1 - t) * math.cos(x) + s


BRANIN_MIN = 0.3978873577


class TestDirect:
    def test_branin_global_minimum(self):
        res = direct.minimize_direct(branin, [-5, 0], [10, 15], max_evals=1500)
        assert res.fx == pytest.approx(BRANIN_MIN, abs=1e-5)
        assert res.evaluations > 0 and res.history[-1] <= res.history[0]

    def test_one_dimensional_multimodal(self):
        f = lambda p: math.sin(5 * p[0]) + 0.1 * (p[0] - 2) ** 2          # noqa: E731
        res = direct.minimize_direct(f, [0], [6], max_evals=400)
        xs = np.linspace(0, 6, 60001)
        ref = min(f([x]) for x in xs[::10])
        assert res.fx <= ref + 1e-6

    def test_sphere_is_found_with_refinement_to_high_precision(self):
        f = lambda p: float(np.sum((p - np.array([0.3, -0.7, 1.1])) ** 2))   # noqa: E731
        res = direct.minimize_direct(f, [-2, -2, -2], [2, 2, 2], max_evals=3000)
        assert res.fx < 1e-9 and np.allclose(res.x, [0.3, -0.7, 1.1], atol=1e-4)

    def test_without_refine_is_less_precise_than_with(self):
        f = lambda p: float(np.sum((p - 0.123456) ** 2))                  # noqa: E731
        a = direct.minimize_direct(f, [-1, -1], [1, 1], max_evals=300, refine=False)
        b = direct.minimize_direct(f, [-1, -1], [1, 1], max_evals=300, refine=True)
        assert b.fx <= a.fx

    def test_result_stays_in_the_box(self):
        res = direct.minimize_direct(lambda p: float(p[0] + p[1]), [1, 2], [3, 5], max_evals=300)
        assert np.all(res.x >= np.array([1, 2]) - 1e-12) and np.all(res.x <= np.array([3, 5]) + 1e-12)
        assert res.fx == pytest.approx(3.0, abs=1e-6)                   # minimum at the lower corner

    def test_budget_is_respected(self):
        calls = [0]

        def f(p):
            calls[0] += 1
            return branin(p)

        res = direct.minimize_direct(f, [-5, 0], [10, 15], max_evals=200, refine=False)
        assert calls[0] == res.evaluations and res.evaluations <= 200 + 2 * 2   # last division may overshoot by one batch

    def test_f_target_stops_early(self):
        res = direct.minimize_direct(branin, [-5, 0], [10, 15], max_evals=5000, f_target=1.0, refine=False)
        assert res.reason == "f_target" and res.fx <= 1.0 and res.evaluations < 200

    def test_deterministic(self):
        a = direct.minimize_direct(branin, [-5, 0], [10, 15], max_evals=400)
        b = direct.minimize_direct(branin, [-5, 0], [10, 15], max_evals=400)
        assert a.fx == b.fx and np.array_equal(a.x, b.x)

    def test_invalid_box(self):
        with pytest.raises(ValueError):
            direct.minimize_direct(branin, [0, 0], [0, 1])
        with pytest.raises(ValueError):
            direct.minimize_direct(branin, [0], [1, 2])

    def test_nelder_mead_respects_bounds(self):
        f = lambda p: float(p[0] ** 2 + (p[1] - 3) ** 2)                  # noqa: E731
        x, fx, _ = direct.nelder_mead(f, np.array([0.5, 0.5]), np.array([0, 0.0]), np.array([1, 1.0]))
        assert np.all(x <= 1.0 + 1e-12) and x[1] == pytest.approx(1.0, abs=1e-6) and x[0] == pytest.approx(0.0, abs=1e-6)


# ----------------------------------------------------------------------- spline
def circle_points(n, r=10.0, a0=0.0, a1=2 * math.pi, closed_dup=False):
    ang = np.linspace(a0, a1, n, endpoint=closed_dup)
    return np.column_stack([r * np.cos(ang), r * np.sin(ang), np.zeros(n)])


class TestSpline:
    def test_circle_tangent_matches_the_exact_tangent(self):
        a, b, c = [circle_points(3, a0=0.0, a1=0.6, closed_dup=True)[i] for i in range(3)]
        t = spline.circle_tangent(a, b, c, "b")
        ang = 0.3
        assert t == pytest.approx([-math.sin(ang), math.cos(ang), 0.0], abs=1e-12)
        assert spline.circle_tangent(a, b, c, "a") == pytest.approx([0.0, 1.0, 0.0], abs=1e-12)
        end = 0.6
        assert spline.circle_tangent(a, b, c, "c") == pytest.approx([-math.sin(end), math.cos(end), 0.0], abs=1e-12)

    def test_collinear_gives_chord(self):
        t = spline.circle_tangent([0, 0, 0], [1, 0, 0], [2, 0, 0])
        assert t == pytest.approx([1, 0, 0])

    def test_open_arc_is_accurate(self):
        pts = circle_points(9, a0=0.0, a1=math.pi, closed_dup=True)
        sp = spline.wilson_fowler(pts)
        s = sp.sample(24)
        # a cubic span of 22.5 deg cannot do better than ~6e-5 of the radius; chord-scaled tangents gave 1.8e-3
        assert np.max(np.abs(np.linalg.norm(s, axis=1) - 10.0)) < 1e-3
        assert sp.spans == 8 and sp.length() == pytest.approx(10.0 * math.pi, rel=1e-4)

    def test_interpolates_nodes_and_is_c1(self):
        rng = np.random.default_rng(3)
        pts = np.cumsum(rng.uniform(1.0, 2.0, (8, 3)), axis=0)
        sp = spline.wilson_fowler(pts)
        for i in range(sp.spans):
            assert sp.evaluate(i, 0.0) == pytest.approx(pts[i])
            assert sp.evaluate(i, 1.0) == pytest.approx(pts[i + 1])
        for i in range(sp.spans - 1):
            d_end, d_next = sp.derivative(i, 1.0), sp.derivative(i + 1, 0.0)
            ta, tb = d_end / np.linalg.norm(d_end), d_next / np.linalg.norm(d_next)
            assert ta == pytest.approx(tb, abs=1e-12)                            # tangent continuity

    def test_closed_spline_is_smooth_at_the_seam(self):
        pts = circle_points(12)
        sp = spline.wilson_fowler(pts, closed=True)
        assert sp.closed and sp.spans == 12
        assert sp.points[0] == pytest.approx(sp.points[-1])
        t_end = sp.derivative(sp.spans - 1, 1.0)
        t_start = sp.derivative(0, 0.0)
        assert (t_end / np.linalg.norm(t_end)) == pytest.approx(t_start / np.linalg.norm(t_start), abs=1e-12)
        r = np.linalg.norm(sp.sample(16)[:, :2], axis=1)
        assert np.max(np.abs(r - 10.0)) < 2e-3

    def test_closed_drops_a_duplicated_last_point(self):
        pts = np.vstack([circle_points(8), circle_points(8)[:1]])
        sp = spline.wilson_fowler(pts, closed=True)
        assert sp.spans == 8

    def test_collinear_points_stay_on_the_line(self):
        pts = [[0, 0, 0], [1, 0, 0], [3, 0, 0], [4, 0, 0]]
        s = spline.wilson_fowler(pts).sample(10)
        assert np.max(np.abs(s[:, 1:])) < 1e-12

    def test_two_points_is_a_straight_segment(self):
        sp = spline.wilson_fowler([[0, 0], [3, 4]])
        assert sp.spans == 1 and sp.points.shape[1] == 2
        assert sp.evaluate(0, 0.5) == pytest.approx([1.5, 2.0])

    def test_imposed_end_tangents(self):
        sp = spline.wilson_fowler([[0, 0], [1, 1], [2, 0]], start_tangent=[0, 1], end_tangent=[0, -1])
        assert sp.tangents[0] == pytest.approx([0, 1]) and sp.tangents[-1] == pytest.approx([0, -1])

    def test_helix_points_give_a_plausible_curve(self):
        t = np.linspace(0, 2 * math.pi, 13)
        pts = np.column_stack([5 * np.cos(t), 5 * np.sin(t), 2 * t])
        sp = spline.wilson_fowler(pts)
        s = sp.sample(20)
        assert np.max(np.abs(np.hypot(s[:, 0], s[:, 1]) - 5.0)) < 5e-3
        assert np.all(np.diff(s[:, 2]) > 0)                                       # z is monotone

    def test_bezier_poles_shape_and_endpoints(self):
        sp = spline.wilson_fowler(circle_points(5, a1=1.0, closed_dup=True))
        b = sp.bezier_poles()
        assert b.shape == (sp.spans, 4, 3)
        assert b[0, 0] == pytest.approx(sp.points[0]) and b[-1, 3] == pytest.approx(sp.points[-1])

    @pytest.mark.parametrize("bad", [[[0, 0, 0]], [[0, 0, 0], [0, 0, 0.0001]], np.zeros((3, 4))])
    def test_invalid_input(self, bad):
        with pytest.raises(ValueError):
            spline.wilson_fowler(bad)

    def test_closed_needs_three_points(self):
        with pytest.raises(ValueError):
            spline.wilson_fowler([[0, 0], [1, 0]], closed=True)

    def test_zero_imposed_tangent_rejected(self):
        with pytest.raises(ValueError):
            spline.wilson_fowler([[0, 0], [1, 0], [2, 1]], start_tangent=[0, 0])
