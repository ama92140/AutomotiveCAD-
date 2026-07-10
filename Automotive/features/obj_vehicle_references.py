# -*- coding: utf-8 -*-
"""Objets de référence d'architecture véhicule MVP (étape 6).

Géométrie volontairement simple (lignes, plans, cylindres, vertex) : le but
est STRUCTUREL. Chaque objet pointe le VehicleContext par App::PropertyLink
et se REPOSITIONNE au recompute quand les paramètres changent (empattement,
voies, rayon de roue…). Convention : voir obj_vehicle_context (ISO 4130,
X+ avant, X=0 essieu arrière, Y=0 symétrie, Z=0 sol).

- VehicleReferenceProxy : axes X/Y/Z, plans (Y0, sol, essieux), roues FL/FR/RL/RR ;
- PackagePointProxy : points de package éditables (point H, point talon MVP).

Builders purs (sans transaction, sans GUI). ViewProviders : aucun proxy
Python (affichage FreeCAD par défaut) → aucun risque headless.
"""

from __future__ import annotations

import FreeCAD
import Part

from features.obj_vehicle_context import get_vehicle_context  # noqa: F401

GROUP_NAME = "VehicleArchitecture"

#: RefType → nom d'objet par défaut
REFERENCE_TYPES = {
    "AxisX": "VehicleAxisX",
    "AxisY": "VehicleAxisY",
    "AxisZ": "VehicleAxisZ",
    "PlaneY0": "PlaneY0",
    "PlaneGround": "PlaneGround",
    "PlaneFrontAxle": "PlaneFrontAxle",
    "PlaneRearAxle": "PlaneRearAxle",
}

#: (Axle, Side) → nom — position calculée depuis le contexte au recompute.
WHEEL_TYPES = {
    ("Front", "Left"): "WheelFL",
    ("Front", "Right"): "WheelFR",
    ("Rear", "Left"): "WheelRL",
    ("Rear", "Right"): "WheelRR",
}

_V = FreeCAD.Vector


def _ctx_values(context):
    return {
        "wb": context.Wheelbase.Value,
        "tf": context.TrackFront.Value,
        "tr": context.TrackRear.Value,
        "fo": context.FrontOverhang.Value,
        "ro": context.RearOverhang.Value,
        "wr": context.WheelRadius.Value,
        "ww": context.WheelWidth.Value,
    }


def _reference_shape(ref_type, c):
    """Shape d'un objet de référence depuis les valeurs contexte (dict _ctx_values)."""
    length = c["wb"] + c["fo"] + c["ro"]
    half_track = max(c["tf"], c["tr"]) / 2.0
    width = 2.0 * half_track + 400.0
    height = 1600.0

    if ref_type == "AxisX":
        return Part.makeLine(_V(-c["ro"], 0, 0), _V(c["wb"] + c["fo"], 0, 0))
    if ref_type == "AxisY":
        return Part.makeLine(_V(0, -half_track - 200.0, 0), _V(0, half_track + 200.0, 0))
    if ref_type == "AxisZ":
        return Part.makeLine(_V(0, 0, 0), _V(0, 0, height))
    if ref_type == "PlaneY0":
        return Part.makePlane(length, height, _V(-c["ro"], 0, 0), _V(0, 1, 0))
    if ref_type == "PlaneGround":
        return Part.makePlane(length, width, _V(-c["ro"], -width / 2.0, 0), _V(0, 0, 1))
    if ref_type == "PlaneFrontAxle":
        return Part.makePlane(width, height, _V(c["wb"], -width / 2.0, 0), _V(1, 0, 0))
    if ref_type == "PlaneRearAxle":
        return Part.makePlane(width, height, _V(0, -width / 2.0, 0), _V(1, 0, 0))
    raise ValueError("RefType inconnu : %s" % ref_type)


def _wheel_shape(axle, side, c):
    """Cylindre de roue centré sur son moyeu, axe transversal (Y)."""
    x = c["wb"] if axle == "Front" else 0.0
    track = c["tf"] if axle == "Front" else c["tr"]
    y_center = (track / 2.0) if side == "Left" else (-track / 2.0)
    start = _V(x, y_center - c["ww"] / 2.0, c["wr"])
    return Part.makeCylinder(c["wr"], c["ww"], start, _V(0, 1, 0))


class VehicleReferenceProxy:
    """Axes, plans et roues de référence — recompute depuis le contexte."""

    AUTOMOTIVE_TYPE = "VehicleReference"

    def __init__(self, obj, ref_type="AxisX", axle="Front", side="Left"):
        obj.Proxy = self
        self._setup_properties(obj)
        obj.RefType = ref_type
        obj.Axle = axle
        obj.Side = side

    def _setup_properties(self, obj):
        def add(ptype, name, group, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(ptype, name, group, doc)

        add("App::PropertyString", "AutomotiveType", "Automotive", "Type interne")
        obj.AutomotiveType = self.AUTOMOTIVE_TYPE
        obj.setEditorMode("AutomotiveType", 1)
        add("App::PropertyLink", "Context", "Reference", "VehicleContext source")
        add("App::PropertyString", "RefType", "Reference",
            "Type : %s ou Wheel" % "/".join(sorted(REFERENCE_TYPES)))
        add("App::PropertyString", "Axle", "Reference", "Essieu (roues) : Front/Rear")
        add("App::PropertyString", "Side", "Reference", "Côté (roues) : Left/Right")

    def execute(self, obj):
        context = obj.Context
        if context is None:
            FreeCAD.Console.PrintWarning(
                "[Automotive] %s : pas de VehicleContext lié — shape vide.\n" % obj.Name
            )
            obj.Shape = Part.Shape()
            return
        c = _ctx_values(context)
        if obj.RefType == "Wheel":
            obj.Shape = _wheel_shape(obj.Axle, obj.Side, c)
        else:
            obj.Shape = _reference_shape(obj.RefType, c)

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


class PackagePointProxy:
    """Point de package éditable (point H, point talon…). La position est
    portée par les propriétés X/Y/Z (modifiables) ; le contexte n'est lié
    que pour la traçabilité (les défauts en sont dérivés à la création)."""

    AUTOMOTIVE_TYPE = "PackagePoint"

    def __init__(self, obj, kind="HPoint"):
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
        add("App::PropertyLink", "Context", "Reference", "VehicleContext source")
        add("App::PropertyString", "PointKind", "Package", "HPoint / HeelPoint")
        add("App::PropertyDistance", "X", "Package", "X (mm, convention ISO 4130)")
        add("App::PropertyDistance", "Y", "Package", "Y (mm)")
        add("App::PropertyDistance", "Z", "Package", "Z (mm)")

    def execute(self, obj):
        obj.Shape = Part.Vertex(_V(obj.X.Value, obj.Y.Value, obj.Z.Value))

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
# Défauts MVP des points de package (heuristiques documentées, éditables)
# ---------------------------------------------------------------------------

def default_hpoint(context) -> dict:
    """Point H conducteur MVP : ~48 % de l'empattement devant l'essieu
    arrière, côté gauche (conducteur), hauteur d'assise berline."""
    wb = context.Wheelbase.Value
    return {"x": round(0.48 * wb, 1), "y": 370.0, "z": 550.0}


def default_heel_point(context) -> dict:
    """Point talon conducteur MVP : devant le point H (X+ = avant),
    au plancher."""
    wb = context.Wheelbase.Value
    return {"x": round(0.48 * wb + 350.0, 1), "y": 300.0, "z": 130.0}


# ---------------------------------------------------------------------------
# Builders purs (SOUS transaction, appelés par les commandes API)
# ---------------------------------------------------------------------------

def get_architecture_group(doc):
    group = doc.getObject(GROUP_NAME)
    if group is None:
        group = doc.addObject("App::DocumentObjectGroup", GROUP_NAME)
        group.Label = "Architecture véhicule"
    return group


def make_vehicle_reference(doc, context, ref_type, axle="Front", side="Left"):
    name = WHEEL_TYPES[(axle, side)] if ref_type == "Wheel" else REFERENCE_TYPES[ref_type]
    obj = doc.addObject("Part::FeaturePython", name)
    VehicleReferenceProxy(obj, ref_type=ref_type, axle=axle, side=side)
    obj.Context = context
    obj.Label = name
    get_architecture_group(doc).addObject(obj)
    return obj


def make_package_point(doc, context, kind, x, y, z):
    name = "Driver%s" % kind
    obj = doc.addObject("Part::FeaturePython", name)
    PackagePointProxy(obj, kind=kind)
    obj.Context = context
    obj.X = float(x)
    obj.Y = float(y)
    obj.Z = float(z)
    obj.Label = name
    get_architecture_group(doc).addObject(obj)
    return obj


def find_references(doc, ref_types=None):
    """Objets VehicleReference/PackagePoint existants, par AutomotiveType."""
    out = []
    for obj in doc.Objects if doc else []:
        kind = getattr(obj, "AutomotiveType", "")
        if kind in ("VehicleReference", "PackagePoint"):
            if ref_types is None or getattr(obj, "RefType", getattr(obj, "PointKind", "")) in ref_types:
                out.append(obj)
    return out
