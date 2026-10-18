# -*- coding: utf-8 -*-
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core.blendkit import blend_section_g2, curvature_vector, normal_curvature  # noqa: E402


def test_euler_formula_on_cylinder():
    # cylinder R=5: kmax=0 along the axis, kmin=-0.2 around
    ax = [0, 0, 1.0]
    assert normal_curvature(0.0, -0.2, ax, [0, 0, 1]) == pytest.approx(0.0)
    assert normal_curvature(0.0, -0.2, ax, [1, 0, 0]) == pytest.approx(-0.2)
    assert normal_curvature(0.0, -0.2, ax, [1, 0, 1]) == pytest.approx(-0.1)


def test_curvature_vector_points_to_centre_for_inward_sign():
    k = curvature_vector(-0.1, -0.1, [1, 0, 0], [0, 0, 1], [1, 0, 0])      # sphere R=10, outward normal +z
    assert np.allclose(k, [0, 0, -0.1])


def test_section_matches_tangent_and_curvature_at_both_ends():
    p1, p2 = np.array([0.0, 0, 0]), np.array([10.0, 0, 4])
    bt1, bt2 = np.array([1.0, 0, 0]), np.array([-1.0, 0, 0])
    k1, k2 = np.array([0, 0, 0.05]), np.array([0, 0, -0.08])
    b = blend_section_g2(p1, bt1, k1, p2, bt2, k2, 1.0)
    assert np.allclose(b.point(0.0), p1) and np.allclose(b.point(1.0), p2)
    t0, t1 = b.derivative(0.0, 1), b.derivative(1.0, 1)
    assert np.allclose(t0 / np.linalg.norm(t0), bt1)
    assert np.allclose(t1 / np.linalg.norm(t1), -bt2)
    assert np.allclose(b.curvature_vector(0.0), k1, atol=1e-9)
    assert np.allclose(b.curvature_vector(1.0), k2, atol=1e-9)
