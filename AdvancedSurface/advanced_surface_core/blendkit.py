# -*- coding: utf-8 -*-
"""G2 blend sections: normal curvature of a support and the quintic Bezier that matches it at both ends."""
from __future__ import annotations

import numpy as np

from .tolerance import Tolerance
from .wireframe import curves as K


def normal_curvature(kmax: float, kmin: float, dmax, direction) -> float:
    """Normal curvature of a surface along a unit tangent ``direction`` (Euler's formula).

    ``dmax`` is the principal direction of ``kmax``. Signs follow the surface normal used to compute them."""
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d)
    m = np.asarray(dmax, float)
    m = m / np.linalg.norm(m)
    c2 = float(np.clip(np.dot(d, m), -1.0, 1.0)) ** 2
    return kmax * c2 + kmin * (1.0 - c2)


def curvature_vector(kmax: float, kmin: float, dmax, normal, direction) -> np.ndarray:
    """Curvature vector kappa_n(direction) * N of the normal section of a surface along ``direction``."""
    n = np.asarray(normal, float)
    return normal_curvature(kmax, kmin, dmax, direction) * (n / np.linalg.norm(n))


def blend_section_g2(p1, bt1, k1, p2, bt2, k2, tension: float, tol: Tolerance | None = None) -> K.Bezier:
    """Quintic Bezier from P1 to P2 leaving P1 along ``bt1`` and P2 along ``bt2`` (both pointing into the blend),
    with curvature vectors ``k1``/``k2`` of the supports' normal sections reproduced at the ends."""
    bt2 = -np.asarray(bt2, float)                 # connect_curve wants the arrival (travel) direction at P2
    return K.connect_curve(p1, bt1, p2, bt2, continuity="G2", tension0=tension, tension1=tension,
                           curvature0=k1, curvature1=k2, tol=tol)
