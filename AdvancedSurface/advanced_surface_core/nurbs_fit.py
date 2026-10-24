# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface core — ajustement de B-splines à nombre de pôles imposé (reconstruction, ajustement à la tolérance)

Aucune dépendance à FreeCAD : numpy seulement.

Une courbe de degré p à n pôles et nœuds uniformes (vecteur serré, nœuds intérieurs régulièrement espacés dans [0, 1]) est ajustée
par moindres carrés à des points échantillonnés sur la courbe d'origine, paramétrés par la longueur de corde ; les extrémités sont
interpolées. Une surface est ajustée de la même façon en deux passes (lignes puis colonnes d'une grille de points) avec des
paramètres moyennés sur les lignes et les colonnes (Piegl et Tiller, §9.4) : les quatre coins sont exacts, les bords sont les
courbes ajustées des bords de la grille.
"""

from typing import Tuple

import numpy as np

MAX_DEGREE = 11


def uniform_knots(n: int, p: int) -> Tuple[np.ndarray, np.ndarray]:
    """(distinct knots, multiplicities) of a clamped uniform B-spline with ``n`` poles and degree ``p`` on [0, 1]."""
    if n < p + 1:
        raise ValueError("au moins degré + 1 pôles sont nécessaires (%d pôles pour le degré %d)" % (n, p))
    distinct = np.linspace(0.0, 1.0, n - p + 1)
    mults = np.ones(len(distinct), dtype=int)
    mults[0] = mults[-1] = p + 1
    return distinct, mults


def basis_matrix(params: np.ndarray, n: int, p: int) -> np.ndarray:
    """(m, n) matrix of the B-spline basis functions N_{i,p}(t) of the uniform clamped knot vector (Piegl A2.2)."""
    distinct, mults = uniform_knots(n, p)
    knots = np.repeat(distinct, mults)
    t = np.clip(np.asarray(params, float), 0.0, 1.0)
    out = np.zeros((len(t), n))
    for row, x in enumerate(t):
        span = int(np.searchsorted(knots, x, side="right")) - 1
        span = min(max(span, p), n - 1)
        left, right = np.zeros(p + 1), np.zeros(p + 1)
        values = np.zeros(p + 1)
        values[0] = 1.0
        for j in range(1, p + 1):
            left[j] = x - knots[span + 1 - j]
            right[j] = knots[span + j] - x
            saved = 0.0
            for r in range(j):
                denom = right[r + 1] + left[j - r]
                temp = values[r] / denom if denom != 0.0 else 0.0
                values[r] = saved + right[r + 1] * temp
                saved = left[j - r] * temp
            values[j] = saved
        out[row, span - p:span + 1] = values
    return out


def chord_parameters(points: np.ndarray) -> np.ndarray:
    """Chord-length parameters in [0, 1] of a polyline (uniform parameters if it has no length)."""
    pts = np.asarray(points, float)
    d = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    total = float(d.sum())
    if total <= 1e-300:
        return np.linspace(0.0, 1.0, len(pts))
    t = np.concatenate([[0.0], np.cumsum(d)]) / total
    t[-1] = 1.0
    return t


def _solve_poles(basis: np.ndarray, data: np.ndarray) -> np.ndarray:
    """Least squares poles (n, k) for data (m, k) with the first and last poles equal to the first and last data."""
    n = basis.shape[1]
    poles = np.zeros((n, data.shape[1]))
    poles[0], poles[-1] = data[0], data[-1]
    if n > 2:
        rhs = data - np.outer(basis[:, 0], data[0]) - np.outer(basis[:, -1], data[-1])
        poles[1:-1] = np.linalg.lstsq(basis[:, 1:-1], rhs, rcond=None)[0]
    return poles


def fit_curve(points: np.ndarray, n: int, p: int):
    """(poles (n, 3), parameters, max distance between each sample and the fitted curve at its parameter)."""
    pts = np.asarray(points, float)
    t = chord_parameters(pts)
    basis = basis_matrix(t, n, p)
    poles = _solve_poles(basis, pts)
    return poles, t, float(np.max(np.linalg.norm(basis @ poles - pts, axis=1)))


def surface_parameters(grid: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Parameters (u (mu,), v (mv,)) averaged over the rows and the columns of a (mu, mv, 3) grid of points."""
    g = np.asarray(grid, float)
    u = np.mean([chord_parameters(g[:, j]) for j in range(g.shape[1])], axis=0)
    v = np.mean([chord_parameters(g[i, :]) for i in range(g.shape[0])], axis=0)
    u[0], u[-1], v[0], v[-1] = 0.0, 1.0, 0.0, 1.0
    return u, v


def fit_surface(grid: np.ndarray, nu: int, nv: int, pu: int, pv: int, params=None):
    """(poles (nu, nv, 3), (u, v) parameters, max distance between each grid point and the fitted surface at its parameters)."""
    g = np.asarray(grid, float)
    u, v = params if params is not None else surface_parameters(g)
    bu, bv = basis_matrix(u, nu, pu), basis_matrix(v, nv, pv)
    rows = np.stack([_solve_poles(bv, g[i]) for i in range(g.shape[0])])              # (mu, nv, 3): poles of each row curve
    cols = [_solve_poles(bu, rows[:, j]) for j in range(nv)]                           # each (nu, 3)
    poles = np.stack(cols, axis=1)                                                      # (nu, nv, 3)
    fitted = np.einsum("ia,jb,abk->ijk", bu, bv, poles)
    return poles, (u, v), float(np.max(np.linalg.norm(fitted - g, axis=2)))


def smallest_curve_fit(points: np.ndarray, p: int, tol: float, max_poles: int):
    """Smallest pole count (>= p + 1) whose fit stays within ``tol`` of the samples (growth search then bisection); returns
    (poles, parameters, deviation, n)."""
    n = p + 1
    best = fit_curve(points, n, p)
    if best[2] <= tol:
        return best + (n,)
    low, high = n, None
    while n < max_poles:
        n = min(max_poles, max(n + 1, int(n * 1.6)))
        trial = fit_curve(points, n, p)
        best = trial
        if trial[2] <= tol:
            high = n
            break
        low = n
    if high is None:                                                    # the tolerance cannot be reached with ``max_poles`` poles
        return best + (n,)
    while high - low > 1:
        mid = (low + high) // 2
        trial = fit_curve(points, mid, p)
        if trial[2] <= tol:
            high, best = mid, trial
        else:
            low = mid
    return best + (high,)


def smallest_surface_fit(grid: np.ndarray, pu: int, pv: int, tol: float, max_poles: int):
    """Small (nu, nv) reaching ``tol``: from the minimum, grow by one or by about 40 % more rows or columns (the choice that lowers the
    deviation most) until the fit is within ``tol`` or stops improving; returns (poles, parameters, deviation, nu, nv)."""
    params = surface_parameters(grid)
    nu, nv = pu + 1, pv + 1
    best = fit_surface(grid, nu, nv, pu, pv, params)
    mu, mv = grid.shape[:2]
    stalled = 0
    while best[2] > tol:
        trials = []
        cap_u, cap_v = min(max_poles, mu - 1), min(max_poles, mv - 1)
        for step in (1, max(2, int(0.4 * nu))):                           # a short and a long step: the error is not monotonic in the count
            if nu < cap_u:
                trials.append((min(cap_u, nu + step), nv))
        for step in (1, max(2, int(0.4 * nv))):
            if nv < cap_v:
                trials.append((nu, min(cap_v, nv + step)))
        if not trials:
            break
        scored = [(fit_surface(grid, a, b, pu, pv, params), a, b) for a, b in trials]
        trial, a, b = min(scored, key=lambda s: s[0][2])
        stalled = stalled + 1 if trial[2] > 0.98 * best[2] else 0
        best, nu, nv = trial, a, b
        if stalled >= 4:                                                  # the data cannot be fitted much better with more poles
            break
    return best + (nu, nv)
