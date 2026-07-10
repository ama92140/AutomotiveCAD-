# -*- coding: utf-8 -*-
"""
Objet document Python : AutomotiveAdvSurface.

Ce module expose deux cas d'usage :

1. Objet C++ pur (recommandé) :
   Si le module AutomotiveApp est disponible, ``make_adv_surface()`` crée
   directement un ``Automotive::FeatureAdvSurface`` (C++) dans le document.

2. Proxy Python de repli :
   Si AutomotiveApp n'est pas chargé (ex. : développement sans compilation),
   ``AutomotiveAdvSurfacePy`` est un proxy FeaturePython qui reproduit le
   comportement via Part (OCCT Python).

Modes de construction (cohérents avec FeatureAdvSurface.h) :
  SurfaceMode :
    0 = "Explicite"  — profil orienté par la normale de la surface de réf.
    1 = "Réglée"     — génératrices droites (ruled surface)

  RuledSubMode (mode Réglée) :
    0 = "2 Courbes"            — deux courbes directrices explicites
    1 = "Courbe + Référence"   — projection de la spine sur la surface de réf.
    2 = "Courbe + Offset"      — translation dans une direction donnée
"""
from __future__ import annotations

import traceback
from typing import Optional

import FreeCAD
import Part


# ─────────────────────────────────────────────────────────────────────────────
#  Helpers extraction shape
# ─────────────────────────────────────────────────────────────────────────────

def _shape_from_link_sub(prop_value) -> Optional[Part.Shape]:
    """Extrait Part.Shape depuis (obj, [subname])."""
    if prop_value is None:
        return None
    try:
        obj, subnames = prop_value
    except (TypeError, ValueError):
        return None
    if obj is None or not hasattr(obj, "Shape"):
        return None
    shape = obj.Shape
    if subnames and subnames[0]:
        try:
            return shape.getElement(subnames[0])
        except Exception:
            pass
    return shape


def _val_float(obj, name: str, fallback: float) -> float:
    try:
        v = getattr(obj, name)
        return float(v.Value) if hasattr(v, "Value") else float(v)
    except Exception:
        return fallback


# ─────────────────────────────────────────────────────────────────────────────
#  Proxy Python de repli (sans AutomotiveApp C++)
# ─────────────────────────────────────────────────────────────────────────────

class AutomotiveAdvSurfacePy:
    """
    Proxy Python pour Part::FeaturePython.
    Reconstruction de la surface via Part (OCCT Python).
    Utilisé uniquement si AutomotiveApp C++ n'est pas disponible.
    """

    AUTOMOTIVE_TYPE = "AdvSurface"

    SURFACE_MODES   = ["Explicite", "Réglée"]
    RULED_SUB_MODES = ["2 Courbes", "Courbe + Référence", "Courbe + Offset"]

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
                    if current in (None, "", 0, 0.0, []):
                        setattr(obj, name, default)
                except Exception:
                    pass

        # Identité
        _add("App::PropertyString", "AutomotiveType", "Automotive", "",
             default=self.AUTOMOTIVE_TYPE)

        # Modes
        _add("App::PropertyEnumeration", "SurfaceMode", "Surface",
             "Mode de construction (Explicite | Réglée)",
             enums=self.SURFACE_MODES, default="Explicite")
        _add("App::PropertyEnumeration", "RuledSubMode", "Surface",
             "Sous-mode de la surface réglée",
             enums=self.RULED_SUB_MODES, default="2 Courbes")

        # Références géométriques
        _add("App::PropertyLinkSub", "Spine",      "Inputs", "Courbe directrice (spine)")
        _add("App::PropertyLinkSub", "RefSurface", "Inputs", "Surface de référence")
        _add("App::PropertyLinkSub", "Profile",    "Inputs", "Profil explicite (optionnel)")
        _add("App::PropertyLinkSub", "Curve2",     "Inputs", "Deuxième courbe directrice")

        # Scalaires
        _add("App::PropertyVector",  "Direction",     "Params", "Direction de l'offset")
        _add("App::PropertyFloat",   "Offset",        "Params", "Amplitude offset (mm)",     default=30.0)
        _add("App::PropertyFloat",   "ProfileLength", "Params", "Longueur profil auto (mm)", default=30.0)
        _add("App::PropertyInteger", "NSections",     "Params", "Sections ThruSections",     default=20)
        _add("App::PropertyBool",    "MakeSolid",     "Build",  "Fermer les extrémités",     default=False)
        _add("App::PropertyBool",    "UseContactMode","Build",  "BRepFill_ContactOnSurface", default=False)

    # ------------------------------------------------------------------
    # Execute
    # ------------------------------------------------------------------

    def execute(self, obj):
        try:
            shape = self._build_shape(obj)
            if shape is not None:
                obj.Shape = shape
        except Exception as exc:
            FreeCAD.Console.PrintWarning(
                f"[AutomotiveAdvSurfacePy] execute: {exc}\n"
                + traceback.format_exc()
            )

    def _build_shape(self, obj) -> Optional[Part.Shape]:
        mode = getattr(obj, "SurfaceMode", "Explicite")

        if mode == "Explicite":
            return self._build_explicit(obj)
        elif mode == "Réglée":
            return self._build_ruled(obj)
        return None

    # ------------------------------------------------------------------
    # Surface explicite (Python — fallback sans C++)
    # ------------------------------------------------------------------

    def _build_explicit(self, obj) -> Optional[Part.Shape]:
        """
        Construction Python de la surface explicite.
        Stratégie : ThruSections via Part.makeLoft ou Part API.

        Pour chaque point de la spine discrétisée :
          - projection sur la surface de référence → normale N
          - création d'un segment wire centré en P le long de N
        Loft à travers toutes les sections.
        """
        spine_shape = _shape_from_link_sub(getattr(obj, "Spine", None))
        ref_shape   = _shape_from_link_sub(getattr(obj, "RefSurface", None))
        profile     = _shape_from_link_sub(getattr(obj, "Profile", None))

        if spine_shape is None:
            FreeCAD.Console.PrintWarning("[AdvSurface] Spine manquante\n")
            return None
        if ref_shape is None:
            FreeCAD.Console.PrintWarning("[AdvSurface] RefSurface manquante\n")
            return None

        n_sec       = int(getattr(obj, "NSections",    20))
        prof_len    = _val_float(obj, "ProfileLength", 30.0)
        make_solid  = bool(getattr(obj, "MakeSolid",   False))

        # Extraire une arête de la spine
        spine_edge = None
        if hasattr(spine_shape, "ShapeType"):
            if spine_shape.ShapeType == "Edge":
                spine_edge = spine_shape
            else:
                edges = spine_shape.Edges
                if edges:
                    spine_edge = edges[0]
        if spine_edge is None:
            FreeCAD.Console.PrintWarning("[AdvSurface] Aucune arête dans la spine\n")
            return None

        # Extraire la première face de la surface de référence
        ref_face = None
        if hasattr(ref_shape, "ShapeType"):
            if ref_shape.ShapeType == "Face":
                ref_face = ref_shape
            else:
                faces = ref_shape.Faces
                if faces:
                    ref_face = faces[0]
        if ref_face is None:
            FreeCAD.Console.PrintWarning("[AdvSurface] Aucune face dans refSurface\n")
            return None

        import math

        sections = []
        u0 = spine_edge.FirstParameter
        u1 = spine_edge.LastParameter
        n  = max(2, n_sec)

        for i in range(n + 1):
            t = u0 + (u1 - u0) * i / n
            try:
                P, dC = spine_edge.tangentAt(t), None

                # tangentAt retourne un vecteur, valueAt retourne un vecteur
                point  = spine_edge.valueAt(t)
                tang   = spine_edge.tangentAt(t)
                tang_len = tang.Length
                if tang_len < 1e-12:
                    continue
                tang = tang.normalize()

                # Projection sur la surface de référence
                uv   = ref_face.Surface.parameter(point)
                nrm  = ref_face.normalAt(uv[0], uv[1])
                if nrm.Length < 1e-12:
                    nrm = FreeCAD.Vector(0, 0, 1)
                else:
                    nrm = nrm.normalize()

                half = prof_len * 0.5
                p0 = point + nrm * (-half)
                p1 = point + nrm * half

                # Section wire = segment entre p0 et p1
                seg   = Part.makeLine(p0, p1)
                wire  = Part.Wire([seg])
                sections.append(wire)

            except Exception:
                continue

        if len(sections) < 2:
            FreeCAD.Console.PrintWarning(
                f"[AdvSurface] Seulement {len(sections)} sections valides\n")
            return None

        # Loft à travers les sections
        try:
            shell = Part.makeLoft(sections, make_solid, False, False)
            return shell
        except Exception as exc:
            FreeCAD.Console.PrintWarning(f"[AdvSurface] makeLoft échoué: {exc}\n")
            return None

    # ------------------------------------------------------------------
    # Surface réglée (Python — fallback sans C++)
    # ------------------------------------------------------------------

    def _build_ruled(self, obj) -> Optional[Part.Shape]:
        """Construction Python de la surface réglée."""
        sub_mode = getattr(obj, "RuledSubMode", "2 Courbes")

        if sub_mode == "2 Courbes":
            c1 = _shape_from_link_sub(getattr(obj, "Spine",  None))
            c2 = _shape_from_link_sub(getattr(obj, "Curve2", None))
            if c1 is None or c2 is None:
                FreeCAD.Console.PrintWarning("[AdvSurface] 2 Courbes : courbe manquante\n")
                return None
            try:
                return Part.makeRuledSurface(c1, c2)
            except Exception as exc:
                FreeCAD.Console.PrintWarning(f"[AdvSurface] makeRuledSurface: {exc}\n")
                return None

        elif sub_mode == "Courbe + Référence":
            c1  = _shape_from_link_sub(getattr(obj, "Spine",      None))
            ref = _shape_from_link_sub(getattr(obj, "RefSurface", None))
            if c1 is None or ref is None:
                FreeCAD.Console.PrintWarning("[AdvSurface] Courbe+Réf : entrée manquante\n")
                return None
            try:
                # Projection normale sur la surface de référence
                c2 = c1.makeParallelProjection(ref, FreeCAD.Vector(0, 0, 1))
                return Part.makeRuledSurface(c1, c2)
            except Exception as exc:
                FreeCAD.Console.PrintWarning(
                    f"[AdvSurface] Projection+RuledSurface: {exc}\n")
                return None

        elif sub_mode == "Courbe + Offset":
            c1  = _shape_from_link_sub(getattr(obj, "Spine", None))
            if c1 is None:
                FreeCAD.Console.PrintWarning("[AdvSurface] Courbe+Offset : spine manquante\n")
                return None
            direction = getattr(obj, "Direction", FreeCAD.Vector(0, 0, 1))
            if isinstance(direction, FreeCAD.Vector):
                d = direction
            else:
                d = FreeCAD.Vector(0, 0, 1)
            offset = _val_float(obj, "Offset", 30.0)
            try:
                c2 = c1.copy()
                c2.translate(d.normalize() * offset)
                return Part.makeRuledSurface(c1, c2)
            except Exception as exc:
                FreeCAD.Console.PrintWarning(f"[AdvSurface] Offset+RuledSurface: {exc}\n")
                return None

        FreeCAD.Console.PrintWarning(f"[AdvSurface] Sous-mode inconnu : {sub_mode}\n")
        return None

    # ------------------------------------------------------------------
    # Sérialisation
    # ------------------------------------------------------------------

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


# ─────────────────────────────────────────────────────────────────────────────
#  Factory — crée l'objet dans le document actif
# ─────────────────────────────────────────────────────────────────────────────

def make_adv_surface(name: str = "AdvSurface",
                     params: Optional[dict] = None) -> Optional[object]:
    """
    Crée un objet AdvSurface dans le document actif.

    Priorité :
    1. Automotive::FeatureAdvSurface C++ (si AutomotiveApp disponible).
    2. Part::FeaturePython + proxy Python (repli).

    `params` est un dict {prop_name: value} appliqué après création.
    """
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Automotive")
    doc.openTransaction("Créer surface avancée")
    try:
        obj = _try_create_cpp(doc, name)

        if obj is None:
            # Repli Python
            obj = doc.addObject("Part::FeaturePython", name)
            AutomotiveAdvSurfacePy(obj)

        if FreeCAD.GuiUp:
            _attach_view_provider(obj)

        if params:
            _apply_params(obj, params)

        doc.commitTransaction()
        doc.recompute()
        return obj

    except Exception as exc:
        doc.abortTransaction()
        FreeCAD.Console.PrintError(f"[Automotive] make_adv_surface: {exc}\n")
        FreeCAD.Console.PrintError(traceback.format_exc() + "\n")
        return None


def _try_create_cpp(doc, name: str):
    """Tente de créer un Automotive::FeatureAdvSurface C++."""
    try:
        import AutomotiveApp  # noqa: F401 (enregistrement des types)
        return doc.addObject("Automotive::FeatureAdvSurface", name)
    except Exception:
        return None


def _attach_view_provider(obj):
    try:
        from viewproviders.vp_adv_surface import ViewProviderAdvSurface
        ViewProviderAdvSurface(obj.ViewObject)
    except Exception as exc:
        FreeCAD.Console.PrintWarning(f"[AdvSurface] ViewProvider: {exc}\n")


def _apply_params(obj, params: dict):
    """Applique un dict de params à l'objet après création."""
    link_sub_props = {"Spine", "RefSurface", "Profile", "Curve2"}
    for key, val in params.items():
        if key not in obj.PropertiesList:
            continue
        try:
            if key in link_sub_props:
                if isinstance(val, tuple) and len(val) == 2:
                    obj_ref, sub = val
                    setattr(obj, key, (obj_ref, [sub] if sub else []))
            elif key == "Direction" and isinstance(val, (list, tuple)) and len(val) == 3:
                setattr(obj, key, FreeCAD.Vector(*val))
            else:
                setattr(obj, key, val)
        except Exception as exc:
            FreeCAD.Console.PrintWarning(f"[AdvSurface] _apply_params {key}: {exc}\n")
