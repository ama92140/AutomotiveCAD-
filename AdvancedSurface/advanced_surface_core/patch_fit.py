# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface core — Patch : surface B-spline ajustée par moindres carrés à des points dispersés (points, échantillons de courbes)

Aucune dépendance à FreeCAD : numpy seulement.

Principe (Rhino « Patch », Alias / NX « Through points », Geomagic « Surface fitting ») :
  1. paramétrage : les points sont projetés sur le meilleur plan (analyse en composantes principales) ou, avec une surface de départ,
     sur cette surface ; (u, v) est ramené à [0, 1]^2 ;
  2. les pôles x (nu x nv x 3) minimisent    |B x - d|^2 + lambda E(x) + mu |x - x0|^2   où B est la matrice des fonctions de base produit
     tensoriel évaluées aux paramètres des points, E l'énergie de plaque mince (ou de variation de courbure) des pôles, x0 les pôles de
     la surface de départ ;
  3. la rigidité fixe lambda = rigidité * 1e-2 * tr(B'B) / tr(E) : une grande rigidité donne le plan moyen, une rigidité nulle
     l'interpolation la plus libre (les pôles sans point voisin restent contraints par une régularisation minime).
"""

import math
from typing import Optional, Tuple

import numpy as np

from advanced_surface_core import fairing as FA
from advanced_surface_core import nurbs_fit as NF


def plane_frame(points: np.ndarray):
    """(centre, e1, e2, normal) of the least-squares plane of the points (principal axes, e1 along the largest spread)."""
    pts = np.asarray(points, float)
    c = pts.mean(axis=0)
    _u, _s, vt = np.linalg.svd(pts - c, full_matrices=False)
    e1, e2 = vt[0], vt[1] if len(vt) > 1 else np.zeros(3)
    n = np.cross(e1, e2)
    norm = np.linalg.norm(n)
    if norm < 1e-12:                                      # collinear points: any plane containing the line
        helper = np.array([0.0, 0.0, 1.0]) if abs(e1[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
        e2 = np.cross(helper, e1)
        e2 /= np.linalg.norm(e2)
        n = np.cross(e1, e2)
        norm = 1.0
    return c, e1, e2, n / norm


def plane_parameters(points: np.ndarray, margin: float = 0.0):
    """(uv in [0, 1]^2, (origin, e1, e2, size1, size2)) of points projected on their best plane (``margin`` = share of each side)."""
    pts = np.asarray(points, float)
    c, e1, e2, _n = plane_frame(pts)
    s, t = (pts - c) @ e1, (pts - c) @ e2
    s0, s1, t0, t1 = s.min(), s.max(), t.min(), t.max()
    ds, dt = max(s1 - s0, 1e-9), max(t1 - t0, 1e-9)
    s0, s1, t0, t1 = s0 - margin * ds, s1 + margin * ds, t0 - margin * dt, t1 + margin * dt
    ds, dt = s1 - s0, t1 - t0
    uv = np.stack([(s - s0) / ds, (t - t0) / dt], axis=1)
    return uv, (c + s0 * e1 + t0 * e2, e1, e2, ds, dt)


def plane_poles(nu: int, nv: int, pu: int, pv: int, frame) -> np.ndarray:
    """Poles of the flat patch of the given frame (exact: B-splines reproduce linear functions)."""
    origin, e1, e2, ds, dt = frame
    gu = FA.greville(np.repeat(*NF.uniform_knots(nu, pu)), pu)
    gv = FA.greville(np.repeat(*NF.uniform_knots(nv, pv)), pv)
    return origin + gu[:, None, None] * ds * e1 + gv[None, :, None] * dt * e2


def design_matrix(uv: np.ndarray, nu: int, nv: int, pu: int, pv: int) -> np.ndarray:
    """(K, nu * nv) matrix of the tensor-product basis functions at the parameters ``uv``."""
    bu, bv = NF.basis_matrix(uv[:, 0], nu, pu), NF.basis_matrix(uv[:, 1], nv, pv)
    return np.einsum("ka,kb->kab", bu, bv).reshape(len(uv), nu * nv)


def energy_gram(nu: int, nv: int, pu: int, pv: int, order: int = 2) -> np.ndarray:
    """(nu nv, nu nv) Gram matrix of the plate energy (order 2) or the curvature-variation energy (order 3) of the poles."""
    gu = FA.greville(np.repeat(*NF.uniform_knots(nu, pu)), pu)
    gv = FA.greville(np.repeat(*NF.uniform_knots(nv, pv)), pv)
    total = np.zeros((nu * nv, nu * nv))
    for a in range(order + 1):
        du, wu = FA.divided_difference(gu, a)
        dv, wv = FA.divided_difference(gv, order - a)
        total += math.comb(order, a) * np.kron(du.T @ (wu[:, None] * du), dv.T @ (wv[:, None] * dv))
    return total


def fit_patch(points: np.ndarray, uv: np.ndarray, nu: int, nv: int, pu: int = 3, pv: int = 3, stiffness: float = 1.0,
              x0: Optional[np.ndarray] = None, attraction: float = 0.0, fixed: Optional[np.ndarray] = None, order: int = 2):
    """(poles (nu, nv, 3), info) of the regularised least-squares patch.

    ``x0`` (nu, nv, 3) are the poles of the start surface (attraction ``attraction`` >= 0 pulls the patch to them) and ``fixed``
    an optional boolean (nu, nv) mask of the poles imposed equal to ``x0``."""
    pts = np.asarray(points, float)
    n = nu * nv
    b = design_matrix(uv, nu, nv, pu, pv)
    btb, btd = b.T @ b, b.T @ pts
    gram = energy_gram(nu, nv, pu, pv, order)
    scale = float(np.trace(btb)) / max(float(np.trace(gram)), 1e-300)
    lam = max(stiffness, 0.0) * 1e-2 * scale
    system = btb + lam * gram + 1e-9 * float(np.trace(btb)) / n * np.eye(n)
    rhs = btd.copy()
    if x0 is not None and attraction > 0.0:
        mu = attraction * 1e-2 * float(np.trace(btb)) / n
        system += mu * np.eye(n)
        rhs += mu * x0.reshape(n, 3)
    x = np.zeros((n, 3)) if x0 is None else x0.reshape(n, 3).copy()
    free = np.ones(n, bool) if fixed is None else ~fixed.reshape(n)
    if not free.any():
        raise ValueError("tous les pôles sont figés")
    if fixed is not None and fixed.any():
        rhs = rhs - system[:, ~free] @ x[~free]
    sol = np.linalg.solve(system[np.ix_(free, free)], rhs[free])
    x[free] = sol
    residual = np.linalg.norm(b @ x - pts, axis=1)
    return x.reshape(nu, nv, 3), {"max_deviation": float(residual.max()), "rms": float(np.sqrt(np.mean(residual ** 2))),
                                  "lambda": lam, "points": int(len(pts))}
