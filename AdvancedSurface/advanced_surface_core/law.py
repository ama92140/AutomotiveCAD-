# -*- coding: utf-8 -*-
"""Law (CATIA « Loi »): a scalar function of the position along a reference line, defined by a curve.

The law value at a station of the line is the signed distance between that station and the corresponding point of the
definition curve. "Corresponding" is either the curve point at the same curvilinear fraction ("X parameter on definition"),
or the point where the curve meets the plane normal to the line at the station (the curve must then cross that plane once).
"""
from __future__ import annotations

import numpy as np

from .diagnostic import AsInputError

UNIT_FACTORS = {"Aucune": 1.0, "Degré": np.pi / 180.0, "Radian": 1.0, "Grade": np.pi / 200.0}


def law_from_curve(origin, direction, length: float, curve_pts, x_on_definition: bool, n: int = 101):
    """Law values at ``n`` regular fractions of the usable zone of the reference line.

    Returns ``(values, (lo, hi))`` where ``lo``/``hi`` are the abscissae (mm along the line) bounding the zone."""
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d)
    p = np.asarray(curve_pts, float)
    if len(p) < 2 or length <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "Loi : droite ou courbe de définition dégénérée.", location="Law")
    w = p - np.asarray(origin, float)
    x = w @ d
    perp = w - np.outer(x, d)
    dist = np.linalg.norm(perp, axis=1)
    # positive side = side of the first point that leaves the line
    ref = perp[int(np.argmax(dist > 1e-9 * max(length, 1.0)))]
    sign = np.where(perp @ ref >= 0.0, 1.0, -1.0)
    y = sign * dist
    if x_on_definition:
        seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
        s = np.concatenate([[0.0], np.cumsum(seg)])
        s /= s[-1]
        return np.interp(np.linspace(0.0, 1.0, n), s, y), (0.0, length)
    dx = np.diff(x)
    tol = 1e-9 * max(length, 1.0)
    if not (np.all(dx >= -tol) or np.all(dx <= tol)):
        raise AsInputError("AS_LAW_AMBIGUOUS", "Loi : la courbe coupe plusieurs fois le plan normal à la droite "
                           "(utiliser « Paramètre X sur la définition »).", location="Law")
    if x[-1] < x[0]:
        x, y = x[::-1], y[::-1]
    lo, hi = max(0.0, float(x[0])), min(length, float(x[-1]))
    if hi - lo <= 1e-9 * max(length, 1.0):
        raise AsInputError("AS_INPUT_INVALID", "Loi : la courbe et la droite n'ont pas de zone commune.", location="Law")
    return np.interp(np.linspace(lo, hi, n), x, y), (lo, hi)


def evaluate(values, s):
    """Law value at fraction(s) ``s`` in [0, 1] of its zone (linear interpolation of the samples)."""
    v = np.asarray(values, float)
    return np.interp(np.clip(s, 0.0, 1.0), np.linspace(0.0, 1.0, len(v)), v)
