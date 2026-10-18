# -*- coding: utf-8 -*-
"""AdvancedSurface wireframe constructions (planes, lines, circles): geometry properties + typed errors."""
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
from advanced_surface_core.tolerance import Tolerance  # noqa: E402
from advanced_surface_core.wireframe import construct as C  # noqa: E402


def _raises_invalid(fn, *args, **kw):
    with pytest.raises(AsInputError) as ei:
        fn(*args, **kw)
    assert ei.value.diagnostic.code == "AS_INPUT_INVALID"
    return ei.value


# ---------------------------------------------------------------------- planes
class TestPlanes:
    def test_three_points(self):
        p = C.plane_from_3_points([0, 0, 0], [1, 0, 0], [0, 1, 0])
        assert abs(p.normal[2]) == pytest.approx(1.0) and p.contains([5, 7, 0])

    def test_collinear_and_coincident_points_rejected(self):
        _raises_invalid(C.plane_from_3_points, [0, 0, 0], [1, 0, 0], [2, 0, 0])
        _raises_invalid(C.plane_from_3_points, [0, 0, 0], [0, 0, 0], [0, 0, 0])

    def test_nearly_collinear_below_resolution_is_rejected_above_is_accepted(self):
        _raises_invalid(C.plane_from_3_points, [0, 0, 0], [100, 0, 0], [50, 0.0005, 0])      # height 0.5 um
        C.plane_from_3_points([0, 0, 0], [100, 0, 0], [50, 0.5, 0])

    def test_point_normal_and_equation_agree(self):
        a = C.plane_from_point_normal([0, 0, 3], [0, 0, 5])
        b = C.plane_from_equation(0, 0, 1, -3)
        assert a.normal == pytest.approx(b.normal) and a.signed_distance(b.origin) == pytest.approx(0.0)
        assert a.equation == pytest.approx((0, 0, 1, -3))
        _raises_invalid(C.plane_from_equation, 0, 0, 0, 1)
        _raises_invalid(C.plane_from_point_normal, [0, 0, 0], [0, 0, 0])

    def test_equation_roundtrip_and_distance(self):
        p = C.plane_from_equation(1, 2, 2, -9)               # |n| = 3 -> distance origin = 3
        assert p.signed_distance([0, 0, 0]) == pytest.approx(-3.0)
        a, b, c, d = p.equation
        assert (a * a + b * b + c * c) == pytest.approx(1.0) and d == pytest.approx(-3.0)

    def test_two_lines_intersecting_parallel_skew_and_equal(self):
        x = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        y = C.Line(np.zeros(3), np.array([0, 1.0, 0]))
        assert abs(C.plane_from_2_lines(x, y).normal[2]) == pytest.approx(1.0)
        par = C.Line(np.array([0, 2.0, 0]), np.array([1.0, 0, 0]))
        assert abs(C.plane_from_2_lines(x, par).normal[2]) == pytest.approx(1.0)
        skew = C.Line(np.array([0, 0, 1.0]), np.array([0, 1.0, 0]))
        _raises_invalid(C.plane_from_2_lines, x, skew)
        _raises_invalid(C.plane_from_2_lines, x, x)

    def test_point_line(self):
        ln = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        p = C.plane_from_point_line([0, 3, 0], ln)
        assert p.contains([9, 3, 0]) and p.contains([0, 0, 0])
        _raises_invalid(C.plane_from_point_line, [5, 0, 0], ln)

    def test_offset(self):
        p = C.plane_offset(C.plane_from_point_normal([0, 0, 0], [0, 0, 1]), 2.5)
        assert p.signed_distance([1, 1, 2.5]) == pytest.approx(0.0)

    def test_angle_about_an_axis_in_the_plane(self):
        base = C.plane_from_point_normal([0, 0, 0], [0, 0, 1])
        axis = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        p = C.plane_angle(base, axis, 90.0)
        assert abs(p.normal[1]) == pytest.approx(1.0, abs=1e-12) and p.contains([3, 0, 4])
        p45 = C.plane_angle(base, axis, 45.0)
        assert abs(float(np.dot(p45.normal, base.normal))) == pytest.approx(math.cos(math.radians(45)))
        _raises_invalid(C.plane_angle, base, C.Line(np.zeros(3), np.array([0, 0, 1.0])), 30.0)   # axis not in plane
        _raises_invalid(C.plane_angle, base, C.Line(np.array([0, 0, 1.0]), np.array([1.0, 0, 0])), 30.0)

    def test_mean_plane_and_rms(self):
        rng = np.random.default_rng(1)
        pts = np.column_stack([rng.uniform(-5, 5, 40), rng.uniform(-5, 5, 40), 2.0 + rng.normal(0, 0.01, 40)])
        plane, rms = C.plane_mean(pts)
        assert abs(plane.normal[2]) == pytest.approx(1.0, abs=1e-3) and rms == pytest.approx(0.01, rel=0.4)
        assert plane.signed_distance([0, 0, 2.0]) == pytest.approx(0.0, abs=0.01)
        _raises_invalid(C.plane_mean, [[0, 0, 0], [1, 0, 0], [2, 0, 0]])
        _raises_invalid(C.plane_mean, [[0, 0, 0], [1, 0, 0]])

    def test_basis_is_orthonormal_and_in_plane(self):
        p = C.plane_from_point_normal([1, 2, 3], [1, 1, 1])
        u, v = p.basis()
        assert np.dot(u, v) == pytest.approx(0, abs=1e-12) and np.linalg.norm(u) == pytest.approx(1)
        assert np.dot(u, p.normal) == pytest.approx(0, abs=1e-12) and np.cross(u, v) == pytest.approx(p.normal)

    def test_basis_follows_the_opencascade_default_x_direction(self):
        z = C.Plane(np.zeros(3), np.array([0, 0, 1.0]))
        assert z.basis()[0] == pytest.approx([1, 0, 0]) and z.basis()[1] == pytest.approx([0, 1, 0])
        x = C.Plane(np.zeros(3), np.array([1.0, 0, 0]))
        assert np.cross(x.normal, x.basis()[0]) == pytest.approx(x.basis()[1])
        y = C.Plane(np.zeros(3), np.array([0, 1.0, 0]))
        assert abs(np.dot(y.basis()[0], y.normal)) < 1e-12
        assert C.circle_center_radius([0, 0, 0], [0, 0, 1], 2.0).point_at(0.0) == pytest.approx([2, 0, 0])

    def test_tolerance_scale_changes_collinearity_threshold(self):
        pts = ([0, 0, 0], [100, 0, 0], [50, 0.05, 0])        # 0.05 mm height
        C.plane_from_3_points(*pts)                           # fine at scale 1 (resolution 1e-3)
        _raises_invalid(C.plane_from_3_points, *pts, tol=Tolerance(100.0))   # resolution 0.1 mm


# ----------------------------------------------------------------------- lines
class TestLines:
    def test_point_point_and_point_direction(self):
        ln = C.line_point_point([0, 0, 0], [0, 3, 4])
        assert ln.direction == pytest.approx([0, 0.6, 0.8]) and ln.distance([0, 6, 8]) == pytest.approx(0, abs=1e-12)
        assert C.line_point_direction([1, 1, 1], [0, 0, 7]).direction == pytest.approx([0, 0, 1])
        _raises_invalid(C.line_point_point, [1, 1, 1], [1, 1, 1.0005])
        _raises_invalid(C.line_point_direction, [0, 0, 0], [0, 0, 0])

    def test_projection_and_parameter(self):
        ln = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        assert ln.project([3, 4, 5]) == pytest.approx([3, 0, 0]) and ln.parameter_of([3, 4, 5]) == pytest.approx(3.0)

    def test_angle_in_the_plane_of_reference_and_point(self):
        ref = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        ln = C.line_angle(ref, [0, 5, 0], 90.0)
        assert abs(ln.direction[1]) == pytest.approx(1.0)
        ln30 = C.line_angle(ref, [0, 5, 0], 30.0)
        assert abs(float(np.dot(ln30.direction, ref.direction))) == pytest.approx(math.cos(math.radians(30)))
        assert abs(ln30.direction[2]) < 1e-12                       # stays in the xy plane

    def test_angle_with_explicit_measure_plane(self):
        ref = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        ln = C.line_angle(ref, [0, 0, 0], 90.0, plane_normal=[0, 1, 0])
        assert abs(ln.direction[2]) == pytest.approx(1.0)
        _raises_invalid(C.line_angle, ref, [0, 0, 0], 10.0, plane_normal=[1, 0, 0])   # ref perpendicular to the plane

    def test_bisectors(self):
        l1 = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        l2 = C.Line(np.zeros(3), np.array([0, 1.0, 0]))
        b0, b1 = C.line_bisecting(l1, l2, 0), C.line_bisecting(l1, l2, 1)
        assert abs(float(np.dot(b0.direction, l1.direction))) == pytest.approx(math.cos(math.pi / 4))
        assert float(np.dot(b0.direction, b1.direction)) == pytest.approx(0.0, abs=1e-12)
        _raises_invalid(C.line_bisecting, l1, C.Line(np.array([0, 1.0, 0]), np.array([1.0, 0, 0])))

    def test_normal_to_plane(self):
        p = C.plane_from_point_normal([0, 0, 0], [0, 0, 2])
        assert C.line_normal_to_plane(p, [3, 4, 5]).direction == pytest.approx([0, 0, 1])

    def test_line_line_intersection(self):
        l1 = C.Line(np.array([0, 0, 0.0]), np.array([1.0, 1, 0]) / math.sqrt(2))
        l2 = C.Line(np.array([4, 0, 0.0]), np.array([-1.0, 1, 0]) / math.sqrt(2))
        assert C.line_line_intersection(l1, l2) == pytest.approx([2, 2, 0])
        assert C.line_line_intersection(l1, C.Line(np.array([1, 1, 3.0]), np.array([1.0, 0, 0]))) is None   # skew
        assert C.line_line_intersection(l1, C.Line(np.array([0, 1, 0.0]), l1.direction)) is None            # parallel


# --------------------------------------------------------------------- circles
def _on_circle(c: C.Circle, p, tol=1e-9):
    d = np.asarray(p) - c.center
    return abs(np.linalg.norm(d) - c.radius) < tol and abs(np.dot(d, c.normal)) < tol


class TestCircles:
    def test_center_radius(self):
        c = C.circle_center_radius([1, 2, 3], [0, 0, 1], 5.0)
        assert c.radius == 5.0 and _on_circle(c, c.point_at(1.234))
        _raises_invalid(C.circle_center_radius, [0, 0, 0], [0, 0, 1], 0.0005)

    def test_center_point(self):
        c = C.circle_center_point([0, 0, 0], [3, 4, 7], [0, 0, 1])      # the z offset is ignored (projection)
        assert c.radius == pytest.approx(5.0) and c.angle_of([3, 4, 0]) == pytest.approx(0.0, abs=1e-12)
        _raises_invalid(C.circle_center_point, [0, 0, 0], [0, 0, 9], [0, 0, 1])

    def test_three_points_in_space(self):
        a, b, c = np.array([2.0, 0, 0]), np.array([0, 2.0, 0]), np.array([-2.0, 0, 0])
        circ = C.circle_3_points(a, b, c)
        assert circ.radius == pytest.approx(2.0) and circ.center == pytest.approx([0, 0, 0], abs=1e-12)
        for p in (a, b, c):
            assert _on_circle(circ, p)
        _raises_invalid(C.circle_3_points, [0, 0, 0], [1, 1, 1], [2, 2, 2])

    def test_three_points_in_a_tilted_plane(self):
        rot = np.array([[1, 0, 0], [0, math.cos(0.7), -math.sin(0.7)], [0, math.sin(0.7), math.cos(0.7)]])
        pts = [rot @ np.array(p) + [1, 2, 3] for p in ([3, 0, 0], [0, 3, 0], [-3, 0, 0])]
        circ = C.circle_3_points(*pts)
        assert circ.radius == pytest.approx(3.0) and all(_on_circle(circ, p) for p in pts)

    def test_two_points_radius_both_solutions(self):
        a, b = np.array([-3.0, 0, 0]), np.array([3.0, 0, 0])
        c1 = C.circle_2_points_radius(a, b, 5.0, [0, 0, 1], side=1)
        c2 = C.circle_2_points_radius(a, b, 5.0, [0, 0, 1], side=-1)
        assert _on_circle(c1, a) and _on_circle(c1, b) and _on_circle(c2, a) and _on_circle(c2, b)
        assert c1.center[1] == pytest.approx(-c2.center[1]) and abs(c1.center[1]) == pytest.approx(4.0)
        # diameter case: radius == half chord
        assert abs(C.circle_2_points_radius(a, b, 3.0, [0, 0, 1]).center[1]) < 1e-9
        _raises_invalid(C.circle_2_points_radius, a, b, 2.0, [0, 0, 1])
        _raises_invalid(C.circle_2_points_radius, a, a, 2.0, [0, 0, 1])

    def test_center_axis(self):
        axis = C.Line(np.array([0, 0, 0.0]), np.array([0, 0, 1.0]))
        c = C.circle_center_axis([3, 4, 2], axis)
        assert c.center == pytest.approx([0, 0, 2]) and c.radius == pytest.approx(5.0) and c.normal == pytest.approx([0, 0, 1])
        _raises_invalid(C.circle_center_axis, [0, 0, 9], axis)

    def test_bitangent_two_crossing_lines_four_solutions(self):
        x = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        y = C.Line(np.zeros(3), np.array([0, 1.0, 0]))
        sols = C.circle_bitangent_lines_radius(x, y, 2.0)
        assert len(sols) == 4
        for c in sols:
            assert x.distance(c.center) == pytest.approx(2.0) and y.distance(c.center) == pytest.approx(2.0)
        assert {(round(c.center[0]), round(c.center[1])) for c in sols} == {(2, 2), (2, -2), (-2, 2), (-2, -2)}

    def test_bitangent_oblique_lines(self):
        l1 = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        l2 = C.Line(np.array([0, 0, 0.0]), np.array([1.0, 2.0, 0]) / math.sqrt(5))
        for c in C.circle_bitangent_lines_radius(l1, l2, 1.5):
            assert l1.distance(c.center) == pytest.approx(1.5) and l2.distance(c.center) == pytest.approx(1.5)

    def test_bitangent_parallel_lines(self):
        l1 = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        l2 = C.Line(np.array([0, 4.0, 0]), np.array([1.0, 0, 0]))
        (c,) = C.circle_bitangent_lines_radius(l1, l2, 2.0)
        assert c.center[1] == pytest.approx(2.0) and l1.distance(c.center) == pytest.approx(2.0)
        _raises_invalid(C.circle_bitangent_lines_radius, l1, l2, 1.0)           # gap != 2r

    def test_tritangent_incircle_and_excircles(self):
        # right triangle 3-4-5 with the right angle at the origin
        lx = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        ly = C.Line(np.zeros(3), np.array([0, 1.0, 0]))
        hyp = C.line_point_point([3, 0, 0], [0, 4, 0])
        sols = C.circle_tritangent(lx, ly, hyp)
        assert len(sols) == 4
        radii = sorted(round(c.radius, 9) for c in sols)
        assert radii == pytest.approx(sorted([1.0, 2.0, 3.0, 6.0]))
        for c in sols:
            assert all(l.distance(c.center) == pytest.approx(c.radius, abs=1e-9) for l in (lx, ly, hyp))
        incircle = min(sols, key=lambda c: c.radius)
        assert incircle.center == pytest.approx([1.0, 1.0, 0.0])

    def test_tritangent_rejects_parallels_and_concurrent_lines(self):
        lx = C.Line(np.zeros(3), np.array([1.0, 0, 0]))
        _raises_invalid(C.circle_tritangent, lx, C.Line(np.array([0, 1.0, 0]), np.array([1.0, 0, 0])),
                        C.Line(np.zeros(3), np.array([0, 1.0, 0])))
        _raises_invalid(C.circle_tritangent, lx, C.Line(np.zeros(3), np.array([0, 1.0, 0])),
                        C.Line(np.zeros(3), np.array([1.0, 1, 0]) / math.sqrt(2)))

    def test_point_at_and_angle_of_are_inverse(self):
        c = C.circle_center_radius([1, 1, 1], [1, 2, 3], 4.0)
        for a in (-2.5, 0.0, 0.7, 3.0):
            assert c.angle_of(c.point_at(a)) == pytest.approx(a, abs=1e-12)
        assert c.plane.contains(c.point_at(1.0))
