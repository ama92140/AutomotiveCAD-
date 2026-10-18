# -*- coding: utf-8 -*-
"""Moving frames along a curve for sweeps.

The Frenet frame twists wildly near inflections; a rotation-minimizing (parallel-transport) frame never
rotates about the tangent more than the curve forces it to. ``apply_twist`` then spreads a requested total
twist uniformly in arc length (the residual-twist redistribution of CATIA's "un-twist").
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np


def _unit(v):
    n = np.linalg.norm(v)
    if n < 1e-15:
        raise ValueError("zero-length vector")
    return v / n


def perpendicular(t) -> np.ndarray:
    """A unit vector perpendicular to ``t`` (stable choice: against the axis least aligned with it)."""
    t = _unit(np.asarray(t, float))
    axis = np.zeros(3)
    axis[int(np.argmin(np.abs(t)))] = 1.0
    return _unit(np.cross(t, axis))


def rotation_minimizing_frames(points: Sequence[Sequence[float]], tangents: Sequence[Sequence[float]],
                               up0=None) -> list[tuple[np.ndarray, np.ndarray]]:
    """Frames (T_i, N_i) by the double-reflection method (Wang et al. 2008), second-order accurate.

    ``up0`` seeds N_0 (projected perpendicular to T_0); default: any perpendicular."""
    p = np.asarray(points, float)
    t = np.array([_unit(np.asarray(v, float)) for v in tangents])
    if len(p) != len(t) or len(p) < 2:
        raise ValueError("need matching points/tangents (at least 2)")
    n0 = perpendicular(t[0]) if up0 is None else np.asarray(up0, float)
    n0 = n0 - np.dot(n0, t[0]) * t[0]
    n0 = perpendicular(t[0]) if np.linalg.norm(n0) < 1e-9 else _unit(n0)
    frames = [(t[0], n0)]
    r = n0
    for i in range(len(p) - 1):
        v1 = p[i + 1] - p[i]
        c1 = float(np.dot(v1, v1))
        if c1 < 1e-30:
            frames.append((t[i + 1], r))
            continue
        r_l = r - (2.0 / c1) * np.dot(v1, r) * v1
        t_l = t[i] - (2.0 / c1) * np.dot(v1, t[i]) * v1
        v2 = t[i + 1] - t_l
        c2 = float(np.dot(v2, v2))
        r = r_l - (2.0 / c2) * np.dot(v2, r_l) * v2 if c2 > 1e-30 else r_l
        r = r - np.dot(r, t[i + 1]) * t[i + 1]
        r = _unit(r)
        frames.append((t[i + 1], r))
    return frames


def apply_twist(frames: Sequence[tuple[np.ndarray, np.ndarray]], points: Sequence[Sequence[float]],
                total_angle_deg: float) -> list[tuple[np.ndarray, np.ndarray]]:
    """Rotate each N about its T by an angle growing linearly with arc length up to ``total_angle_deg``."""
    p = np.asarray(points, float)
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    total = s[-1] if s[-1] > 0 else 1.0
    out = []
    for (t, n), si in zip(frames, s):
        a = math.radians(total_angle_deg) * si / total
        b = np.cross(t, n)
        out.append((t, math.cos(a) * n + math.sin(a) * b))
    return out


def twist_angle(frame_a: tuple[np.ndarray, np.ndarray], frame_b: tuple[np.ndarray, np.ndarray]) -> float:
    """Signed angle (degrees) about T_b needed to bring N_a (projected on B's normal plane) onto N_b."""
    tb, nb = frame_b
    na = frame_a[1] - np.dot(frame_a[1], tb) * tb
    if np.linalg.norm(na) < 1e-12:
        return 0.0
    na = _unit(na)
    return math.degrees(math.atan2(float(np.dot(np.cross(na, nb), tb)), float(np.dot(na, nb))))
