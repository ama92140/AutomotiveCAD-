# -*- coding: utf-8 -*-
"""Geometric transformations as 4x4 matrices (CATIA GSD: Translate, Rotate, Symmetry, Scaling, Affinity, Axis To Axis).

All functions return numpy ``(4, 4)`` matrices acting on column vectors ``[x, y, z, 1]``.
"""
from __future__ import annotations

import math

import numpy as np


class TransformError(ValueError):
    """Degenerate input (null axis, parallel vectors…)."""


def _unit(v, what="vector"):
    v = np.asarray(v, float)
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        raise TransformError("%s is null" % what)
    return v / n


def identity() -> np.ndarray:
    return np.eye(4)


def apply(m: np.ndarray, points) -> np.ndarray:
    p = np.atleast_2d(np.asarray(points, float))
    return (m[:3, :3] @ p.T).T + m[:3, 3]


def compose(*matrices) -> np.ndarray:
    """compose(A, B, C) applies C first, then B, then A."""
    out = np.eye(4)
    for m in matrices:
        out = out @ m
    return out


def translation(vector) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = np.asarray(vector, float)
    return m


def translation_distance(direction, distance: float) -> np.ndarray:
    return translation(_unit(direction, "direction") * float(distance))


def rotation_about_axis(point, direction, angle_deg: float) -> np.ndarray:
    """Rotation of ``angle_deg`` (right-hand rule) about the line through ``point`` along ``direction``."""
    d = _unit(direction, "axis direction")
    a = math.radians(angle_deg)
    k = np.array([[0, -d[2], d[1]], [d[2], 0, -d[0]], [-d[1], d[0], 0]])
    r = np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * (k @ k)
    c = np.asarray(point, float)
    m = np.eye(4)
    m[:3, :3] = r
    m[:3, 3] = c - r @ c
    return m


def _perp(v, d):
    """Part of ``v`` perpendicular to the unit axis ``d``."""
    return np.asarray(v, float) - np.dot(v, d) * d


def signed_angle_deg(u, v, axis) -> float:
    """Signed angle from ``u`` to ``v`` about ``axis`` (both projected perpendicular to it)."""
    d = _unit(axis, "axis")
    a, b = _perp(u, d), _perp(v, d)
    if np.linalg.norm(a) < 1e-12 or np.linalg.norm(b) < 1e-12:
        raise TransformError("an element is parallel to the rotation axis: the angle is undefined")
    return math.degrees(math.atan2(float(np.dot(d, np.cross(a, b))), float(np.dot(a, b))))


def angle_from_elements(axis_point, axis_dir, first, second) -> float:
    """Rotation angle defined by two elements, each ``("point", p)``, ``("line", direction)`` or ``("plane", normal)``.

    The angle is measured about the axis between the vectors the elements define in the plane perpendicular to it:
    point -> vector from the axis to the point, line -> its direction, plane -> its normal."""
    d = _unit(axis_dir, "axis direction")
    c = np.asarray(axis_point, float)

    def vec(el):
        kind, value = el
        if kind == "point":
            return np.asarray(value, float) - c
        if kind in ("line", "plane"):
            return np.asarray(value, float)
        raise TransformError("unknown element kind %r" % (kind,))
    return signed_angle_deg(vec(first), vec(second), d)


def three_points_rotation(p1, p2, p3):
    """(axis point, axis direction, angle in degrees): axis normal to the plane of the points through the second one;
    the angle is between the vectors P2P1 and P2P3."""
    p1, p2, p3 = (np.asarray(p, float) for p in (p1, p2, p3))
    u, v = p1 - p2, p3 - p2
    n = np.cross(u, v)
    if np.linalg.norm(n) < 1e-12:
        raise TransformError("the three points are aligned")
    angle = math.degrees(math.atan2(float(np.linalg.norm(n)), float(np.dot(u, v))))
    return p2, _unit(n), angle


def symmetry_point(center) -> np.ndarray:
    c = np.asarray(center, float)
    m = -np.eye(4)
    m[3, 3] = 1.0
    m[:3, 3] = 2.0 * c
    return m


def symmetry_line(point, direction) -> np.ndarray:
    """Half-turn about the line (CATIA: symmetry with respect to a line)."""
    return rotation_about_axis(point, direction, 180.0)


def symmetry_plane(point, normal) -> np.ndarray:
    n = _unit(normal, "plane normal")
    c = np.asarray(point, float)
    m = np.eye(4)
    m[:3, :3] = np.eye(3) - 2.0 * np.outer(n, n)
    m[:3, 3] = 2.0 * np.dot(c, n) * n
    return m


def scaling_about_point(center, ratio: float) -> np.ndarray:
    if ratio == 0.0:
        raise TransformError("the scaling ratio must not be zero")
    c = np.asarray(center, float)
    m = np.eye(4) * float(ratio)
    m[3, 3] = 1.0
    m[:3, 3] = c - float(ratio) * c
    return m


def frame(origin, x_dir, z_dir) -> np.ndarray:
    """Matrix of the local frame (columns X, Y, Z, origin) from an origin, an X direction and the Z (plane normal) direction."""
    z = _unit(z_dir, "plane normal")
    x = _perp(_unit(x_dir, "X axis"), z)
    if np.linalg.norm(x) < 1e-12:
        raise TransformError("the X axis is parallel to the plane normal")
    x = x / np.linalg.norm(x)
    y = np.cross(z, x)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, z, np.asarray(origin, float)
    return m


def affinity(origin, x_dir, z_dir, rx: float, ry: float, rz: float) -> np.ndarray:
    """Scaling by (rx, ry, rz) along the axes of the local frame (origin, X axis, plane normal Z)."""
    f = frame(origin, x_dir, z_dir)
    return f @ np.diag([rx, ry, rz, 1.0]) @ np.linalg.inv(f)


def axis_to_axis(reference_frame: np.ndarray, target_frame: np.ndarray) -> np.ndarray:
    """Position geometry given in the reference axis system into the target axis system."""
    return np.asarray(target_frame, float) @ np.linalg.inv(np.asarray(reference_frame, float))


def is_similarity(m: np.ndarray, tol: float = 1e-9) -> bool:
    """True when the matrix is a rigid motion, a mirror, or a uniform scaling (analytic geometry can be kept)."""
    a = m[:3, :3]
    gram = a.T @ a
    k2 = gram[0, 0]
    return k2 > 0 and np.allclose(gram, k2 * np.eye(3), atol=tol * max(1.0, abs(k2)))
