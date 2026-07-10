# -*- coding: utf-8 -*-
"""
Objet document FeaturePython : AutomotiveConstructionPoint.
4 modes CATIA-like : Coordonnées, Sur courbe, Sur surface, Entre 2 points.
"""
from __future__ import annotations

import traceback
from typing import Optional

import FreeCAD
import Part

from core.geometry.construction_builder import (
    ConstructionPointBuilder,
    PointType,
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

class AutomotiveConstructionPoint:
    """
    Proxy Python pour ``Part::FeaturePython``.
    Représente un point de construction paramétrique.
    """

    AUTOMOTIVE_TYPE = "ConstructionPoint"
    POINT_TYPES = [e.value for e in PointType]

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
             "PointType", "Point", "Mode de définition du point",
             enums=self.POINT_TYPES, default=PointType.COORDINATES.value)

        # Mode Coordonnées
        _add(obj, "App::PropertyFloat", "X", "Coordinates", "Coordonnée X (mm)", default=0.0)
        _add(obj, "App::PropertyFloat", "Y", "Coordinates", "Coordonnée Y (mm)", default=0.0)
        _add(obj, "App::PropertyFloat", "Z", "Coordinates", "Coordonnée Z (mm)", default=0.0)

        # Références géométriques
        _add(obj, "App::PropertyLinkSub", "Ref1", "References",
             "Référence principale (courbe / surface / point 1)")
        _add(obj, "App::PropertyLinkSub", "Ref2", "References",
             "Référence secondaire (point 2 pour BetweenPoints)")

        # Paramètres
        _add(obj, "App::PropertyFloat", "CurveParam", "Parameters",
             "Paramètre normalisé sur la courbe [0 ; 1]", default=0.5)
        _add(obj, "App::PropertyFloat", "UParam", "Parameters",
             "Paramètre U normalisé sur la surface [0 ; 1]", default=0.5)
        _add(obj, "App::PropertyFloat", "VParam", "Parameters",
             "Paramètre V normalisé sur la surface [0 ; 1]", default=0.5)
        _add(obj, "App::PropertyFloat", "Ratio", "Parameters",
             "Ratio entre les 2 points [0 ; 1] (0 = Pt1, 1 = Pt2)", default=0.5)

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
                f"[ConstructionPoint] execute: {exc}\n{traceback.format_exc()}"
            )

    def _build_shape(self, obj) -> Optional[Part.Shape]:
        builder = ConstructionPointBuilder()
        mode = getattr(obj, "PointType", PointType.COORDINATES.value)

        if mode == PointType.COORDINATES.value:
            return builder.build_coordinates(
                _val_float(obj, "X", 0.0),
                _val_float(obj, "Y", 0.0),
                _val_float(obj, "Z", 0.0),
            )

        if mode == PointType.ON_CURVE.value:
            edge = shape_from_link_sub(getattr(obj, "Ref1", None))
            if edge is None or edge.ShapeType != "Edge":
                raise ValueError("Ref1 doit être une arête (Edge).")
            return builder.build_on_curve(edge, _val_float(obj, "CurveParam", 0.5))

        if mode == PointType.ON_SURFACE.value:
            face = shape_from_link_sub(getattr(obj, "Ref1", None))
            if face is None or face.ShapeType != "Face":
                raise ValueError("Ref1 doit être une face (Face).")
            return builder.build_on_surface(
                face,
                _val_float(obj, "UParam", 0.5),
                _val_float(obj, "VParam", 0.5),
            )

        if mode == PointType.BETWEEN_POINTS.value:
            s1 = shape_from_link_sub(getattr(obj, "Ref1", None))
            s2 = shape_from_link_sub(getattr(obj, "Ref2", None))
            p1 = point_from_shape(s1)
            p2 = point_from_shape(s2)
            if p1 is None:
                raise ValueError("Ref1 (Point 1) est requis.")
            if p2 is None:
                raise ValueError("Ref2 (Point 2) est requis.")
            return builder.build_between_points(p1, p2, _val_float(obj, "Ratio", 0.5))

        raise ValueError(f"Mode de point inconnu : {mode}")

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

# Migration pilote étape 2 : la factory passe par TransactionGuard quand le
# socle automotive_core est présent, avec repli sur le chemin historique
# (workbench installé seul, sans AutomotiveCore/).
try:
    from automotive_core.transactions import TransactionGuard as _TransactionGuard
except ImportError:
    _TransactionGuard = None


def _build_construction_point(doc, name: str, params: Optional[dict]):
    """Construction pure de l'objet — appelée SOUS transaction."""
    obj = doc.addObject("Part::FeaturePython", name)
    AutomotiveConstructionPoint(obj)

    if FreeCAD.GuiUp:
        try:
            from viewproviders.vp_construction_point import ViewProviderConstructionPoint
            ViewProviderConstructionPoint(obj.ViewObject)
        except Exception as exc:
            FreeCAD.Console.PrintWarning(f"[ConstructionPoint] ViewProvider: {exc}\n")

    if params:
        _apply_params(obj, params)
    return obj


def make_construction_point(
    name: str = "ConstructionPoint",
    params: Optional[dict] = None,
):
    """Crée un AutomotiveConstructionPoint dans le document actif.

    Comportement identique dans les deux chemins : commit + recompute en
    succès, abort + signalement + retour None en échec.
    """
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Automotive")
    if _TransactionGuard is None:
        return _make_construction_point_legacy(doc, name, params)

    obj = None
    with _TransactionGuard(doc, "Créer point de construction") as guard:
        obj = _build_construction_point(doc, name, params)
    if guard.failed:
        # L'événement est déjà émis (console + buffer) par ErrorManager.
        return None
    return obj


def _make_construction_point_legacy(doc, name: str, params: Optional[dict]):
    """Chemin historique conservé pour une installation sans automotive_core."""
    doc.openTransaction("Créer point de construction")
    try:
        obj = _build_construction_point(doc, name, params)
        doc.commitTransaction()
        doc.recompute()
        return obj
    except Exception as exc:
        doc.abortTransaction()
        FreeCAD.Console.PrintError(f"[Automotive] make_construction_point: {exc}\n")
        FreeCAD.Console.PrintError(traceback.format_exc() + "\n")
        return None


def _apply_params(obj, params: dict):
    link_sub_props = {"Ref1", "Ref2"}
    for key, val in params.items():
        if key not in obj.PropertiesList:
            continue
        try:
            if key in link_sub_props and isinstance(val, tuple) and len(val) == 2:
                obj_ref, sub = val
                setattr(obj, key, (obj_ref, [sub] if sub else []))
            else:
                setattr(obj, key, val)
        except Exception as exc:
            FreeCAD.Console.PrintWarning(
                f"[ConstructionPoint] _apply_params {key}: {exc}\n"
            )
