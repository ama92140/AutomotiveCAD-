# -*- coding: utf-8 -*-
"""
Builders géométriques OCCT/Part pour les éléments de construction (Points, Lignes).
Aucune dépendance aux objets document FreeCAD — logique pure géométrique.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

import FreeCAD
import Part


# ---------------------------------------------------------------------------
# Enums publics
# ---------------------------------------------------------------------------

class PointType(Enum):
    COORDINATES    = "Coordinates"
    ON_SURFACE     = "OnSurface"
    ON_CURVE       = "OnCurve"
    BETWEEN_POINTS = "BetweenPoints"


class LineType(Enum):
    TWO_POINTS       = "TwoPoints"
    POINT_DIRECTION  = "PointDirection"
    NORMAL_SURFACE   = "NormalSurface"
    NORMAL_PLANE     = "NormalPlane"
    EXTREMUM_CURVE   = "ExtremumCurve"
    EXTREMUM_SURFACE = "ExtremumSurface"


class AxisDirection(Enum):
    X      = "X"
    Y      = "Y"
    Z      = "Z"
    CUSTOM = "Custom"


class ExtremumKind(Enum):
    MAXIMUM = "Maximum"
    MINIMUM = "Minimum"


# ---------------------------------------------------------------------------
# Helpers partagés
# ---------------------------------------------------------------------------

def shape_from_link_sub(prop_value) -> Optional[Part.Shape]:
    """Extrait un sous-shape depuis la valeur d'une App::PropertyLinkSub."""
    if prop_value is None:
        return None
    try:
        obj, subnames = prop_value
    except (TypeError, ValueError):
        return None
    if obj is None or not hasattr(obj, "Shape"):
        return None
    shape = obj.Shape
    if subnames:
        sub = subnames[0] if isinstance(subnames, (list, tuple)) else subnames
        if sub:
            try:
                return shape.getElement(sub)
            except Exception:
                pass
    return shape


def point_from_shape(shape) -> Optional[FreeCAD.Vector]:
    """Extrait un FreeCAD.Vector depuis un sous-shape (Vertex, Edge, Face)."""
    if shape is None:
        return None
    t = shape.ShapeType
    if t == "Vertex":
        return shape.Point
    if t == "Edge":
        t_min, t_max = shape.ParameterRange
        return shape.valueAt((t_min + t_max) / 2.0)
    if t == "Face":
        try:
            return shape.CenterOfMass
        except Exception:
            bb = shape.BoundBox
            return FreeCAD.Vector(bb.Center.x, bb.Center.y, bb.Center.z)
    return None


def _make_vertex(vec: FreeCAD.Vector) -> Part.Shape:
    try:
        return Part.Point(vec).toShape()
    except Exception:
        return Part.Vertex(vec.x, vec.y, vec.z)


def _axis_to_vec(axis: str) -> FreeCAD.Vector:
    if axis == AxisDirection.X.value:
        return FreeCAD.Vector(1, 0, 0)
    if axis == AxisDirection.Y.value:
        return FreeCAD.Vector(0, 1, 0)
    return FreeCAD.Vector(0, 0, 1)


# ---------------------------------------------------------------------------
# Builder : Points
# ---------------------------------------------------------------------------

class ConstructionPointBuilder:
    """Construit des vertex Part depuis différentes définitions géométriques."""

    def build_coordinates(self, x: float, y: float, z: float) -> Part.Shape:
        return _make_vertex(FreeCAD.Vector(x, y, z))

    def build_on_curve(self, edge: Part.Shape, param: float) -> Part.Shape:
        """param : valeur normalisée [0, 1] le long de l'arête."""
        t_min, t_max = edge.ParameterRange
        t = t_min + max(0.0, min(1.0, param)) * (t_max - t_min)
        return _make_vertex(edge.valueAt(t))

    def build_on_surface(
        self, face: Part.Shape, u_norm: float, v_norm: float
    ) -> Part.Shape:
        """u_norm, v_norm : paramètres normalisés [0, 1]."""
        u_min, u_max, v_min, v_max = face.ParameterRange
        u = u_min + max(0.0, min(1.0, u_norm)) * (u_max - u_min)
        v = v_min + max(0.0, min(1.0, v_norm)) * (v_max - v_min)
        return _make_vertex(face.valueAt(u, v))

    def build_between_points(
        self, p1: FreeCAD.Vector, p2: FreeCAD.Vector, ratio: float
    ) -> Part.Shape:
        ratio = max(0.0, min(1.0, ratio))
        return _make_vertex(p1 + (p2 - p1) * ratio)


# ---------------------------------------------------------------------------
# Builder : Lignes
# ---------------------------------------------------------------------------

class ConstructionLineBuilder:
    """Construit des arêtes Part depuis différentes définitions géométriques."""

    def build_two_points(
        self, p1: FreeCAD.Vector, p2: FreeCAD.Vector
    ) -> Part.Shape:
        if (p2 - p1).Length < 1e-9:
            raise ValueError("Les deux points sont confondus.")
        return Part.makeLine(p1, p2)

    def build_point_direction(
        self,
        point: FreeCAD.Vector,
        direction: FreeCAD.Vector,
        length: float,
    ) -> Part.Shape:
        d = FreeCAD.Vector(direction)
        if d.Length < 1e-9:
            raise ValueError("Vecteur direction nul.")
        d.normalize()
        return Part.makeLine(point, point + d * length)

    def build_normal_surface(
        self,
        face: Part.Shape,
        u_norm: float,
        v_norm: float,
        length: float,
        reverse: bool = False,
    ) -> Part.Shape:
        u_min, u_max, v_min, v_max = face.ParameterRange
        u = u_min + max(0.0, min(1.0, u_norm)) * (u_max - u_min)
        v = v_min + max(0.0, min(1.0, v_norm)) * (v_max - v_min)
        pt = face.valueAt(u, v)
        normal = face.normalAt(u, v)
        if reverse:
            normal = normal * -1.0
        if normal.Length < 1e-9:
            raise ValueError("Normale nulle à la surface.")
        normal.normalize()
        return Part.makeLine(pt, pt + normal * length)

    def build_normal_plane(
        self,
        face: Part.Shape,
        point: FreeCAD.Vector,
        length: float,
        reverse: bool = False,
    ) -> Part.Shape:
        u_min, u_max, v_min, v_max = face.ParameterRange
        u = (u_min + u_max) / 2.0
        v = (v_min + v_max) / 2.0
        normal = face.normalAt(u, v)
        if reverse:
            normal = normal * -1.0
        if normal.Length < 1e-9:
            raise ValueError("Normale nulle au plan.")
        normal.normalize()
        return Part.makeLine(point, point + normal * length)

    def build_extremum_curve(
        self,
        edge: Part.Shape,
        axis: str,
        kind: str,
        length: float,
        n_samples: int = 500,
    ) -> Part.Shape:
        """Ligne tangente à la courbe en son point extrémum selon un axe global."""
        t_min, t_max = edge.ParameterRange
        dir_vec = _axis_to_vec(axis)

        best_t = t_min
        best_val: Optional[float] = None
        for i in range(n_samples + 1):
            t = t_min + i / n_samples * (t_max - t_min)
            try:
                pt = edge.valueAt(t)
            except Exception:
                continue
            val = FreeCAD.Vector(pt).dot(dir_vec)
            if best_val is None:
                best_val = val
                best_t = t
            elif kind == ExtremumKind.MAXIMUM.value and val > best_val:
                best_val = val
                best_t = t
            elif kind == ExtremumKind.MINIMUM.value and val < best_val:
                best_val = val
                best_t = t

        pt_ext = edge.valueAt(best_t)
        try:
            tangent = edge.tangentAt(best_t)
        except Exception:
            tangent = FreeCAD.Vector(1, 0, 0)
        if tangent.Length < 1e-9:
            tangent = FreeCAD.Vector(1, 0, 0)
        tangent.normalize()

        half = length / 2.0
        p_start = FreeCAD.Vector(pt_ext) - tangent * half
        p_end   = FreeCAD.Vector(pt_ext) + tangent * half
        if (p_end - p_start).Length < 1e-9:
            raise ValueError("Tangente nulle à l'extrémum.")
        return Part.makeLine(p_start, p_end)

    def build_extremum_surface(
        self,
        face: Part.Shape,
        axis: str,
        kind: str,
        length: float,
        n_u: int = 30,
        n_v: int = 30,
    ) -> Part.Shape:
        """Ligne normale à la surface en son point extrémum selon un axe global."""
        u_min, u_max, v_min, v_max = face.ParameterRange
        dir_vec = _axis_to_vec(axis)

        best_u = (u_min + u_max) / 2.0
        best_v = (v_min + v_max) / 2.0
        best_val: Optional[float] = None

        for i in range(n_u + 1):
            for j in range(n_v + 1):
                u = u_min + i / n_u * (u_max - u_min)
                v = v_min + j / n_v * (v_max - v_min)
                try:
                    pt = face.valueAt(u, v)
                except Exception:
                    continue
                val = FreeCAD.Vector(pt).dot(dir_vec)
                if best_val is None:
                    best_val = val
                    best_u, best_v = u, v
                elif kind == ExtremumKind.MAXIMUM.value and val > best_val:
                    best_val = val
                    best_u, best_v = u, v
                elif kind == ExtremumKind.MINIMUM.value and val < best_val:
                    best_val = val
                    best_u, best_v = u, v

        if best_val is None:
            raise ValueError("Impossible de trouver l'extrémum sur la surface.")

        pt_ext = face.valueAt(best_u, best_v)
        try:
            normal = face.normalAt(best_u, best_v)
        except Exception:
            normal = FreeCAD.Vector(0, 0, 1)
        if normal.Length < 1e-9:
            normal = FreeCAD.Vector(0, 0, 1)
        normal.normalize()
        p_end = FreeCAD.Vector(pt_ext) + normal * length
        return Part.makeLine(FreeCAD.Vector(pt_ext), p_end)
