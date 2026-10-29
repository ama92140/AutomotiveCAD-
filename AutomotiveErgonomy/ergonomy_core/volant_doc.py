# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — zone d'implantation du centre volant dans le document FreeCAD (voir ``volant``)

Le polygone de la zone H50 est tracé dans le plan Y du point H : arc de portée minimale, droite de colonne (genou), droite de cuisse, courbe d'atteinte (spline par les points
du modèle CATIA) et ligne d'épaule ; le volant est dessiné en capsule (cercles de jante) au centre de la zone pour montrer la prise en main et le dégagement de cuisse.
"""

import math

import FreeCAD as App
import Part

from ergonomy_core import volant as V

GROUP = "ZoneVolant"


def find_group(doc):
    obj = doc.getObject(GROUP)
    return obj if obj is not None and hasattr(obj, "Donnees") else None


def _v(p, y):
    return App.Vector(p[0], y, p[1])


def zone_shapes(zone, h, y, params=None):
    """{libellé : forme} d'une zone calculée par ``volant.zone_h50`` : contour de la zone, volant au centre de la zone, genou calculé et épaule."""
    p = dict(V.H50_DEFAULTS, **(params or {}))
    p1, p2, p3, p4, p5 = zone["vertices"]
    g = zone["geometry"]
    sx, sz = g["shoulder"]
    r = g["reach_min"]
    # arc de P1 à P2 centré sur l'épaule (rayon de portée minimale), du côté du conducteur
    bx, bz = (p1[0] - sx) + (p2[0] - sx), (p1[1] - sz) + (p2[1] - sz)                      # bissectrice des deux rayons : milieu de l'arc (pas de saut de ±180°)
    norm = math.hypot(bx, bz)
    arc = Part.Arc(_v(p1, y), _v((sx + r * bx / norm, sz + r * bz / norm), y), _v(p2, y)).toShape()
    # courbe d'atteinte de P4 à P5 : points du modèle, décalés de la prise en main
    table = V.reach_curve()
    c_up = zone["wheel"]["c_up"]
    pts = []
    for z_val, x_val in table:
        zw = z_val + h[1] - c_up[1]
        if min(p4[1], p5[1]) <= zw <= max(p4[1], p5[1]):
            pts.append((h[0] + x_val - c_up[0], zw))
    pts = sorted(pts, key=lambda q: q[1])
    spline_pts = [_v(p4, y)] + [_v(q, y) for q in pts[1:-1]] + [_v(p5, y)]
    outline = [arc, Part.makeLine(_v(p2, y), _v(p3, y)), Part.makeLine(_v(p3, y), _v(p4, y)), Part.makeLine(_v(p5, y), _v(p1, y))]
    try:
        curve = Part.BSplineCurve()
        curve.interpolate(spline_pts)
        outline.append(curve.toShape())
    except Exception:
        outline.append(Part.makePolygon(spline_pts))
    shapes = {"Zone volant : contour": Part.makeCompound(outline)}
    # volant au centre de la zone (barycentre des sommets)
    cx = sum(q[0] for q in zone["vertices"]) / 5.0
    cz = sum(q[1] for q in zone["vertices"]) / 5.0
    cl, cu = zone["wheel"]["c_low"], zone["wheel"]["c_up"]
    axis = zone["wheel"]["axis"]
    centre = App.Vector(cx, y, cz)
    wheel = [Part.makeLine(centre + App.Vector(cl[0], 0, cl[1]), centre + App.Vector(cu[0], 0, cu[1])),
             Part.makeLine(centre, centre + App.Vector(axis[0] * 200.0, 0, axis[1] * 200.0))]
    tube = p["diametre_jante"] / 2.0
    for c in (cl, cu):
        wheel.append(Part.makeCircle(tube, centre + App.Vector(c[0], 0, c[1]), App.Vector(0, 1, 0)))
    shapes["Zone volant : volant (position centrale)"] = Part.makeCompound(wheel)
    shapes["Zone volant : repères"] = Part.makeCompound([Part.Vertex(_v(g["shoulder"], y)), Part.Vertex(_v(g["knee"], y)), Part.Vertex(_v(h, y)), Part.Vertex(_v(zone["talon"], y)),
                                                         Part.makeLine(_v(h, y), _v(g["knee"], y))])
    return shapes


PLAGE_GROUP = "PlageReglageVolant"


def _arc(centre, radius, p_start, p_end, y):
    """Arc de cercle (plan Y) de rayon ``radius`` autour de ``centre`` entre deux points du cercle, par le plus court chemin."""
    bx, bz = (p_start[0] - centre[0]) + (p_end[0] - centre[0]), (p_start[1] - centre[1]) + (p_end[1] - centre[1])
    norm = math.hypot(bx, bz)
    mid = (centre[0] + radius * bx / norm, centre[1] + radius * bz / norm)
    return Part.Arc(_v(p_start, y), _v(mid, y), _v(p_end, y)).toShape()


def build_plage(doc, y, haut_tire, bas_pousse, angle_haut=31.0, angle_bas=27.0, debattement=50.0):
    """Trace la plage de réglage du volant en hauteur et profondeur (voir ``reglage_volant``) dans le plan Y ``y`` : deux axes de colonne, deux arcs, centre de pivot et point A.
    Un tracé précédent est remplacé. Renvoie ``(texte, zone)``."""
    from ergonomy_core import reglage_volant as RV
    zone = RV.plage_hauteur_profondeur(haut_tire, bas_pousse, angle_haut, angle_bas, debattement)
    old = doc.getObject(PLAGE_GROUP)
    if old is not None:
        for o in list(old.Group):
            doc.removeObject(o.Name)
        doc.removeObject(old.Name)
    group = doc.addObject("App::DocumentObjectGroup", PLAGE_GROUP)
    group.Label = "Plage de réglage du volant"
    v1, v2, v3, v4 = zone["sommets"]
    centre = zone["centre"]
    edges = [Part.makeLine(_v(v1, y), _v(v2, y)), _arc(centre, math.dist(centre, v2), v2, v3, y), Part.makeLine(_v(v3, y), _v(v4, y)), _arc(centre, math.dist(centre, v1), v4, v1, y)]
    for label, shape in (("Plage de réglage : contour", Part.makeCompound(edges)),
                         ("Plage de réglage : repères", Part.makeCompound([Part.Vertex(_v(zone["point_a"], y)), Part.Vertex(_v(centre, y)), Part.Vertex(_v(haut_tire, y)),
                                                                           Part.Vertex(_v(bas_pousse, y))]))):
        obj = doc.addObject("Part::Feature", "".join(c if c.isalnum() else "_" for c in label))
        obj.Label = label
        obj.Shape = shape
        group.addObject(obj)
    doc.recompute()
    text = ("Plage de réglage hauteur + profondeur : centre de pivot X %.1f / Z %.1f, rayons %.1f à %.1f mm (débattement %.1f mm), axes à %.0f° et %.0f° ; point A X %.1f / Z %.1f ; "
            "X de %.0f à %.0f mm, Z de %.0f à %.0f mm." % (centre[0], centre[1], zone["r_int"], zone["r_ext"], zone["r_ext"] - zone["r_int"], angle_haut, angle_bas, zone["point_a"][0],
                                                          zone["point_a"][1], min(q[0] for q in zone["sommets"]), max(q[0] for q in zone["sommets"]),
                                                          min(q[1] for q in zone["sommets"]), max(q[1] for q in zone["sommets"])))
    return text, zone


def build(doc, h_point, seat_height=365.0, params=None, project=None):
    """Calcule et trace la zone du H50 pour le point H ``h_point`` = (X, Y, Z) du véhicule (X vers l'arrière) et la hauteur d'assise : le sol du pied est à Z_H - hauteur d'assise.
    Un tracé précédent est remplacé. Avec ``project`` (dictionnaire de ``projet``), les zones des déplacements haut et bas du siège sont tracées aussi (point H par la loi de
    rehausse ``projet.riser_h50``, angle de volant haut / bas du projet). Renvoie ``(texte, zone)``."""
    zone = V.zone_h50_from_hx((h_point[0], h_point[2]), seat_height=seat_height, params=params)
    old = find_group(doc)
    if old is not None:
        for o in list(old.Group):
            doc.removeObject(o.Name)
        doc.removeObject(old.Name)
    group = doc.addObject("App::DocumentObjectGroup", GROUP)
    group.Label = "Zone volant H50"
    group.addProperty("App::PropertyString", "Donnees", "Zone volant", "Paramètres et sommets de la zone (JSON)")
    import json
    group.Donnees = json.dumps({"h": list(h_point), "seat_height": seat_height, "params": dict(V.H50_DEFAULTS, **(params or {})), "vertices": [list(v) for v in zone["vertices"]],
                                "talon": list(zone["talon"])})
    for label, shape in zone_shapes(zone, (h_point[0], h_point[2]), h_point[1], params).items():
        obj = doc.addObject("Part::Feature", "".join(c if c.isalnum() else "_" for c in label))
        obj.Label = label
        obj.Shape = shape
        group.addObject(obj)
    variants = {}
    if project is not None:
        from ergonomy_core import projet as PR
        project = dict(project, hx=tuple(h_point), seat_height=seat_height)
        for key in ("haut", "bas"):
            try:
                h_var = PR.seat_points(project)["H50"][key]
                z_var = V.zone_h50_from_hx(h_var, floor_z=h_point[2] - seat_height, params=dict(params or {}, angle_volant=project["wheel_angles"][key]))
            except ValueError:
                continue
            variants[key] = (h_var, z_var)
            for label, shape in zone_shapes(z_var, h_var, h_point[1], params).items():
                if label == "Zone volant : contour":
                    obj = doc.addObject("Part::Feature", "Zone_volant_contour_" + key)
                    obj.Label = "Zone volant : contour %s" % key
                    obj.Shape = shape
                    group.addObject(obj)
    doc.recompute()
    xs = [q[0] for q in zone["vertices"]]
    zs = [q[1] for q in zone["vertices"]]
    text = ("Zone d'implantation du centre volant (H50, H en X %.1f / Z %.1f, hauteur d'assise %.0f mm, talon au sol à X %.1f) : X de %.0f à %.0f mm, Z de %.0f à %.0f mm ; "
            "portée minimale %.1f mm, cuisse %.2f° + %.0f°." % (h_point[0], h_point[2], seat_height, zone["talon"][0], min(xs), max(xs), min(zs), max(zs),
                                                                zone["geometry"]["reach_min"], zone["geometry"]["thigh_real"], (params or V.H50_DEFAULTS).get("angle_cuisse", 4.0)))
    for key, (h_var, z_var) in variants.items():
        text += " Position %s : H en X %.1f / Z %.1f, X de %.0f à %.0f mm." % (key, h_var[0], h_var[1], min(q[0] for q in z_var["vertices"]), max(q[0] for q in z_var["vertices"]))
    zone["variants"] = variants
    return text, zone
