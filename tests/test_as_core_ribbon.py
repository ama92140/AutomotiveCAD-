# -*- coding: utf-8 -*-
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core import ribbon as R  # noqa: E402


def _planes(theta_deg):
    """Floor (z = 0, normal +z) and a wall through the y axis tilted so that the dihedral angle is theta."""
    th = math.radians(theta_deg)
    e = np.array([math.cos(th), 0.0, math.sin(th)])                  # wall direction in the xz plane
    n_wall = np.array([math.sin(th), 0.0, -math.cos(th)])            # normal pointing into the wedge
    s1 = lambda u, v: np.array([u, v, 0.0])                          # noqa: E731
    n1 = lambda u, v: np.array([0.0, 0.0, 1.0])                      # noqa: E731
    s2 = lambda u, v: u * e + np.array([0.0, v, 0.0])                # noqa: E731
    n2 = lambda u, v: n_wall                                         # noqa: E731
    return s1, n1, s2, n2


@pytest.mark.parametrize("theta", [90.0, 60.0, 120.0])
def test_ribbon_between_two_planes_matches_the_closed_form(theta):
    r = 3.0
    s1, n1, s2, n2 = _planes(theta)
    F = R.rolling_ball_system(s1, n1, s2, n2, r)
    lo, hi = np.array([0.0, 0.0, 0.0, 0.0]), np.array([20.0, 20.0, 20.0, 20.0])
    th = math.radians(theta)
    d = r / math.tan(th / 2.0)                                       # contact distance from the edge
    x0 = R.pick_start(F, [[d + 0.4, 5.0, d - 0.3, 5.5]], lo, hi, lambda x: s1(x[0], x[1]) + r * n1(x[0], x[1]))
    assert x0 is not None
    br = R.trace_ribbon(F, x0, lo, hi)
    assert len(br) >= 3 and abs(br.points[0][1] - br.points[-1][1]) > 19.0       # runs the whole edge (y 0 -> 20)
    for x in br.points[::max(1, len(br.points) // 6)]:
        assert abs(x[0] - d) < 1e-6 and abs(x[2] - d) < 1e-6                     # contact points at distance d
        assert abs(x[1] - x[3]) < 1e-6


def test_sections_are_arcs_of_the_requested_radius():
    r = 3.0
    s1, n1, s2, n2 = _planes(90.0)
    F = R.rolling_ball_system(s1, n1, s2, n2, r)
    lo, hi = np.zeros(4), np.full(4, 20.0)
    x0 = R.pick_start(F, [[3.5, 5.0, 2.7, 5.4]], lo, hi, lambda x: s1(x[0], x[1]) + r * n1(x[0], x[1]))
    br = R.trace_ribbon(F, x0, lo, hi)
    secs = R.sections(br.points, s1, s2, n1, n2, r, 1.0, 9)
    assert len(secs) == 9
    for p1, m, p2, c in secs:
        assert np.allclose(c[[0, 2]], [3.0, 3.0], atol=1e-6)
        for q in (p1, m, p2):
            assert abs(np.linalg.norm(q - c) - r) < 1e-6
        assert np.allclose(p1[2], 0.0, atol=1e-9) and np.allclose(p2[0], 0.0, atol=1e-9)


def test_help_point_selects_between_solutions():
    r = 3.0
    s1, n1, s2, n2 = _planes(90.0)
    F = R.rolling_ball_system(s1, n1, s2, n2, r)
    lo, hi = np.zeros(4), np.full(4, 20.0)
    centre = lambda x: s1(x[0], x[1]) + r * n1(x[0], x[1])                      # noqa: E731
    guesses = [[3.5, 2.0, 2.7, 2.0], [3.5, 15.0, 2.7, 15.0]]
    near_low = R.pick_start(F, guesses, lo, hi, centre, help_point=[3, 1, 3])
    near_high = R.pick_start(F, guesses, lo, hi, centre, help_point=[3, 18, 3])
    assert near_low[1] < near_high[1]


def test_no_solution_when_the_ball_cannot_touch_both():
    s1, n1, s2, n2 = _planes(90.0)
    F = R.rolling_ball_system(s1, n1, s2, n2, 3.0, sign1=-1.0)                  # centre below the floor: no contact
    lo, hi = np.zeros(4), np.full(4, 20.0)
    assert R.pick_start(F, [[3.0, 5.0, 3.0, 5.0]], lo, hi, lambda x: x[:3]) is None


def test_degenerate_section_is_reported():
    with pytest.raises(ValueError):
        R.arc_mid([0, 0, 0], [2, 0, 0], [1, 0, 0], 1.0)
