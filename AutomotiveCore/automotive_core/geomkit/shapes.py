# -*- coding: utf-8 -*-
"""Contrôles et extractions de shapes réutilisables (Part pur)."""

from __future__ import annotations

from typing import Any, Dict

from automotive_core import errors
from automotive_core.selection import normalize_subnames


def is_shape_valid(shape) -> bool:
    """True si le shape existe, n'est pas nul et passe le contrôle BRep.

    Ne lève jamais.
    """
    if shape is None:
        return False
    try:
        if shape.isNull():
            return False
        return bool(shape.isValid())
    except Exception:
        return False


def safe_shape_check(shape) -> Dict[str, Any]:
    """Bilan de santé d'un shape, sans jamais lever.

    Retourne : {exists, null, valid, shape_type, faces, edges, wires,
    area, issues:[str]} — `issues` liste les problèmes détectés en clair.
    """
    report: Dict[str, Any] = {
        "exists": shape is not None,
        "null": True,
        "valid": False,
        "shape_type": None,
        "faces": 0,
        "edges": 0,
        "wires": 0,
        "area": 0.0,
        "issues": [],
    }
    if shape is None:
        report["issues"].append("shape absent (None)")
        return report
    try:
        report["null"] = bool(shape.isNull())
    except Exception:
        report["issues"].append("isNull() a échoué")
        return report
    if report["null"]:
        report["issues"].append("shape nul (vide)")
        return report

    report["shape_type"] = getattr(shape, "ShapeType", None)
    try:
        report["valid"] = bool(shape.isValid())
    except Exception:
        report["issues"].append("isValid() a échoué")
    if not report["valid"]:
        report["issues"].append("contrôle BRep échoué (isValid False)")

    try:
        report["faces"] = len(shape.Faces)
        report["edges"] = len(shape.Edges)
        report["wires"] = len(shape.Wires)
        report["area"] = float(getattr(shape, "Area", 0.0))
    except Exception:
        report["issues"].append("lecture des sous-éléments a échoué")
    return report


def shape_from_linksub(linksub):
    """Extrait un Part.Shape depuis un élément de PropertyLinkSub(List).

    Formats acceptés :
    - (DocumentObject, [subnames]) / (DocumentObject, (subnames,))
    - DocumentObject seul
    Les subnames vides ('') sont filtrés : (obj, ('',)) = objet entier
    (forme de stockage « objet entier » de FreeCAD 1.1).

    Lève GeometryError (typée) si la référence est vide ou sans géométrie.
    """
    if linksub is None:
        raise errors.GeometryError("shape_from_linksub : référence vide (None)")

    if isinstance(linksub, (tuple, list)):
        if not linksub:
            raise errors.GeometryError("shape_from_linksub : référence vide (séquence)")
        obj = linksub[0]
        subs = normalize_subnames(linksub[1] if len(linksub) > 1 else None)
    else:
        obj, subs = linksub, ()

    base = getattr(obj, "Shape", None)
    if base is None or base.isNull():
        raise errors.GeometryError(
            "L'objet lié '%s' n'a pas de géométrie"
            % getattr(obj, "Name", obj),
            obj_name=getattr(obj, "Name", None),
        )
    if not subs:
        return base

    import Part

    sub_shapes = []
    for name in subs:
        try:
            sub_shapes.append(base.getElement(name))
        except Exception as exc:
            raise errors.GeometryError(
                "Sous-élément '%s' introuvable sur '%s' : %s"
                % (name, getattr(obj, "Name", obj), exc),
                obj_name=getattr(obj, "Name", None),
            ) from exc
    if len(sub_shapes) == 1:
        return sub_shapes[0]
    return Part.Compound(sub_shapes)
