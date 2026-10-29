# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — colonne de direction dans le document FreeCAD : import de l'export CATIA, tracé des segments, du volant et de l'axe de crémaillère

Repère du véhicule (x vers l'arrière). Le groupe « Colonne » porte les données (JSON) et les mesures recalculées.
"""

import json

import FreeCAD as App
import Part

from ergonomy_core import catia_export as X
from ergonomy_core import colonne as CL

GROUP = "Colonne"


def find_group(doc):
    obj = doc.getObject(GROUP)
    return obj if obj is not None and hasattr(obj, "Donnees") else None


def _vec(p):
    return App.Vector(*p)


def shapes(column):
    """{nom : forme} : segments AB, BC, CD, volant (jante et couronne, perpendiculaires à AB), axe de crémaillère (avec le cylindre à son rayon)."""
    pts = column["points"]
    out = {"Colonne : segments": Part.makeCompound([Part.makeLine(_vec(pts[a]), _vec(pts[b])) for a, b in ("AB", "BC", "CD")] +
                                                    [Part.Vertex(_vec(pts[k])) for k in "ABCD"])}
    wheel = column.get("wheel")
    if wheel:
        normal = _vec(pts["B"]) - _vec(pts["A"])
        normal.normalize()
        circles = [Part.makeCircle(wheel["rayon"], _vec(wheel["centre"]), normal)]
        if wheel.get("rayon_jante"):
            circles.append(Part.makeCircle(wheel["rayon_jante"], _vec(wheel["centre"]), normal))
        out["Colonne : volant"] = Part.makeCompound(circles)
    try:
        adjust = [Part.makeLine(_vec(v["A"]), _vec(v["B"])) for v in CL.height_positions(column).values()]
        adjust += [Part.Vertex(_vec(v["A"])) for v in CL.depth_positions(column).values()]
        out["Colonne : réglages"] = Part.makeCompound(adjust)
    except ValueError:
        pass                                    # réglages absents ou type de réglage non vérifié : rien à tracer
    p1, p2, radius = column["rack"]
    axis = _vec(p2) - _vec(p1)
    rack = [Part.makeLine(_vec(p1), _vec(p2))]
    if radius:
        rack.append(Part.makeCylinder(radius, axis.Length, _vec(p1), axis))
    out["Colonne : crémaillère"] = Part.makeCompound(rack)
    return out


def import_file(doc, path):
    """Importe l'export CATIA de la colonne de direction : un objet par élément, groupe « Colonne » avec les données ; remplace un import précédent.
    Renvoie ``(texte, colonne)``. ValueError si l'export n'est pas celui d'une colonne."""
    column = CL.read(X.load(path))
    old = find_group(doc)
    if old is not None:
        for o in list(old.Group):
            doc.removeObject(o.Name)
        doc.removeObject(old.Name)
    group = doc.addObject("App::DocumentObjectGroup", GROUP)
    group.Label = "Colonne de direction"
    group.addProperty("App::PropertyString", "Donnees", "Colonne", "Données de l'export CATIA (JSON)")
    group.Donnees = json.dumps({"points": column["points"], "rack": column["rack"], "wheel": column["wheel"], "settings": column["settings"],
                                "type": column["type"], "configuration": column["configuration"], "mesures": CL.measures(column["points"], column["rack"])})
    for label, shape in shapes(column).items():
        obj = doc.addObject("Part::Feature", "".join(c if c.isalnum() else "_" for c in label))
        obj.Label = label
        obj.Shape = shape
        group.addObject(obj)
    doc.recompute()
    m = CL.measures(column["points"], column["rack"])
    worst = max((abs(v[2]) for v in CL.check(column).values()), default=0.0)
    adjust_text = ""
    try:
        h = CL.height_positions(column)
        adjust_text = " Réglage en hauteur : cardans %.2f° / %.2f° en haut, %.2f° / %.2f° en bas." % (h["haut"]["cardan_B"], h["haut"]["cardan_C"], h["bas"]["cardan_B"], h["bas"]["cardan_C"])
    except ValueError:
        pass
    text = ("Colonne « %s », configuration « %s » : AB %.1f mm (inclinaison %.1f°, devers %.2f°), BC %.1f mm, CD %.1f mm ; cardans %.1f° en B et %.1f° en C ; "
            "réglages hauteur %+.0f/%+.0f mm, profondeur %+.0f/%+.0f mm. Écart maximal avec les valeurs du modèle : %.3g." % (
                column["type"], column["configuration"], m["distance_AB"], m["inclinaison_AB"], m["devers_AB"], m["longueur_BC"], m["distance_CD"], m["angle_cardan_B"],
                m["angle_cardan_C"], column["settings"].get("reglage_haut") or 0, column["settings"].get("reglage_bas") or 0, column["settings"].get("reglage_long") or 0,
                column["settings"].get("reglage_court") or 0, worst)) + adjust_text
    return text, column
