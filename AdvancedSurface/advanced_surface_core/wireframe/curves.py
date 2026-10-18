# -*- coding: utf-8 -*-
"""Wireframe curves: conic, helix, spiral, polyline with corner radii, connect curve (pure geometry).

* Conic  : rational quadratic Bezier from two end points + end tangents + the CGM-style
           *parameter* rho (0.5 = parabola, <0.5 ellipse, >0.5 hyperbola) or a passing point
           (``CATTopPConicOperator`` is the CGM operator; the construction below is the textbook
           shoulder-point formulation, not decompiled code).
* Helix / Spiral : sampled analytic curves (``CATTopHelixOperator`` / ``CATTopSpiralOperator``).
* Polyline : vertices with optional corner radii (``CATGSMLineCorner`` / ``CATGSMCornerOpe``).
* Connect curve : G0 line, G1 cubic Bezier, G2 quintic Bezier between two end conditions, with
           tensions (``CATGSMConnect``, ``CATTopCornerBiTgt``-style tangent control).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.tolerance import Tolerance, default_tolerance
from advanced_surface_core.wireframe.construct import line_line_intersection, Line, vec

__all__ = ["Bezier", "conic_from_tangents", "conic_from_passing_point", "helix_points", "spiral_points",
           "polyline_with_corners", "connect_curve", "ConicKind"]


def _invalid(msg: str, **data) -> AsInputError:
    return AsInputError("AS_INPUT_INVALID", msg, location="Wireframe", data=data)


class ConicKind:
    ELLIPSE, PARABOLA, HYPERBOLA = "ellipse", "parabola", "hyperbola"


@dataclass(frozen=True)
class Bezier:
    """(Rational) Bezier curve of any degree."""
    poles: np.ndarray                    # (n+1, 3)
    weights: np.ndarray | None = None    # (n+1,) or None for polynomial

    @property
    def degree(self) -> int:
        return len(self.poles) - 1

    def _bernstein_eval(self, values: np.ndarray, u: float) -> np.ndarray:
        pts = values.copy().astype(float)
        for r in range(1, len(pts)):
            pts[:len(pts) - r] = (1.0 - u) * pts[:len(pts) - r] + u * pts[1:len(pts) - r + 1]
        return pts[0]

    def point(self, u: float) -> np.ndarray:
        if self.weights is None:
            return self._bernstein_eval(self.poles, u)
        w = self.weights.reshape(-1, 1)
        num = self._bernstein_eval(self.poles * w, u)
        den = self._bernstein_eval(w, u)
        return num / den[0]

    def _poly_derivative(self, values: np.ndarray, u: float, order: int) -> np.ndarray:
        p = values
        for _ in range(order):
            if len(p) < 2:
                return np.zeros(values.shape[1])
            p = (len(p) - 1) * np.diff(p, axis=0)
        return self._bernstein_eval(p, u)

    def derivative(self, u: float, order: int = 1) -> np.ndarray:
        """d^order C / du^order (order 1 or 2), exact for polynomial and rational curves."""
        if order not in (1, 2):
            raise ValueError("order must be 1 or 2")
        if self.weights is None:
            return self._poly_derivative(self.poles, u, order)
        w = self.weights.reshape(-1, 1)
        A = self.poles * w
        c = self.point(u)
        w0 = float(self._bernstein_eval(w, u)[0])
        a1 = self._poly_derivative(A, u, 1)
        w1 = float(self._poly_derivative(w, u, 1)[0])
        d1 = (a1 - w1 * c) / w0
        if order == 1:
            return d1
        a2 = self._poly_derivative(A, u, 2)
        w2 = float(self._poly_derivative(w, u, 2)[0])
        return (a2 - 2.0 * w1 * d1 - w2 * c) / w0

    def tangent(self, u: float) -> np.ndarray:
        d = self.derivative(u)
        return d / np.linalg.norm(d)

    def curvature_vector(self, u: float) -> np.ndarray:
        """Curvature vector kappa * N at u."""
        d1, d2 = self.derivative(u, 1), self.derivative(u, 2)
        s2 = float(np.dot(d1, d1))
        if s2 == 0.0:
            return np.zeros(3)
        return (d2 - float(np.dot(d2, d1)) / s2 * d1) / s2

    def sample(self, n: int = 64) -> np.ndarray:
        return np.array([self.point(u) for u in np.linspace(0.0, 1.0, n)])


# ------------------------------------------------------------------------- conic
def conic_from_tangents(p0, t0, p2, t2, rho: float = 0.5, tol: Tolerance | None = None):
    """Conic arc from P0 (tangent t0) to P2 (tangent t2) with shoulder parameter ``rho`` in (0, 1).

    Both tangents are *travel directions* (t0 leaving P0, t2 arriving at P2). Returns (Bezier, kind).
    """
    tol = tol or default_tolerance()
    if not (0.0 < rho < 1.0):
        raise _invalid("Le paramètre de conique doit être dans ]0, 1[ (0.5 = parabole).", rho=rho)
    p0, p2 = vec(p0), vec(p2)
    t0, t2 = vec(t0), vec(t2)
    if np.linalg.norm(p2 - p0) <= tol.resolution_length:
        raise _invalid("Points de début et de fin confondus.")
    l0, l2 = Line(p0, t0 / np.linalg.norm(t0)), Line(p2, t2 / np.linalg.norm(t2))
    p1 = line_line_intersection(l0, l2, tol)
    if p1 is None:
        raise _invalid("Les tangentes ne se coupent pas : conique indéterminée (tangentes parallèles ou gauches).")
    if float(np.dot(p1 - p0, l0.direction)) <= tol.resolution_length or \
            float(np.dot(p2 - p1, l2.direction)) <= tol.resolution_length:
        raise _invalid("Le sommet des tangentes est du mauvais côté : tangentes incompatibles avec un arc de conique.")
    w = rho / (1.0 - rho)
    kind = ConicKind.PARABOLA if abs(w - 1.0) <= 1e-12 else (ConicKind.ELLIPSE if w < 1.0 else ConicKind.HYPERBOLA)
    return Bezier(np.array([p0, p1, p2]), np.array([1.0, w, 1.0])), kind


def conic_from_passing_point(p0, t0, p2, t2, through, tol: Tolerance | None = None):
    """Same, with the conic imposed to pass through ``through`` (coplanar with the triangle P0 P1 P2)."""
    tol = tol or default_tolerance()
    base, _ = conic_from_tangents(p0, t0, p2, t2, 0.5, tol)
    P0, P1, P2 = base.poles
    m = vec(through)
    A = np.array([P0 - P2, P1 - P2]).T                        # barycentric coordinates in the triangle plane
    sol, res, rank, _ = np.linalg.lstsq(A, m - P2, rcond=None)
    a, b = float(sol[0]), float(sol[1])
    c = 1.0 - a - b
    if np.linalg.norm(A @ sol - (m - P2)) > tol.resolution_length:
        raise _invalid("Le point de passage n'est pas dans le plan des tangentes.")
    if a <= 0.0 or c <= 0.0 or b <= 0.0:
        raise _invalid("Le point de passage est hors du triangle formé par les tangentes : aucune conique convenable.")
    w = b / (2.0 * math.sqrt(a * c))
    kind = ConicKind.PARABOLA if abs(w - 1.0) <= 1e-9 else (ConicKind.ELLIPSE if w < 1.0 else ConicKind.HYPERBOLA)
    return Bezier(base.poles, np.array([1.0, w, 1.0])), kind


# ------------------------------------------------------------------------ helix / spiral
def helix_points(radius: float, pitch: float, height: float, *, taper_deg: float = 0.0,
                 left_handed: bool = False, per_turn: int = 36, tol: Tolerance | None = None) -> np.ndarray:
    """Points of a helix around +Z starting at (radius, 0, 0).

    ``taper_deg`` > 0 opens the helix (radius grows by z * tan(taper)); a negative angle closes it.
    """
    tol = tol or default_tolerance()
    if radius <= tol.resolution_length:
        raise _invalid("Rayon de l'hélice inférieur à la résolution.", radius=radius)
    if pitch <= tol.resolution_length or height <= tol.resolution_length:
        raise _invalid("Pas et hauteur de l'hélice doivent être strictement positifs.", pitch=pitch, height=height)
    if abs(taper_deg) >= 90.0:
        raise _invalid("Angle de dépouille hors de ]-90, 90[.", taper=taper_deg)
    turns = height / pitch
    n = max(2, int(math.ceil(turns * per_turn)))
    t = np.linspace(0.0, 1.0, n + 1)
    ang = 2.0 * math.pi * turns * t * (-1.0 if left_handed else 1.0)
    z = height * t
    r = radius + z * math.tan(math.radians(taper_deg))
    if np.any(r <= tol.resolution_length):
        raise _invalid("Le rayon de l'hélice s'annule avant la fin (dépouille trop forte).")
    return np.column_stack([r * np.cos(ang), r * np.sin(ang), z])


def spiral_points(start_radius: float, end_radius: float, turns: float, *, clockwise: bool = False,
                  per_turn: int = 48, tol: Tolerance | None = None) -> np.ndarray:
    """Archimedean spiral in the XY plane from (start_radius, 0), radius varying linearly with the angle."""
    tol = tol or default_tolerance()
    if start_radius < 0 or end_radius < 0 or turns <= 0:
        raise _invalid("Rayons positifs et nombre de tours > 0 requis.")
    if abs(end_radius - start_radius) <= tol.resolution_length:
        raise _invalid("Rayons de départ et d'arrivée égaux : utiliser un cercle.")
    n = max(4, int(math.ceil(turns * per_turn)))
    t = np.linspace(0.0, 1.0, n + 1)
    ang = 2.0 * math.pi * turns * t * (-1.0 if clockwise else 1.0)
    r = start_radius + (end_radius - start_radius) * t
    return np.column_stack([r * np.cos(ang), r * np.sin(ang), np.zeros_like(t)])


# ---------------------------------------------------------------------------- polyline
def polyline_with_corners(vertices: Sequence[Sequence[float]], radii: Sequence[float] | None = None,
                          closed: bool = False, tol: Tolerance | None = None) -> list[tuple]:
    """Polyline whose vertices can be rounded: returns ``[("line", a, b), ("arc", t1, mid, t2), ...]``.

    ``radii[i]`` is the corner radius at vertex i (0 or missing = sharp). End vertices of an open
    polyline cannot be rounded. A corner that needs more room than its neighbouring segments offer
    raises ``AsInputError`` (the CGM refuses it as well).
    """
    tol = tol or default_tolerance()
    V = [vec(v) for v in vertices]
    n = len(V)
    if n < 2 or (closed and n < 3):
        raise _invalid("Pas assez de sommets pour la polyligne.")
    for i in range(n if closed else n - 1):
        if np.linalg.norm(V[(i + 1) % n] - V[i]) <= tol.resolution_length:
            raise _invalid("Sommets consécutifs confondus (indice %d)." % i, index=i)
    R = list(radii) + [0.0] * (n - len(radii)) if radii is not None else [0.0] * n
    cut = [0.0] * n                                     # distance consumed along both adjacent segments
    arcs: dict[int, tuple] = {}
    rng = range(n) if closed else range(1, n - 1)
    for i in rng:
        r = float(R[i])
        if r <= tol.resolution_length:
            continue
        prev, nxt = V[i - 1], V[(i + 1) % n]
        u, w = prev - V[i], nxt - V[i]
        lu, lw = np.linalg.norm(u), np.linalg.norm(w)
        u, w = u / lu, w / lw
        cos_a = float(np.clip(np.dot(u, w), -1.0, 1.0))
        angle = math.acos(cos_a)                         # interior angle at the vertex
        if angle > math.pi - tol.resolution_angle or angle < tol.resolution_angle:
            continue                                     # straight or folded back: nothing to round
        d = r / math.tan(angle / 2.0)
        bis = (u + w) / np.linalg.norm(u + w)
        centre = V[i] + bis * (r / math.sin(angle / 2.0))
        t1, t2 = V[i] + u * d, V[i] + w * d
        mid = centre - bis * r
        cut[i] = d
        arcs[i] = (t1, mid, t2)
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        length = float(np.linalg.norm(V[j] - V[i]))
        if cut[i] + cut[j] > length + tol.resolution_length:
            raise _invalid("Rayons de coin trop grands pour le segment %d-%d (%.4g demandé, %.4g disponible)."
                           % (i, j, cut[i] + cut[j], length), segment=[i, j])
    out: list[tuple] = []
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        d = (V[j] - V[i]) / np.linalg.norm(V[j] - V[i])
        a = V[i] + d * cut[i]
        b = V[j] - d * cut[j]
        if np.linalg.norm(b - a) > tol.resolution_length:
            out.append(("line", a, b))
        if j in arcs:                                    # for a closed loop the arc at vertex 0 follows the last line
            out.append(("arc",) + arcs[j])
    return out


# ---------------------------------------------------------------------------- connect
def connect_curve(p0, t0, p1, t1, *, continuity: str = "G1", tension0: float = 1.0, tension1: float = 1.0,
                  curvature0=None, curvature1=None, tol: Tolerance | None = None) -> Bezier:
    """Curve joining P0 to P1 with the requested continuity at both ends.

    ``t0`` leaves P0 and ``t1`` arrives at P1 (travel directions). ``continuity``: ``G0`` (line),
    ``G1`` (cubic Bezier, derivative = tension * estimated arc length), ``G2`` (quintic Bezier; ``curvature0/1`` are
    curvature *vectors* kappa*N of the curves to be matched, default 0).
    """
    tol = tol or default_tolerance()
    p0, p1 = vec(p0), vec(p1)
    chord = float(np.linalg.norm(p1 - p0))
    if chord <= tol.resolution_length:
        raise _invalid("Points à raccorder confondus.")
    if continuity == "G0":
        return Bezier(np.array([p0, p1]))
    if continuity not in ("G1", "G2"):
        raise _invalid("Continuité inconnue : %s (G0, G1 ou G2)." % continuity)
    if tension0 <= 0 or tension1 <= 0:
        raise _invalid("Les tensions doivent être strictement positives.")
    u0, u1 = vec(t0), vec(t1)
    if np.linalg.norm(u0) <= tol.eps_length or np.linalg.norm(u1) <= tol.eps_length:
        raise _invalid("Tangente nulle.")
    u0, u1 = u0 / np.linalg.norm(u0), u1 / np.linalg.norm(u1)
    cos_turn = float(np.clip(np.dot(u0, u1), -1.0, 1.0))
    theta = min(math.acos(cos_turn), 0.9 * math.pi)
    arc = chord * (theta / (2.0 * math.sin(theta / 2.0)) if theta > 1e-9 else 1.0)   # circular-arc length estimate
    a0, a1 = tension0 * arc, tension1 * arc               # first-derivative magnitudes (tension 1 = arc length)
    if continuity == "G1":
        return Bezier(np.array([p0, p0 + a0 * u0 / 3.0, p1 - a1 * u1 / 3.0, p1]))
    k0 = np.zeros(3) if curvature0 is None else vec(curvature0)
    k1 = np.zeros(3) if curvature1 is None else vec(curvature1)
    d0, d1 = a0 * u0, a1 * u1
    s0, s1 = a0 * a0 * k0, a1 * a1 * k1                  # second derivatives (curvature * speed^2)
    q1 = p0 + d0 / 5.0
    q2 = 2.0 * q1 - p0 + s0 / 20.0
    q4 = p1 - d1 / 5.0
    q3 = s1 / 20.0 + 2.0 * q4 - p1
    return Bezier(np.array([p0, q1, q2, q3, q4, p1]))
