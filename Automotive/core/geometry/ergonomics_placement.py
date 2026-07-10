# -*- coding: utf-8 -*-
"""Calcul de placement des mannequins ergonomiques.

Module core pur : pas d'import FreeCAD, pas de Qt.
Produit des descripteurs ``MannequinPlacement`` consommés par le service.

Offsets STEP
------------
Si l'origine du fichier STEP ne coïncide pas avec le point H du mannequin,
ajuster les constantes ``H50_STEP_OFFSET`` et ``H95_HEAD_OFFSET``.
Convention attendue : le STEP est fourni avec le point H à l'origine (0,0,0).
"""

from __future__ import annotations

from ai.agents.ergonomics_agent import MannequinPlacement


# ---------------------------------------------------------------------------
# Offsets configurables (dx, dy, dz) en mm
# ---------------------------------------------------------------------------

H50_STEP_OFFSET: tuple[float, float, float] = (0.0, 0.0, 0.0)
"""Décalage entre l'origine du STEP H50 et le point H réel."""

H95_HEAD_OFFSET: tuple[float, float, float] = (0.0, 0.0, 0.0)
"""Décalage entre l'origine du STEP tête H95 (courbe ZX) et le point H réel."""

H95_HEAD_TOP_OFFSET: tuple[float, float, float] = (0.0, 0.0, 0.0)
"""Décalage entre l'origine du STEP sommet de tête H95 et le point H réel."""


# ---------------------------------------------------------------------------
# Fonctions de calcul
# ---------------------------------------------------------------------------


def compute_hx_point(
    hx: tuple[float, float, float],
) -> MannequinPlacement:
    """Retourne le point Hx brut (sans offset) — repère de calibration visuelle.

    Ce point est le centre du référentiel ergonomique.  Il doit coïncider
    avec le point H du mannequin H50 si ``H50_STEP_OFFSET`` est correct.

    Parameters
    ----------
    hx : (x, y, z)
        Coordonnées du point Hx en mm dans le repère véhicule ISO 4130.
    """
    return MannequinPlacement(
        name="Hx_Point",
        step_path="",
        x=hx[0],
        y=hx[1],
        z=hx[2],
        notes="Point Hx pur — repère de calibration ergonomique.",
    )


def compute_h50_placement(
    hx: tuple[float, float, float],
    offset: tuple[float, float, float] = H50_STEP_OFFSET,
) -> MannequinPlacement:
    """Calcule le placement du mannequin H50 corps complet.

    Convention : le STEP du mannequin H50 a son point H à l'origine
    locale (0, 0, 0).  La translation appliquée est simplement :

        cible = Hx + offset

    ``offset`` est un ajustement fin optionnel (défaut ``(0, 0, 0)``).

    Parameters
    ----------
    hx : (x, y, z)
        Coordonnées du point Hx en mm dans le repère véhicule ISO 4130.
    offset : (dx, dy, dz)
        Correction fine si l'origine STEP n'est pas exactement au point H.
    """
    return MannequinPlacement(
        name="H50_Body",
        step_path="",  # résolu par le service
        x=hx[0] + offset[0],
        y=hx[1] + offset[1],
        z=hx[2] + offset[2],
        notes="Corps H50 — point H à l'origine STEP, translaté vers Hx.",
    )


def compute_h95_head_placement(
    hx: tuple[float, float, float],
    offset: tuple[float, float, float] = H95_HEAD_OFFSET,
) -> MannequinPlacement:
    """Calcule le placement de la courbe tête H95.

    Parameters
    ----------
    hx : (x, y, z)
        Coordonnées du point Hx en mm dans le repère véhicule ISO 4130.
    offset : (dx, dy, dz)
        Correction si l'origine STEP ≠ point H.

    Returns
    -------
    MannequinPlacement
        Descripteur positionnel (pas d'objet FreeCAD).
    """
    return MannequinPlacement(
        name="H95_HeadRef",
        step_path="",  # résolu par le service
        x=hx[0] + offset[0],
        y=hx[1] + offset[1],
        z=hx[2] + offset[2],
        notes="Courbe tête H95 — référence visibilité, point H aligné sur Hx.",
    )


def compute_h95_head_top_placement(
    hx: tuple[float, float, float],
    offset: tuple[float, float, float] = H95_HEAD_TOP_OFFSET,
) -> MannequinPlacement:
    """Calcule le placement du repère sommet de tête H95.

    Le STEP source (``MannequinRG2_Point_SommetTete_H95_SYNTH.stp``) est
    un **point métier** (≈ 3.5 Ko) : il peut être peu visible dans la vue
    3D. Son utilité est de matérialiser la cote réglementaire du sommet
    de tête H95, pas de fournir une surface.

    Parameters
    ----------
    hx : (x, y, z)
        Coordonnées du point Hx en mm dans le repère véhicule ISO 4130.
    offset : (dx, dy, dz)
        Correction si l'origine STEP ≠ point H.

    Returns
    -------
    MannequinPlacement
        Descripteur positionnel (pas d'objet FreeCAD).
    """
    return MannequinPlacement(
        name="H95_HeadTop",
        step_path="",  # résolu par le service
        x=hx[0] + offset[0],
        y=hx[1] + offset[1],
        z=hx[2] + offset[2],
        notes=(
            "Sommet de tête H95 — point métier STEP (petit objet). "
            "Repère réglementaire, peut être peu visible en vue 3D."
        ),
    )
