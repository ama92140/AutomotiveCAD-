# -*- coding: utf-8 -*-
"""ViewProvider Python pour l'objet Vehicle.

Responsabilités :
- icône dans l'arbre FreeCAD,
- couleurs / transparence par défaut,
- ``claimChildren()`` : expose Wheels et AxisSystem en sous-arbre,
- modes d'affichage.

Séparé de ``features/obj_vehicle.py`` conformément à CLAUDE.md
(features/ = données, viewproviders/ = affichage).
"""

from __future__ import annotations


class ViewProviderAutomotiveVehicle:
    """ViewProvider Python pour le véhicule Automotive."""

    def __init__(self, vobj):
        vobj.Proxy = self
        self._setup_view_properties(vobj)

    # --- Propriétés visuelles par défaut ------------------------------------

    def _setup_view_properties(self, vobj):
        vobj.ShapeColor = (0.3, 0.6, 1.0)
        vobj.Transparency = 80
        vobj.LineWidth = 2.0
        vobj.LineColor = (0.1, 0.3, 0.8)

    # --- Icône --------------------------------------------------------------

    def getIcon(self):
        import Automotive
        return Automotive.getIcon("vehicle.svg")

    # --- Attach -------------------------------------------------------------

    def attach(self, vobj):
        self.Object = vobj.Object

    # --- Enfants dans l'arbre -----------------------------------------------

    def claimChildren(self):
        """Expose Wheels et AxisSystem comme enfants du véhicule."""
        obj = getattr(self, "Object", None)
        if obj is None:
            return []
        children = []
        doc = obj.Document
        for child in doc.Objects:
            # AxisSystem lié par propriété Vehicle
            if (hasattr(child, "AutomotiveType")
                    and getattr(child, "AutomotiveType", "") in ("AxisSystem", "Wheel")):
                # Vérifie le lien parent
                if hasattr(child, "Vehicle") and child.Vehicle == obj:
                    children.append(child)
                # Roues sans lien explicite : cherche par InList
                elif obj in child.InList or child in obj.OutList:
                    children.append(child)
        return children

    # --- Modes d'affichage --------------------------------------------------

    def getDisplayModes(self, vobj):
        return ["Wireframe", "Shaded", "Flat Lines"]

    def getDefaultDisplayMode(self):
        return "Wireframe"

    # --- Sérialisation ------------------------------------------------------

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass
