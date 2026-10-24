# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Diagnostic automatique de surfaces

Un seul bouton qui lance les contrôles que les autres logiciels laissent dans des commandes séparées (Rhino : Zebra, Courbure, Audit,
Check ; ICEM et Alias : des analyses sans verdict) et rend un tableau de défauts classés, chacun avec sa position, sa valeur, sa
limite, sa gravité (0 à 1) et la commande d'AdvancedSurface qui le corrige.

  Raccords       : continuité G0 / G1 / G2 entre faces voisines, comparée à la continuité exigée (mesure du contrôle de connexion).
  Paramétrage    : rapport entre la plus grande et la plus petite vitesse de paramétrage de la face (patch mal paramétré).
  Ondulations    : inflexions de la courbure normale le long d'isoparamétriques de la face.
  Densité        : face portée par bien plus de pôles que nécessaire pour la précision demandée (surface sur-contrainte).
  Singularités   : points où la normale n'est plus définie (pôles dégénérés), signalés à titre d'information.

Le résultat est le nuage des défauts, colorés du bleu (faible) au rouge (grave) comme pour l'écart de points.
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import analysis as AN
from advanced_surface_core import nurbs_fit as NF
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from AnalysisOps import _closest_edge, _FaceProbe, _station
from DeviationOps import _DeviationProxy, _LAST
from HybridOps import _shapes
from NurbsStructureOps import _bspline_surface
from WireframeFeatures import _journal, _prop

LEVELS = ["G0", "G1", "G2"]
MAX_REPORTED = 25

ADVICE = {"continuity": "Raccord d'arête (G1/G2) ou Surface de raccord", "parametrization": "Reconstruire ou Lissage",
          "undulation": "Lissage (variation de courbure)", "dense": "Ajuster à la tolérance", "singular": "Vérifier la construction (pôle dégénéré)"}


def _vec(p):
    return np.array([p.x, p.y, p.z], float)


def _severity(ratio):
    """0.5 when the limit is just exceeded, 1 at twice the limit."""
    return float(min(1.0, 0.5 * ratio))


def _defect(kind, face_index, point, value, limit, label, severity, info=False):
    return {"type": kind, "face": face_index, "point": [float(x) for x in point], "value": float(value), "limit": float(limit),
            "label": label, "severity": float(severity), "advice": ADVICE[kind], "info": bool(info)}


# ---------------------------------------------------------------------------
# Per-face checks
# ---------------------------------------------------------------------------

def _speeds(face, count=13):
    """(parameter speeds |Su|, |Sv| per unit of normalised parameter, |Su x Sv|, points) on a grid of the face."""
    surf = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    us, vs = np.linspace(u0, u1, count), np.linspace(v0, v1, count)
    hu, hv = 1e-4 * (u1 - u0), 1e-4 * (v1 - v0)
    su, sv, cross, pts = [], [], [], []
    for u in us:
        for v in vs:
            if not face.isPartOfDomain(float(u), float(v)):
                continue
            ua, ub = max(u0, u - hu), min(u1, u + hu)
            va, vb = max(v0, v - hv), min(v1, v + hv)
            du = (_vec(surf.value(float(ub), float(v))) - _vec(surf.value(float(ua), float(v)))) / ((ub - ua) / (u1 - u0))
            dv = (_vec(surf.value(float(u), float(vb))) - _vec(surf.value(float(u), float(va)))) / ((vb - va) / (v1 - v0))
            su.append(np.linalg.norm(du))
            sv.append(np.linalg.norm(dv))
            cross.append(np.linalg.norm(np.cross(du, dv)))
            pts.append(_vec(surf.value(float(u), float(v))))
    return np.array(su), np.array(sv), np.array(cross), np.array(pts)


def _check_parametrization(face, index, spec):
    su, sv, cross, pts = _speeds(face)
    if len(su) < 4:
        return []
    out = []
    scale = float(np.median(cross)) if np.median(cross) > 0 else 1.0
    low = cross < 1e-4 * max(float(cross.max()), 1e-300)
    if low.any():
        k = int(np.argmin(cross))
        out.append(_defect("singular", index, pts[k], float(cross[k] / max(cross.max(), 1e-300)), 1e-4,
                           "normale indéfinie (point dégénéré)", 0.3, info=True))
    live = ~low
    worst = None
    for name, speed in (("u", su), ("v", sv)):
        s = speed[live]
        if len(s) < 4 or s.min() <= 0.0:
            continue
        ratio = float(s.max() / s.min())
        if worst is None or ratio > worst[0]:
            worst = (ratio, name, pts[live][int(np.argmax(s))])
    if worst is not None and worst[0] > spec["ratio"]:
        out.append(_defect("parametrization", index, worst[2], worst[0], spec["ratio"],
                           "vitesse de paramétrage %s variable d'un rapport %.3g" % (worst[1], worst[0]), _severity(worst[0] / spec["ratio"])))
    return out


def _iso_inflections(face, fixed_param, along_u, count=160):
    """Points of an isoparametric curve of ``face`` at the signed normal curvature sign changes (position, magnitude of the swing)."""
    surf = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    ts = np.linspace(u0, u1, count) if along_u else np.linspace(v0, v1, count)
    pts, normals = [], []
    for t in ts:
        u, v = (t, fixed_param) if along_u else (fixed_param, t)
        if not face.isPartOfDomain(float(u), float(v)):
            pts.append(None)
            normals.append(None)
            continue
        pts.append(_vec(surf.value(float(u), float(v))))
        normals.append(_vec(face.normalAt(float(u), float(v))))
    runs, current = [], []
    for p, n in zip(pts, normals):
        if p is None:
            if len(current) > 6:
                runs.append(current)
            current = []
        else:
            current.append((p, n))
    if len(current) > 6:
        runs.append(current)
    found = []
    for run in runs:
        p = np.array([r[0] for r in run])
        n = np.array([r[1] for r in run])
        step = np.linalg.norm(np.diff(p, axis=0), axis=1)
        h = float(np.mean(step))
        if h < 1e-9:
            continue
        kappa = np.sum((p[2:] - 2.0 * p[1:-1] + p[:-2]) * n[1:-1], axis=1) / (h * h)
        scale = float(np.max(np.abs(kappa))) or 1.0
        sign = np.where(np.abs(kappa) > 0.02 * scale, np.sign(kappa), 0.0)
        last = 0.0
        for i, sg in enumerate(sign):
            if sg == 0.0:
                continue
            if last != 0.0 and sg != last:
                found.append((p[i + 1], scale))
            last = sg
    return found


def _check_undulation(face, index, spec):
    u0, u1, v0, v1 = face.ParameterRange
    worst = None
    for along_u, fixed_values in ((True, np.linspace(v0, v1, 7)[1:-1]), (False, np.linspace(u0, u1, 7)[1:-1])):
        for fixed in fixed_values:
            found = _iso_inflections(face, float(fixed), along_u)
            if worst is None or len(found) > worst[0]:
                worst = (len(found), found, "u" if along_u else "v")
    if worst is None or worst[0] <= spec["inflections"]:
        return []
    count, found, name = worst
    return [_defect("undulation", index, found[len(found) // 2][0], count, spec["inflections"],
                    "%d inflexion(s) sur une isoparamétrique %s (au plus %d admises)" % (count, name, spec["inflections"]),
                    _severity(count / max(spec["inflections"], 1)))]


def _check_density(face, index, spec):
    try:
        surf = _bspline_surface(face)
    except Exception:
        return []
    actual = surf.NbUPoles * surf.NbVPoles
    if actual < 36:
        return []
    u0, u1, v0, v1 = surf.bounds()
    m = 24
    grid = np.array([[_vec(surf.value(float(u), float(v))) for v in np.linspace(v0, v1, m)] for u in np.linspace(u0, u1, m)])
    tol = max(spec["density_tol"], 1e-9)
    try:
        *_rest, nu, nv = NF.smallest_surface_fit(grid, min(3, surf.UDegree), min(3, surf.VDegree), tol, m - 2)
    except Exception:
        return []
    needed = nu * nv
    ratio = actual / max(needed, 1)
    if ratio < spec["density"]:
        return []
    return [_defect("dense", index, _vec(face.CenterOfMass), ratio, spec["density"],
                    "%d x %d pôles, %d x %d suffiraient à %.3g mm près" % (surf.NbUPoles, surf.NbVPoles, nu, nv, tol), _severity(ratio / spec["density"]))]


# ---------------------------------------------------------------------------
# Joints between faces
# ---------------------------------------------------------------------------

def _adjacent_pairs(faces, gap):
    pairs = []
    for i in range(len(faces)):
        box_i = App.BoundBox(faces[i].BoundBox)
        box_i.enlarge(gap)
        for j in range(i + 1, len(faces)):
            if not box_i.intersect(faces[j].BoundBox):
                continue
            if faces[i].distToShape(faces[j])[0] <= gap:
                pairs.append((i, j))
    return pairs


def _check_joint(faces, i, j, spec):
    fa, fb = faces[i], faces[j]
    pa, pb = _FaceProbe(fa), _FaceProbe(fb)
    try:
        edge = _closest_edge(fa, fb)
        eps = max(0.01 * min(fa.BoundBox.DiagonalLength, fb.BoundBox.DiagonalLength), 1e-3)
        stations = [_station(edge, pa, pb, float(t), eps) for t in np.linspace(0.0, 1.0, spec["samples"])]
    except Exception:
        return []
    gap_tol = spec["gap"]
    rep = AN.continuity_report([s[0] for s in stations], gap_tol, spec["angle"], spec["curvature"], 0.01)
    required = LEVELS.index(spec["required"])
    achieved = {"NONE": -1, "G0": 0, "G1": 1, "G2": 2, "G3": 3}[rep.achieved]
    if achieved >= required:
        return []
    ratios = [rep.gap_max / gap_tol]
    limits = [(rep.gap_max, gap_tol, "écart de %.3g mm" % rep.gap_max)]
    if required >= 1:
        ratios.append(rep.angle_max_deg / spec["angle"])
        limits.append((rep.angle_max_deg, spec["angle"], "angle de %.3g°" % rep.angle_max_deg))
    if required >= 2 and rep.curvature_max is not None:
        ratios.append(rep.curvature_max / spec["curvature"])
        limits.append((rep.curvature_max, spec["curvature"], "écart de courbure de %.3g /mm" % rep.curvature_max))
    k = int(np.argmax(ratios))
    worst_t = rep.worst_t.get({0: "gap", 1: "angle", 2: "curvature"}[k]) or 0.0
    point = stations[min(range(len(stations)), key=lambda s: abs(stations[s][0].t - worst_t))][1]
    value, limit, text = limits[k]
    return [_defect("continuity", None, point, value, limit,
                    "raccord %s au lieu de %s entre les faces %d et %d (%s)" % (rep.achieved if rep.achieved != "NONE" else "absent", spec["required"], i + 1, j + 1, text),
                    _severity(max(ratios[k], 1.0)))]


# ---------------------------------------------------------------------------
# Feature
# ---------------------------------------------------------------------------

def _read(obj):
    faces = []
    for shape in _shapes(obj, "Elements"):
        faces.extend(shape.Faces)
    if not faces:
        raise AsInputError("AS_INPUT_MISSING", "Diagnostic : choisissez au moins une face.", location="Diagnostic", data={"field": "Elements"})
    spec = {"faces": faces, "required": str(obj.Required), "gap": float(obj.GapTolerance), "angle": float(obj.AngleTolerance),
            "curvature": float(obj.CurvatureTolerance), "ratio": float(obj.ParameterRatio), "inflections": int(obj.MaxInflections),
            "density": float(obj.DensityRatio), "density_tol": float(obj.DensityTolerance), "samples": 15,
            "key": (obj.Document.Name, obj.Name)}
    if min(spec["gap"], spec["angle"], spec["curvature"], spec["density_tol"]) <= 0.0 or spec["ratio"] <= 1.0 or spec["density"] <= 1.0:
        raise AsInputError("AS_INPUT_INVALID", "Diagnostic : tolérances positives, rapport de paramétrage et de densité supérieurs à 1 attendus.",
                           location="Diagnostic", data={"field": "GapTolerance"})
    return spec


def run_diagnostic(spec):
    """All the defects of the faces of ``spec`` (a list of dicts, most serious first)."""
    faces = spec["faces"]
    defects = []
    for index, face in enumerate(faces):
        for check in (_check_parametrization, _check_undulation, _check_density):
            try:
                defects.extend(check(face, index + 1, spec))
            except Exception:
                continue
    pairs = _adjacent_pairs(faces, max(10.0 * spec["gap"], 1e-3))
    for i, j in pairs:
        defects.extend(_check_joint(faces, i, j, spec))
    defects.sort(key=lambda d: (d["info"], -d["severity"]))
    return defects, len(pairs)


def _compute(spec, topdata):
    defects, joints = run_diagnostic(spec)
    real = [d for d in defects if not d["info"]]
    by_type = {}
    for d in real:
        by_type[d["type"]] = by_type.get(d["type"], 0) + 1
    serious = sum(1 for d in real if d["severity"] >= 0.75)
    for d in defects[:MAX_REPORTED]:
        message = "Face %s : %s. Conseil : %s." % (d["face"] if d["face"] else "—", d["label"], d["advice"]) if d["face"] else \
            "%s. Conseil : %s." % (d["label"][0].upper() + d["label"][1:], d["advice"])
        if d["info"]:
            topdata.diagnostics.info("AS_SURFACE_DEFECT", location="Diagnostic", data=d, message_fr="Singularité : " + message)
        else:
            topdata.diagnostics.warning("AS_SURFACE_DEFECT", location="Diagnostic", data=d, message_fr="Défaut : " + message)
    summary = {"faces": len(spec["faces"]), "joints": joints, "defects": len(real), "serious": serious, "by_type": by_type,
               "worst": real[0]["severity"] if real else 0.0, "items": defects[:50]}
    text = "aucun défaut" if not real else "%d défaut(s) dont %d grave(s) (%s)" % (
        len(real), serious, ", ".join("%s : %d" % (k, v) for k, v in sorted(by_type.items())))
    topdata.diagnostics.info("AS_DIAGNOSTIC_REPORT", location="Diagnostic", data=summary,
                             message_fr="Diagnostic de %d face(s) et %d raccord(s) : %s." % (len(spec["faces"]), joints, text))
    points = [d["point"] for d in defects[:500]] or [[float(x) for x in spec["faces"][0].CenterOfMass]]
    values = [d["severity"] for d in defects[:500]] or [0.0]
    result = Part.Compound([Part.Vertex(App.Vector(*p)) for p in points])
    _LAST[spec["key"]] = values
    _journal(topdata, result, "vertex")
    return result


class _DiagnosticProxy(_DeviationProxy):
    Type = "AdvancedSurfaceDiagnostic"
    label = "SurfaceDiagnostic"
    expected = ("Compound",)
    reader = staticmethod(_read)
    computer = staticmethod(_compute)


def make_diagnostic_object(doc, name="AdvancedSurfaceDiagnostic"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Faces, coques ou volumes à diagnostiquer")
    _prop(obj, "App::PropertyEnumeration", "Required", "Continuité exigée entre faces voisines")
    obj.Required = LEVELS
    obj.Required = "G1"
    for pname, text, value in (("GapTolerance", "Tolérance de position G0 (mm)", 0.01), ("AngleTolerance", "Tolérance de tangence G1 (degrés)", 0.5),
                               ("CurvatureTolerance", "Tolérance de courbure G2 (1/mm)", 0.01),
                               ("ParameterRatio", "Rapport maximal des vitesses de paramétrage d'une face", 8.0),
                               ("DensityRatio", "Rapport maximal pôles réels / pôles nécessaires", 3.0),
                               ("DensityTolerance", "Précision de référence pour la densité (mm)", 0.01)):
        _prop(obj, "App::PropertyFloat", pname, text)
        setattr(obj, pname, value)
    _prop(obj, "App::PropertyInteger", "MaxInflections", "Inflexions admises sur une isoparamétrique")
    obj.MaxInflections = 2
    # properties read by the colour display of the defect points (blue = minor, red = serious)
    _prop(obj, "App::PropertyBool", "Signed", "Écarts signés")
    _prop(obj, "App::PropertyFloat", "Good", "Gravité affichée en bleu")
    _prop(obj, "App::PropertyFloat", "Bad", "Gravité affichée en rouge")
    _prop(obj, "App::PropertyFloatList", "DeviationValues", "Gravité de chaque défaut affiché (calculée)")
    obj.Signed, obj.Good, obj.Bad = False, 0.0, 1.0
    ensure_result_properties(obj)
    _DiagnosticProxy(obj)
    obj.Document.recompute()
    return obj
