# -*- coding: utf-8 -*-
"""Loi et courbe parallèle à loi sous FreeCAD."""
from __future__ import annotations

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

import LawOps as LO  # noqa: E402
import WireframeOps as WO  # noqa: E402
from advanced_surface_core import law as L  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASLaw_%s" % uuid.uuid4().hex[:8])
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


def _ramp(doc):
    """Reference line of 10 mm along X; definition curve going from 1 mm to 3 mm away from it."""
    ref = _feat(doc, "Ref", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    definition = _feat(doc, "Def", Part.makeLine(V(0, 1, 0), V(10, 3, 0)))
    law = LO.make_law_object(doc)
    law.Reference, law.Definition = (ref, ["Edge1"]), (definition, ["Edge1"])
    doc.recompute()
    return law


def test_core_law_signs_and_zone():
    pts = np.array([[0, 1, 0], [5, -1, 0], [8, -2, 0.0]], float)
    values, zone = L.law_from_curve([0, 0, 0], [1, 0, 0], 10.0, pts, False, 9)
    assert zone == (0.0, 8.0) and values[0] == pytest.approx(1.0) and values[-1] == pytest.approx(-2.0)
    assert (values[:-1] * values[1:] <= 0).sum() == 1                          # one sign change
    assert L.evaluate(values, 0.0) == pytest.approx(1.0) and L.evaluate(values, 2.0) == pytest.approx(-2.0)


def test_core_law_ambiguous_without_x_on_definition():
    zigzag = np.array([[0, 1, 0], [6, 1, 0], [3, 2, 0], [9, 2, 0.0]], float)
    with pytest.raises(Exception) as err:
        L.law_from_curve([0, 0, 0], [1, 0, 0], 10.0, zigzag, False)
    assert "AS_LAW_AMBIGUOUS" in str(getattr(err.value, "code", err.value))
    values, _ = L.law_from_curve([0, 0, 0], [1, 0, 0], 10.0, zigzag, True)
    assert len(values) == 101


def test_law_feature_builds_the_graph_and_exposes_values(doc):
    law = _ramp(doc)
    assert law.OperationSuccess, [d.message_fr for d in load_diagnostics(law).items]
    assert "AS_LAW_BUILT" in _codes(law)
    values = LO.law_values(law)
    assert values[0] == pytest.approx(1.0, abs=1e-6) and values[-1] == pytest.approx(3.0, abs=1e-6)
    law.Scale = 2.0
    doc.recompute()
    assert LO.law_values(law)[-1] == pytest.approx(6.0, abs=1e-6)


def test_angular_law_is_converted_to_radians(doc):
    law = _ramp(doc)
    law.Heterogeneous, law.Unit = True, "Degré"
    doc.recompute()
    assert LO.law_values(law)[-1] == pytest.approx(np.radians(3.0), abs=1e-9)


def test_parallel_with_a_law_varies_the_offset(doc):
    law = _ramp(doc)
    base = _feat(doc, "Base", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    par = WO.make_parallel_object(doc)
    par.Line1 = (base, ["Edge1"])
    par.OffsetMode, par.Law = "Loi", law
    doc.recompute()
    assert par.OperationSuccess, [d.message_fr for d in load_diagnostics(par).items]
    shape = par.Shape
    start, end = shape.valueAt(shape.FirstParameter), shape.valueAt(shape.LastParameter)
    assert abs(abs(start.y) - 1.0) < 1e-6 and abs(abs(end.y) - 3.0) < 1e-6
    both = WO.make_parallel_object(doc, "Both")
    both.Line1 = (base, ["Edge1"])
    both.OffsetMode, both.Law, both.BothSides = "Loi", law, True
    doc.recompute()
    assert both.OperationSuccess and len(both.Shape.Edges) == 2
    ys = sorted(e.valueAt(e.LastParameter).y for e in both.Shape.Edges)
    assert ys[0] == pytest.approx(-ys[1], abs=1e-6)


def test_parallel_uses_the_law_as_soon_as_one_is_linked(doc):
    law = _ramp(doc)
    base = _feat(doc, "Base", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    par = WO.make_parallel_object(doc)
    par.Line1, par.Law = (base, ["Edge1"]), law                                  # no explicit mode: the link is enough
    doc.recompute()
    assert par.OperationSuccess and abs(abs(par.Shape.valueAt(par.Shape.LastParameter).y) - 3.0) < 1e-6
    par.Reverse = True
    doc.recompute()
    assert par.Shape.valueAt(par.Shape.LastParameter).y * par.Shape.valueAt(par.Shape.FirstParameter).y > 0
    assert abs(par.Shape.valueAt(par.Shape.LastParameter).y + 3.0) < 1e-6 or abs(par.Shape.valueAt(par.Shape.LastParameter).y - 3.0) < 1e-6


def test_law_without_elements_is_a_typed_error(doc):
    law = LO.make_law_object(doc)
    doc.recompute()
    assert not law.OperationSuccess and "AS_INPUT_MISSING" in _codes(law)
