# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Décalages de surface (CATIA « Décalage », « Décalage variable », « Décalage flou »)

  Décalage          : parallèle à distance constante (``OffsetSurfaceFeature``) ; inversion, deux côtés, lissage, déviation.
  Décalage variable : distance donnée en des sommets de la surface, répartie sur la face par pondération inverse des distances
                      (en paramètres normalisés), la distance de base partout ailleurs ; surface B-spline interpolée.
  Décalage flou     : décalage dont la précision est la déviation choisie (OpenCASCADE avec cette tolérance).
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from WireframeFeatures import _journal, _prop
from WireframeCurves import _proxy
from HybridOps import _shape

SMOOTH_MODES = ["Aucun", "Local", "Global"]
_GRID = 24


def make_offset_object(doc, name="AdvancedOffset"):
    """Décalage de l'interface CATIA, sur le calcul de ``OffsetSurfaceFeature`` (inversion et lissage en plus)."""
    from OffsetSurfaceFeature import make_offset_surface_object
    obj = make_offset_surface_object(doc, name)
    if obj is None:
        return None
    _prop(obj, "App::PropertyBool", "Reverse", "Inverser la direction")
    _prop(obj, "App::PropertyEnumeration", "Smoothing", "Lissage")
    obj.Smoothing = SMOOTH_MODES
    obj.Smoothing = SMOOTH_MODES[0]
    _prop(obj, "App::PropertyFloat", "Deviation", "Déviation maximale (mm)")
    obj.Reverse, obj.Deviation = False, 0.1
    doc.recompute()
    return obj


def _read_variable(obj):
    face = _shape(obj, "SourceSurface")
    if not face.Faces:
        raise AsInputError("AS_INPUT_INVALID", "Décalage variable : une face est attendue.", location="Offset",
                           data={"field": "SourceSurface"})
    face = face.Faces[0]
    refs = list(obj.Points or [])
    values = [float(v) for v in obj.Values]
    if len(values) < len(refs):
        values += [float(obj.Distance)] * (len(refs) - len(values))
    pts = []
    for (target, subs), value in zip(refs, values):
        names = [s for s in (subs if isinstance(subs, (list, tuple)) else [subs]) if s]
        v = target.Shape.getElement(names[0]) if names else target.Shape
        if not v.Vertexes:
            raise AsInputError("AS_INPUT_INVALID", "Décalage variable : un sommet est attendu pour chaque valeur.",
                               location="Offset", data={"field": "Points"})
        pts.append((v.Vertexes[0].Point, value))
    return {"face": face, "points": pts, "base": float(obj.Distance), "reverse": bool(obj.Reverse)}


def _compute_variable(spec, topdata):
    face, base = spec["face"], spec["base"]
    sign = -1.0 if spec["reverse"] else 1.0
    surf = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    norm = lambda u, v: ((u - u0) / ((u1 - u0) or 1.0), (v - v0) / ((v1 - v0) or 1.0))              # noqa: E731
    anchors = []
    for point, value in spec["points"]:
        u, v = surf.parameter(point)
        anchors.append((np.array(norm(u, v)), float(value)))
    rows = []
    for i in range(_GRID):
        row = []
        for j in range(_GRID):
            u = u0 + (u1 - u0) * i / (_GRID - 1)
            v = v0 + (v1 - v0) * j / (_GRID - 1)
            q = np.array(norm(u, v))
            num, den = base / 0.49, 1.0 / 0.49                                                     # far field: the base distance
            for a, value in anchors:
                w = 1.0 / (float(np.sum((q - a) ** 2)) + 1e-12)
                num, den = num + w * value, den + w
            p = face.valueAt(u, v) + face.normalAt(u, v) * (sign * num / den)
            row.append(p)
        rows.append(row)
    bs = Part.BSplineSurface()
    bs.interpolate(rows)
    shape = bs.toShape()
    topdata.diagnostics.info("AS_OFFSET_VARIABLE_BUILT", location="Offset", data={"points": len(anchors)},
                             message_fr="Décalage variable : %d valeur(s) imposée(s)." % len(anchors))
    _journal(topdata, shape, "face")
    return shape


VariableProxy = _proxy("AdvancedOffsetVariable", "OffsetVariable", ("Face", "Shell"), _read_variable, _compute_variable)


def make_variable_offset_object(doc, name="AdvancedVariableOffset"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "SourceSurface", "Surface de base")
    _prop(obj, "App::PropertyFloat", "Distance", "Distance de base (mm)")
    _prop(obj, "App::PropertyLinkSubList", "Points", "Sommets où la valeur est imposée")
    _prop(obj, "App::PropertyFloatList", "Values", "Valeur du décalage à chaque sommet (mm)")
    _prop(obj, "App::PropertyBool", "Reverse", "Inverser la direction")
    obj.Distance, obj.Points, obj.Values, obj.Reverse = 5.0, [], [], False
    ensure_result_properties(obj)
    VariableProxy(obj)
    obj.Document.recompute()
    return obj


def _read_rough(obj):
    src = _shape(obj, "SourceSurface")
    if not src.Faces:
        raise AsInputError("AS_INPUT_INVALID", "Décalage flou : une surface est attendue.", location="Offset",
                           data={"field": "SourceSurface"})
    if abs(float(obj.Distance)) <= 1e-9:
        raise AsInputError("AS_INPUT_INVALID", "Distance nulle.", location="Offset", data={"field": "Distance"})
    if float(obj.Deviation) <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "La déviation doit être positive.", location="Offset", data={"field": "Deviation"})
    return {"src": src, "d": float(obj.Distance), "dev": float(obj.Deviation)}


def _compute_rough(spec, topdata):
    src = spec["src"]
    shell = src if src.ShapeType in ("Shell", "Solid") else Part.Shell(src.Faces)
    try:
        res = shell.makeOffsetShape(spec["d"], spec["dev"])
    except Part.OCCError as exc:
        raise AsInputError("AS_RESULT_INVALID", "Décalage flou impossible (%s)." % exc, location="Offset") from exc
    _journal(topdata, res, "face")
    return res


RoughProxy = _proxy("AdvancedOffsetRough", "OffsetRough", ("Face", "Shell", "Solid", "Compound"), _read_rough, _compute_rough)


def make_rough_offset_object(doc, name="AdvancedRoughOffset"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "SourceSurface", "Surface")
    _prop(obj, "App::PropertyFloat", "Distance", "Distance (mm)")
    _prop(obj, "App::PropertyFloat", "Deviation", "Déviation (mm)")
    obj.Distance, obj.Deviation = 5.0, 0.1
    ensure_result_properties(obj)
    RoughProxy(obj)
    obj.Document.recompute()
    return obj
