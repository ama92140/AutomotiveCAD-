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
    for _doc, p in all_parameters(data):          # CATIA préfixe parfois le nom par un chemin : on compare le dernier élément
        if str(p.get("name", "")).replace("/", "\\").split("\\")[-1].lower() == wanted:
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
        value = text if text not in (None, "") else p.get("value")
        found[spec.name] = {"true": "vrai", "false": "faux"}.get(str(value).lower(), value)       # les booléens CATIA sont « true » / « false »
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
    nodes = construction_nodes(data)
    if nodes:
        commands = creation_commands(data)
        lines.append("Constructions : %d élément(s) dans l'arbre, %d esquisse(s) ; commandes de création : %s." % (
            len(nodes), len(sketches(data)), ", ".join("%s %d" % kv for kv in list(commands.items())[:8])))
    lines.append("Éléments que CATIA n'a pas donnés : %d." % len(data.get("errors", [])))
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------------------------------
# Arbre de construction : ensembles, corps, esquisses et éléments, avec leur commande de création
# ---------------------------------------------------------------------------------------------------------------------

def construction_nodes(data):
    """[(nom du document, nœud)] : chaque nœud a ``kind`` (HybridBody, Body, HybridShape, Shape, Sketch), ``type`` (nom de l'interface
    d'automatisation CATIA = la commande qui a créé l'élément, par exemple HybridShapeLinePtPt ou Pad), ``path``, ``parent`` (chemin du conteneur),
    ``index`` (rang dans le conteneur, donc ordre de création), ``inputs`` (objets dont il est issu, quand CATIA les donne) et ``parameters``."""
    return [(part.get("document", {}).get("name", ""), n) for part in data["parts"] for n in part.get("constructions", {}).get("nodes", [])]


def sketches(data):
    return [(part.get("document", {}).get("name", ""), s) for part in data["parts"] for s in part.get("constructions", {}).get("sketches", [])]


def construction_tree(data):
    """Arbre imbriqué des constructions d'une pièce : liste de racines {nœud..., 'children': [...]}, enfants dans l'ordre de l'arbre CATIA."""
    roots = []
    for part in data["parts"]:
        nodes = part.get("constructions", {}).get("nodes", [])
        by_path = {n["path"]: dict(n, children=[]) for n in nodes}
        for n in nodes:
            parent = by_path.get(n.get("parent", ""))
            (parent["children"] if parent is not None else roots).append(by_path[n["path"]])
    return roots


def creation_commands(data):
    """{type d'élément : nombre} : les commandes de création utilisées par le modèle, les plus fréquentes d'abord."""
    counts = {}
    for _doc, n in construction_nodes(data):
        if n.get("kind") in ("HybridShape", "Shape", "Sketch"):
            counts[n["type"]] = counts.get(n["type"], 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def children_of(data, path):
    """Éléments directement contenus dans le conteneur ``path`` (dans l'ordre de l'arbre)."""
    return [n for _doc, n in construction_nodes(data) if n.get("parent") == path]


def tree_text(data, max_lines=200):
    """Arbre de construction en texte indenté : « nom [commande de création] »."""
    lines = []

    def walk(node, depth):
        if len(lines) >= max_lines:
            return
        label = node["name"] + ("" if node["kind"] in ("HybridBody", "Body") else " [%s]" % node["type"])
        lines.append("  " * depth + label)
        for child in node["children"]:
            walk(child, depth + 1)

    for root in construction_tree(data):
        walk(root, 0)
    if len(lines) >= max_lines:
        lines.append("…")
    return "\n".join(lines)
