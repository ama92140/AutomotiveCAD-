# -*- coding: utf-8 -*-
"""
obj_axis_system.py — Système d'axes ISO 4130 (DRF véhicule).

Le Datum Reference Frame (DRF) est le fondement de tout modèle automobile.
Équivalent des "Levels" (niveaux) dans BIM : tout est accroché à lui.

Convention ISO 4130 :
  X+ → Avant du véhicule
  Y+ → Gauche conducteur
  Z+ → Haut

Origine de référence usuelle :
  X=0 : Essieu arrière (ou avant selon constructeur)
  Y=0 : Plan de symétrie longitudinal
  Z=0 : Sol sous charge nominale

Plans de référence générés :
  - Plan de symétrie longitudinal  (XZ, Y=0)
  - Plan sol                        (XY, Z=0)
  - Plan frontal essieu arrière     (YZ, X=0)
  - Plan essieu avant               (YZ, X=Wheelbase)
"""

import FreeCAD
import FreeCADGui
import Part
import math


class AutomotiveAxisSystem:
    """
    Proxy de l'objet système d'axes.
    Génère les plans et flèches d'axes dans la vue 3D.
    """

    AUTOMOTIVE_TYPE = "AxisSystem"

    # Taille par défaut des représentations visuelles (mm)
    AXIS_LENGTH    = 500.0
    PLANE_SIZE     = 800.0

    def __init__(self, obj):
        obj.Proxy = self
        self._setupProperties(obj)

    def _setupProperties(self, obj):
        _add = obj.addProperty

        # ── Identification ─────────────────────────────────────────────────
        _add("App::PropertyString", "AutomotiveType", "Automotive",
             "Type interne")
        _add("App::PropertyLink",   "Vehicle",        "Automotive",
             "Véhicule parent")

        # ── Convention ────────────────────────────────────────────────────
        _add("App::PropertyEnumeration", "XOrigin", "Convention",
             "Origine X (référence longitudinale)")
        _add("App::PropertyEnumeration", "ZOrigin", "Convention",
             "Origine Z (référence verticale)")

        # ── Plans de référence ────────────────────────────────────────────
        _add("App::PropertyBool", "ShowSymmetryPlane", "ReferencePlanes",
             "Afficher le plan de symétrie (XZ)")
        _add("App::PropertyBool", "ShowGroundPlane",   "ReferencePlanes",
             "Afficher le plan sol (XY)")
        _add("App::PropertyBool", "ShowFrontalPlane",  "ReferencePlanes",
             "Afficher le plan frontal essieu arrière (YZ)")
        _add("App::PropertyBool", "ShowFrontAxlePlane","ReferencePlanes",
             "Afficher le plan essieu avant")

        # ── Valeurs par défaut ────────────────────────────────────────────
        obj.AutomotiveType      = self.AUTOMOTIVE_TYPE
        obj.XOrigin             = ["Essieu_Arriere", "Essieu_Avant", "Pare-choc_Avant"]
        obj.ZOrigin             = ["Sol_Charge_Nominale", "Sol_Vide", "Centre_Roue"]
        obj.ShowSymmetryPlane   = True
        obj.ShowGroundPlane     = True
        obj.ShowFrontalPlane    = True
        obj.ShowFrontAxlePlane  = True

    def execute(self, obj):
        self._buildGeometry(obj)

    def onChanged(self, obj, prop):
        if prop.startswith("Show") or prop == "Vehicle":
            self._buildGeometry(obj)

    def _buildGeometry(self, obj):
        """
        Construit les flèches d'axes et les plans de référence semi-transparents.
        """
        try:
            shapes = []
            L = self.AXIS_LENGTH
            P = self.PLANE_SIZE / 2

            # ── Axes (flèches fil-de-fer) ─────────────────────────────────
            # X+ (rouge → Avant)
            ax_x = Part.makeLine(FreeCAD.Vector(0, 0, 0),
                                  FreeCAD.Vector(L, 0, 0))
            # Y+ (vert → Gauche)
            ax_y = Part.makeLine(FreeCAD.Vector(0, 0, 0),
                                  FreeCAD.Vector(0, L, 0))
            # Z+ (bleu → Haut)
            ax_z = Part.makeLine(FreeCAD.Vector(0, 0, 0),
                                  FreeCAD.Vector(0, 0, L))

            shapes.extend([ax_x, ax_y, ax_z])

            # ── Plans de référence (rectangles) ───────────────────────────
            if obj.ShowGroundPlane:
                # XY : plan sol
                plane_xy = Part.makePlane(
                    self.PLANE_SIZE, self.PLANE_SIZE,
                    FreeCAD.Vector(-P, -P, 0),
                    FreeCAD.Vector(0, 0, 1)
                )
                shapes.append(plane_xy)

            if obj.ShowSymmetryPlane:
                # XZ : plan de symétrie
                plane_xz = Part.makePlane(
                    self.PLANE_SIZE, self.PLANE_SIZE,
                    FreeCAD.Vector(-P, 0, 0),
                    FreeCAD.Vector(0, 1, 0)
                )
                shapes.append(plane_xz)

            # Récupère l'empattement depuis le véhicule parent si disponible
            wheelbase = 2700.0  # défaut
            if obj.Vehicle and hasattr(obj.Vehicle, "Wheelbase"):
                wheelbase = float(obj.Vehicle.Wheelbase)

            if obj.ShowFrontalPlane:
                # YZ : plan essieu arrière (X=0)
                plane_yz0 = Part.makePlane(
                    self.PLANE_SIZE, self.PLANE_SIZE,
                    FreeCAD.Vector(0, -P, 0),
                    FreeCAD.Vector(1, 0, 0)
                )
                shapes.append(plane_yz0)

            if obj.ShowFrontAxlePlane:
                # YZ : plan essieu avant (X=Wheelbase)
                plane_yz_wb = Part.makePlane(
                    self.PLANE_SIZE, self.PLANE_SIZE,
                    FreeCAD.Vector(wheelbase, -P, 0),
                    FreeCAD.Vector(1, 0, 0)
                )
                shapes.append(plane_yz_wb)

            obj.Shape = Part.makeCompound(shapes)

        except Exception as e:
            FreeCAD.Console.PrintWarning(
                f"[AutomotiveAxisSystem] _buildGeometry: {e}\n"
            )

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass


# ViewProvider déplacé dans viewproviders/vp_axis_system.py (CLAUDE.md)
from viewproviders.vp_axis_system import ViewProviderAxisSystem  # noqa: F401


# ─── API publique ─────────────────────────────────────────────────────────────

def makeAxisSystem(vehicle=None, name="AxisSystem_ISO4130"):
    """
    Crée le système d'axes ISO 4130 et l'associe au véhicule parent.

    Args:
        vehicle: objet AutomotiveVehicle parent (optionnel)
        name:    nom FreeCAD de l'objet

    Returns:
        FreeCAD object AxisSystem
    """
    doc = FreeCAD.ActiveDocument
    if not doc:
        return None

    doc.openTransaction("Créer système d'axes ISO 4130")
    try:
        obj = doc.addObject("Part::FeaturePython", name)
        AutomotiveAxisSystem(obj)

        if vehicle:
            obj.Vehicle = vehicle
            # Ajoute l'axe comme enfant dans l'arbre
            vehicle.addObject(obj) if hasattr(vehicle, "addObject") else None

        if FreeCAD.GuiUp:
            ViewProviderAxisSystem(obj.ViewObject)

        doc.commitTransaction()
        doc.recompute()
        FreeCAD.Console.PrintLog(
            f"[Automotive] Système d'axes '{name}' créé (ISO 4130)\n"
        )
        return obj

    except Exception as e:
        doc.abortTransaction()
        FreeCAD.Console.PrintError(f"[Automotive] makeAxisSystem: {e}\n")
        return None
