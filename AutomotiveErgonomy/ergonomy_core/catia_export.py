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
VERSION = 2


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
    detailed = sum(1 for _d, sk in sketches(data) if sketch_frame(sk) is not None)
    if detailed or data.get("assembly") or data.get("step_files"):
        lines.append("Reconstruction : %d esquisse(s) placée(s) dans l'espace, %d élément(s) 3D résolu(s), %d instance(s) d'assemblage, %d fichier(s) STEP." % (
            detailed, len(resolved_elements(data)), len(assembly(data)), len(step_files(data))))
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


# ---------------------------------------------------------------------------------------------------------------------
# Géométrie pour reconstruire les objets (macro v3) : esquisses placées dans l'espace, éléments 3D résolus, assemblage, STEP
# ---------------------------------------------------------------------------------------------------------------------

def sketch_frame(sketch):
    """(origine, direction horizontale, direction verticale) de l'esquisse dans le repère de la pièce, ou None si CATIA n'a pas donné
    ``absolute_axis`` ; la normale est le produit vectoriel des deux directions."""
    a = sketch.get("absolute_axis")
    if not a or len(a) < 9 or any(v is None for v in a[:9]):
        return None
    return tuple(a[0:3]), tuple(a[3:6]), tuple(a[6:9])


def _unit_or_default(weight):
    return 1.0 if weight is None or weight <= 0 else float(weight)


def sketch_curves(sketch, construction=False):
    """Courbes d'une esquisse en coordonnées de l'esquisse, sous une forme neutre :
    ``("line", p0, p1)``, ``("circle", centre, rayon)``, ``("arc", centre, rayon, angle début, angle fin, début, fin)`` (radians, sens trigonométrique),
    ``("ellipse", centre, grand rayon, petit rayon, angle, début, fin)`` et ``("nurbs", poles, poids, degré, nœuds, début, fin)`` et ``("polyline", points)`` (courbe échantillonnée tous les 3 mm : GetPointAtParam) ;
    les courbes en mode construction sont ignorées sauf ``construction=True``. Une courbe NURBS dont CATIA n'a pas donné les pôles est ignorée
    et listée par ``missing_curves``."""
    out = []
    for g in sketch.get("geometries", []):
        if g.get("construction") and not construction:
            continue
        kind = g.get("type")
        if kind == "Line2D" and g.get("start") and g.get("end"):
            out.append(("line", tuple(g["start"]), tuple(g["end"])))
        elif kind == "Circle2D" and g.get("center") and g.get("radius"):
            a0, a1 = g.get("start_angle"), g.get("end_angle")
            if a0 is None or a1 is None or abs(float(a1) - float(a0)) < 1e-9 or abs(abs(float(a1) - float(a0)) - 2 * 3.141592653589793) < 1e-9:
                out.append(("circle", tuple(g["center"]), float(g["radius"])))
            else:
                out.append(("arc", tuple(g["center"]), float(g["radius"]), float(a0), float(a1), g.get("start"), g.get("end")))
        elif kind == "Ellipse2D" and g.get("center") and g.get("major_radius") and g.get("minor_radius"):
            out.append(("ellipse", tuple(g["center"]), float(g["major_radius"]), float(g["minor_radius"]), float(g.get("angle") or 0.0),
                        g.get("start_angle"), g.get("end_angle")))
        elif not g.get("nurbs") and (g.get("samples") or {}).get("points") and len(g["samples"]["points"]) >= 2:
            points = []
            for p in g["samples"]["points"]:
                if not points or abs(p[0] - points[-1][0]) > 1e-6 or abs(p[1] - points[-1][1]) > 1e-6:
                    points.append(tuple(p))
            out.append(("polyline", points))
        elif g.get("nurbs") and g["nurbs"].get("poles"):
            n = g["nurbs"]
            poles = [(p[0], p[1]) for p in n["poles"]]
            weights = [_unit_or_default(p[2] if len(p) > 2 else None) for p in n["poles"]]
            if n.get("weights") and len(n["weights"]) == len(poles):
                weights = [_unit_or_default(w) for w in n["weights"]]
            degree = int(n["degree"]) if n.get("degree") else min(3, len(poles) - 1)
            out.append(("nurbs", poles, weights, max(1, min(degree, len(poles) - 1)), n.get("knots"), g.get("start"), g.get("end")))
    return out


def missing_curves(sketch):
    """Noms des courbes d'esquisse que CATIA n'a pas pu détailler (courbes sans pôles, ellipses incomplètes) : à récupérer par le STEP."""
    names = []
    for g in sketch.get("geometries", []):
        if g.get("construction") or g.get("type") in ("Point2D", "Axis2D", "Line2D"):
            continue
        if g.get("type") == "Circle2D":
            if not (g.get("center") and g.get("radius")):
                names.append(g.get("name", "?"))
        elif g.get("type") == "Ellipse2D":
            if not (g.get("center") and g.get("major_radius") and g.get("minor_radius")):
                names.append(g.get("name", "?"))
        elif not ((g.get("nurbs") and g["nurbs"].get("poles")) or (g.get("samples") or {}).get("points")):
            names.append(g.get("name", "?"))
    return names


def resolved_elements(data):
    """[(nom du document, nœud)] des éléments de fil et de surface dont CATIA a donné la géométrie résolue (``resolved``)."""
    return [(doc, n) for doc, n in construction_nodes(data) if n.get("resolved")]


def assembly(data):
    """Instances d'un CATProduct : {name, part_number, parent, depth, document, position} ; ``position`` = 12 valeurs (axes x, y, z puis origine)."""
    return list(data.get("assembly", []))


def probes(data):
    """Sondes de la macro : pour les courbes dont CATIA n'a pas donné les pôles (ou le centre), les noms de propriétés et de méthodes qui ont répondu."""
    return list(data.get("probes", []))


def step_files(data):
    """Fichiers STEP écrits par la macro : [{scope, name, file}] (scope « document » = le document entier)."""
    return list(data.get("step_files", []))
