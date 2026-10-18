# -*- coding: utf-8 -*-
"""Rolling-ball fillet ribbon between two surfaces (CATIA: ribbon of nuplets, ``CATBlendTopOp``).

A ball of radius ``r`` touches both supports: its centre is on both offset surfaces

    S1(u1, v1) + r s1 n1(u1, v1)  =  S2(u2, v2) + r s2 n2(u2, v2)

3 equations in 4 unknowns: a one-parameter branch, traced with the implicit-system marcher (the same machinery
CATIA uses for the nuplets). Each point of the branch gives the two contact points and the centre, hence one
circular-arc section of the ribbon.
"""
from __future__ import annotations

from typing import Callable, Sequence

import numpy as np

from .mathkit.implicit import Branch, numerical_jacobian, trace_branch
from .tolerance import Tolerance, default_tolerance

Surf = Callable[[float, float], np.ndarray]


def rolling_ball_system(s1: Surf, n1: Surf, s2: Surf, n2: Surf, radius: float, sign1: float = 1.0,
                        sign2: float = 1.0) -> Callable[[np.ndarray], np.ndarray]:
    """F(x) with x = (u1, v1, u2, v2): difference of the two offset-surface points."""
    def F(x):
        a = np.asarray(s1(x[0], x[1]), float) + sign1 * radius * np.asarray(n1(x[0], x[1]), float)
        b = np.asarray(s2(x[2], x[3]), float) + sign2 * radius * np.asarray(n2(x[2], x[3]), float)
        return a - b
    return F


def refine_start(F, x0, lo, hi, tol: Tolerance | None = None, max_iter: int = 40):
    """Gauss-Newton (minimum-norm step) onto F = 0 from ``x0``; returns (x, converged)."""
    tol = tol or default_tolerance()
    x = np.asarray(x0, float).copy()
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    for _ in range(max_iter):
        f = np.asarray(F(x), float)
        if np.linalg.norm(f) <= tol.eps_length * 100.0:
            return x, True
        step = -np.linalg.pinv(numerical_jacobian(F, x)) @ f
        x = np.clip(x + step, lo, hi)
    return x, bool(np.linalg.norm(F(x)) <= tol.eps_length * 1e3)


def pick_start(F, guesses: Sequence[Sequence[float]], lo, hi, centre_of: Callable[[np.ndarray], np.ndarray],
               help_point=None, tol: Tolerance | None = None):
    """Best refined solution among ``guesses`` (nearest centre to ``help_point``, else smallest residual)."""
    found = []
    for g in guesses:
        x, ok = refine_start(F, g, lo, hi, tol)
        if ok:
            found.append(x)
    if not found:
        return None
    if help_point is not None:
        hp = np.asarray(help_point, float)
        return min(found, key=lambda x: float(np.linalg.norm(centre_of(x) - hp)))
    return found[0]


def trace_ribbon(F, x0, lo, hi, tol: Tolerance | None = None) -> Branch:
    return trace_branch(F, x0, lo, hi, tol=tol)


def arc_mid(p1, p2, centre, radius: float) -> np.ndarray:
    """Point of the short circular arc from P1 to P2 around ``centre`` farthest from the chord."""
    mid = 0.5 * (np.asarray(p1, float) + np.asarray(p2, float))
    d = mid - np.asarray(centre, float)
    n = float(np.linalg.norm(d))
    if n < 1e-12:
        raise ValueError("degenerate section: the contact points are diametrically opposed")
    return np.asarray(centre, float) + radius * d / n


def resample(points: np.ndarray, count: int) -> np.ndarray:
    """``count`` samples evenly spread by polyline length over an ordered branch (rows are 4D points)."""
    p = np.asarray(points, float)
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    if s[-1] <= 0:
        return p[:1]
    t = np.linspace(0.0, s[-1], count)
    return np.stack([np.interp(t, s, p[:, k]) for k in range(p.shape[1])], axis=1)


def sections(branch_points: np.ndarray, s1: Surf, s2: Surf, n1: Surf, n2: Surf, radius: float, sign1: float,
             count: int):
    """Contact points and arc midpoints for ``count`` stations along the branch: list of (P1, M, P2, centre)."""
    out = []
    for x in resample(branch_points, count):
        p1, p2 = np.asarray(s1(x[0], x[1]), float), np.asarray(s2(x[2], x[3]), float)
        centre = p1 + sign1 * radius * np.asarray(n1(x[0], x[1]), float)
        out.append((p1, arc_mid(p1, p2, centre, radius), p2, centre))
    return out
