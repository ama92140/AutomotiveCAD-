# -*- coding: utf-8 -*-
"""Point/volume classification by ray-parity voting.

CATIA's sub-division boolean decides whether a piece lies inside or outside the other body by casting
several rays and voting on the parity of the crossings (read in the Subd boolean, 5 rays). A single ray is
fragile when it grazes an edge or a tangent face; the vote makes the decision robust.

``ray_crossings(origin, direction) -> int | None`` is supplied by the caller (B-Rep, mesh, analytic body);
``None`` means a degenerate ray (grazing hit) that must not vote.
"""
from __future__ import annotations

from typing import Callable, Optional, Sequence

import numpy as np

INSIDE, OUTSIDE, AMBIGUOUS = "inside", "outside", "ambiguous"

# Fixed, irrational-looking directions so they are unlikely to hit edges or axis-aligned faces of CAD bodies.
DEFAULT_DIRECTIONS = tuple(
    tuple(np.array(v, float) / np.linalg.norm(v))
    for v in ((0.5773, 0.3711, 0.7321), (-0.4127, 0.8419, 0.3452), (0.2761, -0.6133, 0.7387),
              (-0.7071, -0.2347, -0.6677), (0.1893, 0.2954, -0.9361))
)


def classify_point(point: Sequence[float], ray_crossings: Callable[[np.ndarray, np.ndarray], Optional[int]],
                   directions: Sequence[Sequence[float]] = DEFAULT_DIRECTIONS, min_votes: int = 3) -> str:
    p = np.asarray(point, float)
    inside = outside = 0
    for d in directions:
        n = ray_crossings(p, np.asarray(d, float))
        if n is None:
            continue
        if n % 2:
            inside += 1
        else:
            outside += 1
    if inside + outside < min_votes or inside == outside:
        return AMBIGUOUS
    return INSIDE if inside > outside else OUTSIDE


def mesh_ray_crossings(triangles: np.ndarray, eps: float = 1e-9) -> Callable[[np.ndarray, np.ndarray], Optional[int]]:
    """Möller-Trumbore crossing counter for a triangle soup ``(n, 3, 3)``; None when a ray grazes an edge."""
    tri = np.asarray(triangles, float)
    v0, v1, v2 = tri[:, 0], tri[:, 1], tri[:, 2]
    e1, e2 = v1 - v0, v2 - v0

    def count(origin, direction):
        h = np.cross(direction, e2)
        a = np.einsum("ij,ij->i", e1, h)
        ok = np.abs(a) > eps
        f = np.where(ok, 1.0 / np.where(ok, a, 1.0), 0.0)
        s = origin - v0
        u = f * np.einsum("ij,ij->i", s, h)
        q = np.cross(s, e1)
        v = f * (q @ direction)
        t = f * np.einsum("ij,ij->i", e2, q)
        graze = ok & (t > eps) & (u > -1e-7) & (v > -1e-7) & (u + v < 1 + 1e-7) & \
            ((np.abs(u) < 1e-7) | (np.abs(v) < 1e-7) | (np.abs(u + v - 1) < 1e-7))
        if graze.any():
            return None
        hit = ok & (t > eps) & (u >= 0) & (v >= 0) & (u + v <= 1)
        return int(hit.sum())
    return count
