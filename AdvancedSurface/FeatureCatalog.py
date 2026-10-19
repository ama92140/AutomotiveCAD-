# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Catalogue déclaratif des features (interface, §11)

Décrit chaque feature par des données : nom de commande, libellé, info-bulle, groupe de barre d'outils, module
et fabrique. Le panneau générique (``GenericPanel``) et l'enregistrement des commandes en sont dérivés : ajouter
une feature à l'interface = ajouter une ligne ici. Aucun import FreeCAD/Qt (testable partout).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    command: str          # nom de commande FreeCAD
    label: str            # libellé de menu (français)
    tooltip: str
    group: str            # barre d'outils / sous-menu
    module: str           # module Python de la feature
    factory: str          # fabrique ``make_*_object(doc)``
    kind: str = ""        # clé de filtrage des liens par sous-type (voir PropertySchema)


G_WIRE = "Fil de fer"
G_HYBRID = "Opérations hybrides"
G_FILLET = "Filets et développements"
G_ANALYSIS = "Analyse"
G_GSO = "GSO"

#: ordre d'affichage des groupes
GROUPS = [G_WIRE, G_HYBRID, G_FILLET, G_ANALYSIS, G_GSO]

CATALOG = [
    # --- fil de fer -------------------------------------------------------------------------------------------
    Entry("AdvancedSurface_WfPlane", "Plan", "Plan : 8 modes (3 points, point et normale, équation, décalage, angle, moyen…)",
          G_WIRE, "WireframeFeatures", "make_plane_object", "Plane"),
    Entry("AdvancedSurface_WfLine", "Droite", "Droite : 5 modes (2 points, point et direction, angle, bissectrice, normale à un plan)",
          G_WIRE, "WireframeFeatures", "make_line_object", "Line"),
    Entry("AdvancedSurface_WfCircle", "Cercle", "Cercle : 7 modes (centre et rayon, 3 points, bitangent, tritangent…)",
          G_WIRE, "WireframeFeatures", "make_circle_object", "Circle"),
    Entry("AdvancedSurface_WfPoint", "Point", "Point : coordonnées, sur courbe, sur plan, entre deux points, centre, tangent, extrémité",
          G_WIRE, "WireframeCurves", "make_point_object", "Point"),
    Entry("AdvancedSurface_WfConic", "Conique", "Conique par tangentes aux extrémités et paramètre, ou par point de passage",
          G_WIRE, "WireframeCurves", "make_conic_object"),
    Entry("AdvancedSurface_WfHelix", "Hélice", "Hélice : rayon, pas, hauteur, dépouille, sens",
          G_WIRE, "WireframeCurves", "make_helix_object"),
    Entry("AdvancedSurface_WfSpiral", "Spirale", "Spirale : rayons de départ et d'arrivée, nombre de tours",
          G_WIRE, "WireframeCurves", "make_spiral_object"),
    Entry("AdvancedSurface_WfPolyline", "Polyligne", "Polyligne avec rayons de coin",
          G_WIRE, "WireframeCurves", "make_polyline_object"),
    Entry("AdvancedSurface_WfConnect", "Courbe de raccord", "Courbe de raccord G0/G1/G2 entre deux courbes",
          G_WIRE, "WireframeCurves", "make_connect_object"),
    Entry("AdvancedSurface_WfCorner", "Coin", "Arc de rayon donné entre deux droites coplanaires",
          G_WIRE, "WireframeCurves", "make_corner_object"),
    Entry("AdvancedSurface_WfSpine", "Spine", "Spline passant par les centres de courbes de section",
          G_WIRE, "WireframeCurves", "make_spine_object"),
    Entry("AdvancedSurface_WfExtremum", "Extremum", "Point extrême d'une courbe, d'une face ou d'un objet selon une direction",
          G_WIRE, "WireframeCurves", "make_extremum_object"),
    Entry("AdvancedSurface_WfBoundary", "Frontière", "Contour d'une face ou arête avec propagation en tangence",
          G_WIRE, "WireframeOps", "make_boundary_object"),
    Entry("AdvancedSurface_WfIntersection", "Intersection", "Section de deux éléments",
          G_WIRE, "WireframeOps", "make_intersection_object"),
    Entry("AdvancedSurface_WfProjection", "Projection", "Projection d'une courbe sur un support (normale ou direction)",
          G_WIRE, "WireframeOps", "make_projection_object"),
    Entry("AdvancedSurface_WfCombine", "Combinaison", "Courbe 3D à l'intersection de deux extrusions de courbes planes",
          G_WIRE, "WireframeOps", "make_combine_object"),
    Entry("AdvancedSurface_WfParallel", "Courbe parallèle", "Courbe parallèle à une courbe plane",
          G_WIRE, "WireframeOps", "make_parallel_object"),
    Entry("AdvancedSurface_ReflectLine", "Ligne de reflet", "Lignes de reflet d'une surface : angle constant avec une direction (cylindrique) ou depuis une origine (conique)",
          G_WIRE, "ReflectLine", "make_reflect_line_object"),
    # --- opérations hybrides ----------------------------------------------------------------------------------
    Entry("AdvancedSurface_Join", "Assembler", "Assemble courbes (jeux ≤ tolérance) ou faces (couture)",
          G_HYBRID, "HybridOps", "make_join_object"),
    Entry("AdvancedSurface_Split", "Découper", "Découpe un élément par un autre et garde un morceau",
          G_HYBRID, "HybridOps", "make_split_object"),
    Entry("AdvancedSurface_Trim", "Couper", "Coupe deux éléments l'un par l'autre et garde un morceau de chacun",
          G_HYBRID, "HybridOps", "make_trim_object"),
    Entry("AdvancedSurface_Healing", "Réparer", "Répare un volume ou une coque dans une tolérance",
          G_HYBRID, "HybridOps", "make_healing_object"),
    Entry("AdvancedSurface_Extrapolate", "Extrapoler", "Prolonge une courbe (G1/G2) ou le bord d'une face (G1)",
          G_HYBRID, "HybridTopo", "make_extrapolate_object"),
    Entry("AdvancedSurface_Untrim", "Restaurer", "Restauration (Untrim) : rend à une face sa surface support non découpée",
          G_HYBRID, "HybridTopo", "make_untrim_object"),
    Entry("AdvancedSurface_Disassemble", "Éclater", "Éclate un élément en faces ou arêtes",
          G_HYBRID, "HybridTopo", "make_disassemble_object"),
    Entry("AdvancedSurface_Invert", "Inverser", "Inverse l'orientation d'une courbe ou la normale d'une face",
          G_HYBRID, "HybridTopo", "make_invert_object"),
    Entry("AdvancedSurface_Near", "Plus proche", "Choisit l'élément d'un groupe le plus proche d'un point ou d'un élément",
          G_HYBRID, "HybridTopo", "make_near_object"),
    # --- filets, développements --------------------------------------------------------------------------------
    Entry("AdvancedSurface_FaceFillet", "Filet face-face", "Filet ruban à bille roulante entre deux faces",
          G_FILLET, "RibbonFillet", "make_face_fillet_object"),
    Entry("AdvancedSurface_EdgeFillet", "Filet d'arêtes", "Filet d'arêtes d'un volume, rayon constant ou variable",
          G_FILLET, "RibbonFillet", "make_edge_fillet_object"),
    Entry("AdvancedSurface_Unfold", "Déplier", "Aplatit une face en minimisant la distorsion (rapport fourni)",
          G_FILLET, "DevelopOps", "make_unfold_object"),
    Entry("AdvancedSurface_Develop", "Développer", "Développe une surface développable (refuse sinon)",
          G_FILLET, "DevelopOps", "make_develop_object"),
    Entry("AdvancedSurface_Simplify", "Simplifier", "Fusionne les faces voisines de même surface support",
          G_FILLET, "DevelopOps", "make_simplify_object"),
    # --- analyse -----------------------------------------------------------------------------------------------
    Entry("AdvancedSurface_Comb", "Peigne de courbure", "Peigne de courbure d'une courbe (courbure max, rayon min, inflexions)",
          G_ANALYSIS, "AnalysisOps", "make_comb_object"),
    Entry("AdvancedSurface_ConnectChecker", "Contrôle de raccord", "Contrôle de continuité G0-G3 entre deux faces",
          G_ANALYSIS, "AnalysisOps", "make_connect_checker_object"),
    Entry("AdvancedSurface_DraftAnalysis", "Analyse de dépouille", "Dépouille des faces selon une direction de démoulage",
          G_ANALYSIS, "AnalysisOps", "make_draft_object"),
    Entry("AdvancedSurface_DistanceAnalysis", "Analyse de distance", "Distance minimale et maximale entre deux éléments",
          G_ANALYSIS, "AnalysisOps", "make_distance_object"),
    Entry("AdvancedSurface_CurvatureAnalysis", "Courbure surfacique", "Gauss, moyenne, extrêmes de courbure d'une face",
          G_ANALYSIS, "AnalysisOps", "make_curvature_object"),
    # --- GSO ---------------------------------------------------------------------------------------------------
    Entry("AdvancedSurface_Junction", "Jonction", "Jonction entre deux courbes avec points de couplage et tangence",
          G_GSO, "GsoOps", "make_junction_object"),
    Entry("AdvancedSurface_Bump", "Bosse", "Bosse C2 dans une zone fermée d'une face",
          G_GSO, "GsoOps", "make_bump_object"),
    Entry("AdvancedSurface_Wrap", "Report sur surface", "Reporte une courbe ou une face d'une surface sur une autre",
          G_GSO, "GsoOps", "make_wrap_object"),
    Entry("AdvancedSurface_Morph", "Morphing", "Déformation d'espace passant par des couples de points de contrôle",
          G_GSO, "GsoOps", "make_morph_object"),
    Entry("AdvancedSurface_SeatDiabolo", "Seat Diabolo", "Parois de dépouille de part et d'autre d'une courbe de joint",
          G_GSO, "GsoOps", "make_seat_diabolo_object"),
]

BY_COMMAND = {e.command: e for e in CATALOG}

#: icône CATIA (nom du fichier .bmp de ``resources/graphic/icons/normal``) de chaque commande ; vide = icône générique.
#: Les icônes ne sont pas dans le dépôt : ``tools/import_catia_icons.py`` les convertit depuis l'installation CATIA.
ICONS = {
    "AdvancedSurface_WfPlane": "I_Plane", "AdvancedSurface_WfLine": "I_Line", "AdvancedSurface_WfCircle": "I_Circle",
    "AdvancedSurface_WfPoint": "I_Point", "AdvancedSurface_WfConic": "I_Conic", "AdvancedSurface_WfHelix": "I_Helix",
    "AdvancedSurface_WfSpiral": "I_Spiral", "AdvancedSurface_WfPolyline": "I_AssembleMono", "AdvancedSurface_WfConnect": "I_ConnectCurve",
    "AdvancedSurface_WfCorner": "I_Corner", "AdvancedSurface_WfSpine": "I_Spine", "AdvancedSurface_WfExtremum": "I_Extremum",
    "AdvancedSurface_WfBoundary": "I_Boundary", "AdvancedSurface_WfIntersection": "I_Intersect",
    "AdvancedSurface_WfProjection": "I_Project", "AdvancedSurface_WfCombine": "I_Combine", "AdvancedSurface_WfParallel": "I_Parallel",
    "AdvancedSurface_ReflectLine": "I_ReflectLine",
    "AdvancedSurface_Join": "I_Join", "AdvancedSurface_Split": "I_Split", "AdvancedSurface_Trim": "I_Trim",
    "AdvancedSurface_Healing": "I_Healing", "AdvancedSurface_Extrapolate": "I_Extrapol", "AdvancedSurface_Untrim": "",
    "AdvancedSurface_Disassemble": "I_Disassemble", "AdvancedSurface_Invert": "I_ICMInvertLT", "AdvancedSurface_Near": "I_Near",
    "AdvancedSurface_FaceFillet": "I_FilletFaceFace", "AdvancedSurface_EdgeFillet": "I_FilletEdge",
    "AdvancedSurface_Unfold": "I_Unfold", "AdvancedSurface_Develop": "I_Develop", "AdvancedSurface_Simplify": "I_Simplification",
    "AdvancedSurface_Comb": "I_PorcupineCurvature", "AdvancedSurface_ConnectChecker": "I_ConnectChecker",
    "AdvancedSurface_DraftAnalysis": "I_AutoDraft", "AdvancedSurface_DistanceAnalysis": "I_ArrMinimumDistance",
    "AdvancedSurface_CurvatureAnalysis": "I_GaussianCurvature",
    "AdvancedSurface_Junction": "I_Junction", "AdvancedSurface_Bump": "I_Bump", "AdvancedSurface_Wrap": "I_Wrap",
    "AdvancedSurface_Morph": "I_ShapeMorphing", "AdvancedSurface_SeatDiabolo": "I_SeatDiabolo",
}


#: commandes historiques (hors catalogue) : même principe
LEGACY_ICONS = {
    "AdvancedSurface_Loft": "I_MultiSectionCmd", "AdvancedSurface_Sweep": "I_Sweep", "AdvancedSurface_Fill": "I_Fill",
    "AdvancedSurface_ThroughCurves": "I_CldMultiSection", "AdvancedSurface_Offset": "I_Offset",
    "AdvancedSurface_Blend": "I_SurfaceBlend", "AdvancedSurface_ConstructionPoint": "I_Point",
    "AdvancedSurface_ConstructionLine": "I_Line",
}


def icon_name(entry):
    return ICONS.get(entry.command, "")


def icon_for_command(command):
    """Nom de l'icône CATIA d'une commande (catalogue ou historique), '' si aucune."""
    return ICONS.get(command) or LEGACY_ICONS.get(command, "")


def all_icon_names():
    return sorted({n for n in list(ICONS.values()) + list(LEGACY_ICONS.values()) if n})


def command_names():
    return [e.command for e in CATALOG]


def by_group():
    """{groupe: [entrées]} dans l'ordre d'affichage."""
    return {g: [e for e in CATALOG if e.group == g] for g in GROUPS}


# ---------------------------------------------------------------------------------------------------------------------
# Disposition des barres d'outils, calquée sur l'atelier Generative Shape Design de CATIA
# (barres « Linéaires », « Surfaces », « Opérations », « Analyses », « Surfaces optimisées », « Formes développées »
# et leurs menus déroulants : Droite-Axe, Projection-Combinaison, Cercle-Conique, Courbes, Coin-Raccord,
# Joindre-Ajuster, Découpages, Congés).
# ---------------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Group:
    command: str            # identifiant de la commande de groupe (menu déroulant)
    label: str
    tooltip: str
    commands: tuple         # commandes du déroulant, la première est la commande par défaut


_A = "AdvancedSurface_"

LAYOUT = [
    ("Linéaires", [
        Group(_A + "GrpPoints", "Points", "Point (coordonnées, sur courbe, sur plan…) et point extrémum",
              (_A + "WfPoint", _A + "WfExtremum", _A + "ConstructionPoint")),
        Group(_A + "GrpLines", "Droite-Polyligne", "Droite et polyligne",
              (_A + "WfLine", _A + "WfPolyline", _A + "ConstructionLine")),
        _A + "WfPlane",
        Group(_A + "GrpProjection", "Projection-Combinaison", "Projection, combinaison et lignes de reflet",
              (_A + "WfProjection", _A + "WfCombine", _A + "ReflectLine")),
        _A + "WfIntersection",
        _A + "WfBoundary",
        Group(_A + "GrpCircleConic", "Cercle-Conique", "Cercle et conique", (_A + "WfCircle", _A + "WfConic")),
        Group(_A + "GrpCurves", "Courbes", "Hélice, spirale, spine et courbe parallèle",
              (_A + "WfHelix", _A + "WfSpiral", _A + "WfSpine", _A + "WfParallel")),
        Group(_A + "GrpCorner", "Coin-Raccord", "Coin et courbe de raccord", (_A + "WfCorner", _A + "WfConnect")),
    ]),
    ("Surfaces", [
        _A + "Sweep", _A + "Fill", _A + "Loft", _A + "ThroughCurves", _A + "Blend", _A + "Offset",
    ]),
    ("Opérations", [
        Group(_A + "GrpJoin", "Joindre-Ajuster", "Assembler, réparer, restaurer, éclater",
              (_A + "Join", _A + "Healing", _A + "Untrim", _A + "Disassemble")),
        Group(_A + "GrpSplit", "Découpages", "Découper et couper", (_A + "Split", _A + "Trim")),
        Group(_A + "GrpFillets", "Congés", "Filet face-face et filet d'arêtes", (_A + "FaceFillet", _A + "EdgeFillet")),
        _A + "Extrapolate",
        Group(_A + "GrpOrient", "Inverser-Proche", "Inverser l'orientation, élément le plus proche",
              (_A + "Invert", _A + "Near")),
        _A + "Simplify",
    ]),
    ("Analyses", [
        _A + "Comb",
        Group(_A + "GrpSurfaceAnalysis", "Analyses de surface", "Contrôle de raccord, courbure, dépouille, distance",
              (_A + "ConnectChecker", _A + "CurvatureAnalysis", _A + "DraftAnalysis", _A + "DistanceAnalysis")),
    ]),
    ("Surfaces optimisées", [
        _A + "Junction", _A + "Bump", _A + "Wrap", _A + "Morph", _A + "SeatDiabolo",
    ]),
    ("Formes développées", [
        _A + "Develop", _A + "Unfold",
    ]),
]


def layout_groups():
    """Les commandes de groupe (menus déroulants) de la disposition, dans l'ordre."""
    return [item for _title, items in LAYOUT for item in items if isinstance(item, Group)]


def layout_toolbar_items(items):
    """Identifiants de commandes d'une barre : commandes simples et commandes de groupe."""
    return [i.command if isinstance(i, Group) else i for i in items]


def layout_flat_commands(items):
    """Toutes les commandes d'une barre, déroulants déployés (pour les menus)."""
    out = []
    for i in items:
        out.extend(i.commands if isinstance(i, Group) else (i,))
    return out
