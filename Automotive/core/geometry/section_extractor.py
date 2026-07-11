# -*- coding: utf-8 -*-
"""
Extraction de sections CAO pour Automotive.

Objectif : créer une coupe OpenCascade/FreeCAD robuste à partir d'un objet
porteur d'une Shape et d'un plan défini par axe + position.

Repère automobile recommandé :
    X = longueur véhicule
    Y = largeur véhicule
    Z = hauteur véhicule
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

import FreeCAD as App
import Part


@dataclass
class SectionPlaneSpec:
    """Définition simple d'un plan de coupe."""

    axis: str = "X"
    position: float = 0.0
    size: float = 10000.0

    def normalized_axis(self) -> str:
        axis = str(self.axis or "X").upper().strip()
        if axis not in ("X", "Y", "Z"):
            raise ValueError("axis doit être 'X', 'Y' ou 'Z'.")
        return axis


def _vec(x: float, y: float, z: float) -> App.Vector:
    return App.Vector(float(x), float(y), float(z))


def normal_from_axis(axis: str) -> App.Vector:
    """Retourne la normale du plan de coupe selon l'axe demandé."""
    axis = str(axis or "X").upper().strip()
    if axis == "X":
        return _vec(1, 0, 0)
    if axis == "Y":
        return _vec(0, 1, 0)
    if axis == "Z":
        return _vec(0, 0, 1)
    raise ValueError("axis doit être 'X', 'Y' ou 'Z'.")


def origin_from_axis_position(axis: str, position: float) -> App.Vector:
    """Origine du plan : X=position, Y=position ou Z=position."""
    axis = str(axis or "X").upper().strip()
    p = float(position)
    if axis == "X":
        return _vec(p, 0, 0)
    if axis == "Y":
        return _vec(0, p, 0)
    if axis == "Z":
        return _vec(0, 0, p)
    raise ValueError("axis doit être 'X', 'Y' ou 'Z'.")


def plane_axes_from_normal(normal: App.Vector) -> Tuple[App.Vector, App.Vector]:
    """
    Construit deux axes unitaires du plan à partir d'une normale.
    Évite les plans demi-infinis mal positionnés de Part.makePlane().
    """
    n = App.Vector(normal)
    if n.Length <= 1e-12:
        raise ValueError("La normale du plan est nulle.")
    n.normalize()

    ref = _vec(0, 0, 1)
    if abs(n.dot(ref)) > 0.95:
        ref = _vec(0, 1, 0)

    u = ref.cross(n)
    if u.Length <= 1e-12:
        ref = _vec(1, 0, 0)
        u = ref.cross(n)
    u.normalize()

    v = n.cross(u)
    if v.Length <= 1e-12:
        raise ValueError("Impossible de construire les axes du plan.")
    v.normalize()
    return u, v


def make_centered_plane_face(origin: App.Vector, normal: App.Vector, size: float = 10000.0) -> Part.Shape:
    """
    Crée une face plane carrée centrée sur origin.

    FreeCAD Part.makePlane(length, width, base, dir) crée souvent une face dont
    base est un coin. Pour une section véhicule, on veut une coupe centrée.
    """
    s = max(float(size), 1.0) * 0.5
    u, v = plane_axes_from_normal(normal)

    p1 = origin - u * s - v * s
    p2 = origin + u * s - v * s
    p3 = origin + u * s + v * s
    p4 = origin - u * s + v * s
    wire = Part.makePolygon([p1, p2, p3, p4, p1])
    return Part.Face(wire)


def shape_from_object(obj) -> Part.Shape:
    """Récupère la Shape d'un objet FreeCAD ou lève une erreur explicite."""
    if obj is None:
        raise ValueError("Objet source manquant.")
    shape = getattr(obj, "Shape", None)
    if shape is None:
        raise ValueError(f"L'objet {getattr(obj, 'Name', obj)} n'a pas de Shape.")
    if getattr(shape, "isNull", lambda: False)():
        raise ValueError(f"La Shape de {getattr(obj, 'Name', obj)} est nulle.")
    return shape


def extract_section_shape(shape: Part.Shape, spec: SectionPlaneSpec) -> Tuple[Part.Shape, Part.Shape]:
    """
    Coupe une Shape par un plan.

    Retourne : (section_shape, plane_face)
    """
    axis = spec.normalized_axis()
    origin = origin_from_axis_position(axis, spec.position)
    normal = normal_from_axis(axis)
    plane_face = make_centered_plane_face(origin, normal, spec.size)

    # La méthode Shape.section(...) appelle le noyau OpenCascade.
    section = shape.section(plane_face)
    return section, plane_face


def extract_section_from_object(obj, spec: SectionPlaneSpec) -> Tuple[Part.Shape, Part.Shape]:
    """Version pratique à partir d'un objet document FreeCAD."""
    return extract_section_shape(shape_from_object(obj), spec)


def make_section_feature(
    name: str,
    source_obj,
    spec: SectionPlaneSpec,
    color: Optional[Tuple[float, float, float]] = None,
    line_width: float = 3.0,
    doc=None,
):
    """Crée un Part::Feature contenant la section extraite.

    Builder pur si ``doc`` est fourni (CommandAPI). Le repli sur le document
    actif est conservé pour le panneau GUI historique.
    """
    doc = doc or App.ActiveDocument or App.newDocument("Automotive")
    section, _plane = extract_section_from_object(source_obj, spec)
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = section
    if not section_has_geometry(section):
        doc.removeObject(obj.Name)
        raise ValueError(
            "Le plan %s=%s mm ne coupe pas l'objet %s"
            % (spec.normalized_axis(), spec.position, getattr(source_obj, "Name", "source"))
        )

    # Métadonnées simples, lisibles par les agents/rapports.
    try:
        obj.addProperty("App::PropertyString", "AutomotiveType", "Automotive", "Type Automotive")
        obj.AutomotiveType = "Section"
        obj.addProperty("App::PropertyString", "SectionAxis", "Section", "Axe de coupe")
        obj.SectionAxis = spec.normalized_axis()
        obj.addProperty("App::PropertyFloat", "SectionPosition", "Section", "Position de coupe")
        obj.SectionPosition = float(spec.position)
        obj.addProperty("App::PropertyLink", "SourceObject", "Section", "Objet source")
        obj.SourceObject = source_obj
    except Exception:
        # Certains objets/versions FreeCAD peuvent refuser l'ajout d'une prop après coup.
        pass

    if App.GuiUp:
        try:
            if color is not None:
                obj.ViewObject.LineColor = color
                obj.ViewObject.PointColor = color
            obj.ViewObject.LineWidth = float(line_width)
            obj.ViewObject.PointSize = 5.0
        except Exception:
            pass

    return obj


def collect_edges(shape: Part.Shape) -> List[Part.Edge]:
    """Retourne les arêtes d'une section, même si la Shape est composée."""
    try:
        return list(shape.Edges)
    except Exception:
        return []


def section_has_geometry(shape: Part.Shape) -> bool:
    """Vrai si la section contient au moins une arête ou un vertex."""
    try:
        return len(shape.Edges) > 0 or len(shape.Vertexes) > 0
    except Exception:
        return False
