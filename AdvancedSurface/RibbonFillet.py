# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Filets (P4) : filet ruban face-face (bille roulante) et filet d'arêtes

  FaceFillet : ruban de rayon constant entre deux faces. La spine est la branche du système implicite
               ``S1 + r n1 = S2 + r n2`` (comme les « nuplets » CATIA), tracée par le marcheur d'implicites ;
               chaque station donne deux points de contact et un arc de cercle ; les arcs sont lissés par un loft.
  EdgeFillet : filet d'arêtes d'un volume, rayon constant ou variable linéairement (OpenCASCADE).

Le ruban est livré seul (comme le ruban CATIA avant relimitation) ; les supports ne sont pas découpés.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import ribbon as R
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _ANY, _shape

_GUESS_GRID = 7
_REFINE_BEST = 8


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _face(obj, name):
    shape = _shape(obj, name)
    if not shape.Faces:
        raise AsInputError("AS_INPUT_INVALID", "%s : une face est attendue." % name, location="Fillet", data={"field": name})
    return shape.Faces[0]


class _FaceSurface:
    """Callable view of a face: point and (orientation-aware) unit normal at (u, v)."""

    def __init__(self, face):
        self.face = face
        self.surface = face.Surface
        self.range = face.ParameterRange

    def point(self, u, v):
        p = self.surface.value(float(u), float(v))
        return np.array([p.x, p.y, p.z])

    def normal(self, u, v):
        n = self.face.normalAt(float(u), float(v))
        return np.array([n.x, n.y, n.z])

    def closest_uv(self, point):
        return self.surface.parameter(_fc(point))


def _guesses(f1, f2, radius, sign1):
    """Starting points (u1, v1, u2, v2): centres offset from face 1, projected on face 2, ranked by |d - r|."""
    u0, u1, v0, v1 = f1.range
    cands = []
    for u in np.linspace(u0, u1, _GUESS_GRID + 2)[1:-1]:
        for v in np.linspace(v0, v1, _GUESS_GRID + 2)[1:-1]:
            c = f1.point(u, v) + sign1 * radius * f1.normal(u, v)
            try:
                dist = f2.face.distToShape(Part.Vertex(_fc(c)))
                q = dist[1][0][0]
                uv = f2.closest_uv(np.array([q.x, q.y, q.z]))
            except Exception:
                continue
            cands.append((abs(dist[0] - radius), [u, v, uv[0], uv[1]]))
    cands.sort(key=lambda c: c[0])
    return [g for _, g in cands[:_REFINE_BEST]]


def _read_face_fillet(obj):
    radius = float(obj.Radius)
    if radius <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Rayon de filet invalide (%g)." % radius, location="Fillet", data={"field": "Radius"})
    count = int(obj.Sections)
    if count < 3:
        raise AsInputError("AS_INPUT_INVALID", "Au moins 3 sections sont nécessaires.", location="Fillet", data={"field": "Sections"})
    return {"f1": _FaceSurface(_face(obj, "Face1")), "f2": _FaceSurface(_face(obj, "Face2")), "radius": radius,
            "sign1": -1.0 if bool(obj.Flip1) else 1.0, "sign2": -1.0 if bool(obj.Flip2) else 1.0,
            "help": _v(obj.HelpPoint) if bool(obj.UseHelpPoint) else None, "count": count, "unapplied": _unapplied(obj)}


def _compute_face_fillet(spec, topdata):
    f1, f2, r = spec["f1"], spec["f2"], spec["radius"]
    F = R.rolling_ball_system(f1.point, f1.normal, f2.point, f2.normal, r, spec["sign1"], spec["sign2"])
    lo = np.array([f1.range[0], f1.range[2], f2.range[0], f2.range[2]])
    hi = np.array([f1.range[1], f1.range[3], f2.range[1], f2.range[3]])
    centre = lambda x: f1.point(x[0], x[1]) + spec["sign1"] * r * f1.normal(x[0], x[1])           # noqa: E731
    x0 = R.pick_start(F, _guesses(f1, f2, r, spec["sign1"]), lo, hi, centre, help_point=spec["help"])
    if x0 is None:
        raise AsInputError("AS_RIBBON_NO_SOLUTION",
                           "Aucune bille de rayon %.4g mm ne touche les deux faces du côté choisi "
                           "(inverser un côté ou changer le rayon)." % r, location="Fillet", data={"radius": r})
    branch = R.trace_ribbon(F, x0, lo, hi)
    if len(branch) < 3:
        raise AsInputError("AS_RIBBON_DEGENERATE", "La spine du filet est trop courte (%d points)." % len(branch),
                           location="Fillet", data={"points": len(branch)})
    try:
        secs = R.sections(branch.points, f1.point, f2.point, f1.normal, f2.normal, r, spec["sign1"], spec["count"])
    except ValueError as exc:
        raise AsInputError("AS_RIBBON_DEGENERATE", "Section de filet dégénérée (%s)." % exc, location="Fillet") from exc
    wires = [Part.Wire([Part.Arc(_fc(p1), _fc(m), _fc(p2)).toShape()]) for p1, m, p2, _c in secs]
    result = Part.makeLoft(wires, False, False, bool(branch.closed))
    if result.isNull():
        raise AsInputError("AS_RESULT_INVALID", "Filet : surface vide.", location="Fillet")
    for label in spec.get("unapplied", ()):
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Fillet",
                                    message_fr="Congé : « %s » n'est pas appliqué par ce calcul." % label)
    topdata.diagnostics.info("AS_RIBBON_BUILT", location="Fillet", data={"points": len(branch), "closed": bool(branch.closed)},
                             message_fr="Filet ruban : %d points de spine, %d sections." % (len(branch), len(secs)))
    _journal(topdata, result, "face")
    return result


END_MODES = ["Lisse", "Droite", "Maximum", "Minimum"]
SELECTION_MODES = ["Tangence", "Minimum", "Intersection", "Arêtes"]


def _common_options(obj):
    """Options communes des boîtes de congé CATIA : extrémités, paramètre conique, découpe des rubans, assemblage."""
    _prop(obj, "App::PropertyEnumeration", "Ends", "Extrémités")
    obj.Ends = END_MODES
    obj.Ends = END_MODES[0]
    _prop(obj, "App::PropertyBool", "UseConic", "Paramètre de ratio conique")
    _prop(obj, "App::PropertyFloat", "ConicRatio", "Valeur du ratio conique")
    _prop(obj, "App::PropertyBool", "TrimRibbons", "Découpe des rubans")
    _prop(obj, "App::PropertyBool", "Assemble", "Assemblage")
    obj.UseConic = obj.TrimRibbons = False
    obj.ConicRatio, obj.Assemble = 0.5, True


def _unapplied(obj):
    """Options affichées mais sans effet sur ce calcul, à signaler."""
    out = []
    if str(getattr(obj, "Ends", "Lisse")) != "Lisse":
        out.append("Extrémités « %s »" % obj.Ends)
    if bool(getattr(obj, "UseConic", False)):
        out.append("Paramètre de ratio conique")
    if bool(getattr(obj, "TrimRibbons", False)):
        out.append("Découpe des rubans")
    return out


def _read_edge_fillet(obj):
    if _is_unset(obj.Line1):
        raise AsInputError("AS_INPUT_MISSING", "Line1 non défini.", location="Fillet", data={"field": "Line1"})
    solid = obj.Line1[0].Shape
    if not solid.Solids:
        raise AsInputError("AS_INPUT_INVALID", "Filet d'arêtes : un volume est attendu.", location="Fillet", data={"field": "Line1"})
    ref = obj.Line1
    names = [s for s in (ref[1] if isinstance(ref[1], (list, tuple)) else [ref[1]]) if s]
    edges = [solid.getElement(n) for n in names if n.startswith("Edge")] if names else list(solid.Edges)
    if not edges:
        raise AsInputError("AS_INPUT_MISSING", "Aucune arête à arrondir.", location="Fillet", data={"field": "Line1"})
    r1 = float(obj.Radius)
    r2 = float(obj.EndRadius) if float(obj.EndRadius) > 0 else r1
    for name, value in (("Radius", r1), ("EndRadius", r2)):
        if value <= default_tolerance().resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "%s invalide (%g)." % (name, value), location="Fillet", data={"field": name})
    if str(getattr(obj, "SelectionMode", "Tangence")) == "Tangence" and names:        # propagate along tangent continuity
        from WireframeOps import propagate_edges
        picked, seen = [], []
        for e in edges:
            for p in propagate_edges(e, list(solid.Edges), 0.5):
                if not any(p.isSame(q) for q in seen):
                    seen.append(p)
                    picked.append(p)
        edges = picked
    return {"solid": solid, "edges": edges, "r1": r1, "r2": r2, "unapplied": _unapplied(obj)}


def _compute_edge_fillet(spec, topdata):
    try:
        if abs(spec["r1"] - spec["r2"]) < 1e-12:
            result = spec["solid"].makeFillet(spec["r1"], spec["edges"])
        else:
            result = spec["solid"].makeFillet(spec["r1"], spec["r2"], spec["edges"])
    except Part.OCCError as exc:
        raise AsInputError("AS_RESULT_INVALID",
                           "Filet impossible (%s) : rayon trop grand pour la géométrie ?" % exc, location="Fillet",
                           data={"radius": spec["r1"]}) from exc
    if not result.isValid() or not result.Solids or result.Volume <= 0.0:
        raise AsInputError("AS_RESULT_INVALID",
                           "Filet d'arêtes : résultat invalide (rayon %.4g mm trop grand pour la géométrie ?)." % spec["r1"],
                           location="Fillet", data={"radius": spec["r1"]})
    for label in spec.get("unapplied", ()):
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Fillet",
                                    message_fr="Congé : « %s » n'est pas appliqué par ce calcul." % label)
    _journal(topdata, result, "face")
    return result


FaceFilletProxy = _proxy("AdvancedFaceFillet", "FaceFillet", ("Face", "Shell", "Compound"), _read_face_fillet, _compute_face_fillet)
EdgeFilletProxy = _proxy("AdvancedEdgeFillet", "EdgeFillet", ("Solid", "Compound", "CompSolid"), _read_edge_fillet, _compute_edge_fillet)


def make_face_fillet_object(doc, name="AdvancedFaceFillet"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Face1", "Première face de support")
    _prop(obj, "App::PropertyLinkSub", "Face2", "Seconde face de support")
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon du filet (mm)")
    _prop(obj, "App::PropertyBool", "Flip1", "Bille du côté opposé à la normale de la face 1")
    _prop(obj, "App::PropertyBool", "Flip2", "Bille du côté opposé à la normale de la face 2")
    _prop(obj, "App::PropertyBool", "UseHelpPoint", "Choisir la solution la plus proche du point d'aide")
    _prop(obj, "App::PropertyVector", "HelpPoint", "Point d'aide (départage les solutions)")
    _prop(obj, "App::PropertyInteger", "Sections", "Nombre de sections du ruban")
    obj.Radius, obj.Flip1, obj.Flip2, obj.UseHelpPoint, obj.Sections = 5.0, False, False, False, 40
    _common_options(obj)
    ensure_result_properties(obj)
    FaceFilletProxy(obj)
    obj.Document.recompute()
    return obj


def make_edge_fillet_object(doc, name="AdvancedEdgeFillet"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Line1", "Volume et arêtes (sans arête : toutes)")
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon (mm), ou rayon de départ")
    _prop(obj, "App::PropertyFloat", "EndRadius", "Rayon d'arrivée (mm, 0 = rayon constant)")
    obj.Radius, obj.EndRadius = 2.0, 0.0
    _common_options(obj)
    _prop(obj, "App::PropertyEnumeration", "SelectionMode", "Mode de sélection")
    obj.SelectionMode = SELECTION_MODES
    obj.SelectionMode = SELECTION_MODES[0]
    ensure_result_properties(obj)
    EdgeFilletProxy(obj)
    obj.Document.recompute()
    return obj
