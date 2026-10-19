# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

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
from advanced_surface_services.common import execute_with_build

LOFT_EXPECTED_TYPES = ("Shell", "Solid", "Compound", "Face")


# Chemin réel de l'icône (dans Gui/Resources/icons/).
ICON_PATH = os.path.join(
    App.getResourceDir(),
    "Mod", "AdvancedSurface", "Gui", "Resources", "icons",
    "AdvancedSurface_Workbench.svg",
)


def _shape_from_object(obj):
    if obj is None or not hasattr(obj, "Shape"):
        raise ValueError("Objet sans Shape.")
    return obj.Shape


def _shape_from_linksub(link_or_sub):
    """Extrait un Part.Shape depuis un élément de PropertyLinkSubList.

    Formats acceptés :
    - (DocumentObject, [subnames]) — format PropertyLinkSubList
    - DocumentObject seul
    """
    if link_or_sub is None:
        raise ValueError("Référence vide.")

    if isinstance(link_or_sub, (tuple, list)) and len(link_or_sub) >= 1 and hasattr(link_or_sub[0], "Shape"):
        obj = link_or_sub[0]
        # Filtre les subnames vides : FreeCAD 1.1 stocke un lien "objet
        # entier" sous la forme (obj, ('',)) — un (obj, []) est silencieusement
        # ignoré à l'assignation d'une PropertyLinkSubList.
        raw_names = link_or_sub[1] if len(link_or_sub) > 1 and link_or_sub[1] else []
        names = [name for name in raw_names if name]
        shape = _shape_from_object(obj)

        if not names:
            return shape

        sub_shapes = []
        for name in names:
            sub_shapes.append(shape.getElement(name))

        if len(sub_shapes) == 1:
            return sub_shapes[0]

        return Part.Compound(sub_shapes)

    if hasattr(link_or_sub, "Shape"):
        return _shape_from_object(link_or_sub)

    raise ValueError(f"Référence de forme non supportée : {type(link_or_sub)}")


def _first_wire_from_shape(shape):
    """Retourne un Wire extrait du shape donné.

    Ordre de priorité :
    1. Shape est déjà un Wire → retour direct
    2. Shape est un Edge → Wire([edge])
    3. Shape possède des Wires → premier Wire
    4. Shape possède des Edges connectées → Part.Wire(edges)
    """
    if shape is None or shape.isNull():
        raise ValueError("Shape vide.")

    if shape.ShapeType == "Wire":
        return shape

    if shape.ShapeType == "Edge":
        return Part.Wire([shape])

    if hasattr(shape, "Wires") and shape.Wires:
        return shape.Wires[0]

    if hasattr(shape, "Edges") and shape.Edges:
        try:
            return Part.Wire(shape.Edges)
        except Exception:
            raise ValueError(
                f"Impossible de former un Wire : edges non connexes "
                f"({len(shape.Edges)} edges dans {shape.ShapeType})."
            )

    raise ValueError(f"Impossible d'extraire un Wire depuis {shape.ShapeType}.")


def _read_loft_inputs(obj):
    """Valide les sections (AsInputError), jamais de résultat partiel."""
    sections = list(getattr(obj, "Sections", []) or [])
    if len(sections) < 2:
        raise AsInputError("AS_INPUT_MISSING",
                           "Loft : au moins 2 sections requises (actuellement %d)." % len(sections),
                           location="Loft", data={"field": "Sections", "count": len(sections)})
    wires = []
    for i, section in enumerate(sections):
        try:
            wires.append(_first_wire_from_shape(_shape_from_linksub(section)))
        except Exception as exc:
            raise AsInputError("AS_INPUT_INVALID", "Section [%d] invalide : %s" % (i, exc),
                               location="Loft", data={"field": "Sections", "index": i}) from exc
    guides = []
    for i, ref in enumerate(list(getattr(obj, "Guides", []) or [])):
        try:
            guides.append(_first_wire_from_shape(_shape_from_linksub(ref)))
        except Exception as exc:
            raise AsInputError("AS_INPUT_INVALID", "Guide [%d] invalide : %s" % (i, exc),
                               location="Loft", data={"field": "Guides", "index": i}) from exc
    if guides and bool(getattr(obj, "Solid", False)):
        raise AsInputError("AS_INPUT_INVALID", "Loft guidé : l'option Solid n'est pas disponible avec des guides.",
                           location="Loft", data={"field": "Solid"})
    return {"guides": guides, "wires": wires, "solid": bool(getattr(obj, "Solid", False)),
            "ruled": bool(getattr(obj, "Ruled", False)), "closed": bool(getattr(obj, "ClosedLoft", False))}


def _compute_loft(spec, topdata):
    if spec["guides"]:
        from GuidedLoft import build_guided_loft
        result = build_guided_loft(spec["wires"], spec["guides"], topdata.diagnostics)
        op = topdata.journal.begin_op("Loft")
        ids = topdata.journal.ids
        topdata.journal.report_creation(op, [ids.next(op, "face") for _ in result.Faces], role="face")
        topdata.journal.report_creation(op, [ids.next(op, "edge") for _ in result.Edges], role="edge")
        return result
    try:
        result = Part.makeLoft(spec["wires"], spec["solid"], spec["ruled"], spec["closed"])
    except Exception as exc:
        raise AsInternalError("GSMMODELINTERNAL_ERR_2800", "Part.makeLoft a échoué : %s" % exc,
                              location="Loft") from exc
    op = topdata.journal.begin_op("Loft")
    ids = topdata.journal.ids
    topdata.journal.report_creation(op, [ids.next(op, "face") for _ in result.Faces], role="face")
    topdata.journal.report_creation(op, [ids.next(op, "edge") for _ in result.Edges], role="edge")
    return result


class LoftProxy:
    Type = "AdvancedLoft"

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        execute_with_build(obj, "Loft", LOFT_EXPECTED_TYPES, _read_loft_inputs, _compute_loft,
                           require_volume=bool(getattr(obj, "Solid", False)))

    def onChanged(self, obj, prop):
        return

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


class ViewProviderLoft:
    def __init__(self, vobj):
        vobj.Proxy = self

    def getIcon(self):
        return ICON_PATH

    def attach(self, vobj):
        self.Object = vobj.Object
        return

    def updateData(self, obj, prop):
        return

    def onChanged(self, vobj, prop):
        return

    def doubleClicked(self, vobj):
        if Gui.ActiveDocument:
            Gui.ActiveDocument.setEdit(vobj.Object.Name, 0)
            return True
        return False

    def setEdit(self, vobj, mode):
        from TaskPanelLoft import TaskPanelLoft
        show_dialog(TaskPanelLoft(vobj.Object))
        return True

    def unsetEdit(self, vobj, mode):
        Gui.Control.closeDialog()
        return True

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def make_loft_object(doc, name="AdvancedLoft"):
    if doc is None:
        return None

    obj = doc.addObject("Part::FeaturePython", name)
    obj.addProperty("App::PropertyLinkSubList", "Sections", "AdvancedSurface", "Sections du loft")
    obj.addProperty("App::PropertyBool", "Solid", "AdvancedSurface", "Créer un solide")
    obj.addProperty("App::PropertyLinkSubList", "Guides", "AdvancedSurface",
                    "Courbes guides (surface de Gordon passant par sections et guides)")
    obj.Guides = []
    obj.addProperty("App::PropertyBool", "Ruled", "AdvancedSurface", "Loft réglé (segments droits entre sections)")
    obj.addProperty("App::PropertyBool", "ClosedLoft", "AdvancedSurface", "Refermer le loft sur la première section")
    obj.Sections = []
    obj.Solid = False
    obj.Ruled = False
    obj.ClosedLoft = False
    ensure_result_properties(obj)

    LoftProxy(obj)
    if obj.ViewObject is not None:  # headless (FreeCADCmd) : pas de ViewProvider
        ViewProviderLoft(obj.ViewObject)

    try:
        obj.ViewObject.ShapeColor = (0.7, 0.85, 1.0)
        obj.ViewObject.DisplayMode = "Flat Lines"
        obj.ViewObject.Visibility = True
    except Exception:
        pass

    doc.recompute()
    return obj
