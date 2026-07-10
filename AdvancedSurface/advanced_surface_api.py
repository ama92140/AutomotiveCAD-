# -*- coding: utf-8 -*-
"""Exposition des commandes AdvancedSurface à CommandAPI (étape 4).

Adaptateurs headless autour des factories EXISTANTES (aucune logique
géométrique dupliquée) : les commandes GUI FreeCAD restent inchangées et
sont déclarées ici en inventaire gui_only.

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

#: commandes GUI (panneaux/sélection interactive) — inventaire, jamais
#: exécutées par CommandAPI.
_GUI_COMMANDS = [
    ("AdvancedSurface_Loft", "Advanced Loft"),
    ("AdvancedSurface_Sweep", "Advanced Sweep"),
    ("AdvancedSurface_Fill", "Advanced Fill"),
    ("AdvancedSurface_ThroughCurves", "Through Curves"),
    ("AdvancedSurface_Offset", "Parallèle d'une surface"),
    ("AdvancedSurface_Blend", "Surface de raccord"),
    ("AdvancedSurface_ConstructionPoint", "Point de construction"),
    ("AdvancedSurface_ConstructionLine", "Ligne de construction"),
]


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

    def build(self, doc, sel, params):
        if not sel or len(sel) < 2:
            raise errors.SelectionError(
                "AS_CreateLoft : au moins 2 cibles requises (sections, dans l'ordre)"
            )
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

    def build(self, doc, sel, params):
        if not sel or len(sel) != 2:
            raise errors.SelectionError(
                "AS_CreateSweep : exactement 2 cibles requises (spine puis profil)"
            )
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

    def build(self, doc, sel, params):
        if not sel or len(sel) < 3:
            raise errors.SelectionError(
                "AS_CreateFill : au moins 3 cibles-arêtes requises, ex. ('Obj', 'Edge1')"
            )
        for obj_ref, sub in sel:
            if not sub or not sub.startswith("Edge"):
                raise errors.SelectionError(
                    "AS_CreateFill : chaque cible doit désigner une arête "
                    "('%s' reçu pour '%s')" % (sub or "objet entier", obj_ref.Name)
                )
        from FillFeature import make_fill_object

        obj = make_fill_object(doc)
        if obj is None:
            raise errors.GeometryError("Fill : module Surface indisponible")
        obj.BoundaryEdges = [(o, [s]) for o, s in sel]
        if hasattr(obj, "BoundaryOrder"):
            obj.BoundaryOrder = [0] * len(sel)  # C0 : pas de face support requise
        return _recompute_and_check(doc, obj, "Fill")


class CreateOffsetCommand(BaseCommand):
    name = "AS_CreateOffset"
    description = "Surface parallèle (offset) : cible = surface/face source"
    transaction_label = "API : création offset"
    params_schema = {
        "distance": {"type": "float", "default": 5.0, "min": -10000.0, "max": 10000.0},
    }

    def build(self, doc, sel, params):
        if not sel or len(sel) != 1:
            raise errors.SelectionError(
                "AS_CreateOffset : exactement 1 cible requise (surface source)"
            )
        if params["distance"] == 0.0:
            raise errors.UserInputError("AS_CreateOffset : distance nulle")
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

    def build(self, doc, sel, params):
        if not sel or len(sel) != 2:
            raise errors.SelectionError(
                "AS_CreateBlend : exactement 2 cibles requises (courbes limites)"
            )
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
    for command_cls in (CreateLoftCommand, CreateSweepCommand, CreateFillCommand,
                        CreateOffsetCommand, CreateBlendCommand):
        if not command_registry.is_registered(command_cls.name):
            command_registry.register_headless(
                command_cls(), workbench=WORKBENCH, tags=("surface",),
            )
    for name, label in _GUI_COMMANDS:
        if not command_registry.is_registered(name):
            command_registry.register_gui_only(
                name, label, WORKBENCH, tags=("surface",),
            )


register()
