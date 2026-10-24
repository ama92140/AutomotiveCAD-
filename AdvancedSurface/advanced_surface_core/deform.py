# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface core — champs de déformation d'espace (Rhino : Glisser, Modifier progressivement, Torsion, Effilement, Flexion, Étirement)

Aucune dépendance à FreeCAD : numpy seulement. Chaque champ est une fonction ``points (n, 3) -> points (n, 3)``.

  * FlowMap       : transporte les points d'une courbe de référence vers une courbe cible. Chaque courbe est échantillonnée et munie d'un
                    repère à rotation minimale (double réflexion, Wang et al. 2008) ; un point prend ses coordonnées locales (tangente,
                    normale, binormale) au pied de sa projection sur la référence et les retrouve sur la cible, avec ou sans étirement
                    de la longueur.
  * soft_move     : déplacement qui s'atténue avec la distance (profil quintique C2, nul au-delà du rayon).
  * twist/taper/bend/stretch : déformations globales autour d'un axe, entre deux abscisses de cet axe.
"""

import math
from typing import Optional

import numpy as np


def smoothstep5(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * t * (t * (6.0 * t - 15.0) + 10.0)


# ---------------------------------------------------------------------------------------------------------------------
# Rotation-minimising frames and flow between two curves
# ---------------------------------------------------------------------------------------------------------------------

def rotation_minimising_frames(points: np.ndarray, reference_axis=(0.0, 0.0, 1.0)):
    """(tangents, normals, binormals) of a sampled curve, with the first normal as close as possible to ``reference_axis``."""
    x = np.asarray(points, float)
    t = np.gradient(x, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1), 1e-300)[:, None]
    ref = np.asarray(reference_axis, float)
    if abs(float(t[0] @ ref)) > 0.95:
        ref = np.array([1.0, 0.0, 0.0])
    n0 = ref - float(ref @ t[0]) * t[0]
    n = np.zeros_like(x)
    n[0] = n0 / np.linalg.norm(n0)
    for i in range(len(x) - 1):
        v1 = x[i + 1] - x[i]
        c1 = float(v1 @ v1)
        if c1 < 1e-300:
            n[i + 1] = n[i]
            continue
        rl = n[i] - (2.0 / c1) * float(v1 @ n[i]) * v1
        tl = t[i] - (2.0 / c1) * float(v1 @ t[i]) * v1
        v2 = t[i + 1] - tl
        c2 = float(v2 @ v2)
        n[i + 1] = rl - (2.0 / c2) * float(v2 @ rl) * v2 if c2 > 1e-300 else rl
        n[i + 1] /= np.linalg.norm(n[i + 1])
    return t, n, np.cross(t, n)


class _SampledCurve:
    def __init__(self, points):
        self.x = np.asarray(points, float)
        self.s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(self.x, axis=0), axis=1))])
        self.length = float(self.s[-1])
        self.t, self.n, self.b = rotation_minimising_frames(self.x)

    def at(self, s):
        """(position, tangent, normal, binormal) at the arc lengths ``s`` (linear extrapolation along the end tangents)."""
        s = np.asarray(s, float)
        sc = np.clip(s, 0.0, self.length)
        i = np.clip(np.searchsorted(self.s, sc, side="right") - 1, 0, len(self.s) - 2)
        w = ((sc - self.s[i]) / np.maximum(self.s[i + 1] - self.s[i], 1e-300))[:, None]
        pos = (1 - w) * self.x[i] + w * self.x[i + 1]
        t = (1 - w) * self.t[i] + w * self.t[i + 1]
        t /= np.linalg.norm(t, axis=1)[:, None]
        n = (1 - w) * self.n[i] + w * self.n[i + 1]
        n -= np.sum(n * t, axis=1)[:, None] * t
        n /= np.linalg.norm(n, axis=1)[:, None]
        b = np.cross(t, n)
        pos = pos + (s - sc)[:, None] * t                                  # beyond the ends : straight on
        return pos, t, n, b

    def locate(self, points):
        """(arc length of the foot of each point, foot, frame at the foot)."""
        p = np.asarray(points, float)
        out_s = np.empty(len(p))
        for start in range(0, len(p), 256):
            block = p[start:start + 256]
            d2 = np.sum((block[:, None, :] - self.x[None, :, :]) ** 2, axis=2)
            i = np.argmin(d2, axis=1)
            lo, hi = np.maximum(i - 1, 0), np.minimum(i + 1, len(self.x) - 1)
            best = np.empty(len(block))
            for k in range(len(block)):
                bs, bd = self.s[i[k]], d2[k, i[k]]
                for a in (lo[k], i[k]):
                    b = a + 1
                    if b >= len(self.x):
                        continue
                    seg = self.x[b] - self.x[a]
                    u = float(np.clip((block[k] - self.x[a]) @ seg / max(float(seg @ seg), 1e-300), 0.0, 1.0))
                    dd = float(np.sum((self.x[a] + u * seg - block[k]) ** 2))
                    if dd < bd:
                        bs, bd = self.s[a] + u * (self.s[b] - self.s[a]), dd
                best[k] = bs
            out_s[start:start + 256] = best
        # points beyond an end : the tangent offset is kept (the foot is the end point)
        first, last = self.x[0], self.x[-1]
        before = np.sum((p - first) * self.t[0], axis=1) < 0.0
        after = np.sum((p - last) * self.t[-1], axis=1) > 0.0
        out_s = np.where(before, 0.0, np.where(after, self.length, out_s))
        return out_s


class FlowMap:
    """Flow along a curve: reference curve samples -> target curve samples."""

    def __init__(self, reference_points, target_points, stretch: bool = True):
        self.ref, self.tgt, self.stretch = _SampledCurve(reference_points), _SampledCurve(target_points), bool(stretch)

    def __call__(self, points):
        p = np.asarray(points, float)
        s = self.ref.locate(p)
        foot, t, n, b = self.ref.at(s)
        d = p - foot
        # the tangent offset of a point beyond an end of the reference is ``d . t`` (no projection on the curve there)
        a, bb, cc = np.sum(d * t, axis=1), np.sum(d * n, axis=1), np.sum(d * b, axis=1)
        st = s * (self.tgt.length / max(self.ref.length, 1e-300)) if self.stretch else s
        pos, tt, nt, bt = self.tgt.at(st)
        return pos + a[:, None] * tt + bb[:, None] * nt + cc[:, None] * bt


# ---------------------------------------------------------------------------------------------------------------------
# Soft move
# ---------------------------------------------------------------------------------------------------------------------

def soft_move(points, center, displacement, radius: float, weights: Optional[np.ndarray] = None):
    """Points moved by ``displacement * (1 - smoothstep5(distance / radius))``; ``weights`` (n,) multiplies the displacement."""
    p = np.asarray(points, float)
    w = 1.0 - smoothstep5(np.linalg.norm(p - np.asarray(center, float), axis=1) / max(radius, 1e-300))
    if weights is not None:
        w = w * np.asarray(weights, float)
    return p + w[:, None] * np.asarray(displacement, float)


# ---------------------------------------------------------------------------------------------------------------------
# Global deformations about an axis
# ---------------------------------------------------------------------------------------------------------------------

def _axis_frame(direction, bend_direction=None):
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d)
    if bend_direction is not None and np.linalg.norm(bend_direction) > 1e-12:
        e1 = np.asarray(bend_direction, float)
        e1 = e1 - float(e1 @ d) * d
    else:
        e1 = np.array([1.0, 0.0, 0.0]) if abs(d[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        e1 = e1 - float(e1 @ d) * d
    if np.linalg.norm(e1) < 1e-12:
        raise ValueError("la direction de flexion est parallèle à l'axe")
    e1 = e1 / np.linalg.norm(e1)
    return d, e1, np.cross(d, e1)


def _local(points, origin, d, e1, e2):
    q = np.asarray(points, float) - np.asarray(origin, float)
    return q @ e1, q @ e2, q @ d


def twist(points, origin, direction, start: float, end: float, angle_deg: float):
    d, e1, e2 = _axis_frame(direction)
    x, y, z = _local(points, origin, d, e1, e2)
    t = np.clip((z - start) / (end - start), 0.0, 1.0)
    a = np.radians(angle_deg) * t
    xr, yr = x * np.cos(a) - y * np.sin(a), x * np.sin(a) + y * np.cos(a)
    return np.asarray(origin, float) + np.outer(xr, e1) + np.outer(yr, e2) + np.outer(z, d)


def taper(points, origin, direction, start: float, end: float, factor: float):
    d, e1, e2 = _axis_frame(direction)
    x, y, z = _local(points, origin, d, e1, e2)
    t = np.clip((z - start) / (end - start), 0.0, 1.0)
    f = 1.0 + (factor - 1.0) * t
    return np.asarray(origin, float) + np.outer(x * f, e1) + np.outer(y * f, e2) + np.outer(z, d)


def stretch(points, origin, direction, start: float, end: float, factor: float):
    d, e1, e2 = _axis_frame(direction)
    x, y, z = _local(points, origin, d, e1, e2)
    zn = np.where(z < start, z, np.where(z > end, z + (factor - 1.0) * (end - start), start + (z - start) * factor))
    return np.asarray(origin, float) + np.outer(x, e1) + np.outer(y, e2) + np.outer(zn, d)


def bend(points, origin, direction, start: float, end: float, angle_deg: float, bend_direction=None):
    """Bends the part of the object between the abscissae ``start`` and ``end`` of the axis by ``angle_deg`` towards ``bend_direction``
    (the axis curves into an arc; the rest of the object follows rigidly)."""
    d, e1, e2 = _axis_frame(direction, bend_direction)
    x, y, z = _local(points, origin, d, e1, e2)
    theta = math.radians(angle_deg)
    if abs(theta) < 1e-12:
        return np.asarray(points, float).copy()
    length = end - start
    radius = length / theta
    rho = radius - x                                            # distance to the centre of the bend (centre at x = radius, z = start)
    phi = np.clip((z - start) / radius, min(0.0, theta), max(0.0, theta))     # angle swept by the abscissa, held beyond the ends
    xn = radius - rho * np.cos(phi)
    zn = start + rho * np.sin(phi)
    beyond = z > end
    extra = np.where(beyond, z - end, 0.0)
    xn = xn + extra * np.sin(theta)
    zn = zn + extra * np.cos(theta)
    before = z < start
    xn, zn = np.where(before, x, xn), np.where(before, z, zn)
    return np.asarray(origin, float) + np.outer(xn, e1) + np.outer(y, e2) + np.outer(zn, d)
