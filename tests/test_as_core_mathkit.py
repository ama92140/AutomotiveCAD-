# -*- coding: utf-8 -*-
"""AdvancedSurface mathkit: 1-D roots, adaptive integration, implicit branch tracing."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core.mathkit import implicit, integration, solvex  # noqa: E402
from advanced_surface_core.tolerance import Tolerance  # noqa: E402


# ----------------------------------------------------------------------- solvex
class TestSolveX:
    def test_polynomial_roots_in_interval(self):
        # (x-1)(x-2)(x+3) = x^3 - 7x + 6
        roots = solvex.polynomial_roots([6, -7, 0, 1], -5, 5)
        assert roots == pytest.approx([-3, 1, 2], abs=1e-9)
        assert solvex.polynomial_roots([6, -7, 0, 1], 1.5, 5) == pytest.approx([2], abs=1e-9)

    def test_polynomial_ignores_complex_and_constants(self):
        assert solvex.polynomial_roots([1, 0, 1], -10, 10) == []        # x^2 + 1
        assert solvex.polynomial_roots([3], -1, 1) == []
        assert solvex.polynomial_roots([0, 0, 0], -1, 1) == []

    def test_trigonometric_closed_form(self):
        # cos x - 0.5 = 0 on [0, 2pi] -> pi/3, 5pi/3
        r = solvex.trigonometric_roots(1.0, 0.0, -0.5, 0, 2 * math.pi)
        assert r == pytest.approx([math.pi / 3, 5 * math.pi / 3], abs=1e-9)
        assert solvex.trigonometric_roots(1, 0, 2, 0, 10) == []         # |c| > amplitude
        assert solvex.trigonometric_roots(0, 0, 1, 0, 10) == []

    def test_trigonometric_general_phase(self):
        a, b, c = 2.0, -1.5, 0.3
        for x in solvex.trigonometric_roots(a, b, c, -7, 7):
            assert abs(a * math.cos(x) + b * math.sin(x) + c) < 1e-9

    @pytest.mark.parametrize("method", ["newton", "dichotomy", "adaptive"])
    def test_all_roots_of_a_wiggly_function(self, method):
        f = lambda x: math.sin(3 * x)                                   # noqa: E731
        roots = solvex.solve_roots(f, 0.1, 3.0, method=method, samples=128)
        expected = [k * math.pi / 3 for k in (1, 2, 3, 4, 5, 6, 7, 8, 9) if 0.1 <= k * math.pi / 3 <= 3.0]
        assert roots == pytest.approx(expected, abs=1e-6)

    def test_monotone_single_root(self):
        r = solvex.solve_roots(lambda x: x ** 3 - 2, 0, 3, method="monotone")
        assert r == pytest.approx([2 ** (1 / 3)], abs=1e-9)
        assert solvex.solve_roots(lambda x: x ** 3 + 2, 0, 3, method="monotone") == []

    def test_no_root(self):
        assert solvex.solve_roots(lambda x: x * x + 1, -3, 3) == []

    def test_double_root_without_sign_change_is_found_by_adaptive_only(self):
        f = lambda x: (x - 0.3) ** 2                                    # noqa: E731
        got = solvex.solve_roots(f, 0, 1, method="adaptive", samples=64)
        assert len(got) == 1 and got[0] == pytest.approx(0.3, abs=1e-5)
        assert solvex.solve_roots(f, 0, 1, method="newton", samples=64) == []

    def test_root_on_grid_point_and_endpoints(self):
        assert solvex.solve_roots(lambda x: x, -1, 1, samples=64) == pytest.approx([0.0], abs=1e-12)
        assert solvex.solve_roots(lambda x: x - 1, 0, 1) == pytest.approx([1.0], abs=1e-9)

    def test_reversed_interval_is_normalised(self):
        assert solvex.solve_roots(lambda x: x - 0.5, 1, 0) == pytest.approx([0.5], abs=1e-9)

    def test_newton_bracketed_never_leaves_bracket(self):
        # f' vanishes at the start midpoint: pure Newton would diverge
        f = lambda x: x ** 3 - x - 1                                    # noqa: E731
        df = lambda x: 3 * x * x - 1                                    # noqa: E731
        r = solvex.newton_bracketed(f, df, 1.0, 2.0, 1e-12)
        assert r == pytest.approx(1.324717957244746, abs=1e-9)
        assert solvex.newton_bracketed(f, df, 2.0, 3.0, 1e-12) is None

    def test_bisect_requires_a_bracket(self):
        with pytest.raises(ValueError):
            solvex.bisect(lambda x: x * x + 1, -1, 1, 1e-9)

    def test_unknown_method(self):
        with pytest.raises(ValueError):
            solvex.solve_roots(lambda x: x, -1, 1, method="secant")


# ------------------------------------------------------------------ integration
class TestIntegration:
    @pytest.mark.parametrize("rule", sorted(integration.RULES))
    def test_sine_integral(self, rule):
        r = integration.integrate(math.sin, 0, math.pi, rule=rule, tol=1e-12)
        assert float(r) == pytest.approx(2.0, abs=1e-10)
        assert r.evaluations > 0 and r.error >= 0

    @pytest.mark.parametrize("rule", sorted(integration.RULES))
    def test_polynomial_is_integrated_exactly(self, rule):
        r = integration.integrate(lambda x: 3 * x ** 4 - 2 * x + 1, -1, 2, rule=rule, tol=1e-12)
        assert float(r) == pytest.approx((2 ** 5 + 1) * 3 / 5 - (4 - 1) + 3, abs=1e-9)

    def test_gaussian(self):
        r = integration.integrate(lambda x: math.exp(-x * x), -3, 3, rule="romberg9", tol=1e-12)
        assert float(r) == pytest.approx(math.sqrt(math.pi) * math.erf(3), abs=1e-10)

    def test_reversed_bounds_change_sign_and_empty_interval_is_zero(self):
        assert float(integration.integrate(math.cos, 1, 0)) == pytest.approx(-math.sin(1), abs=1e-9)
        assert float(integration.integrate(math.cos, 2, 2)) == 0.0

    def test_min_depth_forces_subdivision(self):
        shallow = integration.integrate(lambda x: x, 0, 1, rule="lagrange3", min_depth=0)
        deep = integration.integrate(lambda x: x, 0, 1, rule="lagrange3", min_depth=4)
        assert shallow.depth == 0 and deep.depth >= 4 and deep.evaluations > shallow.evaluations

    def test_max_depth_bounds_work_on_a_kink(self):
        f = lambda x: abs(x - 1.0 / 3.0)                                # noqa: E731
        r = integration.integrate(f, 0, 1, rule="lagrange3", tol=1e-9, max_depth=10)
        assert r.depth <= 10
        assert float(r) == pytest.approx((1 / 3) ** 2 / 2 + (2 / 3) ** 2 / 2, abs=1e-5)

    def test_unknown_rule(self):
        with pytest.raises(ValueError):
            integration.integrate(math.sin, 0, 1, rule="gauss")

    def test_clenshaw_curtis_weights(self):
        w = integration._cc_weights(6)
        assert w.sum() == pytest.approx(2.0)
        assert w[0] == pytest.approx(w[-1]) and np.all(w > 0)


# --------------------------------------------------------------------- implicit
def _on(F, pts, tol=1e-8):
    return max(np.linalg.norm(np.atleast_1d(F(p))) for p in pts) < tol


class TestImplicit:
    def test_circle_is_closed(self):
        F = lambda p: np.array([p[0] ** 2 + p[1] ** 2 - 1.0])           # noqa: E731
        b = implicit.trace_branch(F, [1.0, 0.0], [-2, -2], [2, 2])
        assert b.closed and b.end_reason == "closed"
        assert np.allclose(b.points[0], b.points[-1])
        assert _on(F, b.points)
        # covers the whole circle: every sampled angle is near some point
        ang = np.arctan2(b.points[:, 1], b.points[:, 0])
        assert np.max(np.diff(np.sort(ang))) < 0.15

    def test_line_ends_on_both_borders(self):
        F = lambda p: np.array([p[1] - 0.5])                            # noqa: E731
        b = implicit.trace_branch(F, [0.3, 0.5], [-2, -2], [2, 2])
        assert not b.closed and {b.start_reason, b.end_reason} == {"border"}
        xs = sorted([b.points[0][0], b.points[-1][0]])
        assert xs == pytest.approx([-2.0, 2.0], abs=1e-8)
        assert _on(F, b.points)

    def test_hyperbola_arc_stays_in_the_box(self):
        F = lambda p: np.array([p[0] * p[1] - 1.0])                     # noqa: E731
        b = implicit.trace_branch(F, [1.0, 1.0], [0.25, 0.25], [4, 4])
        assert not b.closed and _on(F, b.points)
        assert np.all(b.points >= 0.25 - 1e-9) and np.all(b.points <= 4 + 1e-9)
        ends = sorted([tuple(np.round(b.points[0], 6)), tuple(np.round(b.points[-1], 6))])
        assert ends == [(0.25, 4.0), (4.0, 0.25)]

    def test_sphere_plane_intersection_is_a_closed_circle_in_3d(self):
        F = lambda p: np.array([p @ p - 4.0, p[0] + p[1] + p[2] - 1.0])  # noqa: E731
        # a point on both: choose by solving a simple case
        n = np.array([1.0, 1.0, 1.0]) / math.sqrt(3)
        c = n * (1.0 / math.sqrt(3))                                    # plane point closest to origin
        r = math.sqrt(4.0 - c @ c)
        u = np.cross(n, [0, 0, 1.0])
        u /= np.linalg.norm(u)
        x0 = c + r * u
        b = implicit.trace_branch(F, x0, [-3, -3, -3], [3, 3, 3])
        assert b.closed and _on(F, b.points)
        radii = np.linalg.norm(b.points - c, axis=1)
        assert np.allclose(radii, r, atol=1e-7)

    def test_step_never_exceeds_the_cgm_maximum(self):
        F = lambda p: np.array([p[1]])                                  # noqa: E731  (the x axis)
        lo, hi = np.array([-10.0, -1.0]), np.array([10.0, 1.0])
        b = implicit.trace_branch(F, [0.0, 0.0], lo, hi)
        steps = np.linalg.norm(np.diff(b.points, axis=0), axis=1)
        assert steps.max() <= implicit.MAX_STEP_FACTOR * 20.0 * (1 + 1e-9)

    def test_start_far_from_solution_is_rejected(self):
        F = lambda p: np.array([p[0] ** 2 + p[1] ** 2 - 1.0])           # noqa: E731
        with pytest.raises(ValueError):
            implicit.trace_branch(F, [0.0, 0.0], [-2, -2], [2, 2])       # gradient is zero at the origin

    def test_singular_point_is_reported_not_crashed(self):
        # lemniscate-like crossing x^2 - y^2 = 0: the Jacobian vanishes at the origin
        F = lambda p: np.array([p[0] ** 2 - p[1] ** 2])                 # noqa: E731
        b = implicit.trace_branch(F, [1.0, 1.0], [-2, -2], [2, 2])
        assert "singular" in (b.start_reason, b.end_reason) or b.end_reason in ("border", "step_underflow")
        assert _on(F, b.points, 1e-6)

    def test_shape_mismatch(self):
        with pytest.raises(ValueError):
            implicit.trace_branch(lambda p: np.array([p[0]]), [0.0], [-1, -1], [1, 1])

    def test_scale_changes_resolution_not_geometry(self):
        F = lambda p: np.array([p[0] ** 2 + p[1] ** 2 - 100.0])         # noqa: E731
        b = implicit.trace_branch(F, [10.0, 0.0], [-20, -20], [20, 20], tol=Tolerance(10.0))
        assert b.closed and _on(F, b.points, 1e-6)

    def test_null_tangent_orientation_follows_previous(self):
        J = np.array([[0.0, 1.0]])
        t, s = implicit.null_tangent(J, prev=np.array([-1.0, 0.0]))
        assert t == pytest.approx([-1.0, 0.0]) and s == pytest.approx(1.0)

    def test_numerical_jacobian_matches_analytic(self):
        F = lambda p: np.array([p[0] ** 2 + p[1], math.sin(p[0]) * p[1]])   # noqa: E731
        p = np.array([0.7, -0.4])
        J = implicit.numerical_jacobian(F, p)
        exact = np.array([[2 * p[0], 1.0], [math.cos(p[0]) * p[1], math.sin(p[0])]])
        assert np.allclose(J, exact, atol=1e-6)
