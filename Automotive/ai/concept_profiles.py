# -*- coding: utf-8 -*-
"""Règles conceptuelles et ergonomiques V1 pour Automotive.

Cette couche fournit une première base **automatique** pour générer des
références ergonomiques à partir de la fiche concept et d'un coefficient de
compromis. Dans cette V1, les valeurs proviennent d'un profilage interne
règle-based (pas encore depuis une base constructeur externe).
"""

from __future__ import annotations


def safe_float(value, default=0.0):
    try:
        if value is None:
            return float(default)
        if hasattr(value, 'Value'):
            return float(value.Value)
        return float(value)
    except Exception:
        try:
            txt = str(value).replace('mm', '').replace('°', '').replace(',', '.').strip()
            return float(txt)
        except Exception:
            return float(default)


def clamp01(value):
    try:
        v = float(value)
    except Exception:
        v = 0.5
    return max(0.0, min(1.0, v))


SEGMENT_PROFILES = {
    'A':   {'hx_x': 860.0,  'hx_y': 330.0, 'hx_z': 230.0, 'vision_high': 1090.0, 'vision_low': 680.0, 'compression': 105.0},
    'B':   {'hx_x': 930.0,  'hx_y': 345.0, 'hx_z': 245.0, 'vision_high': 1110.0, 'vision_low': 690.0, 'compression': 110.0},
    'C':   {'hx_x': 1000.0, 'hx_y': 400.0, 'hx_z': 280.0, 'vision_high': 1180.0, 'vision_low': 720.0, 'compression': 120.0},
    'D':   {'hx_x': 1060.0, 'hx_y': 415.0, 'hx_z': 300.0, 'vision_high': 1210.0, 'vision_low': 735.0, 'compression': 125.0},
    'E':   {'hx_x': 1120.0, 'hx_y': 430.0, 'hx_z': 315.0, 'vision_high': 1230.0, 'vision_low': 745.0, 'compression': 130.0},
    'SUV': {'hx_x': 1050.0, 'hx_y': 430.0, 'hx_z': 360.0, 'vision_high': 1290.0, 'vision_low': 790.0, 'compression': 150.0},
    'MPV': {'hx_x': 1070.0, 'hx_y': 435.0, 'hx_z': 370.0, 'vision_high': 1300.0, 'vision_low': 800.0, 'compression': 155.0},
    'LCV': {'hx_x': 1100.0, 'hx_y': 440.0, 'hx_z': 390.0, 'vision_high': 1325.0, 'vision_low': 815.0, 'compression': 165.0},
    'Sport': {'hx_x': 980.0, 'hx_y': 395.0, 'hx_z': 230.0, 'vision_high': 1080.0, 'vision_low': 665.0, 'compression': 100.0},
}

BODY_DELTAS = {
    'Berline':    {'hx_z': 0.0,  'vision_high': 0.0,  'vision_low': 0.0},
    'SUV':        {'hx_z': 35.0, 'vision_high': 35.0, 'vision_low': 25.0},
    'Break':      {'hx_z': 10.0, 'vision_high': 10.0, 'vision_low': 5.0},
    'Cabriolet':  {'hx_z': -5.0, 'vision_high': -20.0, 'vision_low': -15.0},
    'Coupé':      {'hx_z': -18.0, 'vision_high': -35.0, 'vision_low': -18.0},
    'Utilitaire': {'hx_z': 45.0, 'vision_high': 45.0, 'vision_low': 30.0},
    'Camion':     {'hx_z': 70.0, 'vision_high': 70.0, 'vision_low': 45.0},
    'Moto':       {'hx_z': -60.0, 'vision_high': -80.0, 'vision_low': -70.0},
}

DRIVING_POSITION_DELTAS = {
    'Basse':    {'hx_z': -30.0, 'vision_high': -40.0, 'vision_low': -25.0},
    'Standard': {'hx_z': 0.0,   'vision_high': 0.0,   'vision_low': 0.0},
    'Haute':    {'hx_z': 35.0,  'vision_high': 45.0,  'vision_low': 30.0},
}

TARGET_POPULATION_DELTAS = {
    'F05':  {'hx_x': -15.0, 'hx_z': -8.0,  'vision_high': -10.0, 'vision_low': -5.0},
    'H50':  {'hx_x': 0.0,   'hx_z': 0.0,   'vision_high': 0.0,   'vision_low': 0.0},
    'H95':  {'hx_x': 15.0,  'hx_z': 12.0,  'vision_high': 12.0,  'vision_low': 8.0},
    'Mixte':{'hx_x': 0.0,   'hx_z': 4.0,   'vision_high': 4.0,   'vision_low': 2.0},
}


def get_vehicle_text(vehicle, attr, default=''):
    try:
        value = getattr(vehicle, attr)
    except Exception:
        return default
    if isinstance(value, (list, tuple)):
        return default
    txt = str(value).strip()
    return txt or default


def get_segment_profile(segment):
    return dict(SEGMENT_PROFILES.get(segment, SEGMENT_PROFILES['C']))


def compute_ergonomic_profile(vehicle):
    segment = get_vehicle_text(vehicle, 'VehicleSegment', 'C')
    body = get_vehicle_text(vehicle, 'BodyStyle', 'Berline')
    driving = get_vehicle_text(vehicle, 'DrivingPosition', 'Standard')
    population = get_vehicle_text(vehicle, 'TargetPopulation', 'H50')
    coeff = clamp01(getattr(vehicle, 'CompromiseCoefficient', 0.5))

    profile = get_segment_profile(segment)
    for key, delta in BODY_DELTAS.get(body, {}).items():
        profile[key] = profile.get(key, 0.0) + delta
    for key, delta in DRIVING_POSITION_DELTAS.get(driving, {}).items():
        profile[key] = profile.get(key, 0.0) + delta
    for key, delta in TARGET_POPULATION_DELTAS.get(population, {}).items():
        profile[key] = profile.get(key, 0.0) + delta

    wb = safe_float(getattr(vehicle, 'Wheelbase', 2700.0), 2700.0)
    ow = safe_float(getattr(vehicle, 'OverallWidth', 1850.0), 1850.0)
    oh = safe_float(getattr(vehicle, 'OverallHeight', 1450.0), 1450.0)

    # Ré-ancrage léger par géométrie véhicule.
    profile['hx_x'] = max(780.0, min(1280.0, 0.36 * wb + 20.0))
    profile['hx_y'] = max(320.0, min(480.0, 0.215 * ow))
    profile['hx_z'] = max(190.0, min(500.0, profile['hx_z'] + 0.05 * max(0.0, oh - 1400.0)))

    # Compromis : 0 = plus style / plus bas ; 1 = plus ergo / plus robuste.
    style_bias = {
        'hx_z': -25.0,
        'vision_high': -45.0,
        'vision_low': -28.0,
        'compression': -10.0,
    }
    tech_bias = {
        'hx_z': +25.0,
        'vision_high': +50.0,
        'vision_low': +30.0,
        'compression': +15.0,
    }
    for key in ('hx_z', 'vision_high', 'vision_low', 'compression'):
        base = profile.get(key, 0.0)
        profile[key] = base + (1.0 - coeff) * style_bias[key] + coeff * tech_bias[key]

    profile['r_x'] = profile['hx_x'] - 20.0
    profile['r_y'] = max(280.0, profile['hx_y'] - 50.0)
    profile['r_z'] = profile['hx_z'] + 20.0

    source = f"Profil interne {segment}/{body}/{driving}/{population} - compromis {coeff:.2f}"
    profile['source'] = source
    profile['segment'] = segment
    profile['body'] = body
    profile['driving'] = driving
    profile['population'] = population
    profile['compromise'] = coeff
    return profile


def apply_ergonomic_profile(vehicle):
    profile = compute_ergonomic_profile(vehicle)
    vehicle.HxX = f"{profile['hx_x']:.1f} mm"
    vehicle.HxY = f"{profile['hx_y']:.1f} mm"
    vehicle.HxZ = f"{profile['hx_z']:.1f} mm"
    vehicle.RPointX = f"{profile['r_x']:.1f} mm"
    vehicle.RPointY = f"{profile['r_y']:.1f} mm"
    vehicle.RPointZ = f"{profile['r_z']:.1f} mm"
    vehicle.VisionHigh = f"{profile['vision_high']:.1f} mm"
    vehicle.VisionLow = f"{profile['vision_low']:.1f} mm"
    vehicle.CompressionPlaneZ = f"{profile['compression']:.1f} mm"
    try:
        vehicle.ErgonomicsSource = profile['source']
    except Exception:
        pass
    return profile
