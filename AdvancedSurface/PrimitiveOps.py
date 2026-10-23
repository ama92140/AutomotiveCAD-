# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Surfaces élémentaires (CATIA GSD : Extrusion, Révolution, Sphère, Cylindre)

  Extrusion : un profil est extrudé selon une direction (par défaut la normale du profil plan) sur deux dimensions
              (limite 1 dans le sens de la direction, limite 2 dans le sens opposé) ou symétriquement.
  Révolution: un profil tourne autour d'un axe ; l'angle 1 est parcouru dans le sens positif, l'angle 2 dans le négatif.
  Sphère    : centre, système d'axes, rayon ; relimitée par des angles de parallèle et de méridien, ou complète.
  Cylindre  : point, direction, rayon, deux longueurs (ou symétrique) ; seule la surface latérale est produite.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _is_unset, _journal, _line_from_ref, _prop, _v
from WireframeCurves import _proxy, reference_axes, reference_origin
from HybridOps import _shape
from TransformOps import _element_kind

LIMIT_TYPES = ["Dimension"]
SPHERE_MODES = ["Limitée par des angles", "Sphère complète"]
_SURFACE = ("Face", "Shell", "Compound", "Solid")


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _unit_of(vec, field):
    n = float(np.linalg.norm(vec))
    if n <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Direction nulle.", location="Primitive", data={"field": field})
    return np.asarray(vec, float) / n


def _direction(obj, field, default):
    """Unit vector of a line (its direction) or a plane (its normal); ``default`` when nothing is chosen."""
    ref = getattr(obj, field, None)
    if _is_unset(ref):
        return default
    kind, vec = _element_kind(ref, field)
    if kind == "point":
        raise AsInputError("AS_INPUT_INVALID", "Direction : une droite ou un plan est attendu, pas un point.",
                           location="Primitive", data={"field": field})
    return _unit_of(vec, field)


def _profile_normal(shape, target):
    """Normal of a planar profile (sign taken from the placement of the profile's object, else made positive)."""
    pts = []
    for edge in shape.Edges:
        pts.extend(_v(p) for p in edge.discretize(24))
    if len(pts) < 3:
        return None
    cloud = np.array(pts)
    centred = cloud - cloud.mean(axis=0)
    _u, sing, vt = np.linalg.svd(centred, full_matrices=False)
    if sing[1] <= 1e-9 * max(sing[0], 1.0) or sing[2] > 1e-6 * max(sing[0], 1.0):
        return None                                                    # a straight line, or not planar
    normal = vt[2]
    ref = None
    try:
        ref = _v(target.Placement.Rotation.multVec(App.Vector(0, 0, 1)))
    except Exception:
        pass
    if ref is not None and abs(float(normal @ ref)) > 0.99:
        return normal if float(normal @ ref) > 0 else -normal
    return normal if normal[int(np.argmax(np.abs(normal)))] > 0 else -normal


def _check_limits(a, b, symmetric, what):
    total = (2.0 * a) if symmetric else (a + b)
    if a < 0 or (not symmetric and b < 0):
        raise AsInputError("AS_INPUT_INVALID", "%s : les dimensions doivent être positives." % what, location="Primitive")
    if total <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "%s : dimension totale nulle." % what, location="Primitive",
                           data={"field": "Limit1"})


# ---------------------------------------------------------------------------
# Extrusion
# ---------------------------------------------------------------------------

def _read_extrude(obj):
    profile = _shape(obj, "Profile")
    if not profile.Edges:
        raise AsInputError("AS_INPUT_INVALID", "Extrusion : un profil (courbe, contour ou esquisse) est attendu.",
                           location="Primitive", data={"field": "Profile"})
    target = obj.Profile[0] if isinstance(obj.Profile, (tuple, list)) else obj.Profile
    direction = _direction(obj, "DirectionRef", None)
    if direction is None:
        direction = _profile_normal(profile, target)
        if direction is None:
            raise AsInputError("AS_INPUT_MISSING", "Extrusion : le profil n'est pas plan, choisissez une direction.",
                               location="Primitive", data={"field": "DirectionRef"})
    sym = bool(obj.Symmetric)
    a, b = float(obj.Limit1), float(obj.Limit2)
    _check_limits(a, b, sym, "Extrusion")
    return {"profile": profile, "direction": direction * (-1.0 if bool(obj.Reverse) else 1.0), "a": a,
            "b": a if sym else b}


def _compute_extrude(spec, topdata):
    d = _fc(spec["direction"])
    moved = spec["profile"].copy()
    moved.translate(d * -spec["b"])
    result = moved.extrude(d * (spec["a"] + spec["b"]))
    if result.isNull():
        raise AsInputError("AS_RESULT_INVALID", "Extrusion : résultat vide.", location="Primitive")
    _journal(topdata, result, "face")
    return result


# ---------------------------------------------------------------------------
# Révolution
# ---------------------------------------------------------------------------

def _read_revolve(obj):
    profile = _shape(obj, "Profile")
    if not profile.Edges:
        raise AsInputError("AS_INPUT_INVALID", "Révolution : un profil (courbe, contour ou esquisse) est attendu.",
                           location="Primitive", data={"field": "Profile"})
    if _is_unset(obj.Axis):
        raise AsInputError("AS_INPUT_MISSING", "Axe de révolution non défini.", location="Primitive", data={"field": "Axis"})
    axis = _line_from_ref(obj.Axis, "Axis")
    a1, a2 = float(obj.Angle1), float(obj.Angle2)
    if a1 < 0 or a2 < 0 or a1 + a2 <= 1e-9:
        raise AsInputError("AS_INPUT_INVALID", "Révolution : angles positifs, somme non nulle.", location="Primitive",
                           data={"field": "Angle1"})
    return {"profile": profile, "origin": axis.origin, "axis": axis.direction, "a1": a1, "a2": a2}


def _compute_revolve(spec, topdata):
    origin, axis = _fc(spec["origin"]), _fc(spec["axis"])
    moved = spec["profile"].copy()
    if spec["a2"]:
        moved.rotate(origin, axis, -spec["a2"])
    result = moved.revolve(origin, axis, min(360.0, spec["a1"] + spec["a2"]))
    if result.isNull():
        raise AsInputError("AS_RESULT_INVALID", "Révolution : résultat vide.", location="Primitive")
    _journal(topdata, result, "face")
    return result


# ---------------------------------------------------------------------------
# Sphère
# ---------------------------------------------------------------------------

def _place(shape, origin, rot):
    """``shape`` (built at the origin, axes absolute) moved to ``origin`` with the axes ``rot`` (columns X, Y, Z)."""
    m = App.Matrix(rot[0][0], rot[0][1], rot[0][2], origin[0],
                   rot[1][0], rot[1][1], rot[1][2], origin[1],
                   rot[2][0], rot[2][1], rot[2][2], origin[2], 0, 0, 0, 1)
    return shape.transformShape(m, True)                     # copy: the geometry itself is moved, not only the location


def _centre_and_axes(obj, point_field, axes_field):
    axes = reference_axes(getattr(obj, axes_field)) if axes_field and not _is_unset(getattr(obj, axes_field)) else None
    centre = None if _is_unset(getattr(obj, point_field)) else reference_origin(getattr(obj, point_field), point_field)
    if centre is None:
        centre = axes[0] if axes is not None else np.zeros(3)
    return np.asarray(centre, float), (axes[1] if axes is not None else np.eye(3))


def _read_sphere(obj):
    radius = float(obj.Radius)
    if radius <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Rayon de sphère invalide (%g)." % radius, location="Primitive",
                           data={"field": "Radius"})
    centre, rot = _centre_and_axes(obj, "Centre", "RefAxes")
    full = str(obj.LimitMode) == SPHERE_MODES[1]
    lat0, lat1 = float(obj.ParallelStart), float(obj.ParallelEnd)
    mer0, mer1 = float(obj.MeridianStart), float(obj.MeridianEnd)
    if not full:
        if not (-90.0 <= lat0 < lat1 <= 90.0):
            raise AsInputError("AS_INPUT_INVALID", "Angles de parallèle : -90° ≤ début < fin ≤ 90°.", location="Primitive",
                               data={"field": "ParallelStart"})
        if not (0.0 < mer1 - mer0 <= 360.0):
            raise AsInputError("AS_INPUT_INVALID", "Angles de méridien : la fin doit dépasser le début (360° au plus).",
                               location="Primitive", data={"field": "MeridianStart"})
    return {"radius": radius, "centre": centre, "rot": rot, "full": full, "lat": (lat0, lat1), "mer": (mer0, mer1)}


def _compute_sphere(spec, topdata):
    if spec["full"]:
        lat, mer = (-90.0, 90.0), (0.0, 360.0)
    else:
        lat, mer = spec["lat"], spec["mer"]
    solid = Part.makeSphere(spec["radius"], App.Vector(0, 0, 0), App.Vector(0, 0, 1), lat[0], lat[1], mer[1] - mer[0])
    faces = [f for f in solid.Faces if type(f.Surface).__name__ == "Sphere"]
    if not faces:
        raise AsInputError("AS_RESULT_INVALID", "Sphère : surface vide.", location="Primitive")
    shape = faces[0] if len(faces) == 1 else Part.Shell(faces)
    if mer[0]:
        shape.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), mer[0])
    result = _place(shape, spec["centre"], spec["rot"])
    _journal(topdata, result, "face")
    return result


# ---------------------------------------------------------------------------
# Cylindre
# ---------------------------------------------------------------------------

def _read_cylinder(obj):
    radius = float(obj.Radius)
    if radius <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Rayon de cylindre invalide (%g)." % radius, location="Primitive",
                           data={"field": "Radius"})
    centre, _rot = _centre_and_axes(obj, "Centre", None)
    direction = _direction(obj, "DirectionRef", np.array([0.0, 0.0, 1.0]))
    sym = bool(obj.Symmetric)
    a, b = float(obj.Limit1), float(obj.Limit2)
    _check_limits(a, b, sym, "Cylindre")
    return {"radius": radius, "centre": centre, "direction": direction * (-1.0 if bool(obj.Reverse) else 1.0), "a": a,
            "b": a if sym else b}


def _compute_cylinder(spec, topdata):
    d = _fc(spec["direction"])
    base = _fc(spec["centre"]) - d * spec["b"]
    solid = Part.makeCylinder(spec["radius"], spec["a"] + spec["b"], base, d)
    faces = [f for f in solid.Faces if type(f.Surface).__name__ == "Cylinder"]
    if not faces:
        raise AsInputError("AS_RESULT_INVALID", "Cylindre : surface vide.", location="Primitive")
    result = faces[0]
    _journal(topdata, result, "face")
    return result


ExtrudeProxy = _proxy("AdvancedExtrude", "Extrude", _SURFACE, _read_extrude, _compute_extrude)
RevolveProxy = _proxy("AdvancedRevolve", "Revolve", _SURFACE, _read_revolve, _compute_revolve)
SphereProxy = _proxy("AdvancedSphere", "Sphere", _SURFACE, _read_sphere, _compute_sphere)
CylinderProxy = _proxy("AdvancedCylinder", "Cylinder", _SURFACE, _read_cylinder, _compute_cylinder)


def _finish(obj, proxy_cls):
    ensure_result_properties(obj)
    proxy_cls(obj)
    obj.Document.recompute()
    return obj


def _limits(obj, a, b, types=True):
    if types:
        for n in ("1", "2"):
            _prop(obj, "App::PropertyEnumeration", "Limit%sType" % n, "Type de la limite " + n)
            setattr(obj, "Limit%sType" % n, LIMIT_TYPES)
            setattr(obj, "Limit%sType" % n, LIMIT_TYPES[0])
    _prop(obj, "App::PropertyFloat", "Limit1", "Dimension de la limite 1 (mm)")
    _prop(obj, "App::PropertyFloat", "Limit2", "Dimension de la limite 2 (mm)")
    _prop(obj, "App::PropertyBool", "Symmetric", "Extension symétrique")
    _prop(obj, "App::PropertyBool", "Reverse", "Inverser la direction")
    obj.Limit1, obj.Limit2, obj.Symmetric, obj.Reverse = a, b, False, False


def make_extrude_object(doc, name="AdvancedExtrude"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Profile", "Profil à extruder")
    _prop(obj, "App::PropertyLinkSub", "DirectionRef", "Direction : droite ou plan (défaut : normale du profil)")
    _limits(obj, 20.0, 0.0)
    return _finish(obj, ExtrudeProxy)


def make_revolve_object(doc, name="AdvancedRevolve"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Profile", "Profil à révolutionner")
    _prop(obj, "App::PropertyLinkSub", "Axis", "Axe de révolution (droite)")
    _prop(obj, "App::PropertyFloat", "Angle1", "Angle 1 (degrés, sens positif)")
    _prop(obj, "App::PropertyFloat", "Angle2", "Angle 2 (degrés, sens négatif)")
    obj.Angle1, obj.Angle2 = 180.0, 0.0
    return _finish(obj, RevolveProxy)


def make_sphere_object(doc, name="AdvancedSphere"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Centre", "Centre (défaut : origine du système d'axes)")
    _prop(obj, "App::PropertyLinkSub", "RefAxes", "Système d'axes de la sphère (défaut : absolu)")
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon de la sphère (mm)")
    _prop(obj, "App::PropertyEnumeration", "LimitMode", "Relimitation")
    obj.LimitMode = SPHERE_MODES
    obj.LimitMode = SPHERE_MODES[0]
    for pname, doc_str, value in (("ParallelStart", "Angle parallèle de début (degrés)", -45.0),
                                  ("ParallelEnd", "Angle parallèle de fin (degrés)", 45.0),
                                  ("MeridianStart", "Angle méridien de début (degrés)", 0.0),
                                  ("MeridianEnd", "Angle méridien de fin (degrés)", 180.0)):
        _prop(obj, "App::PropertyFloat", pname, doc_str)
        setattr(obj, pname, value)
    obj.Radius = 20.0
    return _finish(obj, SphereProxy)


def make_cylinder_object(doc, name="AdvancedCylinder"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Centre", "Point (défaut : origine)")
    _prop(obj, "App::PropertyLinkSub", "DirectionRef", "Direction : droite ou plan (défaut : axe Z)")
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon du cylindre (mm)")
    _limits(obj, 20.0, 20.0, types=False)
    obj.Radius = 20.0
    return _finish(obj, CylinderProxy)
