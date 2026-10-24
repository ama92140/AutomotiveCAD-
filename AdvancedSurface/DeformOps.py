# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Déformations d'espace appliquées aux pôles : Glisser le long d'une courbe, Déplacement progressif, Déformation globale

Comparaison avec l'existant : le morphing (GsoOps.Morph, fonctions radiales entre couples de points de contrôle) et le report de
surface à surface (GsoOps.Wrap) sont conservés ; ils ré-échantillonnent les faces en une grille interpolée. Rhino ajoute le
transport d'une courbe à une autre (Glisser), le déplacement qui s'atténue avec la distance (ModifierProgressivement) et les
déformations globales (Torsion, Effilement, Flexion, Étirement) : ces trois-là agissent sur les pôles de la courbe ou de la surface, ce
qui conserve la structure NURBS (degré, nœuds). Une déformation non linéaire est d'abord représentée par assez de pôles (insertion de
nœuds, la forme ne change pas) ; l'écart entre le résultat et la déformation exacte de la géométrie d'origine est rapporté.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import deform as DF
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from HybridOps import _shape
from NurbsStructureOps import _bspline_curve, _bspline_surface, _targets
from WireframeCurves import _proxy
from WireframeFeatures import _is_unset, _journal, _prop

TOLERANCE_WARNING = 0.02          # share of the object size above which the approximation deviation is reported as a warning


def _vec(p):
    return np.array([p.x, p.y, p.z], float)


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _refine_curve(curve, count):
    for _ in range(12):
        missing = count - curve.NbPoles
        if missing <= 0:
            return
        knots = [float(k) for k in curve.getKnots()]
        spans = sorted(range(len(knots) - 1), key=lambda i: knots[i] - knots[i + 1])[:missing]
        for i in spans:
            curve.insertKnot(0.5 * (knots[i] + knots[i + 1]), 1, 0.0)


def _refine_surface(surf, count):
    for axis in ("U", "V"):
        for _ in range(12):
            missing = count - (surf.NbUPoles if axis == "U" else surf.NbVPoles)
            if missing <= 0:
                break
            knots = [float(k) for k in (surf.getUKnots() if axis == "U" else surf.getVKnots())]
            for i in sorted(range(len(knots) - 1), key=lambda i: knots[i] - knots[i + 1])[:missing]:
                (surf.insertUKnot if axis == "U" else surf.insertVKnot)(0.5 * (knots[i] + knots[i + 1]), 1, 0.0)


def _move_curve(curve, field):
    poles = np.array([_vec(p) for p in curve.getPoles()])
    for i, q in enumerate(field(poles)):
        curve.setPole(i + 1, _fc(q))


def _move_surface(surf, field):
    grid = surf.getPoles()
    nu, nv = len(grid), len(grid[0])
    flat = np.array([_vec(p) for row in grid for p in row])
    for k, q in enumerate(field(flat, (nu, nv))):
        surf.setPole(k // nv + 1, k % nv + 1, _fc(q))


def deform_targets(targets, point_field, density, boundary_weights=None):
    """Deformed B-spline copies of the edges and faces: ``point_field(points)`` maps pole positions ((n, 3) -> (n, 3)).

    Returns (shapes, worst approximation deviation, size of the objects)."""
    shapes, worst, size = [], 0.0, 0.0
    for target in targets:
        if target.ShapeType == "Edge":
            old = _bspline_curve(target)
            new = old.copy()
            _refine_curve(new, density)
            _move_curve(new, point_field)
            ts = np.linspace(new.FirstParameter, new.LastParameter, 120)
            exact = point_field(np.array([_vec(old.value(float(t))) for t in ts]))
            got = np.array([_vec(new.value(float(t))) for t in ts])
            worst = max(worst, float(np.max(np.linalg.norm(exact - got, axis=1))))
            size = max(size, target.BoundBox.DiagonalLength)
            shapes.append(new.toShape())
        else:
            old = _bspline_surface(target)
            new = old.copy()
            _refine_surface(new, density)
            _move_surface(new, lambda pts, shape: point_field(pts) if boundary_weights is None else boundary_weights(pts, shape, point_field))
            u0, u1, v0, v1 = new.bounds()
            grid = [(u, v) for u in np.linspace(u0, u1, 12) for v in np.linspace(v0, v1, 12)]
            exact = point_field(np.array([_vec(old.value(u, v)) for u, v in grid]))
            got = np.array([_vec(new.value(u, v)) for u, v in grid])
            if boundary_weights is None:
                worst = max(worst, float(np.max(np.linalg.norm(exact - got, axis=1))))
            size = max(size, target.BoundBox.DiagonalLength)
            shapes.append(new.toShape())
    return shapes, worst, size


def _report(topdata, label, shapes, worst, size, detail=""):
    topdata.diagnostics.info("AS_DEFORM_REPORT", location="Deform", data={"items": len(shapes), "approximation": worst, "size": size},
                             message_fr="%s : %d élément(s) déformé(s)%s, écart d'approximation %.3g mm." % (label, len(shapes), detail, worst))
    if size > 0 and worst > TOLERANCE_WARNING * size:
        topdata.diagnostics.warning("AS_TOLERANCE_EXCEEDED", location="Deform", data={"deviation": worst},
                                    message_fr="%s : l'approximation s'écarte de %.3g mm de la déformation exacte ; augmentez le nombre de pôles." % (label, worst))
    result = Part.Compound(shapes)
    _journal(topdata, result, "face" if result.Faces else "edge")
    return result


def _density(obj):
    n = int(obj.Density)
    if not 4 <= n <= 400:
        raise AsInputError("AS_INPUT_INVALID", "Nombre de pôles : de 4 à 400 attendus.", location="Deform", data={"field": "Density"})
    return n


def _curve_points(shape, count=500):
    edges = shape.Edges
    if not edges:
        raise AsInputError("AS_INPUT_INVALID", "Une courbe est attendue.", location="Deform")
    wire = shape if shape.ShapeType == "Wire" else Part.Wire(Part.sortEdges(edges)[0])
    return np.array([_vec(p) for p in wire.discretize(Number=count)])


# ---------------------------------------------------------------------------
# Flow along a curve
# ---------------------------------------------------------------------------

def _read_flow(obj):
    return {"targets": _targets(obj), "ref": _curve_points(_shape(obj, "ReferenceCurve")), "tgt": _curve_points(_shape(obj, "TargetCurve")),
            "stretch": bool(obj.Stretch), "density": _density(obj)}


def _compute_flow(spec, topdata):
    field = DF.FlowMap(spec["ref"], spec["tgt"], spec["stretch"])
    shapes, worst, size = deform_targets(spec["targets"], lambda pts: field(pts), spec["density"])
    return _report(topdata, "Glisser", shapes, worst, size, " le long de la courbe cible")


# ---------------------------------------------------------------------------
# Soft move
# ---------------------------------------------------------------------------

def _read_soft(obj):
    radius = float(obj.Distance)
    if radius <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "La distance d'influence doit être positive.", location="Deform", data={"field": "Distance"})
    center, target = np.array(list(obj.Center), float), np.array(list(obj.Target), float)
    if np.linalg.norm(target - center) < 1e-12:
        raise AsInputError("AS_INPUT_INVALID", "Le point de départ et le point d'arrivée sont confondus.", location="Deform", data={"field": "Target"})
    return {"targets": _targets(obj), "center": center, "move": target - center, "radius": radius, "fixed": bool(obj.FixedEdges),
            "density": _density(obj)}


def _compute_soft(spec, topdata):
    def field(points, shape=None):
        return DF.soft_move(points, spec["center"], spec["move"], spec["radius"])

    def boundary(points, shape, point_field):
        moved = field(points)
        if spec["fixed"] and shape is not None:
            nu, nv = shape
            mask = np.ones((nu, nv))
            mask[0], mask[-1], mask[:, 0], mask[:, -1] = 0.0, 0.0, 0.0, 0.0
            moved = points + (moved - points) * mask.reshape(-1, 1)
        return moved

    shapes, worst, size = deform_targets(spec["targets"], lambda pts: field(pts), spec["density"], boundary)
    return _report(topdata, "Déplacement progressif", shapes, worst, size,
                   ", bords fixes" if spec["fixed"] else "")


# ---------------------------------------------------------------------------
# Global deformation
# ---------------------------------------------------------------------------

MODES = ["Torsion", "Effilement", "Flexion", "Étirement"]


def _read_global(obj):
    direction = np.array(list(obj.AxisDirection), float)
    if np.linalg.norm(direction) < 1e-12:
        raise AsInputError("AS_INPUT_INVALID", "La direction de l'axe est nulle.", location="Deform", data={"field": "AxisDirection"})
    start, end = float(obj.RangeStart), float(obj.RangeEnd)
    if end <= start:
        raise AsInputError("AS_INPUT_INVALID", "La fin de la zone doit suivre son début (le long de l'axe).", location="Deform", data={"field": "RangeEnd"})
    mode, factor, angle = str(obj.Mode), float(obj.Factor), float(obj.Angle)
    if mode in ("Effilement", "Étirement") and factor <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "Le facteur doit être positif.", location="Deform", data={"field": "Factor"})
    if mode == "Flexion" and abs(angle) >= 359.0:
        raise AsInputError("AS_INPUT_INVALID", "L'angle de flexion doit rester inférieur à 359 degrés.", location="Deform", data={"field": "Angle"})
    return {"targets": _targets(obj), "mode": mode, "origin": np.array(list(obj.AxisOrigin), float), "direction": direction, "start": start,
            "end": end, "angle": angle, "factor": factor, "bend": np.array(list(obj.BendDirection), float), "density": _density(obj)}


def _compute_global(spec, topdata):
    o, d, a, b = spec["origin"], spec["direction"], spec["start"], spec["end"]
    try:
        field = {"Torsion": lambda p: DF.twist(p, o, d, a, b, spec["angle"]),
                 "Effilement": lambda p: DF.taper(p, o, d, a, b, spec["factor"]),
                 "Étirement": lambda p: DF.stretch(p, o, d, a, b, spec["factor"]),
                 "Flexion": lambda p: DF.bend(p, o, d, a, b, spec["angle"], spec["bend"])}[spec["mode"]]
        field(np.zeros((1, 3)))
    except ValueError as exc:
        raise AsInputError("AS_INPUT_INVALID", "Déformation : %s." % exc, location="Deform", data={"field": "BendDirection"}) from exc
    shapes, worst, size = deform_targets(spec["targets"], field, spec["density"])
    return _report(topdata, spec["mode"], shapes, worst, size)


FlowProxy = _proxy("AdvancedFlow", "Flow", ("Compound",), _read_flow, _compute_flow)
SoftMoveProxy = _proxy("AdvancedSoftMove", "SoftMove", ("Compound",), _read_soft, _compute_soft)
GlobalDeformProxy = _proxy("AdvancedGlobalDeform", "GlobalDeform", ("Compound",), _read_global, _compute_global)


def _new(doc, name):
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Courbes ou faces à déformer")
    _prop(obj, "App::PropertyInteger", "Density", "Nombre minimal de pôles par direction (précision de la déformation)")
    obj.Density = 24
    return obj


def _done(obj, proxy_cls):
    ensure_result_properties(obj)
    proxy_cls(obj)
    obj.Document.recompute()
    return obj


def make_flow_object(doc, name="AdvancedFlow"):
    if doc is None:
        return None
    obj = _new(doc, name)
    _prop(obj, "App::PropertyLinkSub", "ReferenceCurve", "Courbe de référence")
    _prop(obj, "App::PropertyLinkSub", "TargetCurve", "Courbe cible")
    _prop(obj, "App::PropertyBool", "Stretch", "Étirer pour suivre la longueur de la courbe cible")
    obj.Stretch = True
    return _done(obj, FlowProxy)


def make_soft_move_object(doc, name="AdvancedSoftMove"):
    if doc is None:
        return None
    obj = _new(doc, name)
    _prop(obj, "App::PropertyVector", "Center", "Point de départ du déplacement")
    _prop(obj, "App::PropertyVector", "Target", "Point d'arrivée du déplacement")
    _prop(obj, "App::PropertyFloat", "Distance", "Distance d'influence (mm)")
    _prop(obj, "App::PropertyBool", "FixedEdges", "Bords de surface fixes")
    obj.Center, obj.Target, obj.Distance, obj.FixedEdges = App.Vector(0, 0, 0), App.Vector(0, 0, 5), 20.0, True
    return _done(obj, SoftMoveProxy)


def make_global_deform_object(doc, name="AdvancedGlobalDeform"):
    if doc is None:
        return None
    obj = _new(doc, name)
    _prop(obj, "App::PropertyEnumeration", "Mode", "Déformation")
    obj.Mode = MODES
    obj.Mode = "Torsion"
    _prop(obj, "App::PropertyVector", "AxisOrigin", "Origine de l'axe")
    _prop(obj, "App::PropertyVector", "AxisDirection", "Direction de l'axe")
    _prop(obj, "App::PropertyFloat", "RangeStart", "Début de la zone déformée, le long de l'axe (mm)")
    _prop(obj, "App::PropertyFloat", "RangeEnd", "Fin de la zone déformée, le long de l'axe (mm)")
    _prop(obj, "App::PropertyFloat", "Angle", "Angle de torsion ou de flexion (degrés)")
    _prop(obj, "App::PropertyFloat", "Factor", "Facteur d'effilement ou d'étirement")
    _prop(obj, "App::PropertyVector", "BendDirection", "Direction de la flexion (perpendiculaire à l'axe ; nulle : automatique)")
    obj.AxisOrigin, obj.AxisDirection, obj.BendDirection = App.Vector(0, 0, 0), App.Vector(0, 0, 1), App.Vector(0, 0, 0)
    obj.RangeStart, obj.RangeEnd, obj.Angle, obj.Factor = 0.0, 100.0, 45.0, 0.5
    return _done(obj, GlobalDeformProxy)
