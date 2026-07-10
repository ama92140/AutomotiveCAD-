# -*- coding: utf-8 -*-
"""
Objet document FeaturePython : AutomotiveConstructionLine.
6 modes CATIA-like : 2 points, point+direction, normale surface,
normale plan, extrémum courbe, extrémum surface.
"""
from __future__ import annotations

import traceback
from typing import Optional

import FreeCAD
import Part

from core.geometry.construction_builder import (
    ConstructionLineBuilder,
    LineType,
    AxisDirection,
    ExtremumKind,
    shape_from_link_sub,
    point_from_shape,
)


# ---------------------------------------------------------------------------
# Helpers internes
# ---------------------------------------------------------------------------

def _add(obj, ptype: str, name: str, group: str, doc: str,
         default=None, enums=None):
    if name not in obj.PropertiesList:
        obj.addProperty(ptype, name, group, doc)
    if enums is not None:
        try:
            setattr(obj, name, enums)
        except Exception:
            pass
    if default is not None:
        try:
            current = getattr(obj, name, None)
            if current in (None, "", 0, 0.0, []):
                setattr(obj, name, default)
        except Exception:
            pass


def _val_float(obj, name: str, fallback: float) -> float:
    try:
        v = getattr(obj, name)
        return float(v.Value) if hasattr(v, "Value") else float(v)
    except Exception:
        return fallback


# ---------------------------------------------------------------------------
# Proxy FeaturePython
# ---------------------------------------------------------------------------

class AutomotiveConstructionLine:
    """
    Proxy Python pour ``Part::FeaturePython``.
    Représente une ligne de construction paramétrique.
    """

    AUTOMOTIVE_TYPE = "ConstructionLine"
    LINE_TYPES    = [e.value for e in LineType]
    AXIS_DIRS     = [e.value for e in AxisDirection]
    AXIS_DIRS_XYZ = [AxisDirection.X.value, AxisDirection.Y.value, AxisDirection.Z.value]
    EXTREM_KINDS  = [e.value for e in ExtremumKind]

    def __init__(self, obj):
        obj.Proxy = self
        self._setup_properties(obj)

    # ------------------------------------------------------------------
    # Propriétés
    # ------------------------------------------------------------------

    def _setup_properties(self, obj):
        _add(obj, "App::PropertyString",
             "AutomotiveType", "Automotive", "",
             default=self.AUTOMOTIVE_TYPE)

        _add(obj, "App::PropertyEnumeration",
             "LineType", "Line", "Mode de définition de la ligne",
             enums=self.LINE_TYPES, default=LineType.TWO_POINTS.value)

        # --- Références géométriques ---
        _add(obj, "App::PropertyLinkSub", "Point1",     "References", "Premier point")
        _add(obj, "App::PropertyLinkSub", "Point2",     "References", "Second point")
        _add(obj, "App::PropertyLinkSub", "PointRef",   "References",
             "Point de référence (PointDirection / NormalPlane)")
        _add(obj, "App::PropertyLinkSub", "SurfaceRef", "References",
             "Surface de référence (NormalSurface / ExtremumSurface)")
        _add(obj, "App::PropertyLinkSub", "PlaneRef",   "References",
             "Plan de référence (NormalPlane)")
        _add(obj, "App::PropertyLinkSub", "CurveRef",   "References",
             "Courbe de référence (ExtremumCurve)")

        # --- Paramètres scalaires ---
        _add(obj, "App::PropertyVector",
             "Direction", "Parameters",
             "Vecteur direction (mode Custom)",
             default=FreeCAD.Vector(1, 0, 0))

        _add(obj, "App::PropertyEnumeration",
             "DirectionAxis", "Parameters",
             "Axe de direction (X/Y/Z ou Custom pour vecteur libre)",
             enums=self.AXIS_DIRS, default=AxisDirection.Z.value)

        _add(obj, "App::PropertyFloat",
             "Length", "Parameters",
             "Longueur de la ligne (mm)", default=100.0)

        _add(obj, "App::PropertyBool",
             "Reverse", "Parameters",
             "Inverser la direction de la normale", default=False)

        _add(obj, "App::PropertyFloat",
             "UParam", "Parameters",
             "Paramètre U normalisé sur la surface [0 ; 1]", default=0.5)

        _add(obj, "App::PropertyFloat",
             "VParam", "Parameters",
             "Paramètre V normalisé sur la surface [0 ; 1]", default=0.5)

        _add(obj, "App::PropertyEnumeration",
             "ExtremumKind", "Parameters",
             "Type d'extrémum",
             enums=self.EXTREM_KINDS, default=ExtremumKind.MAXIMUM.value)

    # ------------------------------------------------------------------
    # Recompute
    # ------------------------------------------------------------------

    def execute(self, obj):
        try:
            shape = self._build_shape(obj)
            if shape is not None:
                obj.Shape = shape
        except Exception as exc:
            FreeCAD.Console.PrintWarning(
                f"[ConstructionLine] execute: {exc}\n{traceback.format_exc()}"
            )

    def _build_shape(self, obj) -> Optional[Part.Shape]:
        builder = ConstructionLineBuilder()
        mode    = getattr(obj, "LineType",     LineType.TWO_POINTS.value)
        length  = _val_float(obj, "Length",    100.0)
        u_norm  = _val_float(obj, "UParam",    0.5)
        v_norm  = _val_float(obj, "VParam",    0.5)
        reverse = bool(getattr(obj, "Reverse", False))
        axis    = getattr(obj, "DirectionAxis", AxisDirection.Z.value)
        exkind  = getattr(obj, "ExtremumKind", ExtremumKind.MAXIMUM.value)

        if mode == LineType.TWO_POINTS.value:
            s1 = shape_from_link_sub(getattr(obj, "Point1", None))
            s2 = shape_from_link_sub(getattr(obj, "Point2", None))
            p1 = point_from_shape(s1)
            p2 = point_from_shape(s2)
            if p1 is None:
                raise ValueError("Point1 est requis.")
            if p2 is None:
                raise ValueError("Point2 est requis.")
            return builder.build_two_points(p1, p2)

        if mode == LineType.POINT_DIRECTION.value:
            sr = shape_from_link_sub(getattr(obj, "PointRef", None))
            pt = point_from_shape(sr)
            if pt is None:
                raise ValueError("PointRef est requis.")
            if axis == AxisDirection.CUSTOM.value:
                d = getattr(obj, "Direction", FreeCAD.Vector(1, 0, 0))
                direction = FreeCAD.Vector(d)
            else:
                from core.geometry.construction_builder import _axis_to_vec
                direction = _axis_to_vec(axis)
            return builder.build_point_direction(pt, direction, length)

        if mode == LineType.NORMAL_SURFACE.value:
            face = shape_from_link_sub(getattr(obj, "SurfaceRef", None))
            if face is None or face.ShapeType != "Face":
                raise ValueError("SurfaceRef doit être une face.")
            return builder.build_normal_surface(face, u_norm, v_norm, length, reverse)

        if mode == LineType.NORMAL_PLANE.value:
            face = shape_from_link_sub(getattr(obj, "PlaneRef", None))
            if face is None or face.ShapeType != "Face":
                raise ValueError("PlaneRef doit être une face plane.")
            sr = shape_from_link_sub(getattr(obj, "PointRef", None))
            pt = point_from_shape(sr)
            if pt is None:
                raise ValueError("PointRef est requis.")
            return builder.build_normal_plane(face, pt, length, reverse)

        if mode == LineType.EXTREMUM_CURVE.value:
            edge = shape_from_link_sub(getattr(obj, "CurveRef", None))
            if edge is None or edge.ShapeType != "Edge":
                raise ValueError("CurveRef doit être une arête.")
            return builder.build_extremum_curve(edge, axis, exkind, length)

        if mode == LineType.EXTREMUM_SURFACE.value:
            face = shape_from_link_sub(getattr(obj, "SurfaceRef", None))
            if face is None or face.ShapeType != "Face":
                raise ValueError("SurfaceRef doit être une face.")
            return builder.build_extremum_surface(face, axis, exkind, length)

        raise ValueError(f"Mode de ligne inconnu : {mode}")

    # ------------------------------------------------------------------
    # Sérialisation
    # ------------------------------------------------------------------

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def make_construction_line(
    name: str = "ConstructionLine",
    params: Optional[dict] = None,
):
    """Crée un AutomotiveConstructionLine dans le document actif."""
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Automotive")
    doc.openTransaction("Créer ligne de construction")
    try:
        obj = doc.addObject("Part::FeaturePython", name)
        AutomotiveConstructionLine(obj)

        if FreeCAD.GuiUp:
            try:
                from viewproviders.vp_construction_line import ViewProviderConstructionLine
                ViewProviderConstructionLine(obj.ViewObject)
            except Exception as exc:
                FreeCAD.Console.PrintWarning(f"[ConstructionLine] ViewProvider: {exc}\n")

        if params:
            _apply_params(obj, params)

        doc.commitTransaction()
        doc.recompute()
        return obj
    except Exception as exc:
        doc.abortTransaction()
        FreeCAD.Console.PrintError(f"[Automotive] make_construction_line: {exc}\n")
        FreeCAD.Console.PrintError(traceback.format_exc() + "\n")
        return None


def _apply_params(obj, params: dict):
    link_sub_props = {"Point1", "Point2", "PointRef", "SurfaceRef", "PlaneRef", "CurveRef"}
    for key, val in params.items():
        if key not in obj.PropertiesList:
            continue
        try:
            if key in link_sub_props and isinstance(val, tuple) and len(val) == 2:
                obj_ref, sub = val
                setattr(obj, key, (obj_ref, [sub] if sub else []))
            elif key == "Direction" and isinstance(val, (list, tuple)) and len(val) == 3:
                setattr(obj, key, FreeCAD.Vector(*val))
            else:
                setattr(obj, key, val)
        except Exception as exc:
            FreeCAD.Console.PrintWarning(
                f"[ConstructionLine] _apply_params {key}: {exc}\n"
            )
