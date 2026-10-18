# -*- coding: utf-8 -*-
"""Surface and curve analysis maths (P5): curvature comb, connect-checker metrics G0-G3, draft, colour scale.

Everything here works on sampled arrays so it is testable without FreeCAD. The FreeCAD side
(``AnalysisOps``) only provides the samples.

Continuity across an edge is judged on the *normal sections* of both faces perpendicular to the edge:
  G0  gap between the faces
  G1  angle between the normals
  G2  difference of the curvature vectors of those sections  (kappa_A n_A  vs  kappa_B n_B)
  G3  difference of their rate of change when moving away from the edge
      (the sections are one smooth curve iff dk_A/dt = - dk_B/dt, t = distance from the edge into each face)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np

from .tolerance import Tolerance, default_tolerance


# ---------------------------------------------------------------------------
# curves
# ---------------------------------------------------------------------------

@dataclass
class CurveStats:
    max_curvature: float
    min_radius: float
    mean_curvature: float
    inflections: int
    curvatures: np.ndarray = field(repr=False, default=None)


def curve_stats(curvature_vectors: Sequence[Sequence[float]]) -> CurveStats:
    """Statistics of a sampled curve from its curvature vectors (pointing to the centre of curvature)."""
    k = np.asarray(curvature_vectors, float)
    mag = np.linalg.norm(k, axis=1)
    kmax = float(mag.max()) if len(mag) else 0.0
    nonzero = [i for i in range(len(k)) if mag[i] > 1e-9]
    flips = sum(1 for a, b in zip(nonzero, nonzero[1:]) if float(np.dot(k[a], k[b])) < 0.0)
    return CurveStats(kmax, math.inf if kmax <= 1e-12 else 1.0 / kmax, float(mag.mean()) if len(mag) else 0.0, flips, mag)


def comb_hairs(points, curvature_vectors, scale: float):
    """Comb hairs (start, end): the hair of length ``scale * kappa`` points away from the centre of curvature."""
    p, k = np.asarray(points, float), np.asarray(curvature_vectors, float)
    return [(p[i], p[i] - scale * k[i]) for i in range(len(p))]


def auto_scale(curvature_vectors, target_length: float) -> float:
    """Scale giving the longest hair ``target_length`` (typical comb display)."""
    kmax = float(np.max(np.linalg.norm(np.asarray(curvature_vectors, float), axis=1))) if len(curvature_vectors) else 0.0
    return 0.0 if kmax <= 1e-12 else target_length / kmax


# ---------------------------------------------------------------------------
# continuity between two faces
# ---------------------------------------------------------------------------

def normal_curvature_vector(kmax: float, kmin: float, dmax, normal, direction) -> np.ndarray:
    """Curvature vector kappa_n(direction) * N of the normal section along ``direction`` (Euler's formula)."""
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d)
    m = np.asarray(dmax, float)
    m = m / np.linalg.norm(m)
    c2 = float(np.clip(np.dot(d, m), -1.0, 1.0)) ** 2
    n = np.asarray(normal, float)
    return (kmax * c2 + kmin * (1.0 - c2)) * n / np.linalg.norm(n)


@dataclass
class ContinuitySample:
    """One station along the common edge."""
    t: float                         # position along the edge (0..1)
    gap: float                       # |P_A - P_B|
    normal_a: np.ndarray
    normal_b: np.ndarray
    kvec_a: np.ndarray | None        # curvature vector of the cross section in A (None: unavailable)
    kvec_b: np.ndarray | None
    dk_a: np.ndarray | None = None   # d(kvec)/dt moving into A
    dk_b: np.ndarray | None = None


def _angle_deg(a, b) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    c = float(np.clip(abs(np.dot(a, b)) / (np.linalg.norm(a) * np.linalg.norm(b)), 0.0, 1.0))
    return math.degrees(math.acos(c))


@dataclass
class ContinuityReport:
    achieved: str                    # NONE | G0 | G1 | G2 | G3
    gap_max: float
    gap_mean: float
    angle_max_deg: float | None
    angle_mean_deg: float | None
    curvature_max: float | None      # max |kvec_A - kvec_B|  (1/mm)
    curvature_mean: float | None
    variation_max: float | None      # max |dk_A + dk_B|      (1/mm^2)
    worst_t: dict                    # where each criterion is worst
    per_sample: list = field(default_factory=list)


def continuity_report(samples: Sequence[ContinuitySample], gap_tol: float | None = None, angle_tol_deg: float = 0.5,
                      curvature_tol: float = 0.01, variation_tol: float = 0.01,
                      tol: Tolerance | None = None) -> ContinuityReport:
    if not samples:
        raise ValueError("no samples")
    tol = tol or default_tolerance()
    gap_tol = tol.resolution_length if gap_tol is None else gap_tol
    rows = []
    for s in samples:
        ang = _angle_deg(s.normal_a, s.normal_b)
        cur = None if s.kvec_a is None or s.kvec_b is None else float(np.linalg.norm(s.kvec_a - s.kvec_b))
        var = None if s.dk_a is None or s.dk_b is None else float(np.linalg.norm(s.dk_a + s.dk_b))
        rows.append({"t": s.t, "gap": s.gap, "angle_deg": ang, "curvature_delta": cur, "variation_delta": var})
    def col(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return vals
    gaps, angles, curs, vars_ = col("gap"), col("angle_deg"), col("curvature_delta"), col("variation_delta")
    g0 = max(gaps) <= gap_tol
    g1 = g0 and max(angles) <= angle_tol_deg
    g2 = g1 and bool(curs) and len(curs) == len(rows) and max(curs) <= curvature_tol
    g3 = g2 and bool(vars_) and len(vars_) == len(rows) and max(vars_) <= variation_tol
    achieved = "G3" if g3 else "G2" if g2 else "G1" if g1 else "G0" if g0 else "NONE"

    def worst(key):
        vals = [(r[key], r["t"]) for r in rows if r[key] is not None]
        return max(vals)[1] if vals else None
    return ContinuityReport(
        achieved, max(gaps), float(np.mean(gaps)), max(angles), float(np.mean(angles)),
        max(curs) if curs else None, float(np.mean(curs)) if curs else None, max(vars_) if vars_ else None,
        {"gap": worst("gap"), "angle": worst("angle_deg"), "curvature": worst("curvature_delta"),
         "variation": worst("variation_delta")}, rows)


# ---------------------------------------------------------------------------
# colour, draft, surface curvature
# ---------------------------------------------------------------------------

def color_scale(value: float, vmax: float) -> tuple[float, float, float]:
    """Green (0) -> yellow -> red (>= vmax); the classic analysis ramp."""
    x = 0.0 if vmax <= 0 else min(max(value / vmax, 0.0), 1.0)
    return (min(1.0, 2.0 * x), min(1.0, 2.0 * (1.0 - x)), 0.0)


def draft_angle_deg(normal, pull) -> float:
    """Signed draft angle in degrees: 0 for a wall parallel to the pull, +90 facing it, -90 facing away."""
    n, p = np.asarray(normal, float), np.asarray(pull, float)
    c = float(np.dot(n, p) / (np.linalg.norm(n) * np.linalg.norm(p)))
    return math.degrees(math.asin(float(np.clip(c, -1.0, 1.0))))


def draft_summary(angles_deg: Sequence[float], weights: Sequence[float] | None = None, minimum: float = 3.0) -> dict:
    """Share (by weight, e.g. area) of the surface with a draft below ``minimum`` degrees (in absolute value)."""
    a = np.abs(np.asarray(angles_deg, float))
    w = np.ones_like(a) if weights is None else np.asarray(weights, float)
    total = float(w.sum())
    under = float(w[a < minimum].sum())
    return {"min_deg": float(np.min(angles_deg)), "max_deg": float(np.max(angles_deg)),
            "under_fraction": 0.0 if total <= 0 else under / total, "minimum_deg": minimum}


def surface_curvature_summary(kmax: Sequence[float], kmin: Sequence[float]) -> dict:
    """Gauss/mean/principal statistics from sampled principal curvatures."""
    a, b = np.asarray(kmax, float), np.asarray(kmin, float)
    gauss, mean = a * b, 0.5 * (a + b)
    return {"gauss_min": float(gauss.min()), "gauss_max": float(gauss.max()), "mean_min": float(mean.min()),
            "mean_max": float(mean.max()), "kmax_abs": float(np.max(np.abs(a))), "kmin_abs": float(np.max(np.abs(b))),
            "developable_fraction": float(np.mean(np.abs(gauss) < 1e-6))}
