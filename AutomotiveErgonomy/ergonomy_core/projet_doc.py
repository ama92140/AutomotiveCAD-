# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — paramètres du projet PDC dans le document FreeCAD (objet « ProjetPDC », voir ``projet``)

Les paramètres sont des propriétés de l'objet : modifiables dans l'arbre, enregistrées dans le fichier, lisibles par les commandes (pédalier, volant). Tant que « Instancie »
est faux, les valeurs sont celles, génériques, des modèles CATIA.
"""

import FreeCAD as App

from ergonomy_core import projet as PR

NAME = "ProjetPDC"
GROUP = "Projet"


def find(doc):
    obj = doc.getObject(NAME)
    return obj if obj is not None and hasattr(obj, "Instancie") else None


def _create(doc):
    obj = doc.addObject("App::FeaturePython", NAME)
    obj.Label = "Projet PDC"
    g = PR.defaults()

    def add(kind, name, doc_text, value):
        obj.addProperty(kind, name, GROUP, doc_text)
        setattr(obj, name, value)
    add("App::PropertyBool", "Instancie", "Vrai quand le projet a renseigné ses valeurs (sinon ce sont les valeurs génériques des modèles CATIA)", False)
    add("App::PropertyVector", "Hx", "Point Hx du H50 dans le repère du véhicule (X vers l'arrière)", App.Vector(0, 0, 0))
    add("App::PropertyBool", "HxDonne", "Vrai si le point Hx est renseigné", False)
    add("App::PropertyFloat", "AngleGlissiere", "Inclinaison de la glissière du siège (degrés ; le siège descend en reculant)", g["slide_angle"])
    add("App::PropertyFloat", "Cran", "Crantage de la glissière (mm)", g["slide_step"])
    add("App::PropertyFloat", "CourseAvantF05", "Décalage du F05 vers l'avant depuis le Hx du H50, le long de la glissière (mm)", g["travel"]["F05"])
    add("App::PropertyFloat", "CourseAvantH05", "Décalage du H05 vers l'avant depuis le Hx du H50, le long de la glissière (mm)", g["travel"]["H05"])
    add("App::PropertyFloat", "CourseArriereH95", "Décalage du H95 vers l'arrière depuis le Hx du H50, le long de la glissière (mm)", g["travel"]["H95"])
    add("App::PropertyVector", "DeplacementHaut", "Déplacement haut du siège (dX, 0, dZ) en mm", App.Vector(g["riser_up"][0], 0, g["riser_up"][1]))
    add("App::PropertyVector", "DeplacementBas", "Déplacement bas du siège (dX, 0, dZ) en mm", App.Vector(g["riser_down"][0], 0, g["riser_down"][1]))
    add("App::PropertyVector", "ArcPedale", "Arc de la pédale du H50 : centre à (dX vers l'avant, 0, dZ) du Hx nominal ; le rayon est dans RayonArcPedale", App.Vector(g["pedal_arc"][0], 0, g["pedal_arc"][1]))
    add("App::PropertyFloat", "RayonArcPedale", "Rayon de l'arc de la pédale (mm)", g["pedal_arc"][2])
    add("App::PropertyFloat", "DistanceTalonPedale", "Distance talon - point pédale du H50 (mm)", g["heel_pedal_distance"])
    add("App::PropertyFloat", "AngleTibiaSemelle", "Angle tibia - semelle du H50 (degrés)", g["tibia_sole"])
    add("App::PropertyFloat", "HauteurAssise", "Hauteur d'assise du H50 (mm)", g["seat_height"])
    add("App::PropertyFloat", "AngleVolantBas", "Angle du volant, position basse (degrés)", g["wheel_angles"]["bas"])
    add("App::PropertyFloat", "AngleVolant", "Angle du volant, position nominale (degrés)", g["wheel_angles"]["nominal"])
    add("App::PropertyFloat", "AngleVolantHaut", "Angle du volant, position haute (degrés)", g["wheel_angles"]["haut"])
    return obj


def get(doc, create=False):
    """Paramètres du projet sous forme de dictionnaire (voir ``projet.GENERIC``) ; valeurs génériques si l'objet n'existe pas (créé si ``create``)."""
    obj = find(doc)
    if obj is None:
        if not create:
            return PR.defaults()
        obj = _create(doc)
    return {"hx": (obj.Hx.x, obj.Hx.y, obj.Hx.z) if obj.HxDonne else None, "slide_angle": obj.AngleGlissiere, "slide_step": obj.Cran,
            "travel": {"F05": obj.CourseAvantF05, "H05": obj.CourseAvantH05, "H95": obj.CourseArriereH95},
            "riser_up": (obj.DeplacementHaut.x, obj.DeplacementHaut.z), "riser_down": (obj.DeplacementBas.x, obj.DeplacementBas.z), "seat_height": obj.HauteurAssise,
            "pedal_arc": (obj.ArcPedale.x, obj.ArcPedale.z, obj.RayonArcPedale), "heel_pedal_distance": obj.DistanceTalonPedale, "tibia_sole": obj.AngleTibiaSemelle,
            "wheel_angles": {"bas": obj.AngleVolantBas, "nominal": obj.AngleVolant, "haut": obj.AngleVolantHaut}, "instantiated": bool(obj.Instancie)}


def update(doc, values):
    """Renseigne le projet (crée l'objet si besoin) avec les clés de ``projet.GENERIC`` données dans ``values`` et le marque instancié."""
    obj = find(doc) or _create(doc)
    if values.get("hx") is not None:
        obj.Hx = App.Vector(*values["hx"])
        obj.HxDonne = True
    mapping = {"slide_angle": "AngleGlissiere", "slide_step": "Cran", "seat_height": "HauteurAssise"}
    for key, prop in mapping.items():
        if key in values:
            setattr(obj, prop, float(values[key]))
    if "pedal_arc" in values:
        obj.ArcPedale = App.Vector(values["pedal_arc"][0], 0, values["pedal_arc"][1])
        obj.RayonArcPedale = float(values["pedal_arc"][2])
    for key, prop in (("heel_pedal_distance", "DistanceTalonPedale"), ("tibia_sole", "AngleTibiaSemelle")):
        if key in values:
            setattr(obj, prop, float(values[key]))
    for profile, prop in (("F05", "CourseAvantF05"), ("H05", "CourseAvantH05"), ("H95", "CourseArriereH95")):
        if profile in values.get("travel", {}):
            setattr(obj, prop, float(values["travel"][profile]))
    if "riser_up" in values:
        obj.DeplacementHaut = App.Vector(values["riser_up"][0], 0, values["riser_up"][1])
    if "riser_down" in values:
        obj.DeplacementBas = App.Vector(values["riser_down"][0], 0, values["riser_down"][1])
    for key, prop in (("bas", "AngleVolantBas"), ("nominal", "AngleVolant"), ("haut", "AngleVolantHaut")):
        if key in values.get("wheel_angles", {}):
            setattr(obj, prop, float(values["wheel_angles"][key]))
    obj.Instancie = True
    doc.recompute()
    return obj
