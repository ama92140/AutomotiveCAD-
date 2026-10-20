# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Transformations (CATIA GSD : Translation, Rotation, Symétrie, Homothétie, Affinité, Axe à axe)

Chaque transformation produit une copie de l'élément (l'original est inchangé). Les systèmes d'axes sont ceux de FreeCAD
(repère absolu par défaut ; tout objet à placement, par exemple un repère local, peut servir de système d'axes).
Le résultat « Surface / Volume » ne concerne que les volumes : « Surface » rend les coques du volume.
``Instances`` > 1 répète la transformation (Translation : multiples de la distance ; Rotation : multiples de l'angle ;
Homothétie : puissances du rapport).
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import transform as TR
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _is_unset, _journal, _line_from_ref, _plane_from_ref, _prop, _v
from WireframeCurves import _proxy, reference_axes, reference_origin
from HybridOps import _ANY

RESULTS = ["Surface", "Volume"]
TRANSLATE_MODES = ["Direction, distance", "Point à point", "Coordonnées"]
ROTATE_MODES = ["Axe-Angle", "Axe-Deux éléments", "Trois points"]


def _fc_matrix(m):
    return App.Matrix(*[float(x) for x in np.asarray(m, float).reshape(-1)])


def _sub_names(ref):
    if _is_unset(ref):
        return []
    subs = ref[1] if len(ref) > 1 else []
    return [s for s in (subs if isinstance(subs, (list, tuple)) else [subs]) if s]


def _need(obj, name, what=None):
    if _is_unset(getattr(obj, name, None)):
        raise AsInputError("AS_INPUT_MISSING", "%s non défini." % (what or name), location="Transform", data={"field": name})


def _point(obj, name):
    _need(obj, name)
    p = reference_origin(getattr(obj, name), name)
    if p is None:
        raise AsInputError("AS_INPUT_INVALID", "%s : point illisible." % name, location="Transform", data={"field": name})
    return p


def _element_kind(ref, name):
    """('point', p) / ('line', direction) / ('plane', normal) from a selected vertex, straight edge or planar face."""
    if _is_unset(ref):
        raise AsInputError("AS_INPUT_MISSING", "%s non défini." % name, location="Transform", data={"field": name})
    target = ref[0]
    subs = _sub_names(ref)
    shape = target.Shape
    el = shape.getElement(subs[0]) if subs else shape
    if el.ShapeType == "Vertex" or (el.ShapeType != "Edge" and not el.Faces and len(el.Vertexes) == 1 and not el.Edges):
        return "point", _v(el.Vertexes[0].Point if el.ShapeType != "Vertex" else el.Point)
    if el.ShapeType == "Edge" or (not el.Faces and len(el.Edges) == 1):
        line = _line_from_ref(ref, name)
        return "line", line.direction
    if el.Faces:
        plane = _plane_from_ref(ref, name)
        return "plane", plane.normal
    raise AsInputError("AS_INPUT_INVALID", "%s : point, droite ou plan attendu." % name, location="Transform", data={"field": name})


def _read_common(obj):
    items = list(obj.Elements or [])
    if not items:
        raise AsInputError("AS_INPUT_MISSING", "Aucun élément à transformer.", location="Transform", data={"field": "Elements"})
    shapes = []
    for target, subs in items:
        subs = [s for s in (subs if isinstance(subs, (list, tuple)) else [subs]) if s]
        try:
            shapes.extend(target.Shape.getElement(s) for s in subs) if subs else shapes.append(target.Shape)
        except Exception as exc:
            raise AsInputError("AS_ELEMENT_LOST", "Élément introuvable (%s)." % exc, location="Transform") from exc
    instances = int(getattr(obj, "Instances", 1))
    if instances < 1:
        raise AsInputError("AS_INPUT_INVALID", "Au moins une instance.", location="Transform", data={"field": "Instances"})
    return {"shapes": shapes, "result": str(obj.Result), "instances": instances}


def _transformed(shape, matrix):
    out = shape.copy()
    if TR.is_similarity(matrix):
        out.transformShape(_fc_matrix(matrix), True, True)          # exact: analytic surfaces and curves are kept
        return out
    return out.transformGeometry(_fc_matrix(matrix))                # affinity: B-spline geometry


def _as_result(shape, result):
    if result == "Surface" and shape.Solids:
        shells = [sh for solid in shape.Solids for sh in solid.Shells]
        rest = [f for f in shape.Faces if not any(f.isSame(g) for sh in shells for g in sh.Faces)]
        parts = shells + rest
        return parts[0] if len(parts) == 1 else Part.Compound(parts)
    return shape


def _compute(spec, topdata):
    copies = []
    for k in range(1, spec["instances"] + 1):
        matrix = spec["matrix"](k)
        for shape in spec["shapes"]:
            copies.append(_as_result(_transformed(shape, matrix), spec["result"]))
    result = copies[0] if len(copies) == 1 else Part.Compound(copies)
    topdata.diagnostics.info("AS_TRANSFORM_DONE", location="Transform", data={"copies": len(copies)},
                             message_fr="%d élément(s) transformé(s)." % len(copies))
    _journal(topdata, result, "face" if result.Faces else "edge" if result.Edges else "vertex")
    return result


# ---------------------------------------------------------------------------
# readers
# ---------------------------------------------------------------------------

def _guard(fn):
    def wrapped(obj):
        try:
            return fn(obj)
        except TR.TransformError as exc:
            raise AsInputError("AS_INPUT_INVALID", "Transformation : %s." % exc, location="Transform") from exc
    return wrapped


@_guard
def _read_translate(obj):
    spec = _read_common(obj)
    mode = str(obj.VectorMode)
    if mode == TRANSLATE_MODES[0]:
        if not _is_unset(obj.DirectionRef):
            kind, value = _element_kind(obj.DirectionRef, "DirectionRef")
            if kind == "point":
                raise AsInputError("AS_INPUT_INVALID", "DirectionRef : une droite ou un plan est attendu.", location="Transform")
            direction = value
        else:
            direction = _v(obj.Direction)
        d = float(obj.Distance)
        spec["matrix"] = lambda k: TR.translation_distance(direction, d * k)
        TR.translation_distance(direction, 1.0)                           # validates the direction now
    elif mode == TRANSLATE_MODES[1]:
        vector = _point(obj, "EndPoint") - _point(obj, "StartPoint")
        spec["matrix"] = lambda k: TR.translation(vector * k)
    else:
        axes = reference_axes(obj.RefAxes) if not _is_unset(obj.RefAxes) else None
        local = _v(obj.Coordinates)
        vector = axes[1] @ local if axes is not None else local
        spec["matrix"] = lambda k: TR.translation(vector * k)
    return spec


@_guard
def _read_rotate(obj):
    spec = _read_common(obj)
    mode = str(obj.RotateMode)
    if mode == ROTATE_MODES[2]:
        centre, axis, angle = TR.three_points_rotation(_point(obj, "Point1"), _point(obj, "Point2"), _point(obj, "Point3"))
        spec["matrix"] = lambda k: TR.rotation_about_axis(centre, axis, angle)
        spec["instances"] = 1                                            # no repetition for this mode (CATIA)
        return spec
    _need(obj, "Axis", "Axe")
    axis = _line_from_ref(obj.Axis, "Axis")
    if mode == ROTATE_MODES[0]:
        angle = float(obj.Angle)
        spec["matrix"] = lambda k: TR.rotation_about_axis(axis.origin, axis.direction, angle * k)
    else:
        angle = TR.angle_from_elements(axis.origin, axis.direction, _element_kind(_need_ret(obj, "Element1"), "Element1"),
                                       _element_kind(_need_ret(obj, "Element2"), "Element2"))
        spec["matrix"] = lambda k: TR.rotation_about_axis(axis.origin, axis.direction, angle)
        spec["instances"] = 1
    return spec


def _need_ret(obj, name):
    _need(obj, name)
    return getattr(obj, name)


@_guard
def _read_symmetry(obj):
    spec = _read_common(obj)
    kind, value = _element_kind(_need_ret(obj, "Reference"), "Reference")
    ref = obj.Reference
    if kind == "point":
        m = TR.symmetry_point(value)
    elif kind == "line":
        line = _line_from_ref(ref, "Reference")
        m = TR.symmetry_line(line.origin, line.direction)
    else:
        plane = _plane_from_ref(ref, "Reference")
        m = TR.symmetry_plane(plane.origin, plane.normal)
    spec["matrix"] = lambda k: m
    return spec


@_guard
def _read_scaling(obj):
    spec = _read_common(obj)
    ratio = float(obj.Ratio)
    kind, value = _element_kind(_need_ret(obj, "Reference"), "Reference")
    ref = obj.Reference
    if kind == "point":
        centre = value
    elif kind == "plane":
        # plane reference: uniform scaling about the point of the plane closest to the centre of the elements
        plane = _plane_from_ref(ref, "Reference")
        box = spec["shapes"][0].BoundBox
        centre = plane.project(_v(box.Center))
    else:
        raise AsInputError("AS_INPUT_INVALID", "Reference : un point ou un plan est attendu.", location="Transform", data={"field": "Reference"})
    spec["matrix"] = lambda k: TR.scaling_about_point(centre, ratio ** k)
    TR.scaling_about_point(centre, ratio)                                 # validates the ratio now
    return spec


@_guard
def _read_affinity(obj):
    spec = _read_common(obj)
    origin = _point(obj, "Origin") if not _is_unset(obj.Origin) else np.zeros(3)
    z_dir = _plane_from_ref(obj.XYPlane, "XYPlane").normal if not _is_unset(obj.XYPlane) else np.array([0.0, 0.0, 1.0])
    x_dir = _line_from_ref(obj.XAxis, "XAxis").direction if not _is_unset(obj.XAxis) else np.array([1.0, 0.0, 0.0])
    rx, ry, rz = float(obj.RatioX), float(obj.RatioY), float(obj.RatioZ)
    if 0.0 in (rx, ry, rz):
        raise AsInputError("AS_INPUT_INVALID", "Les rapports d'affinité ne peuvent pas être nuls.", location="Transform")
    m = TR.affinity(origin, x_dir, z_dir, rx, ry, rz)
    spec["matrix"] = lambda k: m
    return spec


def _frame_of(ref, name):
    if _is_unset(ref):
        return np.eye(4)
    origin, rot = reference_axes(ref, name)
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = rot, origin
    return m


@_guard
def _read_axis_to_axis(obj):
    spec = _read_common(obj)
    m = TR.axis_to_axis(_frame_of(obj.ReferenceAxes, "ReferenceAxes"), _frame_of(obj.TargetAxes, "TargetAxes"))
    spec["matrix"] = lambda k: m
    return spec


TranslateProxy = _proxy("AdvancedTranslate", "Translate", _ANY, _read_translate, _compute)
RotateProxy = _proxy("AdvancedRotate", "Rotate", _ANY, _read_rotate, _compute)
SymmetryProxy = _proxy("AdvancedSymmetry", "Symmetry", _ANY, _read_symmetry, _compute)
ScalingProxy = _proxy("AdvancedScaling", "Scaling", _ANY, _read_scaling, _compute)
AffinityProxy = _proxy("AdvancedAffinity", "Affinity", _ANY, _read_affinity, _compute)
AxisToAxisProxy = _proxy("AdvancedAxisToAxis", "AxisToAxis", _ANY, _read_axis_to_axis, _compute)


# ---------------------------------------------------------------------------
# factories
# ---------------------------------------------------------------------------

def _base(doc, name, proxy, links=(), floats=(), repeat=False, extra=None):
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Élément(s) à transformer")
    for n, d in links:
        _prop(obj, "App::PropertyLinkSub", n, d)
    for n, d, v in floats:
        _prop(obj, "App::PropertyFloat", n, d)
        setattr(obj, n, v)
    _prop(obj, "App::PropertyBool", "HideInitial", "Masquer l'élément initial")
    _prop(obj, "App::PropertyEnumeration", "Result", "Résultat pour un volume : surface ou volume")
    obj.Result = RESULTS
    obj.Result = RESULTS[0]
    _prop(obj, "App::PropertyInteger", "Instances", "Nombre d'instances (répétition)")
    obj.Instances, obj.HideInitial = 1, False
    if extra:
        extra(obj)
    ensure_result_properties(obj)
    proxy(obj)
    obj.Document.recompute()
    return obj


def make_translate_object(doc, name="AdvancedTranslate"):
    if doc is None:
        return None

    def extra(obj):
        _prop(obj, "App::PropertyEnumeration", "VectorMode", "Définition du vecteur")
        obj.VectorMode = TRANSLATE_MODES
        obj.VectorMode = TRANSLATE_MODES[0]
        _prop(obj, "App::PropertyVector", "Direction", "Direction (si aucune droite ou plan n'est choisi)")
        _prop(obj, "App::PropertyVector", "Coordinates", "Coordonnées X, Y, Z du vecteur")
        obj.Direction, obj.Coordinates = App.Vector(1, 0, 0), App.Vector(0, 0, 0)
    return _base(doc, name, TranslateProxy,
                 links=[("DirectionRef", "Direction : droite (son sens) ou plan (sa normale)"), ("StartPoint", "Point de départ"),
                        ("EndPoint", "Point d'arrivée"), ("RefAxes", "Système d'axes (défaut : absolu)")],
                 floats=[("Distance", "Distance (mm)", 10.0)], extra=extra)


def make_rotate_object(doc, name="AdvancedRotate"):
    if doc is None:
        return None

    def extra(obj):
        _prop(obj, "App::PropertyEnumeration", "RotateMode", "Mode de définition")
        obj.RotateMode = ROTATE_MODES
        obj.RotateMode = ROTATE_MODES[0]
    return _base(doc, name, RotateProxy,
                 links=[("Axis", "Axe de rotation (droite)"), ("Element1", "Premier élément (point, droite ou plan)"),
                        ("Element2", "Second élément (point, droite ou plan)"), ("Point1", "Premier point"),
                        ("Point2", "Deuxième point (sommet de l'angle)"), ("Point3", "Troisième point")],
                 floats=[("Angle", "Angle (degrés)", 45.0)], extra=extra)


def make_symmetry_object(doc, name="AdvancedSymmetry"):
    return None if doc is None else _base(doc, name, SymmetryProxy, links=[("Reference", "Référence : point, droite ou plan")])


def make_scaling_object(doc, name="AdvancedScaling"):
    return None if doc is None else _base(doc, name, ScalingProxy, links=[("Reference", "Référence : point ou plan")],
                                          floats=[("Ratio", "Rapport", 2.0)])


def make_affinity_object(doc, name="AdvancedAffinity"):
    return None if doc is None else _base(
        doc, name, AffinityProxy,
        links=[("Origin", "Origine du système d'axes (défaut : origine absolue)"), ("XYPlane", "Plan XY (défaut : plan XY absolu)"),
               ("XAxis", "Axe X (défaut : axe X absolu)")],
        floats=[("RatioX", "Rapport X", 2.0), ("RatioY", "Rapport Y", 1.0), ("RatioZ", "Rapport Z", 1.0)])


def make_axis_to_axis_object(doc, name="AdvancedAxisToAxis"):
    return None if doc is None else _base(doc, name, AxisToAxisProxy,
                                          links=[("ReferenceAxes", "Système d'axes de référence (défaut : absolu)"),
                                                 ("TargetAxes", "Système d'axes cible (défaut : absolu)")])
