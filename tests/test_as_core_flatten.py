# -*- coding: utf-8 -*-
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core import flatten as FL  # noqa: E402


def _grid_mesh(fn, nu, nv, u0, u1, v0, v1):
    us, vs = np.linspace(u0, u1, nu), np.linspace(v0, v1, nv)
    verts = np.array([fn(u, v) for v in vs for u in us], float)
    tris = []
    for j in range(nv - 1):
        for i in range(nu - 1):
            a, b, c, d = j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i
            tris += [[a, b, c], [a, c, d]]
    return verts, np.array(tris)


def test_plane_maps_to_itself_up_to_a_rigid_motion():
    v, t = _grid_mesh(lambda u, w: (u, w, 0.3 * u + 0.1 * w), 6, 5, 0, 5, 0, 4)
    r = FL.flatten_lscm(v, t)
    assert r.max_area_distortion < 1e-6 and r.max_angle_error < 1e-4
    d3 = np.linalg.norm(v[3] - v[17])
    d2 = np.linalg.norm(r.uv[3] - r.uv[17])
    assert abs(d3 - d2) < 1e-6


def test_cylinder_is_developable_with_negligible_distortion():
    R, ang, h = 10.0, math.radians(120.0), 6.0
    v, t = _grid_mesh(lambda u, w: (R * math.cos(u), R * math.sin(u), w), 25, 8, 0, ang, 0, h)
    r = FL.flatten_lscm(v, t)
    assert r.max_area_distortion < 5e-3 and r.max_angle_error < 0.5
    # pairwise distances equal those of the exact unrolling (R*u, w), whatever the rigid motion
    exact = np.array([(R * (math.atan2(p[1], p[0]) % (2 * math.pi)), p[2]) for p in v])
    for i, j in ((0, 24), (0, 191), (24, 168), (50, 120)):
        assert abs(np.linalg.norm(r.uv[i] - r.uv[j]) - np.linalg.norm(exact[i] - exact[j])) < 0.05


def test_sphere_cap_is_not_developable_and_reports_distortion():
    R = 10.0
    v, t = _grid_mesh(lambda u, w: (R * math.sin(w) * math.cos(u), R * math.sin(w) * math.sin(u), R * math.cos(w)),
                      16, 8, 0, math.radians(90), 0.2, 1.0)
    r = FL.flatten_lscm(v, t)
    assert r.max_area_distortion > 0.01          # a sphere cannot be flattened without stretching
    assert r.max_angle_error < 15.0              # but LSCM keeps angles reasonably (conformal)


def test_total_area_is_preserved():
    R, ang, h = 5.0, math.radians(90.0), 4.0
    v, t = _grid_mesh(lambda u, w: (R * math.cos(u), R * math.sin(u), w), 15, 6, 0, ang, 0, h)
    r = FL.flatten_lscm(v, t)
    a3 = 0.5 * np.linalg.norm(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]), axis=1).sum()
    a2 = (r.area_ratio * 0.5 * np.linalg.norm(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]), axis=1)).sum()
    assert abs(a2 - a3) / a3 < 5e-3


def test_boundary_loop_of_a_grid_is_its_perimeter():
    v, t = _grid_mesh(lambda u, w: (u, w, 0.0), 5, 4, 0, 4, 0, 3)
    loops = FL.boundary_loops(t)
    assert len(loops) == 1 and len(loops[0]) == 2 * (4 + 3)


def test_degenerate_input_is_reported():
    with pytest.raises(FL.FlattenError):
        FL.flatten_lscm([[0, 0, 0], [1, 0, 0], [2, 0, 0]], [[0, 1, 2]])
    with pytest.raises(FL.FlattenError):
        FL.flatten_lscm([[0, 0, 0], [1, 0, 0]], [])
