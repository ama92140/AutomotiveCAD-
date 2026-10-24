# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Analyse zébra (rayures) et plaquage d'environnement

Les faces choisies sont dessinées avec le reflet d'une famille de bandes (ou d'une image d'environnement choisie par l'utilisateur)
dans la carte d'environnement sphérique calculée par la carte graphique : les bandes suivent donc la caméra. Un raccord G0 se voit
à une cassure des bandes, un raccord G1 à un changement brusque de leur direction, un raccord G2 à un changement brusque de leur
espacement. Le résultat est la copie des faces analysées ; l'affichage est fait par ColorMapView.
"""

import os

import numpy as np

import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from AnalysisOps import _color_proxy, add_color_map_properties
from WireframeFeatures import _journal, _prop
from HybridOps import _shapes

MODES = ["Rayures", "Environnement"]


def _read(obj):
    faces = []
    for shape in _shapes(obj, "Elements"):
        faces.extend(shape.Faces)
    if not faces:
        raise AsInputError("AS_INPUT_MISSING", "Zébra : choisissez au moins une face.", location="Analysis", data={"field": "Elements"})
    width, share = float(obj.StripeWidth), float(obj.DarkShare)
    if not 0.2 <= width <= 90.0 or not 5.0 <= share <= 95.0:
        raise AsInputError("AS_INPUT_INVALID", "Zébra : période des bandes de 0,2° à 90° et part sombre de 5 % à 95 % attendues.",
                           location="Analysis", data={"field": "StripeWidth"})
    mode, path = str(obj.Mode), str(obj.ImageFile)
    if mode == "Environnement" and path and not os.path.isfile(path):
        raise AsInputError("AS_INPUT_INVALID", "Environnement : fichier image introuvable (%s)." % path, location="Analysis",
                           data={"field": "ImageFile"})
    return {"faces": faces, "mode": mode, "image": path, "precision": str(obj.Precision)}


def _compute(spec, topdata):
    from ColorMapView import deflection_for, refinement_for, sample_faces
    faces = spec["faces"]
    deflection = deflection_for(faces, spec["precision"])
    sample = sample_faces(faces, deflection, False, refinement_for(faces, spec["precision"]))
    if sample is None:
        raise AsInputError("AS_INPUT_INVALID", "Zébra : aucune face n'a pu être maillée pour l'affichage.", location="Analysis")
    nodes = int(len(sample["points"]))
    topdata.diagnostics.info("AS_ZEBRA_REPORT", location="Analysis", data={"faces": len(faces), "vertices": nodes, "deflection": deflection,
                                                                          "mode": spec["mode"]},
                             message_fr="%s : %d face(s), %d sommet(s) de maillage d'affichage (déflexion %.3g mm)."
                                        % ("Zébra" if spec["mode"] == "Rayures" else "Environnement", len(faces), nodes, deflection))
    result = Part.Compound(list(faces))
    _journal(topdata, result, "face")
    return result


ZebraProxy = _color_proxy("AdvancedZebra", "Zebra", ("Compound",), _read, _compute, "zebra")


def make_zebra_object(doc, name="AdvancedZebra"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Faces à analyser")
    _prop(obj, "App::PropertyEnumeration", "Mode", "Type d'analyse")
    obj.Mode = MODES
    obj.Mode = "Rayures"
    _prop(obj, "App::PropertyFloat", "Angle", "Direction des bandes à l'écran (degrés, 0 = verticales)")
    _prop(obj, "App::PropertyFloat", "StripeWidth", "Période d'une bande noire et d'une bande blanche (degrés)")
    _prop(obj, "App::PropertyFloat", "DarkShare", "Part sombre d'une période (%)")
    _prop(obj, "App::PropertyFile", "ImageFile", "Image d'environnement (photo d'une sphère réfléchissante)")
    obj.Angle, obj.StripeWidth, obj.DarkShare = 0.0, 8.0, 50.0
    add_color_map_properties(obj)
    ensure_result_properties(obj)
    ZebraProxy(obj)
    obj.Document.recompute()
    return obj
