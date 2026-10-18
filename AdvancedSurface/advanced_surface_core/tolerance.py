# -*- coding: utf-8 -*-
"""Centralised numerical tolerances (CATIA CGM ``CATTolerance`` equivalent).

Every threshold derives from a single ``scale`` (default 1.0, model unit = mm).
Values are those read from the CGM binary (CATTolerance::SetScale) and are the
only place where tolerance literals may appear in AdvancedSurface; features
must request them through a ``Tolerance`` instance.

Provenance: lengths/angles/relatives/model size = read from CATIA (see
CAHIER_DES_CHARGES section 2); ``resolution_kind`` 1 is deduced.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import IntEnum

__all__ = ["Tolerance", "ResolutionKind", "default_tolerance", "NORMALS_TANGENT_ANGLE_SQ"]

#: (pi/2 - |angle|)^2 below this value => surfaces considered tangent (~0.0997 deg).
NORMALS_TANGENT_ANGLE_SQ = 3.0276e-06

_RESOLUTION_ANGLE = math.radians(0.5)  # 0.0087266463 rad
_LARGE_RESOLUTION_ANGLE = 0.04  # ~2.29 deg
_RESOLUTION_OTHER = 1e-4
_INFINITE = 1e38


class ResolutionKind(IntEnum):
    LENGTH = 0
    ANGLE = 1  # deduced from the accessor layout
    OTHER = 2


@dataclass(frozen=True)
class Tolerance:
    """Immutable tolerance set. ``Tolerance(scale)`` rescales every length."""

    scale: float = 1.0

    def __post_init__(self) -> None:
        if not (self.scale > 0.0) or math.isinf(self.scale) or math.isnan(self.scale):
            raise ValueError("Tolerance.scale must be a finite positive number")

    # -- scale ------------------------------------------------------------
    @property
    def square_scale(self) -> float:
        return self.scale * self.scale

    @property
    def sqrt_scale(self) -> float:
        return math.sqrt(self.scale)

    # -- lengths ----------------------------------------------------------
    @property
    def resolution_length(self) -> float:
        """Two points closer than this are coincident (scale * 1e-3)."""
        return self.scale * 1e-3

    @property
    def large_resolution_length(self) -> float:
        return self.resolution_length * 100.0

    @property
    def square_resolution_length(self) -> float:
        return self.resolution_length ** 2

    @property
    def sqrt_resolution_length(self) -> float:
        return math.sqrt(self.resolution_length)

    @property
    def large_square_resolution_length(self) -> float:
        return self.large_resolution_length ** 2

    @property
    def large_sqrt_resolution_length(self) -> float:
        return math.sqrt(self.large_resolution_length)

    @property
    def eps_length(self) -> float:
        """CATTolerance::EpsgForLengthTest (scale * 1e-12)."""
        return self.scale * 1e-12

    @property
    def eps_length_fine(self) -> float:
        """CATTolerance::EpsilonForLengthTest (scale * 1e-15)."""
        return self.scale * 1e-15

    @property
    def square_eps_length(self) -> float:
        return self.eps_length ** 2

    @property
    def square_eps_length_fine(self) -> float:
        return self.eps_length_fine ** 2

    @property
    def sqrt_eps_length(self) -> float:
        return math.sqrt(self.eps_length)

    @property
    def sqrt_eps_length_fine(self) -> float:
        return math.sqrt(self.eps_length_fine)

    @property
    def large_eps_length(self) -> float:
        return self.scale * 1e-6

    # -- angles (radians) -------------------------------------------------
    @property
    def resolution_angle(self) -> float:
        """Directions closer than this are parallel (0.5 deg)."""
        return _RESOLUTION_ANGLE

    @property
    def large_resolution_angle(self) -> float:
        return _LARGE_RESOLUTION_ANGLE

    @property
    def eps_angle(self) -> float:
        return 1e-12

    @property
    def eps_angle_fine(self) -> float:
        return 1e-15

    @property
    def large_eps_angle(self) -> float:
        return 1e-6

    # -- relative tests ---------------------------------------------------
    @property
    def eps_relative(self) -> float:
        return 1e-12

    @property
    def eps_relative_fine(self) -> float:
        return 1e-15

    @property
    def large_eps_relative(self) -> float:
        return 1e-6

    @property
    def eps_relative_single(self) -> float:
        """Single precision relative epsilon (EpsilonfForRelativeTest, 1e-14)."""
        return 1e-14

    # -- model --------------------------------------------------------------
    @property
    def model_size(self) -> float:
        """1e6 * scale when scale == 1, else 1e5 * scale (as in the CGM)."""
        base = 1e6 if abs(self.scale - 1.0) < 1e-15 else 1e5
        return base * self.scale

    @property
    def model_infinite(self) -> float:
        return self.model_size * 10.0

    @property
    def infinite(self) -> float:
        return _INFINITE

    # -- generic accessors -------------------------------------------------
    def resolution(self, kind: ResolutionKind = ResolutionKind.LENGTH) -> float:
        kind = ResolutionKind(kind)
        if kind is ResolutionKind.LENGTH:
            return self.resolution_length
        if kind is ResolutionKind.ANGLE:
            return self.resolution_angle
        return _RESOLUTION_OTHER

    # -- predicates ----------------------------------------------------------
    def points_coincide(self, p, q) -> bool:
        """``p``, ``q`` are 3-sequences (or objects with x,y,z)."""
        return _dist2(p, q) < self.square_resolution_length

    def are_parallel(self, a, b) -> bool:
        """Directions (not necessarily unit) closer than ``resolution_angle`` (either sense)."""
        na, nb = _norm(a), _norm(b)
        if na <= self.eps_length or nb <= self.eps_length:
            return False
        c = abs(_dot(a, b)) / (na * nb)
        return math.acos(min(1.0, c)) < self.resolution_angle

    def normals_tangent(self, n1, n2) -> bool:
        """Surfaces are tangent where (pi/2 - |angle(n1, n2)|)^2 < 3.0276e-6 (~0.1 deg)."""
        n1n, n2n = _norm(n1), _norm(n2)
        if n1n <= self.eps_length or n2n <= self.eps_length:
            return False
        cos = _dot(n1, n2) / (n1n * n2n)
        angle = math.acos(max(-1.0, min(1.0, cos)))
        return _tangent_normals_test(angle)

    def with_scale(self, scale: float) -> "Tolerance":
        return Tolerance(scale)


def _tangent_normals_test(angle: float) -> bool:
    """Angle between unit normals in [0, pi]. Tangent surfaces => normals (anti)parallel.

    The CGM constant 3.0276e-6 is the square of ~0.00174 rad (~0.1 deg) and is
    compared against (pi/2 - |a|)^2 in CATIntersectionSurSurGen::
    ComputeMarchingTangent. Reading it as "angle between the two normals is
    within ~0.1 deg of 0 or pi" is an interpretation (deduced, not verified).
    """
    folded = min(angle, math.pi - angle)
    return folded * folded < NORMALS_TANGENT_ANGLE_SQ


def _dot(a, b) -> float:
    ax, ay, az = _xyz(a)
    bx, by, bz = _xyz(b)
    return ax * bx + ay * by + az * bz


def _norm(a) -> float:
    return math.sqrt(_dot(a, a))


def _dist2(a, b) -> float:
    ax, ay, az = _xyz(a)
    bx, by, bz = _xyz(b)
    return (ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2


def _xyz(v):
    try:
        return float(v.x), float(v.y), float(v.z)
    except AttributeError:
        return float(v[0]), float(v[1]), float(v[2])


_DEFAULT = Tolerance(1.0)


def default_tolerance() -> Tolerance:
    return _DEFAULT
