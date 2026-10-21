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

import os

import FreeCAD as App
import FreeCADGui as Gui

try:                                                     # dialogue flottant (voir FloatingDialog) ; repli : panneau Tâches
    from FloatingDialog import show as show_dialog
except Exception:                                        # pragma: no cover - Qt indisponible
    def show_dialog(panel):
        return Gui.Control.showDialog(panel)
import Part

from advanced_surface_core.diagnostic import AsInputError, AsInternalError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_services.common import execute_with_build

ICON_PATH = os.path.join(
    App.getResourceDir(),
    "Mod", "AdvancedSurface", "Gui", "Resources", "icons",
    "AdvancedSurface_Workbench.svg",
)

OFFSET_EXPECTED_TYPES = ("Face", "Shell", "Solid", "Compound")


def _offset_tolerance(tol=None):
    """Tolérance passée à OCCT makeOffsetShape : resolution_length / 10 (1e-4 mm à l'échelle 1)."""
    return (tol or default_tolerance()).resolution_length * 0.1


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


def _offset_shape(src_shape, distance, tol=None):
    """Applique l'offset sur le shape source."""
    # Essai direct
    try:
        result = src_shape.makeOffsetShape(distance, _offset_tolerance(tol))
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
        result = shell.makeOffsetShape(distance, _offset_tolerance(tol))
        if result is not None and not result.isNull():
            return result
    except Exception as exc:
        raise RuntimeError(f"makeOffsetShape échoué : {exc}") from exc

    raise RuntimeError("makeOffsetShape → shape nulle.")


def _read_offset_inputs(obj):
    """Valide les entrées (AsInputError), jamais de résultat partiel."""
    tol = default_tolerance()
    src_ref = getattr(obj, "SourceSurface", None)
    if not src_ref or (isinstance(src_ref, (tuple, list)) and not src_ref[0]):
        raise AsInputError("AS_INPUT_MISSING", "SourceSurface non défini.",
                           location="Offset", data={"field": "SourceSurface"})
    distance = float(getattr(obj, "Distance", 10.0)) * (-1.0 if bool(getattr(obj, "Reverse", False)) else 1.0)
    if abs(distance) < tol.resolution_length:
        raise AsInputError("AS_INPUT_INVALID",
                           "Distance d'offset nulle (inférieure à la résolution %g mm)." % tol.resolution_length,
                           location="Offset", data={"field": "Distance", "value": distance})
    try:
        src_shape = _get_source_shape(src_ref)
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "Résolution de la source : %s" % exc,
                           location="Offset", data={"field": "SourceSurface"}) from exc
    deviation = float(getattr(obj, "Deviation", 0.0)) if str(getattr(obj, "Smoothing", "Aucun")) != "Aucun" else 0.0
    return {"src": src_shape, "distance": distance, "both": bool(getattr(obj, "BothSides", False)),
            "tol": tol, "deviation": deviation}


def _compute_offset(spec, topdata):
    src, distance, tol = spec["src"], spec["distance"], spec["tol"]
    if spec.get("deviation", 0.0) > 0.0:                                   # smoothing : the offset precision is the deviation
        class _Tol:
            resolution_length = spec["deviation"] * 10.0
        tol = _Tol()
    try:
        if spec["both"]:
            result = Part.Compound([_offset_shape(src, distance, tol), _offset_shape(src, -distance, tol)])
        else:
            result = _offset_shape(src, distance, tol)
    except RuntimeError as exc:
        raise AsInternalError("GSMMODELINTERNAL_ERR_2800", str(exc), location="Offset") from exc
    op = topdata.journal.begin_op("Offset")
    ids = topdata.journal.ids
    topdata.journal.report_creation(op, [ids.next(op, "face") for _ in result.Faces], role="face")
    topdata.journal.report_creation(op, [ids.next(op, "edge") for _ in result.Edges], role="edge")
    return result


# ---------------------------------------------------------------------------
# Proxy FreeCAD
# ---------------------------------------------------------------------------

class OffsetSurfaceProxy:
    Type = "AdvancedOffsetSurface"

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        execute_with_build(obj, "Offset", OFFSET_EXPECTED_TYPES, _read_offset_inputs,
                           _compute_offset, require_volume=bool(getattr(obj, "BothSides", False)))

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
            show_dialog(TaskPanelOffsetSurface(vobj.Object))
            return True
        return False

    def setEdit(self, vobj, mode):
        from TaskPanelOffsetSurface import TaskPanelOffsetSurface
        show_dialog(TaskPanelOffsetSurface(vobj.Object))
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
