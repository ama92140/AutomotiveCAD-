# -*- coding: utf-8 -*-
"""
Objet document FeaturePython : AutomotiveAdvSweep.

Stocke les paramètres du balayage avancé comme propriétés FreeCAD,
délègue la construction géométrique à AdvSweepBuilder.
"""
from __future__ import annotations

import traceback
from typing import Optional

import FreeCAD
import Part

from core.geometry.adv_sweep_builder import (
    AdvSweepBuilder,
    SweepInputs,
    ProfileType,
    ExplicitSubType,
    SegmentSubType,
    CircleSubType,
)


# ---------------------------------------------------------------------------
# Helpers extraction de shape depuis PropertyLinkSub
# ---------------------------------------------------------------------------

def _shape_from_link_sub(prop_value) -> Optional[Part.Shape]:
    """
    Extrait un Part.Shape depuis la valeur d'une App::PropertyLinkSub.
    prop_value = (obj, [subname, ...]) ou None.
    """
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
        sub = subnames[0]
        if sub:
            try:
                return shape.getElement(sub)
            except Exception:
                pass
    return shape


def _shape_from_link(prop_value) -> Optional[Part.Shape]:
    """Extrait un Part.Shape depuis la valeur d'une App::PropertyLink."""
    if prop_value is None:
        return None
    if not hasattr(prop_value, "Shape"):
        return None
    return prop_value.Shape


def _val_float(obj, name: str, fallback: float) -> float:
    try:
        v = getattr(obj, name)
        return float(v.Value) if hasattr(v, "Value") else float(v)
    except Exception:
        return fallback


# ---------------------------------------------------------------------------
# Proxy FeaturePython
# ---------------------------------------------------------------------------

class AutomotiveAdvSweep:
    """
    Proxy Python pour ``Part::FeaturePython``.
    Les références géométriques sont stockées en App::PropertyLinkSub.
    """

    AUTOMOTIVE_TYPE = "AdvSweep"

    # Listes d'enum exposées à FreeCAD
    PROFILE_TYPES    = [e.value for e in ProfileType]
    EXPLICIT_SUBTYPES = [e.value for e in ExplicitSubType]
    SEGMENT_SUBTYPES  = [e.value for e in SegmentSubType]
    CIRCLE_SUBTYPES   = [e.value for e in CircleSubType]

    def __init__(self, obj):
        obj.Proxy = self
        self._setup_properties(obj)

    # ------------------------------------------------------------------
    # Propriétés
    # ------------------------------------------------------------------

    def _setup_properties(self, obj):
        def _add(ptype, name, group, doc, default=None, enums=None):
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
                    # Ne réinitialise que si la valeur est vide / par défaut
                    if current in (None, "", 0, 0.0, []):
                        setattr(obj, name, default)
                except Exception:
                    pass

        # Identité
        _add("App::PropertyString",      "AutomotiveType", "Automotive", "",
             default=self.AUTOMOTIVE_TYPE)

        # Type de profil / sous-type
        _add("App::PropertyEnumeration", "ProfileType",    "Sweep", "Type de profil",
             enums=self.PROFILE_TYPES,    default=ProfileType.EXPLICIT.value)
        _add("App::PropertyEnumeration", "ExplicitSubType","Sweep", "Sous-type explicite",
             enums=self.EXPLICIT_SUBTYPES, default=ExplicitSubType.TWO_GUIDES.value)
        _add("App::PropertyEnumeration", "SegmentSubType", "Sweep", "Sous-type segment",
             enums=self.SEGMENT_SUBTYPES,  default=SegmentSubType.TWO_LIMITS.value)
        _add("App::PropertyEnumeration", "CircleSubType",  "Sweep", "Sous-type cercle",
             enums=self.CIRCLE_SUBTYPES,   default=CircleSubType.TWO_GUIDES_RADIUS.value)

        # Références géométriques (LinkSub = objet + sous-élément)
        _add("App::PropertyLinkSub", "Profile",      "Inputs", "Profil explicite")
        _add("App::PropertyLinkSub", "Guide1",       "Inputs", "Courbe guide principale")
        _add("App::PropertyLinkSub", "Guide2",       "Inputs", "Courbe guide secondaire")
        _add("App::PropertyLinkSub", "Guide3",       "Inputs", "Courbe guide tertiaire")
        _add("App::PropertyLinkSub", "RefSurface",   "Inputs", "Surface de référence")
        _add("App::PropertyLinkSub", "TangSurface1", "Inputs", "Surface de tangence 1")
        _add("App::PropertyLinkSub", "TangSurface2", "Inputs", "Surface de tangence 2")
        _add("App::PropertyLinkSub", "RefCurve",     "Inputs", "Courbe de référence")
        _add("App::PropertyLinkSub", "Limit1",       "Inputs", "Limite 1")
        _add("App::PropertyLinkSub", "Limit2",       "Inputs", "Limite 2")
        _add("App::PropertyLinkSub", "CenterCurve",  "Inputs", "Courbe centre")

        # Scalaires
        _add("App::PropertyVector",  "Direction",   "Params", "Direction d'extraction / dépouille")
        _add("App::PropertyAngle",   "DraftAngle",  "Params", "Angle de dépouille (°)",    default="3 deg")
        _add("App::PropertyFloat",   "Radius",      "Params", "Rayon (mm)",                default=10.0)
        _add("App::PropertyFloat",   "SegLength",   "Params", "Longueur segment (mm)",     default=50.0)
        _add("App::PropertyInteger", "NSections",   "Build",  "Nombre de sections",        default=24)
        _add("App::PropertyBool",    "MakeSolid",   "Build",  "Fermer les extrémités",     default=False)

    # ------------------------------------------------------------------
    # Execute — recompute
    # ------------------------------------------------------------------

    def execute(self, obj):
        try:
            shape = self._build_shape(obj)
            if shape is not None:
                obj.Shape = shape
        except Exception as exc:
            FreeCAD.Console.PrintWarning(
                f"[AutomotiveAdvSweep] execute: {exc}\n"
                + traceback.format_exc()
            )

    def _build_shape(self, obj) -> Optional[Part.Shape]:
        inp = SweepInputs(
            profile_type     = ProfileType(getattr(obj, "ProfileType",    ProfileType.EXPLICIT.value)),
            explicit_subtype = ExplicitSubType(getattr(obj, "ExplicitSubType", ExplicitSubType.TWO_GUIDES.value)),
            segment_subtype  = SegmentSubType(getattr(obj, "SegmentSubType",  SegmentSubType.TWO_LIMITS.value)),
            circle_subtype   = CircleSubType(getattr(obj, "CircleSubType",   CircleSubType.TWO_GUIDES_RADIUS.value)),

            profile       = _shape_from_link_sub(getattr(obj, "Profile",      None)),
            guide1        = _shape_from_link_sub(getattr(obj, "Guide1",       None)),
            guide2        = _shape_from_link_sub(getattr(obj, "Guide2",       None)),
            guide3        = _shape_from_link_sub(getattr(obj, "Guide3",       None)),
            ref_surface   = _shape_from_link_sub(getattr(obj, "RefSurface",   None)),
            tang_surface1 = _shape_from_link_sub(getattr(obj, "TangSurface1", None)),
            tang_surface2 = _shape_from_link_sub(getattr(obj, "TangSurface2", None)),
            ref_curve     = _shape_from_link_sub(getattr(obj, "RefCurve",     None)),
            limit1        = _shape_from_link_sub(getattr(obj, "Limit1",       None)),
            limit2        = _shape_from_link_sub(getattr(obj, "Limit2",       None)),
            center_curve  = _shape_from_link_sub(getattr(obj, "CenterCurve",  None)),

            direction   = getattr(obj, "Direction", None),
            draft_angle = _val_float(obj, "DraftAngle", 3.0),
            radius      = _val_float(obj, "Radius",     10.0),
            seg_length  = _val_float(obj, "SegLength",  50.0),
            n_sections  = int(getattr(obj, "NSections", 24)),
            make_solid  = bool(getattr(obj, "MakeSolid", False)),
        )
        return AdvSweepBuilder.build(inp)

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

def make_adv_sweep(name: str = "AdvSweep", params: Optional[dict] = None):
    """
    Crée un objet AutomotiveAdvSweep dans le document actif.
    `params` est un dict {prop_name: value} appliqué après création.
    Retourne l'objet FreeCAD ou None en cas d'échec.
    """
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Automotive")
    doc.openTransaction("Créer balayage avancé")
    try:
        obj = doc.addObject("Part::FeaturePython", name)
        AutomotiveAdvSweep(obj)

        if FreeCAD.GuiUp:
            try:
                from viewproviders.vp_adv_sweep import ViewProviderAdvSweep
                ViewProviderAdvSweep(obj.ViewObject)
            except Exception as exc:
                FreeCAD.Console.PrintWarning(f"[AdvSweep] ViewProvider: {exc}\n")

        if params:
            _apply_params(obj, params)

        doc.commitTransaction()
        doc.recompute()
        return obj
    except Exception as exc:
        doc.abortTransaction()
        FreeCAD.Console.PrintError(f"[Automotive] make_adv_sweep: {exc}\n")
        FreeCAD.Console.PrintError(traceback.format_exc() + "\n")
        return None


def _apply_params(obj, params: dict):
    """Applique un dict de params à l'objet après création."""
    link_sub_props = {
        "Profile", "Guide1", "Guide2", "Guide3",
        "RefSurface", "TangSurface1", "TangSurface2",
        "RefCurve", "Limit1", "Limit2", "CenterCurve",
    }
    for key, val in params.items():
        if key not in obj.PropertiesList:
            continue
        try:
            if key in link_sub_props:
                # val doit être un tuple (obj_ref, subname_or_None)
                if isinstance(val, tuple) and len(val) == 2:
                    obj_ref, sub = val
                    setattr(obj, key, (obj_ref, [sub] if sub else []))
            elif key == "Direction" and isinstance(val, (list, tuple)) and len(val) == 3:
                setattr(obj, key, FreeCAD.Vector(*val))
            elif key in ("DraftAngle",):
                setattr(obj, key, f"{float(val)} deg")
            else:
                setattr(obj, key, val)
        except Exception as exc:
            FreeCAD.Console.PrintWarning(f"[AdvSweep] _apply_params {key}: {exc}\n")
