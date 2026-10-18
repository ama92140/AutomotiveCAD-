# -*- coding: utf-8 -*-
"""Canonical surface detection (plane, sphere, cylinder) from points and unit normals sampled on a patch.

CATIA's sweeps recognise when the generated surface is analytic and keep it so; here a sampled patch is
tested against each family and the residual is reported, so the caller can say what the surface really is.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Canonical:
    kind: str                      # "plane" | "sphere" | "cylinder"
    params: dict = field(default_factory=dict)
    residual: float = 0.0          # max point-to-surface distance on the samples


def _plane(points, normals, tol):
    c = points.mean(axis=0)
    _, _, vt = np.linalg.svd(points - c)
    n = vt[-1]
    res = float(np.max(np.abs((points - c) @ n)))
    if res <= tol and float(np.min(np.abs(normals @ n))) > 1.0 - 1e-6:
        return Canonical("plane", {"point": c, "normal": n}, res)
    return None


def _sphere(points, normals, tol):
    # the centre minimises the distance to the normal lines p + t n
    a = np.zeros((3, 3))
    b = np.zeros(3)
    for p, n in zip(points, normals):
        m = np.eye(3) - np.outer(n, n)
        a += m
        b += m @ p
    try:
        c = np.linalg.solve(a, b)
    except np.linalg.LinAlgError:
        return None
    d = np.linalg.norm(points - c, axis=1)
    r = float(d.mean())
    res = float(np.max(np.abs(d - r)))
    if r > 0 and res <= tol:
        return Canonical("sphere", {"center": c, "radius": r}, res)
    return None


def _cylinder(points, normals, tol):
    # normals are all perpendicular to the axis: smallest right singular vector of the normal matrix
    _, s, vt = np.linalg.svd(normals)
    axis = vt[-1]
    if s[-1] > 1e-3 * max(s[0], 1e-12):
        return None
    e1 = np.cross(axis, [1.0, 0, 0])
    if np.linalg.norm(e1) < 1e-6:
        e1 = np.cross(axis, [0, 1.0, 0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(axis, e1)
    xy = np.stack([points @ e1, points @ e2], axis=1)
    a = np.column_stack([2 * xy, np.ones(len(xy))])
    sol, *_ = np.linalg.lstsq(a, (xy ** 2).sum(axis=1), rcond=None)
    cx, cy = sol[0], sol[1]
    r = float(np.sqrt(max(sol[2] + cx * cx + cy * cy, 0.0)))
    d = np.linalg.norm(xy - [cx, cy], axis=1)
    res = float(np.max(np.abs(d - r)))
    if r > 0 and res <= tol:
        return Canonical("cylinder", {"axis": axis, "point": cx * e1 + cy * e2, "radius": r}, res)
    return None


def detect_canonical(points, normals, tol: float = 1e-4) -> Canonical | None:
    """First matching family among plane, sphere, cylinder (in that order), or None."""
    p, n = np.asarray(points, float), np.asarray(normals, float)
    if len(p) < 6 or p.shape != n.shape:
        return None
    norms = np.linalg.norm(n, axis=1, keepdims=True)
    if np.any(norms < 1e-12):
        return None
    n = n / norms
    for fit in (_plane, _sphere, _cylinder):
        found = fit(p, n, tol)
        if found is not None:
            return found
    return None
