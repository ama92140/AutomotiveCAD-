# -*- coding: utf-8 -*-
"""Points œil / sommet de tête et lignes de vision (données réelles).

Sources : ergo_data/refs/<PROFIL>/Mannequin{RG1,RG2}_Point_{Oeil,SommetTete}
_<PROFIL>_SYNTH.stp — points uniques dans le repère local mannequin
(origine = point H, plan sagittal Y=0). AUCUNE valeur n'est inventée : les
offsets sont LUS depuis les fichiers.

Lignes de vision : construction géométrique depuis un point œil absolu,
dans le plan sagittal (X+ = avant, ISO 4130). L'angle est un PARAMÈTRE
UTILISATEUR (aucun angle normatif par défaut n'est prétendu) ; la longueur
est une longueur de tracé, pas une donnée anthropométrique.

Enveloppe tête H95 : refs/H95/tete_H95%_2015_Courbe_ZX.stp — filaire 3D
en repère point-H (sommet mesuré à Z=829.6 = point SommetTete H95 RG2).

Module pur : pas de FreeCADGui, pas de transaction.
"""

from __future__ import annotations

import math
import os
import re

from automotive_core import errors
from ergonomics.ergo_paths import PROFILES, ergo_data_root
from ergonomics.mannequin_catalog import reference_points

HEAD_CURVE_FILE = os.path.join("refs", "H95", "tete_H95%_2015_Courbe_ZX.stp")

#: label de fichier SYNTH → (rg, kind)
_SYNTH_RE = re.compile(
    r"MannequinRG(?P<rg>[12])_Point_(?P<kind>Oeil|SommetTete)_(?P<profile>\w+?)_SYNTH")

KIND_EYE = "Oeil"
KIND_HEAD_TOP = "SommetTete"


def available_eye_points(root: str = None) -> list:
    """Points œil / sommet de tête réellement présents, tous profils.

    [{profile, rg, kind, offset:[x,y,z], source_file}] — offset dans le
    repère local mannequin (origine = point H).
    """
    out = []
    for profile in PROFILES:
        for label, coords in reference_points(profile, root).items():
            match = _SYNTH_RE.match(label)
            if not match:
                continue
            out.append({
                "profile": profile,
                "rg": int(match.group("rg")),
                "kind": match.group("kind"),
                "offset": list(coords),
                "source_file": "refs/%s/%s.stp" % (profile, label),
            })
    return sorted(out, key=lambda e: (e["profile"], e["rg"], e["kind"]))


def eye_offset(profile: str, rg: int, kind: str = KIND_EYE,
               root: str = None) -> dict:
    """Offset (repère point-H) d'un point œil/tête précis.

    Lève UserInputError si la donnée n'existe pas dans ergo_data.
    """
    for entry in available_eye_points(root):
        if (entry["profile"] == profile and entry["rg"] == int(rg)
                and entry["kind"] == kind):
            return entry
    raise errors.UserInputError(
        "Point %s RG%s %s absent d'ergo_data (disponibles : %s)"
        % (kind, rg, profile,
           ", ".join("%(profile)s/RG%(rg)d/%(kind)s" % e
                     for e in available_eye_points(root)) or "aucun"))


def head_curve_path(root: str = None) -> str:
    return os.path.join(root or ergo_data_root(), HEAD_CURVE_FILE)


def load_head_curve(root: str = None):
    """Part.Shape du filaire tête H95 (repère point-H)."""
    import Part

    path = head_curve_path(root)
    if not os.path.isfile(path):
        raise errors.ImportExportError("Courbe tête H95 introuvable : %s" % path)
    shape = Part.Shape()
    try:
        shape.read(path)
    except Exception as exc:
        raise errors.ImportExportError("Courbe tête H95 illisible : %s" % exc) from exc
    if shape.isNull() or not shape.Edges:
        raise errors.ImportExportError("Courbe tête H95 vide")
    return shape


def describe_head_curve(root: str = None) -> dict:
    """Métadonnées mesurées de l'enveloppe tête H95, sans interprétation normative."""
    shape = load_head_curve(root)
    bbox = shape.BoundBox
    return {
        "source_file": HEAD_CURVE_FILE.replace(os.sep, "/"),
        "profile": "H95",
        "shape_type": shape.ShapeType,
        "vertices": len(shape.Vertexes),
        "edges": len(shape.Edges),
        "bbox": [round(bbox.XMin, 3), round(bbox.YMin, 3), round(bbox.ZMin, 3),
                 round(bbox.XMax, 3), round(bbox.YMax, 3), round(bbox.ZMax, 3)],
        "frame": "repère local mannequin, origine point H (hypothèse auditée du dataset)",
        "normative_status": "REFERENCE_GEOMETRY_ONLY",
    }


def vision_line_points(eye_abs, angle_down_deg: float, length_mm: float):
    """(start, end) d'une ligne de vision sagittale depuis l'œil absolu.

    angle_down_deg : angle sous l'horizontale (négatif = vers le haut) —
    PARAMÈTRE UTILISATEUR. Direction dans le plan sagittal, X+ = avant.
    length_mm : longueur de tracé (géométrique, non anthropométrique).
    """
    if eye_abs is None or len(eye_abs) != 3:
        raise errors.UserInputError("vision_line_points : point œil [x,y,z] requis")
    values = [float(c) for c in eye_abs]
    angle_value = float(angle_down_deg)
    length_value = float(length_mm)
    if not all(math.isfinite(v) for v in values + [angle_value, length_value]):
        raise errors.UserInputError("vision_line_points : valeurs finies requises")
    if length_value <= 0:
        raise errors.UserInputError("vision_line_points : longueur > 0 requise")
    angle = math.radians(angle_value)
    direction = (math.cos(angle), 0.0, -math.sin(angle))
    start = values
    end = [start[i] + direction[i] * length_value for i in range(3)]
    return start, end
