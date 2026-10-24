# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — paramètres du modèle de mannequin 2D (F05, H05, H50, H95, SAE)

Le modèle de mannequin 2D se pilote par des paramètres, comme dans le modèle CATIA « positionnement ergonomique » dont l'arbre montre
« type_de_mannequin », « Cinematique », « Controle_des_mains » et « Extrusion ». Ce module décrit ces paramètres une seule fois :

  * le panneau de l'interface en tire ses listes de choix ;
  * l'agent IA lit le même contenu dans ``data/mannequin2d/parameter_schema.json`` (descriptif : types, valeurs permises, défauts, sens)
    et lit ou écrit les valeurs courantes dans un fichier de paramètres (``parameters.json``) validé par ``validate``.

Les autres paramètres visibles dans l'arbre CATIA (placement, distances de l'œil à la tête, angle de la semelle, relations de confort…) sont
listés dans ``PENDING`` : leurs valeurs et leurs formules sont à fournir, ils ne sont donc ni lus ni calculés pour l'instant.
Aucun import FreeCAD : testable partout.
"""

import json
import os
from dataclasses import dataclass

FORMAT = "automotive-ergonomy/mannequin2d-parameters"
SCHEMA_FORMAT = "automotive-ergonomy/mannequin2d-schema"
VERSION = 1
MODEL = "mannequin_2d"


@dataclass(frozen=True)
class Param:
    name: str                  # nom exact du paramètre du modèle CATIA (clé du JSON)
    label: str                 # libellé du panneau (français)
    values: tuple              # valeurs permises, dans l'ordre de la liste CATIA
    default: str
    description: str
    group: str = "Parametres"  # dossier de l'arbre du modèle
    role: str = "entree"       # entree : choisie par l'utilisateur ou l'agent
    value_help: tuple = ()     # ((valeur, sens), ...) quand le sens est connu


TYPES = ("H50", "H95", "H05", "F05", "SAE")
KINEMATICS = ("Point_HX_fixe", "Point_Talon_fixe", "Xpedale_Ztalon_fixes", "Libre_Talon_cheville", "Libre_Talon_semelle",
              "Libre_Pedale_cheville", "Libre_Pedale_semelle", "Libre_Direction_pedale")

#: contraintes de pilotage du modèle CATIA (paramètres booléens « activite_* » du dossier Activite_des_contraintes) et leur sens
ACTIVITY_LABELS = {
    "X_HX": "abscisse du point H", "Z_HX": "hauteur du point H", "X_talon": "abscisse du point talon", "Z_talon": "hauteur du point talon",
    "X_pedale": "abscisse du point pédale", "Z_pedale": "hauteur du point pédale", "angle_semelle_tibia": "angle semelle - tibia",
    "angle_semelle_horizontale": "angle de la semelle avec l'horizontale", "hauteur_assise": "hauteur d'assise (H par rapport au talon)",
    "distance_talon_pedale": "distance talon - pédale", "profondeur_assise": "profondeur d'assise (distance horizontale H - talon)",
}
#: contraintes qui PILOTENT la géométrie selon la cinématique (les autres sont mesurées et renvoyées dans les paramètres de sortie) ;
#: lues dans la règle « Regle_cinematique » du modèle CATIA ERGOMAN2D POSITIONNEMENT V1.8
KINEMATICS_ACTIVE = {
    "Point_HX_fixe": ("X_HX", "Z_HX", "angle_semelle_tibia", "distance_talon_pedale", "hauteur_assise", "profondeur_assise"),
    "Point_Talon_fixe": ("X_talon", "Z_talon", "angle_semelle_tibia", "distance_talon_pedale", "hauteur_assise", "profondeur_assise"),
    "Xpedale_Ztalon_fixes": ("X_pedale", "Z_talon", "angle_semelle_tibia", "distance_talon_pedale", "hauteur_assise", "profondeur_assise"),
    "Libre_Talon_cheville": ("X_HX", "X_talon", "Z_HX", "Z_talon", "angle_semelle_tibia", "distance_talon_pedale"),
    "Libre_Talon_semelle": ("X_HX", "X_talon", "Z_HX", "Z_talon", "angle_semelle_horizontale", "distance_talon_pedale"),
    "Libre_Pedale_cheville": ("X_HX", "X_pedale", "Z_HX", "Z_pedale", "angle_semelle_tibia", "distance_talon_pedale"),
    "Libre_Pedale_semelle": ("X_HX", "X_pedale", "Z_HX", "Z_pedale", "angle_semelle_horizontale", "distance_talon_pedale"),
    "Libre_Direction_pedale": ("X_HX", "X_talon", "Z_HX", "Z_talon", "angle_semelle_horizontale", "distance_talon_pedale"),
}


def active_constraints(kinematics):
    """{contrainte: pilote (True) ou mesurée (False)} pour une cinématique ; KeyError si la valeur est inconnue."""
    driving = KINEMATICS_ACTIVE[kinematics]
    return {name: name in driving for name in ACTIVITY_LABELS}


def _kinematics_help():
    return tuple((mode, "pilotent la géométrie : " + ", ".join(ACTIVITY_LABELS[a] for a in driving) + " ; les autres contraintes sont mesurées et renvoyées en sortie")
                 for mode, driving in KINEMATICS_ACTIVE.items())


PARAMETERS = (
    Param("type_de_mannequin", "Type de mannequin", TYPES, "H50",
          "Mannequin 2D à construire : H = homme, F = femme, 05 / 50 / 95 = percentile de la population, SAE = gabarit SAE. "
          "Les plus utilisés sont F05, H05, H50 et H95.",
          value_help=(("H50", "homme, percentile 50"), ("H95", "homme, percentile 95"), ("H05", "homme, percentile 5"),
                      ("F05", "femme, percentile 5"), ("SAE", "gabarit SAE"))),
    Param("Cinematique", "Cinématique", KINEMATICS, "Libre_Talon_cheville",
          "Quelles contraintes pilotent la géométrie du mannequin (point H, talon, pédale, angles de la semelle, assise) ; les autres sont mesurées. "
          "Le détail de chaque valeur est dans value_help_fr (tiré de la règle Regle_cinematique du modèle CATIA).",
          value_help=_kinematics_help()),
    Param("Controle_des_mains", "Contrôle des mains", ("automatique", "utilisateur"), "automatique",
          "automatique : les mains suivent le volant ; utilisateur : leur position est pilotée à la main."),
    Param("Extrusion", "Extrusion", ("faux", "vrai"), "vrai",
          "vrai : le contour 2D du mannequin est extrudé en volume ; faux : il reste en 2D."),
)

BY_NAME = {p.name: p for p in PARAMETERS}

#: paramètres vus dans l'arbre du modèle CATIA, dont les valeurs, unités ou formules sont à fournir
PENDING = (
    {"name": "Dimensions_mannequin", "kind": "table de conception", "note": "dimensions de chaque percentile (H05, H50, H95, F05, SAE) : l'export CATIA ne contient que "
     "les valeurs du percentile courant (H95 pour le fichier exporté) ; le contenu de la table de conception est à fournir"},
    {"name": "constructions", "kind": "géométrie", "note": "contours et squelette du mannequin par percentile : à lire avec l'export des constructions de la macro CATIA"},
    {"name": "Courbe_confort", "kind": "géométrie", "note": "courbe de confort (distance HX - talon) citée par la formule Formule.159 : à fournir"},
    {"name": "Sorties", "kind": "géométrie", "note": "points 3D de sortie (PT_HX, PT_TALON, PT_PEDAL, PT_OEIL, PT_TETE) : à construire avec la géométrie"},
)


def defaults():
    return {p.name: p.default for p in PARAMETERS}


def validate(values):
    """(valeurs complétées par les défauts, liste d'erreurs en français). Les clés inconnues sont signalées, jamais ignorées en silence."""
    errors = []
    out = defaults()
    if not isinstance(values, dict):
        return out, ["les paramètres doivent former un objet JSON {nom: valeur}"]
    for name, value in values.items():
        spec = BY_NAME.get(name)
        if spec is None:
            errors.append("paramètre inconnu : %r (connus : %s)" % (name, ", ".join(BY_NAME)))
            continue
        if isinstance(value, bool):                                   # vrai / faux écrits comme booléens
            value = "vrai" if value else "faux"
        if value not in spec.values:
            errors.append("%s : valeur %r non permise (permises : %s)" % (name, value, ", ".join(spec.values)))
            continue
        out[name] = value
    return out, errors


def schema():
    """Descriptif lisible par l'agent : chaque paramètre avec son type, ses valeurs permises, son défaut et son sens."""
    return {
        "format": SCHEMA_FORMAT, "version": VERSION, "model": MODEL,
        "description": "Paramètres de pilotage du mannequin 2D F05 / H05 / H50 / H95 (modèle CATIA de positionnement ergonomique). "
                       "Les valeurs courantes se lisent et s'écrivent dans parameters.json ; toute valeur hors liste est refusée.",
        "usage": {"read": "lire parameters.json", "write": "écrire parameters.json (clés = noms ci-dessous) puis demander l'application dans FreeCAD",
                  "file_format": FORMAT},
        "parameters": [{"name": p.name, "label_fr": p.label, "type": "enumeration", "values": list(p.values), "default": p.default,
                        "group": p.group, "role": p.role, "description_fr": p.description,
                        "value_help_fr": {v: h for v, h in p.value_help}} for p in PARAMETERS],
        "kinematics": {mode: {"driving_constraints": list(driving), "measured_constraints": [a for a in ACTIVITY_LABELS if a not in driving]}
                       for mode, driving in KINEMATICS_ACTIVE.items()},
        "constraint_labels_fr": ACTIVITY_LABELS,
        "catia_parameters_reference": "catia_parameters_reference.json",
        "pending_parameters": [dict(item, status="à fournir") for item in PENDING],
    }


def parameters_document(values, source="interface"):
    """Contenu du fichier de paramètres (valeurs validées) ; ``source`` : qui l'a écrit (interface ou agent)."""
    cleaned, errors = validate(values)
    if errors:
        raise ValueError("; ".join(errors))
    return {"format": FORMAT, "version": VERSION, "model": MODEL, "source": source, "parameters": cleaned}


def write_json(path, document):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def read_parameters(path):
    """(valeurs, erreurs) d'un fichier de paramètres ; une erreur de format est rendue comme les autres, sans lever."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        return defaults(), ["lecture impossible de %s : %s" % (path, exc)]
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return defaults(), ["%s n'est pas un fichier de paramètres du mannequin 2D (format %r attendu)" % (path, FORMAT)]
    if data.get("version", VERSION) > VERSION:
        return defaults(), ["version %s du fichier plus récente que celle prise en charge (%d)" % (data.get("version"), VERSION)]
    return validate(data.get("parameters", {}))
