# -*- coding: utf-8 -*-
"""Calcul du point talon conducteur.

AUDIT DES DONNÉES (étape 8) : le dossier ergo_data NE CONTIENT AUCUNE
donnée de point talon (aucun fichier heel/talon/AA27, aucune longueur de
tibia, aucune relation cheville-talon). obj_vehicle.py expose AA10/AA20/
AA22 (cotes d'accessibilité) mais PAS AA27 ni de coordonnée talon.

Conséquence assumée : le point talon reste HEURISTIQUE, clairement marqué.
La méthode ci-dessous est une relation géométrique documentée au point H,
PAS une valeur calibrée SAE. Dès qu'une donnée talon fiable sera ajoutée
(fichier ergo_data ou propriété véhicule), brancher une méthode calibrée
en tête de _METHODS sans changer la signature.

Fonction pure, déterministe, sans FreeCADGui.
"""

from __future__ import annotations

#: décalage heuristique talon ← point H (mm), dans le repère ISO 4130
#: (X+ avant, Z+ haut). Le talon est devant et sous le point H.
#: SOURCE : heuristique MVP (étape 6), NON calibrée. Voir docstring.
_HEEL_DX_FORWARD = 350.0
_HEEL_DZ_DOWN = -420.0
_HEEL_DY = 0.0  # même plan latéral que le point H conducteur

MISSING_DATA = (
    "aucun fichier talon/AA27 dans ergo_data",
    "aucune longueur de tibia dans les données ou propriétés",
    "aucune relation cheville-talon documentée localement",
)


def compute_driver_heel_point(hpoint_xyz, vehicle=None, context=None) -> dict:
    """Calcule le point talon depuis le point H.

    Priorité (ADR-ergonomics-source-of-truth) :
    1. valeur talon explicite dans les données/propriétés — ABSENTE ici ;
    2. relation géométrique calibrée — INDISPONIBLE (pas de données) ;
    3. valeur utilisateur — gérée en amont (params de la commande) ;
    4. fallback heuristique MARQUÉ — utilisé ici.

    Retourne {point, method, source_files, is_heuristic, warnings,
    missing_data}. Déterministe : mêmes entrées → même sortie.
    """
    if hpoint_xyz is None:
        from automotive_core import errors

        raise errors.UserInputError(
            "compute_driver_heel_point : point H requis (fournir un HPoint)"
        )
    hx, hy, hz = (float(c) for c in hpoint_xyz)
    point = [hx + _HEEL_DX_FORWARD, hy + _HEEL_DY, hz + _HEEL_DZ_DOWN]
    return {
        "point": [round(c, 3) for c in point],
        "method": "HEURISTIC_HPOINT_OFFSET_MVP",
        "source_files": [],
        "is_heuristic": True,
        "warnings": [
            "point talon NON calibré : relation heuristique au point H "
            "(dx=+%g, dz=%g mm)" % (_HEEL_DX_FORWARD, _HEEL_DZ_DOWN),
        ],
        "missing_data": list(MISSING_DATA),
    }
