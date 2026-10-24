# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Lissage (fairing) de courbes et de surfaces par minimisation d'énergie

Les pôles de la courbe ou de la surface sont déplacés pour minimiser une énergie de lissage (flexion, ou variation de courbure) sans
jamais s'éloigner de plus que la tolérance (voir advanced_surface_core.fairing). Les nœuds et le degré sont conservés ; les bords
peuvent garder leur position, ou leur position et leur tangence. Le rapport donne l'énergie avant et après, le déplacement maximal
des pôles, l'écart réel à la géométrie d'origine et, pour une courbe, la plus forte variation de courbure par mm.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import fairing as FA
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from NurbsStructureOps import (_bspline_curve, _bspline_surface, _curve_deviation, _describe, _done, _finish, _float, _new,
                               _surface_deviation, _targets)
from WireframeFeatures import _prop
from WireframeCurves import _proxy

ENERGIES = ["Flexion", "Variation de courbure"]
EDGES = ["Position", "Position et tangence", "Libres"]


def _read(obj):
    tol = float(obj.Tolerance)
    if tol <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "La tolérance doit être positive.", location="Fairing", data={"field": "Tolerance"})
    return {"targets": _targets(obj), "order": 2 if str(obj.Energy) == "Flexion" else 3, "tol": tol,
            "fixed": {"Position": 1, "Position et tangence": 2, "Libres": 0}[str(obj.Edges)]}


def curvature_variation(curve, count=400):
    """Largest |d kappa / d s| (1/mm^2) along a B-spline curve, sampled at ``count`` parameters."""
    first, last = curve.FirstParameter, curve.LastParameter
    ts = np.linspace(first, last, count)
    k, s, prev = [], [0.0], None
    for t in ts:
        try:
            k.append(float(curve.curvature(float(t))))
        except Exception:
            k.append(0.0)
        point = curve.value(float(t))
        if prev is not None:
            s.append(s[-1] + (point - prev).Length)
        prev = point
    ds = np.maximum(np.diff(s), 1e-9)
    return float(np.max(np.abs(np.diff(k)) / ds))


def _fair_curve(edge, spec):
    old = _bspline_curve(edge)
    if old.isPeriodic():
        old.setNotPeriodic()
    poles = np.array([[p.x, p.y, p.z] for p in old.getPoles()])
    try:
        new_poles, info = FA.fair_curve(poles, old.KnotSequence, old.Degree, spec["tol"], spec["order"], spec["fixed"])
    except ValueError as exc:
        raise AsInputError("AS_INPUT_INVALID", "Lissage : %s." % exc, location="Fairing", data={"field": "Elements"}) from exc
    new = old.copy()
    for i, p in enumerate(new_poles):
        new.setPole(i + 1, App.Vector(*p))
    info.update({"deviation": _curve_deviation(edge, new), "variation_before": curvature_variation(old),
                 "variation_after": curvature_variation(new)})
    return old, new, info


def _fair_face(face, spec):
    old = _bspline_surface(face)
    if old.isUPeriodic():
        old.setUNotPeriodic()
    if old.isVPeriodic():
        old.setVNotPeriodic()
    poles = np.array([[[p.x, p.y, p.z] for p in row] for row in old.getPoles()])
    try:
        new_poles, info = FA.fair_surface(poles, old.UKnotSequence, old.VKnotSequence, old.UDegree, old.VDegree, spec["tol"], spec["order"],
                                          spec["fixed"])
    except ValueError as exc:
        raise AsInputError("AS_INPUT_INVALID", "Lissage : %s." % exc, location="Fairing", data={"field": "Elements"}) from exc
    new = old.copy()
    for i in range(new_poles.shape[0]):
        for j in range(new_poles.shape[1]):
            new.setPole(i + 1, j + 1, App.Vector(*new_poles[i, j]))
    info["deviation"] = _surface_deviation(face, new, 16)
    return old, new, info


def _compute(spec, topdata):
    shapes, items = [], []
    for target in spec["targets"]:
        old, new, info = _fair_curve(target, spec) if target.ShapeType == "Edge" else _fair_face(target, spec)
        shapes.append(new.toShape())
        info.update({"kind": target.ShapeType, "before": _describe(old), "after": _describe(new)})
        items.append(info)
    worst_dev = max(i["deviation"] for i in items)
    ratio = [i["energy_after"] / i["energy_before"] for i in items if i["energy_before"] > 1e-9]
    text = "énergie %.0f %% de l'originale" % (100.0 * max(ratio)) if ratio else "énergie nulle (déjà lisse)"
    extra = ""
    curves = [i for i in items if "variation_before" in i]
    if curves:
        extra = " Variation de courbure maximale : %.3g -> %.3g /mm²." % (max(i["variation_before"] for i in curves),
                                                                         max(i["variation_after"] for i in curves))
    topdata.diagnostics.info("AS_FAIRING_REPORT", location="Fairing",
                             data={"items": items, "max_deviation": worst_dev, "tolerance": spec["tol"]},
                             message_fr="Lissage : %d élément(s), %s, écart réel maximal %.4g mm (tolérance %.4g mm).%s"
                                        % (len(items), text, worst_dev, spec["tol"], extra))
    return _finish(topdata, shapes)


FairProxy = _proxy("AdvancedFair", "Fair", ("Compound",), _read, _compute)


def make_fair_object(doc, name="AdvancedFair"):
    if doc is None:
        return None
    obj = _new(doc, name)
    _prop(obj, "App::PropertyEnumeration", "Energy", "Énergie minimisée")
    obj.Energy = ENERGIES
    obj.Energy = "Flexion"
    _float(obj, "Tolerance", "Écart maximal toléré (mm)", 0.1)
    _prop(obj, "App::PropertyEnumeration", "Edges", "Conservation des bords")
    obj.Edges = EDGES
    obj.Edges = "Position"
    return _done(obj, FairProxy)
