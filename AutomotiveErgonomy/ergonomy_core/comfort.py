# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — angles de moindre inconfort du conducteur et relation de confort du point Hx

Source : formation « Point Hx et Travelbox » (angles de moindre inconfort pour la conduite, relation de confort du membre inférieur 50 %). « La structure dimensionnelle
du poste doit être telle qu'en position de conduite, tous les angles articulaires du conducteur, quelle que soit sa taille, soient situés à l'intérieur des limites de
confort. » Aucun import FreeCAD.
"""

import math

from ergonomy_core import skeleton as K

#: angles de moindre inconfort pour la conduite (degrés) : (minimum, maximum, libellé)
LIMITS = {
    "A1": (20.0, 30.0, "inclinaison du buste"),
    "A2": (95.0, 120.0, "hanche (buste - cuisse)"),
    "A3": (95.0, 135.0, "genou (cuisse - jambe)"),
    "A4": (86.0, 105.0, "cheville (tibia - pied)"),
    "A5": (0.0, 45.0, "épaule (tronc - bras)"),
    "A6": (80.0, 170.0, "coude (bras - avant-bras)"),
    "A7": (170.0, 190.0, "poignet (flexion / extension)"),
}

#: limites plus étroites retenues par l'objet générique « zone volant » (Parametres_zone_implantation) pour construire la zone de la main
WHEEL_ZONE = {"A5": (5.0, 40.0), "A6": (90.0, 160.0)}

#: la semelle fait 8° avec le pied : tibia - pied = tibia - semelle + 8° (78° tibia-semelle = 86° tibia-pied)
SOLE_TO_FOOT = 8.0

#: relation de confort du membre inférieur 50 % : angle cuisse / horizontale constant jusqu'à 330 mm de hauteur d'assise, angle tibia-semelle constant, buste à 25°
THIGH_ANGLE = 18.0
TIBIA_SOLE_ANGLE = 78.0
CONSTANT_THIGH_UP_TO = 330.0


def _angle(u, v):
    return math.degrees(math.acos(max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1]) / (math.hypot(*u) * math.hypot(*v))))))


def angles(points, torso_angle):
    """Angles A1 à A6 d'un squelette (``skeleton.solve``) : A1 inclinaison du buste (``torso_angle``), A2 hanche, A3 genou, A4 tibia-pied, A5 épaule (angle entre le tronc
    épaule -> H et le bras), A6 coude. A7 (poignet) n'est pas calculé : la main prolonge l'avant-bras."""
    j = K.joint_angles(points)

    def vec(a, b):
        return (points[b][0] - points[a][0], points[b][1] - points[a][1])
    return {"A1": float(torso_angle), "A2": j["hanche"], "A3": j["genou"], "A4": j["cheville"] + SOLE_TO_FOOT,
            "A5": _angle(vec("epaule", "H"), vec("epaule", "coude")), "A6": j["coude"]}


def check(points, torso_angle, limits=None):
    """{angle : (valeur, minimum, maximum, dans les limites)} pour A1 à A6 ; ``limits`` remplace ``LIMITS`` (par exemple ``WHEEL_ZONE`` pour A5 et A6)."""
    table = dict(LIMITS)
    for key, bounds in (limits or {}).items():
        table[key] = (bounds[0], bounds[1], table[key][2])
    return {k: (v, table[k][0], table[k][1], table[k][0] <= v <= table[k][1]) for k, v in angles(points, torso_angle).items()}


def out_of_limits(points, torso_angle, limits=None):
    """Texte français des angles hors limites de confort (chaîne vide si tous sont dans les limites)."""
    parts = []
    for key, (value, low, high, ok) in check(points, torso_angle, limits).items():
        if not ok:
            parts.append("%s %s %.1f° (confort %.0f–%.0f°)" % (key, LIMITS[key][2], value, low, high))
    return " ; ".join(parts)


def relation_hx(dims, seat_height, thigh_angle=THIGH_ANGLE, tibia_sole=TIBIA_SOLE_ANGLE):
    """Relation de confort : distance horizontale talon -> H (vers l'arrière) pour une hauteur d'assise donnée, quand la cuisse fait ``thigh_angle`` avec l'horizontale
    et que le tibia fait ``tibia_sole`` avec la semelle (valable jusqu'à ``CONSTANT_THIGH_UP_TO`` mm de hauteur d'assise : au-delà l'angle de cuisse n'est plus constant et la
    courbe est celle de ``position.load_comfort_curve``). Renvoie ``(distance, angle de la semelle avec l'horizontale en degrés)`` ; vérifiée à 0,3 mm près sur la courbe
    du modèle CATIA pour le H50. ValueError au-delà de la hauteur d'assise de validité."""
    if seat_height > CONSTANT_THIGH_UP_TO + 1e-9:
        raise ValueError("l'angle de cuisse n'est constant que jusqu'à %.0f mm de hauteur d'assise ; utiliser la courbe de confort" % CONSTANT_THIGH_UP_TO)
    lc, lt = dims["Longueur_cuisse"], dims["Longueur_tibia"]

    def heel(dx, theta):
        hip = (-dx, seat_height)
        knee = (hip[0] + lc * math.cos(math.radians(thigh_angle)), hip[1] + lc * math.sin(math.radians(thigh_angle)))
        a = theta + math.radians(tibia_sole)
        ankle = (knee[0] - lt * math.cos(a), knee[1] - lt * math.sin(a))
        u = (math.cos(theta), math.sin(theta))
        n = (-u[1], u[0])
        return (ankle[0] - dims["DH_Cheville"] * u[0] - dims["DV_Cheville"] * n[0], ankle[1] - dims["DH_Cheville"] * u[1] - dims["DV_Cheville"] * n[1])
    dx, theta = 700.0, math.radians(40.0)
    for _ in range(80):
        r = heel(dx, theta)
        e = 1e-6
        r1, r2 = heel(dx + e, theta), heel(dx, theta + e)
        a = ((r1[0] - r[0]) / e, (r2[0] - r[0]) / e)
        b = ((r1[1] - r[1]) / e, (r2[1] - r[1]) / e)
        det = a[0] * b[1] - a[1] * b[0]
        if abs(det) < 1e-12:
            raise ValueError("relation de confort non résoluble pour cette hauteur d'assise")
        dx += (-r[0] * b[1] + r[1] * a[1]) / det
        theta += (-a[0] * r[1] + b[0] * r[0]) / det
        if abs(r[0]) + abs(r[1]) < 1e-10:
            break
    return dx, math.degrees(theta)
