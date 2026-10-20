# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — droites tangentes (CATIA « Droite » de type Tangente).

  Mono-tangente : droite passant par un point et tangente à une courbe plane (le point est le début de la droite).
  Bi-tangente   : droite tangente à deux courbes planes coplanaires (de la tangence sur la courbe 1 à celle sur la courbe 2).

Les solutions sont énumérées dans un ordre stable (paramètre croissant) ; l'interface les parcourt avec « Solution suivante ».
"""

import numpy as np

import FreeCAD as App

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.mathkit import solvex
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_core.wireframe import construct as C


def _v(vec):
    return np.array([vec.x, vec.y, vec.z], float)


def _at(edge, u):
    return _v(edge.valueAt(float(u))), _v(edge.tangentAt(float(u)))


def common_plane_normal(edges):
    """Normal of the plane holding all the curves, or an error when they are not planar / coplanar."""
    pts = []
    for e in edges:
        pts.extend(_v(e.valueAt(u)) for u in np.linspace(e.FirstParameter, e.LastParameter, 25))
    try:
        plane, rms = C.plane_mean(pts)
    except AsInputError:
        rms, plane = None, None
    if plane is None or rms > default_tolerance().resolution_length * 10:
        raise AsInputError("AS_INPUT_INVALID", "Droite tangente : les courbes doivent être planes (et coplanaires).",
                           location="Wireframe", data={"field": "Line1"})
    return plane.normal


def mono_tangent_points(edge, point):
    """Tangency points on ``edge`` of the lines through ``point`` tangent to it, by increasing parameter."""
    tol = default_tolerance()
    n = common_plane_normal([edge])
    point = np.asarray(point, float)

    def g(u):
        c, t = _at(edge, u)
        return float(np.dot(np.cross(c - point, t), n))

    roots = solvex.solve_roots(g, edge.FirstParameter, edge.LastParameter, method="adaptive", samples=120, tol=tol)
    out = []
    for u in sorted(roots):
        c, _t = _at(edge, u)
        if np.linalg.norm(c - point) > 10 * tol.resolution_length:
            out.append(c)
    return out


def bi_tangent_segments(e1, e2, samples=60):
    """(point on e1, point on e2) of the common tangent lines of two coplanar planar curves."""
    tol = default_tolerance()
    n = common_plane_normal([e1, e2])
    us = np.linspace(e1.FirstParameter, e1.LastParameter, samples)
    vs = np.linspace(e2.FirstParameter, e2.LastParameter, samples)
    c1, t1 = zip(*[_at(e1, u) for u in us])
    c2, t2 = zip(*[_at(e2, v) for v in vs])
    c1, t1, c2, t2 = np.array(c1), np.array(t1), np.array(c2), np.array(t2)
    w = c2[None, :, :] - c1[:, None, :]                                           # [i, j] : C2(v_j) - C1(u_i)
    f1 = np.einsum("ijk,ijk->ij", np.cross(w, t1[:, None, :]), np.broadcast_to(n, w.shape))
    f2 = np.einsum("ijk,ijk->ij", np.cross(w, t2[None, :, :]), np.broadcast_to(n, w.shape))

    def changes(f):
        cell = np.stack([f[:-1, :-1], f[1:, :-1], f[:-1, 1:], f[1:, 1:]])
        return (cell.min(axis=0) <= 0.0) & (cell.max(axis=0) >= 0.0)

    seeds = np.argwhere(changes(f1) & changes(f2))
    du, dv = (e1.LastParameter - e1.FirstParameter), (e2.LastParameter - e2.FirstParameter)

    def residual(x):
        a, ta = _at(e1, x[0])
        b, tb = _at(e2, x[1])
        d = b - a
        return np.array([np.dot(np.cross(d, ta), n), np.dot(np.cross(d, tb), n)]), np.linalg.norm(d)

    found = []
    for i, j in seeds:
        x = np.array([0.5 * (us[i] + us[i + 1]), 0.5 * (vs[j] + vs[j + 1])])
        ok = False
        for _ in range(40):
            r, _dist = residual(x)
            if np.max(np.abs(r)) < 1e-10:
                ok = True
                break
            jac = np.zeros((2, 2))
            for k, h in enumerate((1e-6 * du, 1e-6 * dv)):
                xp = x.copy()
                xp[k] += h
                jac[:, k] = (residual(xp)[0] - r) / h
            try:
                x = x - np.linalg.solve(jac, r)
            except np.linalg.LinAlgError:
                break
            if not (e1.FirstParameter - 1e-9 <= x[0] <= e1.LastParameter + 1e-9
                    and e2.FirstParameter - 1e-9 <= x[1] <= e2.LastParameter + 1e-9):
                break
        if not ok:
            continue
        a, _ = _at(e1, x[0])
        b, _ = _at(e2, x[1])
        if np.linalg.norm(b - a) <= 10 * tol.resolution_length:                 # the curves meet : not a tangent line
            continue
        if not any(np.linalg.norm(a - pa) < 1e-6 and np.linalg.norm(b - pb) < 1e-6 for pa, pb in found):
            found.append((a, b))
    found.sort(key=lambda s: (round(float(e1.Curve.parameter(App.Vector(*s[0]))), 6), round(float(e2.Curve.parameter(App.Vector(*s[1]))), 6)))
    return found
