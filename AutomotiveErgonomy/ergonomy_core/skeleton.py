# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — squelette 2D du mannequin (points articulaires et segments)

Repère local : origine au point H (HX), x vers l'avant du véhicule (vers les pieds), z vers le haut, en mm.
Le calcul reprend la construction de l'esquisse « Esquisse_Squelette » du modèle CATIA ERGOMAN2D V1.8 (vérifiée sur le H50 exporté) :

  * épaule = H + longueur_buste dans la direction inclinée de ``angle_buste`` en arrière de la verticale ;
  * cou : à partir de l'épaule, la direction épaule→H tournée de ``angle_buste_cou`` ; centre de la tête à DV_Oeil_Cou au-dessus du cou,
    œil à DH_Oeil_Tete devant le centre, sommet de tête à DV_Oeil_Tete au-dessus du centre ;
  * jambe (cinématiques où H et talon sont connus : Point_HX_fixe, Point_Talon_fixe, Libre_Talon_cheville) : cheville = talon + DH_Cheville le long
    de la semelle + DV_Cheville perpendiculairement ; la direction de la semelle est celle qui donne ``angle_semelle_tibia`` entre tibia et semelle ;
    genou = intersection des cercles (cuisse autour de H, tibia autour de la cheville), côté haut ;
  * bras : coude = intersection des cercles (bras autour de l'épaule, avant-bras + main autour de la main), côté bas ; poignet sur le segment coude→main.
Aucun import FreeCAD.
"""

import math

#: segments du squelette, tous orientés du point H (racine) vers les extrémités : chaque couple est (origine, extrémité) dans la chaîne cinématique
SEGMENTS = (("H", "epaule"), ("epaule", "cou"), ("cou", "centre_tete"), ("centre_tete", "oeil"), ("centre_tete", "tete_haut"), ("epaule", "coude"),
            ("coude", "poignet"), ("poignet", "main"), ("H", "genou"), ("genou", "cheville"), ("cheville", "talon"), ("talon", "bout_pied"))


def _add(p, q):
    return (p[0] + q[0], p[1] + q[1])


def _sub(p, q):
    return (p[0] - q[0], p[1] - q[1])


def _scale(p, k):
    return (p[0] * k, p[1] * k)


def _norm(p):
    return math.hypot(p[0], p[1])


def _rotate(p, angle):
    c, s = math.cos(angle), math.sin(angle)
    return (c * p[0] - s * p[1], s * p[0] + c * p[1])


def _circle_intersection(c1, r1, c2, r2, side):
    """Intersection des cercles ; ``side`` = +1 pour la solution à gauche de c1→c2 (au-dessus si c1→c2 va vers l'avant), -1 pour la droite."""
    d = _norm(_sub(c2, c1))
    if d > r1 + r2 + 1e-9 or d < abs(r1 - r2) - 1e-9 or d == 0:
        raise ValueError("segments trop courts ou trop longs pour joindre les deux points (distance %.1f mm, longueurs %.1f et %.1f mm)" % (d, r1, r2))
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(r1 * r1 - a * a, 0.0))
    u = _scale(_sub(c2, c1), 1.0 / d)
    base = _add(c1, _scale(u, a))
    return _add(base, _scale((-u[1], u[0]), side * h))


def _wrap(angle):
    return (angle + math.pi) % (2 * math.pi) - math.pi


def _leg(dims, talon, shoe_tibia, theta=None):
    """(cheville, genou, direction de la semelle en rad) pour l'angle semelle-tibia imposé (degrés) ; si ``theta`` (rad) est donné, la semelle a cette direction
    (cinématique « Libre_Direction_pedale » : la semelle va du talon au point pédale) et ``shoe_tibia`` est ignoré."""
    target = math.radians(shoe_tibia) if shoe_tibia is not None else 0.0

    def build(theta):
        u = (math.cos(theta), math.sin(theta))
        n = (-u[1], u[0])
        ankle = _add(talon, _add(_scale(u, dims["DH_Cheville"]), _scale(n, dims["DV_Cheville"])))
        knee = _circle_intersection((0.0, 0.0), dims["Longueur_cuisse"], ankle, dims["Longueur_tibia"], +1)
        return ankle, knee

    if theta is not None:
        return build(theta) + (theta,)

    def error(theta):
        ankle, knee = build(theta)
        tibia = _sub(knee, ankle)
        return _wrap(math.atan2(tibia[1], tibia[0]) - theta - target)

    steps, lo = 180, math.radians(-20.0)
    hi_end = math.radians(110.0)
    prev_t, prev_e = None, None
    for i in range(steps + 1):
        t = lo + (hi_end - lo) * i / steps
        try:
            e = error(t)
        except ValueError:
            prev_t = None
            continue
        if prev_t is not None and prev_e * e <= 0 and abs(prev_e - e) < math.pi:
            a, b, ea = prev_t, t, prev_e
            for _ in range(80):
                m = 0.5 * (a + b)
                em = error(m)
                if ea * em <= 0:
                    b = m
                else:
                    a, ea = m, em
            theta = 0.5 * (a + b)
            return build(theta) + (theta,)
        prev_t, prev_e = t, e
    raise ValueError("aucune orientation de semelle ne donne l'angle semelle-tibia de %.1f° avec ces positions de H et du talon" % shoe_tibia)


def solve(dims, talon, hand, torso_angle=25.0, shoe_tibia=93.944, pedal=None):
    """Points articulaires {nom: (x, z)} du mannequin.

    ``dims`` : dimensions du percentile (dimensions_for) ; ``talon`` et ``hand`` : positions relatives au point H, x vers l'avant ;
    ``torso_angle`` : inclinaison du buste en arrière de la verticale (°) ; ``shoe_tibia`` : angle semelle-tibia (°) ;
    ``pedal`` : point pédale (x, z relatifs au point H) : s'il est donné, la semelle est dirigée du talon vers ce point et ``shoe_tibia`` est un résultat."""
    a = math.radians(torso_angle)
    shoulder = (-dims["Longueur_buste"] * math.sin(a), dims["Longueur_buste"] * math.cos(a))
    to_hip = _scale(_sub((0.0, 0.0), shoulder), 1.0 / dims["Longueur_buste"])
    neck = _add(shoulder, _scale(_rotate(to_hip, math.radians(dims["angle_buste_cou"])), dims["Longueur_cou"]))
    centre = (neck[0], neck[1] + dims["DV_Oeil_Cou"])
    eye = (centre[0] + dims["DH_Oeil_Tete"], centre[1])
    top = (centre[0], centre[1] + dims["DV_Oeil_Tete"])
    theta_fixed = None
    if pedal is not None:
        theta_fixed = math.atan2(pedal[1] - talon[1], pedal[0] - talon[0])
    ankle, knee, theta = _leg(dims, talon, shoe_tibia, theta_fixed)
    toe = _add(talon, (dims["Longueur_pied"] * math.cos(theta), dims["Longueur_pied"] * math.sin(theta)))
    forearm = dims["Longueur_avant_bras"] + dims["Longueur_main"]
    elbow = _circle_intersection(shoulder, dims["Longueur_bras"], hand, forearm, -1)
    wrist = _add(elbow, _scale(_sub(hand, elbow), dims["Longueur_avant_bras"] / forearm))
    return {"H": (0.0, 0.0), "epaule": shoulder, "cou": neck, "centre_tete": centre, "oeil": eye, "tete_haut": top, "coude": elbow, "poignet": wrist,
            "main": tuple(hand), "genou": knee, "cheville": ankle, "talon": tuple(talon), "bout_pied": toe,
            "angle_semelle_horizontale": math.degrees(theta), "angle_semelle_tibia": math.degrees(_wrap(math.atan2(knee[1] - ankle[1], knee[0] - ankle[0]) - theta))}


TABLES = ("positionnement_v1_2", "pedalier_v2_0")


def dimensions_for(profile, table=None):
    """Dimensions d'un percentile (H50, H95, H05, F05, SAE ; CRASH dans la table du pédalier) lues dans data/mannequin2d/dimensions.json ; KeyError si le profil
    est inconnu. ``table`` : « positionnement_v1_2 » (défaut : modèle de positionnement ERGOMAN2D) ou « pedalier_v2_0 » (objet générique de l'ensemble pédalier,
    dimensions différentes pour le H95, le H05 et le F05)."""
    import json
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "mannequin2d", "dimensions.json")
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if table in (None, "positionnement_v1_2"):
        return dict(data["dimensions"][profile])
    if table not in data.get("tables", {}):
        raise KeyError("table de dimensions inconnue : %s" % table)
    return dict(data["tables"][table]["dimensions"][profile])


def _angle_between(u, v):
    cos = (u[0] * v[0] + u[1] * v[1]) / (math.hypot(*u) * math.hypot(*v))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def joint_angles(points):
    """Angles intérieurs des articulations (degrés), pour les comparer à ceux du modèle CATIA : hanche (buste-cuisse), genou (cuisse-jambe),
    cheville (tibia-semelle), coude (bras-avant-bras)."""
    def vec(a, b):
        return (points[b][0] - points[a][0], points[b][1] - points[a][1])
    return {"hanche": _angle_between(vec("H", "epaule"), vec("H", "genou")),
            "genou": _angle_between(vec("genou", "H"), vec("genou", "cheville")),
            "cheville": _angle_between(vec("cheville", "genou"), vec("talon", "bout_pied")),
            "coude": _angle_between(vec("coude", "epaule"), vec("coude", "poignet"))}
