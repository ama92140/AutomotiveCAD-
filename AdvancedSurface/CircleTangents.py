# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — cercles tangents à des courbes (CATIA « Cercle » : Bitangent - Point, Centre - Tangente).

  Centre - Tangente : cercle de centre donné tangent à une courbe — le rayon est la distance du centre à un point critique de
                      la distance (minimum ou maximum) ; une solution par point critique, du plus petit rayon au plus grand.
  Bitangent - Point : cercle passant par un point et tangent à deux courbes coplanaires — résolution numérique dans le plan
                      (grille puis Newton) sur des polylignes des courbes ; les droites sont prolongées.

Les solutions sont renvoyées dans un ordre stable pour que « Solution suivante » les parcoure.
"""

import numpy as np

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_core.wireframe import construct as C


def _v(vec):
    return np.array([vec.x, vec.y, vec.z], float)


def polyline(edge, n=600):
    """Points of an edge, a straight one being extended by three times its length at both ends (its supporting line)."""
    pts = np.array([_v(p) for p in edge.discretize(Number=n)])
    if type(edge.Curve).__name__ in ("Line", "LineSegment"):
        d = pts[-1] - pts[0]
        length = float(np.linalg.norm(d))
        if length > 1e-12:
            d = d / length
            pts = np.vstack([pts[0] - 3.0 * length * d, pts, pts[-1] + 3.0 * length * d])
    return pts


def plane_of(points):
    """Plane holding all the points, or an error when they are not coplanar."""
    P = np.asarray(points, float)
    try:
        plane, rms = C.plane_mean(P)
    except AsInputError:
        plane, rms = None, None
    if plane is None or rms > default_tolerance().resolution_length * 10:
        raise AsInputError("AS_INPUT_INVALID", "Cercle tangent : les éléments doivent être coplanaires (et non alignés).",
                           location="Wireframe", data={"field": "Line1"})
    return plane


def _dist_to_polyline(pts, Q, chunk=400):
    """Distance, nearest segment index and its parameter, from each row of ``Q`` to the polyline ``pts`` (same dimension)."""
    a, b = pts[:-1], pts[1:]
    ab = b - a
    l2 = np.einsum("ij,ij->i", ab, ab) + 1e-30
    dist, idx, par = [], [], []
    for start in range(0, len(Q), chunk):
        q = Q[start:start + chunk]
        t = np.clip(np.einsum("mkd,kd->mk", q[:, None, :] - a[None], ab) / l2[None], 0.0, 1.0)
        proj = a[None] + t[..., None] * ab[None]
        d = np.linalg.norm(q[:, None, :] - proj, axis=2)
        i = np.argmin(d, axis=1)
        rows = np.arange(len(q))
        dist.append(d[rows, i])
        idx.append(i)
        par.append(t[rows, i])
    return np.concatenate(dist), np.concatenate(idx), np.concatenate(par)


def _circle(center, normal, radius, toward):
    return C.Circle(np.asarray(center, float), np.asarray(normal, float), float(radius),
                    C._xdir_for(np.asarray(normal, float), np.asarray(toward, float) - np.asarray(center, float)))


# ---------------------------------------------------------------------------
# Centre - Tangente
# ---------------------------------------------------------------------------

def center_tangent(edge, center, normal, n=2000):
    """Circles centred on ``center`` tangent to ``edge``, by increasing radius."""
    tol = default_tolerance()
    center = np.asarray(center, float)
    length = edge.Length
    s = np.linspace(0.0, length, n)
    closed = bool(edge.isClosed())

    def point_at(x):                                                  # by arc length, wrapping on a closed curve
        x = (x % length) if closed else min(max(x, 0.0), length)
        return _v(edge.valueAt(edge.getParameterByLength(float(x))))

    pts = np.array([point_at(x) for x in s])
    d = np.linalg.norm(pts - center, axis=1)
    out = []
    last = n - 1 if closed else n                                     # the closing sample repeats the first one
    for i in range(last):
        if i == 0 and not closed or i == n - 1:
            continue
        prev = d[i - 1] if i > 0 else d[-2]
        nxt = d[i + 1]
        if (d[i] - prev) * (nxt - d[i]) <= 0.0 and (d[i] != prev or d[i] != nxt):
            sign = 1.0 if d[i] <= prev and d[i] <= nxt else -1.0         # minimum, else maximum
            lo, hi = s[i] - length / (n - 1), s[i] + length / (n - 1)
            f = lambda x: sign * float(np.linalg.norm(point_at(x) - center))      # noqa: E731
            for _ in range(60):                                                    # golden-section refinement
                m1, m2 = lo + 0.382 * (hi - lo), lo + 0.618 * (hi - lo)
                if f(m1) < f(m2):
                    hi = m2
                else:
                    lo = m1
            p = point_at(0.5 * (lo + hi))
            r = float(np.linalg.norm(p - center))
            if r > tol.resolution_length and not any(abs(r - q) < 1e-7 and np.linalg.norm(p - pt) < 1e-6 for q, pt in out):
                out.append((r, p))
    if not out:
        raise AsInputError("AS_INPUT_INVALID", "Centre - Tangente : aucun cercle de ce centre n'est tangent à la courbe.",
                           location="Wireframe", data={"field": "Line1"})
    out.sort(key=lambda t: (round(t[0], 9), tuple(np.round(t[1], 9))))
    return [_circle(center, normal, r, p) for r, p in out]


# ---------------------------------------------------------------------------
# Bitangent - Point
# ---------------------------------------------------------------------------

def bitangent_point(e1, e2, point, plane, grid=90):
    """Circles through ``point`` tangent to the curves ``e1`` and ``e2`` (all in ``plane``), by increasing radius."""
    tol = default_tolerance()
    o, n = np.asarray(plane.origin, float), np.asarray(plane.normal, float)
    u, v = plane.basis()
    to2 = lambda X: np.stack([(np.asarray(X) - o) @ u, (np.asarray(X) - o) @ v], axis=-1)       # noqa: E731
    p1, p2 = to2(polyline(e1)), to2(polyline(e2))
    P = to2(np.asarray(point, float))
    allp = np.vstack([p1, p2, P[None]])
    lo, hi = allp.min(axis=0), allp.max(axis=0)
    span = float(max(hi - lo)) or 1.0
    lo, hi = lo - 0.5 * span, hi + 0.5 * span
    closed1, closed2 = bool(e1.isClosed()), bool(e2.isClosed())

    def residual(c):
        q = np.asarray(c, float)[None]
        d1, _i, _t = _dist_to_polyline(p1, q)
        d2, _j, _s = _dist_to_polyline(p2, q)
        r = np.linalg.norm(q[0] - P)
        return np.array([d1[0] - r, d2[0] - r])

    xs, ys = np.linspace(lo[0], hi[0], grid), np.linspace(lo[1], hi[1], grid)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    Q = np.stack([X.ravel(), Y.ravel()], axis=1)
    d1 = _dist_to_polyline(p1, Q)[0].reshape(X.shape)
    d2 = _dist_to_polyline(p2, Q)[0].reshape(X.shape)
    r = np.linalg.norm(Q - P, axis=1).reshape(X.shape)
    f1, f2 = d1 - r, d2 - r

    def changes(f):
        cell = np.stack([f[:-1, :-1], f[1:, :-1], f[:-1, 1:], f[1:, 1:]])
        return (cell.min(axis=0) <= 0.0) & (cell.max(axis=0) >= 0.0)

    found = []
    for i, j in np.argwhere(changes(f1) & changes(f2)):
        c = np.array([0.5 * (xs[i] + xs[i + 1]), 0.5 * (ys[j] + ys[j + 1])])
        ok = False
        for _ in range(40):
            res = residual(c)
            if np.max(np.abs(res)) < 1e-9 * span:
                ok = True
                break
            h = 1e-6 * span
            jac = np.stack([(residual(c + np.array([h, 0.0])) - res) / h, (residual(c + np.array([0.0, h])) - res) / h], axis=1)
            try:
                c = c - np.linalg.solve(jac, res)
            except np.linalg.LinAlgError:
                break
        if not ok or not np.all(np.isfinite(c)):
            continue
        radius = float(np.linalg.norm(c - P))
        if radius <= tol.resolution_length:
            continue
        # a true tangency : the nearest point of each curve must not be an end of an open curve
        tangent = True
        for pts, closed in ((p1, closed1), (p2, closed2)):
            _d, k, t = _dist_to_polyline(pts, c[None])
            if not closed and ((k[0] == 0 and t[0] < 1e-6) or (k[0] == len(pts) - 2 and t[0] > 1 - 1e-6)):
                tangent = False
        if tangent and not any(np.linalg.norm(c - q) < 1e-5 * span for q in found):
            found.append(c)
    if not found:
        raise AsInputError("AS_INPUT_INVALID", "Bitangent - Point : aucun cercle ne passe par le point en étant tangent aux deux courbes.",
                           location="Wireframe", data={"field": "Line1"})
    found.sort(key=lambda c: (round(float(np.linalg.norm(c - P)), 6), round(float(c[0]), 6), round(float(c[1]), 6)))
    out = []
    for c in found:
        centre3 = o + c[0] * u + c[1] * v
        out.append(_circle(centre3, n, float(np.linalg.norm(c - P)), np.asarray(point, float)))
    return out
