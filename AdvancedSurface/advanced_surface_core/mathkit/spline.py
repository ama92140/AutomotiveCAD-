# -*- coding: utf-8 -*-
"""Interpolating cubic spline with circle-osculating tangents
(approximation of CATIA ``CATBasicBodySplineWilsonFohler``).

CATIA only exposes the *name* "Wilson-Fowler". The classic Wilson-Fowler spline
(Boeing) is a chord-parametrised cubic whose node tangents come from the circle
through three consecutive points; that construction is implemented here
(engineering reconstruction, not decompiled code):

* tangent at P_i = tangent of the circle through P_{i-1}, P_i, P_{i+1}, oriented
  along the traversal; collinear triples give the chord direction;
* end tangents from the circle through the first (last) three points, or imposed;
* each span is the cubic Hermite curve with end derivatives ``s_i * T`` where s_i
  is the span's estimated arc length (chord corrected by the turn angle), so the
  parametrisation is close to arc length and circles are reproduced to ~1e-5.

C1 at the nodes, exact node tangents on circles, no overshoot for well-spaced
data. Returned as cubic Bezier spans so it converts to a FreeCAD B-spline
without re-fitting.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from advanced_surface_core.tolerance import Tolerance, default_tolerance

__all__ = ["HermiteSpline", "wilson_fowler", "circle_tangent"]


def _circumcenter(a: np.ndarray, b: np.ndarray, c: np.ndarray):
    """(centre, unit normal of the traversal a->b->c) or None when the points are collinear."""
    ca, cb = a - c, b - c
    w = np.cross(ca, cb)
    w2 = float(np.dot(w, w))
    if w2 <= 0.0:
        return None
    centre = c + np.cross(float(np.dot(ca, ca)) * cb - float(np.dot(cb, cb)) * ca, w) / (2.0 * w2)
    n = np.cross(b - a, c - b)
    nn = float(np.linalg.norm(n))
    return centre, n / nn


def circle_tangent(a, b, c, at: str = "b", tol: Tolerance | None = None) -> np.ndarray:
    """Unit tangent, at point ``at`` ('a', 'b' or 'c'), of the circle through a, b, c,
    oriented along the traversal a -> b -> c.

    Collinear or too-straight triples return the unit chord a -> c.
    """
    tol = tol or default_tolerance()
    a, b, c = (np.asarray(p, float) for p in (a, b, c))
    ac = c - a
    la, lb = float(np.linalg.norm(b - a)), float(np.linalg.norm(c - b))
    chord = ac / np.linalg.norm(ac) if np.linalg.norm(ac) > tol.eps_length else (b - a) / la
    n = np.cross(b - a, c - b)
    nn = float(np.linalg.norm(n))
    # sin(turning angle at b); below a tenth of the angular resolution (0.05 deg) the triple counts as straight
    if la <= tol.eps_length or lb <= tol.eps_length or nn / (la * lb) < np.sin(tol.resolution_angle * 0.1):
        return chord
    centre, normal = _circumcenter(a, b, c)
    p = {"a": a, "b": b, "c": c}[at]
    t = np.cross(normal, p - centre)
    return t / np.linalg.norm(t)


@dataclass
class HermiteSpline:
    """Piecewise cubic Hermite curve through ``points`` (n+1 nodes, n spans)."""
    points: np.ndarray            # (n+1, d)
    tangents: np.ndarray          # (n+1, d) unit node tangents
    lengths: np.ndarray           # (n,) derivative scale of each span (estimated arc length)
    closed: bool = False

    @property
    def spans(self) -> int:
        return len(self.lengths)

    def bezier_poles(self) -> np.ndarray:
        """(n, 4, d) cubic Bezier control polygons, one per span."""
        p, t, L = self.points, self.tangents, self.lengths
        out = np.empty((self.spans, 4, p.shape[1]))
        for i in range(self.spans):
            out[i, 0] = p[i]
            out[i, 1] = p[i] + t[i] * L[i] / 3.0
            out[i, 2] = p[i + 1] - t[i + 1] * L[i] / 3.0
            out[i, 3] = p[i + 1]
        return out

    def evaluate(self, span: int, u: float) -> np.ndarray:
        """Point on span ``span`` at local parameter u in [0, 1]."""
        b = self.bezier_poles()[span]
        s = 1.0 - u
        return s ** 3 * b[0] + 3 * s * s * u * b[1] + 3 * s * u * u * b[2] + u ** 3 * b[3]

    def derivative(self, span: int, u: float) -> np.ndarray:
        """d/du on the span (norm ~ chord length at the nodes)."""
        b = self.bezier_poles()[span]
        s = 1.0 - u
        return 3 * (s * s * (b[1] - b[0]) + 2 * s * u * (b[2] - b[1]) + u * u * (b[3] - b[2]))

    def sample(self, per_span: int = 16) -> np.ndarray:
        pts = [self.evaluate(i, k / per_span) for i in range(self.spans) for k in range(per_span)]
        pts.append(self.points[-1])
        return np.array(pts)

    def length(self, per_span: int = 64) -> float:
        s = self.sample(per_span)
        return float(np.sum(np.linalg.norm(np.diff(s, axis=0), axis=1)))


def _unit(v: Sequence[float], tol: Tolerance) -> np.ndarray:
    v = np.asarray(v, float)
    if v.size == 2:
        v = np.append(v, 0.0)
    n = float(np.linalg.norm(v))
    if n <= tol.eps_length:
        raise ValueError("imposed tangent has zero length")
    return v / n


def _arc_scales(P: np.ndarray, T: np.ndarray) -> np.ndarray:
    """Per-span derivative scale: estimated arc length of each span.

    With the angle theta between the span's end tangents, a circular arc of chord L
    has length L * theta / (2 sin(theta/2)). Scaling the Hermite derivatives by the
    arc length instead of the chord removes the systematic ~theta^2/24 under-shoot
    (0.6 % for 22.5 deg spans). Straight spans (theta -> 0) get the chord.
    """
    chord = np.linalg.norm(np.diff(P, axis=0), axis=1)
    cosang = np.clip(np.einsum("ij,ij->i", T[:-1], T[1:]), -1.0, 1.0)
    theta = np.arccos(cosang)
    theta = np.minimum(theta, 0.9 * np.pi)          # avoid the pi singularity of chord/arc
    ratio = np.ones_like(theta)
    nz = theta > 1e-9
    ratio[nz] = theta[nz] / (2.0 * np.sin(0.5 * theta[nz]))
    return chord * ratio


def wilson_fowler(points: Sequence[Sequence[float]], *, closed: bool = False,
                  start_tangent: Sequence[float] | None = None,
                  end_tangent: Sequence[float] | None = None,
                  tol: Tolerance | None = None) -> HermiteSpline:
    """Interpolate ``points`` (2D or 3D) with circle-osculating node tangents.

    ``closed``: the curve returns to the first point with a continuous tangent
    (a duplicated last point is dropped). ``start_tangent`` / ``end_tangent``
    override the end tangents of an open curve.
    """
    tol = tol or default_tolerance()
    P = np.asarray(points, float)
    if P.ndim != 2 or P.shape[1] not in (2, 3):
        raise ValueError("points must be an (n, 2) or (n, 3) array")
    dim = P.shape[1]
    P3 = np.hstack([P, np.zeros((len(P), 1))]) if dim == 2 else P.copy()
    if len(P3) < 2:
        raise ValueError("at least 2 points are required")
    if closed:
        if len(P3) < 3:
            raise ValueError("a closed spline needs at least 3 points")
        if np.linalg.norm(P3[0] - P3[-1]) <= tol.resolution_length:
            P3 = P3[:-1]
        P3 = np.vstack([P3, P3[0]])
    if np.any(np.linalg.norm(np.diff(P3, axis=0), axis=1) <= tol.resolution_length):
        raise ValueError("consecutive points closer than the resolution (%g)" % tol.resolution_length)
    n = len(P3)
    T = np.zeros_like(P3)
    if n == 2:
        T[:] = (P3[1] - P3[0]) / np.linalg.norm(P3[1] - P3[0])
    elif closed:
        ring = P3[:-1]
        m = len(ring)
        for i in range(m):
            T[i] = circle_tangent(ring[i - 1], ring[i], ring[(i + 1) % m], "b", tol)
        T[-1] = T[0]
    else:
        for i in range(1, n - 1):
            T[i] = circle_tangent(P3[i - 1], P3[i], P3[i + 1], "b", tol)
        T[0] = circle_tangent(P3[0], P3[1], P3[2], "a", tol)
        T[-1] = circle_tangent(P3[-3], P3[-2], P3[-1], "c", tol)
    if not closed:
        if start_tangent is not None:
            T[0] = _unit(start_tangent, tol)
        if end_tangent is not None:
            T[-1] = _unit(end_tangent, tol)
    return HermiteSpline(P3[:, :dim].copy(), T[:, :dim].copy(), _arc_scales(P3, T), closed)
