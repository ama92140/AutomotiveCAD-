# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — paramètres d'un projet de poste de conduite (architecture PDC)

Les objets génériques CATIA donnent des valeurs d'exemple (Hx, hauteur d'assise, angle de glissière, courses, angle de volant…) : elles ne valent que comme valeurs par défaut,
chaque projet doit les instancier. Ce module décrit l'ensemble des paramètres d'un projet et la loi de déplacement du siège :

- le siège coulisse sur une glissière inclinée (``slide_angle``, par exemple 3°, 4°, 5°, 6°), par crans de ``slide_step`` mm (10 mm) ;
- la droite de glissière nominale passe par le point Hx du H50 ; on décale de ``travel[profil]`` mm le long de cette droite, vers l'avant pour le F05 (et le H05), vers l'arrière
  pour le H95 ; le décalage est ramené au cran le plus proche ;
- deux autres déplacements, haut et bas (rehausse) : les paramètres ``riser_up`` et ``riser_down`` (dX, dZ), définis par rapport au Hx, donnent le point de passage de la
  droite de rehausse haute ou basse, parallèle à la glissière. Le point H du H50 est sur cette droite à l'endroit où le point pédale (à ``heel_pedal_distance`` du talon, sur la
  semelle qui fait ``tibia_sole`` avec le tibia, le talon étant au sol à la distance de la courbe de confort) est sur l'arc de la pédale ``pedal_arc`` (``riser_h50``).

Repère du véhicule : X vers l'arrière, Z vers le haut, mm. Aucun import FreeCAD.
"""

import math

#: valeurs par défaut = valeurs génériques des objets CATIA (zone volant OG411 et pédalier OG064) : à instancier pour chaque projet
GENERIC = {
    "hx": None,                                   # (X, Y, Z) du point Hx du H50 : à donner (1300 ; -350 ; 500 dans l'objet volant, 1207 ; -350 ; 400 dans le pédalier)
    "slide_angle": 4.0,                           # inclinaison de la glissière (° ; le siège descend en reculant)
    "slide_step": 10.0,                           # crantage de la glissière (mm)
    "travel": {"F05": 110.0, "H05": 55.0, "H95": 100.0},     # décalage depuis le Hx du H50 (mm) : vers l'avant pour F05 et H05, vers l'arrière pour H95
    "riser_up": (-35.0, 35.0),                    # point de passage de la droite de rehausse haute par rapport à Hx (dX, dZ) ; (-15, 25) dans un autre exemplaire du modèle
    "riser_down": (35.0, -35.0),                  # point de passage de la droite de rehausse basse par rapport à Hx (dX, dZ) ; (13, -25) dans un autre exemplaire du modèle
    "pedal_arc": (653.371, -109.017, 174.142),    # arc de la pédale du H50 : centre à (dX vers l'avant, dZ) du Hx nominal et rayon (esquisse Squelette_H50 du modèle zone volant)
    "heel_pedal_distance": 190.0,                 # distance talon - point pédale (mm)
    "tibia_sole": 78.0,                           # angle tibia - semelle du H50 (°)
    "seat_height": 365.0,                         # hauteur d'assise du H50 (résultat possible d'une recherche de position)
    "wheel_angles": {"bas": 27.0, "nominal": 29.0, "haut": 31.0},
    "instantiated": False,
}

FORWARD = ("F05", "H05")
REARWARD = ("H95",)


def defaults():
    """Copie profonde des valeurs génériques."""
    return {k: (dict(v) if isinstance(v, dict) else v) for k, v in GENERIC.items()}


def snap(distance, step):
    """Distance ramenée au cran le plus proche (``step`` mm) ; ``step`` nul ou absent : distance inchangée."""
    if not step:
        return float(distance)
    return step * round(float(distance) / step)


def signed_travel(project, profile):
    """Décalage algébrique le long de la glissière (mm, positif vers l'arrière) du point H du ``profile`` par rapport au Hx du H50, au cran près :
    0 pour le H50, négatif (vers l'avant) pour le F05 et le H05, positif (vers l'arrière) pour le H95 ; ValueError pour un profil sans course."""
    if profile == "H50":
        return 0.0
    if profile not in project["travel"]:
        raise ValueError("pas de course de glissière donnée pour %s" % profile)
    magnitude = snap(abs(project["travel"][profile]), project.get("slide_step"))
    return -magnitude if profile in FORWARD else magnitude


def slide_point(hx, project, profile):
    """Point H (X, Z) du ``profile`` sur la droite de glissière nominale qui passe par ``hx`` = (X, Z) (point Hx du H50)."""
    s = signed_travel(project, profile)
    a = math.radians(project["slide_angle"])
    return (hx[0] + s * math.cos(a), hx[1] - s * math.sin(a))


def riser_h50(project, which, dims=None):
    """Point H (X, Z) du H50 pour le déplacement ``which`` ("haut" ou "bas") : sur la droite parallèle à la glissière qui passe par Hx + (dX, dZ) du projet, là où le point pédale
    est sur l'arc de la pédale. Le talon est au sol (Z = Z_Hx - hauteur d'assise) à la distance horizontale de la courbe de confort ; la semelle fait ``tibia_sole`` avec le tibia ;
    le point pédale est à ``heel_pedal_distance`` du talon sur la semelle. ValueError si Hx manque ou si aucune position ne convient (+-100 mm autour du point de passage).
    Retrouve les points H Haut et Bas du modèle CATIA à 0,13 et 0,53 mm."""
    from ergonomy_core import position as PS
    from ergonomy_core import skeleton as K
    hx = project.get("hx")
    if hx is None:
        raise ValueError("le point Hx du projet n'est pas renseigné")
    dims = dims or K.dimensions_for("H50", "pedalier_v2_0")
    offset = project["riser_up"] if which == "haut" else project["riser_down"]
    through = (hx[0] + offset[0], hx[2] + offset[1])
    tan = math.tan(math.radians(project["slide_angle"]))
    floor = hx[2] - project["seat_height"]
    arc_dx, arc_dz, radius = project["pedal_arc"]
    centre = (hx[0] - arc_dx, hx[2] + arc_dz)
    curve = PS.load_comfort_curve()

    def comfort_dx(height):
        for (x0, z0), (x1, z1) in zip(curve, curve[1:]):
            if (z0 - height) * (z1 - height) <= 0 and z0 != z1:
                return x0 + (x1 - x0) * (height - z0) / (z1 - z0)
        raise ValueError("hauteur d'assise hors de la courbe de confort")

    def residual(x):
        h = (x, through[1] - (x - through[0]) * tan)
        heel = (h[0] - comfort_dx(h[1] - floor), floor)
        sol = K.solve(dims, (h[0] - heel[0], heel[1] - h[1]), (300.0, 300.0), 25.0, project["tibia_sole"])
        th = math.radians(sol["angle_semelle_horizontale"])
        contact = (heel[0] - project["heel_pedal_distance"] * math.cos(th), heel[1] + project["heel_pedal_distance"] * math.sin(th))
        return math.dist(contact, centre) - radius
    previous = None
    for i in range(401):
        x = through[0] - 100.0 + 0.5 * i
        try:
            value = residual(x)
        except ValueError:
            previous = None
            continue
        if previous is not None and previous[1] * value <= 0:
            lo, hi, flo = previous[0], x, previous[1]
            for _ in range(80):
                mid = 0.5 * (lo + hi)
                fm = residual(mid)
                if flo * fm <= 0:
                    hi = mid
                else:
                    lo, flo = mid, fm
            x0 = 0.5 * (lo + hi)
            return (x0, through[1] - (x0 - through[0]) * tan)
        previous = (x, value)
    raise ValueError("aucune position de rehausse %s ne place le point pédale sur l'arc de la pédale" % which)


def seat_points(project, rule=True):
    """Points H de chaque profil et de chaque position du siège : ``{profil: {"nominal": (X, Z), "haut": (X, Z), "bas": (X, Z)}}``. Les déplacements haut et bas
    s'ajoutent à la position sur la glissière. ValueError si le point Hx du projet n'est pas donné."""
    hx = project.get("hx")
    if hx is None:
        raise ValueError("le point Hx du projet n'est pas renseigné")
    out = {}
    for profile in ("H50", "H95", "F05", "H05"):
        base = slide_point((hx[0], hx[2]), project, profile)
        out[profile] = {"nominal": base, "haut": (base[0] + project["riser_up"][0], base[1] + project["riser_up"][1]),
                        "bas": (base[0] + project["riser_down"][0], base[1] + project["riser_down"][1])}
        if rule and profile == "H50":                      # règle de rehausse validée pour le H50 ; les autres percentiles gardent le simple décalage
            try:
                out[profile]["haut"], out[profile]["bas"] = riser_h50(project, "haut"), riser_h50(project, "bas")
            except ValueError:
                pass
    return out
