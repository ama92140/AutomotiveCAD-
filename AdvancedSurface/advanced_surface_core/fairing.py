# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface core — lissage (fairing) d'une courbe ou d'une surface B-spline par minimisation d'énergie

Aucune dépendance à FreeCAD : numpy seulement.

Les pôles P0 sont déplacés vers les pôles P qui minimisent  lambda |P - P0|^2 + E(P)  où E est une énergie de lissage calculée sur les
différences divisées des pôles (abscisses de Greville) :
  * ordre 2 : flexion (courbe : intégrale de |C''|^2 ; surface : plaque mince S_uu^2 + 2 S_uv^2 + S_vv^2) ;
  * ordre 3 : variation de courbure (courbe |C'''|^2 ; surface S_uuu^2 + 3 S_uuv^2 + 3 S_uvv^2 + S_vvv^2).
Le déplacement de chaque point de la courbe ou de la surface est borné par le déplacement maximal des pôles (propriété de
l'enveloppe convexe pour des nœuds inchangés) : on cherche, par bissection sur lambda, le lissage le plus fort dont le déplacement
maximal des pôles reste inférieur à la tolérance. Les pôles des bords (une ou deux rangées) peuvent être figés pour conserver la
position, ou la position et la tangence, des bords.
"""

import math
from typing import List, Sequence, Tuple

import numpy as np


def greville(knots: Sequence[float], degree: int) -> np.ndarray:
    """Greville abscissae of the poles of a B-spline of given full knot sequence (with multiplicities) and degree."""
    k = np.asarray(knots, float)
    n = len(k) - degree - 1
    if degree == 0:
        return k[:n].copy()
    return np.array([k[i + 1:i + degree + 1].mean() for i in range(n)])


def divided_difference(g: np.ndarray, order: int) -> Tuple[np.ndarray, np.ndarray]:
    """(D, w): matrix (n - order, n) of the order-th divided differences of values given at abscissae ``g`` and the length covered by
    each row (integration weights)."""
    n = len(g)
    d = np.eye(n)
    for k in range(1, order + 1):
        span = np.maximum(g[k:] - g[:n - k], 1e-12)
        d = (d[1:] - d[:-1]) / span[:, None]
    if order == 0:
        return d, _cells(g)
    return d, np.maximum(g[order:] - g[:n - order], 1e-12)


def _cells(g: np.ndarray) -> np.ndarray:
    """Length attached to each abscissa (half the gaps on both sides)."""
    gaps = np.maximum(np.diff(g), 1e-12)
    w = np.zeros(len(g))
    w[:-1] += 0.5 * gaps
    w[1:] += 0.5 * gaps
    return np.maximum(w, 1e-12)


# ---------------------------------------------------------------------------------------------------------------------
# Curves
# ---------------------------------------------------------------------------------------------------------------------

def _curve_energy_matrix(g: np.ndarray, order: int) -> np.ndarray:
    d, w = divided_difference(g, order)
    return d.T @ (w[:, None] * d)


def curve_energy(poles: np.ndarray, knots: Sequence[float], degree: int, order: int) -> float:
    q = _curve_energy_matrix(greville(knots, degree), order)
    return float(np.sum(poles * (q @ poles)))


def fair_curve(poles: np.ndarray, knots: Sequence[float], degree: int, tol: float, order: int = 2, fixed: int = 1,
               iterations: int = 24):
    """(new poles, info) : strongest smoothing whose largest pole displacement is <= ``tol`` (``fixed`` poles kept at each end)."""
    p0 = np.asarray(poles, float)
    n = len(p0)
    if n < order + 2 + 2 * max(fixed - 1, 0):
        raise ValueError("trop peu de pôles (%d) pour un lissage d'ordre %d" % (n, order))
    g = greville(knots, degree)
    q = _curve_energy_matrix(g, order)
    free = np.ones(n, bool)
    free[:fixed] = free[n - fixed:] = False
    idx = np.where(free)[0]
    scale = float(np.max(np.linalg.eigvalsh(q))) or 1.0
    base = q[np.ix_(idx, idx)]
    rhs0 = -(q @ p0)[idx]

    def solve(log_lam):
        a = base + (scale * 10.0 ** log_lam) * np.eye(len(idx))
        d = np.linalg.solve(a, rhs0)
        out = p0.copy()
        out[idx] += d
        return out, float(np.max(np.linalg.norm(out - p0, axis=1)))

    best, disp, used = _bisect(solve, tol, iterations)
    return best, {"energy_before": float(np.sum(p0 * (q @ p0))), "energy_after": float(np.sum(best * (q @ best))),
                  "max_displacement": disp, "log_lambda": used}


def _bisect(solve, tol, iterations):
    """Smallest log10(lambda / scale) in [-9, 3] whose solution moves the poles by at most ``tol`` (displacement decreases with lambda)."""
    lo, hi = -9.0, 3.0
    out, disp = solve(lo)
    if disp <= tol:                                                  # the budget is not even used up at the strongest smoothing
        return out, disp, lo
    best = solve(hi)
    best = (best[0], best[1], hi)
    for _ in range(iterations):
        mid = 0.5 * (lo + hi)
        out, disp = solve(mid)
        if disp <= tol:
            best, hi = (out, disp, mid), mid
        else:
            lo = mid
    return best


# ---------------------------------------------------------------------------------------------------------------------
# Surfaces (matrix-free conjugate gradients on the pole grid)
# ---------------------------------------------------------------------------------------------------------------------

class _SurfaceEnergy:
    """Energy terms sum_a C(k, a) |d^a/du^a d^(k-a)/dv^(k-a) S|^2 on the (nu, nv, 3) pole grid, with Greville spacings."""

    def __init__(self, gu, gv, order):
        self.terms = []
        du = {a: divided_difference(gu, a) for a in range(order + 1)}
        dv = {b: divided_difference(gv, b) for b in range(order + 1)}
        for a in range(order + 1):
            b = order - a
            (mu, wu), (mv, wv) = du[a], dv[b]
            weight = np.sqrt(math.comb(order, a) * np.outer(wu, wv))
            self.terms.append((mu, mv, weight))

    def apply(self, x):
        return [w[:, :, None] * np.einsum("ia,ajk,bj->ibk", mu, x, mv) for mu, mv, w in self.terms]

    def apply_t(self, ys):
        out = 0.0
        for (mu, mv, w), y in zip(self.terms, ys):
            out = out + np.einsum("ia,ibk,bj->ajk", mu, w[:, :, None] * y, mv)
        return out

    def gram(self, x):
        return self.apply_t(self.apply(x))

    def energy(self, x):
        return float(sum(np.sum(y * y) for y in self.apply(x)))

    def largest_eigenvalue(self, shape, iterations=30):
        rng = np.random.default_rng(1)
        x = rng.standard_normal(shape)
        value = 1.0
        for _ in range(iterations):
            y = self.gram(x)
            value = float(np.linalg.norm(y) / max(np.linalg.norm(x), 1e-300))
            x = y / max(np.linalg.norm(y), 1e-300)
        return value


def _cg(apply_a, b, mask, tol=1e-9, max_iter=300):
    """Conjugate gradients for the masked SPD operator ``apply_a`` (entries outside ``mask`` stay zero)."""
    x = np.zeros_like(b)
    r = b * mask
    p = r.copy()
    rs = float(np.sum(r * r))
    stop = tol * tol * max(float(np.sum(b * b)), 1e-300)
    for _ in range(max_iter):
        if rs <= stop:
            break
        ap = apply_a(p) * mask
        alpha = rs / max(float(np.sum(p * ap)), 1e-300)
        x += alpha * p
        r -= alpha * ap
        new = float(np.sum(r * r))
        p = r + (new / rs) * p
        rs = new
    return x


def fair_surface(poles: np.ndarray, uknots, vknots, pu: int, pv: int, tol: float, order: int = 2, fixed: int = 1,
                 iterations: int = 16):
    """(new poles (nu, nv, 3), info) : strongest smoothing whose largest pole displacement is <= ``tol`` (``fixed`` outer rings kept)."""
    p0 = np.asarray(poles, float)
    nu, nv = p0.shape[:2]
    need = order + 1
    if nu - 2 * fixed < 1 or nv - 2 * fixed < 1 or min(nu, nv) < need:
        raise ValueError("trop peu de pôles (%d x %d) pour un lissage d'ordre %d" % (nu, nv, order))
    energy = _SurfaceEnergy(greville(uknots, pu), greville(vknots, pv), order)
    mask = np.ones((nu, nv, 1))
    if fixed:
        mask[:fixed] = mask[nu - fixed:] = 0.0
        mask[:, :fixed] = mask[:, nv - fixed:] = 0.0
    if not mask.any():
        raise ValueError("tous les pôles sont figés : réduisez le nombre de rangées de bord conservées")
    scale = energy.largest_eigenvalue(p0.shape) or 1.0
    rhs = -energy.gram(p0)

    def solve(log_lam):
        lam = scale * 10.0 ** log_lam
        d = _cg(lambda x: lam * x + energy.gram(x), rhs, mask)
        out = p0 + d
        return out, float(np.max(np.linalg.norm(d, axis=2)))

    best, disp, used = _bisect(solve, tol, iterations)
    return best, {"energy_before": energy.energy(p0), "energy_after": energy.energy(best), "max_displacement": disp, "log_lambda": used}
