# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — reconstruction dans FreeCAD des objets décrits par un export de la macro CATIA (format 2)

Chaque esquisse est reconstruite par ses courbes exactes (droites, cercles et arcs, ellipses, NURBS avec leurs poids) et placée dans l'espace par
son repère absolu ; les points et droites 3D résolus (``resolved``) deviennent des sommets et des segments ; les fichiers STEP écrits par la macro sont
relus tels quels. Rien n'est inventé : ce que CATIA n'a pas détaillé est listé dans le compte rendu (``missing``).
"""

import math
import os

import FreeCAD as App
import Part

from ergonomy_core import catia_export as X


def _matrix(frame):
    """Matrice (repère de l'esquisse -> repère de la pièce) ; la normale est le produit vectoriel des directions horizontale et verticale."""
    (ox, oy, oz), h, v = frame
    h, v = App.Vector(*h), App.Vector(*v)
    n = h.cross(v)
    return App.Matrix(h.x, v.x, n.x, ox, h.y, v.y, n.y, oy, h.z, v.z, n.z, oz, 0, 0, 0, 1)


def _clamped(count, degree):
    inner = count - degree - 1
    knots = [float(i) for i in range(inner + 2)]
    mults = [degree + 1] + [1] * inner + [degree + 1]
    return knots, mults


def _distinct(knot_vector):
    knots, mults = [], []
    for k in knot_vector:
        if knots and abs(knots[-1] - k) < 1e-12:
            mults[-1] += 1
        else:
            knots.append(float(k))
            mults.append(1)
    return knots, mults


def _bspline(poles, weights, degree, knot_vector):
    vectors = [App.Vector(x, y, 0.0) for x, y in poles]
    if knot_vector and len(knot_vector) == len(vectors) + degree + 1:
        knots, mults = _distinct(knot_vector)
    else:
        knots, mults = _clamped(len(vectors), degree)
    curve = Part.BSplineCurve()
    curve.buildFromPolesMultsKnots(vectors, mults, knots, False, degree, weights)
    return curve.toShape()


def curve_shape(curve):
    """Arête FreeCAD (en coordonnées de l'esquisse, plan XY) d'une courbe de ``catia_export.sketch_curves``."""
    kind = curve[0]
    if kind == "line":
        return Part.makeLine(App.Vector(curve[1][0], curve[1][1], 0.0), App.Vector(curve[2][0], curve[2][1], 0.0))
    if kind == "circle":
        return Part.makeCircle(curve[2], App.Vector(curve[1][0], curve[1][1], 0.0))
    if kind == "arc":
        c = Part.Circle(App.Vector(curve[1][0], curve[1][1], 0.0), App.Vector(0, 0, 1), curve[2])
        return Part.ArcOfCircle(c, curve[3], curve[4]).toShape()
    if kind == "ellipse":
        centre = App.Vector(curve[1][0], curve[1][1], 0.0)
        major, minor = max(curve[2], curve[3]), min(curve[2], curve[3])
        e = Part.Ellipse(centre, major, minor)
        shape = e.toShape() if curve[5] is None or curve[6] is None else Part.ArcOfEllipse(e, curve[5], curve[6]).toShape()
        shape.rotate(centre, App.Vector(0, 0, 1), math.degrees(curve[4]))
        return shape
    if kind == "nurbs":
        return _bspline(curve[1], curve[2], curve[3], curve[4])
    if kind == "polyline":
        points = [App.Vector(x, y, 0.0) for x, y in curve[1]]
        try:
            spline = Part.BSplineCurve()
            spline.interpolate(points)
            return spline.toShape()
        except Exception:
            return Part.makePolygon(points)
    raise ValueError("courbe inconnue : %s" % (kind,))


def sketch_shape(sketch, construction=False):
    """Compound des courbes de l'esquisse placées dans l'espace (repère de la pièce) ; None si l'esquisse n'a aucune courbe ou pas de placement."""
    frame = X.sketch_frame(sketch)
    curves = X.sketch_curves(sketch, construction)
    if frame is None or not curves:
        return None
    shape = Part.makeCompound([curve_shape(c) for c in curves])
    shape.transformShape(_matrix(frame))
    return shape


def resolved_shape(nodes):
    """Compound des points et segments 3D résolus de ``nodes`` (nœuds de l'arbre) ; None s'il n'y en a pas."""
    shapes = []
    for n in nodes:
        r = n.get("resolved") or {}
        if r.get("point") and all(v is not None for v in r["point"]):
            shapes.append(Part.Vertex(App.Vector(*r["point"])))
        p1, p2 = r.get("point1"), r.get("point2")
        if p1 and p2 and all(v is not None for v in list(p1) + list(p2)):
            shapes.append(Part.makeLine(App.Vector(*p1), App.Vector(*p2)))
    return Part.makeCompound(shapes) if shapes else None


def _safe(name):
    return "".join(c if c.isalnum() else "_" for c in name) or "Forme"


def _feature(doc, group, name, shape):
    obj = doc.addObject("Part::Feature", _safe(name))
    obj.Label = name
    obj.Shape = shape
    group.addObject(obj)
    return obj


def find_step(path, base_dir=None):
    """Chemin d'un fichier STEP de l'export : le chemin écrit par la macro, sinon le même nom dans ``base_dir`` ; les caractères accentués que CATIA a
    mal restitués dans le JSON (U+FFFD) valent n'importe quel caractère. Chaîne vide si rien ne correspond."""
    import fnmatch
    if os.path.isfile(path):
        return path
    folders = [os.path.dirname(path)] + ([base_dir] if base_dir else [])
    name = os.path.basename(path.replace("\\", "/")).replace("�", "?")
    for folder in folders:
        if folder and os.path.isdir(folder):
            for candidate in sorted(os.listdir(folder)):
                if fnmatch.fnmatchcase(candidate.lower(), name.lower()):
                    return os.path.join(folder, candidate)
    return ""


def rebuild(doc, data, base_dir=None):
    """Reconstruit l'export dans ``doc`` : un groupe par pièce avec une forme par esquisse et par ensemble d'éléments 3D, plus un objet par STEP lisible
    (``base_dir`` : dossier où chercher les fichiers STEP si leur chemin d'origine n'existe plus). Renvoie
    ``{"created": [objets], "missing": [texte], "steps": [chemins lus]}``."""
    created, missing, steps = [], [], []
    for part in data["parts"]:
        name = part.get("document", {}).get("name", "Piece")
        group = doc.addObject("App::DocumentObjectGroup", _safe(name))
        group.Label = name
        for sk in part.get("constructions", {}).get("sketches", []):
            gone = X.missing_curves(sk)
            if gone:
                missing.append("%s : courbe(s) sans détail %s" % (sk["path"], ", ".join(gone)))
            shape = sketch_shape(sk)
            if shape is None:
                if X.sketch_frame(sk) is None and sk.get("geometries"):
                    missing.append("%s : placement de l'esquisse non donné par CATIA" % sk["path"])
                continue
            created.append(_feature(doc, group, sk["path"], shape))
        by_parent = {}
        for n in part.get("constructions", {}).get("nodes", []):
            if n.get("resolved"):
                by_parent.setdefault(n.get("parent", ""), []).append(n)
        for parent, nodes in by_parent.items():
            shape = resolved_shape(nodes)
            if shape is not None:
                created.append(_feature(doc, group, "%s (éléments 3D)" % (parent or name), shape))
    step_group = None
    for item in X.step_files(data):
        path = find_step(item.get("file", ""), base_dir)
        if not path:
            missing.append("STEP absent : %s" % item.get("file"))
            continue
        if step_group is None:
            step_group = doc.addObject("App::DocumentObjectGroup", "STEP")
        created.append(_feature(doc, step_group, "STEP %s / %s" % (item.get("scope", ""), item.get("name", "")), Part.read(path)))
        steps.append(path)
    doc.recompute()
    return {"created": created, "missing": missing, "steps": steps}
