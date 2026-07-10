# -*- coding: utf-8 -*-
"""
Objet FeaturePython optionnel pour les futures sections paramétriques.

Le MVP actuel crée des Part::Feature simples via section_extractor.make_section_feature().
Ce fichier prépare la migration vers des sections régénérables par propriétés.
"""
from __future__ import annotations

import traceback

import FreeCAD as App

from core.geometry.section_extractor import SectionPlaneSpec, extract_section_from_object


class AutomotiveSection:
    AUTOMOTIVE_TYPE = "Section"

    def __init__(self, obj):
        obj.Proxy = self
        self._setup(obj)

    def _setup(self, obj):
        if "AutomotiveType" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "AutomotiveType", "Automotive", "Type Automotive")
        obj.AutomotiveType = self.AUTOMOTIVE_TYPE

        if "SourceObject" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLink", "SourceObject", "Section", "Objet source à couper")
        if "Axis" not in obj.PropertiesList:
            obj.addProperty("App::PropertyEnumeration", "Axis", "Section", "Axe normal du plan")
            obj.Axis = ["X", "Y", "Z"]
            obj.Axis = "X"
        if "Position" not in obj.PropertiesList:
            obj.addProperty("App::PropertyFloat", "Position", "Section", "Position du plan en mm")
            obj.Position = 0.0
        if "PlaneSize" not in obj.PropertiesList:
            obj.addProperty("App::PropertyFloat", "PlaneSize", "Section", "Taille du plan de coupe")
            obj.PlaneSize = 10000.0

    def execute(self, obj):
        try:
            if obj.SourceObject is None:
                return
            spec = SectionPlaneSpec(axis=obj.Axis, position=obj.Position, size=obj.PlaneSize)
            section, _plane = extract_section_from_object(obj.SourceObject, spec)
            obj.Shape = section
        except Exception:
            App.Console.PrintError("[AutomotiveSection] execute failed:\n" + traceback.format_exc() + "\n")

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def make_section(name="AutomotiveSection", source=None, axis="X", position=0.0, plane_size=10000.0):
    doc = App.ActiveDocument or App.newDocument("Automotive")
    obj = doc.addObject("Part::FeaturePython", name)
    AutomotiveSection(obj)
    obj.SourceObject = source
    obj.Axis = axis
    obj.Position = float(position)
    obj.PlaneSize = float(plane_size)
    doc.recompute()
    return obj
