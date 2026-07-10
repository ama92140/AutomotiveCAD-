# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Surface de raccord (Blend Surface)

Crée une surface de continuité G0 ou G1 reliant deux courbes limites.
Équivalent CATIA : Generative Shape Design → Surfaces → Blend.

Paramètres :
  Curve1       — première courbe limite
  Support1     — surface de support de Curve1 (pour tangence G1, optionnel)
  Continuity1  — "G0" (positionnement) | "G1" (tangence)
  Curve2       — deuxième courbe limite
  Support2     — surface de support de Curve2 (pour tangence G1, optionnel)
  Continuity2  — "G0" | "G1"
  Tension      — facteur d'ampleur de la tangence (0.1 … 2.0)
  NSamples     — nombre de sections transversales

Algorithme (G1) :
  Pour chaque paire de points correspondants (P1[i], P2[i]) :
    bt1 = direction dans le plan tangent de Support1, ⊥ à Curve1, vers P2
    bt2 = direction dans le plan tangent de Support2, ⊥ à Curve2, vers P1
    Section = Bézier cubique(P1, P1+bt1·h, P2+bt2·h, P2) avec h = tension·|P2-P1|/3
  Loft des sections → surface de raccord.
"""

import traceback
import os

import FreeCAD as App
import FreeCADGui as Gui
import Part

from advanced_surface_core.results import ensure_result_properties
from advanced_surface_services.common import execute_and_validate

# Réutilisation des helpers de SweepFeature
from SweepFeature import (
    _wire_from_linksub, _shape_from_linksub,
    _sample_wire, _sample_wire_with_tangents,
    _surface_normal_at_closest, _perp_to,
)

ICON_PATH = os.path.join(
    App.getResourceDir(),
    "Mod", "AdvancedSurface", "Gui", "Resources", "icons",
    "AdvancedSurface_Workbench.svg",
)

CONTINUITY_MODES = ["G0", "G1"]


# ---------------------------------------------------------------------------
# Helpers géométriques
# ---------------------------------------------------------------------------

def _blend_tangent_dir(point, curve_tangent, support_shape, target_point):
    """Direction dans le plan tangent de support_shape au point `point`.

    Perpendiculaire à curve_tangent, orientée vers target_point.
    Retourne un vecteur unitaire.
    """
    N = _surface_normal_at_closest(support_shape, point)
    if N is None:
        d = target_point - point
        return d.normalize() if d.Length > 1e-9 else _perp_to(curve_tangent)

    T = curve_tangent.normalize()
    D = T.cross(N)
    if D.Length < 1e-9:
        D = _perp_to(T)
    else:
        D = D.normalize()

    toward = target_point - point
    if toward.Length > 1e-9 and D.dot(toward.normalize()) < 0:
        D = App.Vector(-D.x, -D.y, -D.z)

    return D


def _make_blend_section(p1, bt1, p2, bt2, tension):
    """Section de raccord : Bézier cubique de P1 vers P2 avec tangentes bt1 et bt2.

    Pôles :  CP0=P1,  CP1=P1+bt1·h,  CP2=P2+bt2·h,  CP3=P2
    h = tension * |P2-P1| / 3
    """
    dist = (p2 - p1).Length
    if dist < 1e-9:
        return None

    h = tension * dist / 3.0
    cp0 = App.Vector(p1)
    cp1 = App.Vector(p1 + bt1 * h)
    cp2 = App.Vector(p2 + bt2 * h)
    cp3 = App.Vector(p2)

    try:
        bsp = Part.BezierCurve()
        bsp.setPoles([cp0, cp1, cp2, cp3])
        return Part.Wire([bsp.toShape()])
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Exécution principale
# ---------------------------------------------------------------------------

def _execute_blend(obj):
    curve1_ref = getattr(obj, "Curve1",      None)
    curve2_ref = getattr(obj, "Curve2",      None)
    supp1_ref  = getattr(obj, "Support1",    None)
    supp2_ref  = getattr(obj, "Support2",    None)
    cont1      = getattr(obj, "Continuity1", "G1")
    cont2      = getattr(obj, "Continuity2", "G1")
    tension    = max(0.05, float(getattr(obj, "Tension",  0.5)))
    n          = max(3,    int(getattr(obj,   "NSamples", 20)))

    def _missing(name):
        App.Console.PrintWarning(
            f"[AdvancedSurface] Blend : {name} non défini.\n"
        )
        obj.Shape = Part.Shape()

    if not curve1_ref or (isinstance(curve1_ref, (tuple, list)) and not curve1_ref[0]):
        return _missing("Curve1")
    if not curve2_ref or (isinstance(curve2_ref, (tuple, list)) and not curve2_ref[0]):
        return _missing("Curve2")

    try:
        w1 = _wire_from_linksub(curve1_ref)
        w2 = _wire_from_linksub(curve2_ref)
    except Exception as exc:
        App.Console.PrintError(f"[AdvancedSurface] Blend résolution courbes : {exc}\n")
        obj.Shape = Part.Shape()
        return

    # Chargement optionnel des supports
    supp1 = supp2 = None
    if cont1 == "G1" and supp1_ref and not (isinstance(supp1_ref, (tuple, list)) and not supp1_ref[0]):
        try:
            supp1 = _shape_from_linksub(supp1_ref)
        except Exception as exc:
            # Support optionnel : la continuité dégrade en G0, mais
            # l'utilisateur doit le savoir (pas d'échec silencieux).
            App.Console.PrintWarning(
                f"[AdvancedSurface] Blend : Support1 illisible ({exc}) — "
                "tangence côté Curve1 ignorée (G0).\n"
            )
    if cont2 == "G1" and supp2_ref and not (isinstance(supp2_ref, (tuple, list)) and not supp2_ref[0]):
        try:
            supp2 = _shape_from_linksub(supp2_ref)
        except Exception as exc:
            App.Console.PrintWarning(
                f"[AdvancedSurface] Blend : Support2 illisible ({exc}) — "
                "tangence côté Curve2 ignorée (G0).\n"
            )

    try:
        pts1, tans1 = _sample_wire_with_tangents(w1, n)
        pts2, tans2 = _sample_wire_with_tangents(w2, n)

        # Alignement de l'orientation de Curve2 par rapport à Curve1
        d_same = (pts1[0] - pts2[0]).Length + (pts1[-1] - pts2[-1]).Length
        d_flip = (pts1[0] - pts2[-1]).Length + (pts1[-1] - pts2[0]).Length
        if d_flip < d_same:
            pts2  = list(reversed(pts2))
            tans2 = [App.Vector(-t.x, -t.y, -t.z) for t in reversed(tans2)]

        profiles = []
        for p1, t1, p2, t2 in zip(pts1, tans1, pts2, tans2):
            # Direction de raccord côté Curve1
            if supp1 is not None:
                bt1 = _blend_tangent_dir(p1, t1, supp1, p2)
            else:
                d = p2 - p1
                bt1 = d.normalize() if d.Length > 1e-9 else _perp_to(t1)

            # Direction de raccord côté Curve2
            if supp2 is not None:
                bt2 = _blend_tangent_dir(p2, t2, supp2, p1)
            else:
                d = p1 - p2
                bt2 = d.normalize() if d.Length > 1e-9 else _perp_to(t2)

            sec = _make_blend_section(p1, bt1, p2, bt2, tension)
            if sec is not None:
                profiles.append(sec)

        if len(profiles) < 2:
            raise RuntimeError("Moins de 2 sections valides.")

        result = Part.makeLoft(profiles, False, False, False)
        if result is None or result.isNull():
            raise RuntimeError("makeLoft → shape nulle.")

        obj.Shape = result
        App.Console.PrintMessage(
            f"[AdvancedSurface] Blend OK ({len(profiles)} sections, "
            f"cont=({cont1},{cont2})).\n"
        )

    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Blend échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


# ---------------------------------------------------------------------------
# Proxy FreeCAD
# ---------------------------------------------------------------------------

class BlendSurfaceProxy:
    Type = "AdvancedBlendSurface"

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        execute_and_validate(
            obj,
            "Blend",
            ("Shell", "Face", "Compound"),
            lambda: (_execute_blend(obj), getattr(obj, "Shape", None))[1],
        )

    def onChanged(self, obj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass


# ---------------------------------------------------------------------------
# View provider
# ---------------------------------------------------------------------------

class ViewProviderBlendSurface:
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
            from TaskPanelBlendSurface import TaskPanelBlendSurface
            Gui.Control.showDialog(TaskPanelBlendSurface(vobj.Object))
            return True
        return False

    def setEdit(self, vobj, mode):
        from TaskPanelBlendSurface import TaskPanelBlendSurface
        Gui.Control.showDialog(TaskPanelBlendSurface(vobj.Object))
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

def make_blend_surface_object(doc, name="BlendSurface"):
    if doc is None:
        return None

    obj = doc.addObject("Part::FeaturePython", name)

    G = "AdvancedSurface"
    obj.addProperty("App::PropertyLinkSub",    "Curve1",      G, "Première courbe limite")
    obj.addProperty("App::PropertyLinkSub",    "Support1",    G, "Surface support de Curve1 (tangence)")
    obj.addProperty("App::PropertyEnumeration","Continuity1", G, "Continuité côté Curve1")
    obj.addProperty("App::PropertyLinkSub",    "Curve2",      G, "Deuxième courbe limite")
    obj.addProperty("App::PropertyLinkSub",    "Support2",    G, "Surface support de Curve2 (tangence)")
    obj.addProperty("App::PropertyEnumeration","Continuity2", G, "Continuité côté Curve2")
    obj.addProperty("App::PropertyFloat",      "Tension",     G, "Ampleur de la tangence (0.1 … 2.0)")
    obj.addProperty("App::PropertyInteger",    "NSamples",    G, "Nombre de sections transversales")

    obj.Continuity1 = CONTINUITY_MODES
    obj.Continuity1 = "G1"
    obj.Continuity2 = CONTINUITY_MODES
    obj.Continuity2 = "G1"
    obj.Tension     = 0.5
    obj.NSamples    = 20
    ensure_result_properties(obj)

    BlendSurfaceProxy(obj)
    if obj.ViewObject is not None:  # headless (FreeCADCmd) : pas de ViewProvider
        ViewProviderBlendSurface(obj.ViewObject)

    try:
        obj.ViewObject.ShapeColor  = (1.0, 0.75, 0.5)
        obj.ViewObject.DisplayMode = "Flat Lines"
        obj.ViewObject.Visibility  = True
    except Exception:
        pass

    doc.recompute()
    return obj
