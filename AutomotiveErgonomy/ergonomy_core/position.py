# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — recherche de la position du point H et de la pédale

Deux outils pour la chaîne jambe du mannequin 2D (H -> genou -> cheville -> talon, semelle talon -> pédale) :

- ``solve_constraints`` : résout les six contraintes qui pilotent la géométrie pour une cinématique du modèle CATIA (Point_HX_fixe, Libre_Talon_cheville,
  Libre_Direction_pedale…) et renvoie les cinq autres comme mesures (hauteur d'assise, profondeur d'assise, angles de la semelle…) ;
- ``search_h`` : cherche le point H d'un percentile quand le talon, la pédale et l'angle tibia-semelle sont imposés par la conception : le genou est alors
  fixé, H est sur le cercle « longueur de cuisse » autour du genou et sur la courbe de confort du conducteur ; la hauteur d'assise est un résultat.

Repère de la résolution : x vers l'avant, z vers le haut, mm. Les valeurs de contraintes sont données dans le repère du véhicule (X vers l'arrière) comme dans
CATIA ; ``search_h`` travaille relativement au talon (x = distance horizontale talon -> H vers l'arrière, z = hauteur de H au-dessus du talon). Aucun import FreeCAD.
"""

import math

from ergonomy_core import mannequin2d as M
from ergonomy_core import skeleton as K

CONSTRAINTS = tuple(M.ACTIVITY_LABELS)


def _unit(theta):
    return (math.cos(theta), math.sin(theta))


def leg_geometry(dims, hip, talon, pedal):
    """(cheville, genou, direction de la semelle en rad) pour H, talon et pédale donnés ; ValueError si les longueurs ne permettent pas de joindre H."""
    theta = math.atan2(pedal[1] - talon[1], pedal[0] - talon[0])
    u = _unit(theta)
    n = (-u[1], u[0])
    ankle = (talon[0] + dims["DH_Cheville"] * u[0] + dims["DV_Cheville"] * n[0], talon[1] + dims["DH_Cheville"] * u[1] + dims["DV_Cheville"] * n[1])
    d = math.dist(hip, ankle)
    r1, r2 = dims["Longueur_cuisse"], dims["Longueur_tibia"]
    if d > r1 + r2 or d < abs(r1 - r2) or d == 0:
        raise ValueError("H et la cheville sont trop éloignés ou trop proches pour la cuisse (%.0f mm) et le tibia (%.0f mm)" % (r1, r2))
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(r1 * r1 - a * a, 0.0))
    ux, uz = (ankle[0] - hip[0]) / d, (ankle[1] - hip[1]) / d
    knee = (hip[0] + a * ux - h * uz, hip[1] + a * uz + h * ux)          # genou au-dessus de la droite H -> cheville (cuisse en avant, jambe vers le bas)
    return ankle, knee, theta


def _wrap(angle):
    return (angle + math.pi) % (2 * math.pi) - math.pi


def measures(dims, hip, talon, pedal):
    """Les onze grandeurs du modèle (repère véhicule : X vers l'arrière, valeurs relatives à l'origine de la résolution) pour H, talon et pédale (x vers l'avant)."""
    ankle, knee, theta = leg_geometry(dims, hip, talon, pedal)
    return {"X_HX": -hip[0], "Z_HX": hip[1], "X_talon": -talon[0], "Z_talon": talon[1], "X_pedale": -pedal[0], "Z_pedale": pedal[1],
            "angle_semelle_tibia": math.degrees(_wrap(math.atan2(knee[1] - ankle[1], knee[0] - ankle[0]) - theta)),
            "angle_semelle_horizontale": math.degrees(theta), "hauteur_assise": hip[1] - talon[1], "distance_talon_pedale": math.dist(talon, pedal),
            "profondeur_assise": talon[0] - hip[0]}


def _solve_linear(a, b):
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-14:
            raise ValueError("contraintes dépendantes : la géométrie n'est pas déterminée")
        m[col], m[piv] = m[piv], m[col]
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            for c in range(col, n + 1):
                m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (m[i][n] - sum(m[i][j] * x[j] for j in range(i + 1, n))) / m[i][i]
    return x


def solve_constraints(dims, kinematics, values, guess=None, tolerance=1e-9):
    """Position de H, du talon et de la pédale qui satisfont les six contraintes pilotantes de ``kinematics`` (clés de ``mannequin2d.KINEMATICS_ACTIVE``)
    avec les valeurs ``values`` {contrainte: valeur} (mm ou degrés, repère véhicule). ``guess`` : {"hip", "talon", "pedal"} de départ (x vers l'avant).
    Renvoie ``{"hip", "talon", "pedal", "ankle", "knee", "measures": {onze grandeurs}}`` ; ValueError si la résolution échoue."""
    driving = M.KINEMATICS_ACTIVE[kinematics]
    missing = [c for c in driving if c not in values]
    if missing:
        raise ValueError("valeurs manquantes pour la cinématique %s : %s" % (kinematics, ", ".join(missing)))
    g = guess or {}
    start = list(g.get("hip", (0.0, 0.0))) + list(g.get("talon", (700.0, -300.0))) + list(g.get("pedal", (860.0, -160.0)))

    def residual(u):
        hip, talon, pedal = (u[0], u[1]), (u[2], u[3]), (u[4], u[5])
        m = measures(dims, hip, talon, pedal)
        out = []
        for name in driving:
            diff = m[name] - values[name]
            if name.startswith("angle"):
                diff = _wrap(math.radians(diff))
            out.append(diff)
        return out
    u = start
    damping = 1e-3
    for _ in range(200):
        try:
            r = residual(u)
        except ValueError:
            raise ValueError("position de départ impossible pour la cinématique %s (fournir ``guess``)" % kinematics)
        norm = math.sqrt(sum(x * x for x in r))
        if norm < tolerance:
            break
        jac = []
        for j in range(6):
            step = 1e-6 * max(1.0, abs(u[j]))
            up = list(u)
            up[j] += step
            try:
                rp = residual(up)
            except ValueError:
                up[j] -= 2 * step
                rp = residual(up)
                step = -step
            jac.append([(a - b) / step for a, b in zip(rp, r)])
        jt = [[jac[j][i] for j in range(6)] for i in range(6)]          # jt[i][j] = d r_i / d u_j
        a = [[sum(jt[k][i] * jt[k][j] for k in range(6)) + (damping if i == j else 0.0) for j in range(6)] for i in range(6)]
        b = [-sum(jt[k][i] * r[k] for k in range(6)) for i in range(6)]
        delta = _solve_linear(a, b)
        trial = [x + d for x, d in zip(u, delta)]
        try:
            new = math.sqrt(sum(x * x for x in residual(trial)))
        except ValueError:
            damping *= 10
            continue
        if new < norm:
            u, damping = trial, max(damping / 10, 1e-12)
        else:
            damping *= 10
    else:
        raise ValueError("la résolution des contraintes n'a pas convergé pour la cinématique %s" % kinematics)
    hip, talon, pedal = (u[0], u[1]), (u[2], u[3]), (u[4], u[5])
    ankle, knee, _theta = leg_geometry(dims, hip, talon, pedal)
    return {"hip": hip, "talon": talon, "pedal": pedal, "ankle": ankle, "knee": knee, "measures": measures(dims, hip, talon, pedal)}


# ---------------------------------------------------------------------------------------------------------------------
# Courbe de confort du conducteur et recherche de H
# ---------------------------------------------------------------------------------------------------------------------

#: trois points connus de la courbe de confort du modèle CATIA (distance horizontale talon -> H, hauteur de H au-dessus du talon) : extrémités de la spline et
#: point H du modèle de positionnement ; ne sert plus que de secours si ``data/pedalier/courbe_confort.json`` est absent
COMFORT_POINTS = ((522.108, 690.001), (710.016, 298.866), (874.244, 100.002))

_COMFORT_CACHE = []


def load_comfort_curve(path=None):
    """Courbe de confort réelle du modèle CATIA (NURBS de degré 5 à 63 pôles exportée en STEP, échantillonnée tous les 0,5 mm) : liste triée de points
    (distance horizontale talon -> H, hauteur de H au-dessus du talon) lue dans ``data/pedalier/courbe_confort.json`` ; None si le fichier manque.
    Elle passe par le point H du modèle (710,016 ; 298,866) et par le Hx de référence du pédalier (708,5 ; 300,0)."""
    import json
    import os
    if path is None and _COMFORT_CACHE:
        return _COMFORT_CACHE[0]
    target = path or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "pedalier", "courbe_confort.json")
    try:
        with open(target, encoding="utf-8") as handle:
            curve = sorted((float(x), float(z)) for x, z in json.load(handle)["samples"])
    except (OSError, ValueError, KeyError):
        curve = None
    if path is None:
        _COMFORT_CACHE[:] = [curve]
    return curve


def comfort_curve_from_sketch(sketch, frame_origin_x, heel_z):
    """Courbe de confort (liste de points (distance talon -> H, hauteur au-dessus du talon) triés) lue dans l'esquisse « Confort_Conducteur » exportée par la macro
    avec ``samples`` ; ``frame_origin_x`` : abscisse du talon dans l'esquisse (x esquisse = - X véhicule), ``heel_z`` : cote Z du plancher du talon. None si la
    spline n'a pas été échantillonnée."""
    for g in sketch.get("geometries", []):
        pts = (g.get("samples") or {}).get("points")
        if g.get("type") in ("Curve2D", "Spline2D") and pts and len(pts) >= 4:
            curve = sorted(((frame_origin_x - x, z - heel_z) for x, z in pts))
            return curve
    return None


def comfort_height(dx, curve=None):
    """Hauteur de confort de H au-dessus du talon pour la distance horizontale ``dx`` ; ``curve`` : points de ``comfort_curve_from_sketch`` (interpolation linéaire),
    sinon la courbe réelle du modèle (``load_comfort_curve``), et à défaut la parabole par les trois points connus (approximation, quelques mm près)."""
    if curve is None:
        curve = load_comfort_curve()
    if curve:
        pts = sorted(curve)
        if dx <= pts[0][0]:
            return pts[0][1]
        for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
            if x0 <= dx <= x1:
                return z0 + (z1 - z0) * (dx - x0) / (x1 - x0) if x1 != x0 else z0
        return pts[-1][1]
    (x0, z0), (x1, z1), (x2, z2) = COMFORT_POINTS
    l0 = (dx - x1) * (dx - x2) / ((x0 - x1) * (x0 - x2))
    l1 = (dx - x0) * (dx - x2) / ((x1 - x0) * (x1 - x2))
    l2 = (dx - x0) * (dx - x1) / ((x2 - x0) * (x2 - x1))
    return z0 * l0 + z1 * l1 + z2 * l2


def search_h(dims, talon, pedal, tibia_angle, curve=None):
    """Point H qui satisfait l'angle tibia-semelle ``tibia_angle`` (°) et la courbe de confort pour le talon et la pédale imposés par la conception pédale.

    ``talon`` et ``pedal`` : (x vers l'avant, z) dans un repère quelconque ; le résultat est dans le même repère. Renvoie ``{"hip", "knee", "ankle",
    "hauteur_assise", "profondeur_assise", "confort_ecart", "courbe_reelle"}`` (hauteur d'assise et profondeur sont des résultats ; ``courbe_reelle`` est faux si
    seule la parabole de secours était disponible). ValueError si la cuisse ne rejoint pas la courbe."""
    theta = math.atan2(pedal[1] - talon[1], pedal[0] - talon[0])
    u = _unit(theta)
    n = (-u[1], u[0])
    ankle = (talon[0] + dims["DH_Cheville"] * u[0] + dims["DV_Cheville"] * n[0], talon[1] + dims["DH_Cheville"] * u[1] + dims["DV_Cheville"] * n[1])
    a = theta + math.radians(tibia_angle)
    knee = (ankle[0] + dims["Longueur_tibia"] * math.cos(a), ankle[1] + dims["Longueur_tibia"] * math.sin(a))
    r = dims["Longueur_cuisse"]

    known = curve or load_comfort_curve() or sorted(COMFORT_POINTS)
    x_min, x_max = known[0][0], known[-1][0]

    def gap(angle):
        hip = (knee[0] - r * math.cos(angle), knee[1] - r * math.sin(angle))          # cuisse vers l'arrière
        dx = talon[0] - hip[0]
        if dx < x_min or dx > x_max:                                                   # hors de la courbe de confort : pas de solution à cet angle
            return None, hip
        return hip[1] - talon[1] - comfort_height(dx, curve), hip
    best = None
    steps = 3600
    lo, hi = math.radians(-40.0), math.radians(80.0)
    prev = None
    for i in range(steps + 1):
        angle = lo + (hi - lo) * i / steps
        gp, hip = gap(angle)
        if gp is None:
            prev = None
            continue
        if prev is not None and prev[1] * gp <= 0:
            a0, a1, g0 = prev[0], angle, prev[1]
            for _ in range(60):
                mid = 0.5 * (a0 + a1)
                gm, _h = gap(mid)
                if gm is None:
                    break
                if g0 * gm <= 0:
                    a1 = mid
                else:
                    a0, g0 = mid, gm
            ang = 0.5 * (a0 + a1)
            gm, hip = gap(ang)
            best = {"hip": hip, "knee": knee, "ankle": ankle, "hauteur_assise": hip[1] - talon[1], "profondeur_assise": talon[0] - hip[0], "confort_ecart": gm,
                    "courbe_reelle": bool(curve or load_comfort_curve())}
            break
        prev = (angle, gp)
    if best is None:
        raise ValueError("la cuisse du mannequin ne rejoint pas la courbe de confort avec ces talon, pédale et angle tibia-semelle")
    return best
