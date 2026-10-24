# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface core — fonctions numériques des cartes de couleur (analyse de courbure en fausses couleurs, rayures zébrées)

Aucune dépendance à FreeCAD : tout est numpy, donc testable sans interface.

Courbure : à partir des courbures principales k1 (max) et k2 (min) d'une surface on déduit un champ scalaire (gaussienne k1 k2,
moyenne |k1 + k2| / 2, courbure maximale max(|k1|, |k2|), rayon minimal 1 / max(|k|), rayon maximal 1 / min(|k|)) puis une couleur
par un nuancier bleu -> cyan -> vert -> jaune -> rouge borné par deux valeurs (« bleu » et « rouge »). Dans le mode gaussien
signé le rouge est positif, le vert nul et le bleu négatif ; pour les rayons, on place en rouge la valeur critique (par exemple
le plus petit rayon admissible d'un décalage).

Zébra : l'image d'une sphère réfléchissante (carte d'environnement sphérique, celle utilisée par OpenGL) où une famille de bandes
alternées est vue dans la direction réfléchie R = D - 2 (D.n) n du rayon de vue D : un point de la sphère de normale n voit
R = (2 nz x, 2 nz y, 2 nz^2 - 1) pour D = (0, 0, -1), et la phase des bandes est asin(R.m) (angle de la direction réfléchie par
rapport au plan perpendiculaire à m, m étant la direction des bandes dans le plan de l'écran).
"""

import math
from typing import Sequence, Tuple

import numpy as np

CURVATURE_MODES = ["Gaussienne", "Moyenne", "Courbure maximale", "Rayon minimal", "Rayon maximal"]
SIGNED_MODES = ("Gaussienne",)
RADIUS_MODES = ("Rayon minimal", "Rayon maximal")
FLAT = 1e-12                     # |k| below which a direction is considered flat (radius = infinity)
BIG_RADIUS = 1e9

# stops of the colour ramp (blue -> cyan -> green -> yellow -> red)
_STOPS = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 1.0], [0.0, 1.0, 0.0], [1.0, 1.0, 0.0], [1.0, 0.0, 0.0]])


def curvature_scalar(kmax: Sequence[float], kmin: Sequence[float], mode: str) -> np.ndarray:
    """Scalar field of the chosen mode from the principal curvatures (units 1/mm, 1/mm^2 or mm)."""
    a, b = np.asarray(kmax, float), np.asarray(kmin, float)
    if mode == "Gaussienne":
        return a * b
    if mode == "Moyenne":
        return np.abs(0.5 * (a + b))
    big = np.maximum(np.abs(a), np.abs(b))
    small = np.minimum(np.abs(a), np.abs(b))
    if mode == "Courbure maximale":
        return big
    if mode == "Rayon minimal":
        return np.where(np.isnan(big), np.nan, np.where(big > FLAT, 1.0 / np.maximum(big, FLAT), BIG_RADIUS))
    if mode == "Rayon maximal":
        return np.where(np.isnan(small), np.nan, np.where(small > FLAT, 1.0 / np.maximum(small, FLAT), BIG_RADIUS))
    raise ValueError("mode de courbure inconnu : %r" % (mode,))


def auto_range(values: Sequence[float], mode: str) -> Tuple[float, float]:
    """(blue, red) values: symmetric around zero for the signed mode, [0, p98] for curvature magnitudes and
    [p95 (blue), p5 (red)] / [p5 (blue), p95 (red)] for the minimal / maximal radius (percentiles of the finite values)."""
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    if mode in RADIUS_MODES:
        v = v[v < 0.5 * BIG_RADIUS]
    if v.size == 0:
        return (-1.0, 1.0) if mode in SIGNED_MODES else ((1.0, 0.0) if mode == "Rayon minimal" else (0.0, 1.0))
    if mode in SIGNED_MODES:
        a = float(np.percentile(np.abs(v), 98)) or 1e-12
        return -a, a
    lo, hi = float(np.percentile(v, 5)), float(np.percentile(v, 95))
    if mode == "Rayon minimal":                      # the smallest radius is the critical one -> red
        return (hi, lo) if hi > lo else (lo * 2.0 + 1e-9, lo)
    if mode == "Rayon maximal":                      # the flattest area (largest radius) -> red
        return (lo, hi) if hi > lo else (lo, lo * 2.0 + 1e-9)
    hi = float(np.percentile(v, 98))
    return 0.0, hi if hi > 0.0 else 1e-12


def ramp(values: Sequence[float], blue: float, red: float) -> np.ndarray:
    """(n, 3) RGB in [0, 1]: ``blue`` -> blue, ``red`` -> red (``blue`` may be larger than ``red``), values beyond the ends are
    clamped, NaN -> grey."""
    v = np.asarray(values, float)
    span = red - blue
    t = np.zeros_like(v) if abs(span) < 1e-300 else (v - blue) / span
    bad = ~np.isfinite(t)
    t = np.clip(np.where(bad, 0.0, t), 0.0, 1.0) * (len(_STOPS) - 1)
    i = np.minimum(t.astype(int), len(_STOPS) - 2)
    f = (t - i)[:, None]
    rgb = _STOPS[i] * (1.0 - f) + _STOPS[i + 1] * f
    rgb[bad] = 0.5
    return rgb


def out_of_range_fraction(values: Sequence[float], blue: float, red: float) -> float:
    """Share of the samples beyond the [blue, red] interval (saturated colours)."""
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return 0.0
    lo, hi = min(blue, red), max(blue, red)
    return float(np.mean((v < lo) | (v > hi)))


def zebra_phase(normals: np.ndarray, view_dir: Sequence[float], stripe_dir: Sequence[float], width_deg: float) -> np.ndarray:
    """Stripe phase (in stripes) of unit normals seen from ``view_dir`` with stripes along ``stripe_dir`` (world frame): the
    reflected ray R = D - 2 (D.n) n gives the angle asin(R.m) with m = normalize(stripe_dir x D)."""
    n = np.asarray(normals, float)
    d = np.asarray(view_dir, float)
    d = d / np.linalg.norm(d)
    m = np.cross(np.asarray(stripe_dir, float), d)
    m = m / np.linalg.norm(m)
    r = d - 2.0 * (n @ d)[:, None] * n
    return np.degrees(np.arcsin(np.clip(r @ m, -1.0, 1.0))) / max(width_deg, 1e-6)


def stripe_sphere_map(size: int = 512, angle_deg: float = 0.0, width_deg: float = 4.0, duty: float = 0.5,
                      soft_deg: float = 0.25) -> np.ndarray:
    """(size, size) uint8 sphere-map image of black and white stripes (row 0 is the bottom, as OpenGL expects).

    ``angle_deg`` is the direction of the stripes in the screen plane (0 = stripes parallel to the screen vertical, i.e. m along
    the screen x axis), ``width_deg`` the angular period of a black + white pair in the reflected direction, ``duty`` the dark share
    of a period and ``soft_deg`` the half width of the anti-aliased transition."""
    s = (np.arange(size) + 0.5) / size
    x, y = np.meshgrid(2.0 * s - 1.0, 2.0 * s - 1.0)
    rho2 = x * x + y * y
    inside = rho2 < 1.0
    nz = np.sqrt(np.clip(1.0 - rho2, 0.0, 1.0))
    rx, ry = 2.0 * nz * x, 2.0 * nz * y
    a = math.radians(angle_deg)
    f = np.clip(rx * math.cos(a) + ry * math.sin(a), -1.0, 1.0)
    phase = np.degrees(np.arcsin(f)) / max(width_deg, 1e-6)             # in periods
    frac = phase - np.floor(phase)                                       # [0, 1)
    soft = max(soft_deg, 1e-6) / max(width_deg, 1e-6)
    # dark on [0, duty), white on [duty, 1) with smooth edges at both ends (periodic)
    d_in = np.clip(frac / soft, 0.0, 1.0)
    d_out = np.clip((duty - frac) / soft, 0.0, 1.0)
    d_wrap = np.clip((frac - (1.0 - soft)) / soft, 0.0, 1.0)
    dark = np.maximum(np.minimum(d_in, d_out), d_wrap)
    img = np.round(255.0 * (1.0 - dark)).astype(np.uint8)
    img[~inside] = 128
    return img


def inventor_texture(image: np.ndarray, name: str = "") -> str:
    """Open Inventor text of a ``Texture2`` node holding a (h, w) uint8 or (h, w, 3) image (REPEAT in s and t not wanted: CLAMP)."""
    img = np.asarray(image)
    if img.ndim == 2:
        h, w = img.shape
        nc, flat = 1, img.ravel()
        packed = ["0x%02x" % v for v in flat]
    else:
        h, w = img.shape[:2]
        nc = 3
        rgb = img[:, :, :3].astype(np.uint32)
        packed = ["0x%06x" % ((r << 16) | (g << 8) | b) for r, g, b in rgb.reshape(-1, 3)]
    return "#Inventor V2.1 ascii\nTexture2 { image %d %d %d %s model REPLACE wrapS CLAMP wrapT CLAMP }\n" % (w, h, nc, " ".join(packed))
