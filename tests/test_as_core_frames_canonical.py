# -*- coding: utf-8 -*-
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core.canonical import detect_canonical  # noqa: E402
from advanced_surface_core.frames import apply_twist, rotation_minimizing_frames, twist_angle  # noqa: E402


def _curve(fn, n=200, a=0.0, b=1.0):
    u = np.linspace(a, b, n)
    p = np.array([fn(x) for x in u])
    h = 1e-6
    t = np.array([(np.array(fn(x + h)) - np.array(fn(x - h))) / (2 * h) for x in u])
    return p, t / np.linalg.norm(t, axis=1, keepdims=True)


def test_frames_are_orthonormal_and_minimal():
    p, t = _curve(lambda u: (math.cos(3 * u), math.sin(3 * u), 0.7 * u), a=0, b=3)
    fr = rotation_minimizing_frames(p, t)
    for ti, ni in fr:
        assert abs(np.linalg.norm(ni) - 1) < 1e-9 and abs(np.dot(ti, ni)) < 1e-9
    # no rotation about the tangent: the change of N has no component along T x N
    for (t0, n0), (t1, n1) in zip(fr, fr[1:]):
        assert abs(np.dot(n1 - n0, np.cross(t1, n1))) < 5e-4


def test_planar_closed_curve_has_no_holonomy():
    p, t = _curve(lambda u: (5 * math.cos(2 * math.pi * u), 5 * math.sin(2 * math.pi * u), 0.0), n=400)
    fr = rotation_minimizing_frames(p, t)
    assert abs(twist_angle(fr[0], fr[-1])) < 0.1


def test_helix_holonomy_matches_the_closed_form():
    # unit-radius helix, slope c: after one turn the parallel frame is rotated by 2*pi*(1 - 1/sqrt(1+c^2)) of the
    # Frenet frame, i.e. it lags by 2*pi*c^2... checked against the independent solid-angle formula below
    c = 0.5
    p, t = _curve(lambda u: (math.cos(u), math.sin(u), c * u), n=1500, a=0, b=2 * math.pi)
    fr = rotation_minimizing_frames(p, t)
    ang = twist_angle(fr[0], fr[-1])
    # the Frenet normal returns to itself after a turn; the transported frame turns by -2*pi*c/sqrt(1+c^2)
    expected = -math.degrees(2 * math.pi * c / math.sqrt(1 + c * c))
    assert abs(((ang - expected + 180) % 360) - 180) < 0.5


def test_apply_twist_reaches_the_requested_total():
    p = np.array([[0, 0, x] for x in np.linspace(0, 10, 11)], float)
    t = np.tile([0, 0, 1.0], (11, 1))
    fr = rotation_minimizing_frames(p, t, up0=[1, 0, 0])
    tw = apply_twist(fr, p, 90.0)
    assert abs(twist_angle(fr[-1], tw[-1]) - 90.0) < 1e-9
    assert abs(twist_angle(fr[5], tw[5]) - 45.0) < 1e-9
    assert abs(twist_angle(fr[0], tw[0])) < 1e-12


def _grid(f, nu=7, nv=7):
    pts, nrm = [], []
    for u in np.linspace(0.2, 1.2, nu):
        for v in np.linspace(0.3, 1.1, nv):
            p, n = f(u, v)
            pts.append(p)
            nrm.append(n)
    return np.array(pts), np.array(nrm)


def test_detect_plane():
    pts, nrm = _grid(lambda u, v: ((u, v, 2 * u - v + 3), np.array([-2, 1, 1.0]) / math.sqrt(6)))
    c = detect_canonical(pts, nrm)
    assert c is not None and c.kind == "plane"


def test_detect_sphere():
    def f(u, v):
        n = np.array([math.cos(v) * math.cos(u), math.cos(v) * math.sin(u), math.sin(v)])
        return 7.0 * n + [1, 2, 3], n
    c = detect_canonical(*_grid(f))
    assert c.kind == "sphere" and abs(c.params["radius"] - 7.0) < 1e-6
    assert np.allclose(c.params["center"], [1, 2, 3], atol=1e-6)


def test_detect_cylinder():
    def f(u, v):
        n = np.array([math.cos(u), math.sin(u), 0.0])
        return 4.0 * n + [0, 0, 5 * v], n
    c = detect_canonical(*_grid(f))
    assert c.kind == "cylinder" and abs(c.params["radius"] - 4.0) < 1e-6 and abs(abs(c.params["axis"][2]) - 1) < 1e-9


def test_free_form_is_not_canonical():
    def f(u, v):
        p = np.array([u, v, 0.3 * math.sin(3 * u) * math.cos(2 * v)])
        n = np.array([-0.9 * math.cos(3 * u) * math.cos(2 * v), 0.6 * math.sin(3 * u) * math.sin(2 * v), 1.0])
        return p, n / np.linalg.norm(n)
    assert detect_canonical(*_grid(f)) is None


def test_degenerate_input_is_rejected():
    assert detect_canonical(np.zeros((3, 3)), np.ones((3, 3))) is None
