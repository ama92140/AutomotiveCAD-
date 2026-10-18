# -*- coding: utf-8 -*-
"""Reflect lines (CATIA ``TopReflectLine``): the curves of a surface where the normal makes a constant angle with
a direction (cylindrical type: one direction; conical type: the direction from an origin point to each point).

    F(u, v) = n(u, v) . d(P(u, v)) - c = 0      c = cos(angle)           (angle measured from the normal)
                                                c = sin(angle)           (angle measured from the tangent plane)

An implicit curve in the (u, v) domain: seeds come from the sign changes of F on a grid, each seed is refined and
followed with the predictor/corrector marcher of ``mathkit.implicit`` (the CGM's own tool for such curves).
Angle 90 degrees from the normal is the silhouette (apparent contour).
"""
from __future__ import annotations

from typing import Callable, Sequence

import numpy as np

from .mathkit.implicit import Branch, trace_branch
from .tolerance import Tolerance, default_tolerance

Vec = Callable[[float, float], np.ndarray]


def cylindrical(direction) -> Callable[[np.ndarray], np.ndarray]:
    d = np.asarray(direction, float)
    n = np.linalg.norm(d)
    if n < 1e-12:
        raise ValueError("null direction")
    d = d / n
    return lambda p: d


def conical(origin) -> Callable[[np.ndarray], np.ndarray]:
    o = np.asarray(origin, float)

    def direction(p):
        v = np.asarray(p, float) - o
        n = np.linalg.norm(v)
        return v / n if n > 1e-12 else np.array([0.0, 0.0, 1.0])
    return direction


def target(angle_deg: float, reference: str = "Normal") -> float:
    """Value c of n.d on the reflect line for ``angle_deg`` measured from the normal or from the tangent plane."""
    a = np.radians(angle_deg)
    if reference == "Normal":
        return float(np.cos(a))
    if reference == "Tangent":
        return float(np.sin(a))
    raise ValueError("angle reference must be Normal or Tangent")


def field(point: Vec, normal: Vec, direction: Callable[[np.ndarray], np.ndarray], c: float):
    def F(x):
        p = np.asarray(point(x[0], x[1]), float)
        return np.array([float(np.dot(np.asarray(normal(x[0], x[1]), float), direction(p))) - c])
    return F


def _edge_root(F, a, b, fa, fb, iters=60):
    lo, hi, flo = np.asarray(a, float), np.asarray(b, float), fa
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        fm = float(F(mid)[0])
        if fm == 0.0:
            return mid
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


def seeds(F, lo, hi, grid: int = 24) -> list[np.ndarray]:
    """Points of F = 0 on the edges of a grid where F changes sign (one per crossing)."""
    us, vs = np.linspace(lo[0], hi[0], grid), np.linspace(lo[1], hi[1], grid)
    vals = np.array([[float(F(np.array([u, v]))[0]) for u in us] for v in vs])
    out = []
    for j in range(grid):
        for i in range(grid):
            for di, dj in ((1, 0), (0, 1)):
                ii, jj = i + di, j + dj
                if ii < grid and jj < grid and (vals[j, i] > 0) != (vals[jj, ii] > 0):
                    out.append(_edge_root(F, (us[i], vs[j]), (us[ii], vs[jj]), vals[j, i], vals[jj, ii]))
    return out


def _near(point, polylines, lo, hi, eps) -> bool:
    scale = np.asarray(hi, float) - np.asarray(lo, float)
    p = np.asarray(point, float) / scale
    for line in polylines:
        q = np.asarray(line, float) / scale
        if len(q) == 1:
            if np.linalg.norm(q[0] - p) < eps:
                return True
            continue
        a, b = q[:-1], q[1:]
        ab = b - a
        t = np.clip(np.einsum("ij,ij->i", p - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-30), 0.0, 1.0)
        if np.min(np.linalg.norm(a + t[:, None] * ab - p, axis=1)) < eps:
            return True
    return False


def reflect_curves(F, lo, hi, grid: int = 24, tol: Tolerance | None = None, cover: float = 5e-3) -> list[Branch]:
    """All branches of F = 0 in the box [lo, hi] (parameter space), without duplicates."""
    tol = tol or default_tolerance()
    branches: list[Branch] = []
    lines: list[np.ndarray] = []
    for s in seeds(F, lo, hi, grid):
        if _near(s, lines, lo, hi, cover):
            continue
        try:
            br = trace_branch(F, s, lo, hi, tol=tol)
        except ValueError:
            continue
        if len(br) >= 2:
            branches.append(br)
            lines.append(br.points)
    return branches


def densify(F, points, count: int, lo, hi, tol: Tolerance | None = None) -> np.ndarray:
    """``count`` points spread by length along a traced branch, each corrected back onto F = 0 (Newton, minimum-norm
    step): the marcher's steps are long (10 % of the domain), far too coarse to build a curve from."""
    tol = tol or default_tolerance()
    from .mathkit.implicit import numerical_jacobian
    p = np.asarray(points, float)
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    if s[-1] <= 0:
        return p[:1]
    t = np.linspace(0.0, s[-1], count)
    out = np.stack([np.interp(t, s, p[:, k]) for k in range(p.shape[1])], axis=1)
    lo_a, hi_a = np.asarray(lo, float), np.asarray(hi, float)
    for i in range(len(out)):
        x = out[i]
        for _ in range(8):
            f = np.asarray(F(x), float)
            if np.linalg.norm(f) <= tol.eps_length * 100.0:
                break
            x = np.clip(x - np.linalg.pinv(numerical_jacobian(F, x)) @ f, lo_a, hi_a)
        out[i] = x
    return out
