# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — données de la conception pédale (exports de la macro CATIA : épure d'accélérateur, de débrayage, ergonomie transversale)

Repère de la pièce CATIA : x vers l'arrière du véhicule, z vers le haut, mm. Le mannequin 2D est dans un repère lié au point H, x vers l'avant : un point
(X, Z) du véhicule devient (X_H - X, Z - Z_H). Aucun import FreeCAD.
"""

import re

from ergonomy_core import catia_export as X

PERCENTILES = ("H50", "H95", "H05", "F05")


def _leaf(name):
    return name.split("\\")[-1]


def parameters(data):
    """{nom court : valeur numérique} des paramètres numériques de l'export (la dernière occurrence l'emporte) ; ``value`` est en mm ou en degrés."""
    out = {}
    for _doc, p in X.all_parameters(data):
        v = p.get("value")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[_leaf(p["name"])] = float(v)
    return out


def in_mannequin_frame(point, h):
    """Point (X, Z) du véhicule -> (x vers l'avant, z) relatif au point H (X_H, Z_H)."""
    return (h[0] - point[0], point[1] - h[1])


def h_point(data):
    """Point H du véhicule (X, Y, Z) et, s'il existe, celui du H95 (X, Z) dans l'export d'ergonomie transversale ; ``None`` pour ce qui manque."""
    p = parameters(data)
    keys = ("X_HX", "Y_HX", "Z_HX")
    hx = tuple(p[k] for k in keys) if all(k in p for k in keys) else None
    h95 = (p["X_H95"], p["Z_H95"]) if "X_H95" in p and "Z_H95" in p else None
    return {"HX": hx, "H95": h95}


def accelerator(data):
    """Résultats de l'épure d'accélérateur : articulation, rayon du patin, point talon sur le plancher et, par percentile, contacts de début et fin de course
    ({"debut": (X, Z), "fin": (X, Z), "angle_debut", "angle_fin"} en repère véhicule)."""
    p = parameters(data)
    out = {"articulation": (p.get("X_Articulation"), p.get("Z_Articulation")), "rayon_patin": p.get("Rayon_Patin"),
           "talon": (p.get("X_Point_Talon_Accel"), p.get("Z_Point_Talon_Accel")), "plan_y": p.get("Y_Plan_Accel"),
           "course": p.get("Course_Pedale"), "contact_debut_course": p.get("Contact_Deb_Course"), "contact_fin_course": p.get("Contact_Fin_Course"),
           "contacts": {}}
    for prof in PERCENTILES:
        c = {}
        for stage, token in (("debut", "Deb"), ("fin", "Fin")):
            x, z = p.get("%s_X_Contact_%s_Course" % (prof, token)), p.get("%s_Z_Contact_%s_Course" % (prof, token))
            if x is not None and z is not None:
                c[stage] = (x, z)
            angles = [v for k, v in p.items() if re.match(r"%s_Angle_Tibia_.*%s_Course$" % (prof, "Debut" if stage == "debut" else "Fin"), k)]
            if angles:
                c["angle_" + stage] = angles[0]
        if c:
            out["contacts"][prof] = c
    return out


def clutch(data):
    """Résultats de l'épure de débrayage : milieu de patin et point talon en début et fin de course, axe d'articulation (repère véhicule)."""
    p = parameters(data)

    def pair(x, z):
        return (p[x], p[z]) if x in p and z in p else None
    return {"milieu_patin_debut": pair("X_milieu_patin_debut_course", "Z_milieu_patin_debut_course"),
            "milieu_patin_fin": pair("X_milieu_patin_fin_course", "Z_milieu_patin_fin_course"),
            "talon_debut": pair("X_point_talon_debut_course", "Z_point_talon_debut_course"),
            "talon_fin": pair("X_point_talon_fin_course", "Z_point_talon_fin_course"),
            "articulation": pair("X_axe_articulation", "Z_axe_articulation"), "y": p.get("Y_debrayage")}


def mannequin_pedal_inputs(accel, h, profile="H50", stage="debut"):
    """Entrées du mannequin 2D issues de l'accélérateur, relatives au point H ``h`` = (X_H, Z_H) : ``{"talon": (x, z), "pedal": (x, z)}``.
    ``stage`` : "debut" ou "fin" de course ; ValueError si l'épure n'a pas de contact pour ce percentile."""
    contacts = accel["contacts"].get(profile, {})
    if stage not in contacts:
        raise ValueError("l'épure d'accélérateur ne donne pas le contact de %s en %s de course" % (profile, stage))
    if None in accel["talon"]:
        raise ValueError("l'épure d'accélérateur ne donne pas le point talon")
    return {"talon": in_mannequin_frame(accel["talon"], h), "pedal": in_mannequin_frame(contacts[stage], h)}


def brake(data):
    """Résultats de l'épure de frein (repère véhicule) : plan Y, talon, milieu de patin et contact en début et fin de course, articulation, rayon et course."""
    p = parameters(data)

    def pair(x, z):
        return (p[x], p[z]) if x in p and z in p else None
    return {"y": p.get("Y_plan_frein"), "talon_debut": pair("X_point_talon_debut_course", "Z_point_talon_debut_course"),
            "talon_fin": pair("X_point_talon_fin_course", "Z_point_talon_fin_course"),
            "milieu_debut": pair("point_milieu_debut_course_X", "point_milieu_debut_course_Z"), "milieu_fin": pair("point_milieu_fin_course_X", "point_milieu_fin_course_Z"),
            "contact_debut": pair("point_contact_debut_course_X", "point_contact_debut_course_Z"), "contact_fin": pair("point_contact_fin_course_X", "point_contact_fin_course_Z"),
            "articulation": pair("X_Axe_Articulation_Pedale", "Z_Axe_Articulation_Pedale"), "rayon_pedale": p.get("Rayon_Pedale"),
            "course_totale": p.get("Course_Totale"), "rayon_patin": p.get("Rayon_Patin"), "demultiplication_debut": p.get("Demultiplication_Debut_Course")}


def footrest(data):
    """Résultats de l'épure de repose-pied : point H95, point talon, plan Y, longueur, angle et angle de cheville en conduite."""
    p = parameters(data)
    return {"h95": (p["X_H95"], p["Z_H95"]) if "X_H95" in p and "Z_H95" in p else None,
            "talon": (p["X_point_talon"], p["Z_point_talon"]) if "X_point_talon" in p and "Z_point_talon" in p else None, "y": p.get("Y_repose_pied"),
            "longueur": p.get("longueur_rp"), "angle": p.get("angle_repose_pied"), "angle_cheville_conduite": p.get("angle_cheville_position_conduite")}


def classify(data):
    """Rôle d'un export de l'ensemble pédalier d'après ses paramètres : "accelerateur", "debrayage", "frein", "repose_pied", "transversale" ou "" si inconnu."""
    p = parameters(data)
    if "X_Point_Talon_Accel" in p:
        return "accelerateur"
    if "X_milieu_patin_debut_course" in p:
        return "debrayage"
    if "X_Axe_Articulation_Pedale" in p and "point_contact_debut_course_X" in p:
        return "frein"
    if "angle_repose_pied" in p:
        return "repose_pied"
    if "X_HX" in p and "Y_HX" in p:
        return "transversale"
    return ""


#: course du siège le long de la glissière par rapport au H50 (mm, positif vers l'arrière) : H95 recule de 100, H05 avance de 55, F05 avance de 110
#: (modèle zone volant : Recul_H95, Avance_H05, Avance_F05 ; le H05 vaut 110 dans « Glissiere » de l'ergonomie transversale : point à trancher)
SLIDE_TRAVEL = {"H50": 0.0, "H95": 100.0, "H05": -55.0, "F05": -110.0}


def seat_h_point(hx, profile, angle=4.0, travel=None):
    """Point H (X, Z) d'un percentile déduit du Hx de référence (H50) : il est sur la droite de la glissière, inclinée de ``angle`` degrés (vers le bas en
    reculant), à ``travel[profil]`` mm de Hx (``SLIDE_TRAVEL`` par défaut). ``hx`` = (X, Z) ; le H95 du modèle (1306,756 ; 393,024) est retrouvé à 0,001 mm."""
    import math
    s = (travel or SLIDE_TRAVEL)[profile]
    a = math.radians(angle)
    return (hx[0] + s * math.cos(a), hx[1] - s * math.sin(a))
