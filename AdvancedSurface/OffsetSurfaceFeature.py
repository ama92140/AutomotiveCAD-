# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Parallèle d'une surface (Offset Surface)

Crée une surface décalée d'une distance constante mesurée le long des normales.
Équivalent CATIA : Generative Shape Design → Surfaces → Offset.

Paramètres :
  SourceSurface  — face ou shell source
  Distance       — distance d'offset (mm, positif ou négatif)
  BothSides      — si True, crée les deux côtés (+D et -D) comme un compound
"""

import traceback
import os

import FreeCAD as App
import FreeCADGui as Gui
import Part

from advanced_surface_core.results import ensure_result_properties
from advanced_surface_services.common import execute_and_validate

ICON_PATH = os.path.join(
    App.getResourceDir(),
    "Mod", "AdvancedSurface", "Gui", "Resources", "icons",
    "AdvancedSurface_Workbench.svg",
)

_TOLERANCE = 1e-4


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------

def _get_source_shape(ref):
    """Extrait le Part.Shape depuis un PropertyLinkSub."""
    if ref is None:
        raise ValueError("Référence source vide.")
    if isinstance(ref, (tuple, list)) and len(ref) >= 1 and hasattr(ref[0], "Shape"):
        obj, subs = ref[0], ref[1]
        names = [subs] if isinstance(subs, str) else list(subs or [])
        names = [n for n in names if n]
        shape = obj.Shape
        if not names:
            return shape
        sub_shapes = [shape.getElement(n) for n in names]
        return sub_shapes[0] if len(sub_shapes) == 1 else Part.Compound(sub_shapes)
    if hasattr(ref, "Shape"):
        return ref.Shape
    raise ValueError(f"Référence non supportée : {type(ref)}")


def _offset_shape(src_shape, distance):
    """Applique l'offset sur le shape source."""
    # Essai direct
    try:
        result = src_shape.makeOffsetShape(distance, _TOLERANCE)
        if result is not None and not result.isNull():
            return result
    except Exception:
        pass

    # Si c'est une Face seule → wrapper en Shell d'abord
    try:
        if src_shape.ShapeType == "Face":
            shell = Part.Shell([src_shape])
        elif src_shape.Faces:
            shell = Part.Shell(src_shape.Faces)
        else:
            raise ValueError("Aucune face trouvée dans le shape source.")
        result = shell.makeOffsetShape(distance, _TOLERANCE)
        if result is not None and not result.isNull():
            return result
    except Exception as exc:
        raise RuntimeError(f"makeOffsetShape échoué : {exc}") from exc

    raise RuntimeError("makeOffsetShape → shape nulle.")


# ---------------------------------------------------------------------------
# Proxy FreeCAD
# ---------------------------------------------------------------------------

class OffsetSurfaceProxy:
    Type = "AdvancedOffsetSurface"

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        src_ref  = getattr(obj, "SourceSurface", None)
        distance = float(getattr(obj, "Distance", 10.0))
        both     = bool(getattr(obj, "BothSides", False))

        if not src_ref or (isinstance(src_ref, (tuple, list)) and not src_ref[0]):
            App.Console.PrintWarning("[AdvancedSurface] Offset : SourceSurface non défini.\n")
            obj.Shape = Part.Shape()
            execute_and_validate(obj, "Offset", ("Face", "Shell", "Solid", "Compound"), lambda: obj.Shape, require_volume=both)
            return

        try:
            src_shape = _get_source_shape(src_ref)
        except Exception as exc:
            App.Console.PrintError(f"[AdvancedSurface] Offset résolution source : {exc}\n")
            obj.Shape = Part.Shape()
            execute_and_validate(obj, "Offset", ("Face", "Shell", "Solid", "Compound"), lambda: obj.Shape, require_volume=both)
            return

        def _build_shape():
            if both:
                s1 = _offset_shape(src_shape,  distance)
                s2 = _offset_shape(src_shape, -distance)
                result = Part.Compound([s1, s2])
            else:
                result = _offset_shape(src_shape, distance)
            App.Console.PrintMessage(
                f"[AdvancedSurface] Offset ({'±' if both else ''}{distance} mm) OK.\n"
            )
            return result

        try:
            execute_and_validate(
                obj,
                "Offset",
                ("Face", "Shell", "Solid", "Compound"),
                _build_shape,
                require_volume=both,
            )
        except Exception:
            App.Console.PrintError(
                f"[AdvancedSurface] Offset échec :\n{traceback.format_exc()}\n"
            )
            obj.Shape = Part.Shape()

    def onChanged(self, obj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass


# ---------------------------------------------------------------------------
# View provider
# ---------------------------------------------------------------------------

class ViewProviderOffsetSurface:
    def __init__(self, vobj):
        vobj.Proxy = self

    def getIcon(self):
        return ICON_PATH

    def attach(self, vobj):
        self.Object = vobj.Object

    def updateData(self, obj, prop):
        pass

    def onChanged(self, vobj, prop):
        pass

    def doubleClicked(self, vobj):
        if Gui.ActiveDocument:
            from TaskPanelOffsetSurface import TaskPanelOffsetSurface
            Gui.Control.showDialog(TaskPanelOffsetSurface(vobj.Object))
            return True
        return False

    def setEdit(self, vobj, mode):
        from TaskPanelOffsetSurface import TaskPanelOffsetSurface
        Gui.Control.showDialog(TaskPanelOffsetSurface(vobj.Object))
        return True

    def unsetEdit(self, vobj, mode):
        Gui.Control.closeDialog()
        return True

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def make_offset_surface_object(doc, name="OffsetSurface"):
    if doc is None:
        return None

    obj = doc.addObject("Part::FeaturePython", name)

    G = "AdvancedSurface"
    obj.addProperty("App::PropertyLinkSub", "SourceSurface", G, "Surface / face source")
    obj.addProperty("App::PropertyFloat",   "Distance",      G, "Distance d'offset (mm)")
    obj.addProperty("App::PropertyBool",    "BothSides",     G, "Créer les deux côtés")

    obj.Distance  = 10.0
    obj.BothSides = False
    ensure_result_properties(obj)

    OffsetSurfaceProxy(obj)
    if obj.ViewObject is not None:  # headless (FreeCADCmd) : pas de ViewProvider
        ViewProviderOffsetSurface(obj.ViewObject)

    try:
        obj.ViewObject.ShapeColor  = (0.5, 0.8, 1.0)
        obj.ViewObject.DisplayMode = "Flat Lines"
        obj.ViewObject.Visibility  = True
    except Exception:
        pass

    doc.recompute()
    return obj
