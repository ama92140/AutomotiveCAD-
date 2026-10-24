# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Schéma des propriétés d'une feature (interface déclarative, §11.2)

Déduit d'un objet FreeCAD la liste de ses champs éditables (groupe « AdvancedSurface », hors propriétés de
résultat), leur type d'éditeur, leurs choix et leur info-bulle ; convertit valeurs FreeCAD <-> valeurs simples ;
remplit les champs de sélection depuis la sélection courante ; filtre les liens inutiles selon le sous-type.
Aucun import Qt/FreeCADGui : testable en console.
"""

from dataclasses import dataclass, field

GROUP = "AdvancedSurface"

#: propriétés techniques ajoutées par le cadre de build (jamais éditées à la main)
RESULT_PROPERTIES = frozenset({
    "OperationSuccess", "OperationWarnings", "OperationErrors", "OperationMetricsJson", "ValidationStatusJson",
    "AsAlgoLevel", "AsDiagnosticsJson", "AsJournalJson",
})

_KINDS = {
    "App::PropertyLinkSub": "link",
    "App::PropertyLinkSubList": "linklist",
    "App::PropertyLinkList": "objlist",
    "App::PropertyFloat": "float",
    "App::PropertyFloatConstraint": "float",
    "App::PropertyDistance": "float",
    "App::PropertyInteger": "int",
    "App::PropertyBool": "bool",
    "App::PropertyEnumeration": "enum",
    "App::PropertyVector": "vector",
    "App::PropertyVectorList": "vectorlist",
    "App::PropertyFloatList": "floatlist",
    "App::PropertyFile": "file",
}

SELECTION_KINDS = ("link", "linklist", "objlist", "splinetable")

#: champs dont l'éditeur est un tableau (liste d'objets) : (feature, champ) -> (titre de la colonne, boutons (libellé, action))
#: actions : ``after`` / ``before`` / ``replace`` (mode du prochain clic dans la vue) et ``delete`` (retire la ligne choisie)
TABLES = {
    ("Spine", "Curves"): ("Section/Plan", (("Remplacer", "replace"), ("Supprimer", "delete"), ("Ajouter", "after"))),
    ("Spine", "Guides"): ("Guide", (("Remplacer", "replace"), ("Supprimer", "delete"), ("Ajouter", "after"))),
    ("Contour", "Curves"): ("Courbes", (("Ajouter après", "after"), ("Ajouter avant", "before"), ("Remplacer", "replace"),
                                         ("Supprimer", "delete"))),
}

#: type d'éditeur imposé à un champ (le tableau de points d'une spline regroupe cinq propriétés)
KIND_OVERRIDES = {("Spline", "Points"): "splinetable"}

#: propriétés prises en charge par un autre éditeur (pas de ligne de panneau propre)
DROPPED = {"Spline": ("TangentDirs", "Tensions", "CurvatureDirs", "CurvatureRadii")}

#: champs repliés derrière le bouton « Voir les paramètres >> »
ADVANCED = {"Spline": ("WilsonFowler", "StartDirection", "EndDirection")}


def table_config(entry_kind, name):
    return TABLES.get((entry_kind, name))


def prepare_fields(entry_kind, fields):
    """Applique les types d'éditeur imposés et retire les champs pris en charge par un autre éditeur."""
    dropped = DROPPED.get(entry_kind, ())
    out = []
    for f in fields:
        if f.name in dropped:
            continue
        kind = KIND_OVERRIDES.get((entry_kind, f.name))
        if kind:
            f.kind = kind
        out.append(f)
    return out


def new_spline_row(link):
    return {"point": link, "tangent": None, "tension": 1.0, "cdir": None, "radius": 0.0}

#: liens nécessaires par sous-type du Point (les autres champs de sélection sont masqués)
POINT_LINKS = {
    "Coordonnées": (), "Entre deux points": ("Support",), "Sur plan": ("RefPlane", "ProjSurface"), "Sur courbe": ("Line1",),
    "Sur surface": ("RefSurface",), "Centre du cercle / de la sphère / de l'ellipse": ("Line1",), "Tangent sur courbe": ("Line1",),
}


#: Champs affichés par sous-type pour les features à plusieurs modes de création (comme la boîte « Définition de point » de
#: CATIA : on choisit le type en haut, seuls les champs de ce type s'affichent). ``SubType`` est toujours affiché en tête ;
#: ``COMMON`` s'ajoute à tous les sous-types. Un sous-type absent de la table affiche tous les champs.
SUBTYPE_FIELDS = {
    "Point": {
        "Coordonnées": ("Point1", "RefPoint", "RefAxes"),
        "Sur courbe": ("Line1", "CurveMode", "Direction", "Distance", "Ratio", "Euclidean", "RefPoint", "FromEnd"),
        "Sur plan": ("RefPlane", "PlaneH", "PlaneV", "RefPoint", "ProjSurface"),
        "Sur surface": ("RefSurface", "Direction", "Distance", "RefPoint"),
        "Centre du cercle / de la sphère / de l'ellipse": ("Line1",),
        "Tangent sur courbe": ("Line1", "Direction", "Solution"),
        "Entre deux points": ("Point1", "Point2", "Ratio", "Support", "FromEnd"),
    },
    "Plane": {
        "Décalé": ("RefPlane", "Distance"),
        "Parallèle par un point": ("RefPlane", "Point1"),
        "Angle/Normal à un plan": ("AxisLine", "RefPlane", "Angle", "ProjectAxis"),
        "Par trois points": ("Point1", "Point2", "Point3"),
        "Par deux droites": ("Line1", "Line2", "ForbidNonCoplanar"),
        "Par un point et une droite": ("Point1", "Line1"),
        "Par une courbe plane": ("Line1",),
        "Normale à une courbe": ("Line1", "RefPoint"),
        "Tangent à une surface": ("RefSurface", "RefPoint"),
        "Equation": ("EqA", "EqB", "EqC", "EqD", "RefPoint", "RefAxes"),
        "Moyen": ("Points",),
    },
    "Corner": {
        "Coin sur support": ("OnVertex", "Line1", "Trim1", "Line2", "Trim2", "Support", "Radius"),
        "Coin en 3D": ("OnVertex", "Line1", "Trim1", "Line2", "Trim2", "DirRef", "Radius"),
    },
    "Connect": {
        "Normal": ("ConnPoint1", "Line1", "Continuity", "Tension1", "ConnPoint2", "Line2", "Continuity2", "Tension2",
                   "TrimSupports"),
        "Courbe de référence": ("RefCurve", "ConnPoint1", "Line1", "Continuity", "Tension1", "ConnPoint2", "Line2",
                                "Continuity2", "Tension2", "TrimSupports"),
    },
    "Sweep": {
        "Avec surface de référence": ("Profile", "Guide1", "RefSurface", "DraftAngle"),
        "Avec deux courbes guides": ("Profile", "Guide1", "Guide2"),
        "Avec direction d'extraction": ("Profile", "Guide1", "DraftDirection", "DraftAngle"),
        "Ligne/Deux limites": ("Guide1", "Guide2", "Length1", "Length2"),
        "Ligne/Limite et médiane": ("Guide1", "Guide2", "MedianCurve"),
        "Ligne/Avec surface de référence": ("Guide1", "RefSurface", "DraftAngle", "Length1", "Length2"),
        "Ligne/Avec courbe de référence": ("Guide1", "Guide2", "DraftAngle", "Length1", "Length2"),
        "Ligne/Avec surface de tangence": ("Guide1", "RefSurface", "Length1"),
        "Ligne/Avec direction de dépouille": ("Guide1", "DraftDirection", "DraftAngle", "Length1", "Length2"),
        "Ligne/Avec deux surfaces de tangence": ("Guide1", "RefSurface", "RefSurface2"),
        "Conique/Deux courbes guides": ("Guide1", "RefSurface", "DraftAngle", "Guide2", "RefSurface2", "Angle2", "ConicParam"),
        "Conique/Trois courbes guides": ("Guide1", "RefSurface", "DraftAngle", "Guide2", "Guide3", "RefSurface2", "Angle2"),
        "Conique/Quatre courbes guides": ("Guide1", "RefSurface", "DraftAngle", "Guide2", "Guide3", "Guide4"),
        "Conique/Cinq courbes guides": ("Guide1", "Guide2", "Guide3", "Guide4", "Guide5"),
        "Cercle/Trois guides": ("Guide1", "Guide2", "Guide3"),
        "Cercle/Deux guides et rayon": ("Guide1", "Guide2", "Radius"),
        "Cercle/Centre et deux angles": ("Guide1", "Guide2", "DraftAngle", "Angle2"),
        "Cercle/Centre et rayon": ("Guide1", "Radius"),
        "Cercle/Deux guides et surface de tangence": ("Guide1", "RefSurface", "Guide2"),
        "Cercle/Une guide et surface de tangence": ("Guide1", "RefSurface", "Radius"),
        "Cercle/Courbe limite et surface de tangence": ("Guide1", "RefSurface", "Radius", "DraftAngle", "Angle2"),
    },
    "Projection": {
        "Normale": ("Line1", "Line2", "NearestSolution", "Smoothing"),
        "Selon une direction": ("Line1", "Line2", "Direction", "NearestSolution", "Smoothing"),
    },
    "Combine": {
        "Normales": ("Line1", "Line2", "NearestSolution"),
        "Selon des directions": ("Line1", "Line2", "Direction", "Direction2", "NearestSolution"),
    },
    "ReflectLine": {
        "Cylindriques": ("Face1", "Direction", "Angle", "AngleReference"),
        "Conique": ("Face1", "Origin", "Angle", "AngleReference"),
    },
    "Line": {
        "Point-Point": ("Point1", "Point2", "Support"),
        "Point-Direction": ("Point1", "Direction", "Support"),
        "Angle/Normale à une courbe": ("Line1", "Support", "RefPoint", "Angle", "OnSupport"),
        "Tangente": ("Line1", "Line2", "Support", "TangentMode"),
        "Normale à une surface": ("RefSurface", "RefPoint"),
        "Bissectrice": ("Line1", "Line2", "BisectorPoint", "Support"),
    },
    "Circle": {
        "Centre - Rayon": ("Center", "Support", "Radius", "OnSupport", "AxisManual", "Normal"),
        "Centre - Point": ("Center", "Point1", "Support", "OnSupport", "AxisManual", "Normal"),
        "2 Points - Rayon": ("Point1", "Point2", "Support", "Radius", "OnSupport", "AxisManual", "Normal"),
        "3 Points": ("Point1", "Point2", "Point3", "OnSupport3", "Support", "AxisManual", "Normal"),
        "Center - Axe": ("Line1", "Point1", "Radius", "ProjectPoint", "AxisManual", "Normal"),
        "Bitangent - Rayon": ("Line1", "Trim1", "Line2", "Trim2", "Support", "Radius", "AxisManual", "Normal"),
        "Bitangent - Point": ("Line1", "Trim1", "Line2", "Trim2", "Point1", "Support", "AxisManual", "Normal"),
        "Tritangent": ("Line1", "Trim1", "Line2", "Line3", "Trim3", "Support", "AxisManual", "Normal"),
        "Centre - Tangente": ("CenterElement", "Line1", "Support", "Radius", "AxisManual", "Normal"),
    },
}

#: ordre des lignes du panneau quand il diffère de l'ordre de première apparition dans ``SUBTYPE_FIELDS`` (le type d'abord ;
#: les sections « Référence » et « Projection » en dernier, comme dans la boîte de CATIA)
FIELD_ORDER = {
    "Thicken": ("Elements", "Offset1", "Offset2", "Reverse"),
    "PatchOpenings": ("Elements", "Edges", "Tolerance", "Assemble", "MakeSolid"),
    "Ruled": ("Curve1", "Curve2", "Alignment"), "BoundedPlane": ("Boundary",),
    "Tube": ("Path", "OuterDiameter", "InnerDiameter", "Output"),
    "HighlightLines": ("Elements", "Direction", "Count", "Spacing", "Offset", "Direction2", "Grid"),
    "SurfaceCurvature": ("Elements", "Mode", "AutoRange", "BlueValue", "RedValue", "Precision"),
    "Rebuild": ("Elements", "DegreeU", "DegreeV", "PointsU", "PointsV"),
    "Fit": ("Elements", "Tolerance", "DegreeU", "DegreeV", "MaxPoints"),
    "ChangeDegree": ("Elements", "DegreeU", "DegreeV"),
    "Knots": ("Elements", "Mode", "Direction", "Automatic", "Parameter", "Tolerance"),
    "Fair": ("Elements", "Energy", "Tolerance", "Edges"),
    "PointDeviation": ("Points", "Surfaces", "Signed", "Good", "Bad", "Ignore", "Indicators", "MaxPoints"),
    "FaceChamfer": ("Face1", "TrimSupport1", "Face2", "TrimSupport2", "Distance1", "Distance2", "Flip1", "Flip2", "Sections", "Assemble"),
    "EdgeChamfer": ("Line1", "Distance1", "Distance2", "SelectionMode"),
    "SurfaceDiagnostic": ("Elements", "Required", "GapTolerance", "AngleTolerance", "CurvatureTolerance", "ParameterRatio", "MaxInflections",
                          "DensityRatio", "DensityTolerance"),
    "MeanCurve": ("Curve1", "Curve2", "Weight", "Tolerance"),
    "PolesCurve": ("Face1", "Direction", "Index", "CurveType"),
    "ChamferCurve": ("Curve1", "Curve2", "Distance1", "Distance2", "Flip1", "Flip2", "Join", "JoinTolerance"),
    "VertexRound": ("Curve1", "Mode", "Radius"),
    "Flow": ("Elements", "ReferenceCurve", "TargetCurve", "Stretch", "Density"),
    "SoftMove": ("Elements", "Center", "Target", "Distance", "FixedEdges", "Density"),
    "GlobalDeform": ("Elements", "Mode", "AxisOrigin", "AxisDirection", "RangeStart", "RangeEnd", "Angle", "Factor", "BendDirection", "Density"),
    "EdgeSurface": ("Curves", "Tolerance", "JoinTolerance", "PointsU", "PointsV"),
    "MergeSurfaces": ("Faces", "Tolerance", "FitTolerance"),
    "Patch": ("Points", "Curves", "StartSurface", "Stiffness", "Attraction", "Spacing", "SegmentsU", "SegmentsV", "DegreeU", "DegreeV",
              "KeepEdges", "AutoTrim"),
    "Zebra": ("Elements", "Mode", "Angle", "StripeWidth", "DarkShare", "ImageFile", "Precision"),
    "Sections": ("Sections", "ApplyAll", "FirstContinuity", "FirstFace", "LastContinuity", "LastFace", "PreserveShape", "Alignment",
                 "Direction", "Point1", "SpineCurve", "AlignPoints", "PatchType", "ClosedV", "NormalToEnds", "Construction", "BodyType", "Rebuild", "RebuildPoints",
                 "Degree", "TolG0", "TolG1", "TolG2"),
    "CurveMesh": ("Primary", "Cross", "ApplyAll", "FirstPrimary", "LastPrimary", "FirstCross", "LastCross", "IntersectionTolerance"),
    "MatchEdge": ("EditEdge", "TargetType", "Target", "Level", "Exact", "EndToEnd", "FlowStart", "FlowEnd", "OppositeLock"),
    "Poles": ("Line1", "ShowPoles", "ShowNet", "ShowKnots"),
    "Blend": ("Curve1", "Support1", "Curve2", "Support2", "Continuity1", "TrimSupport1", "Continuity2", "TrimSupport2",
              "Tension1", "Tension2", "AngularCorrection", "AngularCorrectionValue", "GuideDeviation", "GuideDeviationValue"),
    "Extrude": ("Profile", "DirectionRef", "Limit1Type", "Limit1", "Limit2Type", "Limit2", "Symmetric"),
    "Revolve": ("Profile", "Axis", "Angle1", "Angle2"),
    "Sphere": ("Centre", "RefAxes", "Radius", "LimitMode", "ParallelStart", "ParallelEnd", "MeridianStart", "MeridianEnd"),
    "Cylinder": ("Centre", "DirectionRef", "Radius", "Limit1", "Limit2", "Symmetric"),
    "Boundary": ("Propagation", "Line1", "Limit1", "Limit2"),
    "TritangentFillet": ("Face1", "Face2", "RemoveFace", "Ends", "UseConic", "ConicRatio", "Assemble"),
    "ShapeFillet": ("Face1", "TrimSupport1", "Face2", "TrimSupport2", "RadiusMode", "Radius", "Chord", "Ends", "UseConic", "ConicRatio",
                    "Assemble"),
    "VariableFillet": ("Line1", "Points", "Values", "Radius", "Variation", "Ends", "SelectionMode", "UseConic", "ConicRatio",
                       "TrimRibbons", "Assemble"),
    "ChordFillet": ("Line1", "Radius", "Ends", "SelectionMode", "UseConic", "ConicRatio", "TrimRibbons", "Assemble"),
    "EdgeFillet": ("Line1", "Ends", "Radius", "EndRadius", "SelectionMode", "UseConic", "ConicRatio", "TrimRibbons", "Assemble"),
    "FaceFillet": ("Face1", "Face2", "Ends", "Radius", "UseConic", "ConicRatio", "Assemble"),
    "Offset": ("SourceSurface", "Distance", "Reverse", "BothSides", "Smoothing", "Deviation"),
    "VariableOffset": ("SourceSurface", "Distance", "Points", "Values", "Reverse"),
    "RoughOffset": ("SourceSurface", "Distance", "Deviation"),
    "Sweep": ("Profile", "Guide1", "Guide2", "Guide3", "Guide4", "Guide5", "ConicParam", "RefSurface", "RefSurface2", "DraftDirection", "Radius", "DraftAngle", "Angle2",
              "Length1", "Length2"),
    "Helix": ("Point1", "AxisRef", "HelixType", "Pitch", "Revolutions", "Height", "Orientation", "StartAngle", "VariationMode",
              "Taper", "TaperSense", "ProfileRef"),
    "Spiral": ("Support", "Point1", "RefDirection", "Radius", "Orientation", "SpiralType", "EndAngle", "Turns", "EndRadius",
               "Pitch"),
    "Spline": ("Points", "UseSupport", "Support", "Closed", "WilsonFowler", "StartDirection", "EndDirection"),
    "Spine": ("Curves", "Guides", "StartComputed", "StartPoint"),
    "Contour": ("Surface", "Curves", "ExtrapolDistance"),
    "Isoparametric": ("Support", "Point", "Direction", "SwapCells"),
    "Corner": ("OnVertex", "Line1", "Trim1", "Line2", "Trim2", "Support", "DirRef", "Radius"),
    "Connect": ("RefCurve", "ConnPoint1", "Line1", "Continuity", "Tension1", "ConnPoint2", "Line2", "Continuity2", "Tension2",
                "TrimSupports"),
    "Conic": ("Support", "Point1", "Point2", "Direction", "Direction2", "UseTangentPoint", "TangentPoint", "UseParameter",
              "Parameter", "Point3", "PassPoint2", "PassPoint3", "PassTangent1", "PassTangent2", "ParabolicDefault"),
    "Circle": ("CenterElement", "Center", "Line1", "Trim1", "Line2", "Trim2", "Line3", "Trim3", "Point1", "Point2", "Point3",
               "OnSupport3", "Support", "Radius", "ProjectPoint", "OnSupport", "AxisManual", "Normal"),
    "Intersection": ("Line1", "ExtendLinear1", "Line2", "ExtendLinear2", "CurveResult", "SolidResult", "ExtrapolateFirst",
                     "NonIntersecting"),
    "Parallel": ("Line1", "Support", "Distance", "Law", "RefPoint", "ParallelMode", "Corner", "Smoothing", "BothSides"),
    "Offset3D": ("Curve", "PullRef", "Offset", "Radius", "Tension"),
    "Projection": ("Line1", "Line2", "Direction", "NearestSolution", "Smoothing"),
    "Combine": ("Line1", "Line2", "Direction", "Direction2", "NearestSolution"),
    "ReflectLine": ("Face1", "Direction", "Origin", "Angle", "AngleReference"),
    "Plane": ("AxisLine", "RefPlane", "RefSurface", "Point1", "Point2", "Point3", "Line1", "Line2", "Distance", "Angle",
              "EqA", "EqB", "EqC", "EqD", "RefPoint", "RefAxes", "Points", "ProjectAxis", "ForbidNonCoplanar"),
    "Line": ("Point1", "Point2", "Direction", "Line1", "RefSurface", "Line2", "BisectorPoint", "Support", "RefPoint", "Angle",
             "TangentMode", "Length2", "StartUntil", "Length1", "EndUntil", "LengthType", "Symmetric", "OnSupport"),
    "Point": ("Point1", "Point2", "Line1", "RefPlane", "RefSurface", "CurveMode", "Direction", "PlaneH", "PlaneV", "Distance",
              "Ratio", "Euclidean", "Support", "Solution", "RefPoint", "RefAxes", "FromEnd", "ProjSurface"),
}

#: sous-champs conditionnels : (feature, champ) -> (propriété, valeurs pour lesquelles le champ est affiché)
CONDITIONAL = {
    ("Point", "Direction"): ("CurveMode", ("Distance selon direction",), ("Sur courbe",)),
    ("Point", "Distance"): ("CurveMode", ("Distance sur la courbe", "Distance selon direction"), ("Sur courbe",)),
    ("Point", "Ratio"): ("CurveMode", ("Fraction de longueur de courbe",), ("Sur courbe",)),
    ("Point", "Euclidean"): ("CurveMode", ("Distance sur la courbe",), ("Sur courbe",)),
}

#: libellés propres à un sous-type (CATIA : « Longueur : », « H : », « Courbe : »…) : (feature, champ) -> {sous-type: libellé}
LABELS = {
    ("Point", "Line1"): {"Sur courbe": "Courbe :", "Tangent sur courbe": "Courbe :",
                         "Centre du cercle / de la sphère / de l'ellipse": "Cercle / Sphère / Ellipse :"},
    ("Point", "RefPlane"): {"Sur plan": "Plan :"},
    ("Point", "RefSurface"): {"Sur surface": "Surface :"},
    ("Point", "Direction"): {"Sur courbe": "Direction :", "Sur surface": "Direction :", "Tangent sur courbe": "Direction :"},
    ("Point", "Distance"): {"Sur courbe": "Longueur :", "Sur surface": "Distance :"},
    ("Point", "Ratio"): {"Sur courbe": "Ratio :", "Entre deux points": "Ratio :"},
    ("Point", "Point1"): {"Entre deux points": "Point 1 :", "Coordonnées": "X, Y, Z :"},
    ("Point", "Point2"): {"Entre deux points": "Point 2 :"},
    ("Point", "PlaneH"): {"Sur plan": "H :"},
    ("Point", "PlaneV"): {"Sur plan": "V :"},
    ("Point", "Support"): {"Entre deux points": "Support :"},
    ("Point", "Euclidean"): {"Sur courbe": "Euclidien (sinon géodésique)"},
    ("Point", "FromEnd"): {"Sur courbe": "Inverser la direction", "Entre deux points": "Inverser la direction"},
    ("Projection", "Line1"): {s: "Projeté :" for s in ("Normale", "Selon une direction")},
    ("Projection", "Line2"): {s: "Support :" for s in ("Normale", "Selon une direction")},
    ("Projection", "Direction"): {"Selon une direction": "Direction :"},
    ("Projection", "NearestSolution"): {s: "Solution la plus proche" for s in ("Normale", "Selon une direction")},
    ("Projection", "Smoothing"): {s: "Lissage :" for s in ("Normale", "Selon une direction")},
    ("Combine", "Line1"): {s: "Courbe1 :" for s in ("Normales", "Selon des directions")},
    ("Combine", "Line2"): {s: "Courbe2 :" for s in ("Normales", "Selon des directions")},
    ("Combine", "Direction"): {"Selon des directions": "Direction1 :"},
    ("Combine", "Direction2"): {"Selon des directions": "Direction2 :"},
    ("Combine", "NearestSolution"): {s: "Solution la plus proche" for s in ("Normales", "Selon des directions")},
    ("ReflectLine", "Face1"): {s: "Support :" for s in ("Cylindriques", "Conique")},
    ("ReflectLine", "Direction"): {"Cylindriques": "Direction :"},
    ("ReflectLine", "Origin"): {"Conique": "Origine :"},
    ("ReflectLine", "Angle"): {s: "Angle :" for s in ("Cylindriques", "Conique")},
    ("ReflectLine", "AngleReference"): {s: "Référence de l'angle :" for s in ("Cylindriques", "Conique")},
    ("Helix", "Point1"): {"*": "Point de départ :"},
    ("Helix", "AxisRef"): {"*": "Axe :"},
    ("Helix", "HelixType"): {"*": " "},
    ("Helix", "Pitch"): {"*": "Pas :"},
    ("Helix", "Revolutions"): {"*": "Révolutions :"},
    ("Helix", "Height"): {"*": "Hauteur :"},
    ("Helix", "Orientation"): {"*": "Orientation :"},
    ("Helix", "StartAngle"): {"*": "Angle de départ :"},
    ("Helix", "VariationMode"): {"*": " "},
    ("Helix", "Taper"): {"*": "Angle de variation :"},
    ("Helix", "TaperSense"): {"*": "Sens :"},
    ("Helix", "ProfileRef"): {"*": "Profil :"},
    ("Spiral", "Support"): {"*": "Support :"},
    ("Spiral", "Point1"): {"*": "Point centre :"},
    ("Spiral", "RefDirection"): {"*": "Direction référence :"},
    ("Spiral", "Radius"): {"*": "Rayon début :"},
    ("Spiral", "Orientation"): {"*": "Orientation :"},
    ("Spiral", "SpiralType"): {"*": " "},
    ("Spiral", "EndAngle"): {"*": "Angle fin :"},
    ("Spiral", "Turns"): {"*": "Révolutions :"},
    ("Spiral", "EndRadius"): {"*": "Rayon fin :"},
    ("Spiral", "Pitch"): {"*": "Pas :"},
    ("Sweep", "Profile"): {"*": "Profil :"},
    ("Sweep", "Guide1"): {"Avec deux courbes guides": "Courbe guide 1 :", "*": "Courbe guide :"},
    ("Sweep", "Length1"): {"*": "Longueur 1 :"}, ("Sweep", "Length2"): {"*": "Longueur 2 :"},
    ("Sweep", "ConicParam"): {"*": "Paramètre :"}, ("Sweep", "Guide4"): {"*": "Courbe guide 4 :"},
    ("Sweep", "Guide5"): {"*": "Dernière courbe guide :"},
    ("Sweep", "ControlCurve"): {"*": "Courbe de contrôle :"}, ("Sweep", "Relimit1"): {"*": "Relimitant 1 :"},
    ("Sweep", "Relimit2"): {"*": "Relimitant 2 :"}, ("Sweep", "AngularCorrection"): {"*": "Correction angulaire :"},
    ("Sweep", "GuideDeviation"): {"*": "Déviation guide(s) :"}, ("Sweep", "RemoveCuts"): {"*": "Enlever les découpes de l'aperçu"},
    ("Sweep", "CutRetreat"): {"*": "Retrait (%)"}, ("Sweep", "FillTwisted"): {"*": "Remplir les zones vrillées"},
    ("Sweep", "C0AsTwisted"): {"*": "Calculer les sommets C0 comme zones vrillées"},
    ("Sweep", "ConnectionStrategy"): {"*": "Stratégie de connexion :"},
    ("Sweep", "CanonicalDetection"): {"*": "Détection d'éléments canoniques"},
    ("Sweep", "AngularCorrectionValue"): {"*": " "}, ("Sweep", "GuideDeviationValue"): {"*": " "},
    ("Sweep", "MedianCurve"): {"*": "Seconde courbe comme courbe milieu"},
    ("Offset", "SourceSurface"): {"*": "Surface :"}, ("Offset", "Distance"): {"*": "Distance :"},
    ("Offset", "Reverse"): {"*": "Inverser la direction"}, ("Offset", "BothSides"): {"*": "Garder les deux côtés"},
    ("Offset", "Smoothing"): {"*": "Lissage :"}, ("Offset", "Deviation"): {"*": "Déviation maximale :"},
    ("VariableOffset", "SourceSurface"): {"*": "Surface de base :"}, ("VariableOffset", "Distance"): {"*": "Distance de base :"},
    ("VariableOffset", "Points"): {"*": "Sommets :"}, ("VariableOffset", "Values"): {"*": "Valeurs (une par sommet) :"},
    ("VariableOffset", "Reverse"): {"*": "Inverser la direction"},
    ("RoughOffset", "SourceSurface"): {"*": "Surface :"}, ("RoughOffset", "Distance"): {"*": "Distance :"},
    ("RoughOffset", "Deviation"): {"*": "Déviation :"},
    ("EdgeFillet", "Line1"): {"*": "Objet(s) :"}, ("EdgeFillet", "Ends"): {"*": "Extrémités :"},
    ("EdgeFillet", "Radius"): {"*": "Rayon :"}, ("EdgeFillet", "EndRadius"): {"*": "Rayon d'arrivée (0 = constant) :"},
    ("EdgeFillet", "SelectionMode"): {"*": "Mode de sélection :"},
    ("EdgeFillet", "UseConic"): {"*": "Paramètre de ratio conique :"}, ("EdgeFillet", "ConicRatio"): {"*": " "},
    ("EdgeFillet", "TrimRibbons"): {"*": "Découpe des rubans"}, ("EdgeFillet", "Assemble"): {"*": "Assemblage"},
    ("ShapeFillet", "Face1"): {"*": "Support 1 :"}, ("ShapeFillet", "Face2"): {"*": "Support 2 :"},
    ("ShapeFillet", "RadiusMode"): {"*": "Mode :"}, ("ShapeFillet", "Radius"): {"*": "Rayon :"},
    ("ShapeFillet", "Chord"): {"*": "Longueur de corde :"}, ("ShapeFillet", "Ends"): {"*": "Extrémités :"},
    ("ShapeFillet", "UseConic"): {"*": "Paramètre de ratio conique :"}, ("ShapeFillet", "ConicRatio"): {"*": " "},
    ("ShapeFillet", "TrimSupport1"): {"*": "Découpe et assemblage du support 1"},
    ("ShapeFillet", "TrimSupport2"): {"*": "Découpe et assemblage du support 2"},
    ("ShapeFillet", "Assemble"): {"*": "Assemblage"},
    ("VariableFillet", "Line1"): {"*": "Arête(s) :"}, ("VariableFillet", "Points"): {"*": "Points :"},
    ("VariableFillet", "Values"): {"*": "Rayons (un par point) :"}, ("VariableFillet", "Radius"): {"*": "Rayon par défaut :"},
    ("VariableFillet", "Variation"): {"*": "Variation :"}, ("VariableFillet", "Ends"): {"*": "Extrémités :"},
    ("VariableFillet", "SelectionMode"): {"*": "Mode de sélection :"},
    ("VariableFillet", "UseConic"): {"*": "Paramètre de ratio conique :"}, ("VariableFillet", "ConicRatio"): {"*": " "},
    ("VariableFillet", "TrimRibbons"): {"*": "Découpe des rubans"}, ("VariableFillet", "Assemble"): {"*": "Assemblage"},
    ("ChordFillet", "Line1"): {"*": "Objet(s) :"}, ("ChordFillet", "Radius"): {"*": "Longueur de corde :"},
    ("ChordFillet", "Ends"): {"*": "Extrémités :"}, ("ChordFillet", "SelectionMode"): {"*": "Mode de sélection :"},
    ("ChordFillet", "UseConic"): {"*": "Paramètre de ratio conique :"}, ("ChordFillet", "ConicRatio"): {"*": " "},
    ("ChordFillet", "TrimRibbons"): {"*": "Découpe des rubans"}, ("ChordFillet", "Assemble"): {"*": "Assemblage"},
    ("TritangentFillet", "Face1"): {"*": "Faces à utiliser 1 :"}, ("TritangentFillet", "Face2"): {"*": "Faces à utiliser 2 :"},
    ("TritangentFillet", "RemoveFace"): {"*": "Face à retirer :"}, ("TritangentFillet", "Ends"): {"*": "Extrémités :"},
    ("TritangentFillet", "UseConic"): {"*": "Paramètre de ratio conique :"}, ("TritangentFillet", "ConicRatio"): {"*": " "},
    ("TritangentFillet", "Assemble"): {"*": "Assemblage"},
    ("Boundary", "Propagation"): {"*": "Type de propagation :"}, ("Boundary", "Line1"): {"*": "Arête de la surface :"},
    ("Boundary", "Limit1"): {"*": "Limite1 :"}, ("Boundary", "Limit2"): {"*": "Limite2 :"},
    ("Extrude", "Profile"): {"*": "Profil :"}, ("Extrude", "DirectionRef"): {"*": "Direction :"},
    ("Extrude", "Limit1Type"): {"*": "Limite 1 — type :"}, ("Extrude", "Limit1"): {"*": "Limite 1 — dimension :"},
    ("Extrude", "Limit2Type"): {"*": "Limite 2 — type :"}, ("Extrude", "Limit2"): {"*": "Limite 2 — dimension :"},
    ("Extrude", "Symmetric"): {"*": "Extension symétrique"},
    ("Revolve", "Profile"): {"*": "Profil :"}, ("Revolve", "Axis"): {"*": "Axe de révolution :"},
    ("Revolve", "Angle1"): {"*": "Angle 1 :"}, ("Revolve", "Angle2"): {"*": "Angle 2 :"},
    ("Sphere", "Centre"): {"*": "Centre :"}, ("Sphere", "RefAxes"): {"*": "Système d'axes de la sphère :"},
    ("Sphere", "Radius"): {"*": "Rayon de la sphère :"}, ("Sphere", "LimitMode"): {"*": "Relimitation :"},
    ("Sphere", "ParallelStart"): {"*": "Angle parallèle de début :"}, ("Sphere", "ParallelEnd"): {"*": "Angle parallèle de fin :"},
    ("Sphere", "MeridianStart"): {"*": "Angle méridien de début :"}, ("Sphere", "MeridianEnd"): {"*": "Angle méridien de fin :"},
    ("Cylinder", "Centre"): {"*": "Point :"}, ("Cylinder", "DirectionRef"): {"*": "Direction :"},
    ("Cylinder", "Radius"): {"*": "Rayon :"}, ("Cylinder", "Limit1"): {"*": "Limite 1 :"},
    ("Cylinder", "Limit2"): {"*": "Limite 2 :"}, ("Cylinder", "Symmetric"): {"*": "Extension symétrique"},
    ("Blend", "Curve1"): {"*": "Première courbe :"}, ("Blend", "Support1"): {"*": "Premier support :"},
    ("Blend", "Curve2"): {"*": "Deuxième courbe :"}, ("Blend", "Support2"): {"*": "Deuxième support :"},
    ("Blend", "Continuity1"): {"*": "Première continuité :"}, ("Blend", "Continuity2"): {"*": "Deuxième continuité :"},
    ("Blend", "TrimSupport1"): {"*": "Découpe et assemblage premier support"},
    ("Blend", "TrimSupport2"): {"*": "Découpe et assemblage deuxième support"},
    ("Blend", "Tension1"): {"*": "Tension côté 1 :"}, ("Blend", "Tension2"): {"*": "Tension côté 2 :"},
    ("Blend", "AngularCorrection"): {"*": "Correction angulaire :"}, ("Blend", "AngularCorrectionValue"): {"*": " "},
    ("Blend", "GuideDeviation"): {"*": "Déviation :"}, ("Blend", "GuideDeviationValue"): {"*": " "},
    ("Poles", "Line1"): {"*": "Surface ou courbe :"}, ("Poles", "ShowPoles"): {"*": "Afficher les pôles"},
    ("Poles", "ShowNet"): {"*": "Afficher le polygone de contrôle"}, ("Poles", "ShowKnots"): {"*": "Afficher les nœuds"},
    ("MatchEdge", "EditEdge"): {"*": "Arête à modifier :"}, ("MatchEdge", "TargetType"): {"*": "Type de cible :"},
    ("MatchEdge", "Target"): {"*": "Cible :"}, ("MatchEdge", "Level"): {"*": "Continuité :"},
    ("MatchEdge", "Exact"): {"*": "Correspondance exacte"}, ("MatchEdge", "EndToEnd"): {"*": "Bout à bout"},
    ("MatchEdge", "FlowStart"): {"*": "Contrôle du flux (début) :"}, ("MatchEdge", "FlowEnd"): {"*": "Contrôle du flux (fin) :"},
    ("MatchEdge", "OppositeLock"): {"*": "Verrouillage du côté opposé :"},
    ("CurveMesh", "Primary"): {"*": "Sélectionner les courbes primaires :"}, ("CurveMesh", "Cross"): {"*": "Sélectionner les courbes transversales :"},
    ("CurveMesh", "ApplyAll"): {"*": "Appliquer à tous"}, ("CurveMesh", "FirstPrimary"): {"*": "Première primaire :"},
    ("CurveMesh", "LastPrimary"): {"*": "Dernière primaire :"}, ("CurveMesh", "FirstCross"): {"*": "Première transversale :"},
    ("CurveMesh", "LastCross"): {"*": "Dernière transversale :"},
    ("CurveMesh", "IntersectionTolerance"): {"*": "Tolérance d'intersection :"},
    ("Sections", "Sections"): {"*": "Sélectionner les courbes :"}, ("Sections", "ApplyAll"): {"*": "Appliquer à tous"},
    ("Sections", "FirstContinuity"): {"*": "Première section :"}, ("Sections", "FirstFace"): {"*": "Face de contrainte :"},
    ("Sections", "LastContinuity"): {"*": "Dernière section :"}, ("Sections", "LastFace"): {"*": "Face de contrainte :"},
    ("Sections", "PreserveShape"): {"*": "Conserver la forme"}, ("Sections", "Alignment"): {"*": "Alignement :"},
    ("Sections", "Direction"): {"*": "Vecteur :"}, ("Sections", "Point1"): {"*": "Point :"},
    ("Sections", "SpineCurve"): {"*": "Courbe de spine :"}, ("Sections", "AlignPoints"): {"*": "Points repères :"}, ("Sections", "PatchType"): {"*": "Type de patch :"},
    ("Sections", "ClosedV"): {"*": "Fermé en V"}, ("Sections", "NormalToEnds"): {"*": "Normale aux sections d'extrémité"},
    ("Sections", "Construction"): {"*": "Construction :"}, ("Sections", "BodyType"): {"*": "Type de corps :"},
    ("Sections", "Rebuild"): {"*": "Reconstruction :"}, ("Sections", "RebuildPoints"): {"*": "Points de contrôle :"}, ("Sections", "Degree"): {"*": "Degré :"},
    ("Sections", "TolG0"): {"*": "G0 (Position) :"}, ("Sections", "TolG1"): {"*": "G1 (Tangence) :"},
    ("Sections", "TolG2"): {"*": "G2 (Courbure) :"},
    ("HighlightLines", "Elements"): {"*": "Faces :"}, ("HighlightLines", "Direction"): {"*": "Direction des lignes :"},
    ("HighlightLines", "Count"): {"*": "Nombre de lignes :"}, ("HighlightLines", "Spacing"): {"*": "Espacement (°) :"},
    ("HighlightLines", "Offset"): {"*": "Décalage (°) :"}, ("HighlightLines", "Direction2"): {"*": "Direction de vue :"},
    ("HighlightLines", "Grid"): {"*": "Précision (points par direction) :"},
    ("SurfaceCurvature", "Elements"): {"*": "Faces :"}, ("SurfaceCurvature", "Mode"): {"*": "Grandeur :"},
    ("SurfaceCurvature", "AutoRange"): {"*": "Intervalle automatique"}, ("SurfaceCurvature", "BlueValue"): {"*": "Valeur en bleu :"},
    ("SurfaceCurvature", "RedValue"): {"*": "Valeur en rouge :"}, ("SurfaceCurvature", "Precision"): {"*": "Précision du maillage :"},
    **{(k, "Elements"): {"*": "Courbes ou faces :"} for k in ("Rebuild", "Fit", "ChangeDegree", "Knots", "Fair")},
    ("FaceChamfer", "Face1"): {"*": "Face 1 :"}, ("FaceChamfer", "Face2"): {"*": "Face 2 :"},
    ("FaceChamfer", "TrimSupport1"): {"*": "Découpe et assemblage de la face 1"}, ("FaceChamfer", "TrimSupport2"): {"*": "Découpe et assemblage de la face 2"},
    ("FaceChamfer", "Distance1"): {"*": "Distance 1 :"}, ("FaceChamfer", "Distance2"): {"*": "Distance 2 :"},
    ("FaceChamfer", "Flip1"): {"*": "Inverser le côté de la face 1"}, ("FaceChamfer", "Flip2"): {"*": "Inverser le côté de la face 2"},
    ("FaceChamfer", "Sections"): {"*": "Sections :"}, ("FaceChamfer", "Assemble"): {"*": "Assemblage"},
    ("EdgeChamfer", "Line1"): {"*": "Objet(s) :"}, ("EdgeChamfer", "Distance1"): {"*": "Distance 1 :"},
    ("EdgeChamfer", "Distance2"): {"*": "Distance 2 (0 = identique) :"}, ("EdgeChamfer", "SelectionMode"): {"*": "Mode de sélection :"},
    ("SurfaceDiagnostic", "Elements"): {"*": "Faces, coques ou volumes :"}, ("SurfaceDiagnostic", "Required"): {"*": "Continuité exigée :"},
    ("SurfaceDiagnostic", "GapTolerance"): {"*": "Position G0 (mm) :"}, ("SurfaceDiagnostic", "AngleTolerance"): {"*": "Tangence G1 (°) :"},
    ("SurfaceDiagnostic", "CurvatureTolerance"): {"*": "Courbure G2 (1/mm) :"}, ("SurfaceDiagnostic", "ParameterRatio"): {"*": "Rapport de paramétrage :"},
    ("SurfaceDiagnostic", "MaxInflections"): {"*": "Inflexions admises :"}, ("SurfaceDiagnostic", "DensityRatio"): {"*": "Rapport de densité :"},
    ("SurfaceDiagnostic", "DensityTolerance"): {"*": "Précision de densité (mm) :"},
    ("MeanCurve", "Curve1"): {"*": "Courbe 1 :"}, ("MeanCurve", "Curve2"): {"*": "Courbe 2 :"}, ("MeanCurve", "Weight"): {"*": "Rapport (0 à 1) :"},
    ("MeanCurve", "Tolerance"): {"*": "Tolérance :"},
    ("PolesCurve", "Face1"): {"*": "Surface :"}, ("PolesCurve", "Direction"): {"*": "Direction :"}, ("PolesCurve", "Index"): {"*": "Rangée (0 = toutes) :"},
    ("PolesCurve", "CurveType"): {"*": "Type de courbe :"},
    ("ChamferCurve", "Curve1"): {"*": "Courbe 1 :"}, ("ChamferCurve", "Curve2"): {"*": "Courbe 2 :"},
    ("ChamferCurve", "Distance1"): {"*": "Distance 1 :"}, ("ChamferCurve", "Distance2"): {"*": "Distance 2 :"},
    ("ChamferCurve", "Flip1"): {"*": "Garder l'autre côté de la courbe 1"}, ("ChamferCurve", "Flip2"): {"*": "Garder l'autre côté de la courbe 2"},
    ("ChamferCurve", "Join"): {"*": "Joindre"}, ("ChamferCurve", "JoinTolerance"): {"*": "Jeu toléré :"},
    ("VertexRound", "Curve1"): {"*": "Polyligne :"}, ("VertexRound", "Mode"): {"*": "Opération :"}, ("VertexRound", "Radius"): {"*": "Rayon ou distance :"},
    **{(k, "Elements"): {"*": "Courbes ou faces :"} for k in ("Flow", "SoftMove", "GlobalDeform")},
    **{(k, "Density"): {"*": "Pôles par direction (au moins) :"} for k in ("Flow", "SoftMove", "GlobalDeform")},
    ("Flow", "ReferenceCurve"): {"*": "Courbe de référence :"}, ("Flow", "TargetCurve"): {"*": "Courbe cible :"},
    ("Flow", "Stretch"): {"*": "Étirer à la longueur de la cible"},
    ("SoftMove", "Center"): {"*": "Point de départ :"}, ("SoftMove", "Target"): {"*": "Point d'arrivée :"},
    ("SoftMove", "Distance"): {"*": "Distance d'influence :"}, ("SoftMove", "FixedEdges"): {"*": "Bords fixes"},
    ("GlobalDeform", "Mode"): {"*": "Déformation :"}, ("GlobalDeform", "AxisOrigin"): {"*": "Origine de l'axe :"},
    ("GlobalDeform", "AxisDirection"): {"*": "Direction de l'axe :"}, ("GlobalDeform", "RangeStart"): {"*": "Début de la zone :"},
    ("GlobalDeform", "RangeEnd"): {"*": "Fin de la zone :"}, ("GlobalDeform", "Angle"): {"*": "Angle (°) :"},
    ("GlobalDeform", "Factor"): {"*": "Facteur :"}, ("GlobalDeform", "BendDirection"): {"*": "Direction de flexion :"},
    ("EdgeSurface", "Curves"): {"*": "Courbes ou bords :"}, ("EdgeSurface", "Tolerance"): {"*": "Écart maximal aux courbes :"},
    ("EdgeSurface", "JoinTolerance"): {"*": "Jeu entre courbes :"}, ("EdgeSurface", "PointsU"): {"*": "Points U (0 = auto) :"},
    ("EdgeSurface", "PointsV"): {"*": "Points V (0 = auto) :"},
    ("MergeSurfaces", "Faces"): {"*": "Faces à fusionner :"}, ("MergeSurfaces", "Tolerance"): {"*": "Jeu entre les côtés :"},
    ("MergeSurfaces", "FitTolerance"): {"*": "Écart maximal à la fusion :"},
    ("Patch", "Points"): {"*": "Points ou nuage :"}, ("Patch", "Curves"): {"*": "Courbes et bords :"},
    ("Patch", "StartSurface"): {"*": "Surface de départ :"}, ("Patch", "Stiffness"): {"*": "Rigidité :"},
    ("Patch", "Attraction"): {"*": "Attraction de la surface de départ :"}, ("Patch", "Spacing"): {"*": "Espacement des échantillons :"},
    ("Patch", "SegmentsU"): {"*": "Portées U :"}, ("Patch", "SegmentsV"): {"*": "Portées V :"}, ("Patch", "DegreeU"): {"*": "Degré U :"},
    ("Patch", "DegreeV"): {"*": "Degré V :"}, ("Patch", "KeepEdges"): {"*": "Conserver les bords"},
    ("Patch", "AutoTrim"): {"*": "Limiter au contour"},
    ("PointDeviation", "Points"): {"*": "Points ou maillage :"}, ("PointDeviation", "Surfaces"): {"*": "Surfaces de référence :"},
    ("PointDeviation", "Signed"): {"*": "Écarts signés"}, ("PointDeviation", "Good"): {"*": "Bon point (bleu) :"},
    ("PointDeviation", "Bad"): {"*": "Mauvais point (rouge) :"}, ("PointDeviation", "Ignore"): {"*": "Ignorer au-delà de (0 = aucun) :"},
    ("PointDeviation", "Indicators"): {"*": "Indicateurs des plus mauvais points"}, ("PointDeviation", "MaxPoints"): {"*": "Points testés au plus :"},
    ("Fair", "Energy"): {"*": "Énergie minimisée :"}, ("Fair", "Tolerance"): {"*": "Écart maximal :"}, ("Fair", "Edges"): {"*": "Bords :"},
    **{(k, "DegreeU"): {"*": "Degré U :"} for k in ("Rebuild", "Fit", "ChangeDegree")},
    **{(k, "DegreeV"): {"*": "Degré V :"} for k in ("Rebuild", "Fit", "ChangeDegree")},
    ("Rebuild", "PointsU"): {"*": "Points U (0 = original) :"}, ("Rebuild", "PointsV"): {"*": "Points V (0 = original) :"},
    ("Fit", "Tolerance"): {"*": "Tolérance :"}, ("Fit", "MaxPoints"): {"*": "Points au plus :"},
    ("Knots", "Mode"): {"*": "Opération :"}, ("Knots", "Direction"): {"*": "Direction :"},
    ("Knots", "Automatic"): {"*": "Un nœud au milieu de chaque intervalle"}, ("Knots", "Parameter"): {"*": "Position (0 à 1) :"},
    ("Knots", "Tolerance"): {"*": "Tolérance de suppression :"},
    ("Zebra", "Elements"): {"*": "Faces :"}, ("Zebra", "Mode"): {"*": "Analyse :"}, ("Zebra", "Angle"): {"*": "Direction des bandes (°) :"},
    ("Zebra", "StripeWidth"): {"*": "Période des bandes (°) :"}, ("Zebra", "DarkShare"): {"*": "Part sombre (%) :"},
    ("Zebra", "ImageFile"): {"*": "Image d'environnement :"}, ("Zebra", "Precision"): {"*": "Précision du maillage :"},
    ("Ruled", "Curve1"): {"*": "Première courbe :"}, ("Ruled", "Curve2"): {"*": "Seconde courbe :"},
    ("Ruled", "Alignment"): {"*": "Alignement :"}, ("BoundedPlane", "Boundary"): {"*": "Courbes du contour :"},
    ("Tube", "Path"): {"*": "Chemin :"}, ("Tube", "OuterDiameter"): {"*": "Diamètre extérieur :"},
    ("Tube", "InnerDiameter"): {"*": "Diamètre intérieur :"}, ("Tube", "Output"): {"*": "Résultat :"},
    ("Thicken", "Elements"): {"*": "Faces :"}, ("Thicken", "Offset1"): {"*": "Décalage 1 :"}, ("Thicken", "Offset2"): {"*": "Décalage 2 :"},
    ("Thicken", "Reverse"): {"*": "Inverser la direction"},
    ("PatchOpenings", "Elements"): {"*": "Faces :"}, ("PatchOpenings", "Edges"): {"*": "Arêtes des ouvertures (facultatif) :"},
    ("PatchOpenings", "Tolerance"): {"*": "Tolérance :"}, ("PatchOpenings", "Assemble"): {"*": "Assembler aux faces"},
    ("PatchOpenings", "MakeSolid"): {"*": "Solide si fermé"},
    ("FaceFillet", "Face1"): {"*": "Face 1 :"}, ("FaceFillet", "Face2"): {"*": "Face 2 :"},
    ("FaceFillet", "Ends"): {"*": "Extrémités :"}, ("FaceFillet", "Radius"): {"*": "Rayon :"},
    ("FaceFillet", "UseConic"): {"*": "Paramètre conique :"}, ("FaceFillet", "ConicRatio"): {"*": " "},
    ("FaceFillet", "Assemble"): {"*": "Assemblage"},
    ("Sweep", "Radius"): {"*": "Rayon :"}, ("Sweep", "Angle2"): {"*": "Angle 2 :"},
    ("Sweep", "RefSurface2"): {"*": "Seconde surface de tangence :"},
    ("Sweep", "Guide2"): {"*": "Courbe guide 2 :"},
    ("Sweep", "RefSurface"): {"*": "Surface :"},
    ("Sweep", "DraftDirection"): {"*": "Direction :"},
    ("Sweep", "DraftAngle"): {"*": "Angle :"},
    ("Spline", "Points"): {"*": " "},
    ("Spline", "UseSupport"): {"*": "Géométrie sur support"},
    ("Spline", "Support"): {"*": "Support :"},
    ("Spline", "Closed"): {"*": "Courbe fermée"},
    ("Spline", "WilsonFowler"): {"*": "Type Wilson-Fowler"},
    ("Spline", "StartDirection"): {"*": "Direction de départ :"},
    ("Spline", "EndDirection"): {"*": "Direction d'arrivée :"},
    ("Spine", "Curves"): {"*": " "},
    ("Spine", "Guides"): {"*": " "},
    ("Spine", "StartComputed"): {"*": "Point de début calculé"},
    ("Spine", "StartPoint"): {"*": "Point de début :"},
    ("Contour", "Surface"): {"*": "Surface :"},
    ("Contour", "Curves"): {"*": " "},
    ("Contour", "ExtrapolDistance"): {"*": "Distance d'extrapolation :"},
    ("Isoparametric", "Support"): {"*": "Support :"},
    ("Isoparametric", "Point"): {"*": "Point :"},
    ("Isoparametric", "Direction"): {"*": "Direction :"},
    ("Isoparametric", "SwapCells"): {"*": "Cellules permutées :"},
    ("Corner", "OnVertex"): {"*": "Coin sur sommet"},
    ("Corner", "Line1"): {"*": "Élément 1 :"},
    ("Corner", "Line2"): {"*": "Élément 2 :"},
    ("Corner", "Trim1"): {"*": "Découpe et assemblage de l'élément 1"},
    ("Corner", "Trim2"): {"*": "Découpe et assemblage de l'élément 2"},
    ("Corner", "Support"): {"*": "Support :"},
    ("Corner", "DirRef"): {"*": "Direction :"},
    ("Corner", "Radius"): {"*": "Rayon :"},
    ("Connect", "RefCurve"): {"*": "Courbe de référence :"},
    ("Connect", "ConnPoint1"): {"*": "Point :"}, ("Connect", "ConnPoint2"): {"*": "Point :"},
    ("Connect", "Line1"): {"*": "Courbe :"}, ("Connect", "Line2"): {"*": "Courbe :"},
    ("Connect", "Continuity"): {"*": "Continuité :"}, ("Connect", "Continuity2"): {"*": "Continuité :"},
    ("Connect", "Tension1"): {"*": "Tension :"}, ("Connect", "Tension2"): {"*": "Tension :"},
    ("Connect", "TrimSupports"): {"*": "Découpe des appuis"},
    ("Conic", "Support"): {"*": "Support :"},
    ("Conic", "Point1"): {"*": "Point début :"},
    ("Conic", "Point2"): {"*": "Point fin :"},
    ("Conic", "Direction"): {"*": "Tangente début :"},
    ("Conic", "Direction2"): {"*": "Tangente fin :"},
    ("Conic", "UseTangentPoint"): {"*": "Pt Tgt Intersection"},
    ("Conic", "TangentPoint"): {"*": "Point :"},
    ("Conic", "UseParameter"): {"*": "Paramètre"},
    ("Conic", "Parameter"): {"*": "Valeur :"},
    ("Conic", "Point3"): {"*": "Point 1 :"},
    ("Conic", "PassPoint2"): {"*": "Point 2 :"},
    ("Conic", "PassPoint3"): {"*": "Point 3 :"},
    ("Conic", "PassTangent1"): {"*": "Tangente 1 :"},
    ("Conic", "PassTangent2"): {"*": "Tangente 2 :"},
    ("Conic", "ParabolicDefault"): {"*": "Résultat parabolique par défaut"},
    ("Circle", "Center"): {"*": "Centre :"},
    ("Circle", "CenterElement"): {"*": "Élément centre :"},
    ("Circle", "Point1"): {"Centre - Point": "Point :", "2 Points - Rayon": "Point 1 :", "3 Points": "Point 1 :",
                           "Center - Axe": "Point :", "Bitangent - Point": "Point :"},
    ("Circle", "Point2"): {"*": "Point 2 :"},
    ("Circle", "Point3"): {"*": "Point 3 :"},
    ("Circle", "Support"): {"*": "Support :"},
    ("Circle", "Radius"): {"*": "Rayon :"},
    ("Circle", "OnSupport"): {"*": "Géométrie sur support"},
    ("Circle", "OnSupport3"): {"*": "Géométrie sur support"},
    ("Circle", "AxisManual"): {"*": "Calcul de l'axe"},
    ("Circle", "Normal"): {"*": "Direction de l'axe :"},
    ("Circle", "ProjectPoint"): {"*": "Projection du point sur l'axe / la droite"},
    ("Circle", "Line1"): {"Center - Axe": "Axe / droite :", "Centre - Tangente": "Courbe tangente :", "*": "Élément 1 :"},
    ("Circle", "Line2"): {"Bitangent - Point": "Courbe 2 :", "*": "Élément 2 :"},
    ("Circle", "Line3"): {"*": "Élément 3 :"},
    ("Circle", "Trim1"): {"*": "Découpe et assemblage de l'élément 1"},
    ("Circle", "Trim2"): {"*": "Découpe et assemblage de l'élément 2"},
    ("Circle", "Trim3"): {"*": "Découpe et assemblage de l'élément 3"},
    ("Circle", "LimitMode"): {"*": " "},
    ("Circle", "StartAngle"): {"*": "Début :"},
    ("Circle", "EndAngle"): {"*": "Fin :"},
    ("Intersection", "Line1"): {"*": "Premier élément :"},
    ("Intersection", "Line2"): {"*": "Second élément :"},
    ("Intersection", "ExtendLinear1"): {"*": "Etend les supports linéaires pour intersection"},
    ("Intersection", "ExtendLinear2"): {"*": "Etend les supports linéaires pour intersection"},
    ("Intersection", "CurveResult"): {"*": "Résultat :"},
    ("Intersection", "SolidResult"): {"*": "Résultat :"},
    ("Intersection", "ExtrapolateFirst"): {"*": "Extrapole l'intersection sur le premier élément"},
    ("Intersection", "NonIntersecting"): {"*": "Intersection de segments de droites non-sécants"},
    ("Parallel", "Line1"): {"*": "Courbe :"},
    ("Parallel", "Support"): {"*": "Support :"},
    ("Parallel", "Distance"): {"*": "Constante :"},
    ("Parallel", "Law"): {"*": "Loi :"},
    ("Parallel", "RefPoint"): {"*": "Point :"},
    ("Parallel", "ParallelMode"): {"*": "Mode de parallèle :"},
    ("Parallel", "Corner"): {"*": "Type de coin :"},
    ("Parallel", "Smoothing"): {"*": " "},
    ("Parallel", "BothSides"): {"*": "Garder les deux côtés"},
    ("Offset3D", "Curve"): {"*": "Courbe :"},
    ("Offset3D", "PullRef"): {"*": "Direction :"},
    ("Offset3D", "Offset"): {"*": "Décalage :"},
    ("Offset3D", "Radius"): {"*": "Rayon :"},
    ("Offset3D", "Tension"): {"*": "Tension :"},
    ("Plane", "RefPlane"): {s: "Référence :" for s in ("Décalé", "Parallèle par un point", "Angle/Normal à un plan")},
    ("Plane", "Distance"): {"Décalé": "Décalage :"},
    ("Plane", "Point1"): {"Parallèle par un point": "Point :", "Par un point et une droite": "Point :", "Par trois points": "Point 1 :"},
    ("Plane", "Point2"): {"Par trois points": "Point 2 :"},
    ("Plane", "Point3"): {"Par trois points": "Point 3 :"},
    ("Plane", "AxisLine"): {"Angle/Normal à un plan": "Axe de rotation :"},
    ("Plane", "Angle"): {"Angle/Normal à un plan": "Angle :"},
    ("Plane", "ProjectAxis"): {"Angle/Normal à un plan": "Projeter l'axe de rotation sur le plan de référence"},
    ("Plane", "Line1"): {"Par deux droites": "Droite 1 :", "Par un point et une droite": "Droite :", "Par une courbe plane": "Courbe :",
                         "Normale à une courbe": "Courbe :"},
    ("Plane", "Line2"): {"Par deux droites": "Droite 2 :"},
    ("Plane", "ForbidNonCoplanar"): {"Par deux droites": "Interdire les droites non coplanaires"},
    ("Plane", "RefSurface"): {"Tangent à une surface": "Surface :"},
    ("Plane", "RefPoint"): {"Normale à une courbe": "Point :", "Tangent à une surface": "Point :", "Equation": "Point :"},
    ("Plane", "RefAxes"): {"Equation": "Système d'axes :"},
    ("Plane", "EqA"): {"Equation": "A :"}, ("Plane", "EqB"): {"Equation": "B :"},
    ("Plane", "EqC"): {"Equation": "C :"}, ("Plane", "EqD"): {"Equation": "D :"},
    ("Plane", "Points"): {"Moyen": "Points :"},
    ("Line", "Point1"): {"Point-Point": "Point 1 :", "Point-Direction": "Point :"},
    ("Line", "Point2"): {"Point-Point": "Point 2 :"},
    ("Line", "Direction"): {"Point-Direction": "Direction :"},
    ("Line", "Line1"): {"Angle/Normale à une courbe": "Courbe :", "Tangente": "Courbe :", "Bissectrice": "Droite 1 :"},
    ("Line", "Line2"): {"Tangente": "Élément 2 :", "Bissectrice": "Droite 2 :"},
    ("Line", "RefSurface"): {"Normale à une surface": "Surface :"},
    ("Line", "RefPoint"): {"Angle/Normale à une courbe": "Point :", "Normale à une surface": "Point :"},
    ("Line", "BisectorPoint"): {"Bissectrice": "Point :"},
    ("Line", "Support"): {"Point-Point": "Support :", "Point-Direction": "Support :", "Angle/Normale à une courbe": "Support :",
                          "Tangente": "Support :", "Bissectrice": "Support :"},
    ("Line", "Angle"): {"Angle/Normale à une courbe": "Angle :"},
    ("Line", "TangentMode"): {"Tangente": "Type :"},
    ("Line", "Length2"): {s: "Début :" for s in ("Point-Point", "Point-Direction", "Angle/Normale à une courbe", "Tangente",
                                                  "Normale à une surface", "Bissectrice")},
    ("Line", "Length1"): {s: "Fin :" for s in ("Point-Point", "Point-Direction", "Angle/Normale à une courbe", "Tangente",
                                                "Normale à une surface", "Bissectrice")},
    ("Line", "StartUntil"): {s: "Jusqu'à :" for s in ("Point-Point", "Point-Direction", "Angle/Normale à une courbe", "Tangente",
                                                       "Normale à une surface", "Bissectrice")},
    ("Line", "EndUntil"): {s: "Jusqu'à :" for s in ("Point-Point", "Point-Direction", "Angle/Normale à une courbe", "Tangente",
                                                     "Normale à une surface", "Bissectrice")},
    ("Line", "LengthType"): {s: "Type de longueur :" for s in ("Point-Point", "Point-Direction", "Angle/Normale à une courbe",
                                                                "Tangente", "Normale à une surface", "Bissectrice")},
}

#: texte affiché dans un champ de sélection facultatif vide, selon le sous-type (« Défaut (Extrémité) » pour une courbe…)
PLACEHOLDERS_BY_SUBTYPE = {
    ("Extrude", "DirectionRef"): {"*": "Pas de sélection (normale du profil)"},
    ("Cylinder", "DirectionRef"): {"*": "Défaut (axe Z)"}, ("Cylinder", "Centre"): {"*": "Défaut (Origine)"},
    ("Sphere", "Centre"): {"*": "Défaut (Origine)"}, ("Sphere", "RefAxes"): {"*": "Par défaut (Absolu)"},
    ("Point", "RefPoint"): {"Coordonnées": "Défaut (Origine)", "Sur courbe": "Défaut (Extrémité)", "Sur plan": "Défaut (Origine)",
                            "Sur surface": "Défaut (Milieu)"},
    ("Line", "RefPoint"): {"Angle/Normale à une courbe": "Défaut (Début)", "Normale à une surface": "Défaut (Milieu)"},
    ("Plane", "RefPoint"): {"Normale à une courbe": "Défaut (Milieu)", "Tangent à une surface": "Défaut (Milieu)",
                            "Equation": "Aucune sélection"},
    ("Line", "Support"): {"Angle/Normale à une courbe": "Défaut (Plan)"},
    ("Circle", "Support"): {"*": "Défaut (Plan)"},
    ("Corner", "Support"): {"*": "Défaut (Plan)"},
    ("Corner", "DirRef"): {"*": "Par défaut (Calculé)"},
    ("Connect", "Line1"): {"Courbe de référence": "Défaut (Aucun)"},
    ("Connect", "Line2"): {"Courbe de référence": "Défaut (Aucun)"},
}

#: boutons d'action par sous-type : (feature, sous-type) -> ((nom de l'action, libellé), …) ; voir ``apply_action``
ACTIONS = {
    ("Point", "Sur courbe"): (("nearest_end", "Extrémité la plus proche"), ("midpoint", "Point milieu")),
    ("Point", "Entre deux points"): (("midpoint", "Point milieu"),),
    **{("Circle", t): (("next_solution", "Solution suivante"),)
       for t in ("2 Points - Rayon", "Bitangent - Rayon", "Bitangent - Point", "Tritangent", "Centre - Tangente")},
    ("Corner", "Coin sur support"): (("next_solution", "Solution suivante"),),
    ("Corner", "Coin en 3D"): (("next_solution", "Solution suivante"),),
    ("Connect", "Normal"): (("reverse1", "Inverser la direction"), ("reverse2", "Inverser la direction")),
    ("Connect", "Courbe de référence"): (("reverse1", "Inverser la direction"), ("reverse2", "Inverser la direction")),
    ("Spline", ""): (("toggle_params", "Voir les paramètres >>"),),
    ("Spine", ""): (("reverse", "Inverser la direction"),),
    ("Blend", ""): (("reverse1", "Inverser le premier sens"), ("reverse2", "Inverser le deuxième sens")),
    ("Extrude", ""): (("reverse", "Inverser la direction"),), ("Cylinder", ""): (("reverse", "Inverser la direction"),),
    ("Helix", ""): (("reverse", "Inverser la direction"),),
    ("Parallel", ""): (("reverse", "Inverser la direction"),),
    ("Offset3D", ""): (("reverse_offset", "Inverser la direction"),),
    ("Plane", "Décalé"): (("reverse", "Inverser la Direction"),),
    ("Plane", "Angle/Normal à un plan"): (("normal_to_plane", "Normal au plan"),),
    ("Plane", "Equation"): (("parallel_to_screen", "Parallèle à l'écran"),),
    ("Line", "Point-Direction"): (("reverse", "Inverser la Direction"),),
    ("Line", "Angle/Normale à une courbe"): (("normal_to_curve", "Normale à la Courbe"), ("reverse", "Inverser la Direction")),
    ("Line", "Tangente"): (("reverse", "Inverser la Direction"), ("next_solution", "Solution suivante")),
    ("Line", "Normale à une surface"): (("reverse", "Inverser la Direction"),),
    ("Line", "Bissectrice"): (("reverse", "Inverser la Direction"), ("next_solution", "Solution suivante")),
}

#: sections du panneau : intitulé -> champs (l'intitulé s'affiche au-dessus du premier champ de la section)
SECTIONS = {"Référence": ("RefPoint", "RefAxes"), "Projection": ("ProjSurface",)}


#: sections des autres features (intitulé -> champs) ; les champs de la section sont regroupés sous son intitulé
SECTIONS_BY_KIND = {
    "SurfaceCurvature": {"Faces à analyser": ("Elements",), "Carte de couleur": ("Mode", "AutoRange", "BlueValue", "RedValue"),
                         "Affichage": ("Precision",)},
    "Rebuild": {"Éléments": ("Elements",), "Structure": ("DegreeU", "DegreeV", "PointsU", "PointsV")},
    "Fit": {"Éléments": ("Elements",), "Ajustement": ("Tolerance", "DegreeU", "DegreeV", "MaxPoints")},
    "ChangeDegree": {"Éléments": ("Elements",), "Degré": ("DegreeU", "DegreeV")},
    "SurfaceDiagnostic": {"Éléments": ("Elements",), "Raccords": ("Required", "GapTolerance", "AngleTolerance", "CurvatureTolerance"),
                          "Faces": ("ParameterRatio", "MaxInflections", "DensityRatio", "DensityTolerance")},
    "MeanCurve": {"Courbes": ("Curve1", "Curve2"), "Réglages": ("Weight", "Tolerance")},
    "PolesCurve": {"Surface": ("Face1",), "Rangée": ("Direction", "Index", "CurveType")},
    "ChamferCurve": {"Courbes": ("Curve1", "Curve2"), "Chanfrein": ("Distance1", "Distance2", "Flip1", "Flip2", "Join", "JoinTolerance")},
    "VertexRound": {"Polyligne": ("Curve1",), "Arrondi": ("Mode", "Radius")},
    "Flow": {"Éléments": ("Elements",), "Courbes": ("ReferenceCurve", "TargetCurve", "Stretch"), "Précision": ("Density",)},
    "SoftMove": {"Éléments": ("Elements",), "Déplacement": ("Center", "Target", "Distance", "FixedEdges"), "Précision": ("Density",)},
    "GlobalDeform": {"Éléments": ("Elements",), "Axe": ("AxisOrigin", "AxisDirection", "RangeStart", "RangeEnd"),
                     "Déformation": ("Mode", "Angle", "Factor", "BendDirection"), "Précision": ("Density",)},
    "EdgeSurface": {"Courbes": ("Curves", "JoinTolerance"), "Précision": ("Tolerance", "PointsU", "PointsV")},
    "MergeSurfaces": {"Faces": ("Faces",), "Tolérances": ("Tolerance", "FitTolerance")},
    "Patch": {"Données": ("Points", "Curves", "Spacing"), "Surface de départ": ("StartSurface", "Attraction", "KeepEdges"),
              "Forme": ("Stiffness", "SegmentsU", "SegmentsV", "DegreeU", "DegreeV"), "Contour": ("AutoTrim",)},
    "PointDeviation": {"Éléments": ("Points", "Surfaces"), "Seuils": ("Signed", "Good", "Bad", "Ignore"), "Affichage": ("Indicators", "MaxPoints")},
    "Fair": {"Éléments": ("Elements",), "Lissage": ("Energy", "Tolerance", "Edges")},
    "Knots": {"Éléments": ("Elements",), "Nœuds": ("Mode", "Direction", "Automatic", "Parameter", "Tolerance")},
    "Zebra": {"Faces à analyser": ("Elements",), "Analyse": ("Mode", "Angle", "StripeWidth", "DarkShare", "ImageFile"),
              "Affichage": ("Precision",)},
    "HighlightLines": {"Faces à analyser": ("Elements",), "Lignes lumineuses": ("Direction", "Count", "Spacing", "Offset"),
                       "Vue": ("Direction2",), "Précision": ("Grid",)},
    "Sections": {"Sections": ("Sections",), "Continuité": ("ApplyAll", "FirstContinuity", "FirstFace", "LastContinuity", "LastFace"),
                 "Alignement": ("PreserveShape", "Alignment", "Direction", "Point1", "SpineCurve", "AlignPoints"),
                 "Options de surface de sortie": ("PatchType", "ClosedV", "NormalToEnds", "Construction"),
                 "Réglages": ("BodyType", "Rebuild", "RebuildPoints", "Degree"), "Tolérance": ("TolG0", "TolG1", "TolG2")},
    "CurveMesh": {"Courbes primaires": ("Primary",), "Courbes transversales": ("Cross",),
                  "Continuité": ("ApplyAll", "FirstPrimary", "LastPrimary", "FirstCross", "LastCross"),
                  "Paramètres": ("IntersectionTolerance",)},
    "Extrude": {"Limites de l'extrusion": ("Limit1Type", "Limit1", "Limit2Type", "Limit2")},
    "Cylinder": {"Paramètres :": ("Radius", "Limit1", "Limit2")},
    "Revolve": {"Valeurs limites d'angles": ("Angle1", "Angle2")},
    "Sphere": {"Relimitations de la sphère": ("LimitMode", "ParallelStart", "ParallelEnd", "MeridianStart", "MeridianEnd")},
    "Point": SECTIONS,
    "Intersection": {"Intersection courbe/courbe": ("CurveResult",), "Intersection Pièce/Surface": ("SolidResult",),
                     "Options d'extrapolation": ("ExtrapolateFirst", "NonIntersecting")},
    "Parallel": {"Paramètres": ("ParallelMode", "Corner"), "Lissage": ("Smoothing",)},
    "Circle": {"Relimitations du cercle": ("LimitMode", "StartAngle", "EndAngle")},
    "Isoparametric": {"Entrées": ("Support", "Point", "Direction", "SwapCells")},
    "Helix": {"Type": ("HelixType", "Pitch", "Revolutions", "Height"),
              "Variation du rayon": ("VariationMode", "Taper", "TaperSense", "ProfileRef")},
    "Spiral": {"Type": ("SpiralType", "EndAngle", "Turns", "EndRadius", "Pitch")},
    "Sweep": {"Éléments optionnels": ("ControlCurve", "Relimit1", "Relimit2"),
              "Lissage du balayage": ("AngularCorrection", "AngularCorrectionValue", "GuideDeviation", "GuideDeviationValue"),
              "Gestion des zones vrillées": ("RemoveCuts", "CutRetreat", "FillTwisted", "C0AsTwisted", "ConnectionStrategy")},
    "Connect": {"Première Courbe": ("ConnPoint1", "Line1", "Continuity", "Tension1"),
                "Seconde Courbe": ("ConnPoint2", "Line2", "Continuity2", "Tension2")},
    "Conic": {"Impositions aux extrémités": ("Point1", "Point2", "Direction", "Direction2", "UseTangentPoint", "TangentPoint"),
              "Impositions aux points de passage": ("UseParameter", "Parameter", "Point3", "PassPoint2", "PassPoint3",
                                                    "PassTangent1", "PassTangent2")},
    "Offset3D": {"Paramètres des coins 3D": ("Radius", "Tension")},
}


def sections(entry_kind):
    """Sections du panneau de la feature (intitulé -> champs)."""
    return SECTIONS_BY_KIND.get(entry_kind, {})


#: champs masqués des features sans table de sous-types (propriétés techniques absentes de la boîte CATIA)
HIDDEN = {
    "Blend": ("Reverse1", "Reverse2", "Tension", "NSamples"),
    "Extrude": ("Reverse",), "Cylinder": ("Reverse",),
    "Boundary": ("SubType", "Propagate", "PropagationAngle"),
    "TritangentFillet": ("Flip1", "Flip2", "UseHelpPoint", "HelpPoint", "Sections", "TrimRibbons"),
    "ShapeFillet": ("Flip1", "Flip2", "UseHelpPoint", "HelpPoint", "Sections", "TrimRibbons"),
    "FaceFillet": ("Flip1", "Flip2", "UseHelpPoint", "HelpPoint", "Sections", "TrimRibbons"),
    "Conic": ("UsePassPoint",),
    "Spine": ("Reverse",),
    "Helix": ("Direction", "Point2", "Radius", "Reverse"),
    "Spiral": ("Direction", "Point2"),
    "Sweep": ("SweepMode", "NSamples", "TwistAngle", "Frenet", "Solid",
              "ScaleProfile", "Transition"),
    "Isoparametric": ("IsoDirection", "SwapUV", "UseParameters", "U", "V"),
    "Parallel": ("OffsetMode", "Reverse"),
    "Offset3D": ("Pull",),
}

#: champs grisés tant qu'une autre propriété n'a pas la bonne valeur : (feature, champ) -> (propriété, valeurs)
ENABLED_WHEN = {
    ("SurfaceCurvature", "BlueValue"): ("AutoRange", (False,)), ("SurfaceCurvature", "RedValue"): ("AutoRange", (False,)),
    ("GlobalDeform", "Angle"): ("Mode", ("Torsion", "Flexion")), ("GlobalDeform", "Factor"): ("Mode", ("Effilement", "Étirement")),
    ("GlobalDeform", "BendDirection"): ("Mode", ("Flexion",)),
    ("Knots", "Parameter"): ("Automatic", (False,)), ("Knots", "Tolerance"): ("Mode", ("Supprimer",)),
    ("Zebra", "Angle"): ("Mode", ("Rayures",)), ("Zebra", "StripeWidth"): ("Mode", ("Rayures",)),
    ("Zebra", "DarkShare"): ("Mode", ("Rayures",)), ("Zebra", "ImageFile"): ("Mode", ("Environnement",)),
    ("Sections", "RebuildPoints"): ("Rebuild", ("Manuel",)),
    ("Sections", "FirstFace"): ("FirstContinuity", ("G1 (Tangence)", "G2 (Courbure)")),
    ("Sections", "LastFace"): ("LastContinuity", ("G1 (Tangence)", "G2 (Courbure)")),
    ("Sections", "LastContinuity"): ("ApplyAll", (False,)),
    ("Sections", "PreserveShape"): ("Alignment", ("Paramètre", "Par points")),
    ("Sections", "Direction"): ("Alignment", ("Distance", "Angle")), ("Sections", "Point1"): ("Alignment", ("Angle",)),
    ("Sections", "SpineCurve"): ("Alignment", ("Courbe de spine",)),
    ("Sections", "AlignPoints"): ("Alignment", ("Par points",)),
    ("Sections", "TolG1"): ("FirstContinuity", ("G1 (Tangence)", "G2 (Courbure)")),
    ("Sections", "TolG2"): ("FirstContinuity", ("G2 (Courbure)",)),
    ("Sections", "ClosedV"): ("PatchType", ("Unique", "Suivre les chaînes")),
    ("Blend", "AngularCorrectionValue"): ("AngularCorrection", (True,)), ("Blend", "GuideDeviationValue"): ("GuideDeviation", (True,)),
    ("Extrude", "Limit2"): ("Symmetric", (False,)), ("Extrude", "Limit2Type"): ("Symmetric", (False,)),
    ("Cylinder", "Limit2"): ("Symmetric", (False,)),
    **{("Sphere", n): ("LimitMode", ("Limitée par des angles",)) for n in ("ParallelStart", "ParallelEnd", "MeridianStart", "MeridianEnd")},
    ("Boundary", "Limit1"): ("Propagation", ("Toutes les courbes frontières", "Continuité en point", "Continuité en tangence")),
    ("Boundary", "Limit2"): ("Propagation", ("Toutes les courbes frontières", "Continuité en point", "Continuité en tangence")),
    ("TritangentFillet", "ConicRatio"): ("UseConic", (True,)),
    ("ShapeFillet", "Radius"): ("RadiusMode", ("Rayon",)), ("ShapeFillet", "Chord"): ("RadiusMode", ("Corde",)),
    ("ShapeFillet", "ConicRatio"): ("UseConic", (True,)), ("VariableFillet", "ConicRatio"): ("UseConic", (True,)),
    ("ChordFillet", "ConicRatio"): ("UseConic", (True,)),
    ("EdgeFillet", "ConicRatio"): ("UseConic", (True,)), ("FaceFillet", "ConicRatio"): ("UseConic", (True,)),
    ("Offset", "Deviation"): ("Smoothing", ("Local", "Global")),
    ("Sweep", "AngularCorrectionValue"): ("AngularCorrection", (True,)),
    ("Sweep", "GuideDeviationValue"): ("GuideDeviation", (True,)),
    ("Sweep", "CutRetreat"): ("RemoveCuts", (True,)),
    ("Helix", "Pitch"): ("HelixType", ("Pas & Hauteur", "Pas & Révolutions")),
    ("Helix", "Revolutions"): ("HelixType", ("Pas & Révolutions", "Révolutions & Hauteur")),
    ("Helix", "Height"): ("HelixType", ("Pas & Hauteur", "Révolutions & Hauteur")),
    ("Helix", "Taper"): ("VariationMode", ("Angle de variation",)),
    ("Helix", "TaperSense"): ("VariationMode", ("Angle de variation",)),
    ("Helix", "ProfileRef"): ("VariationMode", ("Profil",)),
    ("Spiral", "EndAngle"): ("SpiralType", ("Angle & Rayon", "Angle & Pas")),
    ("Spiral", "Turns"): ("SpiralType", ("Angle & Rayon", "Angle & Pas")),
    ("Spiral", "EndRadius"): ("SpiralType", ("Angle & Rayon", "Rayon & Pas")),
    ("Spiral", "Pitch"): ("SpiralType", ("Angle & Pas", "Rayon & Pas")),
    ("Spline", "Support"): ("UseSupport", (True,)),
    ("Spine", "StartPoint"): ("StartComputed", (False,)),
    ("Connect", "Continuity"): ("SubType", ("Normal",)), ("Connect", "Tension1"): ("SubType", ("Normal",)),
    ("Connect", "Continuity2"): ("SubType", ("Normal",)), ("Connect", "Tension2"): ("SubType", ("Normal",)),
    ("Conic", "Parameter"): ("UseParameter", (True,)),
    **{("Conic", n): ("UseParameter", (False,)) for n in ("Point3", "PassPoint2", "PassPoint3", "PassTangent1", "PassTangent2")},
    ("Conic", "TangentPoint"): ("UseTangentPoint", (True,)),
    ("Conic", "Direction"): ("UseTangentPoint", (False,)), ("Conic", "Direction2"): ("UseTangentPoint", (False,)),
    ("Circle", "Normal"): ("AxisManual", (True,)),
    ("Circle", "StartAngle"): ("LimitMode", ("Arc",)),
    ("Circle", "EndAngle"): ("LimitMode", ("Arc",)),
}


def solution_overflow(obj):
    """True when the last computation failed because the solution index is past the last solution (« Solution suivante »)."""
    try:
        from advanced_surface_core.persist import load_diagnostics
        return any(d.code == "AS_INPUT_INVALID" and (d.data or {}).get("field") == "Solution" for d in load_diagnostics(obj).items)
    except Exception:
        return False


def is_enabled(entry_kind, obj, name):
    cond = ENABLED_WHEN.get((entry_kind, name))
    if cond is None:
        return True
    prop, values = cond
    return getattr(obj, prop, None) in values

#: champs communs à tous les sous-types d'une feature
COMMON = {
    "Sweep": ("ControlCurve", "Relimit1", "Relimit2", "AngularCorrection", "AngularCorrectionValue", "GuideDeviation",
              "GuideDeviationValue", "RemoveCuts", "CutRetreat", "FillTwisted", "C0AsTwisted", "ConnectionStrategy",
              "CanonicalDetection"),
    "Line": ("Length2", "StartUntil", "Length1", "EndUntil", "LengthType", "Symmetric"),
    "Circle": ("LimitMode", "StartAngle", "EndAngle"),
}

#: libellé du sélecteur de sous-type
SUBTYPE_LABEL = {"Sweep": "Sous-type :", "Corner": "Type de coin :", "Connect": "Type du raccordement :", "Point": "Type de point :", "Plane": "Type de plan :", "Line": "Type de droite :", "Circle": "Type de cercle :",
                 "Projection": "Type de projection :", "Combine": "Type de combinaison :", "ReflectLine": "TYPE :"}

#: listes de choix affichées en boutons radio (comme CATIA) : (feature, champ) -> nombre de colonnes
RADIO = {("MatchEdge", "TargetType"): 3, ("Sphere", "LimitMode"): 2, ("ShapeFillet", "RadiusMode"): 2, ("VariableFillet", "Variation"): 2, ("Sweep", "ProfileType"): 4, ("Helix", "VariationMode"): 2, ("Circle", "LimitMode"): 2, ("Intersection", "CurveResult"): 2, ("Intersection", "SolidResult"): 2, ("Parallel", "Smoothing"): 3,
         ("ReflectLine", "SubType"): 2, ("ReflectLine", "AngleReference"): 2, ("Projection", "Smoothing"): 3,
         ("Line", "LengthType"): 2, ("Point", "CurveMode"): 1}


def radio_columns(entry_kind, name):
    return RADIO.get((entry_kind, name), 0)


@dataclass
class FieldSpec:
    name: str
    kind: str
    label: str
    tooltip: str = ""
    choices: list = field(default_factory=list)


#: champs de sélection facultatifs : texte affiché tant que rien n'est choisi (comme « Défaut (Origine) » de CATIA)
DEFAULT_PLACEHOLDERS = {"AxisRef": "Défaut (axe Z)", "RefDirection": "Aucune sélection", "ProfileRef": "Aucune sélection",
                        "StartPoint": "Aucune sélection", "SwapCells": "Aucune sélection", "DirRef": "Par défaut (Calculé)", "PassPoint2": "Aucune sélection", "PassPoint3": "Aucune sélection",
                        "PassTangent1": "Aucune sélection", "PassTangent2": "Aucune sélection", "ConnPoint1": "Aucune sélection",
                        "ConnPoint2": "Aucune sélection", "PullRef": "Défaut (axe Z)", "Law": "Aucune (constante)", "RefPoint": "Défaut (Origine)", "RefAxes": "Par défaut (Absolu)", "ProjSurface": "Défaut (Aucun)",
                        "Support": "Défaut (Aucun)", "BisectorPoint": "Défaut (Intersection)", "StartUntil": "Aucune sélection",
                        "EndUntil": "Aucune sélection"}

#: type d'élément attendu par les champs de sélection sans ambiguïté (les autres acceptent arête, face ou objet entier) :
#: un clic sur un autre type d'élément est refusé avec un message (sélection depuis la vue 3D)
EXPECTED_SUB = {"StartSurface": "Face", "FirstFace": "Face", "LastFace": "Face", "EditEdge": "Edge", "Limit1": "Vertex", "Limit2": "Vertex", "Face1": "Face", "Face2": "Face", "RefPlane": "Face", "RefSurface": "Face", "TargetSurface": "Face",
                "Support1": "Face", "Support2": "Face", "RefPoint": "Vertex", "Points": "Vertex", "ProjSurface": "Face",
                "Support": "Face", "BisectorPoint": "Vertex", "Surface": "Face", "StartPoint": "Vertex"}


def expected_sub(name):
    return EXPECTED_SUB.get(name, "")


#: menu contextuel d'un champ de sélection (« Créer … », comme CATIA) : commandes proposées selon l'élément attendu
_CREATE_EXTRACT = ("AdvancedSurface_Extract", "Créer l'extraction")
CREATE_MENUS = {
    "": (("AdvancedSurface_WfLine", "Créer la droite"), ("AdvancedSurface_WfIntersection", "Créer l'intersection"),
         ("AdvancedSurface_WfProjection", "Créer la projection"), ("AdvancedSurface_Join", "Créer la jonction"),
         ("AdvancedSurface_WfBoundary", "Créer la frontière"), _CREATE_EXTRACT,
         ("AdvancedSurface_MultipleExtract", "Créer l'extraction multiple"),
         ("AdvancedSurface_WfParallel", "Créer une courbe parallèle")),
    "Vertex": (("AdvancedSurface_WfPoint", "Créer le point"), _CREATE_EXTRACT),
    "Face": (_CREATE_EXTRACT, ("AdvancedSurface_Join", "Créer la jonction"), ("AdvancedSurface_OffsetSurface", "Créer le décalage"),
             ("AdvancedSurface_WfPlane", "Créer le plan")),
}


#: champs « direction ou droite » : le menu propose aussi les axes, les composantes et la direction de la boussole (CATIA)
DIRECTION_LINK_FIELDS = ("DirectionRef", "Axis", "AxisRef", "PullRef", "DirRef", "RefDirection")
DIRECTION_VECTOR_FIELDS = ("Direction", "Direction2")
_DIRECTION_ITEMS = (("@axis:X", "Composant X"), ("@axis:Y", "Composant Y"), ("@axis:Z", "Composant Z"),
                    ("@compass", "Direction de la boussole"))
DIRECTION_LINK_MENU = (("AdvancedSurface_WfLine", "Créer la droite"), ("AdvancedSurface_WfPlane", "Créer le plan"), (None, None),
                       ("@coords", "Éditer les coordonnées"), *_DIRECTION_ITEMS)
DIRECTION_VECTOR_MENU = (("@coords", "Éditer les coordonnées"), *_DIRECTION_ITEMS)


def create_menu(name):
    """Entrées « Créer … » (commande, libellé) du menu contextuel du champ ``name`` ; (None, None) = séparateur."""
    if name in DIRECTION_LINK_FIELDS:
        return DIRECTION_LINK_MENU
    return CREATE_MENUS.get(EXPECTED_SUB.get(name, ""), CREATE_MENUS[""])


def vector_menu(name):
    """Entrées du menu contextuel d'un champ vecteur de direction (vide pour les autres vecteurs)."""
    return DIRECTION_VECTOR_MENU if name in DIRECTION_VECTOR_FIELDS else ()


#: champs regroupés sous l'intitulé « Référence »
REFERENCE_FIELDS = ("RefPoint", "RefAxes")


def field_label(entry_kind, obj, spec):
    """Libellé du champ dans le sous-type courant (libellé de la propriété à défaut)."""
    labels = LABELS.get((entry_kind, spec.name))
    if labels:
        text = labels.get(str(getattr(obj, "SubType", ""))) or labels.get("*")
        if text:
            return text
    return spec.label


def placeholder(entry_kind, obj, name):
    by_sub = PLACEHOLDERS_BY_SUBTYPE.get((entry_kind, name))
    if by_sub:
        text = by_sub.get(str(getattr(obj, "SubType", ""))) or by_sub.get("*")
        if text:
            return text
    return DEFAULT_PLACEHOLDERS.get(name, "")


def after_subtype_change(entry_kind, obj):
    """Valeurs par défaut propres au type choisi ; True si l'objet a changé (les éditeurs sont alors relus)."""
    if entry_kind != "Line":
        return False
    start, end = float(obj.Length2), float(obj.Length1)
    if str(obj.SubType) == "Point-Point":
        if start == 0.0 and end == 20.0:                         # the default extension of the other types
            obj.Length1 = 0.0
            return True
    elif start == 0.0 and end == 0.0:
        obj.Length1 = 20.0
        return True
    return False


#: boutons d'action placés sous un champ plutôt qu'en bas de la boîte : (feature, action) -> champ
ANCHORED_ACTIONS = {("Connect", "reverse1"): "Tension1", ("Connect", "reverse2"): "Tension2"}


def anchored_actions(entry_kind, field_name):
    return [act for (kind, act), anchor in ANCHORED_ACTIONS.items() if kind == entry_kind and anchor == field_name]


def action_label(entry_kind, action):
    for (kind, _sub), actions in ACTIONS.items():
        if kind == entry_kind:
            for name, label in actions:
                if name == action:
                    return label
    return action


def actions_for(entry_kind, obj):
    return ACTIONS.get((entry_kind, str(getattr(obj, "SubType", ""))), ())


def after_profile_change(entry_kind, obj):
    """Nouveau type de profil du balayage : la liste des sous-types change ; True si l'objet a changé."""
    if entry_kind != "Sweep":
        return False
    from SweepFeature import CATIA_SUBTYPES, set_profile_type
    ptype = str(obj.ProfileType)
    if str(obj.SubType) in CATIA_SUBTYPES.get(ptype, {}):
        return False
    set_profile_type(obj, ptype)
    return True


def advanced_fields(entry_kind):
    return ADVANCED.get(entry_kind, ())


def apply_action(entry_kind, obj, action):
    """Applique un bouton d'action aux propriétés de ``obj`` (le panneau relit ensuite les éditeurs)."""
    sub = str(getattr(obj, "SubType", ""))
    if entry_kind == "Plane":
        if action == "reverse":
            obj.Reverse = not bool(obj.Reverse)
        elif action == "normal_to_plane":
            obj.Angle = 90.0
        elif action == "parallel_to_screen":                      # the normal of the plane is the viewing direction
            try:
                import FreeCADGui
                d = FreeCADGui.ActiveDocument.ActiveView.getViewDirection()
                obj.EqA, obj.EqB, obj.EqC = d.x, d.y, d.z
            except Exception:
                pass
        return
    if entry_kind == "Blend" and action in ("reverse1", "reverse2"):
        name = "Reverse1" if action == "reverse1" else "Reverse2"
        setattr(obj, name, not bool(getattr(obj, name)))
        return
    if entry_kind == "Connect" and action in ("reverse1", "reverse2"):
        name = "ReverseDir1" if action == "reverse1" else "ReverseDir2"
        setattr(obj, name, not bool(getattr(obj, name)))
        return
    if entry_kind == "Corner" and action == "next_solution":
        obj.Solution = int(obj.Solution) + 1
        return
    if entry_kind == "Circle" and action == "next_solution":
        obj.Solution = int(obj.Solution) + 1
        return
    if entry_kind in ("Spine", "Helix", "Extrude", "Cylinder") and action == "reverse":
        obj.Reverse = not bool(obj.Reverse)
        return
    if entry_kind == "Parallel" and action == "reverse":
        obj.Reverse = not bool(obj.Reverse)
        return
    if entry_kind == "Offset3D" and action == "reverse_offset":
        obj.Offset = -float(obj.Offset)
        return
    if entry_kind == "Line":
        if action == "reverse":
            obj.Reverse = not bool(obj.Reverse)
        elif action == "normal_to_curve":
            obj.Angle = 90.0
        elif action == "next_solution":
            obj.Solution = int(obj.Solution) + 1
        return
    if entry_kind != "Point":
        return
    if action == "midpoint":
        obj.Ratio = 0.5
        obj.FromEnd = False
        if sub == "Sur courbe":
            obj.CurveMode = "Fraction de longueur de courbe"
            obj.RefPoint = None
    elif action == "nearest_end" and sub == "Sur courbe":
        try:
            edge = obj.Line1[0].Shape.getElement(obj.Line1[1][0]) if obj.Line1[1] and obj.Line1[1][0] else obj.Line1[0].Shape.Edges[0]
            here = obj.Shape.Vertexes[0].Point
        except Exception:
            return
        a, b = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
        obj.RefPoint = None
        obj.FromEnd = bool((here - b).Length < (here - a).Length)

DIALOG_TITLE = {"Thicken": "Épaissir", "PatchOpenings": "Boucher les ouvertures", "Ruled": "Surface réglée", "BoundedPlane": "Plan limité", "Tube": "Tube", "HighlightLines": "Lignes de brillance", "SurfaceCurvature": "Analyse de courbure surfacique", "Zebra": "Zébra et environnement", "Rebuild": "Reconstruire", "Fit": "Ajuster à la tolérance", "ChangeDegree": "Changer le degré", "Knots": "Nœuds", "Fair": "Lissage", "PointDeviation": "Écart de points", "Patch": "Patch", "EdgeSurface": "Surface par bords", "SurfaceDiagnostic": "Diagnostic de surface", "MeanCurve": "Courbe moyenne", "PolesCurve": "Courbe par pôles de surface", "ChamferCurve": "Chanfrein de courbes", "VertexRound": "Congé de sommets", "Flow": "Glisser le long d'une courbe", "SoftMove": "Déplacement progressif", "GlobalDeform": "Déformation globale", "FaceChamfer": "Chanfrein de surfaces", "EdgeChamfer": "Chanfrein d'arêtes", "MergeSurfaces": "Fusionner les surfaces", "Sections": "Surface par courbes", "CurveMesh": "Surface par maillage de courbes", "MatchEdge": "Raccord d'arête", "Poles": "Pôles et nœuds", "Blend": "Définition de la surface de raccord", "Extrude": "Définition de l'extrusion", "Revolve": "Définition de la surface de révolution",
                "Sphere": "Définition de la sphère", "Cylinder": "Définition du Cylindre", "Boundary": "Définition de la courbe frontière", "TritangentFillet": "Définition du congé tritangent", "ShapeFillet": "Définition du congé de raccordement", "VariableFillet": "Congé de rayon variable",
                "ChordFillet": "Congé à longueur de corde", "EdgeFillet": "Définition du congé", "FaceFillet": "Congé face-face", "Offset": "Définition de la surface décalée", "VariableOffset": "Définition de la surface décalée variable",
                "RoughOffset": "Définition de la surface décalée floue", "Sweep": "Définition de la surface de balayage", "Helix": "Définition de la courbe Hélice", "Spiral": "Définition de la courbe Spirale",
                "Spline": "Définition de la courbe", "Spine": "Courbe de contrôle :", "Contour": "Définition du contour",
                "Isoparametric": "Isoparamètre", "Corner": "Définition du coin", "Connect": "Définition d'une courbe de raccord",
                "Conic": "Définition de la conique", "Intersection": "Définition de l'intersection", "Parallel": "Définition de la courbe parallèle",
                "Offset3D": "Définition de la courbe parallèle 3D", "Point": "Définition de point", "Plane": "Définition du plan", "Line": "Définition de la droite",
                "Circle": "Définition du cercle", "Projection": "Définition de la projection",
                "Combine": "Définition de la combinaison", "ReflectLine": "Définition de la ligne de reflet"}


def dialog_title(kind, default):
    return DIALOG_TITLE.get(kind, default)


def subtype_label(kind, default):
    return SUBTYPE_LABEL.get(kind, default)


def _label(name, doc):
    """Texte du champ : la documentation de la propriété (courte) ou, à défaut, le nom."""
    text = (doc or "").strip()
    return text if text else name


def describe(obj):
    """Champs éditables de ``obj`` dans l'ordre de déclaration des propriétés."""
    fields = []
    for name in obj.PropertiesList:
        if name in RESULT_PROPERTIES:
            continue
        try:
            if obj.getGroupOfProperty(name) != GROUP:
                continue
            kind = _KINDS.get(obj.getTypeIdOfProperty(name))
        except Exception:
            continue
        if kind is None:
            continue
        doc = obj.getDocumentationOfProperty(name)
        choices = list(obj.getEnumerationsOfProperty(name)) if kind == "enum" else []
        fields.append(FieldSpec(name, kind, _label(name, doc), doc or "", choices))
    # FreeCAD ne conserve pas l'ordre de déclaration : le type d'abord, puis les éléments à sélectionner, puis les paramètres
    rank = lambda f: 0 if f.name == "SubType" else 1 if f.kind in SELECTION_KINDS else 2                # noqa: E731
    return sorted(fields, key=lambda f: (rank(f), f.name))


def row_order(entry_kind, fields):
    """Ordre des lignes du panneau. Features à modes : le type, puis les champs dans l'ordre de première apparition dans la
    table des sous-types (X, Y, Z puis le bloc Référence pour un point par coordonnées…), puis les champs communs."""
    table = SUBTYPE_FIELDS.get(entry_kind)
    if table is None:
        explicit = FIELD_ORDER.get(entry_kind)
        if not explicit:
            return list(fields)
        by_name = {f.name: f for f in fields}
        head = [by_name[n] for n in explicit if n in by_name]
        return head + [f for f in fields if f.name not in explicit]
    order = ["ProfileType", "SubType"] if entry_kind == "Sweep" else ["SubType"]
    order.extend(FIELD_ORDER.get(entry_kind, ()))
    for names in table.values():
        order.extend(n for n in names if n not in order)
    order.extend(n for n in COMMON.get(entry_kind, ()) if n not in order)
    by_name = {f.name: f for f in fields}
    ordered = [by_name[n] for n in order if n in by_name]
    return ordered + [f for f in fields if f.name not in order]


def required_links(entry_kind, obj):
    """Noms des liens utiles pour le sous-type courant, ou None quand aucun filtrage ne s'applique."""
    sub = str(getattr(obj, "SubType", ""))
    if entry_kind == "Point":
        return POINT_LINKS.get(sub)
    if entry_kind in ("Plane", "Line", "Circle"):
        try:
            from WireframeFeatures import _REQUIRED_LINKS
            return _REQUIRED_LINKS.get(entry_kind, {}).get(sub)
        except Exception:
            return None
    return None


def sub_key(entry_kind, obj):
    """Clé du sous-type dans les tables : « Ligne/… » pour le type de profil Ligne du balayage."""
    sub = str(getattr(obj, "SubType", ""))
    if entry_kind == "Sweep" and str(getattr(obj, "ProfileType", "")) in ("Ligne", "Cercle", "Conique"):
        return str(obj.ProfileType) + "/" + sub
    return sub


def _condition_met(entry_kind, obj, name):
    cond = CONDITIONAL.get((entry_kind, name))
    if cond is None:
        return True
    prop, values, subtypes = cond
    if str(getattr(obj, "SubType", "")) not in subtypes:
        return True
    return str(getattr(obj, prop, "")) in values


def visible_fields(entry_kind, obj, fields):
    """Champs à afficher. Features à modes de création : seul le contenu du type choisi (``SUBTYPE_FIELDS``) ;
    sinon les liens non nécessaires au sous-type sont masqués."""
    table = SUBTYPE_FIELDS.get(entry_kind)
    if table is not None:
        names = table.get(sub_key(entry_kind, obj))
        if names is not None:
            order = (["ProfileType"] if entry_kind == "Sweep" else []) + ["SubType"] + list(names) + list(COMMON.get(entry_kind, ()))
            order = [n for n in order if _condition_met(entry_kind, obj, n)]
            by_name = {f.name: f for f in fields}
            return [by_name[n] for n in order if n in by_name]
    hidden = HIDDEN.get(entry_kind, ())
    fields = [f for f in fields if f.name not in hidden]
    needed = required_links(entry_kind, obj) if entry_kind else None
    if needed is None:
        return list(fields)
    return [f for f in fields if f.kind not in SELECTION_KINDS or f.name in needed]


# ---------------------------------------------------------------------------
# valeurs
# ---------------------------------------------------------------------------

def _sub_of(subs):
    if isinstance(subs, str):
        return subs
    subs = [s for s in (subs or []) if s]
    return subs[0] if subs else ""


def get_value(obj, spec):
    """Valeur simple du champ : liens -> (objet, sous-élément) ; vecteurs -> (x, y, z)."""
    if spec.kind == "splinetable":
        return _spline_rows(obj)
    raw = getattr(obj, spec.name)
    if spec.kind == "link":
        if not raw or not raw[0]:
            return None
        return (raw[0], _sub_of(raw[1] if len(raw) > 1 else ""))
    if spec.kind == "linklist":
        out = []
        for item in raw or []:
            out.append((item[0], _sub_of(item[1])))
        return out
    if spec.kind == "objlist":
        return list(raw or [])
    if spec.kind == "vector":
        return (raw.x, raw.y, raw.z)
    if spec.kind == "vectorlist":
        return [(v.x, v.y, v.z) for v in raw or []]
    if spec.kind == "floatlist":
        return [float(x) for x in raw or []]
    if spec.kind in ("float",):
        return float(raw)
    if spec.kind == "int":
        return int(raw)
    if spec.kind == "bool":
        return bool(raw)
    return str(raw)


def set_value(obj, spec, value):
    """Écrit ``value`` (forme de ``get_value``) dans la propriété ; True si la valeur a changé."""
    if get_value(obj, spec) == value:
        return False
    import FreeCAD as App
    if spec.kind == "splinetable":
        _write_spline_rows(obj, value)
        return True
    if spec.kind == "link":
        setattr(obj, spec.name, None if value is None else (value[0], value[1]))
    elif spec.kind == "linklist":
        setattr(obj, spec.name, [(o, [s] if s else [""]) for o, s in value])
    elif spec.kind == "objlist":
        setattr(obj, spec.name, list(value))
    elif spec.kind == "vector":
        setattr(obj, spec.name, App.Vector(*value))
    elif spec.kind == "vectorlist":
        setattr(obj, spec.name, [App.Vector(*v) for v in value])
    elif spec.kind == "floatlist":
        setattr(obj, spec.name, [float(x) for x in value])
    else:
        setattr(obj, spec.name, value)
    return True


def _spline_rows(obj):
    """Lignes du tableau d'une spline : un point et ses contraintes (tangente, tension, courbure)."""
    zero = lambda v: (v.x, v.y, v.z) if (v.x or v.y or v.z) else None                      # noqa: E731
    tangents, tensions = list(obj.TangentDirs), list(obj.Tensions)
    cdirs, radii = list(obj.CurvatureDirs), list(obj.CurvatureRadii)
    rows = []
    for i, item in enumerate(obj.Points or []):
        rows.append({"point": (item[0], _sub_of(item[1])),
                     "tangent": zero(tangents[i]) if i < len(tangents) else None,
                     "tension": float(tensions[i]) if i < len(tensions) and tensions[i] else 1.0,
                     "cdir": zero(cdirs[i]) if i < len(cdirs) else None,
                     "radius": float(radii[i]) if i < len(radii) else 0.0})
    return rows


def _write_spline_rows(obj, rows):
    import FreeCAD as App
    obj.Points = [(r["point"][0], [r["point"][1]] if r["point"][1] else [""]) for r in rows]
    obj.TangentDirs = [App.Vector(*(r["tangent"] or (0.0, 0.0, 0.0))) for r in rows]
    obj.Tensions = [float(r["tension"]) for r in rows]
    obj.CurvatureDirs = [App.Vector(*(r["cdir"] or (0.0, 0.0, 0.0))) for r in rows]
    obj.CurvatureRadii = [float(r["radius"]) for r in rows]


def parse_vectors(text):
    """Texte « x y z » par ligne -> liste de triplets ; ValueError avec la ligne fautive."""
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip().replace(";", " ").replace(",", " ")
        if not line:
            continue
        parts = line.split()
        if len(parts) != 3:
            raise ValueError("ligne %d : trois nombres attendus" % number)
        try:
            out.append(tuple(float(p) for p in parts))
        except ValueError:
            raise ValueError("ligne %d : nombre invalide" % number) from None
    return out


def parse_floats(text):
    try:
        return [float(p) for p in text.replace(";", " ").replace(",", " ").split()]
    except ValueError:
        raise ValueError("nombre invalide") from None


# ---------------------------------------------------------------------------
# remplissage depuis la sélection
# ---------------------------------------------------------------------------

def autofill(fields, selection, already=()):
    """Affecte la sélection aux champs de sélection, dans l'ordre : chaque lien simple prend l'élément suivant,
    la première liste prend tout le reste. ``selection`` : liste de (objet, [sous-éléments]).
    Retourne {nom: valeur} (formes de ``get_value``)."""
    items = []
    for obj, subs in selection:
        subs = [s for s in (subs or []) if s]
        if subs:
            items.extend((obj, s) for s in subs)
        else:
            items.append((obj, ""))
    out = {}
    for f in fields:
        if f.name in already or f.kind not in SELECTION_KINDS or not items:
            continue
        if f.kind == "link":
            out[f.name] = items.pop(0)
        elif f.kind == "splinetable":
            out[f.name] = [new_spline_row(i) for i in items]
            items.clear()
        elif f.kind == "linklist":
            out[f.name] = list(items)
            items.clear()
        else:                                          # objlist : objets distincts
            seen, objs = set(), []
            for o, _s in items:
                if o.Name not in seen:
                    seen.add(o.Name)
                    objs.append(o)
            out[f.name] = objs
            items.clear()
    return out
