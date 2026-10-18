# -*- coding: utf-8 -*-
"""Flattening of a triangulated surface by least-squares conformal maps (LSCM, Levy et al. 2002).

CATIA's Unfold minimises the distortion of a non-developable surface (``CATFlattener``); LSCM is the standard
angle-preserving parametrisation. A developable surface (cylinder, cone, ruled with constant normal) maps with
zero distortion, which is what Develop relies on. The scale is fixed so that total area is preserved.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

try:                                     # scipy is optional: dense normal equations are used without it
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import lsqr
except Exception:                        # pragma: no cover - environment dependent
    coo_matrix = None
    lsqr = None


class FlattenError(ValueError):
    """The mesh cannot be flattened (degenerate, disconnected or too small)."""


@dataclass
class Flattened:
    uv: np.ndarray                 # (n, 2) planar coordinates
    triangles: np.ndarray          # (m, 3) vertex indices
    area_ratio: np.ndarray         # per triangle: planar area / 3D area
    angle_error: np.ndarray        # per triangle: max |planar angle - 3D angle| in degrees

    @property
    def max_area_distortion(self) -> float:
        return float(np.max(np.abs(self.area_ratio - 1.0)))

    @property
    def mean_area_distortion(self) -> float:
        return float(np.mean(np.abs(self.area_ratio - 1.0)))

    @property
    def max_angle_error(self) -> float:
        return float(np.max(self.angle_error))


def _local_frames(v: np.ndarray, t: np.ndarray):
    """Triangle corners in their own plane: (m, 3, 2) coordinates and (m,) areas."""
    p0, p1, p2 = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    e1 = p1 - p0
    l1 = np.linalg.norm(e1, axis=1)
    if np.any(l1 < 1e-14):
        raise FlattenError("degenerate triangle (zero-length edge)")
    ex = e1 / l1[:, None]
    n = np.cross(e1, p2 - p0)
    area2 = np.linalg.norm(n, axis=1)
    if np.any(area2 < 1e-14):
        raise FlattenError("degenerate triangle (zero area)")
    ey = np.cross(n / area2[:, None], ex)
    loc = np.zeros((len(t), 3, 2))
    loc[:, 1, 0] = l1
    loc[:, 2, 0] = np.einsum("ij,ij->i", p2 - p0, ex)
    loc[:, 2, 1] = np.einsum("ij,ij->i", p2 - p0, ey)
    return loc, area2 / 2.0


def _triangle_angles(p: np.ndarray) -> np.ndarray:
    """Interior angles (m, 3) of triangles given as (m, 3, d) corner coordinates."""
    out = np.zeros((len(p), 3))
    for k in range(3):
        a, b, c = p[:, k], p[:, (k + 1) % 3], p[:, (k + 2) % 3]
        u, w = b - a, c - a
        cosang = np.einsum("ij,ij->i", u, w) / (np.linalg.norm(u, axis=1) * np.linalg.norm(w, axis=1))
        out[:, k] = np.arccos(np.clip(cosang, -1.0, 1.0))
    return out


def flatten_lscm(vertices, triangles, pins: tuple[int, int] | None = None) -> Flattened:
    v = np.asarray(vertices, float)
    t = np.asarray(triangles, int)
    n, m = len(v), len(t)
    if m < 1 or n < 3:
        raise FlattenError("mesh too small")
    loc, area = _local_frames(v, t)
    s = 1.0 / np.sqrt(2.0 * area)
    # complex weights W_j = (x_{j+2} - x_{j+1}) + i (y_{j+2} - y_{j+1}), condition sum_j W_j z_j = 0
    w = np.zeros((m, 3), complex)
    for j in range(3):
        a, b = loc[:, (j + 1) % 3], loc[:, (j + 2) % 3]
        w[:, j] = ((b[:, 0] - a[:, 0]) + 1j * (b[:, 1] - a[:, 1])) * s

    if pins is None:                                       # two far-apart vertices that belong to the mesh
        used = np.unique(t)
        i0 = int(used[0])
        i1 = int(used[np.argmax(np.linalg.norm(v[used] - v[i0], axis=1))])
        i0 = int(used[np.argmax(np.linalg.norm(v[used] - v[i1], axis=1))])
    else:
        i0, i1 = pins
    d = float(np.linalg.norm(v[i1] - v[i0]))
    if d < 1e-12:
        raise FlattenError("pinned vertices coincide")
    fixed = {i0: (0.0, 0.0), i1: (d, 0.0)}
    free = [i for i in range(n) if i not in fixed]
    col = {i: k for k, i in enumerate(free)}

    rows, cols, vals, rhs = [], [], [], np.zeros(2 * m)
    for f in range(m):
        for j in range(3):
            vi = int(t[f, j])
            wr, wi = w[f, j].real, w[f, j].imag
            # real row: Re(W z) = wr*u - wi*v ; imaginary row: Im(W z) = wi*u + wr*v
            if vi in fixed:
                fu, fv = fixed[vi]
                rhs[2 * f] -= wr * fu - wi * fv
                rhs[2 * f + 1] -= wi * fu + wr * fv
            else:
                k = col[vi]
                rows += [2 * f, 2 * f, 2 * f + 1, 2 * f + 1]
                cols += [k, len(free) + k, k, len(free) + k]
                vals += [wr, -wi, wi, wr]
    nf = len(free)
    if coo_matrix is not None:
        a = coo_matrix((vals, (rows, cols)), shape=(2 * m, 2 * nf)).tocsr()
        sol = lsqr(a, rhs, atol=1e-12, btol=1e-12, iter_lim=20000)[0]
    else:
        if nf > 1500:
            raise FlattenError("mesh too large for the dense solver (install scipy)")
        a = np.zeros((2 * m, 2 * nf))
        a[rows, cols] = vals
        sol = np.linalg.lstsq(a, rhs, rcond=None)[0]
    uv = np.zeros((n, 2))
    for i, (fu, fv) in fixed.items():
        uv[i] = (fu, fv)
    for i in free:
        uv[i] = (sol[col[i]], sol[nf + col[i]])

    # global scale from total area, keep orientation (flip if the map mirrors the mesh)
    tri2 = uv[t]
    area2d = 0.5 * ((tri2[:, 1, 0] - tri2[:, 0, 0]) * (tri2[:, 2, 1] - tri2[:, 0, 1])
                    - (tri2[:, 2, 0] - tri2[:, 0, 0]) * (tri2[:, 1, 1] - tri2[:, 0, 1]))
    if np.sum(area2d) < 0:
        uv[:, 1] *= -1.0
        area2d = -area2d
    total2d = float(np.sum(np.abs(area2d)))
    if total2d < 1e-14:
        raise FlattenError("flattening collapsed to zero area")
    uv *= np.sqrt(float(np.sum(area)) / total2d)
    tri2 = uv[t]
    area2d = np.abs(0.5 * ((tri2[:, 1, 0] - tri2[:, 0, 0]) * (tri2[:, 2, 1] - tri2[:, 0, 1])
                           - (tri2[:, 2, 0] - tri2[:, 0, 0]) * (tri2[:, 1, 1] - tri2[:, 0, 1])))
    ang3 = _triangle_angles(v[t])
    ang2 = _triangle_angles(tri2)
    return Flattened(uv, t, area2d / area, np.degrees(np.max(np.abs(ang3 - ang2), axis=1)))


def boundary_loops(triangles) -> list[list[int]]:
    """Ordered vertex loops of the free boundary (edges used by exactly one triangle)."""
    count: dict[tuple[int, int], int] = {}
    directed: dict[int, list[int]] = {}
    for a, b, c in np.asarray(triangles, int):
        for p, q in ((a, b), (b, c), (c, a)):
            key = (min(p, q), max(p, q))
            count[key] = count.get(key, 0) + 1
    for a, b, c in np.asarray(triangles, int):
        for p, q in ((a, b), (b, c), (c, a)):
            if count[(min(p, q), max(p, q))] == 1:
                directed.setdefault(int(p), []).append(int(q))
    loops, seen = [], set()
    for start in list(directed):
        if start in seen:
            continue
        loop, cur = [start], start
        seen.add(start)
        while True:
            nxt = [q for q in directed.get(cur, []) if q not in seen or q == start]
            if not nxt:
                break
            cur = nxt[0]
            if cur == start:
                break
            loop.append(cur)
            seen.add(cur)
        if len(loop) >= 3:
            loops.append(loop)
    return loops
