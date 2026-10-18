# -*- coding: utf-8 -*-
"""Branch tracing on an implicit system F(x) = 0, F: R^n -> R^(n-1)
(CATIA ``CATMathImplicitSystem`` equivalent: predictor / corrector marching).

Read from the CGM (see CAHIER_DES_CHARGES 4.2):
  * maximal step per dimension = 0.100001 x domain width (``ComputeMaxStep``);
  * secant prediction to the domain border (``ComputePrediction``);
  * Newton correction on the hyperplane orthogonal to the tangent
    (``SolveOnHyperPlane``), border correction with the border coordinate frozen
    (``SolveOnConstraint``);
  * returning-point detection for closed branches (``ComputeReturningPoints``);
  * tangent = kernel of the Jacobian (``EvalTangent``).
Engineering choices (not decompiled): step adaptation factors (x1.5 / /2), the
maximal turning angle per step, the acceptance test of a correction.
Singular points (rank-deficient Jacobian) stop the branch with
``end_reason == "singular"``; the CGM resolves them with a quadratic form
(``SolveQuadraticForm``) - not implemented yet.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from advanced_surface_core.tolerance import Tolerance, default_tolerance

__all__ = ["Branch", "trace_branch", "numerical_jacobian", "null_tangent", "MAX_STEP_FACTOR"]

#: CGM: maximal step along each dimension = 0.100001 * (hi - lo).
MAX_STEP_FACTOR = 0.100001


@dataclass
class Branch:
    points: np.ndarray                      # (k, n) ordered along the branch
    closed: bool = False
    start_reason: str = "border"            # border | singular | step_underflow | max_points | start
    end_reason: str = "border"
    info: dict = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.points)


def numerical_jacobian(F: Callable[[np.ndarray], np.ndarray], x: np.ndarray, h: float = 1e-6) -> np.ndarray:
    """Central-difference Jacobian (m x n)."""
    x = np.asarray(x, float)
    f0 = np.asarray(F(x), float)
    J = np.empty((f0.size, x.size))
    for i in range(x.size):
        step = h * max(1.0, abs(x[i]))
        xp, xm = x.copy(), x.copy()
        xp[i] += step
        xm[i] -= step
        J[:, i] = (np.asarray(F(xp)) - np.asarray(F(xm))) / (2.0 * step)
    return J


def null_tangent(J: np.ndarray, prev: np.ndarray | None = None) -> tuple[np.ndarray, float]:
    """Unit kernel vector of the (n-1) x n Jacobian and its smallest-but-one singular value.

    Orientation follows ``prev`` (dot >= 0). Second return value = the smallest
    singular value of J (rank deficiency indicator).
    """
    _u, s, vt = np.linalg.svd(J)
    t = vt[-1]
    t = t / np.linalg.norm(t)
    if prev is not None and float(np.dot(t, prev)) < 0.0:
        t = -t
    return t, float(s[-1]) if s.size >= J.shape[0] else 0.0


def _inside(x, lo, hi, eps=0.0) -> bool:
    return bool(np.all(x >= lo - eps) and np.all(x <= hi + eps))


def _correct_hyperplane(F, J, x_pred, t, tol_res, max_iter=8):
    """Newton on {F = 0} restricted to the hyperplane t.(x - x_pred) = 0."""
    x = x_pred.copy()
    for _ in range(max_iter):
        f = np.asarray(F(x), float)
        if np.linalg.norm(f) <= tol_res:
            return x, True
        A = np.vstack([J(x), t])
        rhs = np.concatenate([-f, [-float(np.dot(t, x - x_pred))]])
        try:
            dx = np.linalg.solve(A, rhs)
        except np.linalg.LinAlgError:
            return x, False
        x = x + dx
    return x, bool(np.linalg.norm(np.asarray(F(x), float)) <= tol_res)


def _correct_constraint(F, J, x0, k, value, tol_res, max_iter=8):
    """Newton on F = 0 with coordinate k frozen at ``value`` (SolveOnConstraint)."""
    x = x0.copy()
    x[k] = value
    idx = [i for i in range(x.size) if i != k]
    for _ in range(max_iter):
        f = np.asarray(F(x), float)
        if np.linalg.norm(f) <= tol_res:
            return x, True
        A = J(x)[:, idx]
        try:
            dx = np.linalg.solve(A, -f)
        except np.linalg.LinAlgError:
            return x, False
        x[idx] = x[idx] + dx
    return x, bool(np.linalg.norm(np.asarray(F(x), float)) <= tol_res)


def _march(F, J, x_start, t_start, lo, hi, hmax_vec, tol_res, tol, max_points, max_turn, closing_ref):
    """March from x_start along t_start. Returns (points_after_start, end_reason, closed)."""
    pts = []
    x, t = x_start.copy(), t_start.copy()
    h = float(np.min(hmax_vec)) * 0.25
    h_min = tol.resolution_length * 1e-3
    travelled = 0.0
    fails = 0
    while len(pts) < max_points:
        # per-dimension step limit: |h * t_i| <= hmax_i
        with np.errstate(divide="ignore"):
            lim = np.min(np.where(np.abs(t) > 1e-300, hmax_vec / np.abs(t), np.inf))
        step = min(h, float(lim))
        x_pred = x + step * t
        border_k = None
        if not _inside(x_pred, lo, hi):
            # secant to the border: largest rho in (0, 1] keeping x + rho*step*t inside
            rho = 1.0
            for i in range(x.size):
                d = x_pred[i] - x[i]
                if x_pred[i] > hi[i] and d > 0:
                    r = (hi[i] - x[i]) / d
                    if r < rho:
                        rho, border_k, bval = r, i, hi[i]
                elif x_pred[i] < lo[i] and d < 0:
                    r = (lo[i] - x[i]) / d
                    if r < rho:
                        rho, border_k, bval = r, i, lo[i]
            x_pred = x + rho * step * t
        if border_k is not None:
            xc, ok = _correct_constraint(F, J, x_pred, border_k, bval, tol_res)
            if ok and _inside(xc, lo, hi, tol.resolution_length * 1e-3):
                pts.append(xc)
                return pts, "border", False
            fails += 1
            h *= 0.5
            if h < h_min:
                return pts, "step_underflow", False
            continue
        xc, ok = _correct_hyperplane(F, J, x_pred, t, tol_res)
        if ok and np.linalg.norm(xc - x_pred) <= 0.5 * step + tol.resolution_length:
            tn, smin = null_tangent(J(xc), t)
            turn = float(np.arccos(max(-1.0, min(1.0, np.dot(tn, t)))))
            if smin < 1e-9:
                pts.append(xc)
                return pts, "singular", False
            if turn <= max_turn and _inside(xc, lo, hi):
                travelled += float(np.linalg.norm(xc - x))
                # returning point: back near the start after a long enough walk, heading the same way
                if closing_ref is not None and travelled > 3.0 * step:
                    x0r, t0r = closing_ref
                    if np.linalg.norm(xc - x0r) < 0.75 * step and float(np.dot(tn, t0r)) > 0.0:
                        return pts, "closed", True
                pts.append(xc)
                x, t = xc, tn
                h = min(h * 1.5, float(np.min(hmax_vec)))
                fails = 0
                continue
        h *= 0.5
        if h < h_min:
            return pts, "step_underflow", False
    return pts, "max_points", False


def trace_branch(F: Callable[[np.ndarray], np.ndarray], x0, lo, hi, *,
                 J: Callable[[np.ndarray], np.ndarray] | None = None,
                 tol: Tolerance | None = None, max_points: int = 100000,
                 max_turn: float = 0.1) -> Branch:
    """Trace the whole branch of F = 0 through ``x0`` inside the box [lo, hi].

    ``x0`` must be (close to) a solution. Both directions are followed from
    ``x0``; the result is ordered from one end to the other. A closed branch
    (returning point) ends with a copy of its first point.
    """
    tol = tol or default_tolerance()
    lo = np.asarray(lo, float)
    hi = np.asarray(hi, float)
    x0 = np.asarray(x0, float)
    if not (lo.shape == hi.shape == x0.shape):
        raise ValueError("lo, hi and x0 must have the same shape")
    if J is None:
        J = lambda x: numerical_jacobian(F, x)       # noqa: E731
    tol_res = tol.eps_length * 100.0          # residual |F| accepted as a solution (1e-10 at scale 1)
    hmax_vec = MAX_STEP_FACTOR * (hi - lo)

    t0, smin = null_tangent(J(x0))
    # project the start onto the curve (hyperplane through x0)
    xs, ok = _correct_hyperplane(F, J, x0, t0, tol_res)
    if not ok:
        raise ValueError("trace_branch: x0 is not close enough to a solution of F = 0")
    t0, smin = null_tangent(J(xs), t0)
    if smin < 1e-9:
        return Branch(np.array([xs]), False, "singular", "singular")

    fwd, end_f, closed = _march(F, J, xs, t0, lo, hi, hmax_vec, tol_res, tol, max_points, max_turn, (xs, t0))
    if closed:
        pts = np.vstack([xs] + fwd + [xs])
        return Branch(pts, True, "start", "closed")
    bwd, end_b, _ = _march(F, J, xs, -t0, lo, hi, hmax_vec, tol_res, tol, max_points, max_turn, None)
    pts = np.vstack(list(reversed(bwd)) + [xs] + fwd)
    return Branch(pts, False, end_b, end_f)
