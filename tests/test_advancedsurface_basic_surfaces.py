# -*- coding: utf-8 -*-
"""Surface réglée, plan limité et tube (menu « Plus » de NX)."""
from __future__ import annotations

import math
import sys
import uuid
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _as_paths import prefer_repo_modules  # noqa: E402

prefer_repo_modules(REPO_ROOT)

import BasicSurfaces as BSF  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASBasic_%s" % uuid.uuid4().hex[:8])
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


def test_ruled_surface_between_two_lines_reverses_the_second_curve_if_needed(doc):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(10, 5, 5), V(0, 5, 5)))                          # runs against A
    r = BSF.make_ruled_object(doc)
    r.Curve1, r.Curve2 = (a, ["Edge1"]), (b, ["Edge1"])
    doc.recompute()
    assert r.OperationSuccess, [d.message_fr for d in load_diagnostics(r).items]
    assert abs(r.Shape.Area - 10.0 * math.hypot(5.0, 5.0)) < 1e-6                         # a flat strip, not a bow tie
    r.Alignment = "Longueur d'arc"
    doc.recompute()
    assert r.OperationSuccess and abs(r.Shape.Area - 10.0 * math.hypot(5.0, 5.0)) < 1e-3


def test_bounded_plane_with_a_hole(doc):
    outer = _feat(doc, "O", Part.makePolygon([V(0, 0, 3), V(20, 0, 3), V(20, 20, 3), V(0, 20, 3), V(0, 0, 3)]))
    hole = _feat(doc, "H", Part.makeCircle(4.0, V(10, 10, 3)))
    p = BSF.make_bounded_plane_object(doc)
    p.Boundary = [(outer, [""]), (hole, [""])]
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    assert abs(p.Shape.Area - (400.0 - math.pi * 16.0)) < 1e-6
    bent = _feat(doc, "B", Part.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 5), V(0, 10, 0), V(0, 0, 0)]))
    p.Boundary = [(bent, [""])]
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_INVALID" in _codes(p)
    open_curve = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(5, 0, 0)))
    p.Boundary = [(open_curve, [""])]
    doc.recompute()
    assert not p.OperationSuccess


def test_tube_along_a_curved_path(doc):
    path = _feat(doc, "P", Part.makePolygon([V(0, 0, 0), V(0, 0, 30)]))
    t = BSF.make_tube_object(doc)
    t.Path, t.OuterDiameter = (path, ["Edge1"]), 10.0
    doc.recompute()
    assert t.OperationSuccess, [d.message_fr for d in load_diagnostics(t).items]
    assert abs(t.Shape.Volume - math.pi * 25.0 * 30.0) < 1e-3
    t.InnerDiameter = 6.0
    doc.recompute()
    assert abs(t.Shape.Volume - math.pi * (25.0 - 9.0) * 30.0) < 1e-2
    t.Output = "Surface"
    doc.recompute()
    assert t.OperationSuccess and t.Shape.ShapeType != "Solid" and abs(t.Shape.Area - 2 * math.pi * 5.0 * 30.0) < 1.0
    t.InnerDiameter = 12.0
    doc.recompute()
    assert not t.OperationSuccess and "AS_INPUT_INVALID" in _codes(t)
    arc = _feat(doc, "Arc", Part.Arc(V(0, 0, 0), V(10, 10, 0), V(20, 0, 0)).toShape())
    t2 = BSF.make_tube_object(doc)
    t2.Path, t2.OuterDiameter = (arc, ["Edge1"]), 4.0
    doc.recompute()
    assert t2.OperationSuccess and t2.Shape.Volume > 0
