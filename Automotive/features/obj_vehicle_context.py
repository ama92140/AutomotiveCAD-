# -*- coding: utf-8 -*-
"""VehicleContext MVP : objet central des paramètres d'architecture véhicule.

CONVENTION (alignée sur le système d'axes ISO 4130 existant du workbench,
voir features/obj_axis_system.py — on n'introduit PAS une seconde convention) :
- unités internes : mm ;
- X+ : vers l'AVANT du véhicule ; X = 0 : essieu ARRIÈRE ;
- Y+ : vers la gauche ; Y = 0 : plan de symétrie longitudinal ;
- Z+ : vertical haut ; Z = 0 : sol.

Un document = un VehicleContext maximum. Les objets de référence
(axes, plans, roues — obj_vehicle_references.py) le pointent par
App::PropertyLink : modifier l'empattement les repositionne au recompute.

Builders PURS (sans transaction) : les commandes API les enveloppent dans
TransactionGuard. Aucun import FreeCADGui.
"""

from __future__ import annotations

import FreeCAD

ORIGIN_CONVENTION = (
    "X=0 : essieu arrière ; Y=0 : plan de symétrie longitudinal ; Z=0 : sol"
)
AXIS_CONVENTION = "ISO 4130 : X+ avant, Y+ gauche, Z+ haut ; unités mm"

DEFAULTS = {
    "project_name": "Nouveau projet",
    "vehicle_code": "",
    "wheelbase": 2700.0,
    "track_front": 1540.0,
    "track_rear": 1520.0,
    "front_overhang": 900.0,
    "rear_overhang": 950.0,
    "ground_clearance": 150.0,
    "wheel_radius": 340.0,
    "wheel_width": 225.0,
}

#: propriété FreeCAD ↔ clé de paramètre API
PROPERTY_MAP = {
    "ProjectName": "project_name",
    "VehicleCode": "vehicle_code",
    "Wheelbase": "wheelbase",
    "TrackFront": "track_front",
    "TrackRear": "track_rear",
    "FrontOverhang": "front_overhang",
    "RearOverhang": "rear_overhang",
    "GroundClearance": "ground_clearance",
    "WheelRadius": "wheel_radius",
    "WheelWidth": "wheel_width",
}

_STRING_PROPS = {"ProjectName", "VehicleCode"}


class VehicleContextProxy:
    """Proxy App::FeaturePython — données pures, pas de géométrie."""

    AUTOMOTIVE_TYPE = "VehicleContext"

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

        add("App::PropertyString", "ProjectName", "Identification", "Nom du projet")
        add("App::PropertyString", "VehicleCode", "Identification", "Code véhicule interne")

        grp = "Architecture"
        add("App::PropertyLength", "Wheelbase", grp, "Empattement")
        add("App::PropertyLength", "TrackFront", grp, "Voie avant")
        add("App::PropertyLength", "TrackRear", grp, "Voie arrière")
        add("App::PropertyLength", "FrontOverhang", grp, "Porte-à-faux avant")
        add("App::PropertyLength", "RearOverhang", grp, "Porte-à-faux arrière")
        add("App::PropertyLength", "GroundClearance", grp, "Garde au sol")
        add("App::PropertyLength", "WheelRadius", grp, "Rayon de roue (référence)")
        add("App::PropertyLength", "WheelWidth", grp, "Largeur de roue (référence)")

        conv = "Conventions"
        add("App::PropertyString", "OriginConvention", conv, "Origine du référentiel")
        obj.OriginConvention = ORIGIN_CONVENTION
        obj.setEditorMode("OriginConvention", 1)
        add("App::PropertyString", "AxisConvention", conv, "Orientation des axes")
        obj.AxisConvention = AXIS_CONVENTION
        obj.setEditorMode("AxisConvention", 1)

    def execute(self, obj):
        # Pas de géométrie : les objets de référence dépendants (PropertyLink)
        # sont recomputés par le DAG FreeCAD quand une propriété change.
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


def get_vehicle_context(doc):
    """Retourne l'unique VehicleContext du document, ou None."""
    if doc is None:
        return None
    for obj in doc.Objects:
        if getattr(obj, "AutomotiveType", "") == VehicleContextProxy.AUTOMOTIVE_TYPE:
            return obj
    return None


def apply_context_values(obj, values: dict) -> list:
    """Applique des valeurs (clés API de DEFAULTS) — retourne les propriétés
    modifiées. Builder pur : à appeler SOUS transaction."""
    changed = []
    for prop, key in PROPERTY_MAP.items():
        if key not in values or values[key] is None:
            continue
        value = str(values[key]) if prop in _STRING_PROPS else float(values[key])
        setattr(obj, prop, value)
        changed.append(prop)
    return changed


def make_vehicle_context(doc, values: dict = None):
    """Crée le VehicleContext (builder pur, SOUS transaction). Le document ne
    doit pas déjà en contenir un — vérification à la charge de l'appelant."""
    obj = doc.addObject("App::FeaturePython", "VehicleContext")
    VehicleContextProxy(obj)
    obj.Label = "Paramètres véhicule"
    merged = dict(DEFAULTS)
    merged.update(values or {})
    apply_context_values(obj, merged)
    return obj


def context_snapshot(obj) -> dict:
    """Valeurs du contexte sous forme JSON-safe (clés API)."""
    out = {}
    for prop, key in PROPERTY_MAP.items():
        value = getattr(obj, prop, None)
        out[key] = value if prop in _STRING_PROPS else float(getattr(value, "Value", value or 0.0))
    out["origin_convention"] = obj.OriginConvention
    out["axis_convention"] = obj.AxisConvention
    return out
