# -*- coding: utf-8 -*-
"""Courbe isoparamétrique sous FreeCAD."""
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

import CurveOps as CO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASIso_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _cyl(doc):
    face = [f for f in Part.makeCylinder(5.0, 10.0).Faces if type(f.Surface).__name__ == "Cylinder"][0]
    return _feat(doc, "Cyl", face)


def _iso(doc, support, **kw):
    i = CO.make_isoparametric_object(doc)
    i.Support = (support, ["Face1"])
    for k, v in kw.items():
        setattr(i, k, v)
    doc.recompute()
    return i


def test_circle_along_u_and_line_along_v_on_a_cylinder(doc):
    cyl = _cyl(doc)
    pt = _feat(doc, "P", Part.Vertex(V(5, 0, 3)))
    u = _iso(doc, cyl, IsoDirection="U")
    u.Point = (pt, [""])
    doc.recompute()
    assert u.OperationSuccess, [d.message_fr for d in load_diagnostics(u).items]
    assert abs(u.Shape.Length - 2 * math.pi * 5.0) < 1e-6 and abs(u.Shape.BoundBox.ZMin - 3.0) < 1e-6
    v = _iso(doc, cyl, IsoDirection="V")
    v.Point = (pt, [""])
    doc.recompute()
    assert abs(v.Shape.Length - 10.0) < 1e-6 and abs(v.Shape.BoundBox.XMax - 5.0) < 1e-6
    assert "AS_ISO_BUILT" in _codes(v)


def test_swap_uv_exchanges_the_two_curves(doc):
    cyl = _cyl(doc)
    pt = _feat(doc, "P", Part.Vertex(V(5, 0, 3)))
    a = _iso(doc, cyl, IsoDirection="U")
    a.Point = (pt, [""])
    a.SwapUV = True
    doc.recompute()
    assert abs(a.Shape.Length - 10.0) < 1e-6


def test_direction_element_selects_the_curve_that_follows_it(doc):
    cyl = _cyl(doc)
    pt = _feat(doc, "P", Part.Vertex(V(5, 0, 3)))
    axis = _feat(doc, "Axis", Part.makeLine(V(0, 0, 0), V(0, 0, 1)))
    i = _iso(doc, cyl, IsoDirection="U")
    i.Point, i.Direction = (pt, [""]), (axis, ["Edge1"])
    doc.recompute()
    assert abs(i.Shape.Length - 10.0) < 1e-6                                 # the generatrix, although the default would be the circle
    perp = _feat(doc, "Perp", Part.makeLine(V(0, 0, 0), V(0, 1, 0)))
    j = _iso(doc, cyl, IsoDirection="V")
    j.Point, j.Direction = (pt, [""]), (perp, ["Edge1"])
    doc.recompute()
    assert abs(j.Shape.Length - 2 * math.pi * 5.0) < 1e-6


def test_parameters_and_default_centre(doc):
    cyl = _cyl(doc)
    c = _iso(doc, cyl, IsoDirection="U")                                      # no point: the centre of the face
    assert abs(c.Shape.BoundBox.ZMin - 5.0) < 1e-6
    p = _iso(doc, cyl, IsoDirection="U", UseParameters=True, U=0.1, V=0.8)
    assert abs(p.Shape.BoundBox.ZMin - 8.0) < 1e-6


def test_curve_is_limited_to_a_trimmed_face(doc):
    base = Part.makePlane(20, 20)
    hole = Part.Face(Part.makePolygon([V(5, 5, 0), V(15, 5, 0), V(15, 15, 0), V(5, 15, 0), V(5, 5, 0)]))
    trimmed = _feat(doc, "T", base.cut(hole))
    pt = _feat(doc, "P", Part.Vertex(V(2, 10, 0)))
    i = _iso(doc, trimmed, IsoDirection="U")
    i.Point = (pt, [""])
    doc.recompute()
    assert i.OperationSuccess and abs(i.Shape.Length - 5.0) < 1e-6                                              # only the stretch next to the point


def test_far_point_is_projected_with_a_warning(doc):
    cyl = _cyl(doc)
    far = _feat(doc, "P", Part.Vertex(V(9, 0, 3)))
    i = _iso(doc, cyl, IsoDirection="U")
    i.Point = (far, [""])
    doc.recompute()
    assert i.OperationSuccess and "AS_ISO_POINT_PROJECTED" in _codes(i)
    assert abs(i.Shape.BoundBox.ZMin - 3.0) < 1e-6


def test_input_validation(doc):
    empty = CO.make_isoparametric_object(doc)
    doc.recompute()
    assert not empty.OperationSuccess and "AS_INPUT_MISSING" in _codes(empty)
    cyl = _cyl(doc)
    bad = _iso(doc, cyl, UseParameters=True, U=1.5)
    assert not bad.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad)
    edge = _feat(doc, "E", Part.makeLine(V(0, 0, 0), V(1, 0, 0)))
    not_a_face = CO.make_isoparametric_object(doc)
    not_a_face.Support = (edge, ["Edge1"])
    doc.recompute()
    assert not not_a_face.OperationSuccess and "AS_INPUT_INVALID" in _codes(not_a_face)
