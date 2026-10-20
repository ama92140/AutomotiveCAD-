# -*- coding: utf-8 -*-
"""Spline through points with tangent / curvature constraints at chosen points (CATIA « Courbe », dialog « Spline Definition »).

Method (our choice, CATIA's own is not read): a global C2 cubic spline through the points gives, at every node, a position,
a velocity and an acceleration. Constrained nodes override them:

  tangent   : velocity = unit(direction) * tension * |velocity of the unconstrained spline|   (tension 1 keeps the speed)
  curvature : needs a tangent; the acceleration gets the normal part |v|^2 / R along the curvature direction projected
              perpendicular to the tangent (CATIA: "projected onto a plane normal to the tangent"), and keeps the tangential
              part of the unconstrained acceleration.

Spans between consecutive nodes are quintic Hermite curves of these data, so every constraint is met exactly and the curve is C2
at every node (the data are shared by neighbouring spans). Unconstrained spans reproduce the cubic spline.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


class SplineError(ValueError):
    """Invalid spline input (typed by the caller)."""


@dataclass
class Nodes:
    t: np.ndarray            # parameter at each node (chord length), closed curves repeat the first node at the end
    p: np.ndarray            # (m, 3) positions
    v: np.ndarray            # (m, 3) first derivatives w.r.t. t
    a: np.ndarray            # (m, 3) second derivatives w.r.t. t
    closed: bool = False


def chord_parameters(points, closed: bool) -> np.ndarray:
    p = np.asarray(points, float)
    pts = np.vstack([p, p[:1]]) if closed else p
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    if np.any(seg <= 1e-12):
        raise SplineError("two consecutive points coincide")
    return np.concatenate([[0.0], np.cumsum(seg)])


def _second_derivatives(p, t, closed):
    """Second derivatives M_i of the C2 cubic spline (parabolic runout ends, or periodic when closed); p has the closing point repeated."""
    n = len(p) - 1 if closed else len(p)
    h = np.diff(t)
    if closed:
        a = np.zeros((n, n))
        rhs = np.zeros((n, 3))
        for i in range(n):
            hm, hp = h[i - 1], h[i]
            a[i, i] = 2.0 * (hm + hp)
            a[i, (i - 1) % n] += hm
            a[i, (i + 1) % n] += hp
            rhs[i] = 6.0 * ((p[i + 1] - p[i]) / hp - (p[i] - p[i - 1 if i else n - 1]) / hm)
        m = np.linalg.solve(a, rhs)
        return np.vstack([m, m[:1]])
    m = np.zeros((n, 3))
    if n > 2:
        a = np.zeros((n - 2, n - 2))
        rhs = np.zeros((n - 2, 3))
        for r in range(n - 2):
            i = r + 1
            a[r, r] = 2.0 * (h[i - 1] + h[i])
            if r > 0:
                a[r, r - 1] = h[i - 1]
            if r < n - 3:
                a[r, r + 1] = h[i]
            rhs[r] = 6.0 * ((p[i + 1] - p[i]) / h[i] - (p[i] - p[i - 1]) / h[i - 1])
        # parabolic runout (M_0 = M_1, M_{n-1} = M_{n-2}) instead of the natural M = 0: far better on arcs, no flattening at the ends
        a[0, 0] += h[0]
        a[-1, -1] += h[n - 2]
        m[1:-1] = np.linalg.solve(a, rhs)
        m[0], m[-1] = m[1], m[-2]
    return m


def cubic_nodes(points, closed: bool = False) -> Nodes:
    """Unconstrained C2 cubic spline data at the nodes (the starting point of ``constrained_nodes``)."""
    p = np.asarray(points, float)
    if len(p) < 2 or (closed and len(p) < 3):
        raise SplineError("not enough points")
    t = chord_parameters(p, closed)
    pts = np.vstack([p, p[:1]]) if closed else p
    m = _second_derivatives(pts, t, closed)
    h = np.diff(t)
    v = np.zeros_like(pts)
    v[:-1] = (pts[1:] - pts[:-1]) / h[:, None] - h[:, None] * (2.0 * m[:-1] + m[1:]) / 6.0
    v[-1] = (pts[-1] - pts[-2]) / h[-1] + h[-1] * (2.0 * m[-1] + m[-2]) / 6.0
    return Nodes(t, pts, v, m, closed)


def _unit(x):
    n = float(np.linalg.norm(x))
    return x / n if n > 1e-15 else None


def constrained_nodes(points, closed=False, tangents=None, tensions=None, curvature_dirs=None, radii=None,
                      start_direction=None, end_direction=None) -> Nodes:
    """Nodes with the requested constraints applied.

    ``tangents[i]``: direction or None; ``tensions[i]``: positive factor (default 1); ``curvature_dirs[i]`` / ``radii[i]``:
    curvature direction (or None: the natural normal) and radius (None: no curvature constraint). ``start_direction`` and
    ``end_direction`` are tangents of the first and last point (the Wilson-Fowler style end conditions)."""
    nodes = cubic_nodes(points, closed)
    n = len(np.asarray(points, float))
    tangents = list(tangents) if tangents is not None else [None] * n
    tensions = list(tensions) if tensions is not None else [1.0] * n
    curvature_dirs = list(curvature_dirs) if curvature_dirs is not None else [None] * n
    radii = list(radii) if radii is not None else [None] * n
    for name, seq in (("tangents", tangents), ("tensions", tensions), ("curvature_dirs", curvature_dirs), ("radii", radii)):
        if len(seq) != n:
            raise SplineError("%s: %d entries for %d points" % (name, len(seq), n))
    if start_direction is not None and tangents[0] is None:
        tangents[0] = start_direction
    if end_direction is not None and tangents[-1] is None:
        tangents[-1] = end_direction
    v, a = nodes.v.copy(), nodes.a.copy()
    for i in range(n):
        d = tangents[i]
        r = radii[i]
        if r is not None and d is None:
            raise SplineError("point %d: a curvature constraint needs a tangent constraint at the same point" % (i + 1))
        if d is None:
            continue
        u = _unit(np.asarray(d, float))
        if u is None:
            raise SplineError("point %d: null tangent direction" % (i + 1))
        tension = 1.0 if tensions[i] is None else float(tensions[i])
        if tension <= 0.0:
            raise SplineError("point %d: the tangent tension must be positive" % (i + 1))
        speed = float(np.linalg.norm(nodes.v[i])) * tension
        v[i] = u * speed
        if r is not None:
            if r <= 0.0:
                raise SplineError("point %d: the curvature radius must be positive" % (i + 1))
            cd = curvature_dirs[i]
            normal = None
            if cd is not None:
                c = np.asarray(cd, float)
                normal = _unit(c - np.dot(c, u) * u)                    # projected on the plane normal to the tangent
            if normal is None:
                natural = nodes.a[i] - np.dot(nodes.a[i], u) * u
                normal = _unit(natural)
            if normal is None:
                raise SplineError("point %d: the curvature direction is parallel to the tangent" % (i + 1))
            a[i] = np.dot(nodes.a[i], u) * u + (speed * speed / r) * normal
        else:
            a[i] = nodes.a[i]
    if nodes.closed:                                   # the closing node repeats node 0
        v[-1], a[-1] = v[0], a[0]
    return Nodes(nodes.t, nodes.p, v, a, nodes.closed)


def hermite5(p0, v0, a0, p1, v1, a1, h, s):
    """Quintic Hermite curve on a span of length ``h`` in parameter, evaluated at fractions ``s`` in [0, 1]: (points, d1, d2)."""
    s = np.asarray(s, float)[:, None]
    s2, s3, s4, s5 = s * s, s ** 3, s ** 4, s ** 5
    h00 = 1 - 10 * s3 + 15 * s4 - 6 * s5
    h10 = s - 6 * s3 + 8 * s4 - 3 * s5
    h20 = 0.5 * s2 - 1.5 * s3 + 1.5 * s4 - 0.5 * s5
    h01 = 10 * s3 - 15 * s4 + 6 * s5
    h11 = -4 * s3 + 7 * s4 - 3 * s5
    h21 = 0.5 * s3 - s4 + 0.5 * s5
    pts = h00 * p0 + h10 * h * v0 + h20 * h * h * a0 + h01 * p1 + h11 * h * v1 + h21 * h * h * a1
    d00 = -30 * s2 + 60 * s3 - 30 * s4
    d10 = 1 - 18 * s2 + 32 * s3 - 15 * s4
    d20 = s - 4.5 * s2 + 6 * s3 - 2.5 * s4
    d01 = 30 * s2 - 60 * s3 + 30 * s4
    d11 = -12 * s2 + 28 * s3 - 15 * s4
    d21 = 1.5 * s2 - 4 * s3 + 2.5 * s4
    d1 = (d00 * p0 + d10 * h * v0 + d20 * h * h * a0 + d01 * p1 + d11 * h * v1 + d21 * h * h * a1) / h
    e00 = -60 * s + 180 * s2 - 120 * s3
    e10 = -36 * s + 96 * s2 - 60 * s3
    e20 = 1 - 9 * s + 18 * s2 - 10 * s3
    e01 = 60 * s - 180 * s2 + 120 * s3
    e11 = -24 * s + 84 * s2 - 60 * s3
    e21 = 3 * s - 12 * s2 + 10 * s3
    d2 = (e00 * p0 + e10 * h * v0 + e20 * h * h * a0 + e01 * p1 + e11 * h * v1 + e21 * h * h * a1) / (h * h)
    return pts, d1, d2


def sample(nodes: Nodes, per_span: int = 24) -> np.ndarray:
    """Dense points along the curve (nodes included, closed curves end on their first point)."""
    out = []
    s = np.linspace(0.0, 1.0, per_span + 1)
    for i in range(len(nodes.p) - 1):
        h = nodes.t[i + 1] - nodes.t[i]
        pts, _d1, _d2 = hermite5(nodes.p[i], nodes.v[i], nodes.a[i], nodes.p[i + 1], nodes.v[i + 1], nodes.a[i + 1], h, s)
        out.append(pts if i == 0 else pts[1:])
    return np.vstack(out)


def curvature_at_node(nodes: Nodes, i: int) -> float:
    """Curvature |v x a| / |v|^3 of the constructed curve at node ``i`` (exact: the data are the span's end conditions)."""
    v, a = nodes.v[i], nodes.a[i]
    speed = float(np.linalg.norm(v))
    return float(np.linalg.norm(np.cross(v, a))) / speed ** 3 if speed > 0 else 0.0
