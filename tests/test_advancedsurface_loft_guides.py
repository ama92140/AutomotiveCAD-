# -*- coding: utf-8 -*-
"""Loft guidé : la surface de Gordon contient sections et guides."""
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

from AdvancedSurfaceFeatures import make_loft_object  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASLoftG_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _spline(points):
    bs = Part.BSplineCurve()
    bs.interpolate([V(*p) for p in points])
    return bs.toShape()


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def _on(face, edge, n=15, tol=1e-3):
    return max(face.distToShape(Part.Vertex(edge.valueAt(u)))[0]
               for u in [edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * k / (n - 1) for k in range(n)])


def _scene(doc, reverse_middle=False):
    heights = (1.0, 6.0, 2.0)                                   # apex heights at y = 0, 10, 20
    sections = [_feat(doc, "S%d" % i, _spline([(0, 10.0 * i, 0), (5, 10.0 * i, h), (10, 10.0 * i, 0)]))
                for i, h in enumerate(heights)]
    mid_pts = [(5, 0, 1.0), (5, 5, 6.0), (5, 10, 6.0), (5, 20, 2.0)]
    if reverse_middle:
        mid_pts = mid_pts[::-1]
    left = _feat(doc, "GL", _spline([(0, 0, 0), (0, 10, 0), (0, 20, 0)]))
    middle = _feat(doc, "GM", _spline(mid_pts))
    right = _feat(doc, "GR", _spline([(10, 0, 0), (10, 10, 0), (10, 20, 0)]))
    return sections, [left, middle, right]


def _loft(doc, sections, guides):
    loft = make_loft_object(doc)
    loft.Sections = [(s, ("",)) for s in sections]
    loft.Guides = [(g, ("",)) for g in guides]
    doc.recompute()
    return loft


def test_guided_loft_contains_every_section_and_guide(doc):
    sections, guides = _scene(doc)
    loft = _loft(doc, sections, guides)
    assert loft.OperationSuccess, load_diagnostics(loft).items
    face = loft.Shape.Faces[0]
    for o in sections + guides:
        assert _on(face, o.Shape.Edges[0]) < 1e-3
    assert "AS_LOFT_GUIDES" in _codes(loft)


def test_guide_actually_changes_the_surface(doc):
    sections, guides = _scene(doc)
    guided = _loft(doc, sections, guides)
    plain = make_loft_object(doc, "Plain")
    plain.Sections = [(s, ("",)) for s in sections]
    doc.recompute()
    bulge = Part.Vertex(V(5, 5, 6.0))                          # only the guide passes there
    assert guided.Shape.distToShape(bulge)[0] < 1e-3
    assert plain.Shape.distToShape(bulge)[0] > 0.3


def test_guide_direction_and_order_do_not_matter(doc):
    sections, guides = _scene(doc)
    ref = _loft(doc, sections, guides)
    sections2, guides2 = _scene(doc, reverse_middle=True)
    other = _loft(doc, sections2, [guides2[2], guides2[1], guides2[0]])           # shuffled order + reversed middle
    assert other.OperationSuccess
    assert abs(other.Shape.Area - ref.Shape.Area) / ref.Shape.Area < 1e-3


def test_guide_that_misses_a_section_is_a_typed_error(doc):
    sections, guides = _scene(doc)
    far = _feat(doc, "Far", _spline([(10, 1.0, 0), (10, 10, 0), (10, 20, 0)]))           # starts 1 mm off section 0
    loft = _loft(doc, sections, [guides[0], far])
    assert not loft.OperationSuccess and "AS_GUIDE_MISSES_SECTION" in _codes(loft)


def test_single_guide_cone_between_closed_sections(doc):
    c0 = _feat(doc, "C0", Part.Wire([Part.makeCircle(5.0, V(0, 0, 0))]))
    c1 = _feat(doc, "C1", Part.Wire([Part.makeCircle(3.0, V(0, 0, 10))]))
    g = _feat(doc, "G", Part.makeLine(V(5, 0, 0), V(3, 0, 10)))
    loft = _loft(doc, [c0, c1], [g])
    assert loft.OperationSuccess, load_diagnostics(loft).items
    expected = math.pi * (5.0 + 3.0) * math.hypot(2.0, 10.0)
    assert abs(loft.Shape.Area - expected) / expected < 0.01


def test_solid_with_guides_is_rejected(doc):
    sections, guides = _scene(doc)
    loft = make_loft_object(doc)
    loft.Sections = [(s, ("",)) for s in sections]
    loft.Guides = [(g, ("",)) for g in guides]
    loft.Solid = True
    doc.recompute()
    assert not loft.OperationSuccess and "AS_INPUT_INVALID" in _codes(loft)
