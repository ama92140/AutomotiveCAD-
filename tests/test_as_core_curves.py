# -*- coding: utf-8 -*-
"""AdvancedSurface wireframe curves: conic, helix, spiral, polyline corners, connect curve."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core.diagnostic import AsInputError  # noqa: E402
from advanced_surface_core.wireframe import curves as K  # noqa: E402


def _bad(fn, *a, **k):
    with pytest.raises(AsInputError) as ei:
        fn(*a, **k)
    assert ei.value.diagnostic.code == "AS_INPUT_INVALID"


# ----------------------------------------------------------------------- Bezier
class TestBezier:
    def test_endpoints_and_polynomial_evaluation(self):
        b = K.Bezier(np.array([[0, 0, 0], [1, 2, 0], [3, 2, 0], [4, 0, 0.0]]))
        assert b.degree == 3 and b.point(0) == pytest.approx([0, 0, 0]) and b.point(1) == pytest.approx([4, 0, 0])
        assert b.point(0.5) == pytest.approx([2, 1.5, 0])
        assert b.derivative(0) == pytest.approx(3 * np.array([1, 2, 0.0]))

    def test_rational_derivatives_are_exact(self):
        w = math.sqrt(2) / 2
        b = K.Bezier(np.array([[1, 0, 0], [1, 1, 0], [0, 1, 0.0]]), np.array([1, w, 1]))
        # derivative of the quarter circle at its ends: |C'(0)| = 2 w (|P1 - P0|) / 1 = sqrt(2)
        assert b.derivative(0.0) == pytest.approx([0, 2 * w, 0], abs=1e-12)
        assert b.derivative(1.0) == pytest.approx([-2 * w, 0, 0], abs=1e-12)
        h = 1e-6
        num2 = (b.derivative(0.5 + h) - b.derivative(0.5 - h)) / (2 * h)
        assert b.derivative(0.5, 2) == pytest.approx(num2, abs=1e-5)
        with pytest.raises(ValueError):
            b.derivative(0.5, 3)

    def test_straight_line_has_zero_curvature(self):
        b = K.Bezier(np.array([[0, 0, 0], [1, 1, 0.0]]))
        assert b.degree == 1 and np.linalg.norm(b.curvature_vector(0.5)) == pytest.approx(0)
        assert b.tangent(0.3) == pytest.approx(np.array([1, 1, 0]) / math.sqrt(2))

    def test_rational_quarter_circle_is_exact(self):
        w = math.sqrt(2) / 2
        b = K.Bezier(np.array([[1, 0, 0], [1, 1, 0], [0, 1, 0.0]]), np.array([1, w, 1]))
        for u in np.linspace(0, 1, 9):
            assert np.linalg.norm(b.point(u)) == pytest.approx(1.0, abs=1e-12)
        assert np.linalg.norm(b.curvature_vector(0.5)) == pytest.approx(1.0, abs=1e-3)


# ------------------------------------------------------------------------ conic
class TestConic:
    def test_parabola_when_rho_is_half(self):
        arc, kind = K.conic_from_tangents([0, 0, 0], [1, 1, 0], [2, 0, 0], [1, -1, 0], rho=0.5)
        assert kind == K.ConicKind.PARABOLA and arc.weights[1] == pytest.approx(1.0)
        assert arc.poles[1] == pytest.approx([1, 1, 0])
        assert arc.point(0.5) == pytest.approx([1, 0.5, 0])

    def test_circle_is_recovered_with_the_right_weight(self):
        # quarter circle: P0=(1,0), P2=(0,1), tangents (0,1) and (-1,0); the exact weight is sqrt(2)/2
        rho = (math.sqrt(2) / 2) / (1 + math.sqrt(2) / 2)
        arc, kind = K.conic_from_tangents([1, 0, 0], [0, 1, 0], [0, 1, 0], [-1, 0, 0], rho=rho)
        assert kind == K.ConicKind.ELLIPSE
        r = np.linalg.norm(arc.sample(33), axis=1)
        assert r.max() - r.min() < 1e-12 and r[0] == pytest.approx(1.0)

    def test_hyperbola_when_rho_above_half(self):
        _arc, kind = K.conic_from_tangents([0, 0, 0], [1, 1, 0], [2, 0, 0], [1, -1, 0], rho=0.7)
        assert kind == K.ConicKind.HYPERBOLA

    def test_end_tangents_are_respected(self):
        arc, _ = K.conic_from_tangents([0, 0, 0], [1, 1, 0], [2, 0, 0], [1, -1, 0], rho=0.4)
        assert arc.tangent(0.0) == pytest.approx(np.array([1, 1, 0]) / math.sqrt(2), abs=1e-6)
        assert arc.tangent(1.0) == pytest.approx(np.array([1, -1, 0]) / math.sqrt(2), abs=1e-6)

    def test_passing_point_roundtrip(self):
        ref, _ = K.conic_from_tangents([0, 0, 0], [1, 1, 0], [2, 0, 0], [1, -1, 0], rho=0.35)
        through = ref.point(0.37)
        arc, kind = K.conic_from_passing_point([0, 0, 0], [1, 1, 0], [2, 0, 0], [1, -1, 0], through)
        assert arc.weights[1] == pytest.approx(ref.weights[1], rel=1e-9) and kind == K.ConicKind.ELLIPSE

    def test_invalid_configurations(self):
        _bad(K.conic_from_tangents, [0, 0, 0], [1, 1, 0], [2, 0, 0], [1, -1, 0], rho=1.0)
        _bad(K.conic_from_tangents, [0, 0, 0], [1, 0, 0], [2, 1, 0], [1, 0, 0])          # parallel tangents
        _bad(K.conic_from_tangents, [0, 0, 0], [1, 0, 0], [2, 1, 1.0], [0, 0, 1])        # skew tangents
        _bad(K.conic_from_tangents, [0, 0, 0], [-1, -1, 0], [2, 0, 0], [1, -1, 0])       # vertex behind P0
        _bad(K.conic_from_tangents, [1, 1, 1], [1, 0, 0], [1, 1, 1.0004], [0, 0, 1])     # coincident ends
        _bad(K.conic_from_passing_point, [0, 0, 0], [1, 1, 0], [2, 0, 0], [1, -1, 0], [1, 0.5, 3.0])   # off plane
        _bad(K.conic_from_passing_point, [0, 0, 0], [1, 1, 0], [2, 0, 0], [1, -1, 0], [5, 5, 0])       # outside triangle


# ------------------------------------------------------------- helix and spiral
class TestHelixSpiral:
    def test_helix_geometry(self):
        pts = K.helix_points(5.0, 2.0, 10.0)
        assert pts[0] == pytest.approx([5, 0, 0]) and pts[-1][2] == pytest.approx(10.0)
        assert np.allclose(np.hypot(pts[:, 0], pts[:, 1]), 5.0)
        turns = 10.0 / 2.0
        ang = np.unwrap(np.arctan2(pts[:, 1], pts[:, 0]))
        assert ang[-1] - ang[0] == pytest.approx(2 * math.pi * turns, abs=1e-9)
        assert np.all(np.diff(pts[:, 2]) > 0)

    def test_helix_left_handed_and_taper(self):
        left = K.helix_points(5.0, 2.0, 4.0, left_handed=True)
        ang = np.unwrap(np.arctan2(left[:, 1], left[:, 0]))
        assert ang[-1] < ang[0]
        tap = K.helix_points(5.0, 2.0, 10.0, taper_deg=10.0)
        assert np.hypot(*tap[-1][:2]) == pytest.approx(5.0 + 10.0 * math.tan(math.radians(10)), rel=1e-9)

    def test_helix_invalid(self):
        _bad(K.helix_points, 0.0, 2.0, 10.0)
        _bad(K.helix_points, 5.0, 0.0, 10.0)
        _bad(K.helix_points, 5.0, 2.0, 10.0, taper_deg=95)
        _bad(K.helix_points, 5.0, 2.0, 10.0, taper_deg=-80)          # radius reaches zero

    def test_spiral_radius_is_linear_in_angle(self):
        pts = K.spiral_points(2.0, 12.0, 3.0)
        r = np.hypot(pts[:, 0], pts[:, 1])
        assert r[0] == pytest.approx(2.0) and r[-1] == pytest.approx(12.0)
        assert np.all(np.diff(r) > 0) and np.allclose(pts[:, 2], 0)
        ang = np.unwrap(np.arctan2(pts[:, 1], pts[:, 0]))
        assert ang[-1] - ang[0] == pytest.approx(2 * math.pi * 3.0, abs=1e-9)

    def test_spiral_clockwise_and_invalid(self):
        pts = K.spiral_points(1.0, 5.0, 1.0, clockwise=True)
        assert np.unwrap(np.arctan2(pts[:, 1], pts[:, 0]))[-1] < 0
        _bad(K.spiral_points, 3.0, 3.0, 2.0)
        _bad(K.spiral_points, 1.0, 3.0, 0.0)


# ---------------------------------------------------------------------- polyline
class TestPolyline:
    def test_square_corner_radius(self):
        out = K.polyline_with_corners([[0, 0, 0], [10, 0, 0], [10, 10, 0]], [0, 2.0, 0])
        kinds = [o[0] for o in out]
        assert kinds == ["line", "arc", "line"]
        _k, a, b = out[0]
        assert b == pytest.approx([8, 0, 0])
        _k, t1, mid, t2 = out[1]
        assert t1 == pytest.approx([8, 0, 0]) and t2 == pytest.approx([10, 2, 0])
        assert mid == pytest.approx([10 - 2 + 2 * math.cos(math.pi / 4), 2 - 2 * math.sin(math.pi / 4), 0])
        assert out[2][1] == pytest.approx([10, 2, 0])

    def test_arc_is_tangent_to_both_segments(self):
        out = K.polyline_with_corners([[0, 0, 0], [10, 0, 0], [14, 7, 0]], [0, 3.0, 0])
        _k, t1, mid, t2 = out[1]
        centre = np.array([(t1 + t2) / 2])                     # chord midpoint, only used to get a reference
        # centre = intersection of the normals at t1 and t2
        from advanced_surface_core.wireframe.construct import circle_3_points
        c = circle_3_points(t1, mid, t2)
        assert c.radius == pytest.approx(3.0)
        d1 = np.array([1.0, 0, 0])
        assert abs(np.dot(c.center - t1, d1)) < 1e-9                               # radius ⟂ first segment at t1
        d2 = np.array([4.0, 7.0, 0]) / math.hypot(4, 7)
        assert abs(np.dot(c.center - t2, d2)) < 1e-9

    def test_closed_polyline_rounds_all_corners(self):
        out = K.polyline_with_corners([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]], [1, 1, 1, 1], closed=True)
        assert [o[0] for o in out].count("arc") == 4 and [o[0] for o in out].count("line") == 4

    def test_sharp_vertices_and_straight_angles_make_no_arc(self):
        out = K.polyline_with_corners([[0, 0, 0], [5, 0, 0], [10, 0, 0]], [0, 3.0, 0])
        assert [o[0] for o in out] == ["line", "line"] or len(out) == 2

    def test_radius_too_large_is_rejected(self):
        _bad(K.polyline_with_corners, [[0, 0, 0], [10, 0, 0], [10, 10, 0]], [0, 20.0, 0])
        _bad(K.polyline_with_corners, [[0, 0, 0], [4, 0, 0], [4, 4, 0], [0, 4, 0]], [0, 3.0, 3.0, 0])   # shared segment

    def test_invalid_vertices(self):
        _bad(K.polyline_with_corners, [[0, 0, 0]])
        _bad(K.polyline_with_corners, [[0, 0, 0], [0, 0, 0.0005]])
        _bad(K.polyline_with_corners, [[0, 0, 0], [1, 0, 0]], closed=True)


# ----------------------------------------------------------------------- connect
class TestConnect:
    P0, P1 = np.array([0.0, 0, 0]), np.array([10.0, 0, 0])

    def test_g0_is_a_line(self):
        c = K.connect_curve(self.P0, [0, 1, 0], self.P1, [0, 1, 0], continuity="G0")
        assert c.degree == 1 and c.point(0.5) == pytest.approx([5, 0, 0])

    def test_g1_matches_end_tangents_and_tension_scales_the_pull(self):
        t0, t1 = np.array([0, 1.0, 0]), np.array([0, 1.0, 0])
        c = K.connect_curve(self.P0, t0, self.P1, t1, continuity="G1")
        assert c.degree == 3 and c.tangent(0) == pytest.approx(t0) and c.tangent(1) == pytest.approx(t1)
        soft = K.connect_curve(self.P0, t0, self.P1, t1, tension0=0.2, tension1=0.2)
        hard = K.connect_curve(self.P0, t0, self.P1, t1, tension0=2.0, tension1=2.0)
        assert max(soft.sample()[:, 1]) < max(c.sample()[:, 1]) < max(hard.sample()[:, 1])

    def test_g2_matches_end_curvature_vectors(self):
        k0 = np.array([0, 0.1, 0.0])            # curvature 0.1 toward +y at the start
        k1 = np.array([0, -0.2, 0.0])
        c = K.connect_curve(self.P0, [1, 0, 0], self.P1, [1, 0, 0], continuity="G2", curvature0=k0, curvature1=k1)
        assert c.degree == 5
        assert c.tangent(0) == pytest.approx([1, 0, 0]) and c.tangent(1) == pytest.approx([1, 0, 0])
        assert c.curvature_vector(0.0) == pytest.approx(k0, abs=1e-9)
        assert c.curvature_vector(1.0) == pytest.approx(k1, abs=1e-9)

    def test_g2_of_a_circle_arc_reproduces_the_circle_curvature(self):
        r = 5.0
        p0 = np.array([r, 0, 0.0])
        p1 = np.array([r * math.cos(0.8), r * math.sin(0.8), 0.0])
        t0 = np.array([0, 1.0, 0])
        t1 = np.array([-math.sin(0.8), math.cos(0.8), 0.0])
        k0 = -p0 / r ** 2
        k1 = -p1 / r ** 2
        c = K.connect_curve(p0, t0, p1, t1, continuity="G2", curvature0=k0, curvature1=k1)
        assert np.linalg.norm(c.curvature_vector(0.0)) == pytest.approx(1 / r, rel=1e-6)
        radii = np.linalg.norm(c.sample(41), axis=1)
        assert np.max(np.abs(radii - r)) < 5e-3

    def test_invalid(self):
        _bad(K.connect_curve, self.P0, [1, 0, 0], self.P0, [1, 0, 0])
        _bad(K.connect_curve, self.P0, [1, 0, 0], self.P1, [1, 0, 0], continuity="G5")
        _bad(K.connect_curve, self.P0, [0, 0, 0], self.P1, [1, 0, 0])
        _bad(K.connect_curve, self.P0, [1, 0, 0], self.P1, [1, 0, 0], tension0=0.0)
