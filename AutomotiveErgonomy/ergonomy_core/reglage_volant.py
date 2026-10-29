# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — préconisation de la plage de réglage du volant (objet générique CATIA OG411, volant réglable en hauteur et en profondeur)

La plage de réglage est la zone des positions du centre de volant que le réglage doit couvrir. Dans le plan de symétrie (X vers l'arrière, Z vers le haut, repère véhicule) elle est
délimitée par :

- deux axes de colonne, inclinés de ``angle_haut`` (31° par défaut) et ``angle_bas`` (27°) : le premier passe par le point « haut tiré », le second par le point « bas poussé » ;
- deux arcs de cercle centrés à l'intersection de ces deux axes (le centre de pivot), de rayons égaux aux distances du centre aux deux points. Si l'écart entre les deux rayons est
  plus petit que le débattement du volant (50 mm), le rayon extérieur est porté à rayon intérieur + débattement.

Les points « haut tiré » et « bas poussé » dépendent des zones d'atteinte (courbes H95 2015, limite de confort F05) définies dans un modèle d'entrée : ils sont donnés en entrée. Validé sur
la zone « hauteur + profondeur avec rehausse » du modèle CATIA (sommets à 0,1 mm, point A au barycentre à 0,5 mm). Aucun import FreeCAD.
"""

import math


def _direction(angle):
    a = math.radians(angle)
    return (math.cos(a), math.sin(a))


def _intersect(p, u, q, v):
    det = u[0] * (-v[1]) - u[1] * (-v[0])
    if abs(det) < 1e-12:
        raise ValueError("les deux axes de colonne sont parallèles : angles haut et bas identiques")
    rx, rz = q[0] - p[0], q[1] - p[1]
    t = (rx * (-v[1]) - rz * (-v[0])) / det
    return (p[0] + t * u[0], p[1] + t * u[1])


def plage_hauteur_profondeur(haut_tire, bas_pousse, angle_haut=31.0, angle_bas=27.0, debattement=50.0):
    """Plage de réglage en hauteur et profondeur : ``{"centre", "r_int", "r_ext", "sommets" (V1..V4), "point_a"}``.

    ``haut_tire`` et ``bas_pousse`` : (X, Z) du centre de volant en position haute tirée et basse poussée ; les axes de colonne passent par ces points avec les angles donnés (montant
    vers l'arrière). ``sommets`` : V1 = axe haut / arc intérieur, V2 = axe haut / arc extérieur (le point haut tiré), V3 = axe bas / arc extérieur, V4 = axe bas / arc intérieur (le point
    bas poussé). ``point_a`` : barycentre de la zone, position moyenne recommandée. ValueError si les axes sont parallèles ou si les deux points sont confondus."""
    u_h, u_b = _direction(angle_haut), _direction(angle_bas)
    centre = _intersect(haut_tire, u_h, bas_pousse, u_b)
    r_h, r_b = math.dist(centre, haut_tire), math.dist(centre, bas_pousse)
    if min(r_h, r_b) < 1e-6:
        raise ValueError("les points haut tiré et bas poussé sont confondus avec le centre de pivot")
    r_int, r_ext = sorted((r_h, r_b))
    if r_ext - r_int < debattement:
        r_ext = r_int + debattement
    # le point haut tiré est sur l'arc extérieur si r_h >= r_b ; sinon les rôles s'inversent
    outer_is_haut = r_h >= r_b

    def at(radius, u):
        return (centre[0] + radius * u[0], centre[1] + radius * u[1])
    v1 = at(r_int, u_h) if outer_is_haut else at(r_ext, u_h)
    v2 = at(r_ext, u_h) if outer_is_haut else at(r_int, u_h)
    v3 = at(r_ext, u_b) if outer_is_haut else at(r_int, u_b)
    v4 = at(r_int, u_b) if outer_is_haut else at(r_ext, u_b)
    # barycentre de la surface (secteur annulaire entre les deux axes)
    a1, a2 = math.radians(angle_bas), math.radians(angle_haut)
    lo, hi = min(a1, a2), max(a1, a2)
    mean = 0.5 * (lo + hi)
    half = 0.5 * (hi - lo)
    radial = (2.0 / 3.0) * (r_ext ** 3 - r_int ** 3) / (r_ext ** 2 - r_int ** 2) * (math.sin(half) / half if half else 1.0)
    point_a = (centre[0] + radial * math.cos(mean), centre[1] + radial * math.sin(mean))
    return {"centre": centre, "r_int": r_int, "r_ext": r_ext, "sommets": [v1, v2, v3, v4], "point_a": point_a, "angle_haut": angle_haut, "angle_bas": angle_bas}
