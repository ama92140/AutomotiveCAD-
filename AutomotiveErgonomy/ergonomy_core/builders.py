# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — fabriques d'objets FreeCAD (sans interface graphique)

Chaque fonction crée ou modifie des objets d'un document et renvoie ce qu'elle a fait ; les commandes (ErgonomyCommands) ne font
qu'interroger l'utilisateur puis appeler ces fonctions, ce qui les rend testables sans fenêtre.
"""

import FreeCAD as App
import Part

from ergonomy_core import geometry as G
from ergonomy_core import paths as P

PDC_PROPERTY_GROUP = "Poste de conduite"
#: positions provisoires, en mm autour du point H (à remplacer par les valeurs du véhicule étudié)
DEFAULT_HEEL_OFFSET = (300.0, 0.0, -250.0)
DEFAULT_WHEEL_OFFSET = (400.0, 0.0, 300.0)


def _vec(p):
    return p if isinstance(p, App.Vector) else App.Vector(float(p[0]), float(p[1]), float(p[2]))


def _tuple(v):
    return (v.x, v.y, v.z)


# ---------------------------------------------------------------------------
# Poste de conduite
# ---------------------------------------------------------------------------

class PdcProxy:
    """Objet « Poste de conduite » : les trois points de référence et leurs repères visibles."""

    Type = "AutoErgoPDC"

    def __init__(self, obj):
        obj.Proxy = self
        for name, doc in (("HPoint", "Point H (repère ISO 4130, mm)"), ("HeelPoint", "Point talon (mm) — valeur provisoire à remplacer"),
                          ("WheelCenter", "Centre du volant (mm) — valeur provisoire à remplacer")):
            obj.addProperty("App::PropertyVector", name, PDC_PROPERTY_GROUP, doc)

    def execute(self, obj):
        h, heel, wheel = obj.HPoint, obj.HeelPoint, obj.WheelCenter
        shapes = [Part.Vertex(p) for p in (h, heel, wheel)]
        for a, b in ((h, heel), (h, wheel)):
            if (a - b).Length > 1e-9:
                shapes.append(Part.makeLine(a, b))
        obj.Shape = Part.Compound(shapes)

    def onChanged(self, obj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def find_pdc(doc):
    """Premier poste de conduite du document (None s'il n'y en a pas)."""
    for obj in doc.Objects:
        proxy = getattr(obj, "Proxy", None)
        if getattr(proxy, "Type", "") == PdcProxy.Type or (hasattr(obj, "HPoint") and hasattr(obj, "WheelCenter") and hasattr(obj, "HeelPoint")):
            return obj
    return None


def create_pdc(doc, h_point=(0.0, 0.0, 0.0), heel_point=None, wheel_center=None):
    h = _vec(h_point)
    heel = _vec(heel_point) if heel_point is not None else h + App.Vector(*DEFAULT_HEEL_OFFSET)
    wheel = _vec(wheel_center) if wheel_center is not None else h + App.Vector(*DEFAULT_WHEEL_OFFSET)
    obj = doc.addObject("Part::FeaturePython", "PosteDeConduite")
    obj.Label = "Poste de conduite"
    PdcProxy(obj)
    obj.HPoint, obj.HeelPoint, obj.WheelCenter = h, heel, wheel
    doc.recompute()
    return obj


def h_point_of(doc):
    """Point H du poste de conduite du document, ou l'origine à défaut."""
    pdc = find_pdc(doc)
    return App.Vector(pdc.HPoint) if pdc is not None else App.Vector(0.0, 0.0, 0.0)


def pdc_report(pdc):
    """(grandeurs, texte français) du poste de conduite."""
    m = G.pdc_metrics(_tuple(pdc.HPoint), _tuple(pdc.HeelPoint), _tuple(pdc.WheelCenter))
    text = ("Poste de conduite « %s » :\n"
            "  distance H – talon : %.1f mm (talon %.1f mm sous le point H, pente %.1f°)\n"
            "  distance H – volant : %.1f mm (volant %.1f mm en avant et %.1f mm au-dessus du point H, pente %.1f°)\n"
            "  angle talon – H – volant : %.1f°"
            % (pdc.Label, m["h_to_heel"], m["heel_below_h"], m["heel_slope"], m["h_to_wheel"], m["wheel_ahead_of_h"], m["wheel_above_h"],
               m["wheel_slope"], m["heel_h_wheel_angle"]))
    return m, text


# ---------------------------------------------------------------------------
# Mannequins
# ---------------------------------------------------------------------------

def _group(doc, rank):
    name = "MannequinsRG%s" % rank
    group = doc.getObject(name)
    if group is None:
        group = doc.addObject("App::DocumentObjectGroup", name)
        group.Label = "Mannequins RG%s" % rank
    return group


def _tag(obj, rank, profile, kind):
    for name, value in (("ErgoRank", str(rank)), ("ErgoProfile", profile), ("ErgoKind", kind)):
        obj.addProperty("App::PropertyString", name, "Ergonomie", "Mannequin : %s" % name)
        setattr(obj, name, value)


def _read(path):
    shape = Part.Shape()
    shape.read(path)
    if shape.isNull():
        raise ValueError("fichier illisible ou vide : %s" % path)
    return shape


def import_mannequin(doc, rank, profile, entry, h_point=None):
    """Importe un corps de mannequin (entrée de ``paths.body_files``) ; son origine locale est son point H, posé sur ``h_point``."""
    shape = _read(entry["path"])
    obj = doc.addObject("Part::Feature", "MannequinRG%s_%s" % (rank, profile))
    obj.Label = "Mannequin RG%s %s (%s)" % (rank, profile, entry["kind"])
    obj.Shape = shape
    _tag(obj, rank, profile, entry["kind"])
    obj.Placement = App.Placement(_vec(h_point) if h_point is not None else h_point_of(doc), App.Rotation())
    _group(doc, rank).addObject(obj)
    doc.recompute()
    return obj


def import_references(doc, rank, profile, h_point=None):
    """Importe l'œil et le sommet de la tête du rang ``rank`` ; renvoie la liste des objets créés."""
    labels = {"oeil": "œil", "sommet_tete": "sommet de la tête"}
    out = []
    origin = _vec(h_point) if h_point is not None else h_point_of(doc)
    for key, path in P.reference_files(rank, profile).items():
        obj = doc.addObject("Part::Feature", "RG%s_%s_%s" % (rank, key, profile))
        obj.Label = "RG%s %s %s" % (rank, labels[key], profile)
        obj.Shape = _read(path)
        _tag(obj, rank, profile, key)
        obj.Placement = App.Placement(origin, App.Rotation())
        _group(doc, rank).addObject(obj)
        out.append(obj)
    doc.recompute()
    return out


def mannequin_objects(objects, rank=None):
    """Objets de ``objects`` marqués comme mannequins (du rang ``rank`` si donné)."""
    return [o for o in objects if hasattr(o, "ErgoRank") and (rank is None or str(o.ErgoRank) == str(rank))]


def place_mannequins(objects, h_point, rank=None):
    """Pose les mannequins de ``objects`` sur ``h_point`` (translation seule, repère ISO 4130) ; renvoie leur nombre."""
    chosen = mannequin_objects(objects, rank)
    for obj in chosen:
        obj.Placement = App.Placement(_vec(h_point), App.Rotation())
    return len(chosen)


def reference_point_of(obj):
    """Position (Vector) du premier sommet d'un objet de repère, avec son placement."""
    v = obj.Shape.Vertexes[0].Point if obj.Shape.Vertexes else obj.Shape.BoundBox.Center
    return obj.Placement.multVec(v)


# ---------------------------------------------------------------------------
# Accessibilité
# ---------------------------------------------------------------------------

def make_reach_sphere(doc, center, radius, label="Zone d'atteinte"):
    if radius <= 0.0:
        raise ValueError("le rayon d'atteinte doit être positif")
    obj = doc.addObject("Part::Feature", "ZoneAtteinte")
    obj.Label = label
    obj.Shape = Part.makeSphere(float(radius), _vec(center)).Faces[0]
    try:
        obj.ViewObject.Transparency = 70
    except Exception:
        pass
    doc.recompute()
    return obj


def clearance(doc, a, b):
    """Distance minimale entre les formes de deux objets ; crée le segment correspondant. Renvoie (distance, segment ou None)."""
    if a.Shape.isNull() or b.Shape.isNull():
        raise ValueError("un des objets n'a pas de forme")
    dist, pairs, _info = a.Shape.distToShape(b.Shape)
    segment = None
    if dist > 1e-9 and pairs:
        segment = doc.addObject("Part::Feature", "Degagement")
        segment.Label = "Dégagement %.1f mm" % dist
        segment.Shape = Part.makeLine(pairs[0][0], pairs[0][1])
        doc.recompute()
    return float(dist), segment
