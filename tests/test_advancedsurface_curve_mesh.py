# -*- coding: utf-8 -*-
"""Surface par maillage de courbes (surface de Gordon)."""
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

import CurveMesh as CM  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


def f(x, y):
    return 0.05 * x * y + 2.0 * math.sin(x / 5.0)


@pytest.fixture
def doc():
    doc = App.newDocument("ASMesh_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _curve(points):
    bs = Part.BSplineCurve()
    bs.interpolate(points)
    return bs.toShape()


def _mesh(doc, ys=(0.0, 5.0, 10.0), xs=(0.0, 5.0, 10.0)):
    prim = [_feat(doc, "P%d" % i, _curve([V(x, y, f(x, y)) for x in [k * 0.5 for k in range(21)]])) for i, y in enumerate(ys)]
    cross = [_feat(doc, "C%d" % j, _curve([V(x, y, f(x, y)) for y in [k * 0.5 for k in range(21)]])) for j, x in enumerate(xs)]
    return prim, cross


def test_gordon_surface_reproduces_the_underlying_surface(doc):
    prim, cross = _mesh(doc)
    m = CM.make_curve_mesh_object(doc)
    m.Primary, m.Cross = [(o, [""]) for o in prim], [(o, [""]) for o in cross]
    doc.recompute()
    assert m.OperationSuccess, [d.message_fr for d in load_diagnostics(m).items]
    face = m.Shape.Faces[0]
    report = next(d.data for d in load_diagnostics(m).items if d.code == "AS_MESH_REPORT")
    assert report["max_deviation"] < 0.01
    for x, y in ((1.3, 2.2), (4.1, 7.7), (8.8, 3.5), (6.0, 9.1)):                       # the surface follows f between the curves
        dist = face.distToShape(Part.Vertex(V(x, y, f(x, y))))[0]
        assert dist < 0.03


def test_order_orientation_and_errors(doc):
    prim, cross = _mesh(doc)
    m = CM.make_curve_mesh_object(doc)
    m.Primary, m.Cross = [(o, [""]) for o in reversed(prim)], [(o, [""]) for o in cross]      # reversed order of the primaries
    doc.recompute()
    assert m.OperationSuccess, [d.message_fr for d in load_diagnostics(m).items]
    far = _feat(doc, "Far", _curve([V(x, 30.0, 0.0) for x in range(0, 11, 2)]))
    m.Primary = [(prim[0], [""]), (far, [""])]
    doc.recompute()
    assert not m.OperationSuccess and "AS_NO_INTERSECTION" in [d.code for d in load_diagnostics(m).items]
    m.Primary = [(prim[0], [""])]
    doc.recompute()
    assert not m.OperationSuccess and "AS_INPUT_MISSING" in [d.code for d in load_diagnostics(m).items]


def test_continuity_other_than_g0_is_flagged(doc):
    prim, cross = _mesh(doc, ys=(0.0, 10.0), xs=(0.0, 10.0))
    m = CM.make_curve_mesh_object(doc)
    m.Primary, m.Cross = [(o, [""]) for o in prim], [(o, [""]) for o in cross]
    m.FirstPrimary = "G1 (Tangence)"
    doc.recompute()
    assert m.OperationSuccess and "AS_OPTION_NOT_APPLIED" in [d.code for d in load_diagnostics(m).items]
