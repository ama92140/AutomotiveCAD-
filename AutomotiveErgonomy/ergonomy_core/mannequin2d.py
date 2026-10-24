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

PARAMETERS = (
    Param("type_de_mannequin", "Type de mannequin", TYPES, "H50",
          "Mannequin 2D à construire : H = homme, F = femme, 05 / 50 / 95 = percentile de la population, SAE = gabarit SAE. "
          "Les plus utilisés sont F05, H05, H50 et H95.",
          value_help=(("H50", "homme, percentile 50"), ("H95", "homme, percentile 95"), ("H05", "homme, percentile 5"),
                      ("F05", "femme, percentile 5"), ("SAE", "gabarit SAE"))),
    Param("Cinematique", "Cinématique", KINEMATICS, "Libre_Talon_cheville",
          "Quels points du mannequin sont imposés et lesquels restent libres (point H, talon, pédale, cheville, semelle). "
          "Le sens précis de chaque valeur est à fournir."),
    Param("Controle_des_mains", "Contrôle des mains", ("automatique", "utilisateur"), "automatique",
          "automatique : les mains suivent le volant ; utilisateur : leur position est pilotée à la main."),
    Param("Extrusion", "Extrusion", ("faux", "vrai"), "vrai",
          "vrai : le contour 2D du mannequin est extrudé en volume ; faux : il reste en 2D."),
)

BY_NAME = {p.name: p for p in PARAMETERS}

#: paramètres vus dans l'arbre du modèle CATIA, dont les valeurs, unités ou formules sont à fournir
PENDING = (
    {"name": "Numero_piece", "seen_value": "noname", "kind": "texte", "note": "numéro de la pièce"},
    {"name": "placement_origine", "seen_value": "6000mm", "kind": "longueur", "note": "position de l'origine du mannequin"},
    {"name": "DV_Oeil_Tete", "seen_value": "114mm", "kind": "longueur", "note": "distance verticale de l'œil au sommet de la tête (selon le percentile)"},
    {"name": "DH_Oeil_Tete", "seen_value": "95mm", "kind": "longueur", "note": "distance horizontale de l'œil à la tête (selon le percentile)"},
    {"name": "param_indicateur", "seen_value": "100mm", "kind": "longueur", "note": "formule : distance(entre Plan_du_mannequin et Reference\\plan_zx)"},
    {"name": "Angle_horizontale_semelle", "seen_value": "40.4deg", "kind": "angle",
     "note": "formule : 180deg - angle(axe X, Ligne_semelle du pilotage par pédale/talon)"},
    {"name": "Parametres_de_controle", "kind": "dossier", "note": "paramètres de contrôle (contenu à fournir)"},
    {"name": "Dimensions_mannequin", "kind": "dossier", "note": "dimensions du mannequin par percentile (à fournir)"},
    {"name": "Activite_des_contraintes", "kind": "dossier", "note": "activation des contraintes (à fournir)"},
    {"name": "Relations_de_confort", "kind": "relations", "note": "relations de confort (à fournir)"},
    {"name": "Controle_de_la_geometrie", "kind": "relations", "note": "contrôle de la géométrie (à fournir)"},
    {"name": "controle_des_parametres_de_sortie_variables", "kind": "relations", "note": "contrôle des paramètres de sortie variables (à fournir)"},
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
