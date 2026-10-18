# -*- coding: utf-8 -*-
"""Maths of the GSO-style deformation features (P6): bump field, RBF space deformation, coupling maps.

The CATIA implementations of Bump / Wrap / Morphing were not decompiled (names only), so these are the
standard constructions that reproduce their documented behaviour; the specification marks them [D].
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np


# ---------------------------------------------------------------------------
# Bump
# ---------------------------------------------------------------------------

def smoothstep5(t):
    """C2 quintic smoothstep: 0 at t<=0, 1 at t>=1, zero first and second derivatives at both ends."""
    t = np.clip(np.asarray(t, float), 0.0, 1.0)
    return t * t * t * (t * (6.0 * t - 15.0) + 10.0)


def points_in_polygon(points, polygon) -> np.ndarray:
    """Even-odd test of 2D ``points`` (n, 2) against a closed ``polygon`` (m, 2)."""
    p = np.asarray(points, float)
    q = np.asarray(polygon, float)
    x, y = p[:, 0][:, None], p[:, 1][:, None]
    x1, y1 = q[:, 0][None, :], q[:, 1][None, :]
    x2, y2 = np.roll(q[:, 0], -1)[None, :], np.roll(q[:, 1], -1)[None, :]
    straddle = (y1 > y) != (y2 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xint = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
    return np.sum(straddle & (x < xint), axis=1) % 2 == 1


def distance_to_polygon(points, polygon) -> np.ndarray:
    """Distance of 2D ``points`` to the boundary of a closed ``polygon``."""
    p = np.asarray(points, float)
    a = np.asarray(polygon, float)
    b = np.roll(a, -1, axis=0)
    ab = b - a
    denom = np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-300)
    d = np.full(len(p), np.inf)
    for i in range(len(a)):
        t = np.clip(((p - a[i]) @ ab[i]) / denom[i], 0.0, 1.0)
        proj = a[i] + t[:, None] * ab[i]
        d = np.minimum(d, np.linalg.norm(p - proj, axis=1))
    return d


def bump_weights(points2d, polygon2d, depth: float | None = None, sharpness: float = 1.0) -> np.ndarray:
    """Bump weights in [0, 1]: zero outside the closed polygon and on it (with zero slope and curvature),
    rising to 1 at the deepest point (``depth`` away from the boundary; found by sampling when None)."""
    pts = np.asarray(points2d, float)
    poly = np.asarray(polygon2d, float)
    inside = points_in_polygon(pts, poly)
    d = np.where(inside, distance_to_polygon(pts, poly), 0.0)
    if depth is None:
        lo, hi = poly.min(axis=0), poly.max(axis=0)
        g = np.stack(np.meshgrid(np.linspace(lo[0], hi[0], 41), np.linspace(lo[1], hi[1], 41)), axis=-1).reshape(-1, 2)
        gin = points_in_polygon(g, poly)
        depth = float(distance_to_polygon(g[gin], poly).max()) if gin.any() else 0.0
    if depth <= 0.0:
        raise ValueError("the bump zone is empty or degenerate")
    w = smoothstep5(d / depth)
    return np.where(inside, w ** max(sharpness, 1e-6), 0.0)


# ---------------------------------------------------------------------------
# RBF space deformation (shape morphing)
# ---------------------------------------------------------------------------

class RBFDeformation:
    """Smooth space deformation x -> x + d(x) with d(source_i) = target_i - source_i.

    Triharmonic kernel phi(r) = r^3 (C2) plus an affine term, so affine motions are reproduced exactly and
    the field is smooth everywhere. ``smoothing`` > 0 relaxes the interpolation (least-squares fit)."""

    def __init__(self, sources: Sequence[Sequence[float]], targets: Sequence[Sequence[float]], smoothing: float = 0.0):
        s = np.asarray(sources, float)
        t = np.asarray(targets, float)
        if s.shape != t.shape or s.ndim != 2 or s.shape[1] != 3:
            raise ValueError("sources and targets must be (n, 3) arrays of the same size")
        n = len(s)
        if n < 4:
            raise ValueError("at least 4 control points are needed (affine part)")
        if np.linalg.matrix_rank(np.hstack([np.ones((n, 1)), s])) < 4:
            raise ValueError("control points are coplanar or degenerate: the deformation is not determined")
        if len(np.unique(np.round(s, 12), axis=0)) != n:
            raise ValueError("duplicate source control points")
        self.sources = s
        k = np.linalg.norm(s[:, None, :] - s[None, :, :], axis=2) ** 3
        k += smoothing * np.eye(n)
        p = np.hstack([np.ones((n, 1)), s])
        a = np.zeros((n + 4, n + 4))
        a[:n, :n], a[:n, n:], a[n:, :n] = k, p, p.T
        rhs = np.zeros((n + 4, 3))
        rhs[:n] = t - s
        self.coeff = np.linalg.solve(a, rhs)

    def displacement(self, points) -> np.ndarray:
        x = np.asarray(points, float)
        r = np.linalg.norm(x[:, None, :] - self.sources[None, :, :], axis=2) ** 3
        n = len(self.sources)
        return r @ self.coeff[:n] + np.hstack([np.ones((len(x), 1)), x]) @ self.coeff[n:]

    def apply(self, points) -> np.ndarray:
        x = np.asarray(points, float)
        return x + self.displacement(x)


# ---------------------------------------------------------------------------
# Wrap: mapping through normalised surface parameters
# ---------------------------------------------------------------------------

def normalise_uv(u: float, v: float, rng: Sequence[float]) -> tuple[float, float]:
    u0, u1, v0, v1 = rng
    return (u - u0) / (u1 - u0), (v - v0) / (v1 - v0)


def denormalise_uv(a: float, b: float, rng: Sequence[float]) -> tuple[float, float]:
    u0, u1, v0, v1 = rng
    return u0 + a * (u1 - u0), v0 + b * (v1 - v0)


def wrap_height(height: float, scale: float = 1.0) -> float:
    """Height along the target normal for a point at ``height`` above the reference (optionally scaled)."""
    return height * scale


# ---------------------------------------------------------------------------
# Junction coupling
# ---------------------------------------------------------------------------

def coupling_map(fractions1: Sequence[float], fractions2: Sequence[float]):
    """Piecewise-linear maps s -> (f1, f2) that send each coupling pair to the same parameter s.

    ``fractionsK`` are the arc-length fractions of the coupling points on curve K. Pairs must be strictly increasing
    on both curves. Returns the two sampling functions for s in [0, 1]."""
    f1 = np.concatenate([[0.0], np.asarray(fractions1, float), [1.0]])
    f2 = np.concatenate([[0.0], np.asarray(fractions2, float), [1.0]])
    if np.any(np.diff(f1) <= 0) or np.any(np.diff(f2) <= 0):
        raise ValueError("coupling points must be strictly increasing and inside both curves")
    s = 0.5 * (f1 + f2)
    s[0], s[-1] = 0.0, 1.0
    return (lambda x: np.interp(np.asarray(x, float), s, f1)), (lambda x: np.interp(np.asarray(x, float), s, f2))
