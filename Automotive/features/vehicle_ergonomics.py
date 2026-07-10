# -*- coding: utf-8 -*-
"""Objets paramétriques d'ergonomie (étapes 8 et 9).

- DriverErgonomics : nœud central liant contexte/véhicule/point H/talon,
  avec traçabilité des sources (calibré / véhicule / utilisateur / heuristique) ;
- MannequinInstance : mannequin STEP importé, placé sur le point H, qui
  SUIT le point H au recompute.
- ErgoOffsetPoint : point œil ou sommet de tête, dont l'offset est lu dans
  ``ergo_data`` et qui suit le point H au recompute ;
- VisionLine : construction sagittale depuis un point œil, avec un angle
  explicitement fourni par l'utilisateur ;
- ErgoReferenceShape : géométrie de référence (enveloppe tête H95) stockée
  dans le document et placée sur le point H.

Builders purs (SOUS transaction côté commandes). ViewProviders : aucun
proxy Python (affichage FreeCAD par défaut) → aucun risque headless.
Aucune référence Python morte (résolution par PropertyLink).
"""

from __future__ import annotations

import FreeCAD
import Part

_PERCENTILES = ["F05", "H50", "H95"]
_SIDES = ["driver", "passenger"]
_HPOINT_SOURCES = ["UNSET", "VEHICLE", "USER", "HEURISTIC"]
_HEEL_SOURCES = ["UNSET", "CALIBRATED", "USER", "HEURISTIC"]
_CALIB_STATUS = ["UNKNOWN", "CALIBRATED", "PARTIAL", "HEURISTIC", "INVALID"]


class DriverErgonomicsProxy:
    """Nœud d'ergonomie conducteur. Pas de géométrie propre."""

    AUTOMOTIVE_TYPE = "DriverErgonomics"

    def __init__(self, obj):
        obj.Proxy = self
        self._setup_properties(obj)

    def _setup_properties(self, obj):
        def add(ptype, name, group, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(ptype, name, group, doc)

        add("App::PropertyString", "AutomotiveType", "Automotive", "Type interne")
        obj.AutomotiveType = self.AUTOMOTIVE_TYPE
        obj.setEditorMode("AutomotiveType", 1)

        add("App::PropertyLink", "VehicleContext", "Links", "VehicleContext lié")
        add("App::PropertyLink", "LegacyVehicle", "Links", "AutomotiveVehicle lié (option)")
        add("App::PropertyLink", "HPoint", "Links", "Objet DriverHPoint")
        add("App::PropertyLink", "HeelPoint", "Links", "Objet DriverHeelPoint")

        add("App::PropertyEnumeration", "Percentile", "Occupant", "Percentile mannequin")
        obj.Percentile = _PERCENTILES
        obj.Percentile = "H50"
        add("App::PropertyString", "Population", "Occupant", "Population / genre si connu")
        add("App::PropertyInteger", "Row", "Occupant", "Rang (1 = avant)")
        obj.Row = 1
        add("App::PropertyEnumeration", "Side", "Occupant", "Côté")
        obj.Side = _SIDES
        obj.Side = "driver"

        trace = "Traçabilité"
        add("App::PropertyString", "DataSource", trace, "Origine des données ergo")
        add("App::PropertyEnumeration", "HPointSource", trace, "Source du point H")
        obj.HPointSource = _HPOINT_SOURCES
        obj.HPointSource = "UNSET"
        add("App::PropertyEnumeration", "HeelPointSource", trace, "Source du point talon")
        obj.HeelPointSource = _HEEL_SOURCES
        obj.HeelPointSource = "UNSET"
        add("App::PropertyBool", "IsHPointHeuristic", trace, "Point H heuristique ?")
        add("App::PropertyBool", "IsHeelPointHeuristic", trace, "Point talon heuristique ?")
        obj.IsHeelPointHeuristic = True
        add("App::PropertyEnumeration", "CalibrationStatus", trace, "Statut de calibration")
        obj.CalibrationStatus = _CALIB_STATUS
        obj.CalibrationStatus = "UNKNOWN"
        add("App::PropertyString", "LastValidationMessage", trace, "Dernier message de validation")

    def execute(self, obj):
        # Nœud logique : pas de shape. Les points/mannequins liés portent la
        # géométrie et se recomputent via leurs propres proxies.
        pass

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self._setup_properties(obj)

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None

    def dumps(self):
        return None

    def loads(self, state):
        return None


class MannequinInstanceProxy:
    """Mannequin STEP importé, placé sur le point H et le SUIVANT.

    La géométrie source est stockée en propriété (SourceShape) : pas de
    ré-import au recompute, pas de dépendance à un fichier externe après
    création (survit au save/reload sans le .stp)."""

    AUTOMOTIVE_TYPE = "MannequinInstance"

    def __init__(self, obj, shape=None):
        obj.Proxy = self
        self._setup_properties(obj)
        if shape is not None:
            obj.SourceShape = shape

    def _setup_properties(self, obj):
        def add(ptype, name, group, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(ptype, name, group, doc)

        add("App::PropertyString", "AutomotiveType", "Automotive", "Type interne")
        obj.AutomotiveType = self.AUTOMOTIVE_TYPE
        obj.setEditorMode("AutomotiveType", 1)

        add("App::PropertyLink", "Ergonomics", "Links", "DriverErgonomics lié")
        add("App::PropertyLink", "ReferencePoint", "Links", "Point de placement (DriverHPoint)")
        add("App::PropertyString", "ResourceId", "Resource", "Identifiant catalogue")
        add("App::PropertyString", "ResourcePath", "Resource", "Chemin source (traçabilité)")
        add("App::PropertyString", "Percentile", "Resource", "Percentile")
        add("App::PropertyInteger", "Row", "Occupant", "Rang")
        obj.Row = 1
        add("App::PropertyString", "Side", "Occupant", "Côté")
        add("App::PropertyPlacement", "SourcePlacement", "Placement",
            "Placement local d'origine (import)")
        add("App::PropertyVector", "CalibrationOffset", "Placement",
            "Décalage de calibration (0 par défaut, ajustable)")
        add("App::PropertyBool", "IsCalibrated", "Placement", "Placement calibré ?")
        add("App::PropertyString", "ImportStatus", "Resource", "Statut d'import")
        add("Part::PropertyPartShape", "SourceShape", "Geometry",
            "Géométrie mannequin importée (repère local)")

    def _hpoint_vector(self, obj):
        ref = obj.ReferencePoint
        if ref is None:
            return None
        try:
            return FreeCAD.Vector(ref.X.Value, ref.Y.Value, ref.Z.Value)
        except Exception:
            return None

    def execute(self, obj):
        source = getattr(obj, "SourceShape", None)
        if source is None or source.isNull():
            obj.Shape = Part.Shape()
            return
        obj.Shape = source
        target = self._hpoint_vector(obj)
        if target is not None:
            # Placement : origine locale (point H mannequin = 0,0,0) → point H
            # véhicule + offset de calibration. Suit le point H au recompute.
            offset = getattr(obj, "CalibrationOffset", FreeCAD.Vector())
            obj.Placement = FreeCAD.Placement(target + offset, FreeCAD.Rotation())

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self._setup_properties(obj)

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None

    def dumps(self):
        return None

    def loads(self, state):
        return None


class ErgoOffsetPointProxy:
    """Point ergonomique à OFFSET d'un point de référence (ex. œil = point H
    + offset lu dans ergo_data). Suit la référence au recompute. L'offset
    est traçable (DataFile = fichier source réel)."""

    AUTOMOTIVE_TYPE = "ErgoOffsetPoint"

    def __init__(self, obj, kind="Oeil"):
        obj.Proxy = self
        self._setup_properties(obj)
        obj.PointKind = kind

    def _setup_properties(self, obj):
        def add(ptype, name, group, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(ptype, name, group, doc)

        add("App::PropertyString", "AutomotiveType", "Automotive", "Type interne")
        obj.AutomotiveType = self.AUTOMOTIVE_TYPE
        obj.setEditorMode("AutomotiveType", 1)
        add("App::PropertyLink", "ReferencePoint", "Links",
            "Point de référence (DriverHPoint)")
        add("App::PropertyString", "PointKind", "Ergo", "Oeil / SommetTete")
        add("App::PropertyString", "Percentile", "Ergo", "Percentile (F05/H50/H95)")
        add("App::PropertyInteger", "RG", "Ergo", "Rang (1/2)")
        add("App::PropertyDistance", "OffsetX", "Offset", "Offset X depuis la référence (mm)")
        add("App::PropertyDistance", "OffsetY", "Offset", "Offset Y (mm)")
        add("App::PropertyDistance", "OffsetZ", "Offset", "Offset Z (mm)")
        add("App::PropertyString", "DataFile", "Traçabilité",
            "Fichier ergo_data source de l'offset")

    def execute(self, obj):
        ref = obj.ReferencePoint
        if ref is None:
            FreeCAD.Console.PrintWarning(
                "[Automotive] %s : pas de point de référence — shape vide.\n" % obj.Name)
            obj.Shape = Part.Shape()
            return
        try:
            base = FreeCAD.Vector(ref.X.Value, ref.Y.Value, ref.Z.Value)
        except Exception:
            obj.Shape = Part.Shape()
            return
        offset = FreeCAD.Vector(obj.OffsetX.Value, obj.OffsetY.Value, obj.OffsetZ.Value)
        obj.Shape = Part.Vertex(base + offset)

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self._setup_properties(obj)

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None

    def dumps(self):
        return None

    def loads(self, state):
        return None


class VisionLineProxy:
    """Ligne de vision sagittale depuis un point œil (le suit au recompute).

    AngleDownDeg est un PARAMÈTRE UTILISATEUR (aucun angle normatif) ;
    Length est une longueur de tracé, pas une donnée anthropométrique."""

    AUTOMOTIVE_TYPE = "VisionLine"

    def __init__(self, obj):
        obj.Proxy = self
        self._setup_properties(obj)

    def _setup_properties(self, obj):
        def add(ptype, name, group, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(ptype, name, group, doc)

        add("App::PropertyString", "AutomotiveType", "Automotive", "Type interne")
        obj.AutomotiveType = self.AUTOMOTIVE_TYPE
        obj.setEditorMode("AutomotiveType", 1)
        add("App::PropertyLink", "EyePoint", "Links", "Point œil source")
        add("App::PropertyFloat", "AngleDownDeg", "Vision",
            "Angle sous l'horizontale (deg, négatif = vers le haut) — utilisateur")
        add("App::PropertyLength", "Length", "Vision", "Longueur de tracé (mm)")
        if obj.Length.Value == 0:
            obj.Length = 5000.0

    def execute(self, obj):
        eye = obj.EyePoint
        if eye is None or eye.Shape.isNull() or not eye.Shape.Vertexes:
            FreeCAD.Console.PrintWarning(
                "[Automotive] %s : pas de point œil — shape vide.\n" % obj.Name)
            obj.Shape = Part.Shape()
            return
        from ergonomics.vision import vision_line_points

        origin = eye.Shape.Vertexes[0].Point
        start, end = vision_line_points(
            [origin.x, origin.y, origin.z], obj.AngleDownDeg, obj.Length.Value)
        obj.Shape = Part.makeLine(FreeCAD.Vector(*start), FreeCAD.Vector(*end))

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self._setup_properties(obj)

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None

    def dumps(self):
        return None

    def loads(self, state):
        return None


class ErgoReferenceShapeProxy:
    """Géométrie ergonomique locale placée sur un point de référence.

    La ``SourceShape`` est stockée dans le document afin que l'objet survive
    au save/reload sans dépendre du STEP d'origine. Aucune rotation ou échelle
    implicite n'est appliquée : les repères locaux audités sont supposés
    alignés sur le référentiel véhicule, hypothèse tracée dans ``DataFile``.
    """

    AUTOMOTIVE_TYPE = "ErgoReferenceShape"

    def __init__(self, obj, shape=None, kind="HeadEnvelope"):
        obj.Proxy = self
        self._setup_properties(obj)
        obj.ShapeKind = kind
        if shape is not None:
            obj.SourceShape = shape

    def _setup_properties(self, obj):
        def add(ptype, name, group, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(ptype, name, group, doc)

        add("App::PropertyString", "AutomotiveType", "Automotive", "Type interne")
        obj.AutomotiveType = self.AUTOMOTIVE_TYPE
        obj.setEditorMode("AutomotiveType", 1)
        add("App::PropertyLink", "ReferencePoint", "Links",
            "Point de référence (DriverHPoint)")
        add("App::PropertyString", "ShapeKind", "Ergo", "Nature de la géométrie")
        add("App::PropertyString", "Percentile", "Ergo", "Profil source")
        add("App::PropertyString", "DataFile", "Traçabilité", "Fichier STEP source")
        add("Part::PropertyPartShape", "SourceShape", "Geometry",
            "Géométrie locale stockée dans le document")

    def execute(self, obj):
        source = getattr(obj, "SourceShape", None)
        ref = obj.ReferencePoint
        if source is None or source.isNull() or ref is None:
            obj.Shape = Part.Shape()
            return
        try:
            base = FreeCAD.Vector(ref.X.Value, ref.Y.Value, ref.Z.Value)
        except Exception:
            obj.Shape = Part.Shape()
            return
        obj.Shape = source
        obj.Placement = FreeCAD.Placement(base, FreeCAD.Rotation())

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self._setup_properties(obj)

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None

    def dumps(self):
        return None

    def loads(self, state):
        return None


# ---------------------------------------------------------------------------
# Accès / builders purs
# ---------------------------------------------------------------------------

def get_driver_ergonomics(doc):
    if doc is None:
        return None
    for obj in doc.Objects:
        if getattr(obj, "AutomotiveType", "") == DriverErgonomicsProxy.AUTOMOTIVE_TYPE:
            return obj
    return None


def find_mannequin_instances(doc, resource_id=None):
    out = []
    for obj in doc.Objects if doc else []:
        if getattr(obj, "AutomotiveType", "") == MannequinInstanceProxy.AUTOMOTIVE_TYPE:
            if resource_id is None or getattr(obj, "ResourceId", "") == resource_id:
                out.append(obj)
    return out


def find_ergo_offset_points(doc, profile=None, rg=None, kind=None):
    """Points œil/sommet tête créés dans le document, avec filtres optionnels."""
    out = []
    for obj in doc.Objects if doc else []:
        if getattr(obj, "AutomotiveType", "") != ErgoOffsetPointProxy.AUTOMOTIVE_TYPE:
            continue
        if profile is not None and getattr(obj, "Percentile", "") != profile:
            continue
        if rg is not None and int(getattr(obj, "RG", 0)) != int(rg):
            continue
        if kind is not None and getattr(obj, "PointKind", "") != kind:
            continue
        out.append(obj)
    return out


def find_vision_lines(doc):
    return [obj for obj in (doc.Objects if doc else [])
            if getattr(obj, "AutomotiveType", "") == VisionLineProxy.AUTOMOTIVE_TYPE]


def find_ergo_reference_shapes(doc, kind=None):
    out = []
    for obj in doc.Objects if doc else []:
        if getattr(obj, "AutomotiveType", "") != ErgoReferenceShapeProxy.AUTOMOTIVE_TYPE:
            continue
        if kind is None or getattr(obj, "ShapeKind", "") == kind:
            out.append(obj)
    return out


def make_driver_ergonomics(doc, context=None, vehicle=None):
    from features.obj_vehicle_references import get_architecture_group

    obj = doc.addObject("App::FeaturePython", "DriverErgonomics")
    DriverErgonomicsProxy(obj)
    obj.Label = "Ergonomie conducteur"
    if context is not None:
        obj.VehicleContext = context
    if vehicle is not None:
        obj.LegacyVehicle = vehicle
    get_architecture_group(doc).addObject(obj)
    return obj


def make_mannequin_instance(doc, resource_id, resource_path, shape,
                            reference_point, percentile="H50", row=1,
                            side="driver", ergonomics=None):
    from features.obj_vehicle_references import get_architecture_group

    name = "Mannequin_%s" % percentile
    obj = doc.addObject("Part::FeaturePython", name)
    MannequinInstanceProxy(obj, shape=shape)
    obj.ResourceId = resource_id
    obj.ResourcePath = resource_path
    obj.Percentile = percentile
    obj.Row = int(row)
    obj.Side = side
    obj.ReferencePoint = reference_point
    obj.SourcePlacement = FreeCAD.Placement()
    obj.CalibrationOffset = FreeCAD.Vector(0, 0, 0)
    obj.IsCalibrated = False
    obj.ImportStatus = "IMPORTED"
    if ergonomics is not None:
        obj.Ergonomics = ergonomics
    obj.Label = name
    get_architecture_group(doc).addObject(obj)
    return obj


def make_ergo_offset_point(doc, reference_point, entry):
    """Crée un point réel issu d'une entrée de ``vision.eye_offset``."""
    from features.obj_vehicle_references import get_architecture_group

    kind_token = "Eye" if entry["kind"] == "Oeil" else "HeadTop"
    name = "Ergo%s_%s_RG%d" % (kind_token, entry["profile"], entry["rg"])
    obj = doc.addObject("Part::FeaturePython", name)
    ErgoOffsetPointProxy(obj, kind=entry["kind"])
    obj.ReferencePoint = reference_point
    obj.Percentile = entry["profile"]
    obj.RG = int(entry["rg"])
    obj.OffsetX, obj.OffsetY, obj.OffsetZ = entry["offset"]
    obj.DataFile = entry["source_file"]
    obj.Label = "%s %s RG%d" % (entry["kind"], entry["profile"], entry["rg"])
    get_architecture_group(doc).addObject(obj)
    return obj


def make_vision_line(doc, eye_point, angle_down_deg, length_mm):
    """Crée une ligne de vision depuis un ``ErgoOffsetPoint`` de type œil."""
    from features.obj_vehicle_references import get_architecture_group

    name = "VisionLine_%s" % eye_point.Name
    obj = doc.addObject("Part::FeaturePython", name)
    VisionLineProxy(obj)
    obj.EyePoint = eye_point
    obj.AngleDownDeg = float(angle_down_deg)
    obj.Length = float(length_mm)
    obj.Label = "Ligne de vision — %s" % eye_point.Label
    get_architecture_group(doc).addObject(obj)
    return obj


def make_head_envelope(doc, reference_point, shape, source_file):
    """Place l'enveloppe filaire tête H95 réelle sur le point H."""
    from features.obj_vehicle_references import get_architecture_group

    obj = doc.addObject("Part::FeaturePython", "H95HeadEnvelope")
    ErgoReferenceShapeProxy(obj, shape=shape, kind="HeadEnvelope")
    obj.ReferencePoint = reference_point
    obj.Percentile = "H95"
    obj.DataFile = source_file
    obj.Label = "Enveloppe tête H95"
    get_architecture_group(doc).addObject(obj)
    return obj
