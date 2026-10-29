# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — colonne de direction (modèle CATIA « colonne_de_direction_avec_reglages »)

La colonne est une chaîne de trois segments : A (centre du volant) - B (premier cardan), B - C (arbre intermédiaire), C - D (pignon sur la crémaillère). Repère
du véhicule : x vers l'arrière, y, z vers le haut, mm. Les conventions d'angles ci-dessous ont été vérifiées sur l'export réel (écart < 0,01° et < 0,01 mm) :

- AB : distance, inclinaison = angle sous l'horizontale, devers = atan(Δy / Δx) (le signe donne le côté) ;
- BC : inclinaison sous l'horizontale, devers = atan(Δy / √(Δx² + Δz²)) ;
- CD : inclinaison = atan(|Δx| / |Δz|) (par rapport à la verticale), devers = atan(Δy / √(Δx² + Δz²)) ;
- angle de cardan en B = angle entre les vecteurs AB et BC, en C = angle entre BC et CD ;
- le pignon D est à la distance ``rayon_cremaillere`` de l'axe de la crémaillère ;
- réglage en hauteur (type « AB variable, BC fixe ») : le pivot O est à ``distance_boitier Pt B`` de B le long de l'axe de colonne vers A, puis à ``Hauteur_boitier_AB`` au-dessus
  de l'axe (dans le plan vertical de la colonne) ; A tourne autour de O, axe normal à ce plan, de +-2·asin(réglage / (2·OA)) (réglage = débattement de A en mm, OA = distance O-A) ;
  l'axe tourné passe par le nouveau A et B glisse sur cet axe jusqu'à la distance BC de C (C ne bouge pas) ;
- réglage en profondeur : A coulisse de ``reglage_court`` / ``reglage_long`` mm le long de l'axe AB (B et C fixes).

Aucun import FreeCAD (les fonctions qui dessinent sont dans ``colonne_doc``).
"""

import math

from ergonomy_core import catia_export as X
from ergonomy_core import pedal as PD

POINT_KEYS = {"A": ("X_Point_A", "Y_Point_A", "Z_Point_A"), "B": ("X_Point_B", "Y_Point_B", "Z_Point_B"),
              "C": ("X_Point_C", "Y_Point_C", "Z_Point_C"), "D": ("X_Point_D", "Y_Point_D", "Z_Point_D")}


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _norm(a):
    return math.sqrt(_dot(a, a))


def _angle(u, v):
    return math.degrees(math.acos(max(-1.0, min(1.0, _dot(u, v) / (_norm(u) * _norm(v))))))


def classify_ok(data):
    """Vrai si l'export est celui de la colonne de direction (points A, B, C, D et axe de crémaillère)."""
    p = PD.parameters(data)
    return all(k in p for keys in POINT_KEYS.values() for k in keys) and "X_Pt1_axe_cremaillere" in p


def read(data):
    """Colonne lue dans l'export : points A, B, C, D, axe de crémaillère, réglages, volant et paramètres du modèle (pour comparaison).
    ``ValueError`` si l'export n'est pas celui d'une colonne."""
    if not classify_ok(data):
        raise ValueError("l'export n'est pas celui d'une colonne de direction (points A, B, C, D et axe de crémaillère attendus)")
    p = PD.parameters(data)
    points = {name: tuple(p[k] for k in keys) for name, keys in POINT_KEYS.items()}
    rack = (tuple(p["%s_Pt1_axe_cremaillere" % c] for c in "XYZ"),
            tuple(p["%s_Pt2_axe_cremaillere" % c] for c in "XYZ"), p.get("rayon_cremaillere"))
    wheel = None
    for _doc, n in X.construction_nodes(data):
        r = n.get("resolved") or {}
        if n.get("name") == "volant" and r.get("center") and r.get("radius"):
            wheel = {"centre": tuple(r["center"]), "rayon": r["radius"]}
        if n.get("name") == "jante_volant" and wheel is not None and r.get("radius"):
            wheel["rayon_jante"] = r["radius"]
    strings = {}
    for _doc, prm in X.all_parameters(data):
        if prm.get("type") == "StrParam":
            strings[prm["name"].split("\\")[-1]] = prm.get("value")
    settings = {k: p.get(k) for k in ("reglage_haut", "reglage_bas", "reglage_court", "reglage_long", "angle_plan_de_debattement", "distance_boitier Pt B", "Hauteur_boitier_AB")}
    return {"points": points, "rack": rack, "wheel": wheel, "settings": settings, "type": strings.get("Type_de_colonne"), "configuration": strings.get("configuration"),
            "settings_type": strings.get("type_de_reglage"), "model": {k: v for k, v in p.items() if k in ("distance_AB", "inclinaison_AB", "devers_AB", "longueur_BC",
                                                                                                         "inclinaison_BC", "devers_segment_BC", "inclinaison_CD", "devers_CD",
                                                                                                         "distance_CD", "rayon_cremaillere")}}


def measures(points, rack=None):
    """Longueurs, inclinaisons, devers, angles de cardan et distance du pignon à la crémaillère d'une colonne ``points`` = {A, B, C, D} (conventions du module)."""
    A, B, C, D = (points[k] for k in "ABCD")
    ab, bc, cd = _sub(B, A), _sub(C, B), _sub(D, C)
    out = {"distance_AB": _norm(ab), "longueur_BC": _norm(bc), "distance_CD": _norm(cd)}
    out["inclinaison_AB"] = math.degrees(math.atan2(-ab[2], abs(ab[0])))
    out["devers_AB"] = math.degrees(math.atan2(ab[1], abs(ab[0])))
    out["inclinaison_BC"] = math.degrees(math.atan2(-bc[2], math.hypot(bc[0], bc[1])))
    out["devers_segment_BC"] = math.degrees(math.atan2(bc[1], math.hypot(bc[0], bc[2])))
    out["inclinaison_CD"] = math.degrees(math.atan2(abs(cd[0]), abs(cd[2])))
    out["devers_CD"] = math.degrees(math.atan2(abs(cd[1]), math.hypot(cd[0], cd[2])))
    out["angle_cardan_B"] = _angle(ab, bc)
    out["angle_cardan_C"] = _angle(bc, cd)
    if rack is not None:
        p1, p2 = rack[0], rack[1]
        axis = _sub(p2, p1)
        w = _sub(D, p1)
        t = _dot(w, axis) / _dot(axis, axis)
        foot = _add(p1, tuple(t * x for x in axis))
        out["distance_D_axe_cremaillere"] = _norm(_sub(D, foot))
    return out


def _unit(v):
    n = _norm(v)
    return tuple(x / n for x in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def pivot(column):
    """Pivot O du réglage en hauteur : de B vers A à ``distance_boitier Pt B`` puis ``Hauteur_boitier_AB`` au-dessus de l'axe de colonne (plan vertical) ; ValueError sans ces réglages."""
    s = column["settings"]
    if s.get("distance_boitier Pt B") is None or s.get("Hauteur_boitier_AB") is None:
        raise ValueError("distance du boîtier au point B et hauteur du boîtier non donnés")
    a, b = column["points"]["A"], column["points"]["B"]
    u = _unit(_sub(a, b))
    z = (0.0, 0.0, 1.0)
    up = _unit(tuple(zc - _dot(z, u) * uc for zc, uc in zip(z, u)))
    return tuple(bc + s["distance_boitier Pt B"] * uc + s["Hauteur_boitier_AB"] * pc for bc, uc, pc in zip(b, u, up))


def _rotate(p, pivot_point, axis, angle_deg):
    k = _unit(axis)
    v = _sub(p, pivot_point)
    c, s = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
    kv = _cross(k, v)
    kd = _dot(k, v) * (1.0 - c)
    return tuple(pc + vc * c + kvc * s + kc * kd for pc, vc, kvc, kc in zip(pivot_point, v, kv, k))


def height_positions(column):
    """Positions extrêmes du réglage en hauteur du type « AB variable, BC fixe » : ``{"haut"|"bas": {"A", "B", "cardan_B", "cardan_C", "angle"}}``. A tourne autour du pivot
    (``pivot``) de +-2·asin(réglage / (2·OA)) ; B glisse sur l'axe tourné jusqu'à la distance BC de C. Retrouve les angles de cardan du modèle CATIA à 0,001°. ValueError si les
    réglages manquent ou si le type de réglage n'est pas « AB variable,BC fixe » (seul type vérifié)."""
    if column.get("settings_type") not in (None, "AB variable,BC fixe"):
        raise ValueError("réglage en hauteur vérifié seulement pour « AB variable,BC fixe » (type du modèle : %s)" % column.get("settings_type"))
    s = column["settings"]
    if s.get("reglage_haut") is None or s.get("reglage_bas") is None:
        raise ValueError("réglages en hauteur non donnés")
    pts = column["points"]
    a, b, c, d = (pts[k] for k in "ABCD")
    o = pivot(column)
    oa = _norm(_sub(a, o))
    u = _unit(_sub(a, b))
    axis = _cross(u, (0.0, 0.0, 1.0))
    bc = _norm(_sub(c, b))
    out = {}
    for name, stroke in (("haut", s["reglage_haut"]), ("bas", s["reglage_bas"])):
        angle = 2.0 * math.degrees(math.asin(abs(stroke) / (2.0 * oa)))
        direction = 1.0 if name == "haut" else -1.0
        a2 = _rotate(a, o, axis, direction * angle)
        b_rigid = _rotate(b, o, axis, direction * angle)
        axis_dir = _unit(_sub(b_rigid, a2))
        w = _sub(a2, c)
        bq = 2.0 * _dot(w, axis_dir)
        cq = _dot(w, w) - bc * bc
        disc = bq * bq - 4.0 * cq
        if disc < 0:
            raise ValueError("BC ne rejoint pas l'axe de colonne tourné pour le réglage %s" % name)
        roots = [(-bq - math.sqrt(disc)) / 2.0, (-bq + math.sqrt(disc)) / 2.0]
        b2 = min((tuple(ac + t * dc for ac, dc in zip(a2, axis_dir)) for t in roots), key=lambda p: _norm(_sub(p, b_rigid)))
        out[name] = {"A": a2, "B": b2, "angle": direction * angle, "cardan_B": _angle(_sub(b2, a2), _sub(c, b2)), "cardan_C": _angle(_sub(c, b2), _sub(d, c))}
    return out


def depth_positions(column):
    """Positions extrêmes du réglage en profondeur : ``{"court"|"long": {"A": ...}}`` ; A coulisse de ``reglage_court`` (négatif : vers B) / ``reglage_long`` mm le long de l'axe BA,
    B et C restent fixes. ValueError si les réglages manquent."""
    s = column["settings"]
    if s.get("reglage_court") is None or s.get("reglage_long") is None:
        raise ValueError("réglages en profondeur non donnés")
    a, b = column["points"]["A"], column["points"]["B"]
    u = _unit(_sub(a, b))
    return {"court": {"A": tuple(ac + s["reglage_court"] * uc for ac, uc in zip(a, u))}, "long": {"A": tuple(ac + s["reglage_long"] * uc for ac, uc in zip(a, u))}}


def check(column):
    """Écarts entre les mesures recalculées sur les points et les valeurs que le modèle CATIA donne (clés communes) : {nom: (calculé, modèle, écart)}."""
    m = measures(column["points"], column["rack"])
    names = {"distance_AB": "distance_AB", "longueur_BC": "longueur_BC", "distance_CD": "distance_CD", "inclinaison_AB": "inclinaison_AB", "devers_AB": "devers_AB",
             "inclinaison_BC": "inclinaison_BC", "devers_segment_BC": "devers_segment_BC", "inclinaison_CD": "inclinaison_CD", "devers_CD": "devers_CD"}
    out = {}
    for key, model_key in names.items():
        if model_key in column["model"]:
            out[key] = (m[key], column["model"][model_key], m[key] - column["model"][model_key])
    if column["model"].get("rayon_cremaillere") is not None and "distance_D_axe_cremaillere" in m:
        out["distance_D_axe_cremaillere"] = (m["distance_D_axe_cremaillere"], column["model"]["rayon_cremaillere"], m["distance_D_axe_cremaillere"] - column["model"]["rayon_cremaillere"])
    return out


def wheel_in_mannequin_frame(column, h):
    """Centre du volant relatif au point H ``h`` = (X_H, Y_H, Z_H) du véhicule : (x vers l'avant, z) comme les entrées du mannequin 2D ; None sans volant."""
    centre = column["points"]["A"]
    return (h[0] - centre[0], centre[2] - h[2])
