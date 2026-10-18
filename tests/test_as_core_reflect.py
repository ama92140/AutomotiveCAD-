# -*- coding: utf-8 -*-
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core import reflect as RL  # noqa: E402

R = 10.0


def _sphere():
    pt = lambda u, v: R * np.array([math.cos(v) * math.cos(u), math.cos(v) * math.sin(u), math.sin(v)])      # noqa: E731
    nm = lambda u, v: np.array([math.cos(v) * math.cos(u), math.cos(v) * math.sin(u), math.sin(v)])          # noqa: E731
    lo, hi = np.array([0.0, -1.5]), np.array([2 * math.pi, 1.5])
    return pt, nm, lo, hi


def test_cylindrical_reflect_line_on_a_sphere_is_a_parallel():
    pt, nm, lo, hi = _sphere()
    c = RL.target(60.0, "Normal")                                         # normal makes 60 deg with +z -> latitude asin(cos 60)
    F = RL.field(pt, nm, RL.cylindrical([0, 0, 1]), c)
    br = RL.reflect_curves(F, lo, hi)
    assert len(br) == 1
    v = br[0].points[:, 1]
    assert np.allclose(v, math.asin(c), atol=1e-8)
    assert br[0].points[:, 0].max() - br[0].points[:, 0].min() > 2 * math.pi - 0.7        # runs all the way round


def test_conical_reflect_line_with_angle_90_is_the_silhouette_circle():
    pt, nm, lo, hi = _sphere()
    origin = np.array([0, 0, 2 * R])
    F = RL.field(pt, nm, RL.conical(origin), RL.target(90.0, "Normal"))
    br = RL.reflect_curves(F, lo, hi)
    assert len(br) == 1
    z = np.array([pt(u, v)[2] for u, v in br[0].points])
    assert np.allclose(z, R / 2.0, atol=1e-7)                                # tangent cone from (0, 0, 2R)


def test_tangent_reference_is_the_complementary_angle():
    assert RL.target(30.0, "Tangent") == pytest.approx(RL.target(60.0, "Normal"))
    with pytest.raises(ValueError):
        RL.target(30.0, "Other")


def test_two_distinct_lines_are_both_found_on_a_cylinder():
    pt = lambda u, v: np.array([R * math.cos(u), R * math.sin(u), v])                          # noqa: E731
    nm = lambda u, v: np.array([math.cos(u), math.sin(u), 0.0])                                # noqa: E731
    lo, hi = np.array([0.0, 0.0]), np.array([2 * math.pi, 20.0])
    c = 0.5
    br = RL.reflect_curves(RL.field(pt, nm, RL.cylindrical([1, 0, 0]), c), lo, hi)
    assert len(br) == 2
    us = sorted(float(b.points[:, 0].mean()) for b in br)
    assert us[0] == pytest.approx(math.acos(c), abs=1e-6) and us[1] == pytest.approx(2 * math.pi - math.acos(c), abs=1e-6)
    for b in br:
        assert abs(b.points[:, 1].max() - b.points[:, 1].min() - 20.0) < 1e-6              # full height


def test_no_reflect_line_when_the_angle_is_never_reached():
    pt = lambda u, v: np.array([u, v, 0.0])                                                    # noqa: E731
    nm = lambda u, v: np.array([0.0, 0.0, 1.0])                                                # noqa: E731
    br = RL.reflect_curves(RL.field(pt, nm, RL.cylindrical([0, 0, 1]), 0.3), np.zeros(2), np.full(2, 10.0))
    assert br == []                                                                            # a plane has a single angle


def test_null_direction_is_rejected():
    with pytest.raises(ValueError):
        RL.cylindrical([0, 0, 0])


def test_densify_returns_points_on_the_curve():
    pt, nm, lo, hi = _sphere()
    c = RL.target(60.0)
    F = RL.field(pt, nm, RL.cylindrical([0, 0, 1]), c)
    br = RL.reflect_curves(F, lo, hi)[0]
    dense = RL.densify(F, br.points, 120, lo, hi)
    assert len(dense) == 120
    assert np.allclose(dense[:, 1], math.asin(c), atol=1e-8)
    assert np.all(np.diff(dense[:, 0]) * np.sign(dense[-1, 0] - dense[0, 0]) > 0)          # still ordered along the curve
