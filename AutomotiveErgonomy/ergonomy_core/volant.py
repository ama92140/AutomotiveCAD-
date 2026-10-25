# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — zone d'implantation du centre volant (objet générique CATIA OG411 « zone volant »)

La zone du H50 est le polygone des positions W du centre de volant qui respectent, dans le plan de symétrie (x vers l'arrière, z vers le haut, repère véhicule) :

1. ``sagittale`` (haut) : W ne dépasse pas la hauteur de l'épaule (Horizontale_Epaule) ;
2. ``sagittale`` (arc) : W reste à au moins sqrt(bras² + (avant-bras + main)²) de l'épaule (coude fléchi à 90° au plus) ;
3. ``sagittale`` (courbe) : la prise en main G, centre du cercle de jante supérieur du volant, reste à l'intérieur de la courbe d'atteinte pleine main du mannequin ;
4. ``genou`` : l'axe de colonne passant par W (direction : angle du volant, vers l'avant et le bas) reste à au moins rayon du genou + jeu + épaisseur de colonne du genou
   calculé (la cuisse tournée de ``Angle_cuisse`` autour de H) ;
5. ``cuisse`` : le cercle de jante inférieur du volant reste au-dessus de la cuisse (ligne d'épaisseur de cuisse, parallèle à la cuisse tournée de ``Angle_cuisse``), à
   l'interpénétration près.

Le volant est le capsule de la figure CATIA : segment de ``Diametre_interne_volant`` de long (cercles de jante de rayon ``Diametre_jante_volant`` / 2 à ses extrémités),
perpendiculaire à l'axe de colonne, décalé de 15 mm (rayon de jante) le long de l'axe par rapport à W. Les limites « vision » et « abdomen » du modèle ne bornent pas
le polygone du H50 nominal et ne sont pas encore reprises. Seule la zone nominale du H50 est reproduite (à moins de 0,3 mm des sommets du modèle CATIA). Aucun import FreeCAD.
"""

import json
import math
import os

from ergonomy_core import skeleton as K

#: paramètres de l'objet générique (Parametres_volant, Parametres_zone_volant, Parametres_zone_implantation) pour le H50
H50_DEFAULTS = {"angle_volant": 29.0, "diametre_interne": 340.0, "diametre_jante": 30.0, "epaisseur_colonne": 80.0, "rayon_genou": 51.0, "jeu_genou": 0.0,
                "epaisseur_cuisse": 55.0, "interpenetration": 20.0, "angle_cuisse": 4.0}


def reach_curve(path=None):
    """Courbe d'atteinte pleine main du H50, relative au point H : liste triée de (x, z) (x vers l'arrière), lue dans ``data/mannequin2d/courbe_atteinte_H50.json``."""
    target = path or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "mannequin2d", "courbe_atteinte_H50.json")
    with open(target, encoding="utf-8") as handle:
        return sorted((float(z), float(x)) for x, z in json.load(handle)["samples"])        # triée par z croissant : (z, x)


def _interp(table, z):
    """x de la courbe d'atteinte à la cote z (interpolation linéaire, extrapolation constante)."""
    if z <= table[0][0]:
        return table[0][1]
    if z >= table[-1][0]:
        return table[-1][1]
    lo, hi = 0, len(table) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if table[mid][0] <= z:
            lo = mid
        else:
            hi = mid
    (z0, x0), (z1, x1) = table[lo], table[hi]
    return x0 + (x1 - x0) * (z - z0) / (z1 - z0)


def geometry(h, talon, dims, torso=25.0, shoe_tibia=78.0, params=None):
    """Éléments du mannequin utilisés par la zone, dans le repère véhicule : ``shoulder`` (S), ``thigh_slope`` (pente de la cuisse tournée, ° sous l'horizontale vers
    l'arrière), ``knee`` (genou calculé : cuisse tournée de ``angle_cuisse`` autour de H) et ``reach_min`` (portée minimale bras + avant-bras + main à 90°).
    ``h`` et ``talon`` : (X, Z) véhicule ; la jambe est résolue avec le talon fixe et l'angle tibia-semelle ``shoe_tibia`` (78° pour le H50)."""
    p = dict(H50_DEFAULTS, **(params or {}))
    sol = K.solve(dims, (h[0] - talon[0], talon[1] - h[1]), (300.0, 300.0), torso, shoe_tibia)
    to_vehicle = lambda q: (h[0] - q[0], h[1] + q[1])
    shoulder = to_vehicle(sol["epaule"])
    knee_real = to_vehicle(sol["genou"])
    thigh = math.degrees(math.atan2(knee_real[1] - h[1], -(knee_real[0] - h[0])))          # cuisse montante vers l'avant
    slope = thigh + p["angle_cuisse"]
    s = math.radians(slope)
    knee = (h[0] - dims["Longueur_cuisse"] * math.cos(s), h[1] + dims["Longueur_cuisse"] * math.sin(s))
    reach_min = math.hypot(dims["Longueur_bras"], dims["Longueur_avant_bras"] + dims["Longueur_main"])
    return {"shoulder": shoulder, "thigh_slope": slope, "knee": knee, "reach_min": reach_min, "thigh_real": thigh}


def _lines(pairs):
    return pairs


def zone_h50(h, talon, dims, params=None, curve=None, torso=25.0, shoe_tibia=78.0):
    """Polygone de la zone d'implantation du H50 : dictionnaire ``{"vertices": [P1..P5], "edges": [noms], "geometry": ...}`` (sommets dans l'ordre : haut-droite
    de la zone, arc, droite de colonne, droite de cuisse, courbe d'atteinte, retour en haut) en coordonnées véhicule (X, Z)."""
    p = dict(H50_DEFAULTS, **(params or {}))
    g = geometry(h, talon, dims, torso, shoe_tibia, p)
    table = curve or reach_curve()
    beta = math.radians(p["angle_volant"])
    a = (-math.cos(beta), -math.sin(beta))                  # axe de colonne : vers l'avant et le bas
    u = (math.sin(beta), -math.cos(beta))                   # plan du volant : vers l'arrière et le bas
    half = p["diametre_interne"] / 2.0
    tube = p["diametre_jante"] / 2.0
    c_low = (half * u[0] + tube * a[0], half * u[1] + tube * a[1])         # centre du cercle de jante inférieur, par rapport à W
    c_up = (-half * u[0] + tube * a[0], -half * u[1] + tube * a[1])        # prise en main : cercle de jante supérieur
    s = math.radians(g["thigh_slope"])
    n_up = (math.sin(s), math.cos(s))
    top_point = (h[0] + p["epaisseur_cuisse"] * n_up[0], h[1] + p["epaisseur_cuisse"] * n_up[1])
    sh = g["shoulder"]
    # 1) haut : z <= z_epaule
    z_top = sh[1]
    # 2) arc : |W - S| >= reach_min
    r_min = g["reach_min"]
    # 4) genou : (K - W) . u >= R_genou + jeu + colonne
    d_knee = p["rayon_genou"] + p["jeu_genou"] + p["epaisseur_colonne"]
    # 5) cuisse : n_up . (W - top_point) >= tube - interpenetration - n_up . c_low
    c_thigh = tube - p["interpenetration"] - (n_up[0] * c_low[0] + n_up[1] * c_low[1])
    # 3) courbe d'atteinte : x_G >= h_x + curve_x(z_G - h_z), G = W + c_up

    def x_reach(z_w):
        return h[0] + _interp(table, z_w + c_up[1] - h[1]) - c_up[0]

    def line_knee(z):                                       # droite : (K - W).u = d  ->  W.u = K.u - d
        k = g["knee"]
        rhs = k[0] * u[0] + k[1] * u[1] - d_knee
        return (rhs - u[1] * z) / u[0]

    def line_thigh(z):                                      # n_up . W = n_up . top_point + c_thigh
        rhs = n_up[0] * top_point[0] + n_up[1] * top_point[1] + c_thigh
        return (rhs - n_up[1] * z) / n_up[0]

    def bisect(f, lo, hi):
        flo = f(lo)
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            fm = f(mid)
            if flo * fm <= 0:
                hi = mid
            else:
                lo, flo = mid, fm
        return 0.5 * (lo + hi)
    sx = sh[0]
    # P1 : haut / arc
    p1 = (sx - math.sqrt(r_min ** 2 - (z_top - sh[1]) ** 2), z_top)
    # P2 : arc / droite de genou (z décroissant le long de l'arc)
    z2 = bisect(lambda z: sx - math.sqrt(max(r_min ** 2 - (z - sh[1]) ** 2, 0.0)) - line_knee(z), z_top - 200.0, z_top)
    p2 = (line_knee(z2), z2)
    # P3 : genou / cuisse
    z3 = bisect(lambda z: line_knee(z) - line_thigh(z), 600.0, z_top)
    p3 = (line_knee(z3), z3)
    # P4 : cuisse / courbe d'atteinte
    z4 = bisect(lambda z: line_thigh(z) - x_reach(z), 600.0, z_top)
    p4 = (line_thigh(z4), z4)
    # P5 : courbe d'atteinte / haut
    p5 = (x_reach(z_top), z_top)
    return {"vertices": [p1, p2, p3, p4, p5], "edges": ["arc de portée minimale", "colonne / genou", "cuisse", "courbe d'atteinte", "épaule"], "geometry": g,
            "wheel": {"c_low": c_low, "c_up": c_up, "axis": a, "plane": u}}


def heel_on_floor(h, floor_z, curve=None):
    """Point talon (X, Z) pour un point H donné quand le talon est au sol (``floor_z``) : le talon est à la distance horizontale de la relation de confort pour la hauteur
    d'assise H - floor_z (courbe réelle du modèle ``position.load_comfort_curve``). ValueError si la hauteur d'assise sort de la courbe (100 à 690 mm)."""
    from ergonomy_core import position as PS
    table = curve or PS.load_comfort_curve()
    height = h[1] - floor_z
    dx = None
    for (x0, z0), (x1, z1) in zip(table, table[1:]):
        if (z0 - height) * (z1 - height) <= 0 and z0 != z1:
            dx = x0 + (x1 - x0) * (height - z0) / (z1 - z0)
            break
    if dx is None:
        raise ValueError("hauteur d'assise %.1f mm hors de la courbe de confort (%.0f à %.0f mm)" % (height, min(z for _, z in table), max(z for _, z in table)))
    return (h[0] - dx, floor_z)


def zone_h50_from_hx(h, seat_height=None, floor_z=None, params=None, dims=None):
    """Zone du H50 pour le point H ``h`` = (X, Z) : le talon est posé au sol à la distance de la relation de confort (``floor_z`` = Z du sol du pied, ou ``h[1] - seat_height``).
    ``dims`` : dimensions du H50 (table du pédalier v2.0 par défaut, celle de l'objet générique)."""
    if floor_z is None:
        if seat_height is None:
            raise ValueError("donnez la hauteur d'assise ou la cote du sol du pied")
        floor_z = h[1] - seat_height
    dims = dims or K.dimensions_for("H50", "pedalier_v2_0")
    talon = heel_on_floor(h, floor_z)
    zone = zone_h50(h, talon, dims, params)
    zone["talon"] = talon
    return zone
