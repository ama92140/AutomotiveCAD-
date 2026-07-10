# -*- coding: utf-8 -*-
"""Objets paramétriques d'ergonomie (étape 8).

- DriverErgonomics : nœud central liant contexte/véhicule/point H/talon,
  avec traçabilité des sources (calibré / véhicule / utilisateur / heuristique) ;
- MannequinInstance : mannequin STEP importé, placé sur le point H, qui
  SUIT le point H au recompute.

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
