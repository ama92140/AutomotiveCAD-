# -*- coding: utf-8 -*-
"""
obj_wheel.py — Objet roue paramétrique.

Lot 2 : makeWheelSet() lit maintenant les dimensions AV/AR stockées sur le
véhicule et positionne les centres de roues à la bonne hauteur.
"""

import math

import FreeCAD
import Part


class AutomotiveWheel:
    AUTOMOTIVE_TYPE = "Wheel"
    INCH_TO_MM = 25.4

    def __init__(self, obj):
        obj.Proxy = self
        self._setupProperties(obj)

    def _setupProperties(self, obj):
        _add = obj.addProperty

        _add("App::PropertyString", "AutomotiveType", "Automotive", "")
        _add("App::PropertyEnumeration", "Position", "Mounting",
             "Position sur le véhicule")

        _add("App::PropertyInteger", "TireWidth", "Tire",
             "Largeur section pneumatique (mm)")
        _add("App::PropertyInteger", "AspectRatio", "Tire",
             "Rapport d'aspect (%)")
        _add("App::PropertyFloat", "RimDiameter", "Tire",
             "Diamètre jante (pouces)")

        _add("App::PropertyFloat", "RimWidth", "Rim",
             "Largeur jante (pouces)")
        _add("App::PropertyFloat", "Offset", "Rim",
             "Déport (ET) en mm")
        _add("App::PropertyFloat", "Camber", "Rim",
             "Carrossage (degrés, + = positif)")
        _add("App::PropertyFloat", "Toe", "Rim",
             "Pincement (mm, + = pincé)")

        _add("App::PropertyFloat", "LoadedRadius", "Computed",
             "Rayon sous charge (mm)")
        _add("App::PropertyFloat", "StaticRadius", "Computed",
             "Rayon statique (mm)")
        _add("App::PropertyFloat", "RollingCircumference", "Computed",
             "Circonférence de roulement (mm)")

        obj.AutomotiveType = self.AUTOMOTIVE_TYPE
        obj.Position = ["FL", "FR", "RL", "RR"]
        obj.TireWidth = 225
        obj.AspectRatio = 45
        obj.RimDiameter = 17.0
        obj.RimWidth = 7.5
        obj.Offset = 35.0
        obj.Camber = -0.5
        obj.Toe = 0.0

    def execute(self, obj):
        self._computeDimensions(obj)
        self._buildGeometry(obj)

    def _computeDimensions(self, obj):
        w = obj.TireWidth
        ar = obj.AspectRatio
        rim = obj.RimDiameter

        sidewall = w * ar / 100.0
        rim_mm = rim * self.INCH_TO_MM
        static_radius = rim_mm / 2 + sidewall
        loaded_radius = static_radius - sidewall * 0.12

        obj.StaticRadius = round(static_radius, 1)
        obj.LoadedRadius = round(loaded_radius, 1)
        obj.RollingCircumference = round(2 * math.pi * loaded_radius, 1)

    def _buildGeometry(self, obj):
        try:
            w = float(obj.TireWidth)
            rim_mm = obj.RimDiameter * self.INCH_TO_MM
            rim_w_mm = obj.RimWidth * self.INCH_TO_MM
            sr = obj.StaticRadius

            rim_cyl = Part.makeCylinder(
                rim_mm / 2,
                rim_w_mm,
                FreeCAD.Vector(0, -rim_w_mm / 2, 0),
                FreeCAD.Vector(0, 1, 0)
            )

            tire_outer = Part.makeCylinder(
                sr,
                w,
                FreeCAD.Vector(0, -w / 2, 0),
                FreeCAD.Vector(0, 1, 0)
            )
            tire_inner = Part.makeCylinder(
                rim_mm / 2 + 1,
                w + 2,
                FreeCAD.Vector(0, -(w + 2) / 2, 0),
                FreeCAD.Vector(0, 1, 0)
            )
            tire_shell = tire_outer.cut(tire_inner)
            obj.Shape = Part.makeCompound([rim_cyl, tire_shell])

        except Exception as exc:
            FreeCAD.Console.PrintWarning(
                f"[AutomotiveWheel] _buildGeometry: {exc}\n"
            )

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass


# ViewProvider déplacé dans viewproviders/vp_wheel.py (CLAUDE.md)
from viewproviders.vp_wheel import ViewProviderWheel  # noqa: F401



def makeWheel(position="FL", name=None):
    doc = FreeCAD.ActiveDocument
    if not doc:
        return None

    if name is None:
        name = f"Wheel_{position}"

    doc.openTransaction(f"Créer roue {position}")
    try:
        obj = doc.addObject("Part::FeaturePython", name)
        AutomotiveWheel(obj)
        obj.Position = position

        if FreeCAD.GuiUp:
            ViewProviderWheel(obj.ViewObject)

        doc.commitTransaction()
        doc.recompute()
        return obj

    except Exception as exc:
        doc.abortTransaction()
        FreeCAD.Console.PrintError(f"[Automotive] makeWheel: {exc}\n")
        return None



def _loaded_radius_mm(tire_width, aspect_ratio, rim_diameter):
    sidewall = float(tire_width) * float(aspect_ratio) / 100.0
    static_radius = float(rim_diameter) * 25.4 / 2.0 + sidewall
    return static_radius - sidewall * 0.12



def _apply_wheel_spec(obj, tire_width, aspect_ratio, rim_diameter):
    obj.TireWidth = int(tire_width)
    obj.AspectRatio = int(aspect_ratio)
    obj.RimDiameter = float(rim_diameter)



def _wheel_definitions(vehicle=None):
    wb = float(vehicle.Wheelbase) if vehicle else 2700.0
    tf = float(vehicle.TrackFront) / 2.0 if vehicle else 770.0
    tr = float(vehicle.TrackRear) / 2.0 if vehicle else 760.0

    if vehicle:
        front_spec = (
            getattr(vehicle, "FrontTireWidth", 225),
            getattr(vehicle, "FrontAspectRatio", 45),
            getattr(vehicle, "FrontRimDiameter", 17.0),
        )
        rear_spec = (
            getattr(vehicle, "RearTireWidth", 225),
            getattr(vehicle, "RearAspectRatio", 45),
            getattr(vehicle, "RearRimDiameter", 17.0),
        )
    else:
        front_spec = (225, 45, 17.0)
        rear_spec = (225, 45, 17.0)

    z_front = _loaded_radius_mm(*front_spec)
    z_rear = _loaded_radius_mm(*rear_spec)

    return {
        "FL": (FreeCAD.Vector(wb, tf, z_front), front_spec),
        "FR": (FreeCAD.Vector(wb, -tf, z_front), front_spec),
        "RL": (FreeCAD.Vector(0, tr, z_rear), rear_spec),
        "RR": (FreeCAD.Vector(0, -tr, z_rear), rear_spec),
    }



def makeWheelSet(vehicle=None):
    """Crée les 4 roues d'un véhicule et les positionne selon son architecture."""
    doc = FreeCAD.ActiveDocument
    if not doc:
        return []

    definitions = _wheel_definitions(vehicle)

    wheels = []
    for pos, (loc, spec) in definitions.items():
        wheel = makeWheel(position=pos)
        if not wheel:
            continue
        _apply_wheel_spec(wheel, *spec)
        wheel.Placement = FreeCAD.Placement(loc, FreeCAD.Rotation())
        wheels.append(wheel)

    doc.recompute()
    return wheels



def syncWheelSet(vehicle=None):
    """Met à jour les roues existantes d'un véhicule après modification des paramètres."""
    doc = FreeCAD.ActiveDocument
    if not doc:
        return []

    definitions = _wheel_definitions(vehicle)
    wheel_by_pos = {}
    for obj in getattr(doc, 'Objects', []):
        if getattr(obj, 'AutomotiveType', '') != 'Wheel':
            continue
        pos = getattr(obj, 'Position', None)
        if isinstance(pos, (list, tuple)):
            continue
        if pos:
            wheel_by_pos[str(pos)] = obj

    updated = []
    for pos, (loc, spec) in definitions.items():
        wheel = wheel_by_pos.get(pos)
        if wheel is None:
            wheel = makeWheel(position=pos)
            if wheel is None:
                continue
        _apply_wheel_spec(wheel, *spec)
        wheel.Placement = FreeCAD.Placement(loc, FreeCAD.Rotation())
        updated.append(wheel)

    doc.recompute()
    return updated
