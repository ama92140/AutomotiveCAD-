# -*- coding: utf-8 -*-
"""Global minimisation by DIviding RECTangles (CATIA ``CATMathDirectMinimizerXY``).

The CGM names the algorithm (``DividingRectangles``, ``GetPotentiallyOptimal``,
``FilterGraph``, ``LocalMinimization``). This is Jones, Perttunen & Stuckman's
DIRECT (1993) on a box, followed by a local Nelder-Mead polish (``refine``),
which is what ``LocalMinimizationOnGlobalOptimum`` suggests. The CGM's discrete
cosine transform indicator and "dangerous rectangles" filtering are not
reproduced.

Typical use in GSD: closest-point / extremum searches (``CATDistanceMin*``,
``CATProjectionCrvSurCx2::RunOnGenericProj``) before a Newton polish.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

__all__ = ["minimize_direct", "DirectResult", "nelder_mead"]


@dataclass
class DirectResult:
    x: np.ndarray
    fx: float
    evaluations: int
    iterations: int
    history: list[float] = field(default_factory=list)   # best value after each iteration
    reason: str = "max_evals"                             # max_evals | max_iter | f_target | converged


def _lower_hull(points: list[tuple[float, float]]) -> list[int]:
    """Indices of the lower convex hull of points sorted by increasing x."""
    hull: list[int] = []
    for i, (x, y) in enumerate(points):
        while len(hull) >= 2:
            x1, y1 = points[hull[-2]]
            x2, y2 = points[hull[-1]]
            if (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1) <= 0.0:
                hull.pop()
            else:
                break
        hull.append(i)
    return hull


def _potentially_optimal(d2: np.ndarray, fv: np.ndarray, f_min: float, eps: float) -> list[int]:
    """Indices (into the arrays) of potentially optimal rectangles (best f per size class)."""
    classes: dict[float, int] = {}
    for idx in range(len(d2)):
        key = round(float(d2[idx]), 14)
        if key not in classes or fv[idx] < fv[classes[key]]:
            classes[key] = idx
    keys = sorted(classes)
    pts = [(float(np.sqrt(k)), float(fv[classes[k]])) for k in keys]
    # only sizes >= the size of the best point can be selected
    best_i = min(range(len(pts)), key=lambda i: (pts[i][1], -pts[i][0]))
    pts_sub = pts[best_i:]
    keys_sub = keys[best_i:]
    hull = _lower_hull(pts_sub)
    chosen = []
    for h, pos in enumerate(hull):
        dj, fj = pts_sub[pos]
        if h + 1 < len(hull):
            dn, fn = pts_sub[hull[h + 1]]
            k_up = (fn - fj) / (dn - dj) if dn != dj else float("inf")
        else:
            k_up = float("inf")
        if k_up == float("inf") or fj - k_up * dj <= f_min - eps * abs(f_min) + 1e-300:
            chosen.append(classes[keys_sub[pos]])
    if not chosen:
        chosen = [classes[keys_sub[hull[-1]]]]
    return chosen


def nelder_mead(f: Callable[[np.ndarray], float], x0: np.ndarray, lo: np.ndarray, hi: np.ndarray, *,
                step: float | np.ndarray = 1e-2, tol: float = 1e-12, max_evals: int = 400) -> tuple[np.ndarray, float, int]:
    """Bounded Nelder-Mead (points are clipped to the box)."""
    n = len(x0)
    clip = lambda p: np.minimum(np.maximum(p, lo), hi)           # noqa: E731
    step = np.broadcast_to(np.asarray(step, float), (n,)) * (hi - lo)
    simplex = [clip(np.array(x0, float))]
    for i in range(n):
        p = simplex[0].copy()
        p[i] = p[i] + step[i] if p[i] + step[i] <= hi[i] else p[i] - step[i]
        simplex.append(clip(p))
    fs = [f(p) for p in simplex]
    evals = n + 1
    while evals < max_evals:
        order = np.argsort(fs)
        simplex = [simplex[i] for i in order]
        fs = [fs[i] for i in order]
        if abs(fs[-1] - fs[0]) <= tol * (abs(fs[0]) + 1.0) and np.max(np.abs(simplex[-1] - simplex[0])) < 1e-9:
            break
        centroid = np.mean(simplex[:-1], axis=0)
        xr = clip(centroid + (centroid - simplex[-1]))
        fr = f(xr)
        evals += 1
        if fr < fs[0]:
            xe = clip(centroid + 2.0 * (centroid - simplex[-1]))
            fe = f(xe)
            evals += 1
            if fe < fr:
                simplex[-1], fs[-1] = xe, fe
            else:
                simplex[-1], fs[-1] = xr, fr
        elif fr < fs[-2]:
            simplex[-1], fs[-1] = xr, fr
        else:
            xc = clip(centroid + 0.5 * ((xr if fr < fs[-1] else simplex[-1]) - centroid))
            fc = f(xc)
            evals += 1
            if fc < min(fr, fs[-1]):
                simplex[-1], fs[-1] = xc, fc
            else:
                for i in range(1, n + 1):
                    simplex[i] = clip(simplex[0] + 0.5 * (simplex[i] - simplex[0]))
                    fs[i] = f(simplex[i])
                    evals += 1
    best = int(np.argmin(fs))
    return simplex[best], float(fs[best]), evals


def minimize_direct(f: Callable[[np.ndarray], float], lo, hi, *, max_evals: int = 2000, max_iter: int = 500,
                    eps: float = 1e-4, f_target: float | None = None, refine: bool = True) -> DirectResult:
    """Minimise ``f`` on the box [lo, hi].

    ``eps`` is Jones' improvement threshold (larger = more global, 1e-4 typical).
    ``f_target`` stops as soon as a value <= f_target is found. With ``refine``
    the best point is polished by a bounded Nelder-Mead within the remaining budget.
    """
    lo = np.atleast_1d(np.asarray(lo, float))
    hi = np.atleast_1d(np.asarray(hi, float))
    if lo.shape != hi.shape or np.any(hi <= lo):
        raise ValueError("lo and hi must have the same shape with hi > lo")
    n = lo.size
    span = hi - lo
    evals = 0

    def fx(u: np.ndarray) -> float:
        nonlocal evals
        evals += 1
        return float(f(lo + u * span))

    centers = [np.full(n, 0.5)]
    ks = [np.zeros(n, int)]
    vals = [fx(centers[0])]
    history = [vals[0]]
    reason = "max_evals"
    it = 0
    while it < max_iter:
        if f_target is not None and min(vals) <= f_target:
            reason = "f_target"
            break
        if evals >= max_evals:
            break
        K = np.array(ks)
        d2 = np.sum((3.0 ** (-K.astype(float))) ** 2, axis=1) / 4.0
        fv = np.array(vals)
        selected = _potentially_optimal(d2, fv, float(fv.min()), eps)
        if all(np.sqrt(d2[i]) < 1e-12 for i in selected):
            reason = "converged"
            break
        progressed = False
        for idx in selected:
            if evals >= max_evals:
                break
            c, k = centers[idx], ks[idx].copy()
            kmin = int(k.min())
            dims = [i for i in range(n) if k[i] == kmin]
            delta = 3.0 ** (-(kmin + 1))
            if delta < 1e-14:
                continue
            probe = []
            for i in dims:
                cp, cm = c.copy(), c.copy()
                cp[i] += delta
                cm[i] -= delta
                probe.append((i, cp, fx(cp), cm, fx(cm)))
            order = sorted(probe, key=lambda p: min(p[2], p[4]))
            for (i, cp, fp, cm, fm) in order:
                k[i] += 1
                centers.append(cp); ks.append(k.copy()); vals.append(fp)
                centers.append(cm); ks.append(k.copy()); vals.append(fm)
            ks[idx] = k
            progressed = True
        it += 1
        history.append(min(vals))
        if not progressed:
            reason = "converged"
            break
    else:
        reason = "max_iter"

    best = int(np.argmin(vals))
    x_best, f_best = centers[best].copy(), vals[best]
    if refine and evals < max_evals + 400:
        xs, fs_, ne = nelder_mead(lambda u: fx(u), x_best, np.zeros(n), np.ones(n), step=1e-2,
                                  max_evals=max(60 * n, 100))
        if fs_ < f_best:
            x_best, f_best = xs, fs_
    return DirectResult(lo + x_best * span, float(f_best), evals, it, history, reason)
