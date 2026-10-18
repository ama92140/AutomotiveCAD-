# -*- coding: utf-8 -*-
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core import analysis as A  # noqa: E402


def test_circle_comb_statistics():
    t = np.linspace(0, 2 * math.pi, 50, endpoint=False)
    pts = 10.0 * np.stack([np.cos(t), np.sin(t), 0 * t], axis=1)
    kvec = -0.1 * np.stack([np.cos(t), np.sin(t), 0 * t], axis=1)            # towards the centre, |k| = 1/R
    s = A.curve_stats(kvec)
    assert abs(s.max_curvature - 0.1) < 1e-12 and abs(s.min_radius - 10.0) < 1e-9 and s.inflections == 0
    hairs = A.comb_hairs(pts, kvec, scale=20.0)
    for (p, e), q in zip(hairs, pts):
        assert np.allclose(p, q) and abs(np.linalg.norm(e) - (10.0 + 2.0)) < 1e-9        # hairs point outward, 20 * 0.1


def test_inflection_is_counted_and_straight_segments_are_ignored():
    k = np.array([[0, 1.0, 0], [0, 0.5, 0], [0, 0, 0], [0, -0.5, 0], [0, -1.0, 0], [0, -0.4, 0], [0, 0.4, 0]])
    assert A.curve_stats(k).inflections == 2
    assert A.curve_stats(np.zeros((5, 3))).min_radius == math.inf


def test_auto_scale_gives_the_requested_longest_hair():
    k = np.array([[0.2, 0, 0], [0, 0.05, 0]])
    assert abs(A.auto_scale(k, 8.0) * 0.2 - 8.0) < 1e-12
    assert A.auto_scale(np.zeros((3, 3)), 5.0) == 0.0


def _sample(t, gap=0.0, ang=0.0, ka=(0, 0, 0.1), kb=(0, 0, 0.1), dka=(0, 0, 0), dkb=(0, 0, 0)):
    na = np.array([0.0, 0.0, 1.0])
    nb = np.array([math.sin(math.radians(ang)), 0.0, math.cos(math.radians(ang))])
    return A.ContinuitySample(t, gap, na, nb, np.array(ka, float), np.array(kb, float), np.array(dka, float), np.array(dkb, float))


@pytest.mark.parametrize("kwargs,expected", [
    (dict(gap=0.5), "NONE"),
    (dict(ang=3.0), "G0"),
    (dict(kb=(0, 0, 0.2)), "G1"),
    (dict(dka=(0, 0, 0.2), dkb=(0, 0, 0.2)), "G2"),            # same sign slopes: the curvature kinks across the edge
    (dict(dka=(0, 0, 0.2), dkb=(0, 0, -0.2)), "G3"),           # opposite slopes: smooth continuation
])
def test_continuity_levels(kwargs, expected):
    r = A.continuity_report([_sample(0.0, **kwargs), _sample(0.5, **kwargs), _sample(1.0, **kwargs)])
    assert r.achieved == expected


def test_worst_position_is_reported():
    ok, bad = _sample(0.2), _sample(0.7, ang=2.0)
    r = A.continuity_report([ok, bad, _sample(0.9)])
    assert r.worst_t["angle"] == 0.7 and r.achieved == "G0" and abs(r.angle_max_deg - 2.0) < 1e-9


def test_missing_curvature_stops_at_g1():
    s = A.ContinuitySample(0.0, 0.0, np.array([0, 0, 1.0]), np.array([0, 0, 1.0]), None, None)
    assert A.continuity_report([s, s]).achieved == "G1"


def test_empty_samples_rejected():
    with pytest.raises(ValueError):
        A.continuity_report([])


def test_normal_curvature_vector_matches_euler():
    v = A.normal_curvature_vector(0.0, -0.2, [0, 0, 1], [1, 0, 0], [1, 0, 1])
    assert np.allclose(v, [-0.1, 0, 0])


def test_color_scale_endpoints():
    assert A.color_scale(0.0, 1.0) == (0.0, 1.0, 0.0)
    assert A.color_scale(1.0, 1.0) == (1.0, 0.0, 0.0)
    assert A.color_scale(5.0, 1.0) == (1.0, 0.0, 0.0) and A.color_scale(1.0, 0.0) == (0.0, 1.0, 0.0)


def test_draft_angle_and_summary():
    assert A.draft_angle_deg([1, 0, 0], [0, 0, 1]) == pytest.approx(0.0)
    assert A.draft_angle_deg([0, 0, 1], [0, 0, 1]) == pytest.approx(90.0)
    tilted = [math.sin(math.radians(5.0)), 0, math.sin(math.radians(5.0))]            # not unit: normalised inside
    assert A.draft_angle_deg([math.cos(math.radians(5)), 0, math.sin(math.radians(5))], [0, 0, 1]) == pytest.approx(5.0)
    s = A.draft_summary([0.0, 5.0, -2.0, 10.0], weights=[1, 1, 2, 4], minimum=3.0)
    assert s["under_fraction"] == pytest.approx(3.0 / 8.0) and s["min_deg"] == -2.0 and tilted


def test_surface_curvature_summary_of_a_sphere_and_a_cylinder():
    sph = A.surface_curvature_summary([-0.1, -0.1], [-0.1, -0.1])
    assert sph["gauss_max"] == pytest.approx(0.01) and sph["developable_fraction"] == 0.0
    cyl = A.surface_curvature_summary([0.0, 0.0], [-0.2, -0.2])
    assert cyl["developable_fraction"] == 1.0 and cyl["mean_min"] == pytest.approx(-0.1)
