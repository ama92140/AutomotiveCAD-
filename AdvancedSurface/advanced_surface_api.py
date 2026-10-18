# -*- coding: utf-8 -*-
"""Exposition des commandes AdvancedSurface à CommandAPI (étapes 4-5).

Adaptateurs headless autour des factories EXISTANTES (aucune logique
géométrique dupliquée) : les commandes GUI FreeCAD restent inchangées et
sont déclarées ici en inventaire gui_only avec leur équivalent headless.

check_targets() porte la validation des cibles : partagée entre
l'exécution (avant transaction) et le dry-run (aucun accès document).

Importé par Init.py (silencieux si automotive_core absent) — idempotent.
Aucun import FreeCADGui.
"""

from __future__ import annotations

try:
    from automotive_core import command_registry, errors
    from automotive_core.commands import BaseCommand
    from automotive_core.geomkit import is_shape_valid
    from automotive_core.selection import link_entries
    _CORE_OK = True
except ImportError:  # socle absent (workbench installé seul) : pas d'API
    _CORE_OK = False

WORKBENCH = "AdvancedSurface"

#: commandes GUI (panneaux/sélection interactive) → équivalent headless.
_GUI_COMMANDS = [
    ("AdvancedSurface_Loft", "Advanced Loft", "AS_CreateLoft"),
    ("AdvancedSurface_Sweep", "Advanced Sweep", "AS_CreateSweep"),
    ("AdvancedSurface_Fill", "Advanced Fill", "AS_CreateFill"),
    ("AdvancedSurface_ThroughCurves", "Through Curves", ""),
    ("AdvancedSurface_Offset", "Parallèle d'une surface", "AS_CreateOffset"),
    ("AdvancedSurface_Blend", "Surface de raccord", "AS_CreateBlend"),
    ("AdvancedSurface_ConstructionPoint", "Point de construction", ""),
    ("AdvancedSurface_ConstructionLine", "Ligne de construction", ""),
]


def _catalog_gui_commands():
    """Commandes du catalogue déclaratif (panneau générique) : interactives, sans équivalent headless dédié."""
    try:
        from FeatureCatalog import CATALOG
    except ImportError:
        return []
    return [(e.command, e.label, "") for e in CATALOG]


_GUI_COMMANDS += _catalog_gui_commands()


def _link(item):
    """(obj, sub) → valeur PropertyLinkSub sûre (objet entier = subs vides)."""
    obj, sub = item
    return (obj, [sub] if sub else [])


def _recompute_and_check(doc, obj, label):
    """Recompute SOUS la transaction du guard puis contrôle du résultat :
    un shape nul/invalide lève GeometryError → abort atomique + événement."""
    doc.recompute()
    shape = getattr(obj, "Shape", None)
    if not is_shape_valid(shape):
        raise errors.GeometryError(
            "%s : résultat vide ou invalide (vérifier les références)" % label,
            obj_name=obj.Name,
        )
    return obj


class CreateLoftCommand(BaseCommand):
    name = "AS_CreateLoft"
    description = "Loft à travers 2 sections ou plus (objets entiers ou arêtes)"
    transaction_label = "API : création loft"
    params_schema = {"solid": {"type": "bool", "default": False}}
    predicted_created = ("AdvancedLoft",)

    def check_targets(self, sel):
        if not sel or len(sel) < 2:
            raise errors.SelectionError(
                "AS_CreateLoft : au moins 2 cibles requises (sections, dans l'ordre)"
            )

    def build(self, doc, sel, params):
        from AdvancedSurfaceFeatures import make_loft_object

        obj = make_loft_object(doc)
        obj.Sections = link_entries(sel)  # (obj, ('',)) pour un objet entier
        obj.Solid = params["solid"]
        return _recompute_and_check(doc, obj, "Loft")


class CreateSweepCommand(BaseCommand):
    name = "AS_CreateSweep"
    description = "Sweep : cible 1 = génératrice (spine), cible 2 = profil"
    transaction_label = "API : création sweep"
    params_schema = {"solid": {"type": "bool", "default": False}}
    predicted_created = ("AdvancedSweep",)

    def check_targets(self, sel):
        if not sel or len(sel) != 2:
            raise errors.SelectionError(
                "AS_CreateSweep : exactement 2 cibles requises (spine puis profil)"
            )

    def build(self, doc, sel, params):
        from SweepFeature import make_sweep_object

        obj = make_sweep_object(doc)
        obj.Guide1 = _link(sel[0])
        obj.Profile = _link(sel[1])
        obj.Solid = params["solid"]
        return _recompute_and_check(doc, obj, "Sweep")


class CreateFillCommand(BaseCommand):
    name = "AS_CreateFill"
    description = "Surface de remplissage sur un contour fermé d'arêtes (C0)"
    transaction_label = "API : création fill"
    params_schema = {}
    predicted_created = ("AdvancedFill",)

    def check_targets(self, sel):
        if not sel or len(sel) < 3:
            raise errors.SelectionError(
                "AS_CreateFill : au moins 3 cibles-arêtes requises, ex. ('Obj', 'Edge1')"
            )
        for obj_ref, sub in sel:
            if not sub or not sub.startswith("Edge"):
                raise errors.SelectionError(
                    "AS_CreateFill : chaque cible doit désigner une arête "
                    "('%s' reçu pour '%s')"
                    % (sub or "objet entier", getattr(obj_ref, "Name", obj_ref))
                )

    def build(self, doc, sel, params):
        from FillFeature import apply_fill, make_fill_object

        obj = make_fill_object(doc)
        if obj is None:
            raise errors.GeometryError("Fill : module Surface indisponible")
        entries = [{"obj": o, "edge": s, "face": "", "order": 0} for o, s in sel]  # C0 : pas de face
        result, outcome = apply_fill(obj, entries)
        if not result.success:
            codes = ", ".join(d.code for d in outcome.errors) or "résultat invalide"
            raise errors.GeometryError("Fill : %s" % codes, obj_name=obj.Name)
        return _recompute_and_check(doc, obj, "Fill")


class CreateOffsetCommand(BaseCommand):
    name = "AS_CreateOffset"
    description = "Surface parallèle (offset) : cible = surface/face source"
    transaction_label = "API : création offset"
    params_schema = {
        "distance": {"type": "float", "default": 5.0, "min": -10000.0, "max": 10000.0},
    }
    predicted_created = ("OffsetSurface",)

    def check_targets(self, sel):
        if not sel or len(sel) != 1:
            raise errors.SelectionError(
                "AS_CreateOffset : exactement 1 cible requise (surface source)"
            )

    def validate_params(self, params):
        out = super().validate_params(params)
        if out["distance"] == 0.0:
            raise errors.UserInputError("AS_CreateOffset : distance nulle")
        return out

    def build(self, doc, sel, params):
        from OffsetSurfaceFeature import make_offset_surface_object

        obj = make_offset_surface_object(doc)
        obj.SourceSurface = _link(sel[0])
        obj.Distance = params["distance"]
        return _recompute_and_check(doc, obj, "Offset")


class CreateBlendCommand(BaseCommand):
    name = "AS_CreateBlend"
    description = "Surface de raccord G0 entre 2 courbes limites"
    transaction_label = "API : création blend"
    params_schema = {
        "tension": {"type": "float", "default": 0.5, "min": 0.1, "max": 2.0},
    }
    predicted_created = ("BlendSurface",)

    def check_targets(self, sel):
        if not sel or len(sel) != 2:
            raise errors.SelectionError(
                "AS_CreateBlend : exactement 2 cibles requises (courbes limites)"
            )

    def build(self, doc, sel, params):
        from BlendSurfaceFeature import make_blend_surface_object

        obj = make_blend_surface_object(doc)
        obj.Curve1 = _link(sel[0])
        obj.Curve2 = _link(sel[1])
        obj.Continuity1 = "G0"
        obj.Continuity2 = "G0"
        if hasattr(obj, "Tension"):
            obj.Tension = params["tension"]
        return _recompute_and_check(doc, obj, "Blend")


def register() -> None:
    """Enregistre l'exposition AdvancedSurface (idempotent)."""
    if not _CORE_OK:
        return
    entries = [
        (CreateLoftCommand,
         {"sections": "2+ cibles ordonnées : objets entiers (wires) ou arêtes"},
         ({"command": "AS_CreateLoft", "targets": ["Section1", "Section2"],
           "params": {"solid": False}},),
         ("sections vrillées si sens de parcours opposés",)),
        (CreateSweepCommand,
         {"spine": "cible 1 : edge ou wire (génératrice)",
          "profile": "cible 2 : wire fermé (profil balayé)"},
         ({"command": "AS_CreateSweep", "targets": ["Spine", "Profil"],
           "params": {"solid": False}},),
         ("échec si le profil coupe la spine",)),
        (CreateFillCommand,
         {"edges": "3+ cibles-arêtes formant un contour fermé, ex. ('Obj', 'Edge1')"},
         ({"command": "AS_CreateFill",
           "targets": [["F0", "Edge1"], ["F1", "Edge1"], ["F2", "Edge1"], ["F3", "Edge1"]]},),
         ("contour non fermé → échec ; continuité C0 uniquement",)),
        (CreateOffsetCommand,
         {"source": "1 cible : face ou surface source"},
         ({"command": "AS_CreateOffset", "targets": ["FaceSrc"],
           "params": {"distance": 5.0}},),
         ("distance supérieure au rayon de courbure minimal → surface invalide",)),
        (CreateBlendCommand,
         {"curve1": "cible 1 : courbe limite", "curve2": "cible 2 : courbe limite"},
         ({"command": "AS_CreateBlend", "targets": ["B1", "B2"],
           "params": {"tension": 0.5}},),
         ("continuité G0 seulement via l'API (G1 nécessite des supports)",)),
    ]
    for command_cls, targets_schema, examples, risks in entries:
        if not command_registry.is_registered(command_cls.name):
            command_registry.register_headless(
                command_cls(), workbench=WORKBENCH, tags=("surface",),
                targets_schema=targets_schema, examples=examples, risks=risks,
            )
    for name, label, equivalent in _GUI_COMMANDS:
        if not command_registry.is_registered(name):
            command_registry.register_gui_only(
                name, label, WORKBENCH, tags=("surface",),
                headless_equivalent=equivalent,
            )


register()

# Analyse de qualité et continuité G0/G1/G2 (étape 26).
if _CORE_OK:
    import surface_quality_api  # noqa: F401, E402
