# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface core — statistiques d'écarts entre un nuage de points et des surfaces (contrôle de qualité de rétro-ingénierie)

Aucune dépendance à FreeCAD : numpy (et scipy.spatial quand il est présent, sinon une recherche par blocs).

Les écarts sont des distances (non signées ou signées selon la normale de la surface la plus proche) ; ``statistics`` donne le
nombre de points, la moyenne, la médiane, l'écart type, le minimum, le maximum, la valeur efficace, le 95e centile et les parts de
« bons » points (écart <= bon) et de « mauvais » points (écart >= mauvais).
"""

from typing import Dict, Sequence, Tuple

import numpy as np

try:                                                    # pragma: no cover - depends on the installation
    from scipy.spatial import cKDTree as _KDTree
except Exception:                                       # pragma: no cover
    _KDTree = None


def nearest(points: np.ndarray, targets: np.ndarray, chunk: int = 512) -> Tuple[np.ndarray, np.ndarray]:
    """(distance, index) of the nearest ``targets`` row of every row of ``points`` (KD-tree when scipy is available)."""
    pts, tgt = np.asarray(points, float), np.asarray(targets, float)
    if _KDTree is not None:
        d, i = _KDTree(tgt).query(pts)
        return np.asarray(d, float), np.asarray(i, int)
    dist, idx = np.empty(len(pts)), np.empty(len(pts), dtype=int)
    for start in range(0, len(pts), chunk):
        block = pts[start:start + chunk]
        d2 = np.sum((block[:, None, :] - tgt[None, :, :]) ** 2, axis=2)
        k = np.argmin(d2, axis=1)
        idx[start:start + chunk] = k
        dist[start:start + chunk] = np.sqrt(d2[np.arange(len(block)), k])
    return dist, idx


def signed_distance(points: np.ndarray, closest: np.ndarray, normals: np.ndarray, distance: np.ndarray) -> np.ndarray:
    """Distances with the sign of (point - closest point) . normal (positive on the side the normal points to)."""
    side = np.sum((np.asarray(points, float) - np.asarray(closest, float)) * np.asarray(normals, float), axis=1)
    return np.where(side < 0.0, -np.asarray(distance, float), np.asarray(distance, float))


def statistics(values: Sequence[float], good: float, bad: float) -> Dict[str, float]:
    """Summary of the deviations (signed or not): count, mean, median, std, min, max, rms, p95 of |value|, shares of good and bad."""
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return {"count": 0}
    a = np.abs(v)
    return {"count": int(v.size), "mean": float(v.mean()), "median": float(np.median(v)), "std": float(v.std()), "min": float(v.min()),
            "max": float(v.max()), "rms": float(np.sqrt(np.mean(v * v))), "p95": float(np.percentile(a, 95)),
            "max_abs": float(a.max()), "good": float(np.mean(a <= good)), "bad": float(np.mean(a >= bad))}


def closest_on_triangles(p: np.ndarray, a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Closest point of each triangle (a, b, c) to the matching point of ``p`` (all (n, 3)); Ericson, Real-Time Collision Detection 5.1.5."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = np.sum(ab * ap, 1), np.sum(ac * ap, 1)
    bp = p - b
    d3, d4 = np.sum(ab * bp, 1), np.sum(ac * bp, 1)
    cp = p - c
    d5, d6 = np.sum(ab * cp, 1), np.sum(ac * cp, 1)
    vc, vb, va = d1 * d4 - d3 * d2, d5 * d2 - d1 * d6, d3 * d6 - d5 * d4
    out = np.zeros_like(p, dtype=float)
    done = np.zeros(len(p), bool)

    def assign(mask, value):
        m = mask & ~done
        out[m] = value[m]
        done[m] = True

    with np.errstate(divide="ignore", invalid="ignore"):
        assign((d1 <= 0) & (d2 <= 0), a)
        assign((d3 >= 0) & (d4 <= d3), b)
        assign((d6 >= 0) & (d5 <= d6), c)
        assign((vc <= 0) & (d1 >= 0) & (d3 <= 0), a + (d1 / (d1 - d3))[:, None] * ab)
        assign((vb <= 0) & (d2 >= 0) & (d6 <= 0), a + (d2 / (d2 - d6))[:, None] * ac)
        assign((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0), b + ((d4 - d3) / ((d4 - d3) + (d5 - d6)))[:, None] * (c - b))
        denom = 1.0 / (va + vb + vc)
        assign(np.ones(len(p), bool), a + ab * (vb * denom)[:, None] + ac * (vc * denom)[:, None])
    return out


def nearest_on_mesh(points: np.ndarray, vertices: np.ndarray, tris: np.ndarray, neighbours: int = 3):
    """(distance, closest point, triangle index) of every point to a triangle mesh: the triangles around the ``neighbours`` nearest
    vertices are tested exactly."""
    pts = np.asarray(points, float)
    v, t = np.asarray(vertices, float), np.asarray(tris, int)
    order = np.argsort(t.ravel(), kind="stable")                                   # triangles around each vertex, padded with -1
    tri_of = np.repeat(np.arange(len(t)), 3)[order]
    owner = t.ravel()[order]
    counts = np.bincount(owner, minlength=len(v))
    width = int(counts.max())
    adjacency = np.full((len(v), width), -1, dtype=int)
    start = np.concatenate([[0], np.cumsum(counts)[:-1]])
    adjacency[owner, np.arange(len(owner)) - start[owner]] = tri_of
    if _KDTree is not None:
        _d, near = _KDTree(v).query(pts, k=min(neighbours, len(v)))
        near = np.atleast_2d(near.T).T if near.ndim == 1 else near
    else:
        near = np.stack([nearest(pts, v)[1]], axis=1)
    candidates = adjacency[near].reshape(len(pts), -1)                              # (n, neighbours * width)
    valid = candidates >= 0
    safe = np.where(valid, candidates, 0)
    n, m = candidates.shape
    rep = np.repeat(pts, m, axis=0)
    tri = t[safe.ravel()]
    cp = closest_on_triangles(rep, v[tri[:, 0]], v[tri[:, 1]], v[tri[:, 2]])
    dist = np.linalg.norm(cp - rep, axis=1).reshape(n, m)
    dist[~valid] = np.inf
    best = np.argmin(dist, axis=1)
    rows = np.arange(n)
    return dist[rows, best], cp.reshape(n, m, 3)[rows, best], safe[rows, best]
