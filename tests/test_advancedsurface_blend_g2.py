# -*- coding: utf-8 -*-
"""Blend G2 : la surface de raccord reproduit tangente et courbure normale du support."""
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

from BlendSurfaceFeature import make_blend_surface_object  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASBlendG2_%s" % uuid.uuid4().hex[:8])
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


def _setup(doc):
    sph = _feat(doc, "Sph", Part.makeSphere(10.0, V(0, 0, 0), V(0, 0, 1), -90, 90, 360))
    c1 = _feat(doc, "C1", Part.Wire([Part.makeCircle(6.0, V(0, 0, 8.0))]))
    plane = _feat(doc, "Pl", Part.makePlane(60, 60, V(-30, -30, 20)))
    c2 = _feat(doc, "C2", Part.Wire([Part.makeCircle(4.0, V(0, 0, 20.0))]))
    return sph, c1, plane, c2


def _blend(doc, cont):
    sph, c1, plane, c2 = _setup(doc)
    b = make_blend_surface_object(doc)
    b.Curve1, b.Curve2 = (c1, ""), (c2, "")
    b.Support1, b.Support2 = (sph, ["Face1"]), (plane, ["Face1"])
    b.Continuity1 = b.Continuity2 = cont
    b.Tension = 0.6
    doc.recompute()
    return b


def _normal_curvature_at(face, point, direction):
    surf = face.Surface
    u, v = surf.parameter(point)
    kmax, kmin = surf.curvature(u, v, "Max"), surf.curvature(u, v, "Min")
    dmax, _ = surf.curvatureDirections(u, v)
    c2 = max(-1.0, min(1.0, dmax.normalize().dot(direction.normalize()))) ** 2
    return kmax * c2 + kmin * (1 - c2), surf.normal(u, v)


def test_g2_blend_reproduces_support_normal_curvature(doc):
    b = _blend(doc, "G2")
    assert b.OperationSuccess and b.Shape.isValid() and "AS_CONTINUITY_DOWNGRADED" not in _codes(b)
    face = b.Shape.Faces[0]
    p = V(6.0, 0.0, 8.0)
    meridian = V(-0.8, 0.0, 0.6)
    kappa, normal = _normal_curvature_at(face, p, meridian)
    assert abs(abs(kappa) - 0.1) < 5e-3                       # sphere R = 10
    assert abs(normal.normalize().dot(V(0.6, 0, 0.8))) > 0.999   # G1: same tangent plane as the sphere


def test_g1_blend_does_not_match_curvature(doc):
    b = _blend(doc, "G1")
    assert b.OperationSuccess
    kappa, normal = _normal_curvature_at(b.Shape.Faces[0], V(6.0, 0.0, 8.0), V(-0.8, 0.0, 0.6))
    assert abs(normal.normalize().dot(V(0.6, 0, 0.8))) > 0.999
    assert abs(abs(kappa) - 0.1) > 5e-3                       # tangent only: curvature is whatever the cubic gives


def test_g2_on_one_side_only_is_downgraded_with_a_warning(doc):
    sph, c1, plane, c2 = _setup(doc)
    b = make_blend_surface_object(doc)
    b.Curve1, b.Curve2 = (c1, ""), (c2, "")
    b.Support1, b.Support2 = (sph, ["Face1"]), (plane, ["Face1"])
    b.Continuity1, b.Continuity2 = "G2", "G1"
    doc.recompute()
    assert b.OperationSuccess and "AS_CONTINUITY_DOWNGRADED" in _codes(b)


def test_g2_without_supports_is_downgraded(doc):
    _, c1, _, c2 = _setup(doc)
    b = make_blend_surface_object(doc)
    b.Curve1, b.Curve2 = (c1, ""), (c2, "")
    b.Continuity1 = b.Continuity2 = "G2"
    doc.recompute()
    assert b.OperationSuccess and "AS_CONTINUITY_DOWNGRADED" in _codes(b)


# ------------------------------------------------------------------------- sampling reaches the curve ends
def test_blend_spans_the_whole_open_curves(doc):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(0, 30, 0)))
    c = _feat(doc, "B", Part.makeLine(V(20, 0, 0), V(20, 30, 0)))
    b = make_blend_surface_object(doc)
    b.Curve1, b.Curve2 = (a, ""), (c, "")
    b.Continuity1 = b.Continuity2 = "G0"
    doc.recompute()
    bb = b.Shape.BoundBox
    assert b.OperationSuccess and abs(bb.YMin) < 1e-6 and abs(bb.YMax - 30.0) < 1e-6
    assert abs(b.Shape.Area - 600.0) < 1e-3


def test_blend_of_closed_curves_has_no_seam_gap(doc):
    _, c1, _, c2 = _setup(doc)
    b = make_blend_surface_object(doc)
    b.Curve1, b.Curve2 = (c1, ""), (c2, "")
    b.Continuity1 = b.Continuity2 = "G0"
    doc.recompute()
    expected = math.pi * (6.0 + 4.0) * math.hypot(2.0, 12.0)         # cone frustum lateral area
    assert b.OperationSuccess and abs(b.Shape.Area - expected) / expected < 0.02
    # the point of the circle at angle 0 is on the surface (it used to fall into the missing seam)
    assert b.Shape.distToShape(Part.Vertex(V(6.0, 0.0, 8.0)))[0] < 1e-6
