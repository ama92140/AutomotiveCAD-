# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — paramètres d'un projet de poste de conduite (architecture PDC)

Les objets génériques CATIA donnent des valeurs d'exemple (Hx, hauteur d'assise, angle de glissière, courses, angle de volant…) : elles ne valent que comme valeurs par défaut,
chaque projet doit les instancier. Ce module décrit l'ensemble des paramètres d'un projet et la loi de déplacement du siège :

- le siège coulisse sur une glissière inclinée (``slide_angle``, par exemple 3°, 4°, 5°, 6°), par crans de ``slide_step`` mm (10 mm) ;
- la droite de glissière nominale passe par le point Hx du H50 ; on décale de ``travel[profil]`` mm le long de cette droite, vers l'avant pour le F05 (et le H05), vers l'arrière
  pour le H95 ; le décalage est ramené au cran le plus proche ;
- deux autres déplacements, haut et bas (rehausse), décalent ensuite le point H de ``riser_up`` et ``riser_down`` (dX, dZ).

Repère du véhicule : X vers l'arrière, Z vers le haut, mm. Aucun import FreeCAD.
"""

import math

#: valeurs par défaut = valeurs génériques des objets CATIA (zone volant OG411 et pédalier OG064) : à instancier pour chaque projet
GENERIC = {
    "hx": None,                                   # (X, Y, Z) du point Hx du H50 : à donner (1300 ; -350 ; 500 dans l'objet volant, 1207 ; -350 ; 400 dans le pédalier)
    "slide_angle": 4.0,                           # inclinaison de la glissière (° ; le siège descend en reculant)
    "slide_step": 10.0,                           # crantage de la glissière (mm)
    "travel": {"F05": 110.0, "H05": 55.0, "H95": 100.0},     # décalage depuis le Hx du H50 (mm) : vers l'avant pour F05 et H05, vers l'arrière pour H95
    "riser_up": (-35.0, 35.0),                    # déplacement « haut » (dX, dZ)
    "riser_down": (35.0, -35.0),                  # déplacement « bas » (dX, dZ)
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


def seat_points(project):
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
    return out
