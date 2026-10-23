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

import os

import FreeCAD as App
import FreeCADGui as Gui

try:                                                     # dialogue flottant (voir FloatingDialog) ; repli : panneau Tâches
    from FloatingDialog import show as show_dialog
except Exception:                                        # pragma: no cover - Qt indisponible
    def show_dialog(panel):
        return Gui.Control.showDialog(panel)
import Part

import numpy as np

from advanced_surface_core.blendkit import blend_section_g2, curvature_vector
from advanced_surface_core.diagnostic import AsInputError, AsInternalError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_services.common import execute_with_build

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

CONTINUITY_MODES = ["G0", "G1", "G2"]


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


def _nearest_face(support_shape, point):
    """(face, distance) of the support face nearest to ``point`` (None when the support has no face)."""
    best = None
    pv = App.Vector(point)
    for face in (support_shape.Faces if support_shape.ShapeType != "Face" else [support_shape]):
        try:
            dist = face.distToShape(Part.Vertex(pv))[0]
        except Exception:
            continue
        if best is None or dist < best[1]:
            best = (face, dist)
    return best


def _departure_dir(point, curve_tangent, support_shape, target_point, reverse=False):
    """Direction in which the blend leaves ``support_shape`` at ``point``: tangent to the support, perpendicular to the
    curve, going away from the support when the curve is on its boundary (CATIA extends the support), else towards the
    other curve. ``reverse`` is the « Inverser » button."""
    D = _blend_tangent_dir(point, curve_tangent, support_shape, target_point)
    found = _nearest_face(support_shape, point)
    if found is not None:
        face, _dist = found
        diag = max(face.BoundBox.DiagonalLength, 1e-6)
        try:
            edges = [e for e in face.Edges if not e.isSeam(face)]                      # a seam is not a real boundary
            on_boundary = bool(edges) and min(Part.Vertex(App.Vector(point)).distToShape(e)[0] for e in edges) < 1e-3 * diag
        except Exception:
            on_boundary = False
        if on_boundary:
            try:
                u, v = face.Surface.parameter(App.Vector(point) + D * (0.01 * diag))
                u0, u1, v0, v1 = face.ParameterRange
                eps = 1e-9 * max(1.0, abs(u1 - u0), abs(v1 - v0))
                if u0 - eps <= u <= u1 + eps and v0 - eps <= v <= v1 + eps:          # that way is into the support: flip
                    D = App.Vector(-D.x, -D.y, -D.z)
            except Exception:
                pass
    return App.Vector(-D.x, -D.y, -D.z) if reverse else D


def departure_arrow(obj, side):
    """(point, direction, length) of the blend departure arrow of ``side`` (1 or 2) for the 3D view; None when unreadable."""
    try:
        spec = _read_blend_inputs(obj)
        w1, w2 = spec["w1"], spec["w2"]
        pts1, tans1 = _sample_wire_with_tangents(w1, 9)
        pts2, tans2 = _sample_wire_with_tangents(w2, 9)
        if (pts1[0] - pts2[0]).Length + (pts1[-1] - pts2[-1]).Length > (pts1[0] - pts2[-1]).Length + (pts1[-1] - pts2[0]).Length:
            pts2 = list(reversed(pts2))
            tans2 = [App.Vector(-t.x, -t.y, -t.z) for t in reversed(tans2)]
        mid = len(pts1) // 2
        p, t, other = (pts1[mid], tans1[mid], pts2[mid]) if side == 1 else (pts2[mid], tans2[mid], pts1[mid])
        support = spec["supp%d" % side]
        if support is None:
            d = other - p
            d.normalize()
        else:
            d = _departure_dir(p, t, support, other, spec["rev%d" % side])
        return p, d, max(1e-3, 0.25 * (pts1[mid] - pts2[mid]).Length)
    except Exception:
        return None


def _support_curvature_vector(support_shape, point, direction):
    """Curvature vector of the support's normal section at the face point closest to ``point`` along ``direction``.

    Returns None when the support cannot provide curvature (no face, parameters or derivatives unavailable)."""
    pv = App.Vector(point)
    best = None
    for face in (support_shape.Faces if support_shape.ShapeType != "Face" else [support_shape]):
        try:
            dist, pairs, _ = face.distToShape(Part.Vertex(pv))
            if best is None or dist < best[0]:
                best = (dist, face, pairs[0][0])
        except Exception:
            continue
    if best is None:
        return None
    _, face, closest = best
    try:
        surf = face.Surface
        u, v = surf.parameter(closest)
        kmax, kmin = surf.curvature(u, v, "Max"), surf.curvature(u, v, "Min")
        dmax, _dmin = surf.curvatureDirections(u, v)
        n = surf.normal(u, v)
        vec = curvature_vector(kmax, kmin, [dmax.x, dmax.y, dmax.z], [n.x, n.y, n.z], [direction.x, direction.y, direction.z])
        return App.Vector(float(vec[0]), float(vec[1]), float(vec[2]))
    except Exception:
        return None


def _make_g2_section(p1, bt1, k1, p2, bt2, k2, tension, tol=None):
    """Quintic section matching tangent and curvature vector of both supports (None on coincident points)."""
    tol = tol or default_tolerance()
    if (p2 - p1).Length < tol.resolution_length:
        return None
    arr = lambda v: np.array([v.x, v.y, v.z], float)                           # noqa: E731
    bez = blend_section_g2(arr(p1), arr(bt1), arr(k1), arr(p2), arr(bt2), arr(k2), tension, tol)
    bsp = Part.BezierCurve()
    bsp.setPoles([App.Vector(*map(float, q)) for q in bez.poles])
    return Part.Wire([bsp.toShape()])


def _make_blend_section(p1, bt1, p2, bt2, tension, tol=None):
    """Section de raccord : Bézier cubique de P1 vers P2 avec tangentes bt1 et bt2.

    Pôles :  CP0=P1,  CP1=P1+bt1·h,  CP2=P2+bt2·h,  CP3=P2
    h = tension * |P2-P1| / 3
    """
    tol = tol or default_tolerance()
    dist = (p2 - p1).Length
    if dist < tol.resolution_length:      # coincident points => no section (CGM resolution)
        return None

    t1, t2 = tension if isinstance(tension, (tuple, list)) else (tension, tension)
    cp0 = App.Vector(p1)
    cp1 = App.Vector(p1 + bt1 * (t1 * dist / 3.0))
    cp2 = App.Vector(p2 + bt2 * (t2 * dist / 3.0))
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

def _is_unset(ref):
    return not ref or (isinstance(ref, (tuple, list)) and not ref[0])


def _read_blend_inputs(obj):
    """Validate and resolve the inputs (raises AsInputError, never returns partial data)."""
    tol = default_tolerance()
    spec = {
        "cont1": getattr(obj, "Continuity1", "G1"),
        "cont2": getattr(obj, "Continuity2", "G1"),
        "tension": max(0.05, float(getattr(obj, "Tension", 0.5))),
        "tensions": (max(0.05, float(getattr(obj, "Tension1", getattr(obj, "Tension", 0.5)))),
                     max(0.05, float(getattr(obj, "Tension2", getattr(obj, "Tension", 0.5))))),
        "rev1": bool(getattr(obj, "Reverse1", False)), "rev2": bool(getattr(obj, "Reverse2", False)),
        "trim1": bool(getattr(obj, "TrimSupport1", False)), "trim2": bool(getattr(obj, "TrimSupport2", False)),
        "unapplied": [label for flag, label in ((bool(getattr(obj, "AngularCorrection", False)), "Correction angulaire"),
                                                (bool(getattr(obj, "GuideDeviation", False)), "Déviation"))
                      if flag],
        "n": max(3, int(getattr(obj, "NSamples", 20))),
        "tol": tol,
        "support_warnings": [],
    }
    for name in ("Curve1", "Curve2"):
        if _is_unset(getattr(obj, name, None)):
            raise AsInputError("AS_INPUT_MISSING", "%s non défini." % name,
                               location="Blend", data={"field": name})
    try:
        spec["w1"] = _wire_from_linksub(obj.Curve1)
        spec["w2"] = _wire_from_linksub(obj.Curve2)
    except Exception as exc:
        raise AsInputError("AS_INPUT_INVALID", "Résolution des courbes : %s" % exc,
                           location="Blend") from exc

    # Optional supports: an unreadable support degrades the continuity to G0, and
    # the user must know it (typed warning, not a silent fallback).
    for idx, (cont, name) in enumerate(((spec["cont1"], "Support1"), (spec["cont2"], "Support2")), 1):
        ref = getattr(obj, name, None)
        spec["supp%d" % idx] = None
        if cont in ("G1", "G2") and not _is_unset(ref):
            try:
                spec["supp%d" % idx] = _shape_from_linksub(ref)
            except Exception as exc:
                spec["support_warnings"].append((name, str(exc)))
    return spec


def _compute_blend(spec, topdata):
    """Build the blend surface; fills the journal with the created faces/edges."""
    tol = spec["tol"]
    for name, why in spec["support_warnings"]:
        topdata.diagnostics.warning(
            "AS_SUPPORT_UNREADABLE", location="Blend",
            message_fr="%s illisible (%s) : tangence ignorée (G0)." % (name, why),
            data={"field": name})
    w1, w2, supp1, supp2 = spec["w1"], spec["w2"], spec["supp1"], spec["supp2"]
    tension, n = spec["tensions"], spec["n"]
    for label in spec["unapplied"]:
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Blend",
                                    message_fr="Raccord : « %s » n'est pas appliqué par ce calcul." % label)

    pts1, tans1 = _sample_wire_with_tangents(w1, n)
    pts2, tans2 = _sample_wire_with_tangents(w2, n)

    # Alignement de l'orientation de Curve2 par rapport à Curve1
    d_same = (pts1[0] - pts2[0]).Length + (pts1[-1] - pts2[-1]).Length
    d_flip = (pts1[0] - pts2[-1]).Length + (pts1[-1] - pts2[0]).Length
    if d_flip < d_same:
        pts2 = list(reversed(pts2))
        tans2 = [App.Vector(-t.x, -t.y, -t.z) for t in reversed(tans2)]

    g2 = spec["cont1"] == "G2" and spec["cont2"] == "G2"
    if "G2" in (spec["cont1"], spec["cont2"]) and not g2:
        topdata.diagnostics.warning(
            "AS_CONTINUITY_DOWNGRADED", location="Blend",
            message_fr="G2 demandée d'un seul côté : les deux côtés sont raccordés en G1 (la section quintique "
                       "exige deux contraintes de courbure).")
    if g2 and (supp1 is None or supp2 is None):
        topdata.diagnostics.warning(
            "AS_CONTINUITY_DOWNGRADED", location="Blend",
            message_fr="G2 demandée sans support sur chaque côté : dégradée en G1/G0.")
        g2 = False
    ends = []
    for p1, t1, p2, t2 in zip(pts1, tans1, pts2, tans2):
        # Direction de raccord côté Curve1
        if supp1 is not None:
            bt1 = _departure_dir(p1, t1, supp1, p2, spec["rev1"])
        else:
            d = p2 - p1
            bt1 = d.normalize() if d.Length > 1e-9 else _perp_to(t1)

        # Direction de raccord côté Curve2
        if supp2 is not None:
            bt2 = _departure_dir(p2, t2, supp2, p1, spec["rev2"])
        else:
            d = p1 - p2
            bt2 = d.normalize() if d.Length > 1e-9 else _perp_to(t2)
        ends.append((p1, bt1, p2, bt2))

    curvatures = None
    if g2:
        curvatures = [(_support_curvature_vector(supp1, p1, bt1), _support_curvature_vector(supp2, p2, bt2))
                      for p1, bt1, p2, bt2 in ends]
        if any(k1 is None or k2 is None for k1, k2 in curvatures):
            topdata.diagnostics.warning(
                "AS_CONTINUITY_DOWNGRADED", location="Blend",
                message_fr="Courbure du support illisible : toutes les sections sont construites en G1.")
            curvatures = None

    profiles = []
    for i, (p1, bt1, p2, bt2) in enumerate(ends):
        if curvatures is not None:
            sec = _make_g2_section(p1, bt1, curvatures[i][0], p2, bt2, curvatures[i][1], sum(tension) / 2.0, tol)
        else:
            sec = _make_blend_section(p1, bt1, p2, bt2, tension, tol)
        if sec is not None:
            profiles.append(sec)

    if len(profiles) < 2:
        raise AsInputError("AS_SECTIONS_INSUFFICIENT", location="Blend",
                           data={"valid_sections": len(profiles)})

    result = Part.makeLoft(profiles, False, False, False)
    if result is None or result.isNull():
        raise AsInternalError("GSMMODELINTERNAL_ERR_2800", "makeLoft : shape nulle.", location="Blend")

    if spec["trim1"] or spec["trim2"]:                       # « Découpe et assemblage » : the supports are sewn to the blend
        from HybridOps import _assemble
        parts = [result]
        for flag, support in ((spec["trim1"], supp1), (spec["trim2"], supp2)):
            if flag and support is not None:
                parts.extend(support.Faces)
        try:
            sewn = _assemble(parts, 5e-3)
            if sewn is not None and not sewn.isNull() and sewn.Faces:
                if len(sewn.Faces) < len(parts) - 1 + len(result.Faces):
                    topdata.diagnostics.warning(
                        "AS_OPTION_NOT_APPLIED", location="Blend",
                        message_fr="Raccord : un support n'est pas assemblé (sa courbe n'est pas sur son bord : découpe "
                                   "du support non gérée).")
                result = sewn
        except Exception as exc:
            topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Blend",
                                        message_fr="Raccord : découpe et assemblage impossible (%s) : surface de raccord seule." % exc)
    # Journal: the loft creates the faces (and their edges) of this feature.
    op = topdata.journal.begin_op("BlendLoft")
    ids = topdata.journal.ids
    topdata.journal.report_creation(op, [ids.next(op, "face") for _ in result.Faces], role="face")
    topdata.journal.report_creation(op, [ids.next(op, "edge") for _ in result.Edges], role="edge")
    return result


def _execute_blend(obj):
    """Compatibility entry point: builds and stores the shape on ``obj``."""
    return execute_with_build(obj, "Blend", ("Shell", "Face", "Compound"),
                              _read_blend_inputs, _compute_blend)


# ---------------------------------------------------------------------------
# Proxy FreeCAD
# ---------------------------------------------------------------------------

class BlendSurfaceProxy:
    Type = "AdvancedBlendSurface"

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        _execute_blend(obj)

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
            show_dialog(TaskPanelBlendSurface(vobj.Object))
            return True
        return False

    def setEdit(self, vobj, mode):
        from TaskPanelBlendSurface import TaskPanelBlendSurface
        show_dialog(TaskPanelBlendSurface(vobj.Object))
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

def make_catia_blend_object(doc, name="BlendSurface"):
    """Surface de raccord de la boîte CATIA : courbes, supports, continuités, tensions par côté, sens, découpe et assemblage."""
    obj = make_blend_surface_object(doc, name)
    if obj is None:
        return None
    G = "AdvancedSurface"
    for pname, ptype, text in (("Reverse1", "App::PropertyBool", "Inverser le sens de départ côté 1"),
                               ("Reverse2", "App::PropertyBool", "Inverser le sens de départ côté 2"),
                               ("Tension1", "App::PropertyFloat", "Tension côté 1"),
                               ("Tension2", "App::PropertyFloat", "Tension côté 2"),
                               ("TrimSupport1", "App::PropertyBool", "Découpe et assemblage du premier support"),
                               ("TrimSupport2", "App::PropertyBool", "Découpe et assemblage du deuxième support"),
                               ("AngularCorrection", "App::PropertyBool", "Correction angulaire"),
                               ("AngularCorrectionValue", "App::PropertyFloat", "Valeur de la correction angulaire (degrés)"),
                               ("GuideDeviation", "App::PropertyBool", "Déviation"),
                               ("GuideDeviationValue", "App::PropertyFloat", "Valeur de la déviation (mm)")):
        obj.addProperty(ptype, pname, G, text)
    obj.Reverse1 = obj.Reverse2 = obj.TrimSupport1 = obj.TrimSupport2 = False
    obj.Tension1 = obj.Tension2 = 1.0
    obj.AngularCorrection = obj.GuideDeviation = False
    obj.AngularCorrectionValue, obj.GuideDeviationValue = 0.5, 0.001
    doc.recompute()
    return obj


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
