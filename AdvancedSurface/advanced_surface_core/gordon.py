# -*- coding: utf-8 -*-
"""Gordon surface through a net of section curves and guide curves.

A loft with guides must contain both families of curves. The Gordon construction does it exactly:

    S(u, v) = sum_i L_i(u) C_i(v)  +  sum_j M_j(v) G_j(u)  -  sum_ij L_i(u) M_j(v) P_ij

``C_i`` are the sections, ``G_j`` the guides, ``P_ij`` their intersections and ``L_i``/``M_j`` cardinal
(natural cubic spline) blending functions with ``L_i(u_k) = delta_ik``. Sections and guides are described
by *arc-length fractions* in [0, 1]; ``section_nodes``/``guide_nodes`` map the common (u, v) parameters of the
net onto those fractions so every curve passes through its crossings at the right parameter.
"""
from __future__ import annotations

from typing import Callable, Sequence

import numpy as np


class NetError(ValueError):
    """The curve net cannot define a surface (inconsistent order or crossings)."""


def natural_spline_weights(knots: Sequence[float], x: Sequence[float]) -> np.ndarray:
    """Cardinal weights W[k, i]: value at ``x[k]`` of the natural cubic spline equal to delta_i at the knots.

    Linear outside the knots. One knot gives weight 1; two knots give linear interpolation."""
    t = np.asarray(knots, float)
    x = np.atleast_1d(np.asarray(x, float))
    m = len(t)
    if m == 0 or np.any(np.diff(t) <= 0):
        raise NetError("knots must be strictly increasing")
    if m == 1:
        return np.ones((len(x), 1))
    if m == 2:
        w0 = (t[1] - x) / (t[1] - t[0])
        return np.stack([w0, 1.0 - w0], axis=1)
    h = np.diff(t)
    a = np.zeros((m - 2, m - 2))
    for r in range(m - 2):
        a[r, r] = 2.0 * (h[r] + h[r + 1])
        if r > 0:
            a[r, r - 1] = h[r]
        if r < m - 3:
            a[r, r + 1] = h[r + 1]
    ainv = np.linalg.inv(a)
    out = np.zeros((len(x), m))
    seg = np.clip(np.searchsorted(t, x, side="right") - 1, 0, m - 2)
    for i in range(m):
        y = np.zeros(m)
        y[i] = 1.0
        rhs = 6.0 * (np.diff(y)[1:] / h[1:] - np.diff(y)[:-1] / h[:-1])
        mom = np.zeros(m)
        mom[1:-1] = ainv @ rhs
        k = seg
        hk = h[k]
        d0, d1 = x - t[k], t[k + 1] - x
        val = (mom[k] * d1 ** 3 + mom[k + 1] * d0 ** 3) / (6.0 * hk) \
            + (y[k] / hk - mom[k] * hk / 6.0) * d1 + (y[k + 1] / hk - mom[k + 1] * hk / 6.0) * d0
        lo, hi = x < t[0], x > t[-1]
        if lo.any():
            slope = (y[1] - y[0]) / h[0] - h[0] * mom[1] / 6.0
            val[lo] = y[0] + slope * (x[lo] - t[0])
        if hi.any():
            slope = (y[-1] - y[-2]) / h[-1] + h[-1] * mom[-2] / 6.0
            val[hi] = y[-1] + slope * (x[hi] - t[-1])
        out[:, i] = val
    return out


def _nodes(hits: Sequence[float], params: Sequence[float]) -> np.ndarray:
    """(fraction, parameter) nodes of one curve: its ends plus its crossings, merged and checked monotone."""
    nodes = [(0.0, 0.0)]
    for f, p in zip(hits, params):
        nodes.append((float(f), float(p)))
    nodes.append((1.0, 1.0))
    merged = [nodes[0]]
    for f, p in nodes[1:]:
        if abs(f - merged[-1][0]) < 1e-9 and abs(p - merged[-1][1]) < 1e-9:
            continue
        if f <= merged[-1][0] + 1e-9 or p <= merged[-1][1] + 1e-9:
            raise NetError("crossings are not in the same order on every curve")
        merged.append((f, p))
    return np.array(merged)


def build_net(section_hits: np.ndarray, guide_hits: np.ndarray):
    """Common parameters and per-curve fraction maps from the crossing fractions.

    ``section_hits[i, j]``: fraction of section ``i`` where guide ``j`` crosses it;
    ``guide_hits[j, i]``: fraction of guide ``j`` where section ``i`` crosses it.
    Returns ``(u_knots, v_knots, section_nodes, guide_nodes)``; nodes are arrays of (fraction, parameter)."""
    sh, gh = np.asarray(section_hits, float), np.asarray(guide_hits, float)
    m, n = sh.shape
    if gh.shape != (n, m):
        raise NetError("inconsistent crossing tables")
    v_knots = sh.mean(axis=0)
    u_knots = gh.mean(axis=0)
    section_nodes = [_nodes(sh[i], v_knots) for i in range(m)]
    guide_nodes = [_nodes(gh[j], u_knots) for j in range(n)]
    return u_knots, v_knots, section_nodes, guide_nodes


def param_to_fraction(nodes: np.ndarray, p: Sequence[float]) -> np.ndarray:
    """Curve fraction for net parameters ``p`` (piecewise linear through the nodes, linear beyond)."""
    p = np.asarray(p, float)
    f, q = nodes[:, 0], nodes[:, 1]
    out = np.interp(p, q, f)
    lo, hi = p < q[0], p > q[-1]
    if lo.any():
        out[lo] = f[0] + (p[lo] - q[0]) * (f[1] - f[0]) / (q[1] - q[0])
    if hi.any():
        out[hi] = f[-1] + (p[hi] - q[-1]) * (f[-1] - f[-2]) / (q[-1] - q[-2])
    return out


def refine(knots: Sequence[float], per_span: int, lo: float | None = None, hi: float | None = None) -> np.ndarray:
    """Sample positions containing every knot, with ``per_span`` extra samples between consecutive knots."""
    k = list(np.asarray(knots, float))
    if lo is not None and lo < k[0] - 1e-12:
        k.insert(0, lo)
    if hi is not None and hi > k[-1] + 1e-12:
        k.append(hi)
    pts = [k[0]]
    for a, b in zip(k, k[1:]):
        pts.extend(a + (b - a) * np.arange(1, per_span + 1) / (per_span + 1))
        pts.append(b)
    return np.array(pts)


def gordon_grid(section_point: Callable[[int, np.ndarray], np.ndarray],
                guide_point: Callable[[int, np.ndarray], np.ndarray],
                u_knots, v_knots, section_nodes, guide_nodes,
                u_samples: np.ndarray, v_samples: np.ndarray) -> np.ndarray:
    """Surface points ``grid[iv, iu]`` of the Gordon surface on the sample parameters.

    ``section_point(i, f)`` / ``guide_point(j, f)`` return the points (len(f), 3) of curve ``i``/``j`` at arc
    fractions ``f``."""
    m, n = len(section_nodes), len(guide_nodes)
    lw = natural_spline_weights(u_knots, u_samples)          # (nu, m)
    mw = natural_spline_weights(v_knots, v_samples)          # (nv, n)
    c = [section_point(i, param_to_fraction(section_nodes[i], v_samples)) for i in range(m)]      # (nv, 3)
    g = [guide_point(j, param_to_fraction(guide_nodes[j], u_samples)) for j in range(n)]          # (nu, 3)
    p = np.array([[section_point(i, param_to_fraction(section_nodes[i], [v_knots[j]]))[0] for j in range(n)]
                  for i in range(m)])                                                              # (m, n, 3)
    grid = np.einsum("ui,ivc->vuc", lw, np.array(c))
    grid += np.einsum("vj,jue->vue", mw, np.array(g))
    grid -= np.einsum("ui,vj,ijc->vuc", lw, mw, p)
    return grid
