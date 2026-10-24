# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — calculs purs (numpy) du poste de conduite

Les points sont donnés dans le repère ISO 4130 : X vers l'avant du véhicule, Y vers la gauche, Z vers le haut.
"""

import math

import numpy as np


def angle_at(a, vertex, b):
    """Angle en degrés au sommet ``vertex`` entre les directions vers ``a`` et vers ``b`` (0 à 180)."""
    u, v = np.asarray(a, float) - np.asarray(vertex, float), np.asarray(b, float) - np.asarray(vertex, float)
    nu, nv = np.linalg.norm(u), np.linalg.norm(v)
    if nu < 1e-12 or nv < 1e-12:
        raise ValueError("angle indéfini : deux points sont confondus avec le sommet")
    return math.degrees(math.acos(float(np.clip(u @ v / (nu * nv), -1.0, 1.0))))


def elevation_deg(origin, target):
    """Angle en degrés de la droite origine -> cible avec l'horizontale (positif vers le haut)."""
    d = np.asarray(target, float) - np.asarray(origin, float)
    horizontal = math.hypot(d[0], d[1])
    return math.degrees(math.atan2(d[2], horizontal))


def pdc_metrics(h_point, heel_point, wheel_center):
    """Grandeurs du poste de conduite : distances H-talon et H-volant, angle talon-H-volant, dénivelé et recul longitudinaux."""
    h, heel, wheel = (np.asarray(p, float) for p in (h_point, heel_point, wheel_center))
    return {"h_to_heel": float(np.linalg.norm(heel - h)), "h_to_wheel": float(np.linalg.norm(wheel - h)),
            "heel_h_wheel_angle": angle_at(heel, h, wheel), "heel_below_h": float(h[2] - heel[2]), "wheel_ahead_of_h": float(wheel[0] - h[0]),
            "wheel_above_h": float(wheel[2] - h[2]), "heel_slope": elevation_deg(h, heel), "wheel_slope": elevation_deg(h, wheel)}
