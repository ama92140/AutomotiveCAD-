# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — catalogue déclaratif des sous-ensembles et de leurs commandes

Chaque sous-ensemble (Ergonomie PDC, Accessibilité, Mannequins RG1, Mannequins RG2) donne une barre d'outils et un menu. Ajouter une
commande = ajouter une ligne ici et la fonction du même nom dans ``ErgonomyCommands`` (voir la table ``HANDLERS``). Aucun import FreeCAD :
le catalogue est testable partout.
"""

from dataclasses import dataclass

WORKBENCH_TITLE = "Automotive Ergonomy"
PREFIX = "AutoErgo_"


@dataclass(frozen=True)
class Command:
    key: str              # identifiant court (sert aussi de nom de fonction dans ErgonomyCommands.HANDLERS)
    label: str            # libellé du menu (français)
    tooltip: str
    subset: str           # clé du sous-ensemble
    icon: str = ""        # fichier d'icône sans extension (Gui/Resources/icons) ; vide : icône du sous-ensemble
    arg: str = ""         # argument transmis à la fonction (rang du mannequin par exemple)

    @property
    def name(self):
        """Nom de la commande FreeCAD."""
        return PREFIX + self.key


@dataclass(frozen=True)
class Subset:
    key: str
    title: str            # titre de la barre d'outils et du menu
    tooltip: str
    icon: str
    commands: tuple


def _rg(rank):
    r = str(rank)
    return (
        Command("rg%s_import" % r, "Importer un mannequin RG%s" % r,
                "Importe le mannequin du rang %s (courbes ou silhouette) d'un percentile F05, H50 ou H95, placé sur le point H du poste de conduite" % r,
                "rg" + r, arg=r),
        Command("rg%s_refs" % r, "Points de repère RG%s" % r,
                "Importe le point de l'œil et le sommet de la tête du mannequin du rang %s, placés sur le point H" % r, "rg" + r, arg=r),
        Command("rg%s_place" % r, "Placer au point H",
                "Place les mannequins sélectionnés sur le point H du poste de conduite (repère ISO 4130 : X vers l'avant, Y à gauche, Z vertical)",
                "rg" + r, arg=r),
    )


SUBSETS = (
    Subset("pdc", "Ergonomie PDC", "Poste de conduite : point H, point talon, volant", "ergo_pdc", (
        Command("pdc_define", "Définir le poste de conduite",
                "Crée le poste de conduite (point H, point talon, centre du volant) et ses repères dans le document", "pdc"),
        Command("pdc_report", "Bilan du poste de conduite",
                "Distances et angles entre le point H, le point talon et le centre du volant", "pdc"),
        Command("m2d_params", "Mannequin 2D : paramètres",
                "Type de mannequin (F05, H05, H50, H95, SAE), cinématique, contrôle des mains et extrusion du mannequin 2D", "pdc"),
        Command("m2d_skeleton", "Mannequin 2D : squelette",
                "Construit le squelette du mannequin (tête, cou, buste, bras, cuisse, jambe, pied) pour le type choisi, à partir du point H, du point talon et de la main", "pdc"),
        Command("m2d_import", "Mannequin 2D : importer le JSON",
                "Applique les paramètres écrits par l'agent IA dans le fichier JSON du mannequin 2D", "pdc"),
        Command("m2d_export", "Mannequin 2D : exporter le JSON",
                "Écrit les paramètres courants du mannequin 2D dans le fichier JSON lu par l'agent IA", "pdc"),
        Command("catia_rebuild", "Reconstruire un export CATIA",
                "Reconstruit dans le document les esquisses (courbes exactes placées dans l'espace), les points et droites 3D et les STEP d'un export de la macro CATIA v3", "pdc"),
        Command("catia_import", "Importer un export CATIA (JSON)",
                "Lit le JSON écrit par la macro CATIA ExportKnowledge (paramètres, relations, règles) et applique les paramètres du mannequin 2D", "pdc"),
    )),
    Subset("access", "Accessibilité", "Atteintes et dégagements", "ergo_access", (
        Command("access_reach", "Zone d'atteinte",
                "Sphère d'atteinte autour d'un point (épaule ou point choisi) pour vérifier ce qu'une main peut toucher", "access"),
        Command("access_clearance", "Distance de dégagement",
                "Distance minimale entre deux objets sélectionnés, avec le segment correspondant", "access"),
    )),
    Subset("rg1", "Mannequins RG1", "Mannequins du rang 1 (places avant)", "ergo_rg1", _rg(1)),
    Subset("rg2", "Mannequins RG2", "Mannequins du rang 2 (places arrière)", "ergo_rg2", _rg(2)),
)

BY_KEY = {c.key: c for s in SUBSETS for c in s.commands}
BY_NAME = {c.name: c for c in BY_KEY.values()}
SUBSET_BY_KEY = {s.key: s for s in SUBSETS}


def command_names(subset=None):
    subsets = SUBSETS if subset is None else (SUBSET_BY_KEY[subset],)
    return [c.name for s in subsets for c in s.commands]


def toolbar_title(subset):
    return "Automotive Ergonomy - " + SUBSET_BY_KEY[subset].title
