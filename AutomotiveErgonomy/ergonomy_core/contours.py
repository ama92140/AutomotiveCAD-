# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — contours des segments du mannequin 2D (fichiers STEP du modèle CATIA)

Chaque STEP contient le contour d'un segment (courbes B-spline dans le plan XZ) dans son repère local, plus des repères auxiliaires : trois axes de 50 mm,
des petits cercles de 5 mm marquant les points nommés (PT_COU, PT_EPAULE…). Ce module lit le contour, retrouve les points nommés et calcule la
transformation plane qui amène le repère local sur le segment correspondant du squelette (ergonomy_core.skeleton).
"""

import math
import os
import re

#: (fichier, point d'origine local, direction locale de référence (x, z), segment du squelette (origine, extrémité), symétrie)
#: La direction locale est celle qui doit s'aligner sur le segment du squelette ; ``flip`` retourne le contour de l'autre côté de cette direction.
SEGMENT_SPECS = {
    "tete": {"file": "Tete_H50.stp", "origin": "PT_CENTRE_TETE", "direction": "PT_OEIL", "skeleton": ("centre_tete", "oeil"), "flip": False},
    "buste": {"file": "Buste_H50.stp", "origin": None, "direction": "PT_COU", "skeleton": ("H", "cou"), "flip": False},
    "bras": {"file": "Bras_H50.stp", "origin": "PT_EPAULE", "direction": "PT_COUDE", "skeleton": ("epaule", "coude"), "flip": False},
    # avant-bras et main forment un seul contour (origine au coude, x vers la main) ; voir data/mannequin2d/contours/README.md
    "avant_bras": {"file": "AvantBras_H50.stp", "origin": None, "direction": (1.0, 0.0), "skeleton": ("coude", "main"), "flip": False},
    # dans ce STEP l'origine (0, 0) est le genou et le point nommé PT_GENOU (415, 0) est en réalité la hanche : le fémur est dessiné du genou vers le point H
    "cuisse": {"file": "Cuisse_H50.stp", "origin": None, "direction": "PT_GENOU", "skeleton": ("genou", "H"), "flip": True},
    "tibia": {"file": "Tibia_H50.stp", "origin": "PT_GENOU", "direction": "PT_CHEVILLE", "skeleton": ("genou", "cheville"), "flip": True},
    # Pied : la courbe est celle de l'esquisse CATIA dont l'origine est le point talon, mais le STEP a son origine ailleurs (hauteur de cheville). Le talon est le
    # sommet d'abscisse minimale du contour (coin entre la semelle du talon et l'arrière du pied) ; la semelle va de ce sommet à l'orteil le plus éloigné
    # (283 mm pour une longueur de pied de 282). Le contour est dessiné avec x vers la jambe et z vers les orteils, d'où le retournement.
    "pied": {"file": "Pied_H50.stp", "origin": "foot_heel", "direction": "foot_toe", "skeleton": ("talon", "bout_pied"), "flip": True},
}

_NUMBER = r"([-+0-9.Ee]+)"


def named_points(path):
    """{nom: (x, z)} des points PT_* du STEP (dans le repère local de la pièce)."""
    with open(path, encoding="latin-1") as handle:
        text = handle.read()
    out = {}
    for match in re.finditer(r"CARTESIAN_POINT\('(PT_[A-Za-z_0-9]+)',\(%s,%s,%s\)" % (_NUMBER, _NUMBER, _NUMBER), text):
        out.setdefault(match.group(1), (float(match.group(2)), float(match.group(4))))
    return out


def _contour_edges(path):
    """Arêtes du contour d'un STEP, sans les axes du repère ni les cercles marqueurs des points nommés ; nécessite FreeCAD."""
    import Part
    edges = []
    for edge in Part.read(path).Edges:
        if edge.Length < 1e-6:
            continue
        kind = edge.Curve.__class__.__name__
        box = edge.BoundBox
        if kind == "Line" and abs(edge.Length - 50.0) < 1e-6 and min(abs(box.XMin), abs(box.XMax)) < 1e-6 and min(abs(box.ZMin), abs(box.ZMax)) < 1e-6:
            continue                                                    # axes du repère
        if kind == "Circle" and abs(edge.Length - 31.4159) < 0.01:
            continue                                                    # marqueur de point nommé (cercle de 5 mm)
        edges.append(edge)
    return edges


def read_curves(path, deflection=0.2):
    """Polylignes [(x, z), ...] du contour (courbes du plan XZ) ; nécessite FreeCAD."""
    return [[(p.x, p.z) for p in edge.discretize(Deflection=deflection)] for edge in _contour_edges(path)]


def _unit(v):
    n = math.hypot(v[0], v[1])
    if n == 0:
        raise ValueError("direction nulle")
    return (v[0] / n, v[1] / n)


def transform_for(local_origin, local_dir, skel_origin, skel_dir, flip=False):
    """Application plane p_local -> p_squelette : (matrice 2x2 ((a, b), (c, d)), translation) telle que local_origin -> skel_origin et
    local_dir -> skel_dir ; ``flip`` retourne le contour de l'autre côté de cette direction (symétrie)."""
    e1 = _unit(local_dir)
    e2 = (-e1[1], e1[0])
    f1 = _unit(skel_dir)
    f2 = (-f1[1], f1[0])
    if flip:
        f2 = (-f2[0], -f2[1])
    # M = [f1 f2][e1 e2]^T
    a = f1[0] * e1[0] + f2[0] * e2[0]
    b = f1[0] * e1[1] + f2[0] * e2[1]
    c = f1[1] * e1[0] + f2[1] * e2[0]
    d = f1[1] * e1[1] + f2[1] * e2[1]
    tx = skel_origin[0] - (a * local_origin[0] + b * local_origin[1])
    tz = skel_origin[1] - (c * local_origin[0] + d * local_origin[1])
    return ((a, b), (c, d)), (tx, tz)


def apply(transform, points):
    (a, b), (c, d) = transform[0]
    tx, tz = transform[1]
    return [(a * x + b * z + tx, c * x + d * z + tz) for x, z in points]


def _sole_tangent(heel, points, minimum=100.0):
    """Direction of the sole line: the tangent from the heel vertex to the underside of the foot (the side opposite to the foot's centroid), ignoring the
    points close to the heel."""
    far = [p for p in points if math.hypot(p[0] - heel[0], p[1] - heel[1]) > minimum]
    cx = sum(p[0] for p in far) / len(far) - heel[0]
    cz = sum(p[1] for p in far) / len(far) - heel[1]
    reference = math.atan2(cz, cx)
    def delta(p):
        return (math.atan2(p[1] - heel[1], p[0] - heel[0]) - reference + math.pi) % (2 * math.pi) - math.pi
    # the centroid lies on the foot side of the tangent: take the extreme point on the side with the smaller angular spread (the sole; the other side goes up the ankle)
    side = [d for d in map(delta, far) if d != 0.0]
    sole = min(far, key=delta) if abs(min(side)) < abs(max(side)) else max(far, key=delta)
    return (sole[0] - heel[0], sole[1] - heel[1])


def _segment_transform(name, skeleton_points, path, flip=None):
    spec = SEGMENT_SPECS[name]
    points = named_points(path)
    if spec["origin"] == "foot_heel":
        curves = read_curves(path)
        local_origin = min((p for c in curves for p in c), key=lambda p: (round(p[0], 3), p[1]))
        local_dir = _sole_tangent(local_origin, [p for c in curves for p in c])
    else:
        local_origin = points[spec["origin"]] if spec["origin"] else (0.0, 0.0)
        direction = spec["direction"]
        local_dir = direction if isinstance(direction, tuple) else (points[direction][0] - local_origin[0], points[direction][1] - local_origin[1])
    a, b = spec["skeleton"]
    skel_origin = skeleton_points[spec.get("anchor", a)]
    skel_dir = (skeleton_points[b][0] - skeleton_points[a][0], skeleton_points[b][1] - skeleton_points[a][1])
    return transform_for(local_origin, local_dir, skel_origin, skel_dir, spec["flip"] if flip is None else flip)


def place_segment(name, skeleton_points, directory, flip=None):
    """Polylignes du contour ``name`` placées sur le squelette (dict de points de skeleton.solve) ; ``directory`` : dossier des STEP du percentile."""
    path = os.path.join(directory, SEGMENT_SPECS[name]["file"])
    transform = _segment_transform(name, skeleton_points, path, flip)
    return [apply(transform, curve) for curve in read_curves(path)]


def placed_edges(name, skeleton_points, directory, origin=(0.0, 0.0, 0.0), flip=None, forward=1.0):
    """Arêtes FreeCAD (exactes, sans discrétisation) du contour ``name`` placées sur le squelette et décalées de ``origin`` (point H, repère du document) ;
    le plan du mannequin est XZ. Nécessite FreeCAD."""
    import FreeCAD as App
    path = os.path.join(directory, SEGMENT_SPECS[name]["file"])
    ((m00, m01), (m10, m11)), (tx, tz) = _segment_transform(name, skeleton_points, path, flip)
    # forward = -1 : the vehicle faces -X in the document, the mannequin is mirrored about the vertical axis through the H point
    matrix = App.Matrix(forward * m00, 0, forward * m01, forward * tx + origin[0], 0, 1, 0, origin[1], m10, 0, m11, tz + origin[2], 0, 0, 0, 1)
    return [edge.transformGeometry(matrix) for edge in _contour_edges(path)]
