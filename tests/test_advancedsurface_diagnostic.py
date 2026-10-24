# -*- coding: utf-8 -*-
"""Diagnostic automatique de surfaces : raccords, paramétrage, ondulations, densité."""
from __future__ import annotations

import math
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _as_paths import prefer_repo_modules  # noqa: E402

prefer_repo_modules(REPO_ROOT)

import DiagnosticOps as DG  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASDiag_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def _report(obj):
    return next(d.data for d in load_diagnostics(obj).items if d.code == "AS_DIAGNOSTIC_REPORT")


def _diag(doc, shape_or_obj, **kw):
    o = shape_or_obj if hasattr(shape_or_obj, "Shape") else _feat(doc, "S", shape_or_obj)
    d = DG.make_diagnostic_object(doc)
    d.Elements = [(o, [""])]
    for k, v in kw.items():
        setattr(d, k, v)
    doc.recompute()
    return d


def _bspline_face(rows):
    s = Part.BSplineSurface()
    s.interpolate(rows)
    return s.toShape()


def _types(report):
    return {i["type"] for i in report["items"] if not i["info"]}


# ------------------------------------------------------------------------- joints
def test_a_box_has_g0_joints_but_no_g1_joints(doc):
    box = Part.makeBox(10, 10, 10)
    d = _diag(doc, box, Required="G0")
    assert d.OperationSuccess, _codes(d)
    assert _report(d)["defects"] == 0 and _report(d)["joints"] == 12
    d.Required = "G1"
    doc.recompute()
    r = _report(d)
    assert r["by_type"] == {"continuity": 12} and r["serious"] == 12 and r["worst"] == 1.0
    item = r["items"][0]
    assert item["type"] == "continuity" and item["advice"].startswith("Raccord d'arête") and item["value"] == pytest.approx(90.0, abs=0.5)
    assert "AS_SURFACE_DEFECT" in _codes(d)
    assert len(d.DeviationValues) == len(d.Shape.childShapes()) and max(d.DeviationValues) == 1.0


def test_coplanar_neighbours_are_g2_and_a_small_gap_is_a_g0_defect(doc):
    a, b = Part.makePlane(10, 10), Part.makePlane(10, 10, V(10, 0, 0))
    d = _diag(doc, Part.Compound([a, b]), Required="G2")
    assert d.OperationSuccess and _report(d)["defects"] == 0, _report(d)
    c = Part.makePlane(10, 10, V(10, 0, 0.5))                                                       # 0.5 mm step
    e = _diag(doc, Part.Compound([a, c]), Required="G0", GapTolerance=0.01)
    assert e.OperationSuccess
    r = _report(e)
    assert r["joints"] == 0                                                                         # farther than ten times the tolerance: not neighbours
    f = _diag(doc, Part.Compound([a, Part.makePlane(10, 10, V(10, 0, 0.05))]), Required="G0", GapTolerance=0.01)
    assert f.OperationSuccess and _report(f)["joints"] == 1 and _report(f)["by_type"] == {"continuity": 1}      # 0.05 mm step > 0.01 mm


# ------------------------------------------------------------------------- faces
def test_a_badly_parametrised_surface_is_reported(doc):
    xs = [0.0, 1.0, 2.0, 3.0, 40.0, 100.0]
    poles = [[V(x, y, 0.0) for y in (0.0, 10.0, 20.0, 30.0)] for x in xs]
    s = Part.BSplineSurface()
    s.buildFromPolesMultsKnots(poles, [4, 1, 1, 4], [4, 4], [0.0, 1 / 3.0, 2 / 3.0, 1.0], [0.0, 1.0], False, False, 3, 3)
    d = _diag(doc, s.toShape())
    assert d.OperationSuccess, _codes(d)
    r = _report(d)
    assert "parametrization" in _types(r)
    item = next(i for i in r["items"] if i["type"] == "parametrization")
    assert item["value"] > 8.0 and "Reconstruire" in item["advice"]
    d.ParameterRatio = 1e6
    doc.recompute()
    assert "parametrization" not in _types(_report(d))


def test_a_wavy_surface_has_undulations_and_a_dome_has_none(doc):
    wavy = _bspline_face([[V(x, y, 3.0 * math.sin(x / 6.0)) for y in range(0, 41, 10)] for x in range(0, 101, 5)])
    d = _diag(doc, wavy)
    assert d.OperationSuccess, _codes(d)
    assert "undulation" in _types(_report(d))
    dome = _bspline_face([[V(x, y, 20.0 - 0.01 * ((x - 50) ** 2 + (y - 20) ** 2)) for y in range(0, 41, 10)] for x in range(0, 101, 10)])
    e = _diag(doc, dome)
    assert e.OperationSuccess and "undulation" not in _types(_report(e))


def test_an_over_dense_plane_is_reported_with_the_fit_advice(doc):
    plane = _bspline_face([[V(x, y, 0.0) for y in range(0, 12)] for x in range(0, 12)])
    d = _diag(doc, plane)
    assert d.OperationSuccess, _codes(d)
    r = _report(d)
    item = next(i for i in r["items"] if i["type"] == "dense")
    assert item["value"] >= 3.0 and "Ajuster" in item["advice"] and "4 x 4" in item["label"]
    d.DensityRatio = 100.0
    doc.recompute()
    assert "dense" not in _types(_report(d))


def test_a_clean_surface_has_no_defect_and_inputs_are_validated(doc):
    d = _diag(doc, Part.makePlane(30, 20))
    assert d.OperationSuccess and _report(d)["defects"] == 0 and len(d.DeviationValues) == 1 and d.DeviationValues[0] == 0.0
    d.ParameterRatio = 0.5
    doc.recompute()
    assert not d.OperationSuccess and "AS_INPUT_INVALID" in _codes(d)
    empty = DG.make_diagnostic_object(doc, "E")
    doc.recompute()
    assert not empty.OperationSuccess and "AS_INPUT_MISSING" in _codes(empty)


def test_a_sphere_pole_is_reported_as_information_only(doc):
    sphere = _feat(doc, "Sphere", Part.makeSphere(10.0))
    d = DG.make_diagnostic_object(doc)
    d.Elements = [(sphere, ["Face1"])]
    doc.recompute()
    assert d.OperationSuccess, _codes(d)
    r = _report(d)
    assert any(i["type"] == "singular" and i["info"] for i in r["items"])
    assert "singular" not in r["by_type"]
