# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — lecture du fichier JSON écrit par la macro CATIA ``tools/catia/ExportKnowledge.CATScript``

Le fichier contient, pour chaque CATPart, l'arbre des paramètres et les relations (formules, règles, vérifications…) tels que
l'automatisation CATIA les donne, plus la liste de ce qu'elle a refusé de donner (``errors``). Ce module le lit, le valide et en tire les
valeurs des paramètres du mannequin 2D. Aucun import FreeCAD.
"""

import json

from ergonomy_core import mannequin2d as M

FORMAT = "catia-knowledge-export"
VERSION = 1


def load(path):
    """Contenu du fichier d'export (UTF-8, avec ou sans BOM) ; ValueError avec un message français s'il n'est pas valable."""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise ValueError("lecture impossible de %s : %s" % (path, exc)) from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError("%s n'est pas un export de la macro CATIA (format %r attendu)" % (path, FORMAT))
    if int(data.get("version", VERSION)) > VERSION:
        raise ValueError("version %s de l'export plus récente que celle prise en charge (%d)" % (data.get("version"), VERSION))
    if not isinstance(data.get("parts"), list):
        raise ValueError("l'export ne contient pas de liste « parts »")
    return data


def all_parameters(data):
    """[(nom du document, paramètre)] pour tous les CATPart de l'export."""
    return [(part.get("document", {}).get("name", ""), p) for part in data["parts"] for p in part.get("parameters", [])]


def all_relations(data):
    return [(part.get("document", {}).get("name", ""), r) for part in data["parts"] for r in part.get("relations", [])]


def find_parameter(data, name):
    """Premier paramètre de ce nom (sans tenir compte de la casse), ou None."""
    wanted = name.lower()
    for _doc, p in all_parameters(data):
        if str(p.get("name", "")).lower() == wanted:
            return p
    return None


def mannequin2d_values(data):
    """(valeurs trouvées, noms des paramètres du mannequin 2D absents de l'export, erreurs de validation).

    Les valeurs viennent de ``value_text`` (texte de la liste CATIA), ou de ``value`` à défaut."""
    found, missing = {}, []
    for spec in M.PARAMETERS:
        p = find_parameter(data, spec.name)
        if p is None:
            missing.append(spec.name)
            continue
        text = p.get("value_text")
        found[spec.name] = text if text not in (None, "") else p.get("value")
    _cleaned, errors = M.validate(found)
    return found, missing, errors


def summary(data):
    """Texte français : documents, nombre de paramètres et de relations par type, éléments illisibles."""
    parts = data["parts"]
    kinds = {}
    for _doc, r in all_relations(data):
        kinds[r.get("type", "?")] = kinds.get(r.get("type", "?"), 0) + 1
    lines = ["Export CATIA %s : %d pièce(s), %d paramètre(s), %d relation(s)." % (
        data.get("catia_release") or "?", len(parts), len(all_parameters(data)), len(all_relations(data)))]
    if kinds:
        lines.append("Relations par type : " + ", ".join("%s %d" % kv for kv in sorted(kinds.items())))
    lines.append("Éléments que CATIA n'a pas donnés : %d." % len(data.get("errors", [])))
    return "\n".join(lines)
