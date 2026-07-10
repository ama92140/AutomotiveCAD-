# -*- coding: utf-8 -*-
"""Tests de non-régression sur les imports du module Automotive.

Aucun import GUI (ni FreeCADGui, ni Qt). On vérifie simplement que le
graphe d'import du workbench est sain.
"""

from __future__ import annotations


def test_import_automotive_core():
    """Le bootstrap non-GUI du workbench est importable."""
    import Automotive

    assert hasattr(Automotive, "registerTypes")
    assert hasattr(Automotive, "getVersion")
    assert isinstance(Automotive.getVersion(), str)


def test_register_types_runs():
    """registerTypes() importe les trois features sans exception."""
    import Automotive

    Automotive.registerTypes()

    from features import obj_vehicle, obj_axis_system, obj_wheel  # noqa: F401


def test_import_ai_layer():
    """La couche IA est importable et expose ses symboles clés."""
    from ai import cdc_store, vehicle_prompt_library, orchestrator, protocol

    assert hasattr(cdc_store, "apply_architecture_cdc")
    assert hasattr(cdc_store, "apply_ergonomie_cdc")
    assert hasattr(cdc_store, "get_active_vehicle")
    assert hasattr(orchestrator, "OrchestratorAgent")
    assert hasattr(protocol, "AgentRequest")

    # ADR-001 règle 4 : l'orchestrateur partage bien le même module
    # cdc_store que le reste du workbench (pas de double chargement).
    assert orchestrator.cdc_store is cdc_store
    assert orchestrator.vehicle_prompt_library is vehicle_prompt_library


def test_import_core_geometry_and_io():
    """core.geometry et core.io sont importables sans GUI."""
    from core.geometry import suspension_xz  # noqa: F401
    from core.io import maquette_loader  # noqa: F401


def test_import_viewproviders():
    """Les ViewProviders Python sont importables et correctement exposés."""
    from viewproviders import (
        ViewProviderAutomotiveVehicle,
        ViewProviderAxisSystem,
        ViewProviderWheel,
    )

    # Vérification des classes
    assert callable(ViewProviderAutomotiveVehicle)
    assert callable(ViewProviderAxisSystem)
    assert callable(ViewProviderWheel)

    # Vérification que les features importent bien les VP depuis viewproviders/
    from features.obj_vehicle import ViewProviderAutomotiveVehicle as VP_V
    from features.obj_axis_system import ViewProviderAxisSystem as VP_A
    from features.obj_wheel import ViewProviderWheel as VP_W

    assert VP_V is ViewProviderAutomotiveVehicle
    assert VP_A is ViewProviderAxisSystem
    assert VP_W is ViewProviderWheel


def test_vehicle_prompt_library_fallback():
    """vehicle_prompt_library utilise concept_profiles en fallback."""
    from ai.vehicle_prompt_library import (
        get_recipe,
        get_recipe_or_compute,
        recipe_from_prompt,
        all_segments,
    )

    # Recette statique
    assert get_recipe("B") is not None
    assert get_recipe("B")["label"] == "Catégorie B urbaine"

    # Segment sans recette statique → fallback concept_profiles
    assert get_recipe("D") is None  # pas de recette statique
    computed = get_recipe_or_compute("D")
    assert computed is not None
    assert "profil calculé" in computed["label"].lower()
    assert computed["ergonomie"]["HxX"] > 0

    # recipe_from_prompt doit trouver "segment d"
    recipe = recipe_from_prompt("Créer un véhicule segment D berline")
    assert recipe is not None

    # all_segments inclut les segments statiques + calculés
    segs = all_segments()
    assert "B" in segs
    assert "D" in segs
    assert "Sport" in segs
