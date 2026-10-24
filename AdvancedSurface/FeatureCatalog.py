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
G_SURF = "Surfaces"

#: ordre d'affichage des groupes
GROUPS = [G_WIRE, G_SURF, G_HYBRID, G_FILLET, G_ANALYSIS, G_GSO]

CATALOG = [
    # --- fil de fer -------------------------------------------------------------------------------------------
    Entry("AdvancedSurface_WfPlane", "Plan", "Plan : 11 types (décalé, parallèle par un point, angle, trois points, équation, moyen…)",
          G_WIRE, "WireframeFeatures", "make_plane_object", "Plane"),
    Entry("AdvancedSurface_WfLine", "Droite", "Droite : 6 types (point-point, point-direction, angle/normale à une courbe, tangente, normale à une surface, bissectrice)",
          G_WIRE, "WireframeFeatures", "make_line_object", "Line"),
    Entry("AdvancedSurface_WfCircle", "Cercle", "Cercle : 7 modes (centre et rayon, 3 points, bitangent, tritangent…)",
          G_WIRE, "WireframeFeatures", "make_circle_object", "Circle"),
    Entry("AdvancedSurface_WfPoint", "Point", "Point : coordonnées, sur courbe, sur plan, sur surface, centre, tangent sur courbe, entre deux points",
          G_WIRE, "WireframeCurves", "make_point_object", "Point"),
    Entry("AdvancedSurface_WfConic", "Conique", "Conique par tangentes aux extrémités et paramètre, ou par point de passage",
          G_WIRE, "WireframeCurves", "make_conic_object", "Conic"),
    Entry("AdvancedSurface_MeanCurve", "Courbe moyenne", "Courbe à mi-chemin entre deux courbes (ou à un rapport donné)",
          G_WIRE, "CurveTools", "make_mean_curve_object", "MeanCurve"),
    Entry("AdvancedSurface_PolesCurve", "Courbe par pôles de surface", "Rangée de pôles d'une surface en courbe interpolée ou de contrôle",
          G_WIRE, "CurveTools", "make_poles_curve_object", "PolesCurve"),
    Entry("AdvancedSurface_ChamferCurve", "Chanfrein de courbes", "Segment de chanfrein entre deux courbes, à deux distances de leur intersection",
          G_WIRE, "CurveTools", "make_chamfer_curve_object", "ChamferCurve"),
    Entry("AdvancedSurface_VertexRound", "Congé de sommets", "Arrondit ou chanfreine les sommets d'une polyligne",
          G_WIRE, "CurveTools", "make_vertex_round_object", "VertexRound"),
    Entry("AdvancedSurface_Spline", "Spline", "Courbe par des points, avec contraintes de tangente et de courbure (Wilson-Fowler, fermeture, support)",
          G_WIRE, "CurveOps", "make_spline_object", "Spline"),
    Entry("AdvancedSurface_Offset3D", "Décalage de courbe 3D", "Décalage d'une courbe normalement à elle-même et à une direction de tirage",
          G_WIRE, "CurveOps", "make_offset3d_object", "Offset3D"),
    Entry("AdvancedSurface_Isoparametric", "Isoparamètre", "Courbe à u ou v constant d'une surface, par un point, dans une direction",
          G_WIRE, "CurveOps", "make_isoparametric_object", "Isoparametric"),
    Entry("AdvancedSurface_PointsPlanes", "Répétition de points et de plans", "Points (et plans normaux) régulièrement espacés sur une courbe",
          G_WIRE, "RepeatOps", "make_points_planes_object"),
    Entry("AdvancedSurface_PlanesBetween", "Plans entre deux autres", "Plans équidistants ou à pas angulaire constant entre deux plans",
          G_WIRE, "RepeatOps", "make_planes_between_object"),
    Entry("AdvancedSurface_ObjectRepetition", "Répétition d'objets", "Répète une fonction en faisant varier un de ses paramètres",
          G_HYBRID, "RepeatOps", "make_object_repetition_object"),
    Entry("AdvancedSurface_Law", "Loi", "Loi : distance entre une droite de référence et une courbe de définition",
          G_HYBRID, "LawOps", "make_law_object"),
    Entry("AdvancedSurface_WfHelix", "Hélice", "Hélice : rayon, pas, hauteur, dépouille, sens",
          G_WIRE, "WireframeCurves", "make_helix_object", "Helix"),
    Entry("AdvancedSurface_WfSpiral", "Spirale", "Spirale : rayons de départ et d'arrivée, nombre de tours",
          G_WIRE, "WireframeCurves", "make_spiral_object", "Spiral"),
    Entry("AdvancedSurface_WfPolyline", "Polydroite", "Polyligne avec rayons de coin",
          G_WIRE, "WireframeCurves", "make_polyline_object"),
    Entry("AdvancedSurface_WfConnect", "Courbe de raccordement", "Courbe de raccord G0/G1/G2 entre deux courbes",
          G_WIRE, "WireframeCurves", "make_connect_object", "Connect"),
    Entry("AdvancedSurface_WfCorner", "Coin", "Arc de rayon donné entre deux droites coplanaires",
          G_WIRE, "WireframeCurves", "make_corner_object", "Corner"),
    Entry("AdvancedSurface_WfSpine", "Armature", "Spline passant par les centres de courbes de section",
          G_WIRE, "WireframeCurves", "make_spine_object", "Spine"),
    Entry("AdvancedSurface_Extrude", "Extrusion", "Surface extrudée d'un profil selon une direction, sur deux dimensions ou symétrique",
          G_SURF, "PrimitiveOps", "make_extrude_object", "Extrude"),
    Entry("AdvancedSurface_Revolve", "Révolution", "Surface de révolution d'un profil autour d'un axe",
          G_SURF, "PrimitiveOps", "make_revolve_object", "Revolve"),
    Entry("AdvancedSurface_Sphere", "Sphère", "Sphère ou portion de sphère limitée par des angles de parallèle et de méridien",
          G_SURF, "PrimitiveOps", "make_sphere_object", "Sphere"),
    Entry("AdvancedSurface_Cylinder", "Cylindre", "Surface cylindrique définie par un point, une direction, un rayon et deux longueurs",
          G_SURF, "PrimitiveOps", "make_cylinder_object", "Cylinder"),
    Entry("AdvancedSurface_BlendSurface", "Surface de raccord", "Surface de raccord entre deux courbes portées par deux supports (point, tangence, courbure)",
          G_SURF, "BlendSurfaceFeature", "make_catia_blend_object", "Blend"),
    Entry("AdvancedSurface_CurveMesh", "Maillage de courbes", "Surface passant par deux familles de courbes qui se coupent (surface de Gordon)",
          G_SURF, "CurveMesh", "make_curve_mesh_object", "CurveMesh"),
    Entry("AdvancedSurface_SectionsSurface", "Surface par courbes", "Surface lissée par des sections ordonnées, avec continuité G0, G1 ou G2 aux extrémités",
          G_SURF, "SectionsSurface", "make_sections_surface_object", "Sections"),
    Entry("AdvancedSurface_Patch", "Patch", "Surface ajustée sur des points, des courbes et des bords, avec rigidité et surface de départ",
          G_SURF, "PatchOps", "make_patch_object", "Patch"),
    Entry("AdvancedSurface_EdgeSurface", "Surface par bords", "Surface de Coons passant exactement par 2, 3 ou 4 courbes ou bords",
          G_SURF, "BorderSurfaces", "make_edge_surface_object", "EdgeSurface"),
    Entry("AdvancedSurface_MergeSurfaces", "Fusionner les surfaces", "Fusionne deux faces qui partagent un côté en une seule surface lisse",
          G_HYBRID, "BorderSurfaces", "make_merge_surfaces_object", "MergeSurfaces"),
    Entry("AdvancedSurface_Ruled", "Surface réglée", "Surface engendrée par les droites joignant deux courbes (alignement par paramètre ou longueur d'arc)",
          G_SURF, "BasicSurfaces", "make_ruled_object", "Ruled"),
    Entry("AdvancedSurface_BoundedPlane", "Plan limité", "Face plane limitée par des courbes fermées planes (contour et trous)",
          G_SURF, "BasicSurfaces", "make_bounded_plane_object", "BoundedPlane"),
    Entry("AdvancedSurface_Tube", "Tube", "Conduite de diamètres extérieur et intérieur donnés le long d'un chemin",
          G_SURF, "BasicSurfaces", "make_tube_object", "Tube"),
    Entry("AdvancedSurface_Thicken", "Épaissir", "Transforme une surface en volume par épaisseur d'un ou des deux côtés",
          G_SURF, "BasicSurfaces", "make_thicken_object", "Thicken"),
    Entry("AdvancedSurface_PatchOpenings", "Boucher les ouvertures", "Bouche les ouvertures d'un ensemble de faces cousues par des faces planes ou remplies",
          G_SURF, "BasicSurfaces", "make_patch_openings_object", "PatchOpenings"),
    Entry("AdvancedSurface_OffsetSurface", "Décalage", "Surface parallèle à distance constante, avec inversion et lissage",
          G_SURF, "OffsetOps", "make_offset_object", "Offset"),
    Entry("AdvancedSurface_VariableOffset", "Décalage variable", "Surface décalée d'une distance qui varie selon des valeurs imposées en des sommets",
          G_SURF, "OffsetOps", "make_variable_offset_object", "VariableOffset"),
    Entry("AdvancedSurface_RoughOffset", "Décalage flou", "Surface décalée avec une déviation maximale choisie",
          G_SURF, "OffsetOps", "make_rough_offset_object", "RoughOffset"),
    Entry("AdvancedSurface_SweepSurface", "Balayage", "Surface de balayage : profil explicite avec surface de référence, deux guides ou direction d'extraction",
          G_SURF, "SweepFeature", "make_catia_sweep_object", "Sweep"),
    Entry("AdvancedSurface_Contour", "Contour", "Contour continu assemblé à partir de courbes portées par une surface",
          G_WIRE, "ContourOps", "make_contour_object", "Contour"),
    Entry("AdvancedSurface_WfExtremum", "Extremum", "Point extrême d'une courbe, d'une face ou d'un objet selon une direction",
          G_WIRE, "WireframeCurves", "make_extremum_object"),
    Entry("AdvancedSurface_WfBoundary", "Limite", "Courbe frontière d'une surface : propagation, limites",
          G_WIRE, "WireframeOps", "make_boundary_object", "Boundary"),
    Entry("AdvancedSurface_WfIntersection", "Intersection", "Section de deux éléments",
          G_WIRE, "WireframeOps", "make_intersection_object", "Intersection"),
    Entry("AdvancedSurface_WfProjection", "Projection", "Projection d'une courbe sur un support (normale ou direction)",
          G_WIRE, "WireframeOps", "make_projection_object", "Projection"),
    Entry("AdvancedSurface_WfCombine", "Combinaison", "Courbe 3D à l'intersection de deux extrusions de courbes planes",
          G_WIRE, "WireframeOps", "make_combine_object", "Combine"),
    Entry("AdvancedSurface_WfParallel", "Courbe parallèle", "Courbe parallèle à une courbe plane",
          G_WIRE, "WireframeOps", "make_parallel_object", "Parallel"),
    Entry("AdvancedSurface_ReflectLine", "Ligne de reflet", "Lignes de reflet d'une surface : angle constant avec une direction (cylindrique) ou depuis une origine (conique)",
          G_WIRE, "ReflectLine", "make_reflect_line_object", "ReflectLine"),
    # --- opérations hybrides ----------------------------------------------------------------------------------
    Entry("AdvancedSurface_Extract", "Extraction", "Extrait arêtes, faces ou sommets avec propagation (point, tangence, courbure), mode complémentaire, fédération",
          G_HYBRID, "ExtractOps", "make_extract_object"),
    Entry("AdvancedSurface_MultipleExtract", "Extraction multiple", "Extrait plusieurs éléments de même type en une seule fonction",
          G_HYBRID, "ExtractOps", "make_multiple_extract_object"),
    Entry("AdvancedSurface_Translate", "Translation", "Translation : direction et distance, point à point ou coordonnées ; répétition",
          G_HYBRID, "TransformOps", "make_translate_object"),
    Entry("AdvancedSurface_Rotate", "Rotation", "Rotation : axe et angle, axe et deux éléments, trois points ; répétition",
          G_HYBRID, "TransformOps", "make_rotate_object"),
    Entry("AdvancedSurface_Symmetry", "Symétrie", "Symétrie par rapport à un point, une droite ou un plan",
          G_HYBRID, "TransformOps", "make_symmetry_object"),
    Entry("AdvancedSurface_Scaling", "Facteur d'échelle", "Mise à l'échelle par rapport à un point ou un plan ; répétition",
          G_HYBRID, "TransformOps", "make_scaling_object"),
    Entry("AdvancedSurface_Affinity", "Affinité", "Affinité : rapports X, Y, Z dans un système d'axes (origine, plan XY, axe X)",
          G_HYBRID, "TransformOps", "make_affinity_object"),
    Entry("AdvancedSurface_AxisToAxis", "Changement de repère", "Positionne la géométrie d'un système d'axes dans un autre",
          G_HYBRID, "TransformOps", "make_axis_to_axis_object"),
    Entry("AdvancedSurface_Join", "Assemblage", "Assemble courbes (jeux ≤ tolérance) ou faces (couture)",
          G_HYBRID, "HybridOps", "make_join_object"),
    Entry("AdvancedSurface_Split", "Coupe", "Découpe un élément par un autre et garde un morceau",
          G_HYBRID, "HybridOps", "make_split_object"),
    Entry("AdvancedSurface_Trim", "Découpage assemblé", "Coupe deux éléments l'un par l'autre et garde un morceau de chacun",
          G_HYBRID, "HybridOps", "make_trim_object"),
    Entry("AdvancedSurface_Healing", "Ajustement", "Répare un volume ou une coque dans une tolérance",
          G_HYBRID, "HybridOps", "make_healing_object"),
    Entry("AdvancedSurface_Extrapolate", "Extrapolation", "Prolonge une courbe (G1/G2) ou le bord d'une face (G1)",
          G_HYBRID, "HybridTopo", "make_extrapolate_object"),
    Entry("AdvancedSurface_Untrim", "Restaurer", "Restauration (Untrim) : rend à une face sa surface support non découpée",
          G_HYBRID, "HybridTopo", "make_untrim_object"),
    Entry("AdvancedSurface_Disassemble", "Désassemblage", "Éclate un élément en faces ou arêtes",
          G_HYBRID, "HybridTopo", "make_disassemble_object"),
    Entry("AdvancedSurface_Invert", "Inversion d'orientation", "Inverse l'orientation d'une courbe ou la normale d'une face",
          G_HYBRID, "HybridTopo", "make_invert_object"),
    Entry("AdvancedSurface_Near", "Le plus près de", "Choisit l'élément d'un groupe le plus proche d'un point ou d'un élément",
          G_HYBRID, "HybridTopo", "make_near_object"),
    # --- filets, développements --------------------------------------------------------------------------------
    Entry("AdvancedSurface_ShapeFillet", "Congé de raccordement", "Congé bitangent entre deux supports, par rayon ou par corde",
          G_FILLET, "RibbonFillet", "make_shape_fillet_object", "ShapeFillet"),
    Entry("AdvancedSurface_VariableFillet", "Congé de rayon variable", "Congé d'arêtes dont le rayon est imposé en des sommets",
          G_FILLET, "RibbonFillet", "make_variable_fillet_object", "VariableFillet"),
    Entry("AdvancedSurface_ChordFillet", "Congé à longueur de corde", "Congé d'arêtes à corde constante (le rayon suit l'angle dièdre)",
          G_FILLET, "RibbonFillet", "make_chord_fillet_object", "ChordFillet"),
    Entry("AdvancedSurface_TritangentFillet", "Congé tritangent", "Congé tangent à deux faces et à une face retirée",
          G_FILLET, "RibbonFillet", "make_tritangent_fillet_object", "TritangentFillet"),
    Entry("AdvancedSurface_FaceFillet", "Congé face-face", "Filet ruban à bille roulante entre deux faces",
          G_FILLET, "RibbonFillet", "make_face_fillet_object", "FaceFillet"),
    Entry("AdvancedSurface_FaceChamfer", "Chanfrein de surfaces", "Chanfrein à deux distances entre deux faces, avec découpe et assemblage des supports",
          G_FILLET, "ChamferOps", "make_face_chamfer_object", "FaceChamfer"),
    Entry("AdvancedSurface_EdgeChamfer", "Chanfrein d'arêtes", "Chanfrein d'arêtes d'un volume, une ou deux distances",
          G_FILLET, "ChamferOps", "make_edge_chamfer_object", "EdgeChamfer"),
    Entry("AdvancedSurface_EdgeFillet", "Congé d'arête", "Filet d'arêtes d'un volume, rayon constant ou variable",
          G_FILLET, "RibbonFillet", "make_edge_fillet_object", "EdgeFillet"),
    Entry("AdvancedSurface_Unfold", "Dépliage", "Aplatit une face en minimisant la distorsion (rapport fourni)",
          G_FILLET, "DevelopOps", "make_unfold_object"),
    Entry("AdvancedSurface_Develop", "Développé", "Développe une surface développable (refuse sinon)",
          G_FILLET, "DevelopOps", "make_develop_object"),
    Entry("AdvancedSurface_Simplify", "Simplification de surface", "Fusionne les faces voisines de même surface support",
          G_FILLET, "DevelopOps", "make_simplify_object"),
    # --- analyse -----------------------------------------------------------------------------------------------
    Entry("AdvancedSurface_Comb", "Analyse de courbure", "Peigne de courbure d'une courbe (courbure max, rayon min, inflexions)",
          G_ANALYSIS, "AnalysisOps", "make_comb_object"),
    Entry("AdvancedSurface_Poles", "Pôles et nœuds", "Affiche les pôles, le polygone de contrôle et les nœuds d'une surface ou d'une courbe",
          G_ANALYSIS, "AnalysisOps", "make_poles_object", "Poles"),
    Entry("AdvancedSurface_HighlightLines", "Lignes de brillance", "Reflet de lignes lumineuses parallèles sur des faces (défauts de tangence et de courbure)",
          G_ANALYSIS, "HighlightLines", "make_highlight_lines_object", "HighlightLines"),
    Entry("AdvancedSurface_Zebra", "Zébra et environnement", "Rayures zébrées ou image d'environnement réfléchies sur des faces (continuité G0, G1, G2)",
          G_ANALYSIS, "ZebraAnalysis", "make_zebra_object", "Zebra"),
    Entry("AdvancedSurface_PointDeviation", "Écart de points", "Écart de points, d'un maillage ou d'un nuage à des surfaces, avec statistiques",
          G_ANALYSIS, "DeviationOps", "make_point_deviation_object", "PointDeviation"),
    Entry("AdvancedSurface_SurfaceDiagnostic", "Diagnostic de surface", "Détecte les raccords, paramétrages, ondulations et densités défectueux, avec la correction conseillée",
          G_ANALYSIS, "DiagnosticOps", "make_diagnostic_object", "SurfaceDiagnostic"),
    Entry("AdvancedSurface_ConnectChecker", "Analyse de connexion", "Contrôle de continuité G0-G3 entre deux faces",
          G_ANALYSIS, "AnalysisOps", "make_connect_checker_object"),
    Entry("AdvancedSurface_DraftAnalysis", "Analyse de dépouille", "Dépouille des faces selon une direction de démoulage",
          G_ANALYSIS, "AnalysisOps", "make_draft_object"),
    Entry("AdvancedSurface_DistanceAnalysis", "Analyse de distances", "Distance minimale et maximale entre deux éléments",
          G_ANALYSIS, "AnalysisOps", "make_distance_object"),
    Entry("AdvancedSurface_CurvatureAnalysis", "Analyse de courbure surfacique", "Courbure des faces en fausses couleurs : gaussienne, moyenne, maximale, rayon minimal ou maximal",
          G_ANALYSIS, "AnalysisOps", "make_curvature_object", "SurfaceCurvature"),
    # --- GSO ---------------------------------------------------------------------------------------------------
    Entry("AdvancedSurface_Junction", "Jonction", "Jonction entre deux courbes avec points de couplage et tangence",
          G_GSO, "GsoOps", "make_junction_object"),
    Entry("AdvancedSurface_MatchEdge", "Raccord d'arête", "Accorde le bord d'une surface à une arête, une face ou une courbe en G0, G1 ou G2",
          G_GSO, "MatchEdge", "make_match_edge_object", "MatchEdge"),
    Entry("AdvancedSurface_Bump", "Bombage", "Bosse C2 dans une zone fermée d'une face",
          G_GSO, "GsoOps", "make_bump_object"),
    Entry("AdvancedSurface_Wrap", "Déformation par courbe ou surface", "Reporte une courbe ou une face d'une surface sur une autre",
          G_GSO, "GsoOps", "make_wrap_object"),
    Entry("AdvancedSurface_Rebuild", "Reconstruire", "Courbe ou surface de degré et de nombre de points imposés (écart rapporté)",
          G_GSO, "NurbsStructureOps", "make_rebuild_object", "Rebuild"),
    Entry("AdvancedSurface_Fit", "Ajuster à la tolérance", "Réduit le nombre de points de contrôle tout en restant dans une tolérance",
          G_GSO, "NurbsStructureOps", "make_fit_object", "Fit"),
    Entry("AdvancedSurface_ChangeDegree", "Changer le degré", "Change le degré d'une courbe ou d'une surface (exact en augmentant)",
          G_GSO, "NurbsStructureOps", "make_change_degree_object", "ChangeDegree"),
    Entry("AdvancedSurface_Knots", "Nœuds", "Insère ou supprime des nœuds d'une courbe ou d'une surface",
          G_GSO, "NurbsStructureOps", "make_knots_object", "Knots"),
    Entry("AdvancedSurface_Fair", "Lissage", "Minimise l'énergie de flexion ou de variation de courbure d'une courbe ou d'une surface dans une tolérance",
          G_GSO, "FairingOps", "make_fair_object", "Fair"),
    Entry("AdvancedSurface_Flow", "Glisser le long d'une courbe", "Transporte courbes et faces d'une courbe de référence vers une courbe cible",
          G_GSO, "DeformOps", "make_flow_object", "Flow"),
    Entry("AdvancedSurface_SoftMove", "Déplacement progressif", "Déplace une zone de courbe ou de surface, l'effet s'atténuant avec la distance",
          G_GSO, "DeformOps", "make_soft_move_object", "SoftMove"),
    Entry("AdvancedSurface_GlobalDeform", "Déformation globale", "Torsion, effilement, flexion ou étirement autour d'un axe",
          G_GSO, "DeformOps", "make_global_deform_object", "GlobalDeform"),
    Entry("AdvancedSurface_Morph", "Déformation de formes", "Déformation d'espace passant par des couples de points de contrôle",
          G_GSO, "GsoOps", "make_morph_object"),
    Entry("AdvancedSurface_SeatDiabolo", "Diabolo", "Parois de dépouille de part et d'autre d'une courbe de joint",
          G_GSO, "GsoOps", "make_seat_diabolo_object"),
]

BY_COMMAND = {e.command: e for e in CATALOG}

#: icône CATIA (nom du fichier .bmp de ``resources/graphic/icons/normal``) de chaque commande ; vide = icône générique.
#: Les icônes ne sont pas dans le dépôt : ``tools/import_catia_icons.py`` les convertit depuis l'installation CATIA.
ICONS = {
    "AdvancedSurface_WfPlane": "I_Plane", "AdvancedSurface_WfLine": "I_Line", "AdvancedSurface_WfCircle": "I_Circle",
    "AdvancedSurface_WfPoint": "I_Point", "AdvancedSurface_WfConic": "I_Conic", "AdvancedSurface_WfHelix": "I_Helix",
    "AdvancedSurface_WfSpiral": "I_Spiral", "AdvancedSurface_Spline": "I_Spline", "AdvancedSurface_Offset3D": "I_3DCurveOffset", "AdvancedSurface_Law": "I_Law",
    "AdvancedSurface_ObjectRepetition": "I_Repeat", "AdvancedSurface_PointsPlanes": "I_Point", "AdvancedSurface_PlanesBetween": "I_Plane", "AdvancedSurface_Isoparametric": "I_StIsoparamCurve", "AdvancedSurface_WfPolyline": "I_AssembleMono", "AdvancedSurface_WfConnect": "I_ConnectCurve",
    "AdvancedSurface_WfCorner": "I_Corner", "AdvancedSurface_WfSpine": "I_Spine", "AdvancedSurface_Contour": "I_GSMContour", "AdvancedSurface_SweepSurface": "I_Sweep", "AdvancedSurface_SectionsSurface": "", "AdvancedSurface_CurveMesh": "", "AdvancedSurface_BlendSurface": "I_SurfaceBlend", "AdvancedSurface_Extrude": "I_ExtrudeSurfaceFromCurve", "AdvancedSurface_Revolve": "I_RevolutionSurface",
    "AdvancedSurface_Sphere": "I_Sphere", "AdvancedSurface_Cylinder": "I_Cylinder",
    "AdvancedSurface_OffsetSurface": "I_Offset", "AdvancedSurface_VariableOffset": "I_VarOffset", "AdvancedSurface_RoughOffset": "I_RoughOffset", "AdvancedSurface_WfExtremum": "I_Extremum",
    "AdvancedSurface_WfBoundary": "I_Boundary", "AdvancedSurface_WfIntersection": "U_Intersection",
    "AdvancedSurface_WfProjection": "I_Project", "AdvancedSurface_WfCombine": "I_Combine", "AdvancedSurface_WfParallel": "I_Parallel",
    "AdvancedSurface_ReflectLine": "I_ReflectLine",
    "AdvancedSurface_Translate": "I_Translate", "AdvancedSurface_Rotate": "I_Rotate", "AdvancedSurface_Symmetry": "I_Symmetry",
    "AdvancedSurface_Scaling": "I_Scaling", "AdvancedSurface_Affinity": "I_Affinity", "AdvancedSurface_AxisToAxis": "I_TranslationRotation",
    "AdvancedSurface_Extract": "I_Extract", "AdvancedSurface_MultipleExtract": "I_ExtractMultiContour",
    "AdvancedSurface_Join": "I_Join", "AdvancedSurface_Split": "I_Split", "AdvancedSurface_Trim": "I_Trim",
    "AdvancedSurface_Healing": "I_Healing", "AdvancedSurface_Extrapolate": "I_Extrapol", "AdvancedSurface_Untrim": "",
    "AdvancedSurface_Disassemble": "I_Disassemble", "AdvancedSurface_Invert": "I_ICMInvertLT", "AdvancedSurface_Near": "I_Near",
    "AdvancedSurface_ShapeFillet": "I_Fillet", "AdvancedSurface_VariableFillet": "I_FilletVariable",
    "AdvancedSurface_ChordFillet": "I_SurChordalFillet", "AdvancedSurface_TritangentFillet": "I_FilletRemoveFace", "AdvancedSurface_FaceFillet": "I_FilletFaceFace", "AdvancedSurface_EdgeFillet": "I_FilletEdge",
    "AdvancedSurface_Unfold": "I_Unfold", "AdvancedSurface_Develop": "I_Develop", "AdvancedSurface_Simplify": "I_Simplification",
    "AdvancedSurface_Thicken": "", "AdvancedSurface_PatchOpenings": "", "AdvancedSurface_Ruled": "", "AdvancedSurface_BoundedPlane": "", "AdvancedSurface_Tube": "", "AdvancedSurface_HighlightLines": "", "AdvancedSurface_Zebra": "", "AdvancedSurface_SurfaceDiagnostic": "", "AdvancedSurface_Patch": "", "AdvancedSurface_FaceChamfer": "", "AdvancedSurface_EdgeChamfer": "", "AdvancedSurface_EdgeSurface": "", "AdvancedSurface_MergeSurfaces": "", "AdvancedSurface_PointDeviation": "", "AdvancedSurface_MeanCurve": "", "AdvancedSurface_PolesCurve": "", "AdvancedSurface_ChamferCurve": "", "AdvancedSurface_VertexRound": "", "AdvancedSurface_Flow": "", "AdvancedSurface_SoftMove": "", "AdvancedSurface_GlobalDeform": "", "AdvancedSurface_Rebuild": "", "AdvancedSurface_Fit": "", "AdvancedSurface_ChangeDegree": "", "AdvancedSurface_Knots": "", "AdvancedSurface_Fair": "", "AdvancedSurface_Poles": "", "AdvancedSurface_Comb": "I_PorcupineCurvature", "AdvancedSurface_ConnectChecker": "I_ConnectChecker",
    "AdvancedSurface_DraftAnalysis": "I_AutoDraft", "AdvancedSurface_DistanceAnalysis": "I_ArrMinimumDistance",
    "AdvancedSurface_CurvatureAnalysis": "I_GaussianCurvature",
    "AdvancedSurface_Junction": "I_Junction", "AdvancedSurface_MatchEdge": "", "AdvancedSurface_Bump": "I_Bump", "AdvancedSurface_Wrap": "I_Wrap",
    "AdvancedSurface_Morph": "I_ShapeMorphing", "AdvancedSurface_SeatDiabolo": "I_SeatDiabolo",
}


#: commandes historiques (hors catalogue) : même principe
LEGACY_ICONS = {
    "AdvancedSurface_GrpConstruction": "G_Construction", "AdvancedSurface_GrpDeform": "I_ShapeMorphing", "AdvancedSurface_GrpMoreElements": "I_Extremum",
    "AdvancedSurface_GrpSpecialCurves": "I_Helix", "AdvancedSurface_GrpWireOps": "U_Intersection",
    "AdvancedSurface_GrpExtract": "I_Extract", "AdvancedSurface_GrpExtrudes": "I_ExtrudeSurfaceFromCurve",
    "AdvancedSurface_GrpSweeps": "I_Sweep", "AdvancedSurface_GrpMultiSections": "I_MultiSectionCmd",
    "AdvancedSurface_GrpOffsets": "I_Offset", "AdvancedSurface_GrpJoin": "I_Join", "AdvancedSurface_GrpSplit": "I_Split",
    "AdvancedSurface_GrpFillets": "I_Fillet", "AdvancedSurface_GrpTransform": "I_Translate",
    "AdvancedSurface_GrpOrient": "I_ICMInvertLT", "AdvancedSurface_GrpRepeat": "I_Repeat",
    "AdvancedSurface_GrpAnalysis": "I_ConnectChecker",     # icônes des menus déroulants de la barre « Éléments de construction »
    "AdvancedSurface_Loft": "I_MultiSectionCmd", "AdvancedSurface_Sweep": "I_Sweep", "AdvancedSurface_Fill": "I_Fill",
    "AdvancedSurface_ThroughCurves": "I_CldMultiSection", "AdvancedSurface_Offset": "I_Offset",
    "AdvancedSurface_Blend": "I_SurfaceBlend", "AdvancedSurface_ConstructionPoint": "I_Point",
    "AdvancedSurface_ConstructionLine": "I_Line",
}


def icon_name(entry):
    return ICONS.get(entry.command, "")


#: icônes NX (``ugres.dll``, voir ``tools/import_nx_icons.py``) pour les commandes sans icône CATIA : commande -> nom NX
NX_ICONS = {
    "AdvancedSurface_Thicken": "thicken", "AdvancedSurface_PatchOpenings": "patch",
    "AdvancedSurface_Ruled": "ruled", "AdvancedSurface_BoundedPlane": "boundplane", "AdvancedSurface_Tube": "tube",
    "AdvancedSurface_HighlightLines": "highlight_lines",
    "AdvancedSurface_SectionsSurface": "thrucurves",
    "AdvancedSurface_CurveMesh": "thrucurvemesh",
    "AdvancedSurface_MatchEdge": "match_edge",
    "AdvancedSurface_Poles": "spline_poles",
    "AdvancedSurface_Untrim": "restore", "AdvancedSurface_GrpMoreSurfaces": "ruled",
}


#: icônes de Rhino 4 (aide de Rhino, dossier icons/rhino) pour les fonctions venues de Rhino
RHINO_ICONS = {
    "AdvancedSurface_Zebra": "zebra", "AdvancedSurface_SurfaceDiagnostic": "Check", "AdvancedSurface_MeanCurve": "MeanCurve", "AdvancedSurface_PolesCurve": "extractcontrolpolygon", "AdvancedSurface_ChamferCurve": "chamfer", "AdvancedSurface_VertexRound": "FilletCorners", "AdvancedSurface_GrpCurveTools": "MeanCurve", "AdvancedSurface_Flow": "flow", "AdvancedSurface_SoftMove": "SoftEditSrf", "AdvancedSurface_GlobalDeform": "bend", "AdvancedSurface_Patch": "patch", "AdvancedSurface_FaceChamfer": "chamfersrf", "AdvancedSurface_EdgeChamfer": "chamfer", "AdvancedSurface_EdgeSurface": "edgesrf", "AdvancedSurface_MergeSurfaces": "mergesrf", "AdvancedSurface_PointDeviation": "PointDeviation", "AdvancedSurface_Rebuild": "rebuild", "AdvancedSurface_Fit": "fitsrf",
    "AdvancedSurface_ChangeDegree": "changedegree", "AdvancedSurface_Knots": "insertknot", "AdvancedSurface_Fair": "fair", "AdvancedSurface_GrpNurbs": "rebuild",
}


def rhino_icon_for_command(command):
    """Nom de l'icône Rhino d'une commande sans icône CATIA ni NX, '' si aucune."""
    return RHINO_ICONS.get(command, "")


def nx_icon_for_command(command):
    """Nom de l'icône NX d'une commande sans icône CATIA, '' si aucune."""
    return NX_ICONS.get(command, "")


def all_nx_icon_names():
    return sorted({n for n in NX_ICONS.values() if n})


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
    ("Éléments de construction", [
        Group(_A + "GrpConstruction", "Éléments de construction", "Point, droite, plan, cercle et spline",
              (_A + "WfPoint", _A + "WfLine", _A + "WfPlane", _A + "WfCircle", _A + "Spline")),
        Group(_A + "GrpMoreElements", "Autres éléments", "Répétition de points et de plans, extremum, plans entre deux autres, polyligne",
              (_A + "PointsPlanes", _A + "WfExtremum", _A + "PlanesBetween", _A + "WfPolyline",
               _A + "ConstructionPoint", _A + "ConstructionLine")),
        Group(_A + "GrpSpecialCurves", "Courbes spéciales", "Coin, courbe de raccord, conique, hélice, spirale, armature et contour",
              (_A + "WfCorner", _A + "WfConnect", _A + "WfConic", _A + "WfHelix", _A + "WfSpiral", _A + "WfSpine", _A + "Contour")),
    ]),
    ("Opérations filaires", [
        Group(_A + "GrpWireOps", "Opérations filaires", "Intersection, projection, courbe parallèle, décalage de courbe 3D, combinaison, ligne de reflet et isoparamétrique",
              (_A + "WfIntersection", _A + "WfProjection", _A + "WfParallel", _A + "Offset3D", _A + "WfCombine",
               _A + "ReflectLine", _A + "Isoparametric")),
        Group(_A + "GrpExtract", "Extraction", "Limite, extraction et extraction multiple",
              (_A + "WfBoundary", _A + "Extract", _A + "MultipleExtract")),
        Group(_A + "GrpCurveTools", "Outils de courbes", "Courbe moyenne, courbe par pôles de surface, chanfrein de courbes et congé de sommets",
              (_A + "MeanCurve", _A + "PolesCurve", _A + "ChamferCurve", _A + "VertexRound")),
    ]),
    ("Surfaces", [
        Group(_A + "GrpExtrudes", "Extrusion", "Extrusion, révolution, sphère et cylindre",
              (_A + "Extrude", _A + "Revolve", _A + "Sphere", _A + "Cylinder")),
        Group(_A + "GrpSweeps", "Balayage", "Balayage et balayage de l'ancienne boîte", (_A + "SweepSurface", _A + "Sweep")),
        Group(_A + "GrpMultiSections", "Multi-sections", "Multi-sections, surface par courbes et maillage de courbes",
              (_A + "Loft", _A + "SectionsSurface", _A + "CurveMesh")),
        _A + "Fill", _A + "BlendSurface",
        Group(_A + "GrpOffsets", "Décalage", "Décalage, décalage variable et décalage flou",
              (_A + "OffsetSurface", _A + "VariableOffset", _A + "RoughOffset")),
        Group(_A + "GrpMoreSurfaces", "Plus", "Surface réglée, plan limité, tube, boucher les ouvertures, épaissir, patch et surface par bords",
              (_A + "Ruled", _A + "BoundedPlane", _A + "Tube", _A + "PatchOpenings", _A + "Thicken", _A + "Patch", _A + "EdgeSurface")),
    ]),
    ("Opérations de surface", [
        Group(_A + "GrpJoin", "Joindre-Ajuster", "Assembler, réparer, restaurer, éclater, fusionner",
              (_A + "Join", _A + "Healing", _A + "Untrim", _A + "Disassemble", _A + "MergeSurfaces")),
        Group(_A + "GrpSplit", "Découpages", "Découper et couper", (_A + "Split", _A + "Trim")),
        Group(_A + "GrpFillets", "Congés", "Congés de raccordement, d'arête, de rayon variable, à corde, face-face et chanfreins",
              (_A + "ShapeFillet", _A + "EdgeFillet", _A + "VariableFillet", _A + "ChordFillet", _A + "FaceFillet",
               _A + "TritangentFillet", _A + "FaceChamfer", _A + "EdgeChamfer")),
        Group(_A + "GrpTransform", "Transformations", "Translation, rotation, symétrie, facteur d'échelle, affinité, changement de repère",
              (_A + "Translate", _A + "Rotate", _A + "Symmetry", _A + "Scaling", _A + "Affinity", _A + "AxisToAxis")),
        _A + "Extrapolate",
        Group(_A + "GrpOrient", "Inverser-Proche", "Inverser l'orientation, élément le plus proche",
              (_A + "Invert", _A + "Near")),
        _A + "Simplify",
        Group(_A + "GrpRepeat", "Répétition-Loi", "Répétition d'objets et loi", (_A + "ObjectRepetition", _A + "Law")),
    ]),
    ("Édition de surface", [
        _A + "MatchEdge", _A + "Bump",
        Group(_A + "GrpDeform", "Déformations", "Déformation de formes, report sur une surface, glisser, déplacement progressif et déformation globale",
              (_A + "Morph", _A + "Wrap", _A + "Flow", _A + "SoftMove", _A + "GlobalDeform")),
        Group(_A + "GrpNurbs", "Structure NURBS", "Reconstruire, ajuster à la tolérance, changer le degré, éditer les nœuds et lisser",
              (_A + "Rebuild", _A + "Fit", _A + "ChangeDegree", _A + "Knots", _A + "Fair")),
    ]),
    ("Analyse", [
        Group(_A + "GrpAnalysis", "Analyse", "Contrôle de raccord, peigne de courbure, courbure, dépouille, distance",
              (_A + "ConnectChecker", _A + "Comb", _A + "CurvatureAnalysis", _A + "DraftAnalysis", _A + "DistanceAnalysis",
               _A + "Poles", _A + "HighlightLines", _A + "Zebra", _A + "PointDeviation", _A + "SurfaceDiagnostic")),
    ]),
    ("Formes développées", [
        _A + "Unfold", _A + "Develop",
    ]),
    ("Gabarits BiW", [
        _A + "Junction", _A + "SeatDiabolo",
    ]),
]

#: Menu « Insertion » (celui de CATIA) : sous-menus et commandes dans l'ordre de l'aide en ligne CATIA GSD
MENU_TITLE = "Insertion"
MENU_LAYOUT = [
    ("Fil de fer", [_A + "WfPoint", _A + "PointsPlanes", _A + "WfExtremum", _A + "ConstructionPoint", _A + "WfLine", _A + "WfPolyline",
                    _A + "ConstructionLine", _A + "WfPlane", _A + "PlanesBetween", _A + "WfProjection", _A + "WfCombine", _A + "ReflectLine",
                    _A + "WfIntersection", _A + "WfParallel", _A + "Offset3D", _A + "WfCircle", _A + "WfCorner", _A + "WfConnect",
                    _A + "WfConic", _A + "Spline", _A + "WfHelix", _A + "WfSpiral", _A + "WfSpine",
                    _A + "Contour", _A + "Isoparametric", _A + "MeanCurve", _A + "PolesCurve", _A + "ChamferCurve", _A + "VertexRound"]),
    ("Surfaces", [_A + "Extrude", _A + "Revolve", _A + "Sphere", _A + "Cylinder", _A + "OffsetSurface", _A + "VariableOffset", _A + "RoughOffset", _A + "Sweep", _A + "SweepSurface", _A + "Fill", _A + "Ruled", _A + "BoundedPlane", _A + "Tube", _A + "Thicken", _A + "PatchOpenings", _A + "Patch", _A + "EdgeSurface", _A + "Loft", _A + "SectionsSurface", _A + "CurveMesh", _A + "BlendSurface"]),
    ("Opérations", [_A + "Join", _A + "Healing", _A + "Untrim", _A + "Disassemble", _A + "MergeSurfaces", _A + "Split", _A + "Trim",
                    _A + "WfBoundary", _A + "Extract", _A + "MultipleExtract", _A + "ShapeFillet", _A + "EdgeFillet", _A + "VariableFillet", _A + "ChordFillet", _A + "FaceFillet",
                    _A + "TritangentFillet", _A + "FaceChamfer", _A + "EdgeChamfer", _A + "Translate", _A + "Rotate",
                    _A + "Symmetry", _A + "Scaling", _A + "Affinity", _A + "AxisToAxis", _A + "Extrapolate", _A + "Invert",
                    _A + "Near", _A + "Simplify", _A + "ObjectRepetition", _A + "Law"]),
    ("Analyse", [_A + "ConnectChecker", _A + "CurvatureAnalysis", _A + "DraftAnalysis", _A + "Comb", _A + "Poles", _A + "HighlightLines",
                 _A + "Zebra", _A + "DistanceAnalysis", _A + "PointDeviation", _A + "SurfaceDiagnostic"]),
    ("Surfaces optimisées", [_A + "Bump", _A + "Wrap", _A + "Morph", _A + "Flow", _A + "SoftMove", _A + "GlobalDeform", _A + "MatchEdge"]),
    ("Structure NURBS", [_A + "Rebuild", _A + "Fit", _A + "ChangeDegree", _A + "Knots", _A + "Fair"]),
    ("Formes développées", [_A + "Unfold", _A + "Develop"]),
    ("Gabarits BiW", [_A + "Junction", _A + "SeatDiabolo"]),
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
