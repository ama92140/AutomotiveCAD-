# -*- coding: utf-8 -*-
"""Bibliothèque de prompts / presets véhicules pour l'orchestrateur Automotive."""

from __future__ import annotations

import copy
import unicodedata


def normalize_text(text: str) -> str:
    text = str(text or "")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower().replace("=", " ")


VEHICLE_RECIPES = {
    "B": {
        "label": "Catégorie B urbaine",
        "aliases": ["categorie b", "cat b", "segment b", "citadine"],
        "architecture": {
            "L0": 4050.0,
            "Ed": 2550.0,
            "PV": 780.0,
            "PR": 720.0,
            "HT": 1480.0,
            "SolAVideZ": 0.0,
            "Brief": "CDC Architecture généré depuis un prompt Catégorie B urbaine.",
        },
        "ergonomie": {
            "HxX": 980.0,
            "HxY": 360.0,
            "HxZ": 270.0,
            "Rx": 960.0,
            "Ry": 350.0,
            "Rz": 300.0,
            "VisionHigh": 1180.0,
            "VisionLow": 720.0,
            "AA10": 640.0,
            "AA22": 620.0,
            "AA20": 600.0,
            "Brief": "CDC Ergonomie généré depuis un prompt Catégorie B urbaine.",
        },
        "meta": {
            "segment": "B",
            "profile": "H50",
            "compromise": 0.58,
            "objective": "compact, habitable, facile à garer",
        },
        "prompt": "Créer un véhicule catégorie B, 5 portes, usage urbain. Architecture : L0 4050, Ed 2550, PV 780, PR 720, HT 1480. Ergonomie : H50, Hx 980 360 270, point R 960 350 300, vision haute 1180, vision basse 720. Compromis 0.58. Mettre à jour le CDC architecture et ergonomie.",
    },
    "C": {
        "label": "Catégorie C polyvalente",
        "aliases": ["categorie c", "cat c", "segment c", "compacte"],
        "architecture": {
            "L0": 4400.0,
            "Ed": 2670.0,
            "PV": 860.0,
            "PR": 870.0,
            "HT": 1450.0,
            "SolAVideZ": 0.0,
            "Brief": "CDC Architecture généré depuis un prompt Catégorie C polyvalente.",
        },
        "ergonomie": {
            "HxX": 1030.0,
            "HxY": 370.0,
            "HxZ": 280.0,
            "Rx": 1010.0,
            "Ry": 355.0,
            "Rz": 305.0,
            "VisionHigh": 1190.0,
            "VisionLow": 725.0,
            "AA10": 660.0,
            "AA22": 640.0,
            "AA20": 620.0,
            "Brief": "CDC Ergonomie généré depuis un prompt Catégorie C polyvalente.",
        },
        "meta": {
            "segment": "C",
            "profile": "H50",
            "compromise": 0.55,
            "objective": "compromis entre compacité, habitabilité et style",
        },
        "prompt": "Créer un véhicule catégorie C polyvalent. Architecture : L0 4400, Ed 2670, PV 860, PR 870, HT 1450. Ergonomie : H50, Hx 1030 370 280, point R 1010 355 305, vision haute 1190, vision basse 725. Compromis 0.55. Mettre à jour le CDC architecture et ergonomie.",
    },
    "SUV": {
        "label": "SUV compact",
        "aliases": ["suv", "c-suv", "suv compact", "cross over", "crossover"],
        "architecture": {
            "L0": 4450.0,
            "Ed": 2670.0,
            "PV": 900.0,
            "PR": 880.0,
            "HT": 1650.0,
            "SolAVideZ": 0.0,
            "Brief": "CDC Architecture généré depuis un prompt SUV compact.",
        },
        "ergonomie": {
            "HxX": 1080.0,
            "HxY": 390.0,
            "HxZ": 330.0,
            "Rx": 1060.0,
            "Ry": 370.0,
            "Rz": 345.0,
            "VisionHigh": 1280.0,
            "VisionLow": 760.0,
            "AA10": 680.0,
            "AA22": 650.0,
            "AA20": 630.0,
            "Brief": "CDC Ergonomie généré depuis un prompt SUV compact.",
        },
        "meta": {
            "segment": "SUV",
            "profile": "H50",
            "compromise": 0.70,
            "objective": "posture haute, accès facile, silhouette robuste",
        },
        "prompt": "Créer un SUV compact. Architecture : L0 4450, Ed 2670, PV 900, PR 880, HT 1650. Ergonomie : H50, Hx 1080 390 330, point R 1060 370 345, vision haute 1280, vision basse 760. Compromis 0.70. Mettre à jour le CDC architecture et ergonomie.",
    },
}


def get_recipe(key: str):
    """Retourne la recette statique pour *key* (B, C, SUV), ou None."""
    recipe = VEHICLE_RECIPES.get(str(key or "").upper())
    return copy.deepcopy(recipe) if recipe else None


def get_recipe_or_compute(key: str, vehicle=None):
    """Retourne la recette statique si elle existe, sinon calcule un profil.

    Fallback vers ``concept_profiles.compute_ergonomic_profile`` pour les
    segments non pré-enregistrés (D, E, Sport, MPV, LCV, A).
    Le résultat est formaté comme une recette VEHICLE_RECIPES standard.
    """
    recipe = get_recipe(key)
    if recipe is not None:
        return recipe

    # Fallback : profil calculé
    try:
        from ai.concept_profiles import (
            get_segment_profile,
            compute_ergonomic_profile,
        )
    except ImportError:
        return None

    segment = str(key or "C").upper()
    base = get_segment_profile(segment)
    if not base:
        return None

    # Si un véhicule est fourni, on calcule un profil paramétrique complet
    if vehicle is not None:
        profile = compute_ergonomic_profile(vehicle)
    else:
        profile = base

    # Formater en recette standard
    return {
        "label": f"Catégorie {segment} (profil calculé)",
        "aliases": [segment.lower(), f"categorie {segment.lower()}", f"segment {segment.lower()}"],
        "architecture": {
            "L0": 4500.0,  # défauts génériques — le CDC sera affiné par l'utilisateur
            "Ed": 2700.0,
            "PV": 900.0,
            "PR": 900.0,
            "HT": 1450.0,
            "SolAVideZ": 0.0,
            "Brief": f"CDC Architecture (profil calculé, segment {segment}).",
        },
        "ergonomie": {
            "HxX": profile.get("hx_x", 1000.0),
            "HxY": profile.get("hx_y", 400.0),
            "HxZ": profile.get("hx_z", 280.0),
            "Rx": profile.get("r_x", profile.get("hx_x", 1000.0) - 20.0),
            "Ry": profile.get("r_y", max(280.0, profile.get("hx_y", 400.0) - 50.0)),
            "Rz": profile.get("r_z", profile.get("hx_z", 280.0) + 20.0),
            "VisionHigh": profile.get("vision_high", 1180.0),
            "VisionLow": profile.get("vision_low", 720.0),
            "AA10": 650.0,
            "AA22": 650.0,
            "AA20": 650.0,
            "Brief": f"CDC Ergonomie (profil calculé, segment {segment}).",
        },
        "meta": {
            "segment": segment,
            "profile": "H50",
            "compromise": profile.get("compromise", 0.5),
            "objective": f"profil ergonomique calculé pour segment {segment}",
        },
        "prompt": f"Profil calculé pour segment {segment}.",
    }


def recipe_from_prompt(text: str):
    """Cherche une recette correspondant au texte du prompt.

    Essaie d'abord les recettes statiques, puis les segments connus
    de concept_profiles en fallback.
    """
    norm = normalize_text(text)
    for key, recipe in VEHICLE_RECIPES.items():
        aliases = recipe.get("aliases", [])
        if any(alias in norm for alias in aliases):
            return copy.deepcopy(recipe)

    # Fallback : cherche un segment connu dans concept_profiles
    try:
        from ai.concept_profiles import SEGMENT_PROFILES
        for segment in SEGMENT_PROFILES:
            if segment.lower() in norm or f"segment {segment.lower()}" in norm:
                return get_recipe_or_compute(segment)
    except ImportError:
        pass

    return None


def all_segments():
    """Retourne tous les segments disponibles (statiques + calculés)."""
    keys = set(VEHICLE_RECIPES.keys())
    try:
        from ai.concept_profiles import SEGMENT_PROFILES
        keys.update(SEGMENT_PROFILES.keys())
    except ImportError:
        pass
    return sorted(keys)


def prompt_examples():
    return {key: value["prompt"] for key, value in VEHICLE_RECIPES.items()}
