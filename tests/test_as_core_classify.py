# -*- coding: utf-8 -*-
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core.classify import AMBIGUOUS, INSIDE, OUTSIDE, classify_point, mesh_ray_crossings  # noqa: E402


def _cube(lo=0.0, hi=10.0):
    v = np.array([[x, y, z] for x in (lo, hi) for y in (lo, hi) for z in (lo, hi)], float)
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tris = []
    for a, b, c, d in quads:
        tris += [[v[a], v[b], v[c]], [v[a], v[c], v[d]]]
    return np.array(tris)


def test_inside_and_outside_cube():
    f = mesh_ray_crossings(_cube())
    assert classify_point([5, 5, 5], f) == INSIDE
    assert classify_point([15, 5, 5], f) == OUTSIDE
    assert classify_point([5, 5, -3], f) == OUTSIDE


def test_vote_survives_a_grazing_ray():
    f = mesh_ray_crossings(_cube())
    calls = {"n": 0}

    def flaky(o, d):
        calls["n"] += 1
        return None if calls["n"] == 1 else f(o, d)
    assert classify_point([5, 5, 5], flaky) == INSIDE


def test_vote_overrules_one_wrong_ray():
    f = mesh_ray_crossings(_cube())
    calls = {"n": 0}

    def liar(o, d):
        calls["n"] += 1
        n = f(o, d)
        return n + 1 if calls["n"] == 2 else n
    assert classify_point([5, 5, 5], liar) == INSIDE


def test_ambiguous_without_enough_votes():
    assert classify_point([0, 0, 0], lambda o, d: None) == AMBIGUOUS


def test_hollow_body_parity():
    f_out, f_in = mesh_ray_crossings(_cube(0, 10)), mesh_ray_crossings(_cube(3, 7))

    def shell(o, d):
        a, b = f_out(o, d), f_in(o, d)
        return None if a is None or b is None else a + b
    assert classify_point([5, 5, 5], shell) == OUTSIDE            # in the cavity
    assert classify_point([1.5, 5, 5], shell) == INSIDE           # in the wall
